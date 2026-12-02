"""Build and upload a curated MatSynth PBR library.

The source dataset stays on Hugging Face. This job copies only interior-design
materials, all available PBR maps, and a small preview into Supabase Storage.
It stops at --max-bytes so the external cache remains bounded.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import urllib.request
import urllib.error
import urllib.parse
from pathlib import Path

from datasets import Image, load_dataset
from PIL import Image as PILImage

DATASET = "gvecchio/MatSynth"
MAPS = ("basecolor", "diffuse", "normal", "height", "roughness", "metallic", "specular", "opacity")
KEYWORDS = ("wood", "oak", "walnut", "marble", "stone", "granite", "concrete", "cement", "tile", "ceramic", "porcelain", "plaster", "paint", "fabric", "textile", "linen", "leather", "metal", "steel", "aluminium", "aluminum", "glass", "terrazzo", "brick")


def slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(value).lower()).strip("-")[:90] or "material"


def wanted(item: dict) -> bool:
    text = " ".join(str(item.get(k, "")) for k in ("name", "category", "metadata")).lower()
    return any(word in text for word in KEYWORDS)


def image_bytes(value) -> bytes | None:
    if value is None:
        return None
    if isinstance(value, PILImage.Image):
        out = io.BytesIO(); value.save(out, format="PNG"); return out.getvalue()
    if isinstance(value, dict):
        if value.get("bytes"):
            return value["bytes"]
        if value.get("path") and Path(value["path"]).is_file():
            return Path(value["path"]).read_bytes()
    return None


def upload(base: str, token: str, bucket: str, key: str, data: bytes, content_type: str) -> None:
    url = f"{base.rstrip('/')}/storage/v1/object/{urllib.parse.quote(bucket, safe='')}/{urllib.parse.quote(key, safe='/')}"
    req = urllib.request.Request(url, data=data, method="POST", headers={
        "Authorization": f"Bearer {token}", "apikey": token,
        "Content-Type": content_type, "x-upsert": "true",
    })
    try:
        with urllib.request.urlopen(req, timeout=180) as response:
            if response.status >= 300:
                raise RuntimeError(f"upload failed for {key}: HTTP {response.status}")
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace")[:1000]
        raise RuntimeError(f"Supabase rejected {key}: HTTP {error.code}: {detail}. Check that bucket '{bucket}' exists and the service-role key belongs to this project.") from error


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-bytes", type=int, default=4_000_000_000)
    parser.add_argument("--output", type=Path, default=Path("matsynth_subset_manifest.json"))
    args = parser.parse_args()
    base, token = os.environ.get("SUPABASE_URL", ""), os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")
    bucket = os.environ.get("SUPABASE_STORAGE_BUCKET", "fitwell-material-cache")
    if not base or not token:
        raise SystemExit("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required")

    stream = load_dataset(DATASET, split="train", streaming=True)
    for column in MAPS:
        if column in stream.features:
            stream = stream.cast_column(column, Image(decode=True))
    manifest, used, selected = [], 0, 0
    for index, item in enumerate(stream):
        if not wanted(item):
            continue
        metadata = item.get("metadata") or {}
        name = item.get("name") or metadata.get("name") or f"matsynth-{index}"
        material_id, maps = f"{index}-{slug(name)}", {}
        files = []
        for map_name in MAPS:
            data = image_bytes(item.get(map_name))
            if not data or used + len(data) > args.max_bytes:
                continue
            ext, content_type = "png", "image/png"
            key = f"matsynth-pbr/{material_id}/{map_name}.{ext}"
            upload(base, token, bucket, key, data, content_type)
            used += len(data); files.append(map_name); maps[map_name] = key
        preview = image_bytes(item.get("basecolor") or item.get("diffuse"))
        if preview and used + len(preview) <= args.max_bytes:
            key = f"matsynth-pbr/{material_id}/preview.png"
            upload(base, token, bucket, key, preview, "image/png")
            used += len(preview); maps["preview"] = key
        if files:
            manifest.append({"id": material_id, "name": name, "category": item.get("category", "misc"), "license": metadata.get("license", ""), "source": metadata.get("source", ""), "maps": maps})
            selected += 1
        if used >= args.max_bytes:
            break
        if selected and selected % 25 == 0:
            print(f"selected={selected} bytes={used}", flush=True)
    args.output.write_text(json.dumps({"dataset": DATASET, "max_bytes": args.max_bytes, "bytes": used, "materials": manifest}, indent=2), encoding="utf-8")
    upload(base, token, bucket, "matsynth-pbr/manifest.json", args.output.read_bytes(), "application/json")
    print(f"uploaded {selected} materials and {used} bytes to {bucket}")


if __name__ == "__main__":
    main()
