"""Fitwell · build the regional vendor catalogue used by both websites.

    python data/build_vendor_catalog.py

Reads
    data/Fitwell_Interior_Materials_Vendors_Prices.csv   Barcelona-area vendors with prices
    fitwell-v2/data/materials.xlsx                        Ugo's catalogue (Paris vendors, coordinates)
    docs/index.html                                       ÖKOBAUDAT CO2 per material type (Samiha's camera card)
    fitwell-v2/data/material_properties.xlsx              ÖKOBAUDAT CO2, only for types the page lacks
Writes the same JSON to
    data/vendor_catalog.json
    docs/data/vendor_catalog.json         static site (GitHub Pages)
    web/public/data/vendor_catalog.json   Next.js site

To add a region: add rows to the CSV (or the Excel), add each new store address to ADDRESSES below
with its latitude/longitude (right-click the place in Google Maps or openstreetmap.org to copy them),
then run this script again and commit the JSON files.
"""
import csv
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSV = ROOT / "data" / "Fitwell_Interior_Materials_Vendors_Prices.csv"
XLSX = ROOT / "fitwell-v2" / "data" / "materials.xlsx"
PROPS = ROOT / "fitwell-v2" / "data" / "material_properties.xlsx"
SITE = ROOT / "docs" / "index.html"
# camera-card label (docs/index.html) -> catalogue group. "Tile" (32 datasets) stands for ceramic & tile.
SITE_GROUP = {"Wood": "wood", "Fabric/cloth": "fabric", "Paint/plaster/enamel": "paint", "Glass": "glass",
              "Metal": "metal", "Concrete": "concrete", "Brickwork": "brick", "Stone, natural": "stone",
              "Tile": "ceramic"}
OUT = [ROOT / "data" / "vendor_catalog.json", ROOT / "docs" / "data" / "vendor_catalog.json",
       ROOT / "web" / "public" / "data" / "vendor_catalog.json"]

# Store addresses -> (lat, lon). Approximate (street level, not surveyed): fine for a radius search,
# confirm on a map before sending anyone there.
ADDRESSES = {
    "Paseo Zona Franca 123, 08038 Barcelona": (41.3578, 2.1371),
    "Carretera de Montcada, 674, 08227 Terrassa, Barcelona": (41.5520, 2.0383),
    "Calders, 215, 08203 Sabadell, Barcelona": (41.5560, 2.1105),
    "Calle de Prat de la Riba 3, 08170 Montornés del Vallés, Barcelona": (41.5420, 2.2670),
    "Carrer d’Aragó 270, 08007 Barcelona": (41.3926, 2.1641),
    "Carrer de les Ciències, 140, 08908 L'Hospitalet de Llobregat": (41.3563, 2.1287),
    "Avinguda del Conflent, s/n, 08915 Badalona": (41.4577, 2.2238),
    "Carrer de la Serra de Galliners, 24, 08205 Sabadell": (41.5297, 2.1268),
    "Passeig de Potosí, 2 (CC La Maquinista), 08030 Barcelona": (41.4404, 2.1983),
    "Carrer de Fontanella, 12, 08010 Barcelona": (41.3874, 2.1718),
}

# One shared set of material groups. The websites map what the model recognised to these groups.
GROUP_WORDS = [
    ("wallpaper", r"wallpaper|wallcovering|papel pintado"),
    ("ceramic", r"ceramic|tile|porcel|gres|terracotta|azulejo"),
    ("stone", r"stone|marble|granite|slate|terrazzo|m[aá]rmol"),
    ("wood", r"wood|timber|parquet|oak|roble|laminate|tarima"),
    ("fabric", r"fabric|cloth|textile|carpet|rug|moqueta|curtain|upholster|raffia|velvet|linen"),
    ("paint", r"paint|plaster|enamel|stucco|pintura"),
    ("metal", r"metal|steel|alumin|iron|brass|copper|acero"),
    ("glass", r"glass|mirror|espejo|vidrio"),
    ("cork", r"cork|corcho"),
    ("concrete", r"concrete|cement|asphalt|hormig"),
    ("brick", r"brick|ladrillo"),
    ("leather", r"leather|piel"),
]
CATEGORY_GROUP = {"carpet": "fabric", "mirror": "glass", "paint": "paint", "wallpaper": "wallpaper",
                  "ceramic": "ceramic", "wood": "wood", "metal": "metal", "cork": "cork", "fabric": "fabric",
                  "stone": "stone", "brick": "brick", "concrete": "concrete"}


