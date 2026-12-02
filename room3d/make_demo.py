"""Fitwell room3d · pack a static demo for the website (no Python needed to view it).

    python room3d/make_demo.py                      # all built rooms
    python room3d/make_demo.py living_room sample_plan
    python room3d/make_demo.py --web living_room   # also copy into the website: docs/room3d/ and web/public/room3d-demo/

Writes room3d/demo_site/ (and demo_site.zip):
    index.html                 -> opens the viewer
    viewer/index.html          -> click surfaces, Fitwell matches + passports, change materials
    materials/                 -> texture library (with thumbnails)
    outputs/rooms.json         -> list of rooms in the demo
    outputs/<room>/            -> room.glb, surfaces.json, photo.jpg, ids.png
    data/vendor_catalog.json   -> regional vendors (from data/build_vendor_catalog.py)
Host the folder as static files (website public/ folder, GitHub Pages, Vercel…).
The touch-up brush cannot save on a static site (it needs serve.py); everything else works.
"""
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "outputs"
DEMO = HERE / "demo_site"
KEEP = ["room.glb", "surfaces.json", "photo.jpg", "ids.png"]

args = sys.argv[1:]
to_web = "--web" in args
args = [a for a in args if a != "--web"]
rooms = args or sorted(p.parent.name for p in OUT.glob("*/room.glb"))
if not rooms:
    sys.exit("No built rooms in room3d/outputs. Run build_room.py (and fitwell_match.py) first.")

if DEMO.exists():
    shutil.rmtree(DEMO)
(DEMO / "outputs").mkdir(parents=True)
shutil.copytree(HERE / "viewer", DEMO / "viewer")
shutil.copytree(HERE / "materials", DEMO / "materials")
catalog = HERE.parent / "data" / "vendor_catalog.json"   # "Vendors near you" in the viewer
if catalog.exists():
    (DEMO / "data").mkdir()
    shutil.copy2(catalog, DEMO / "data" / catalog.name)
else:
    print("   no data/vendor_catalog.json: run python data/build_vendor_catalog.py for the vendor panel")

done = []
for r in rooms:
    src = OUT / r
    if not (src / "room.glb").exists():
        print(f"   skip {r}: not built")
        continue
    dst = DEMO / "outputs" / r
    dst.mkdir()
    for f in KEEP:
        if (src / f).exists():
            shutil.copy2(src / f, dst / f)
    info = json.loads((src / "surfaces.json").read_text())
    has_fw = sum(1 for s in info.get("surfaces", []) if s.get("fitwell"))
    print(f"   {r:30s} {len(info.get('surfaces', []))} surfaces, {has_fw} with Fitwell matches")
    done.append(r)

(DEMO / "outputs" / "rooms.json").write_text(json.dumps(done, indent=2))
(DEMO / "index.html").write_text(
    '<!DOCTYPE html><meta charset="utf-8"><title>Fitwell Room 3D demo</title>'
    '<meta http-equiv="refresh" content="0; url=viewer/"><a href="viewer/">Open the Fitwell Room 3D demo</a>\n')
(DEMO / "README.txt").write_text(
    "Fitwell Room 3D demo (static)\n\n"
    "Put this whole folder in the website's public files, e.g. Next.js: public/room3d-demo/\n"
    "Then link to /room3d-demo/viewer/index.html  or embed it:\n"
    '  <iframe src="/room3d-demo/viewer/index.html?room=living_room" allow="fullscreen; geolocation" style="width:100%;height:80vh;border:0"></iframe>\n\n'
    "Rooms: " + ", ".join(done) + "\n"
    "Works: pick a room, hover/click surfaces, Fitwell matches + material passport, change materials,\n"
    "       vendors near you (location + radius) with vendor passports and similar products,\n"
    "       apply to all walls / whole sofa, save image.\n"
    "Needs serve.py (not on a static site): touch-up brush Save, uploading new photos or plans.\n")
shutil.make_archive(str(DEMO), "zip", DEMO)
size = (HERE / "demo_site.zip").stat().st_size / 1e6
print(f"Done: {len(done)} rooms -> {DEMO}  and demo_site.zip ({size:.1f} MB)")
if to_web:
    # docs/room3d/      -> Samiha's site (GitHub Pages / Render fitwell-site): ./room3d/viewer/
    # web/public/room3d-demo/ -> the Next.js site's /room page
    for dest in (HERE.parent / "docs" / "room3d", HERE.parent / "web" / "public" / "room3d-demo"):
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(DEMO, dest)
        print(f"Copied to {dest}")
