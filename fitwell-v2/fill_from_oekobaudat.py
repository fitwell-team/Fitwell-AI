"""Searches your ÖKOBAUDAT files for records matching each material's search_terms
and writes them to a 'candidates' sheet in data/material_properties.xlsx.
It never fills the yellow cells itself: approximate name matches must be checked by you."""
import glob, os, sys
import pandas as pd
from openpyxl import load_workbook

PROPS = "data/material_properties.xlsx"
FOLDER = os.path.join("..", "datasets", "oekobaudat")   # fitwell-v2 sits next to datasets
if not os.path.isdir(FOLDER):
    FOLDER = os.path.join("datasets", "oekobaudat")
if not os.path.isdir(FOLDER):
    sys.exit(f"Cannot find the oekobaudat folder. Edit FOLDER at the top of this file. Looked in: {os.path.abspath(FOLDER)}")

def read_any(path):
    if path.lower().endswith((".xlsx", ".xls")):
        return pd.read_excel(path)
    for enc in ("utf-8-sig", "latin-1"):
        try:
            return pd.read_csv(path, sep=None, engine="python", encoding=enc, on_bad_lines="skip")
        except Exception:
            continue
    return None

def pick(cols, *words):
    for w in words:
        for c in cols:
            if w in str(c).lower(): return c
    return None

files = [f for f in glob.glob(os.path.join(FOLDER, "*")) if f.lower().endswith((".csv", ".xlsx", ".xls"))]
print("Files found:", [os.path.basename(f) for f in files])

pool = []
for f in files:
    df = read_any(f)
    if df is None or df.empty: continue
    cols = list(df.columns)
    name = pick(cols, "name_en", "name (en)", "name")
    unit = pick(cols, "declared", "unit", "einheit")
    gwp  = pick(cols, "gwp-total", "gwp_total", "gwp total", "gwp")
    print(f"\n{os.path.basename(f)}: {len(df)} rows\n  columns: {cols[:15]}\n  using name={name} unit={unit} gwp={gwp}")
    if name is None: continue
    sub = pd.DataFrame({
        "source_file": os.path.basename(f),
        "record_name": df[name].astype(str),
        "unit": df[unit] if unit else "",
        "gwp_value": df[gwp] if gwp else "",
    })
    pool.append(sub)
if not pool: sys.exit("No usable name column found. Send me the column list printed above.")
pool = pd.concat(pool, ignore_index=True)

wb = load_workbook(PROPS)
ws = wb["material_properties"]
if "candidates" in wb.sheetnames: del wb["candidates"]
cs = wb.create_sheet("candidates")
cs.append(["material", "source_file", "record_name", "unit", "gwp_value", "use? (y/n)"])
for r in range(2, ws.max_row + 1):
    mat, terms = ws.cell(r, 1).value, ws.cell(r, 6).value
    if not mat or not terms: continue
    terms = [t.strip().lower() for t in str(terms).split(";") if t.strip()]
    mask = pool["record_name"].str.lower().apply(lambda s: any(t in s for t in terms))
    hits = pool[mask].head(25)
    print(f"{mat}: {mask.sum()} matches (showing {len(hits)})")
    for _, h in hits.iterrows():
        cs.append([mat, h.source_file, h.record_name, h.unit, h.gwp_value, ""])
cs.column_dimensions["C"].width = 60
wb.save(PROPS)
print("\nDone. Open data/material_properties.xlsx, go to the 'candidates' sheet.")
