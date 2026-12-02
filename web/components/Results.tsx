"use client";
import { useEffect, useState } from "react";
import { type Analysis, type Match, type Material } from "@/lib/api";
import { savedPlace, type Catalog, type Place, type Product } from "@/lib/vendors";
import PassportModal from "./PassportModal";
import { CarbonCard, LocationBar, NearbyVendors, VendorPassport } from "./Vendors";

type Near = { place: Place | null; radius: number; onVendor: (p: Product, c: Catalog) => void };

function Group({ g, onOpen, near }: { g: Material; onOpen: (m: Match) => void; near: Near }) {
  const labels = [g.type, ...g.matches.map((m) => m.category)];
  return <div className="group">
    <div className="recognition-panel">
      <div className="label">Fitwell recognition</div><strong style={{ fontSize: 18 }}>{g.type}</strong>
      {g.flagged && <span className="pill warn">Check: may include an object</span>}
      <div className="samples">{g.samples.map((s, i) => <img key={i} src={s.image} alt={`Recognised sample ${i + 1}`} />)}</div>
      <div className="recognition-meta"><span>Detected material</span><b>{g.label || g.type}</b><span>Material confidence</span><b>{Math.round(g.material_confidence * 100)}%</b><span>Type agreement</span><b>{Math.round(g.type_agreement * 100)}%</b></div>
    </div>
    <div className="repository-matches"><div className="label">Repository material matches</div><div className="matches">
      {g.matches.map((m) => <button key={m.lib_index} className="match" onClick={() => onOpen(m)}><img src={m.thumb} alt={m.passport.name} loading="lazy" /><div><b>{m.passport.name}</b><span>{m.category} · {Math.round(m.score * 100)}% similar</span><small>{m.passport.source || "Fitwell material dataset"}</small></div></button>)}
    </div></div>
    {/* CO2 for this material type + vendors near the chosen place (Barcelona catalogue) */}
    <div style={{ gridColumn: "1 / -1" }}>
      <CarbonCard labels={labels} />
      <NearbyVendors labels={labels} place={near.place} radius={near.radius} onOpen={near.onVendor} />
    </div>
  </div>;
}

export default function Results({ data }: { data: Analysis }) {
  const [open, setOpen] = useState<Match | null>(null);
  const [place, setPlace] = useState<Place | null>(null);
  const [radius, setRadius] = useState(25);
  const [vendor, setVendor] = useState<{ p: Product; c: Catalog } | null>(null);
  useEffect(() => { setPlace(savedPlace()); }, []);
  const near: Near = { place, radius, onVendor: (p, c) => setVendor({ p, c }) };
  const clean = data.materials.filter((g) => !g.flagged), flagged = data.materials.filter((g) => g.flagged);
  return <section style={{ marginTop: 28 }}><h2 style={{ marginBottom: 4 }}>{clean.length} material{clean.length === 1 ? "" : "s"} recognised</h2><p style={{ color: "var(--muted)", marginTop: 0 }}>The trained model recognises the upload on the left. Repository materials and rendered previews appear on the right. Set a location to see vendors, prices and CO₂ under each material.</p>
    <LocationBar place={place} setPlace={setPlace} radius={radius} setRadius={setRadius} />
    {clean.map((g, i) => <Group key={i} g={g} onOpen={setOpen} near={near} />)}
    {flagged.length > 0 && <details className="flagged"><summary>{flagged.length} additional detected region{flagged.length > 1 ? "s" : ""}</summary>{flagged.map((g, i) => <Group key={i} g={g} onOpen={setOpen} near={near} />)}</details>}
    {data.materials.length === 0 && <p className="status">No material found. Try a closer or brighter photo.</p>}{open && <PassportModal m={open} onClose={() => setOpen(null)} />}
    {vendor && <VendorPassport p={vendor.p} cat={vendor.c} place={place}
      onOpen={(p) => setVendor({ p, c: vendor.c })} onClose={() => setVendor(null)} />}
  </section>;
}