def groups_for(category, text):
    """(group: what the product is made of, looks_like: other materials its name suggests, e.g. a
    porcelain tile called "Belstone" is ceramic that looks like stone)."""
    words = [name for name, pat in GROUP_WORDS if re.search(pat, text, re.I)]
    group = CATEGORY_GROUP.get(category) or (words[0] if words else "other")
    return group, [w for w in words if w != group]


def num(v):
    try:
        return round(float(str(v).replace(",", ".")), 2)
    except (TypeError, ValueError):
        return None


def collection_from(url, specs=""):
    m = re.search(r"/colecci[oó]n/([^/]+)", url or "") or re.search(r"Collection:\s*([^;]+)", specs or "")
    return m.group(1).replace("-", " ").strip().title() if m else ""


def from_csv():
    rows = list(csv.DictReader(CSV.open(encoding="utf-8-sig")))
    out, missing = [], set()
    for r in rows:
        locs = []
        for a in [s.strip() for s in r["vendor_location"].split("|") if s.strip()]:
            if a not in ADDRESSES:
                missing.add(a)
                continue
            lat, lon = ADDRESSES[a]
            locs.append({"address": a, "lat": lat, "lon": lon, "precision": "street level"})
        text = " ".join([r["product_name"], r["material_category"], r["apple_dms_labels"], r["specification"]])
        out.append({
            "id": r["record_id"], "name": r["product_name"], "category": r["material_category"],
            **dict(zip(("group", "looks_like"), groups_for(r["material_category"], text))),
            "vendor": r["vendor_name"], "brand": r["brand"], "collection": collection_from(r["product_source_url"]),
            "spec": r["specification"],
            "price": num(r["price_eur"]), "price_unit": r["price_unit"], "currency": r["currency"] or "EUR",
            "vat": r["vat_status"], "price_note": r["price_verification"],
            "box_price_incl_vat": num(r["price_eur_per_box_incl_vat"]), "m2_per_box": num(r["m2_per_box"]),
            "locations": locs, "location_note": r["location_role"], "stock": r["local_stock"],
            "url": r["product_source_url"], "location_url": r["location_source_url"],
            "checked": r["checked_date"], "notes": r["notes"], "carbon_kgco2e": num(r["carbon_kgco2e"]),
            "source": "Barcelona vendor price list (data/Fitwell_Interior_Materials_Vendors_Prices.csv)",
        })
    if missing:
        print("No coordinates for these addresses (add them to ADDRESSES):\n  " + "\n  ".join(sorted(missing)))
    return out


def read_xlsx(path):
    import openpyxl
    ws = openpyxl.load_workbook(path, read_only=True, data_only=True).worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    head = [str(h).strip() if h else "" for h in rows[0]]
    return [dict(zip(head, r)) for r in rows[1:] if r and r[0] and not str(r[0]).startswith("EXAMPLE")]


def from_xlsx():
    out = []
    for i, r in enumerate(read_xlsx(XLSX), 1):
        specs = r.get("specs") or ""
        locs = []
        if r.get("lat") is not None and r.get("lon") is not None:
            locs.append({"address": f"{r.get('city') or ''}, {r.get('country') or ''}".strip(", "),
                         "lat": float(r["lat"]), "lon": float(r["lon"]), "precision": "city centre"})
        cat = (r.get("category") or "other").lower()
        out.append({
            "id": f"UGO-{i:04d}", "name": r["name"], "category": cat,
            **dict(zip(("group", "looks_like"), groups_for(cat, f"{r['name']} {specs}"))),
            "vendor": r.get("vendor") or "", "brand": "", "collection": collection_from("", specs),
            "spec": specs, "price": num(r.get("price_eur_m2")), "price_unit": "m2" if r.get("price_eur_m2") else "",
            "currency": "EUR", "vat": "", "price_note": "" if r.get("price_eur_m2") else "Price not published; ask the vendor",
            "box_price_incl_vat": None, "m2_per_box": None,
            "locations": locs, "location_note": "Vendor city; showroom address not in the catalogue",
            "stock": "Not verified", "url": r.get("vendor_url") or "", "location_url": "",
            "checked": "", "notes": "", "carbon_kgco2e": num(r.get("gwp_kgco2e_m2")),
            "lead_time_days": r.get("lead_time_days"),
            "source": "Ugo's vendor catalogue (fitwell-v2/data/materials.xlsx)",
        })
    return out


