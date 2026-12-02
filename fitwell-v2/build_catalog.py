"""Build data/materials.xlsx from your vendor catalogue + the OEKOBAUDAT download.

Run from the fitwell-v2 folder:    python build_catalog.py          (add --shrink to resize swatch images, --no-oeko to skip the OEKOBAUDAT name match)
Inputs:
  data/vendor_catalogue.xlsx (or .csv)   your vendor catalogue as a spreadsheet; one sheet per vendor is fine
  OEKOBAUDAT CSV (optional)              anywhere inside ../datasets/oekobaudat, or in data/
Output: data/materials.xlsx   (the previous one is saved as materials_backup.xlsx)
"""
import difflib, re, shutil, sys
from collections import Counter, defaultdict
from pathlib import Path
import pandas as pd

HERE = Path(__file__).parent
DATA = HERE / "data"
OUT_COLS = ["name", "category", "vendor", "vendor_url", "price_eur_m2", "gwp_kgco2e_m2", "country", "city",
            "lat", "lon", "image", "lead_time_days", "specs"]
# If auto-detection picks the wrong OEKOBAUDAT column, type the exact column names here:
OEKO_NAME_COL = OEKO_GWP_COL = OEKO_UNIT_COL = None
MIN_SCORE = 0.55

ALIASES = {   # your catalogue's column headings -> our columns (anything else goes into "specs")
    "name": ["name", "product", "product name", "item", "description", "material", "produkt", "producto"],
    "category": ["category", "type", "material type", "group", "categoria", "kategorie"],
    "vendor": ["vendor", "supplier", "manufacturer", "brand", "company", "hersteller", "fabricante", "proveedor"],
    "vendor_url": ["url", "link", "website", "web", "vendor url", "vendor_url"],
    "price_eur_m2": ["price", "price eur m2", "price_eur_m2", "eur m2", "precio", "preis", "price per m2"],
    "gwp_kgco2e_m2": ["gwp", "gwp_kgco2e_m2", "co2", "carbon", "embodied carbon"],
    "country": ["country", "pais", "land"], "city": ["city", "ciudad", "stadt", "location"],
    "lat": ["lat", "latitude"], "lon": ["lon", "lng", "longitude"],
    "image": ["image", "swatch", "photo", "picture", "image file", "imagen"],
    "lead_time_days": ["lead time", "lead_time_days", "delivery days", "delivery time"],
    "specs": ["specs", "specifications", "notes", "technical data"],
}
TAXONOMY = {"wood": ["wood", "timber", "plywood", "bamboo", "parquet", "oak", "pine", "osb", "mdf", "glulam", "laminated timber"], "brick": ["brick"],
            "concrete": ["concrete", "cement"], "stone": ["stone", "granite", "marble", "slate", "sandstone"],
            "metal": ["metal", "steel", "aluminium", "aluminum", "copper", "brass", "zinc"], "glass": ["glass"],
            "ceramic": ["tile", "ceramic", "porcelain"], "plaster": ["plaster", "stucco", "gypsum", "render", "paint", "coating", "lacquer", "varnish"],
            "fabric": ["fabric", "carpet", "textile", "wool", "leather", "linen"],
            "plastic": ["plastic", "rubber", "vinyl", "laminate", "pvc"], "insulation": ["insulation", "foam", "cork"]}
CITY = {"barcelona": (41.39, 2.17), "madrid": (40.42, -3.70), "valencia": (39.47, -0.38), "girona": (41.98, 2.82),
        "tarragona": (41.12, 1.25), "zaragoza": (41.65, -0.89), "bilbao": (43.26, -2.93), "seville": (37.39, -5.98),
        "lisbon": (38.72, -9.14), "porto": (41.15, -8.61), "paris": (48.86, 2.35), "lyon": (45.76, 4.84),
        "berlin": (52.52, 13.40), "munich": (48.14, 11.58), "hamburg": (53.55, 9.99), "milan": (45.46, 9.19),
        "rotterdam": (51.92, 4.48), "vienna": (48.21, 16.37), "zurich": (47.38, 8.54), "copenhagen": (55.68, 12.57)}

