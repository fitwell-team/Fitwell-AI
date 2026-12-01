"""Fitwell room3d · full explorable 3D world of a room photo with World Labs Marble.

Marble "imagines" the parts of the room the photo can't see and returns a Gaussian-splat world
you can walk around in. It is a paid web service (about $1.20 per world on Marble 1.1, Nov 2026),
so it lives in its own script. The Room 3D viewer shows it under "Explore (Marble)".

    set your key once per terminal (PowerShell):   $env:WLT_API_KEY = "your-key"
    python room3d/marble_world.py path/to/room.jpg

Get a key at https://platform.worldlabs.ai (API credits are separate from the Marble app's).
Files go to room3d/outputs/<photo name>/world/  (world.spz, collider.glb, pano.jpg, world.json)
"""
import argparse
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
API = "https://api.worldlabs.ai/marble/v1"


def call(method, url, key, body=None, headers=None, raw=None, timeout=60):
    h = {"WLT-Api-Key": key} if key else {}
    if body is not None:
        h["Content-Type"] = "application/json"
        raw = json.dumps(body).encode()
    h.update(headers or {})
    req = urllib.request.Request(url, data=raw, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read()
            return json.loads(data) if data and r.headers.get("Content-Type", "").startswith("application/json") else data
    except urllib.error.HTTPError as e:
        sys.exit(f"World Labs API error {e.code} on {url}:\n{e.read().decode(errors='ignore')[:800]}")


def download(url, path):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Fitwell-room3d"}), timeout=300) as r:
        path.write_bytes(r.read())
    print(f"   saved {path.name} ({path.stat().st_size / 1e6:.1f} MB)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image")
    ap.add_argument("--key", default=os.environ.get("WLT_API_KEY"), help="or set WLT_API_KEY")
    ap.add_argument("--model", default="marble-1.1",
                    help="marble-1.0-draft (fast, cheapest), marble-1.1 (default), marble-1.1-plus (best)")
    ap.add_argument("--prompt", default="", help="optional description, e.g. 'bright Scandinavian living room'")
    ap.add_argument("--splat", default="500k", choices=["100k", "500k", "full_res"],
                    help="size of the splat to download (500k is smooth in a browser)")
    ap.add_argument("--out", default=str(HERE / "outputs"))
    a = ap.parse_args()
    if not a.key:
        sys.exit("No API key. In PowerShell run:  $env:WLT_API_KEY = \"your-key\"   then try again.")
    img = Path(a.image)
    ext = img.suffix.lower().lstrip(".").replace("jpeg", "jpg")
    if ext not in {"jpg", "png", "webp"}:
        sys.exit("Use a .jpg, .png or .webp photo.")
    out = Path(a.out) / img.stem / "world"
    out.mkdir(parents=True, exist_ok=True)

    print("1/4 Uploading photo…")
    prep = call("POST", f"{API}/media-assets:prepare_upload", a.key,
                {"file_name": img.name, "kind": "image", "extension": ext})
    asset = prep["media_asset"]
    asset_id = asset.get("id") or asset.get("media_asset_id")
    up = prep["upload_info"]
    call(up.get("upload_method", "PUT"), up["upload_url"], None, raw=img.read_bytes(),
         headers=up.get("required_headers", {}), timeout=300)

    print(f"2/4 Generating world with {a.model} (about 5 minutes)…")
    world_prompt = {"type": "image", "image_prompt": {"source": "media_asset", "media_asset_id": asset_id}}
    if a.prompt:
        world_prompt["text_prompt"] = a.prompt
    op = call("POST", f"{API}/worlds:generate", a.key,
              {"display_name": f"Fitwell · {img.stem}"[:80], "model": a.model, "world_prompt": world_prompt})
    op_id = op.get("operation_id") or op.get("id") or op.get("name", "").split("/")[-1]
    t0 = time.time()
    while True:
        st = call("GET", f"{API}/operations/{op_id}", a.key)
        if st.get("done"):
            break
        status = (st.get("metadata") or {}).get("progress", {}).get("status", "working")
        print(f"   {int(time.time() - t0):4d}s  {status}")
        time.sleep(15)
    if st.get("error"):
        sys.exit(f"Generation failed: {st['error']}")
    world = st.get("response") or {}

    print("3/4 Downloading…")
    assets = world.get("assets", {})
    splats = assets.get("splats", {})
    urls = splats.get("spz_urls", {})
    url = urls.get(a.splat) or next(iter(urls.values()), None)
    if not url:
        sys.exit(f"No splat in the response:\n{json.dumps(world, indent=2)[:1500]}")
    download(url, out / "world.spz")
    mesh = (assets.get("mesh") or {}).get("collider_mesh_url")
    if mesh:
        download(mesh, out / "collider.glb")
    pano = (assets.get("imagery") or {}).get("pano_url")
    if pano:
        download(pano, out / "pano.jpg")

    print("4/4 Linking to the Room 3D viewer…")
    sem = splats.get("semantics_metadata") or {}
    meta = {"world_id": world.get("world_id") or world.get("id"), "model": a.model, "splat": "world/world.spz",
            "metric_scale_factor": sem.get("metric_scale_factor", 1.0),
            "ground_plane_offset": sem.get("ground_plane_offset", 0.0),
            "caption": assets.get("caption", ""), "marble_url": world.get("world_marble_url", "")}
    (out / "world.json").write_text(json.dumps(meta, indent=2))
    (out / "response.json").write_text(json.dumps(world, indent=2))
    room = out.parent / "surfaces.json"
    if room.exists():
        info = json.loads(room.read_text())
        info["world"] = meta
        room.write_text(json.dumps(info, indent=2))
        print("Done. In the viewer pick this room and click 'Explore (Marble)'.")
    else:
        print("Done. Now also run build_room.py on the same photo, then open the viewer.")


if __name__ == "__main__":
    main()
