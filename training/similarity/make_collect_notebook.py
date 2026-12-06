"""Writes collect_material_photos.ipynb: downloads openly licensed real photos for each Fitwell material
into one folder per material (Openverse + Wikimedia Commons), with a credits file and an overview sheet.
Run: python training/similarity/make_collect_notebook.py"""
import json, pathlib

MATERIALS = {
    # folder: search phrases (the first ones matter most)
    "wood_oak_planks": ["oak floor planks", "oak wood flooring interior", "light wood floor living room"],
    "wood_oak_herringbone": ["herringbone parquet floor", "chevron parquet", "herringbone wood floor"],
    "wood_dark_walnut": ["walnut wood floor", "dark wood floor interior", "dark hardwood floor"],
    "wood_whitewashed": ["whitewashed wood floor", "white oiled oak floor", "limed oak floor"],
    "panel_fluted": ["fluted wood panel wall", "reeded wall panel", "fluted wall interior"],
    "panel_slatted": ["wood slat wall", "slatted wood wall panel", "acoustic wood slats wall"],
    "panel_wainscot": ["wainscoting wall", "boiserie wall panels", "wall panelling painted"],
    "marble_white_veined": ["carrara marble", "calacatta marble", "white marble texture veins"],
    "marble_dark": ["nero marquina marble", "black marble veins", "green marble"],
    "stone_travertine": ["travertine", "travertine floor", "travertine wall"],
    "stone_limestone": ["limestone floor tiles", "limestone wall texture", "honed limestone"],
    "stone_slate": ["slate floor", "slate tiles", "slate stone texture"],
    "terrazzo_small_chip": ["terrazzo floor", "terrazzo texture", "terrazzo tiles"],
    "terrazzo_large_chip": ["venetian terrazzo", "large chip terrazzo", "colourful terrazzo floor"],
    "concrete_polished": ["polished concrete floor", "concrete floor interior", "polished cement floor"],
    "microcement": ["microcement", "microcement bathroom", "micro cement wall"],
    "concrete_raw": ["raw concrete wall", "board formed concrete", "exposed concrete wall"],
    "plaster_lime": ["lime plaster wall", "tadelakt", "limewash wall"],
    "plaster_venetian": ["venetian plaster", "stucco veneziano", "polished plaster wall"],
    "paint_matte": ["painted wall interior", "plain painted wall", "matte paint wall"],
    "zellige": ["zellige tiles", "moroccan zellige", "zellige wall"],
    "tile_subway": ["subway tiles", "metro tiles kitchen", "white subway tile wall"],
    "tile_long_stack": ["stack bond tiles", "vertical stacked tiles", "long rectangular tiles wall"],
    "tile_hexagon": ["hexagon tiles", "hexagonal floor tiles", "hex tile bathroom"],
    "tile_encaustic": ["encaustic tiles", "hydraulic tiles", "cement tiles patterned floor"],
    "porcelain_marble_look": ["marble effect porcelain tiles", "large marble tiles floor", "porcelain tile marble look"],
    "porcelain_wood_look": ["wood look tiles", "wood effect porcelain", "wood look ceramic floor"],
    "terracotta_floor": ["terracotta floor tiles", "terracotta tiles", "cotto floor"],
    "brick_wall": ["exposed brick wall interior", "brick wall", "red brick wall texture"],
    "brick_floor": ["brick floor", "herringbone brick floor", "brick paving interior"],
    "cork": ["cork floor", "cork wall", "cork texture"],
}

CELLS = []
def md(s): CELLS.append(("markdown", s.strip("\n")))
def code(s): CELLS.append(("code", s.strip("\n")))

md("""
# Fitwell: collect real photos for each material

Downloads **openly licensed** photos (Creative Commons / public domain) for 31 interior materials from **Openverse** and **Wikimedia Commons**, into one folder per material, with:
- `credits.csv` in each folder (title, author, licence, link): keep it, CC BY photos need credit;
- `_overview.jpg`: a numbered contact sheet, so you can see quickly which photos are wrong.

**How to run:** no GPU needed. Runtime → Run all. About 20–40 minutes.
**Then:** open each `_overview.jpg`, delete the wrong photos (the search is not perfect), and download `fitwell_material_photos.zip` at the end.
Only for training and testing the Fitwell model: these photos are not shown on the website.
""")

code("MATERIALS = " + json.dumps(MATERIALS, indent=1) + """
PER_MATERIAL = 40      # downloaded per material; after you delete the wrong ones, ~25 should be left
MIN_SIDE = 400         # skip tiny images
OUT = '/content/fitwell_material_photos'
""")