def norm(s): return re.sub(r"[^a-z0-9 ]", " ", str(s).lower()).strip()
def category_of(name):
    n = norm(name); sc = {c: sum(k in n for k in ks) for c, ks in TAXONOMY.items()}
    best = max(sc, key=sc.get); return best if sc[best] else "other"

def read_any(p):
    if p.suffix.lower() in (".xlsx", ".xlsm"):
        frames = []
        for sheet, d in pd.read_excel(p, sheet_name=None).items():
            d = d.copy(); d["_sheet"] = sheet; frames.append(d)
        return pd.concat(frames, ignore_index=True)
    for enc in ("utf-8-sig", "latin-1"):
        try: return pd.read_csv(p, sep=None, engine="python", encoding=enc)
        except UnicodeDecodeError: continue
    raise ValueError(f"cannot read {p}")

def load_vendor():
    found = sorted(DATA.glob("vendor_catalogue.*"))
    if not found: sys.exit("Put your vendor catalogue in data/vendor_catalogue.xlsx (or .csv) first.")
    raw = read_any(found[0]); colmap = {}
    for c in raw.columns:
        for canon, names in ALIASES.items():
            if norm(c) in names and canon not in colmap.values(): colmap[c] = canon; break
    extra = [c for c in raw.columns if c not in colmap and c != "_sheet"]
    print("Matched columns:", {c: v for c, v in colmap.items()}); print("Added to specs:", extra or "none")
    df = pd.DataFrame({canon: raw[c] for c, canon in colmap.items()})
    for c in OUT_COLS:
        if c not in df: df[c] = None
    if df["vendor"].isna().all(): df["vendor"] = raw["_sheet"]      # sheet name = vendor
    ex = raw.apply(lambda r: "; ".join(f"{c}: {r[c]}" for c in extra if pd.notna(r[c]) and str(r[c]).strip()), axis=1)
    df["specs"] = [f"{a}; {b}".strip("; ") if isinstance(a, str) else b for a, b in zip(df["specs"], ex)]
    df = df[df["name"].notna() & (df["name"].astype(str).str.strip() != "")].reset_index(drop=True)
    df["category"] = [c if isinstance(c, str) and c.strip() else category_of(n) for c, n in zip(df["category"], df["name"])]
    return df

def find_oeko():
    files = []
    for base in (HERE.parent / "datasets" / "oekobaudat", DATA):
        if base.exists():
            files += [f for f in base.rglob("*.csv") if base.name == "oekobaudat" or "kobaudat" in f.name.lower()]
    return max(files, key=lambda p: p.stat().st_size) if files else None

def detect(cols):
    low = {c: norm(c) for c in cols}
    pick = lambda *tests: next((c for t in tests for c, l in low.items() if t(l)), None)
    name = OEKO_NAME_COL or pick(lambda l: "name" in l.split() and ("en" in l.split() or "english" in l.split()), lambda l: "name" in l)
    gwp = OEKO_GWP_COL or pick(lambda l: "gwp" in l and "total" in l and "a1" in l, lambda l: "gwp" in l and "a1" in l, lambda l: "gwp" in l)
    unit = OEKO_UNIT_COL or pick(lambda l: "unit" in l or "einheit" in l)
    return name, gwp, unit

STOP = {"with", "and", "for", "the", "type", "mit", "und", "from"}
def toks(s): return {t for t in norm(s).split() if len(t) > 3 and t not in STOP}

