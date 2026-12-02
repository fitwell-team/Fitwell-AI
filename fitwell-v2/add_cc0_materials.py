"""Add CC0 textures (ambientCG / Poly Haven) to data/materials.xlsx so wood, marble etc. exist in the catalogue.
Run from the fitwell-v2 folder:   python add_cc0_materials.py                (looks for a folder with cc0/ambientcg/polyhaven in its name)
                                  python add_cc0_materials.py --folder "C:\\path\\to\\textures"
Understands: ambientCG zips or *_Color.jpg files, Poly Haven *_diff_*.jpg files, and plain pictures named like 'generic_oak.jpg'.
Needs: pip install pillow openpyxl"""
import argparse, io, os, re, sys, zipfile
from pathlib import Path
from PIL import Image
import openpyxl
from openpyxl.styles import Font

DATA = Path("data"); OUT_DIR = DATA / "swatches"
COLOUR = re.compile(r"(?i)[_-](color|colour|diff|diffuse|albedo|basecolor|base_color)(_\w+)?\.(jpg|jpeg|png)$")
OTHER_MAPS = re.compile(r"(?i)(normal|nor_|rough|disp|height|bump|_ao|ambientocclusion|metalness|opacity|_arm|_gl|_dx|specular)")
IMG = (".jpg", ".jpeg", ".png", ".webp")
KINDS = [("marble","stone"),("granite","stone"),("slate","stone"),("sandstone","stone"),("rock","stone"),("stone","stone"),
 ("wood","wood"),("oak","wood"),("walnut","wood"),("plank","wood"),("parquet","wood"),("timber","wood"),("bamboo","wood"),("veneer","wood"),
 ("brick","brick"),("concrete","concrete"),("cement","concrete"),("tile","ceramic"),("ceramic","ceramic"),("porcelain","ceramic"),
 ("metal","metal"),("steel","metal"),("brass","metal"),("copper","metal"),("alumin","metal"),("glass","glass"),
 ("fabric","fabric"),("leather","fabric"),("carpet","fabric"),("rug","fabric"),("plaster","plaster"),("paint","plaster"),("stucco","plaster"),
 ("plastic","plastic"),("rubber","plastic"),("cork","insulation")]
PROP = {"wood":"wood","stone":"stone","brick":"brick","concrete":"concrete","metal":"metal","glass":"glass","ceramic":"ceramic_tile","plaster":"paint","fabric":"fabric","plastic":"plastic"}

def find_folder():
    hints = ("cc0", "ambientcg", "polyhaven", "poly_haven", "poly haven")
    for base in (Path.cwd(), Path.cwd().parent):
        for root, dirs, _ in os.walk(base):
            if Path(root).relative_to(base).parts.__len__() > 3: dirs[:] = []; continue
            dirs[:] = [d for d in dirs if d not in (".git", "node_modules", "__pycache__", "swatches")]
            for d in dirs:
                if any(h in d.lower() for h in hints): return Path(root) / d
    return None

def kind_of(name):
    n = name.lower()
    return next((k for key, k in KINDS if key in n), None)

def pretty(stem):
    s = re.sub(r"(?i)[_-]?(\d+k)([_-](jpg|png))?|[_-](color|colour|diff|diffuse|albedo|basecolor)\b.*$", "", stem)
    s = re.sub(r"([a-z])(\d)", r"\1 \2", re.sub(r"[_-]+", " ", s)).strip()
    return " ".join(w.capitalize() for w in s.split())

def collect(folder):
    items = {}
    for p in sorted(folder.rglob("*")):
        if not p.is_file() or "swatches" in p.parts: continue
        if p.suffix.lower() == ".zip":
            try:
                z = zipfile.ZipFile(p); picks = [n for n in z.namelist() if COLOUR.search(n)]
                if picks: items.setdefault(p.stem, (z.read(max(picks, key=lambda n: z.getinfo(n).file_size)), "zip"))
            except zipfile.BadZipFile: print("  skipped bad zip", p.name)
        elif p.suffix.lower() in IMG:
            if COLOUR.search(p.name): items.setdefault(COLOUR.sub("", p.name), (p.read_bytes(), p.name))
            elif not OTHER_MAPS.search(p.name): items.setdefault(p.stem, (p.read_bytes(), p.name))
    return items