code(r"""
import os, io, csv, json, time, re, hashlib, urllib.request, urllib.parse
from PIL import Image, ImageDraw
UA = {'User-Agent': 'FitwellStudentProject/1.0 (IAAC Barcelona; material recognition research)'}
def get(url, timeout=30):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()

def openverse(q, n=20):
    # Creative Commons images; anonymous use allows 20 per page
    u = 'https://api.openverse.org/v1/images/?' + urllib.parse.urlencode({'q': q, 'page_size': 20, 'license_type': 'all-cc', 'mature': 'false'})
    try: js = json.loads(get(u))
    except Exception as e: print('   openverse', q, e); return []
    return [dict(url=r['url'], title=r.get('title') or '', author=r.get('creator') or '', license=f"{r.get('license','')} {r.get('license_version','')}".strip(),
                 link=r.get('foreign_landing_url') or r['url'], src='Openverse') for r in js.get('results', [])][:n]

def commons(q, n=20):
    u = 'https://commons.wikimedia.org/w/api.php?' + urllib.parse.urlencode({'action': 'query', 'format': 'json', 'generator': 'search', 'gsrnamespace': 6,
        'gsrsearch': q + ' filetype:bitmap', 'gsrlimit': n, 'prop': 'imageinfo', 'iiprop': 'url|extmetadata', 'iiurlwidth': 1280})
    try: js = json.loads(get(u))
    except Exception as e: print('   commons', q, e); return []
    out = []
    for p in (js.get('query', {}).get('pages', {}) or {}).values():
        ii = (p.get('imageinfo') or [{}])[0]; md = ii.get('extmetadata', {})
        lic = md.get('LicenseShortName', {}).get('value', '')
        if not re.search(r'CC|Public domain|PD', lic, re.I): continue
        out.append(dict(url=ii.get('thumburl') or ii.get('url'), title=p.get('title', ''), author=re.sub('<[^>]+>', '', md.get('Artist', {}).get('value', '')),
                        license=lic, link=ii.get('descriptionurl', ''), src='Wikimedia Commons'))
    return out
""")

code(r"""
os.makedirs(OUT, exist_ok=True); seen = set(); summary = {}
for folder, queries in MATERIALS.items():
    d = f'{OUT}/{folder}'; os.makedirs(d, exist_ok=True); rows = []; k = 0
    cands = []
    for q in queries:
        cands += openverse(q); time.sleep(1.2); cands += commons(q); time.sleep(0.5)
    for c in cands:
        if k >= PER_MATERIAL: break
        if not c['url'] or c['url'] in seen: continue
        seen.add(c['url'])
        try:
            im = Image.open(io.BytesIO(get(c['url'], 40))).convert('RGB')
            if min(im.size) < MIN_SIDE: continue
            h = hashlib.md5(im.resize((16, 16)).tobytes()).hexdigest()
            if h in seen: continue
            seen.add(h); im.thumbnail((1280, 1280)); k += 1
            name = f'{k:02d}.jpg'; im.save(f'{d}/{name}', quality=90)
            rows.append(dict(file=name, **{x: c[x] for x in ('title', 'author', 'license', 'link', 'src')}))
        except Exception as e:
            continue
    with open(f'{d}/credits.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['file', 'title', 'author', 'license', 'link', 'src']); w.writeheader(); w.writerows(rows)
    summary[folder] = k; print(f'{folder:24s} {k} photos')
""")

code(r"""
# A numbered overview sheet per folder: open it, note the wrong numbers, delete those files
for folder in MATERIALS:
    d = f'{OUT}/{folder}'; fs = sorted(f for f in os.listdir(d) if f.endswith('.jpg') and not f.startswith('_'))
    if not fs: continue
    W, cols = 220, 8; rows = (len(fs) + cols - 1) // cols
    sheet = Image.new('RGB', (W * cols, W * rows + 40), 'white'); dr = ImageDraw.Draw(sheet)
    dr.text((10, 10), f'{folder}  ({len(fs)} photos)', fill='black')
    for i, f in enumerate(fs):
        im = Image.open(f'{d}/{f}'); im.thumbnail((W - 6, W - 6)); x, y = (i % cols) * W, 40 + (i // cols) * W
        sheet.paste(im, (x + 3, y + 3)); dr.rectangle([x + 3, y + 3, x + 38, y + 22], fill='black'); dr.text((x + 8, y + 6), f[:2], fill='white')
    sheet.save(f'{d}/_overview.jpg', quality=85)
print('Overview sheets ready. Open the folder panel on the left: fitwell_material_photos/<material>/_overview.jpg')
print(summary)
""")

md("""
## Check and delete the wrong photos
For each material, open `_overview.jpg` (double-click in the Files panel), note the numbers of photos that are **not** that material, or where it covers less than about a third of the photo, and delete those files.
You can also do this on your laptop after downloading the zip.

Then run the last cell to zip everything.
""")

code(r"""
import shutil
shutil.make_archive('/content/fitwell_material_photos', 'zip', OUT)
print(os.path.getsize('/content/fitwell_material_photos.zip') // 1_000_000, 'MB')
try:
    from google.colab import files; files.download('/content/fitwell_material_photos.zip')
except Exception: print('Download /content/fitwell_material_photos.zip from the Files panel')
""")


def build():
    nb = {"nbformat": 4, "nbformat_minor": 5,
          "metadata": {"colab": {"provenance": []}, "kernelspec": {"name": "python3", "display_name": "Python 3"},
                       "language_info": {"name": "python"}}, "cells": []}
    for k, (kind, src) in enumerate(CELLS):
        cell = {"cell_type": kind, "metadata": {}, "source": src.splitlines(keepends=True), "id": f"c{k}"}
        if kind == "code": cell.update(execution_count=None, outputs=[])
        nb["cells"].append(cell)
    p = pathlib.Path(__file__).with_name("collect_material_photos.ipynb")
    p.write_text(json.dumps(nb, indent=1)); print("wrote", p)


if __name__ == "__main__":
    build()
