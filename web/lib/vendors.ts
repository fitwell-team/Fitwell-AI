/** Regional vendor catalogue: load, map recognised materials to catalogue groups, search by distance.
 *  Data: public/data/vendor_catalog.json, built by data/build_vendor_catalog.py (same file as the docs/ site). */

export type VendorLocation = { address: string; lat: number; lon: number; precision: string };
export type Product = {
  id: string; name: string; category: string; group: string; looks_like: string[];
  vendor: string; brand: string; collection: string; spec: string;
  price: number | null; price_unit: string; currency: string; vat: string; price_note: string;
  box_price_incl_vat: number | null; m2_per_box: number | null;
  locations: VendorLocation[]; location_note: string; stock: string;
  url: string; location_url: string; checked: string; notes: string;
  carbon_kgco2e: number | null; lead_time_days?: number | null; source: string;
};
export type CarbonRef = {
  material: string; value: number; unit: string; record: string; url: string; stage: string; source: string;
  indicator?: string; datasets?: number; surface?: string;
};
export type Shop = {
  id: string; name: string; kind: string; groups: string[]; lat: number; lon: number;
  address: string; website: string; phone: string; opening_hours: string;
};
export type Catalog = {
  note: string; carbon_reference: Record<string, CarbonRef>; products: Product[];
  shops?: Shop[]; shops_licence?: string;
};
export type Place = { lat: number; lon: number; label: string };
export type Hit = { p: Product; km: number; loc: VendorLocation };
export type Cluster = { key: string; vendor: string; collection: string; hits: Hit[]; km: number; minPrice: number | null };

let catalogPromise: Promise<Catalog> | null = null;
export function loadCatalog(): Promise<Catalog> {
  if (!catalogPromise) {
    catalogPromise = fetch("/data/vendor_catalog.json").then((r) => {
      if (!r.ok) throw new Error(`catalogue not found (${r.status})`);
      return r.json() as Promise<Catalog>;
    });
    catalogPromise.catch(() => { catalogPromise = null; });
  }
  return catalogPromise;
}

/** Same words as data/build_vendor_catalog.py, so a model label and a product land in the same group. */
const GROUP_WORDS: [string, RegExp][] = [
  ["wallpaper", /wallpaper|wallcovering|papel pintado/i],
  ["ceramic", /ceramic|tile|porcel|gres|terracotta|azulejo/i],
  ["stone", /stone|marble|granite|slate|terrazzo|m[aá]rmol/i],
  ["wood", /wood|timber|parquet|oak|roble|laminate|tarima/i],
  ["fabric", /fabric|cloth|textile|carpet|rug|moqueta|curtain|upholster|raffia|velvet|linen/i],
  ["paint", /paint|plaster|enamel|stucco|pintura/i],
  ["metal", /metal|steel|alumin|iron|brass|copper|acero/i],
  ["glass", /glass|mirror|espejo|vidrio/i],
  ["cork", /cork|corcho/i],
  ["concrete", /concrete|cement|asphalt|hormig/i],
  ["brick", /brick|ladrillo/i],
  ["leather", /leather|piel/i],
];
export const GROUP_NAMES: Record<string, string> = {
  wallpaper: "Wallpaper", ceramic: "Ceramic & tile", stone: "Stone", wood: "Wood", fabric: "Fabric & carpet",
  paint: "Paint & plaster", metal: "Metal", glass: "Glass & mirror", cork: "Cork", concrete: "Concrete",
  brick: "Brick", leather: "Leather",
};

/** "Wood", "Fabric/cloth", "Marble", "Tile"… -> catalogue group, or null if the catalogue has no such group. */
export function groupFor(...labels: (string | undefined)[]): string | null {
  for (const l of labels) {
    if (!l) continue;
    const hit = GROUP_WORDS.find(([, re]) => re.test(l));
    if (hit) return hit[0];
  }
  return null;
}

export function km(a: { lat: number; lon: number }, b: { lat: number; lon: number }): number {
  const r = Math.PI / 180, dLat = (b.lat - a.lat) * r, dLon = (b.lon - a.lon) * r;
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(a.lat * r) * Math.cos(b.lat * r) * Math.sin(dLon / 2) ** 2;
  return 12742 * Math.asin(Math.sqrt(h));
}

function nearestLoc(p: Product, at: Place): Hit | null {
  let best: Hit | null = null;
  for (const loc of p.locations) {
    const d = km(at, loc);
    if (!best || d < best.km) best = { p, km: d, loc };
  }
  return best;
}

/** Products of a group (made of it) or that only look like it, sorted by distance then price. */
export function search(cat: Catalog, group: string, at: Place, look = false): Hit[] {
  const hits: Hit[] = [];
  for (const p of cat.products) {
    if (look ? !p.looks_like.includes(group) : p.group !== group) continue;
    const h = nearestLoc(p, at);
    if (h) hits.push(h);
  }
  return hits.sort((a, b) => a.km - b.km || (a.p.price ?? 1e9) - (b.p.price ?? 1e9));
}