def provider(asset_id, src):
    if re.search(r"(?i)_diff", src) or (re.match(r"^[a-z0-9_]+$", asset_id) and "_" in asset_id and not re.search(r"\d{3}", asset_id)): return "Poly Haven", f"https://polyhaven.com/a/{re.sub(r'(?i)_?\\d+k.*$', '', asset_id)}"
    if re.match(r"^[A-Za-z]+\d{3}", asset_id): return "ambientCG", f"https://ambientcg.com/view?id={re.match(r'^[A-Za-z]+\d{3}[A-Za-z]*', asset_id).group(0)}"
    return "CC0 texture library", None

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--folder"); ap.add_argument("--all", action="store_true", help="also add textures whose material type is unknown (category 'other')")
    a = ap.parse_args()
    if not (DATA / "materials.xlsx").is_file(): sys.exit("Run this from the fitwell-v2 folder (data/materials.xlsx not found).")
    folder = Path(a.folder) if a.folder else find_folder()
    if not folder or not folder.is_dir(): sys.exit("Could not find your CC0 texture folder. Run again with --folder \"C:\\path\\to\\textures\"")
    print("Reading textures from", folder.resolve())
    items = collect(folder)
    if not items: sys.exit("No colour/diffuse pictures found there. Download ambientCG '1K-JPG' zips or Poly Haven 'Diffuse' 1k JPGs.")
    props = {}
    pf = DATA / "material_properties.xlsx"
    if pf.is_file():
        ws = openpyxl.load_workbook(pf, data_only=True)["material_properties"]; h = [c.value for c in ws[1]]
        for r in ws.iter_rows(min_row=2, values_only=True): props[str(r[0]).lower()] = dict(zip(h, r))
    wb = openpyxl.load_workbook(DATA / "materials.xlsx"); ws = wb["materials"]
    head = [c.value for c in ws[1]]; col = {n: i + 1 for i, n in enumerate(head)}
    existing = {str(ws.cell(r, 1).value).lower() for r in range(2, ws.max_row + 1) if ws.cell(r, 1).value}
    last = max(r for r in range(2, ws.max_row + 2) if r == 2 or ws.cell(r - 1, 1).value) if ws.max_row > 1 else 1
    OUT_DIR.mkdir(exist_ok=True); added = []; skipped = []
    for asset_id, (raw, src) in items.items():
        kind = kind_of(asset_id) or ("other" if a.all else None)
        if not kind: skipped.append(asset_id); continue
        name = pretty(asset_id) + " (CC0 texture)"
        if name.lower() in existing: continue
        im = Image.open(io.BytesIO(raw)).convert("RGB"); im.thumbnail((512, 512))
        fn = "swatches/cc0_" + re.sub(r"[^a-z0-9]+", "_", asset_id.lower()).strip("_") + ".jpg"; im.save(DATA / fn, "JPEG", quality=85)
        prov, url = provider(asset_id, src)
        pk = "marble" if "marble" in asset_id.lower() else PROP.get(kind); pr = props.get(pk or "", {})
        spec = f"CC0 texture (public domain), generic reference swatch, not a vendor product. Source: {prov}."
        gwp = None
        if pr.get("matched_record"):
            spec += f" OEKOBAUDAT (A1-A3): {pr['matched_record']}, {pr['gwp_a1a3_value']} {pr['gwp_unit']}. Source: {pr.get('source_url')}"
            if str(pr.get("gwp_unit", "")).endswith("per m2"): gwp = pr["gwp_a1a3_value"]
        row = {"name": name, "category": kind, "vendor": f"{prov} (CC0)", "vendor_url": url, "gwp_kgco2e_m2": gwp, "image": fn, "specs": spec}
        last += 1
        for k, v in row.items():
            if k in col: c = ws.cell(last, col[k], v); c.font = Font(name="Arial")
        added.append((last, kind, name)); existing.add(name.lower())
    filled = 0
    for r in range(2, ws.max_row + 1):   # give the generic reference rows a swatch too
        if ws.cell(r, col["vendor"]).value == "Generic (no vendor)" and not ws.cell(r, col["image"]).value:
            pool = [x for x in added if x[1] == ws.cell(r, col["category"]).value]
            word = str(ws.cell(r, 1).value).split()[0].lower()
            pick = next((x for x in pool if word in x[2].lower()), pool[0] if pool else None)
            if pick: ws.cell(r, col["image"], ws.cell(pick[0], col["image"]).value); filled += 1
    wb.save(DATA / "materials.xlsx"); (DATA / "feats.npy").unlink(missing_ok=True)
    print(f"Added {len(added)} CC0 materials; gave {filled} generic rows a swatch; skipped (unknown material type): {skipped or 'none'}")
    for _, k, n in added: print(f"  {k:9s} {n}")
    print("Restart the app (Ctrl+C, then python fitwell_app.py) and refresh with Ctrl+Shift+R.")

if __name__ == "__main__": main()
