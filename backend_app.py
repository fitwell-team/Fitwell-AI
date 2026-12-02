"""Fitwell API for hosted AI features.

Secrets are read only from environment variables. Never put API keys in the
website files or commit them to GitHub.
"""
from __future__ import annotations

import hmac
import os
import tempfile
import csv
import urllib.error
import urllib.request
import io
import json
import re
from pathlib import Path

from flask import Flask, jsonify, request, send_file
from flask_cors import CORS

from fitwell_interior_design import redesign_room

app = Flask(__name__)
origins = os.environ.get("FITWELL_ALLOWED_ORIGINS", "*")
CORS(app, resources={r"/api/*": {"origins": [item.strip() for item in origins.split(",")]}})
ROOT = Path(__file__).resolve().parent
ROOM3D = ROOT / "room3d"
ROOM3D_OUT = ROOM3D / "outputs"


def room_slug(name: str) -> str:
    value = re.sub(r"[^A-Za-z0-9_-]+", "-", name or "").strip("-")[:60]
    return value or "plan"


@app.get("/api/features")
def features():
    """Return capability status without exposing secrets."""
    return jsonify({
        "material_camera": True,
        "environmental_lookup": (ROOT / "datasets/oekobaudat/environmental_lookup.csv").is_file(),
        "material_model": (ROOT / "training/runs/dms-all-research/best.pt").is_file(),
        "replicate_redesign": bool(os.environ.get("REPLICATE_API_TOKEN")),
        "meltflex": bool(os.environ.get("MELTFLEX_API_KEY")),
        "sustainability_connector": (ROOT / "AIA25_Studio").is_dir(),
        "roomsmith_connector": (ROOT / "roomsmith").is_dir(),
    })


@app.get("/api/materials")
def materials():
    """Return the local environmental lookup catalog for the website."""
    path = ROOT / "datasets/oekobaudat/environmental_lookup.csv"
    if not path.is_file():
        return jsonify({"error": "Environmental lookup data is unavailable"}), 503
    rows = []
    with path.open(newline="", encoding="utf-8-sig") as source:
        for row in csv.DictReader(source):
            rows.append(row)
    return jsonify({"count": len(rows), "materials": rows})


@app.get("/api/projects")
def projects():
    """List project connectors included in the Fitwell workspace."""
    return jsonify({"projects": [
        {"name": "materializer", "role": "material and facade design workflow"},
        {"name": "roomsmith", "role": "measured room and design workflow"},
        {"name": "ai_interior_project", "role": "Stable Diffusion and ControlNet research"},
        {"name": "meltflex_skills", "role": "external design and 3D API skills"},
        {"name": "AIA25_Studio", "role": "sustainability and GWP research"},
    ]})


@app.get("/api/room3d/projects")
def room3d_projects():
    """List saved floor-plan projects for the browser 2D-to-3D planner."""
    ROOM3D_OUT.mkdir(parents=True, exist_ok=True)
    return jsonify(sorted((p.parent.name for p in ROOM3D_OUT.glob("*/plan.json")),
                          key=lambda name: (ROOM3D_OUT / name / "plan.json").stat().st_mtime,
                          reverse=True))


@app.get("/api/room3d/projects/<name>/plan.json")
def room3d_plan(name):
    safe = room_slug(name)
    if safe != name:
        return jsonify({"error": "invalid project name"}), 400
    path = ROOM3D_OUT / safe / "plan.json"
    if not path.is_file():
        return jsonify({"error": "project not found"}), 404
    return app.response_class(path.read_bytes(), mimetype="application/json")


@app.post("/api/room3d/detect")
def room3d_detect():
    """Run the repository's room3d/plan_to_room.py detector on an uploaded plan."""
    from PIL import Image
    import sys
    sys.path.insert(0, str(ROOM3D))
    import plan_to_room

    name = room_slug(request.args.get("name", "plan"))
    width = request.args.get("width_m", type=float)
    upload = request.get_data()
    if not upload:
        return jsonify({"error": "upload a PNG or JPG floor plan"}), 400
    ROOM3D_OUT.mkdir(parents=True, exist_ok=True)
    folder = ROOM3D_OUT / name
    folder.mkdir(parents=True, exist_ok=True)
    try:
        image = Image.open(io.BytesIO(upload)).convert("RGB")
    except Exception:
        return jsonify({"error": "Fitwell could not read that plan image"}), 422
    source = folder / "plan_source.png"
    image.save(source)
    try:
        detected = plan_to_room.detect(source, width_m=width)
    except SystemExit as error:
        return jsonify({"error": str(error)}), 422
    plan = detected["plan"]
    plan.update({"name": name, "image": "plan_source.png"})
    (folder / "plan.json").write_text(json.dumps(plan, indent=1), encoding="utf-8")
    return jsonify({"name": name, "plan": plan})