/** Group hits by vendor + collection, e.g. "Porcelain Company · Capital" (one row instead of 40 tile sizes). */
export function clusters(hits: Hit[]): Cluster[] {
  const m = new Map<string, Cluster>();
  for (const h of hits) {
    const key = `${h.p.vendor}|${h.p.collection || h.p.category}`;
    let c = m.get(key);
    if (!c) { c = { key, vendor: h.p.vendor, collection: h.p.collection, hits: [], km: h.km, minPrice: null }; m.set(key, c); }
    c.hits.push(h); c.km = Math.min(c.km, h.km);
    if (h.p.price != null && (c.minPrice == null || h.p.price < c.minPrice)) c.minPrice = h.p.price;
  }
  return [...m.values()].sort((a, b) => a.km - b.km || (a.minPrice ?? 1e9) - (b.minPrice ?? 1e9));
}

/** Shops without product lists (OpenStreetMap) that may sell this group, within the radius, nearest first. */
export function shopsNear(cat: Catalog, group: string, at: Place, radius: number): { sh: Shop; km: number }[] {
  return (cat.shops ?? []).filter((sh) => sh.groups.includes(group))
    .map((sh) => ({ sh, km: km(at, sh) })).filter((x) => x.km <= radius).sort((a, b) => a.km - b.km);
}

/** Similar products for a passport: same collection first, then same material, nearest first. */
export function similar(cat: Catalog, p: Product, at: Place | null, n = 4): Hit[] {
  const pool = cat.products.filter((q) => q.id !== p.id && (q.group === p.group || q.looks_like.includes(p.group)));
  const hits = pool.map((q) => (at ? nearestLoc(q, at) : null) ?? { p: q, km: NaN, loc: q.locations[0] });
  const score = (h: Hit) => (h.p.collection && h.p.collection === p.collection ? 0 : h.p.group === p.group ? 1 : 2);
  const priceGap = (h: Hit) => (p.price != null && h.p.price != null ? Math.abs(h.p.price - p.price) : 1e6);
  return hits.sort((a, b) => score(a) - score(b) || priceGap(a) - priceGap(b) || (a.km || 0) - (b.km || 0)).slice(0, n);
}

export function priceText(p: Product): string {
  if (p.price == null) return p.price_note || "Price on request";
  const unit = p.price_unit === "m2" ? "m²" : p.price_unit;
  const vat = p.vat === "included" ? " incl. VAT" : p.vat === "excluded" ? " excl. VAT" : "";
  return `€${p.price.toFixed(2)}${unit ? ` / ${unit}` : ""}${vat}`;
}
/** "kg CO2e per m3" -> "kg CO₂e / m³" */
export const unitText = (u: string) =>
  (u || "").replace("CO2e", "CO₂e").replace(" per ", " / ").replace(/m2$/, "m²").replace(/m3$/, "m³");
export const kmText = (d: number) => (Number.isFinite(d) ? (d < 10 ? `${d.toFixed(1)} km` : `${Math.round(d)} km`) : "");

// ---- where the user is ----
const KEY = "fitwell.place";
export function savedPlace(): Place | null {
  try { const s = localStorage.getItem(KEY); return s ? (JSON.parse(s) as Place) : null; } catch { return null; }
}
export function savePlace(p: Place) { try { localStorage.setItem(KEY, JSON.stringify(p)); } catch { /* private mode */ } }

export function myLocation(): Promise<Place> {
  return new Promise((ok, fail) => {
    if (!navigator.geolocation) return fail(new Error("This browser cannot share its location. Type a city instead."));
    navigator.geolocation.getCurrentPosition(
      (pos) => ok({ lat: pos.coords.latitude, lon: pos.coords.longitude, label: "Your location" }),
      () => fail(new Error("Location was not shared. Type a city instead.")),
      { timeout: 10000, maximumAge: 600000 });
  });
}

/** City or address -> coordinates, via OpenStreetMap's free Nominatim service. */
export async function findPlace(q: string): Promise<Place> {
  const r = await fetch(`https://nominatim.openstreetmap.org/search?format=json&limit=1&q=${encodeURIComponent(q)}`,
    { headers: { "Accept-Language": "en" } });
  if (!r.ok) throw new Error("Place search is not available right now. Try again in a moment.");
  const [hit] = (await r.json()) as { lat: string; lon: string; display_name: string }[];
  if (!hit) throw new Error(`"${q}" was not found. Try a city name, e.g. Barcelona.`);
  return { lat: +hit.lat, lon: +hit.lon, label: hit.display_name.split(",").slice(0, 2).join(",") };
}
