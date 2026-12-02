"""Turn the OEKOBAUDAT CSV into generic material rows (wood, stone, paint, metal ...) -> data/generic_materials.xlsx

Run from the fitwell-v2 folder:    python import_oekobaudat.py [--file path\\to\\file.csv] [--max-per-category 60] [--keep-other]
Reads the CSV from ../datasets/oekobaudat (or data/). The website loads generic_materials.xlsx automatically.
Generic rows have no price. The vendor is filled only if the CSV has a declaration-owner / manufacturer column.
"""
import re, sys
from pathlib import Path
import pandas as pd
import build_catalog as bc

def arg(flag, default):
    return int(sys.argv[sys.argv.index(flag) + 1]) if flag in sys.argv else default

def main():
    cap = arg("--max-per-category", 60)
    found = []
    for base in (bc.HERE.parent / "datasets" / "oekobaudat", bc.DATA):
        if base.exists(): found += [p for p in base.rglob("*.csv") if base.name == "oekobaudat" or "kobaudat" in p.name.lower()]
    found = sorted(set(found), key=lambda p: p.stat().st_size, reverse=True)
    print("CSV files found:", *[f"\n  {p.name}  ({p.stat().st_size // 1024} KB)  in {p.parent}" for p in found] or ["none"])
    if "--file" in sys.argv: f = Path(sys.argv[sys.argv.index("--file") + 1])
    else: f = found[0] if found else None
    if not f or not f.exists(): sys.exit("No OEKOBAUDAT CSV found. Use:  python import_oekobaudat.py --file path\\to\\file.csv")
    print("Using:", f)
    ok = bc.read_any(f); cols = list(ok.columns)
    ncol, gcol, ucol = bc.detect(cols)
    low = {c: bc.norm(c) for c in cols}
    pick = lambda *tests: next((c for t in tests for c, l in low.items() if t(l)), None)
    kcol = pick(lambda l: "categor" in l and "orig" in l, lambda l: "categor" in l or "kategor" in l)
    dcol = pick(lambda l: "density" in l or "rohdichte" in l)
    vcol = pick(lambda l: "owner" in l or "manufacturer" in l or "hersteller" in l)
    print(f"File: {f.name} ({len(ok)} rows)\n  name: {ncol}\n  GWP: {gcol}\n  unit: {ucol}\n  category: {kcol}\n  density: {dcol}\n  vendor/owner: {vcol}")
    if not (ncol and gcol): sys.exit("Could not detect the name/GWP columns. Set OEKO_NAME_COL / OEKO_GWP_COL at the top of build_catalog.py.")
    rows, seen = [], set()
    for _, r in ok.iterrows():
        name = str(r[ncol]).strip()
        if not name or name.lower() == "nan" or bc.norm(name) in seen: continue
        seen.add(bc.norm(name))
        cat = bc.category_of(f"{name} {r[kcol] if kcol else ''}")
        val = pd.to_numeric(str(r[gcol]).replace(",", "."), errors="coerce")
        unit = str(r[ucol]).strip() if ucol else ""
        dens = str(r[dcol]).strip() if dcol and pd.notna(r[dcol]) else ""
        owner = str(r[vcol]).strip() if vcol and pd.notna(r[vcol]) and str(r[vcol]).strip() else ""
        parts = [f"Declared unit: {unit}" if unit else "", f"GWP-total (A1-A3): {val} kg CO2e per {unit}" if pd.notna(val) else "",
                 f"Density: {dens}" if dens else "", "Source: OEKOBAUDAT (indicative, building-level data)"]
        rows.append({"name": name, "category": cat, "vendor": owner or "OEKOBAUDAT (generic dataset)",
                     "vendor_url": "https://www.oekobaudat.de/en", "price_eur_m2": None,
                     "gwp_kgco2e_m2": float(val) if pd.notna(val) and re.search(r"m2|m²", unit.lower()) else None,
                     "country": None, "city": None, "lat": None, "lon": None, "image": None, "lead_time_days": None,
                     "specs": "; ".join(p for p in parts if p)})
    df = pd.DataFrame(rows, columns=bc.OUT_COLS)
    if "--keep-other" not in sys.argv: df = df[df.category != "other"]
    df = df.groupby("category", group_keys=False).head(cap).reset_index(drop=True)
    out = bc.DATA / "generic_materials.xlsx"
    with pd.ExcelWriter(out, engine="openpyxl") as w: df.to_excel(w, sheet_name="materials", index=False)
    (bc.DATA / "feats.npy").unlink(missing_ok=True)
    print(f"\nWrote {out.name}: {len(df)} generic materials\n{df.category.value_counts().to_string()}\nNext: python fitwell_app.py")

if __name__ == "__main__":
    main()