def site_carbon():
    """The camera card's ÖKOBAUDAT table in docs/index.html (`const records = new Map([...])`), so the
    websites, the 3D viewer and the vendor passports all show the same number for a material type."""
    if not SITE.exists():
        return {}
    html = SITE.read_text(encoding="utf-8")
    m = re.search(r"const records = new Map\((\[\[.*?\]\]\])\);", html, re.S)
    d = re.search(r"const options = (\[.*?\]);", html, re.S)
    if not m:
        print("   docs/index.html: CO2 table not found; using material_properties.xlsx only")
        return {}
    desc = {}
    if d:
        for label, text in re.findall(r"\['([^']*)', '([^']*)'\]", d.group(1)):
            if label:
                desc[label] = text
    refs = {}
    for label, (indicator, value, unit, stage, n, url) in json.loads(m.group(1)):
        g = SITE_GROUP.get(label)
        if not g:
            continue
        refs[g] = {"material": label, "value": round(float(value), 3), "unit": unit.replace(" qm", " m2"),
                   "indicator": indicator, "stage": f"{stage} (production)", "datasets": int(n), "url": url,
                   "record": f"{n} datasets for {label.lower()}", "source": "ÖKOBAUDAT",
                   "surface": desc.get(label, "")}
    return refs


def carbon_refs():
    """Category-level CO2 reference (ÖKOBAUDAT, production stage A1-A3), keyed by material group:
    the camera card's values first, Ugo's sheet for the rest (e.g. wallpaper)."""
    refs = site_carbon()
    if not PROPS.exists():
        return refs
    for r in read_xlsx(PROPS):
        if r.get("gwp_a1a3_value") is None:
            continue
        g = groups_for(str(r["material"]).lower(), str(r["material"]))[0]
        if g == "other":
            continue
        refs.setdefault(g, {"material": r["material"], "value": num(r["gwp_a1a3_value"]), "unit": r.get("gwp_unit"),
                            "indicator": "GWP", "record": r.get("matched_record"), "url": r.get("source_url"),
                            "stage": "A1-A3 (production)", "datasets": 1, "source": "ÖKOBAUDAT",
                            "surface": ""})
    return refs


def osm_shops(products):
    """Shops from data/osm_shops_*.json (data/fetch_osm_shops.py). Shops that are already product vendors
    (same name within ~300 m) are left out, so a store is never listed twice."""
    shops = []
    regroup = {"Hardware store": ["metal"]}  # older downloads also listed small hardware stores under paint
    for f in sorted(Path(__file__).resolve().parent.glob("osm_shops_*.json")):
        for sh in json.loads(f.read_text(encoding="utf-8")).get("shops", []):
            sh["groups"] = regroup.get(sh["kind"], sh["groups"])
            dup = any(p["vendor"].lower().split()[0] in sh["name"].lower()
                      and abs(l["lat"] - sh["lat"]) < 0.003 and abs(l["lon"] - sh["lon"]) < 0.004
                      for p in products for l in p["locations"])
            if not dup:
                shops.append(sh)
    return shops


def main():
    products = from_csv()
    if XLSX.exists():
        products += from_xlsx()
    else:
        print(f"Skipping {XLSX} (not found)")
    shops = osm_shops(products)
    data = {"version": 1, "built_from": [str(CSV.relative_to(ROOT)), str(XLSX.relative_to(ROOT))],
            "note": "Coordinates are approximate. Stock and prices are published references, not confirmed.",
            "carbon_reference": carbon_refs(), "products": products,
            "shops": shops, "shops_licence": "Shop locations © OpenStreetMap contributors (ODbL)" if shops else ""}
    OUT[0].parent.mkdir(parents=True, exist_ok=True)
    OUT[0].write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    for o in OUT[1:]:
        o.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(OUT[0], o)
    for demo in (ROOT / "docs" / "room3d" / "data", ROOT / "web" / "public" / "room3d-demo" / "data"):
        if demo.is_dir():  # published 3D demos keep their own copy (room3d/make_demo.py)
            shutil.copy2(OUT[0], demo / OUT[0].name)
            OUT.append(demo / OUT[0].name)
    groups = {}
    for p in products:
        groups[p["group"]] = groups.get(p["group"], 0) + 1
    no_loc = sum(1 for p in products if not p["locations"])
    print(f"{len(products)} products · {len({p['vendor'] for p in products})} vendors · groups: {groups}")
    per = {}
    for sh in shops:
        for g in sh["groups"]:
            per[g] = per.get(g, 0) + 1
    print(f"{len(shops)} other shops from OpenStreetMap (data/osm_shops_*.json) · per material: {per}")
    print(f"{no_loc} products without coordinates · CO2 references: {sorted(data['carbon_reference'])}")
    print(f"{OUT[0].stat().st_size / 1e3:.0f} kB written to:\n  " + "\n  ".join(str(o.relative_to(ROOT)) for o in OUT))


if __name__ == "__main__":
    sys.exit(main())
