"use client";
import { useEffect, useState } from "react";
import {
  clusters, findPlace, GROUP_NAMES, groupFor, kmText, loadCatalog, myLocation, priceText, savePlace, search, shopsNear,
  similar, unitText,
  type Catalog, type Hit, type Place, type Product,
} from "@/lib/vendors";

export const RADII = [5, 10, 25, 50, 100, 250, 500];

/** "Vendors near …" bar: use my location, or type a city; radius slider. */
export function LocationBar({ place, setPlace, radius, setRadius }: {
  place: Place | null; setPlace: (p: Place) => void; radius: number; setRadius: (r: number) => void;
}) {
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  async function go(f: () => Promise<Place>) {
    setBusy(true); setErr(null);
    try { const p = await f(); savePlace(p); setPlace(p); } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  }
  const i = Math.max(0, RADII.indexOf(radius));
  return (
    <div className="locbar">
      <div className="label">Vendors near you</div>
      <div className="locrow">
        <button className="btn light" disabled={busy} onClick={() => go(myLocation)}>Use my location</button>
        <form onSubmit={(e) => { e.preventDefault(); if (q.trim()) go(() => findPlace(q.trim())); }}>
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="or type a city, e.g. Barcelona" aria-label="City or address" />
          <button className="btn" disabled={busy || !q.trim()}>Search</button>
        </form>
        <label className="radius">
          Within <b>{RADII[i]} km</b>
          <input type="range" min={0} max={RADII.length - 1} step={1} value={i}
            onChange={(e) => setRadius(RADII[+e.target.value])} aria-label="Search radius" />
        </label>
      </div>
      <div className="locnote">
        {busy ? "Finding the place…" : err ? <span className="error">{err}</span>
          : place ? <>Showing vendors near <b>{place.label}</b>.</> : "Set a location to see vendors, prices and stock notes for each material."}
      </div>
    </div>
  );
}

/** CO₂ for the material type: the same ÖKOBAUDAT values as the camera page (docs/index.html). */
export function CarbonCard({ labels }: { labels: (string | undefined)[] }) {
  const [cat, setCat] = useState<Catalog | null>(null);
  useEffect(() => { loadCatalog().then(setCat).catch(() => setCat(null)); }, []);
  const group = groupFor(...labels);
  const ref = group && cat ? cat.carbon_reference[group] : undefined;
  if (!group || !ref) return null;
  return (
    <div className="co2card">
      <div className="label">CO₂ · {GROUP_NAMES[group] ?? group}</div>
      <b>{ref.value} {unitText(ref.unit)}</b>
      <small>
        {ref.indicator ?? "GWP"} · {ref.stage} · {ref.datasets ?? 1} ÖKOBAUDAT dataset{ref.datasets === 1 ? "" : "s"}
        {ref.url && <> · <a href={ref.url} target="_blank" rel="noreferrer">example source record</a></>}
      </small>
      <small>
        A reference for the material type, not a specific product, and production only.
        {ref.value < 0 ? " A negative value can reflect carbon stored in the material." : ""} Later lifecycle stages
        can change the total.
      </small>
    </div>
  );
}