@app.post("/api/room3d/save")
def room3d_save():
    data = request.get_json(silent=True) or {}
    name = room_slug(data.get("name"))
    plan = data.get("plan")
    if not isinstance(plan, dict):
        return jsonify({"error": "plan is required"}), 400
    folder = ROOM3D_OUT / name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "plan.json").write_text(json.dumps(plan, indent=1), encoding="utf-8")
    return jsonify({"ok": True, "name": name})


@app.get("/api/matsynth/source")
def matsynth_source():
    """Describe the external MatSynth PBR source used by the 3D viewer."""
    return jsonify({
        "dataset": "gvecchio/MatSynth",
        "url": "https://huggingface.co/datasets/gvecchio/MatSynth",
        "maps": ["basecolor", "diffuse", "normal", "height", "roughness", "metallic", "specular", "opacity"],
        "mode": "huggingface-streaming-with-supabase-cache",
        "index": "/matsynth/index.json",
        "cache": {
            "provider": "supabase",
            "configured": bool(os.environ.get("SUPABASE_URL") and os.environ.get("SUPABASE_SERVICE_ROLE_KEY")),
            "bucket": os.environ.get("SUPABASE_STORAGE_BUCKET", "fitwell-material-cache"),
        },
        "note": "PBR maps remain on Hugging Face and selected materials may be cached in Supabase.",
    })


@app.get("/api/matsynth/index")
def matsynth_index():
    """Serve the lightweight index from Supabase, with a local fallback."""
    base = os.environ.get("SUPABASE_URL", "").rstrip("/")
    token = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")
    bucket = os.environ.get("SUPABASE_STORAGE_BUCKET", "fitwell-material-cache")
    if base and token:
        url = f"{base}/storage/v1/object/{bucket}/matsynth/index.json"
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}", "apikey": token})
        try:
            with urllib.request.urlopen(req, timeout=15) as response:
                return app.response_class(response.read(), mimetype="application/json")
        except (urllib.error.HTTPError, urllib.error.URLError):
            pass
    local = ROOT / "web/public/matsynth/index.json"
    if local.is_file():
        return app.response_class(local.read_bytes(), mimetype="application/json")
    return jsonify({"error": "MatSynth index has not been generated yet", "next": "Run python matsynth/index_matsynth.py --output web/public/matsynth/index.json --upload"}), 503


def authorized() -> bool:
    expected = os.environ.get("FITWELL_API_TOKEN", "")
    supplied = request.headers.get("X-Fitwell-Token", "")
    return bool(expected) and hmac.compare_digest(supplied, expected)


@app.get("/api/health")
def health():
    return jsonify({"ok": True, "features": {"replicate_redesign": bool(os.environ.get("REPLICATE_API_TOKEN"))}})


@app.post("/api/redesign")
def redesign():
    if not authorized():
        return jsonify({"error": "Unauthorized"}), 401
    upload = request.files.get("image")
    prompt = request.form.get("prompt", "modern sustainable interior")
    if upload is None or not upload.filename:
        return jsonify({"error": "Upload a room image in the image field"}), 400
    if not os.environ.get("REPLICATE_API_TOKEN"):
        return jsonify({"error": "REPLICATE_API_TOKEN is not configured"}), 503
    suffix = Path(upload.filename).suffix or ".jpg"
    with tempfile.TemporaryDirectory() as directory:
        source = Path(directory) / f"source{suffix}"
        output = Path(directory) / "redesign.png"
        upload.save(source)
        try:
            redesign_room(source, prompt, output)
        except Exception as error:
            app.logger.exception("Redesign failed")
            return jsonify({"error": str(error)}), 502
        return send_file(output, mimetype="image/png", download_name="fitwell-redesign.png")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "10000")))
