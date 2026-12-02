"""Make data/swatch_checklist.html: one clickable line per vendor product with the exact file name to save the photo as.
Run from fitwell-v2:  python swatch_checklist.py   then double-click data/swatch_checklist.html
Ticks appear for pictures already in data/. Use the vendors' own photos only with their permission (or order a sample and photograph it).
After saving pictures, run:  python build_catalog.py   (it attaches them by reference code)
"""
import html
from pathlib import Path
import pandas as pd

DATA = Path(__file__).parent / "data"

def expected(ref, supplier):
    ref = str(ref).strip()
    if str(supplier).strip().lower() == "nobilis": return "nobilis_" + ref.lstrip("#").replace(".", "-") + ".jpg"   # #11132.57 -> nobilis_11132-57.jpg
    return ref + ".jpg"

def main():
    src = DATA / "vendor_catalogue.xlsx"
    if not src.exists(): raise SystemExit("data/vendor_catalogue.xlsx not found.")
    df = pd.concat(pd.read_excel(src, sheet_name=None).values(), ignore_index=True)
    have = {p.stem.lower() for p in DATA.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")}
    rows, done = [], 0
    for _, r in df.iterrows():
        fn = expected(r.get("Reference", ""), r.get("Supplier", "")); ok = Path(fn).stem.lower() in have; done += ok
        rows.append(f"<tr><td>{'&#10003;' if ok else '&#9744;'}</td><td>{html.escape(str(r.get('Supplier','')))}</td>"
                    f"<td><a href='{html.escape(str(r.get('Website','')))}' target='_blank'>{html.escape(str(r.get('Product','')))}</a></td>"
                    f"<td><code>{html.escape(fn)}</code></td></tr>")
    page = ("<meta charset='utf-8'><title>Swatch checklist</title><style>body{font:15px system-ui;margin:24px}table{border-collapse:collapse}"
            "td,th{border-bottom:1px solid #ddd;padding:6px 12px;text-align:left}code{background:#eee;padding:2px 6px}</style>"
            f"<h2>Swatch checklist ({done} of {len(df)} done)</h2><p>Click a product, save its main fabric/weave close-up into <code>fitwell-v2/data</code> "
            "with the file name shown, then run <code>python build_catalog.py</code>.</p>"
            "<table><tr><th></th><th>Vendor</th><th>Product (opens page)</th><th>Save the picture as</th></tr>" + "".join(rows) + "</table>")
    (DATA / "swatch_checklist.html").write_text(page, encoding="utf-8")
    print(f"Wrote data/swatch_checklist.html ({done} of {len(df)} pictures present). Double-click it to open.")

if __name__ == "__main__":
    main()
