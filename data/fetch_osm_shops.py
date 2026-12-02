"""Fitwell · download material shops for one area from OpenStreetMap (run once per city, then commit the JSON).

    python data/fetch_osm_shops.py                     # Barcelona metropolitan area
    python data/fetch_osm_shops.py --name paris --bbox 48.70,2.15,49.00,2.55

Writes data/osm_shops_<name>.json. Then run python data/build_vendor_catalog.py: the shops appear on the
websites as "Other shops nearby", next to the vendors that have product lists.

Data © OpenStreetMap contributors, Open Database License (ODbL): the websites show this credit.
One query per run, well inside the Overpass API usage policy. Do not run it from the website itself.
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
# main server first, then public mirrors of the same OpenStreetMap data (the main one is often busy)
OVERPASS = ["https://overpass-api.de/api/interpreter",
            "https://overpass.kumi.systems/api/interpreter",
            "https://overpass.private.coffee/api/interpreter"]


def ask(body):
    """One query; on a busy server (429/502/503/504 or timeout) wait and try the next mirror."""
    last = None
    for attempt in range(2):
        for url in OVERPASS:
            req = urllib.request.Request(url, data=body, headers={"User-Agent": "Fitwell-catalogue-builder/1.0 (one query per city)"})
            try:
                with urllib.request.urlopen(req, timeout=180) as r:
                    return json.load(r)
            except urllib.error.HTTPError as e:
                if e.code not in (429, 502, 503, 504):
                    raise
                last = f"{url.split('/')[2]} busy (HTTP {e.code})"
            except (urllib.error.URLError, TimeoutError) as e:
                last = f"{url.split('/')[2]} not reachable ({e})"
            print(f"   {last}, trying the next server…")
            time.sleep(5)
        print("   all servers busy, waiting 30 s and trying once more…")
        time.sleep(30)
    sys.exit(f"OpenStreetMap servers are busy right now ({last}). Try again in a few minutes.")

# OpenStreetMap tag -> catalogue groups the shop probably sells (same groups as build_vendor_catalog.py)
KINDS = {
    ("shop", "tiles"): ["ceramic", "stone"],
    ("shop", "flooring"): ["wood", "ceramic", "fabric", "cork"],
    ("shop", "carpet"): ["fabric"],
    ("shop", "paint"): ["paint"],
    ("shop", "wallpaper"): ["wallpaper"],
    ("shop", "curtain"): ["fabric"],
    ("shop", "fabric"): ["fabric"],
    ("shop", "glaziery"): ["glass"],
    ("shop", "doityourself"): ["wood", "ceramic", "paint", "wallpaper", "metal", "fabric", "concrete", "brick"],
    ("shop", "building_materials"): ["concrete", "brick", "stone", "ceramic", "wood"],
    ("shop", "hardware"): ["metal"],  # mostly small ferreterías: screws and tools, not paint ranges
    ("trade", "building_supplies"): ["concrete", "brick", "stone", "ceramic", "wood"],
    ("trade", "tiles"): ["ceramic", "stone"],
    ("trade", "timber"): ["wood"],
    ("trade", "flooring"): ["wood", "ceramic"],
    ("craft", "stonemason"): ["stone"],
}
LABEL = {"tiles": "Tile shop", "flooring": "Flooring shop", "carpet": "Carpet shop", "paint": "Paint shop",
         "wallpaper": "Wallpaper shop", "curtain": "Curtain shop", "fabric": "Fabric shop", "glaziery": "Glazier",
         "doityourself": "DIY store", "building_materials": "Building materials", "hardware": "Hardware store",
         "building_supplies": "Building supplies (trade)", "timber": "Timber merchant", "stonemason": "Stonemason"}


def query(bbox):
    s, w, n, e = bbox
    parts = []
    for key, value in KINDS:
        if key == "trade":
            parts.append(f'nwr["shop"="trade"]["trade"="{value}"]({s},{w},{n},{e});')
        else:
            parts.append(f'nwr["{key}"="{value}"]({s},{w},{n},{e});')
    return f"[out:json][timeout:120];({''.join(parts)});out center tags;"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="barcelona")
    ap.add_argument("--bbox", default="41.25,1.90,41.62,2.35", help="south,west,north,east (default: Barcelona area)")
    a = ap.parse_args()
    bbox = [float(x) for x in a.bbox.split(",")]
    body = urllib.parse.urlencode({"data": query(bbox)}).encode()
    print(f"Asking OpenStreetMap for material shops in {a.name}…")
    data = ask(body)

    shops = []
    for el in data.get("elements", []):
        t = el.get("tags", {})
        if not t.get("name"):
            continue
        kind = t.get("trade") if t.get("shop") == "trade" else t.get("shop") or t.get("craft")
        key = ("trade", kind) if t.get("shop") == "trade" else (("shop", kind) if "shop" in t else ("craft", kind))
        groups = KINDS.get(key)
        if not groups:
            continue
        lat = el.get("lat") or el.get("center", {}).get("lat")
        lon = el.get("lon") or el.get("center", {}).get("lon")
        if lat is None:
            continue
        street = " ".join(x for x in [t.get("addr:street", ""), t.get("addr:housenumber", "")] if x)
        place = " ".join(x for x in [t.get("addr:postcode", ""), t.get("addr:city", "")] if x)
        shops.append({
            "id": f"OSM-{el['type'][0]}{el['id']}", "name": t["name"], "kind": LABEL.get(kind, kind), "groups": groups,
            "lat": round(float(lat), 6), "lon": round(float(lon), 6),
            "address": ", ".join(x for x in [street, place] if x),
            "website": t.get("website") or t.get("contact:website", ""),
            "phone": t.get("phone") or t.get("contact:phone", ""),
            "opening_hours": t.get("opening_hours", ""), "brand": t.get("brand", ""),
        })
    out = HERE / f"osm_shops_{a.name}.json"
    out.write_text(json.dumps({"area": a.name, "bbox": bbox, "source": "OpenStreetMap via Overpass API",
                               "licence": "© OpenStreetMap contributors, ODbL", "shops": shops},
                              ensure_ascii=False, indent=1), encoding="utf-8")
    kinds = {}
    for s in shops:
        kinds[s["kind"]] = kinds.get(s["kind"], 0) + 1
    print(f"{len(shops)} shops -> {out.name}: {kinds}")
    print("Next: python data/build_vendor_catalog.py")


if __name__ == "__main__":
    sys.exit(main())
