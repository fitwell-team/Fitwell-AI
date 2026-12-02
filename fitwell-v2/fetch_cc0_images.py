"""
Download the CC0 texture images listed in data/materials.xlsx (vendor = 'ambientCG (CC0)').

Run from Fitwell-AI\\fitwell-v2:
    pip install requests openpyxl
    python fetch_cc0_images.py

It saves each colour map as data/<ID>.jpg (the filename already written in the 'image'
column), skips files that exist, and lists any it could not get.
"""
import io, os, re, shutil, sys, zipfile
import requests
from openpyxl import load_workbook

XLSX = "data/materials.xlsx"
OUT = "data"

ws = load_workbook(XLSX)["materials"]
hdr = [c.value for c in ws[1]]
iv, iu, ii = hdr.index("vendor"), hdr.index("vendor_url"), hdr.index("image")

ok, failed = 0, []
for row in ws.iter_rows(min_row=2, values_only=True):
    if row[iv] != "ambientCG (CC0)":
        continue
    aid = re.search(r"id=(\w+)", row[iu]).group(1)
    dest = os.path.join(OUT, row[ii])
    if os.path.exists(dest):
        print("have", dest); continue
    try:
        r = requests.get(f"https://ambientcg.com/get?file={aid}_1K-JPG.zip", timeout=120)
        r.raise_for_status()
        z = zipfile.ZipFile(io.BytesIO(r.content))
        col = [n for n in z.namelist() if re.search(r"_Color\.jpg$", n, re.I)][0]
        with z.open(col) as s, open(dest, "wb") as d:
            shutil.copyfileobj(s, d)
        print("saved", dest); ok += 1
    except Exception as e:
        failed.append(aid); print("FAILED", aid, e)

print(f"\n{ok} downloaded, {len(failed)} failed", failed or "")
if failed:
    print("For failed ones: open https://ambientcg.com/view?id=<ID>, download the 1K-JPG zip by hand,")
    print("copy the *_Color.jpg into data/ and rename it <ID>.jpg. Or delete that row in the Excel.")
print("NEXT: python build_catalog.py  (rebuild features), then python fitwell_app.py")
