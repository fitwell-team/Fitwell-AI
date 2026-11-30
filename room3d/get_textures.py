"""Build the material library the viewer offers (room3d/materials/).

1. Downloads a starter set of seamless CC0 textures from Poly Haven
   (polyhaven.com, fast, small 1K images): wood, marble, stone, tiles,
   concrete, plaster, fabric, brick, terrazzo...
2. Adds any of your own images (vendor swatches!) that you drop into
   room3d/materials/<category>/  -  e.g. materials/wood/oak_natural.jpg
3. Writes materials/materials.json, which the viewer reads.

    python room3d/get_textures.py                 # download + index
    python room3d/get_textures.py --per-class 6   # more of each
    python room3d/get_textures.py --index-only    # just re-index your own images
"""
import argparse
import json
import urllib.request
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
LIB = HERE / "materials"
API = "https://api.polyhaven.com"
UA = {"User-Agent": "Fitwell-room3d/1.0"}
# our category -> words to look for in Poly Haven categories/tags/name
WANTED = {
    "wood": ["wood"], "marble": ["marble"], "stone": ["stone", "rock"], "tiles": ["tiles", "tile"],
    "terrazzo": ["terrazzo"], "concrete": ["concrete"], "plaster": ["plaster", "stucco"],
    "fabric": ["fabric", "cloth", "carpet"], "brick": ["brick"], "leather": ["leather"],
}
TILE_M = {"wood": 1.2, "marble": 1.0, "stone": 0.8, "tiles": 0.6, "terrazzo": 0.8, "concrete": 1.5,
          "plaster": 1.5, "fabric": 0.4, "brick": 1.0, "leather": 0.5}


def get_json(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return json.load(r)


def colour_url(files, res):
    for key in ("Diffuse", "diff", "Color", "col", "albedo"):
        if key in files:
            for r in (res, "1k", "2k"):
                fmt = files[key].get(r, {})
                for ext in ("jpg", "png"):
                    if ext in fmt and "url" in fmt[ext]:
                        return fmt[ext]["url"]
    return None


def download(per_class, res):
    print("Fetching Poly Haven texture list…")
    assets = get_json(f"{API}/assets?t=textures")
    picked = {c: [] for c in WANTED}
    for aid, a in sorted(assets.items(), key=lambda kv: -kv[1].get("download_count", 0)):
        words = " ".join(a.get("categories", []) + a.get("tags", []) + [a.get("name", ""), aid]).lower()
        for cat, keys in WANTED.items():
            if len(picked[cat]) < per_class and any(k in words for k in keys):
                picked[cat].append((aid, a.get("name", aid)))
                break
    for cat, items in picked.items():
        d = LIB / cat
        d.mkdir(parents=True, exist_ok=True)
        for aid, name in items:
            out = d / f"{aid}.jpg"
            if out.exists():
                print(f"{cat:9s} ok   {name}")
                continue
            try:
                url = colour_url(get_json(f"{API}/files/{aid}"), res)
                if not url:
                    print(f"{cat:9s} skip {name} (no colour map)")
                    continue
                tmp = out.with_suffix(".tmp")
                with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                    tmp.write_bytes(r.read())
                Image.open(tmp).convert("RGB").save(out, quality=90)
                tmp.unlink()
                print(f"{cat:9s} got  {name}")
            except Exception as e:
                print(f"{cat:9s} skip {name} ({e})")


def index():
    items = []
    for p in sorted(LIB.rglob("*")):
        if p.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"} or "_thumb" in p.stem:
            continue
        cat = p.parent.name if p.parent != LIB else "other"
        thumb = p.with_name(p.stem + "_thumb.jpg")
        if not thumb.exists():
            im = Image.open(p).convert("RGB")
            im.thumbnail((160, 160))
            im.save(thumb, quality=85)
        items.append({"name": p.stem.replace("_", " ").replace("-", " ").strip().title(), "category": cat,
                      "file": p.relative_to(LIB).as_posix(), "thumb": thumb.relative_to(LIB).as_posix(),
                      "tile_m": TILE_M.get(cat, 0.8)})
    LIB.mkdir(exist_ok=True)
    (LIB / "materials.json").write_text(json.dumps(items, indent=2))
    print(f"Indexed {len(items)} materials -> {LIB / 'materials.json'}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-class", type=int, default=4)
    ap.add_argument("--res", default="1k", help="1k (fast) or 2k (sharper)")
    ap.add_argument("--index-only", action="store_true")
    a = ap.parse_args()
    if not a.index_only:
        download(a.per_class, a.res)
    index()