/** Vendor products for one recognised material, grouped by vendor + collection. */
export function NearbyVendors({ labels, place, radius, onOpen }: {
  labels: (string | undefined)[]; place: Place | null; radius: number; onOpen: (p: Product, catalog: Catalog) => void;
}) {
  const [cat, setCat] = useState<Catalog | null>(null);
  const [err, setErr] = useState(false);
  const [openKey, setOpenKey] = useState<string | null>(null);
  const [showAll, setShowAll] = useState(false);
  useEffect(() => { loadCatalog().then(setCat).catch(() => setErr(true)); }, []);
  const group = groupFor(...labels);
  if (!place) return null;
  if (err) return <div className="vendors"><p className="status">The vendor catalogue could not be loaded.</p></div>;
  if (!cat) return <div className="vendors"><p className="status">Loading vendors…</p></div>;
  if (!group) return <div className="vendors"><p className="status">No vendor catalogue for this material yet.</p></div>;

  const all = search(cat, group, place);
  const inside = all.filter((h) => h.km <= radius);
  const look = search(cat, group, place, true).filter((h) => h.km <= radius);
  const shown = clusters(inside);
  const shops = shopsNear(cat, group, place, radius);
  return (
    <div className="vendors">
      <h3>{GROUP_NAMES[group] ?? group} · {inside.length} product{inside.length === 1 ? "" : "s"} within {radius} km</h3>
      {shown.length === 0 && (
        <p className="status">
          No product lists within {radius} km.
          {all.length > 0 ? <> Nearest: <b>{all[0].p.vendor}</b>, {kmText(all[0].km)} away. Widen the radius to see it.</> : " The catalogue has no products for this material yet."}
        </p>
      )}
      {(showAll ? shown : shown.slice(0, 8)).map((c) => (
        <div key={c.key} className="cluster">
          <button className="clhead" onClick={() => setOpenKey(openKey === c.key ? null : c.key)} aria-expanded={openKey === c.key}>
            <span><b>{c.vendor}</b>{c.collection ? ` · ${c.collection}` : ""}</span>
            <span className="muted">{c.hits.length} product{c.hits.length === 1 ? "" : "s"}
              {c.minPrice != null ? ` · from €${c.minPrice.toFixed(2)}` : ""} · {kmText(c.km)}</span>
          </button>
          {(openKey === c.key || shown.length === 1) && (
            <ul>{c.hits.slice(0, 30).map((h) => <ProductRow key={h.p.id} h={h} onOpen={() => onOpen(h.p, cat)} />)}
              {c.hits.length > 30 && <li className="muted">and {c.hits.length - 30} more variants</li>}</ul>
          )}
        </div>
      ))}
      {shown.length > 8 && (
        <button className="btn light" style={{ margin: "8px 0" }} onClick={() => setShowAll(!showAll)}>
          {showAll ? "Show fewer" : `Show all ${shown.length} collections`}
        </button>
      )}
      {shops.length > 0 && (
        <details className="lookalike" open={shown.length === 0}>
          <summary>Other shops nearby that may sell {(GROUP_NAMES[group] ?? group).toLowerCase()} · {shops.length}</summary>
          <ul>{shops.slice(0, 15).map(({ sh, km: d }) => (
            <li key={sh.id} className="shop"><b>{sh.name}</b> <span className="muted">{sh.kind} · {kmText(d)}</span>
              <small>{sh.address || "Address not given"}{sh.opening_hours ? ` · ${sh.opening_hours}` : ""}
                {" · "}<a href={`https://www.openstreetmap.org/?mlat=${sh.lat}&mlon=${sh.lon}#map=17/${sh.lat}/${sh.lon}`} target="_blank" rel="noreferrer">map</a>
                {sh.website && <>{" · "}<a href={sh.website} target="_blank" rel="noreferrer">website</a></>}</small>
            </li>))}</ul>
          <small>No product list or prices for these shops. {cat.shops_licence}</small>
        </details>
      )}
      {look.length > 0 && (
        <details className="lookalike">
          <summary>Similar look in other materials · {look.length} nearby (e.g. {GROUP_NAMES[look[0].p.group] ?? look[0].p.group} that looks like {GROUP_NAMES[group]?.toLowerCase() ?? group})</summary>
          <ul>{look.slice(0, 12).map((h) => <ProductRow key={h.p.id} h={h} onOpen={() => onOpen(h.p, cat)} />)}</ul>
        </details>
      )}
    </div>
  );
}

function ProductRow({ h, onOpen }: { h: Hit; onOpen: () => void }) {
  return (
    <li>
      <button className="prow" onClick={onOpen}>
        <span>{h.p.name}<small>{h.p.spec}</small></span>
        <span className="muted">{priceText(h.p)} · {kmText(h.km)}</span>
      </button>
    </li>
  );
}