def add_gwp(df):
    f = find_oeko()
    if not f: print("No OEKOBAUDAT CSV found - skipping the emissions match."); return df
    ok = read_any(f); ncol, gcol, ucol = detect(ok.columns)
    print(f"OEKOBAUDAT file: {f.name}\n  name column: {ncol}\n  GWP column:  {gcol}\n  unit column: {ucol}")
    if not (ncol and gcol): print("  Could not detect the columns - set OEKO_*_COL at the top of build_catalog.py."); return df
    names = [norm(x) for x in ok[ncol].fillna("")]
    index = defaultdict(set)
    for i, n in enumerate(names):
        for t in toks(n): index[t].add(i)
    hits = 0
    for r in df.index:
        if pd.notna(df.at[r, "gwp_kgco2e_m2"]): continue
        n = norm(df.at[r, "name"]); cnt = Counter(i for t in toks(n) for i in index.get(t, ()))
        cand = [i for i, _ in cnt.most_common(150)]
        if not cand: continue
        best = max(cand, key=lambda i: difflib.SequenceMatcher(None, n, names[i]).ratio())
        if difflib.SequenceMatcher(None, n, names[best]).ratio() < MIN_SCORE: continue
        val = pd.to_numeric(str(ok.at[best, gcol]).replace(",", "."), errors="coerce")
        unit = str(ok.at[best, ucol]) if ucol else "?"
        if pd.isna(val): continue
        hits += 1
        if re.search(r"m2|m²", unit.lower()): df.at[r, "gwp_kgco2e_m2"] = float(val)
        note = f"OEKOBAUDAT match '{ok.at[best, ncol]}': GWP {val} kg CO2e per {unit}"
        df.at[r, "specs"] = f"{df.at[r, 'specs'] or ''}; {note}".strip("; ")
    print(f"  matched {hits} of {len(df)} products (check the match text in 'specs'; per-m3 or per-kg values need converting).")
    return df

def attach_swatches(df):
    """Match picture files in data/ to rows by reference code in the specs (e.g. CMO_WRA_12_72.jpg, nobilis_11132-57.jpg)."""
    files = {re.sub(r"[^a-z0-9]", "", f.stem.lower()): f.name for f in DATA.iterdir() if f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")}
    n = 0
    for r in df.index:
        if isinstance(df.at[r, "image"], str) and df.at[r, "image"].strip(): continue
        m = re.search(r"Reference: ([^;]+)", str(df.at[r, "specs"]))
        key = re.sub(r"[^a-z0-9]", "", m.group(1).lower()) if m else ""
        hit = next((fn for k, fn in files.items() if len(key) >= 6 and key in k), None)
        if hit: df.at[r, "image"] = hit; n += 1
    print(f"Swatch images attached by reference code: {n}")
    return df

def fill_coords(df):
    for r in df.index:
        c = CITY.get(norm(df.at[r, "city"])) if isinstance(df.at[r, "city"], str) else None
        if c and pd.isna(df.at[r, "lat"]): df.at[r, "lat"], df.at[r, "lon"] = c
    return df

def shrink(df):
    from PIL import Image
    out = DATA / "swatches"; out.mkdir(exist_ok=True)
    for i, p in df["image"].items():
        src = DATA / str(p)
        if not (isinstance(p, str) and src.exists()): continue
        try:
            im = Image.open(src).convert("RGB"); im.thumbnail((512, 512))
            dst = f"swatches/{i}_{src.stem}.jpg"; im.save(DATA / dst, "JPEG", quality=80); df.at[i, "image"] = dst
        except Exception as e: print("  skipped image", p, e)
    return df

if __name__ == "__main__":
    df = load_vendor()
    if "--no-oeko" not in sys.argv: df = add_gwp(df)
    df = attach_swatches(fill_coords(df))
    if "--shrink" in sys.argv: df = shrink(df)
    out = DATA / "materials.xlsx"
    if out.exists(): shutil.copy(out, DATA / "materials_backup.xlsx")
    with pd.ExcelWriter(out, engine="openpyxl") as w: df[OUT_COLS].to_excel(w, sheet_name="materials", index=False)
    (DATA / "feats.npy").unlink(missing_ok=True)
    print(f"\nWrote {out.name}: {len(df)} materials | price: {df.price_eur_m2.notna().sum()} | gwp: {df.gwp_kgco2e_m2.notna().sum()} | "
          f"swatch: {df.image.notna().sum()} | coordinates: {df.lat.notna().sum()}\nNext: python fitwell_app.py")
