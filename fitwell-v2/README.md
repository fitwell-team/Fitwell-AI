# FITWELL Material Finder v2
1. Copy these files into your `fitwell-dms` folder (does not overwrite app.py). Put swatches + `materials.csv` in `data/`.
2. `pip install -r requirements.txt` then `python fitwell_app.py` -> http://localhost:5000
3. In `fitwell_app.py` adapt the two `TODO` imports (`predict_dms`, `predict_patch`) to your apple_dms.py / minc_predict.py.
4. Render: push to GitHub, New > Blueprint, it reads render.yaml. Commit `data/feats.npy` so startup is instant.
`materials.csv` columns: name, category, vendor, vendor_url, price_eur_m2, gwp_kgco2e_m2, country, city, lat, lon, image, lead_time_days, specs

5. Clean object selection: `pip install -r requirements-segment.txt` (MobileSAM; downloads ~40 MB on first click).

Run `python check_setup.py` first: it tests every package and model and prints the exact fix for anything failing.

## Adding materials (vendors + properties)
1. Put your vendor catalogue, converted to Excel, in `data/vendor_catalogue.xlsx` (one sheet per vendor is fine). Put swatch images in `data/`.
2. Optional: put the OEKOBAUDAT CSV inside `../datasets/oekobaudat` (or `data/`) for emissions.
3. `python build_catalog.py` (add `--shrink` to resize images) -> writes `data/materials.xlsx`. Or fill `data/materials_template.xlsx` by hand and save it as `data/materials.xlsx`.
4. `python fitwell_app.py`, test, then `git add`, `git commit`, `git push`. Render redeploys automatically.

## Adding generic materials (wood, stone, paint, metal ...) from OEKOBAUDAT
1. Put the OEKOBAUDAT CSV inside `../datasets/oekobaudat` (or `data/`).
2. `python import_oekobaudat.py` (optional: `--max-per-category 100`) -> writes `data/generic_materials.xlsx`.
3. `python fitwell_app.py` loads `materials.xlsx` (vendor products) and `generic_materials.xlsx` (generic materials) together.
Swatch pictures named after a reference code (e.g. `CMO_WRA_12_72.jpg`) are attached automatically by `python build_catalog.py`.
