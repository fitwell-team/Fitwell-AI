"""Create a lightweight metadata index from the public MatSynth dataset.

Only the metadata columns are read (name, category, metadata). The PBR image columns remain on the
Hugging Face Hub and are fetched later for the material selected in the UI.
"""
from __future__ import annotations

import argparse
import json
import os
import urllib.error
import urllib.request
from pathlib import Path


DATASET = "gvecchio/MatSynth"


META_COLUMNS = ["name", "category", "metadata"]
MAPS = ["basecolor", "diffuse", "normal", "height", "roughness", "metallic", "specular", "opacity"]


def category_names() -> list[str] | None:
    """MatSynth stores category as a class number; get the names from the dataset card."""
    try:
        from datasets import load_dataset_builder
        feature = load_dataset_builder(DATASET).info.features["category"]
        return list(getattr(feature, "names", []) or []) or None
    except Exception as error:  # noqa: BLE001 - names are a nice-to-have
        print(f"could not read category names: {error}")
        return None


def row(index: int, name, category, metadata, names) -> dict:
    metadata = metadata or {}
    if isinstance(category, int) and names and 0 <= category < len(names):
        category = names[category]
    return {
        "id": index,
        "name": name or metadata.get("name") or f"matsynth-{index}",
        "category": category if category not in (None, "") else metadata.get("category", "misc"),
        "tags": metadata.get("tags", []),
        "license": metadata.get("license", ""),
        "source": metadata.get("source", ""),
        "link": metadata.get("link", ""),
        "author": metadata.get("authors", ""),
        "physical_size": metadata.get("physical_size"),
        "maps": MAPS,
    }


def rows_from_parquet(split: str) -> list[dict]:
    """Read only the metadata columns of each Parquet shard.

    Parquet stores columns separately, so this fetches a few MB of metadata
    instead of the ~433 GB of embedded 4K images.
    """
    import pyarrow.parquet as pq
    from huggingface_hub import HfFileSystem

    fs = HfFileSystem()
    files = sorted(f for f in fs.glob(f"datasets/{DATASET}/**/*.parquet")
                   if f.rsplit("/", 1)[-1].startswith(f"{split}-") or f"/{split}/" in f)
    if not files:
        raise RuntimeError(f"no {split} Parquet files found")
    names, rows = category_names(), []
    for n, path in enumerate(files, 1):
        with fs.open(path, "rb") as handle:
            shard = pq.ParquetFile(handle)
            cols = [c for c in META_COLUMNS if c in shard.schema_arrow.names]
            table = shard.read(columns=cols).to_pylist()
        for item in table:
            rows.append(row(len(rows), item.get("name"), item.get("category"), item.get("metadata"), names))
        print(f"[{n}/{len(files)}] {path.rsplit('/', 1)[-1]}: {len(rows)} materials so far", flush=True)
    return rows


def rows_from_stream(split: str) -> list[dict]:
    """Fallback: stream rows with the image columns left undecoded (slow: images are still downloaded)."""
    from datasets import Image, load_dataset

    stream = load_dataset(DATASET, split=split, streaming=True)
    for column in ("basecolor", "diffuse", "displacement", "height", "metallic", "normal", "opacity", "roughness", "specular", "blend_mask"):
        if column in stream.features:
            stream = stream.cast_column(column, Image(decode=False))
    feature = stream.features.get("category")
    names = list(getattr(feature, "names", []) or []) or None
    return [row(i, item.get("name"), item.get("category"), item.get("metadata"), names) for i, item in enumerate(stream)]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    parser.add_argument("--split", default="train")
    parser.add_argument("--upload", action="store_true", help="Upload the generated index to Supabase Storage")
    parser.add_argument("--upload-only", type=Path, help="Upload an index that was already built, without rebuilding it")
    args = parser.parse_args()

    if args.upload_only:
        upload_to_supabase(args.upload_only)
        return
    if not args.output:
        parser.error("--output is required")

    try:
        rows = rows_from_parquet(args.split)
    except Exception as error:  # noqa: BLE001
        print(f"metadata-only read failed ({error}); falling back to streaming")
        rows = rows_from_stream(args.split)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({"dataset": DATASET, "split": args.split, "materials": rows}, indent=2), encoding="utf-8")
    licences: dict[str, int] = {}
    for r in rows:
        licences[r["license"] or "unknown"] = licences.get(r["license"] or "unknown", 0) + 1
    print(f"wrote {len(rows)} materials to {args.output} · licences: {licences}")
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
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            if response.status >= 300:
                raise SystemExit(f"Supabase upload failed: HTTP {response.status}")
    except urllib.error.HTTPError as error:
        # show Supabase's own reason (e.g. "Bucket not found", "Invalid Compact JWS")
        detail = error.read().decode("utf-8", "replace")[:500]
        raise SystemExit(f"Supabase upload to bucket '{bucket}' failed: HTTP {error.code} {detail}\n"
                         "Check that the bucket exists, SUPABASE_SERVICE_ROLE_KEY is the service_role key "
                         "and SUPABASE_URL is just https://<project>.supabase.co")
    print(f"uploaded index to {bucket}/matsynth/index.json")


if __name__ == "__main__":
    main()
