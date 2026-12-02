"""Create a lightweight metadata index from the public MatSynth dataset.

Only metadata columns are requested. The PBR image columns remain on the
Hugging Face Hub and are fetched later for the material selected in the UI.
"""
from __future__ import annotations

import argparse
import json
import os
import urllib.request
from pathlib import Path

from datasets import Image, load_dataset


DATASET = "gvecchio/MatSynth"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--split", default="train")
    parser.add_argument("--upload", action="store_true", help="Upload the generated index to Supabase Storage")
    args = parser.parse_args()

    # Streaming prevents the full dataset from being copied to local disk.
    stream = load_dataset(DATASET, split=args.split, streaming=True)
    # The dataset rows contain embedded 4K images. We only need metadata for
    # the index, so keep image values as lightweight references and prevent
    # datasets from decoding every PBR map during the scan.
    for column in ("basecolor", "diffuse", "displacement", "height", "metallic", "normal", "opacity", "roughness", "specular", "blend_mask"):
        if column in stream.features:
            stream = stream.cast_column(column, Image(decode=False))
    rows = []
    for index, item in enumerate(stream):
        metadata = item.get("metadata") or {}
        rows.append(
            {
                "id": index,
                "name": item.get("name") or metadata.get("name") or f"matsynth-{index}",
                "category": item.get("category") or metadata.get("category") or "misc",
                "tags": metadata.get("tags", []),
                "license": metadata.get("license", ""),
                "source": metadata.get("source", ""),
                "link": metadata.get("link", ""),
                "author": metadata.get("authors", ""),
                "physical_size": metadata.get("physical_size"),
                "maps": [
                    "basecolor", "diffuse", "normal", "height", "roughness",
                    "metallic", "specular", "opacity",
                ],
            }
        )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({"dataset": DATASET, "split": args.split, "materials": rows}, indent=2), encoding="utf-8")
    print(f"wrote {len(rows)} materials to {args.output}")
    if args.upload:
        upload_to_supabase(args.output)


def upload_to_supabase(path: Path) -> None:
    base = os.environ.get("SUPABASE_URL", "").rstrip("/")
    token = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")
    bucket = os.environ.get("SUPABASE_STORAGE_BUCKET", "fitwell-material-cache")
    if not base or not token:
        raise SystemExit("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required for --upload")
    url = f"{base}/storage/v1/object/{bucket}/matsynth/index.json"
    request = urllib.request.Request(url, data=path.read_bytes(), method="POST", headers={
        "Authorization": f"Bearer {token}",
        "apikey": token,
        "Content-Type": "application/json",
        "x-upsert": "true",
    })
    with urllib.request.urlopen(request, timeout=120) as response:
        if response.status >= 300:
            raise SystemExit(f"Supabase upload failed: HTTP {response.status}")
    print(f"uploaded index to {bucket}/matsynth/index.json")


if __name__ == "__main__":
    main()
