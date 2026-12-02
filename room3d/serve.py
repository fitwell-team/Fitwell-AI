"""Open Fitwell Room 3D in your browser.

    python room3d/serve.py
      -> http://localhost:8000/planner/   floor plan -> check -> 3D -> materials -> walk through
      -> http://localhost:8000/viewer/    photos and phone scans

The planner talks to this server to detect walls in an uploaded plan and to save projects
into room3d/outputs/<project>/plan.json.
"""
import http.server
import io
import json
import re
import sys
import traceback
import urllib.parse
import webbrowser
from pathlib import Path

PORT = 8000
HERE = Path(__file__).resolve().parent
OUT = HERE / "outputs"
sys.path.insert(0, str(HERE))


def slug(name):
    s = re.sub(r"[^A-Za-z0-9_-]+", "-", name or "").strip("-")[:60]
    return s or "plan"


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=str(HERE), **k)

    def end_headers(self):
        # always serve the newest files (no stale viewer after an update)
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, fmt, *args):
        if "/api/" in (str(args[0]) if args else ""):
            super().log_message(fmt, *args)

    def send_json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        if url.path in ("/", "/index.html"):
            self.send_response(302)
            self.send_header("Location", "/planner/")
            self.end_headers()
            return
        if url.path == "/data/vendor_catalog.json":  # regional vendors, built by data/build_vendor_catalog.py
            f = HERE.parent / "data" / "vendor_catalog.json"
            if not f.is_file():
                return self.send_json({"error": "run python data/build_vendor_catalog.py"}, 404)
            body = f.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if url.path == "/api/projects":
            items = []
            for p in sorted(OUT.glob("*/plan.json"), key=lambda p: -p.stat().st_mtime):
                items.append(p.parent.name)
            return self.send_json(items)
        return super().do_GET()

    def do_POST(self):
        url = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(url.query)
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n)
        try:
            if url.path == "/api/detect":
                return self.detect(body, q)
            if url.path == "/api/save_ids":  # touch-up brush: corrected surface outlines of a photo room
                room = (q.get("room") or [""])[0]
                d = (OUT / room).resolve()
                if d.parent != OUT.resolve() or not (d / "surfaces.json").exists() or not body.startswith(b"\x89PNG"):
                    return self.send_json({"error": "bad room or image"}, 400)
                (d / "ids.png").write_bytes(body)
                return self.send_json({"ok": True})
            if url.path == "/api/save":
                data = json.loads(body)
                name = slug(data.get("name"))
                d = OUT / name
                d.mkdir(parents=True, exist_ok=True)
                (d / "plan.json").write_text(json.dumps(data["plan"], indent=1))
                return self.send_json({"ok": True, "name": name})
            self.send_json({"error": "unknown endpoint"}, 404)
        except SystemExit as e:  # detection gave up with a message
            self.send_json({"error": str(e)}, 422)
        except Exception as e:
            traceback.print_exc()
            self.send_json({"error": f"{type(e).__name__}: {e}"}, 500)

    def detect(self, body, q):
        from PIL import Image
        import plan_to_room
        name = slug(q.get("name", ["plan"])[0])
        width_m = float(q["width_m"][0]) if q.get("width_m", [""])[0] else None
        d = OUT / name
        try:
            img = Image.open(io.BytesIO(body))
        except Exception:
            raise SystemExit("Fitwell can't read that file as an image. Use a PNG, JPG or PDF of the floor plan.")
        d.mkdir(parents=True, exist_ok=True)
        if img.mode in ("RGBA", "LA", "P"):  # transparent PNGs: put them on white
            img = img.convert("RGBA")
            bg = Image.new("RGBA", img.size, (255, 255, 255, 255))
            bg.alpha_composite(img)
            img = bg
        img = img.convert("RGB")
        src = d / "plan_source.png"
        img.save(src)
        try:
            D = plan_to_room.detect(src, width_m=width_m)
        except SystemExit:
            if not (d / "plan.json").exists():
                src.unlink(missing_ok=True)
                try:
                    d.rmdir()
                except OSError:
                    pass
            raise
        plan = D["plan"]
        plan["name"] = name
        plan["image"] = "plan_source.png"
        (d / "plan.json").write_text(json.dumps(plan, indent=1))
        print(f"Detected {len(plan['walls'])} walls, {len(plan['openings'])} doors/windows, {len(plan['rooms'])} rooms in {name}")
        return self.send_json({"name": name, "plan": plan})


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    print(f"Fitwell Room 3D\n  Floor plans: http://localhost:{PORT}/planner/\n  Photos and scans: http://localhost:{PORT}/viewer/\n  (Ctrl+C to stop)")
    webbrowser.open(f"http://localhost:{PORT}/planner/")
    http.server.ThreadingHTTPServer(("localhost", PORT), Handler).serve_forever()