/** Vendor product passport: price, where, stock note, CO2 reference, source, similar products. */
export function VendorPassport({ p, cat, place, onOpen, onClose }: {
  p: Product; cat: Catalog; place: Place | null; onOpen: (p: Product) => void; onClose: () => void;
}) {
  useEffect(() => {
    const k = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", k); return () => window.removeEventListener("keydown", k);
  }, [onClose]);
  const ref = cat.carbon_reference[p.group];
  const near = place ? search(cat, p.group, place).find((h) => h.p.id === p.id) : undefined;
  const sim = similar(cat, p, place);
  return (
    <div className="modal" onClick={onClose} role="dialog" aria-modal="true" aria-label={`Vendor passport: ${p.name}`}>
      <div className="card vcard" onClick={(e) => e.stopPropagation()}>
        <div>
          <div className="label">Material passport · vendor product</div>
          <h2 style={{ margin: "4px 0 6px" }}>{p.name}</h2>
          <span className="pill">{GROUP_NAMES[p.group] ?? p.group}</span>{" "}
          {p.looks_like.map((l) => <span key={l} className="pill soft">looks like {GROUP_NAMES[l]?.toLowerCase() ?? l}</span>)}
          <dl>
            <dt>Vendor</dt><dd>{p.vendor}{p.brand ? ` · ${p.brand}` : ""}{p.collection ? ` · ${p.collection} collection` : ""}</dd>
            <dt>Specification</dt><dd>{p.spec || "Not given"}</dd>
            <dt>Price</dt><dd>{priceText(p)}
              {p.box_price_incl_vat != null && <> · €{p.box_price_incl_vat.toFixed(2)} per box incl. VAT{p.m2_per_box ? ` (${p.m2_per_box} m²)` : ""}</>}
              {p.price != null && p.price_note && <small>{p.price_note}</small>}</dd>
            <dt>Where</dt><dd>
              {p.locations.map((l) => (
                <div key={l.address}>{l.address}{near && near.loc.address === l.address ? ` · ${kmText(near.km)} away` : ""}{" "}
                  <a href={`https://www.openstreetmap.org/?mlat=${l.lat}&mlon=${l.lon}#map=15/${l.lat}/${l.lon}`} target="_blank" rel="noreferrer">map</a>
                  <small>Map position approximate ({l.precision})</small></div>
              ))}
              <small>{p.location_note}</small></dd>
            <dt>Stock</dt><dd>{p.stock || "Not verified"}{p.lead_time_days ? ` · lead time ${p.lead_time_days} days` : ""}</dd>
            <dt>CO₂</dt><dd>
              {p.carbon_kgco2e != null ? <>{p.carbon_kgco2e} kg CO₂e (product figure)</>
                : ref ? <>{ref.value} {unitText(ref.unit)}<small>Reference for {(GROUP_NAMES[p.group] ?? p.group).toLowerCase()}, not this product: {ref.source}, {ref.record}, {ref.stage}.{" "}
                  {ref.url && <a href={ref.url} target="_blank" rel="noreferrer">Example source record</a>}</small></>
                  : "No figure yet"}</dd>
            <dt>Product page</dt><dd>{p.url ? <a href={p.url} target="_blank" rel="noreferrer">{p.url}</a> : "Not given"}</dd>
            <dt>Checked</dt><dd>{p.checked || "Not given"}{p.notes ? <small>{p.notes}</small> : null}</dd>
            <dt>Data</dt><dd><small>{p.source}</small></dd>
          </dl>
          {sim.length > 0 && <>
            <div className="label" style={{ marginTop: 14 }}>Similar products</div>
            <ul className="simlist">{sim.map((h) => (
              <li key={h.p.id}><button className="prow" onClick={() => onOpen(h.p)}>
                <span>{h.p.name}<small>{h.p.vendor}{h.p.collection ? ` · ${h.p.collection}` : ""}</small></span>
                <span className="muted">{priceText(h.p)}{Number.isFinite(h.km) ? ` · ${kmText(h.km)}` : ""}</span>
              </button></li>))}</ul>
          </>}
          <div style={{ marginTop: 18 }}><button className="btn" onClick={onClose}>Close</button></div>
        </div>
      </div>
    </div>
  );
}
