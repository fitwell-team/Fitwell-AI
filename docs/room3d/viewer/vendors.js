// Fitwell · "Vendors near you" for the static site (same catalogue and rules as web/lib/vendors.ts).
// Data: ./data/vendor_catalog.json, built by data/build_vendor_catalog.py.
// Use: FitwellVendors.show("Wood", element) renders location + radius + nearby vendors into element.
// The same file is copied to room3d/viewer/vendors.js for the 3D viewer: edit docs/vendors.js, then copy.
(() => {
  const GROUP_WORDS = [
    ['wallpaper', /wallpaper|wallcovering|papel pintado/i], ['ceramic', /ceramic|tile|porcel|gres|terracotta|azulejo/i],
    ['stone', /stone|marble|granite|slate|terrazzo|m[aá]rmol/i], ['wood', /wood|timber|parquet|oak|roble|laminate|tarima/i],
    ['fabric', /fabric|cloth|textile|carpet|rug|moqueta|curtain|upholster|raffia|velvet|linen/i],
    ['paint', /paint|plaster|enamel|stucco|pintura/i], ['metal', /metal|steel|alumin|iron|brass|copper|acero/i],
    ['glass', /glass|mirror|espejo|vidrio/i], ['cork', /cork|corcho/i], ['concrete', /concrete|cement|asphalt|hormig/i],
    ['brick', /brick|ladrillo/i], ['leather', /leather|piel/i],
  ];
  const NAMES = {wallpaper:'Wallpaper', ceramic:'Ceramic & tile', stone:'Stone', wood:'Wood', fabric:'Fabric & carpet',
    paint:'Paint & plaster', metal:'Metal', glass:'Glass & mirror', cork:'Cork', concrete:'Concrete', brick:'Brick', leather:'Leather'};
  const RADII = [5, 10, 25, 50, 100, 250, 500];
  const KEY = 'fitwell.place';
  let catalog, place, radius = 25, current, host, withCarbon = false;
  try { place = JSON.parse(localStorage.getItem(KEY)); } catch { place = null; }

  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const groupFor = label => (GROUP_WORDS.find(([, re]) => re.test(label || '')) || [])[0] || null;
  const km = (a, b) => {
    const r = Math.PI / 180, dLat = (b.lat - a.lat) * r, dLon = (b.lon - a.lon) * r;
    const h = Math.sin(dLat / 2) ** 2 + Math.cos(a.lat * r) * Math.cos(b.lat * r) * Math.sin(dLon / 2) ** 2;
    return 12742 * Math.asin(Math.sqrt(h));
  };
  // "kg CO2e per m3" -> "kg CO₂e / m³"
  const unitText = u => String(u || '').replace('CO2e', 'CO₂e').replace(' per ', ' / ').replace(/m2$/, 'm²').replace(/m3$/, 'm³');
  const kmText = d => Number.isFinite(d) ? (d < 10 ? d.toFixed(1) : Math.round(d)) + ' km' : '';
  const price = p => {
    if (p.price == null) return p.price_note || 'Price on request';
    const unit = p.price_unit === 'm2' ? 'm²' : p.price_unit;
    return '€' + p.price.toFixed(2) + (unit ? ' / ' + unit : '') + (p.vat === 'included' ? ' incl. VAT' : p.vat === 'excluded' ? ' excl. VAT' : '');
  };
  const nearest = (p, at) => p.locations.reduce((best, loc) => {
    const d = km(at, loc); return !best || d < best.km ? {p, km: d, loc} : best;
  }, null);
  const search = (group, at, look) => catalog.products
    .filter(p => look ? p.looks_like.includes(group) : p.group === group)
    .map(p => nearest(p, at)).filter(Boolean)
    .sort((a, b) => a.km - b.km || (a.p.price ?? 1e9) - (b.p.price ?? 1e9));
  const clusters = hits => {
    const m = new Map();
    for (const h of hits) {
      const k = h.p.vendor + '|' + (h.p.collection || h.p.category);
      const c = m.get(k) || {vendor: h.p.vendor, collection: h.p.collection, hits: [], km: h.km, min: null};
      c.hits.push(h); c.km = Math.min(c.km, h.km);
      if (h.p.price != null && (c.min == null || h.p.price < c.min)) c.min = h.p.price;
      m.set(k, c);
    }
    return [...m.values()].sort((a, b) => a.km - b.km || (a.min ?? 1e9) - (b.min ?? 1e9));
  };
  // shops without product lists (OpenStreetMap), within the radius, nearest first
  const shopsNear = group => (catalog.shops || []).filter(sh => sh.groups.includes(group))
    .map(sh => ({sh, km: km(place, sh)})).filter(x => x.km <= radius).sort((a, b) => a.km - b.km);
  const shopItem = ({sh, km: d}) => `<li class="shop"><b>${esc(sh.name)}</b> <span>${esc(sh.kind)} · ${kmText(d)}</span>
    <small>${esc(sh.address || 'Address not given')}${sh.opening_hours ? ' · ' + esc(sh.opening_hours) : ''}
    · <a target="_blank" rel="noopener" href="https://www.openstreetmap.org/?mlat=${sh.lat}&mlon=${sh.lon}#map=17/${sh.lat}/${sh.lon}">map</a>${sh.website ? ' · <a target="_blank" rel="noopener" href="' + esc(sh.website) + '">website</a>' : ''}</small></li>`;
  const similar = p => catalog.products
    .filter(q => q.id !== p.id && (q.group === p.group || q.looks_like.includes(p.group)))
    .map(q => (place && nearest(q, place)) || {p: q, km: NaN})
    .sort((a, b) => {
      const s = h => h.p.collection && h.p.collection === p.collection ? 0 : h.p.group === p.group ? 1 : 2;
      const gap = h => p.price != null && h.p.price != null ? Math.abs(h.p.price - p.price) : 1e6;
      return s(a) - s(b) || gap(a) - gap(b);
    }).slice(0, 4);

  const css = document.createElement('style');
  css.textContent = `.fv{margin-top:16px;border-top:1px solid #bdcbbf;padding-top:12px}.fv h3{margin:4px 0 8px;font-size:1.05rem}
.fv .row{display:flex;gap:8px;flex-wrap:wrap;align-items:center}.fv form{display:flex;gap:6px;flex:1;min-width:220px}
.fv input[type=text]{flex:1;padding:9px 12px;border:1px solid #bdcbbf;border-radius:10px;font:inherit;min-width:0}
.fv label{display:flex;gap:8px;align-items:center;font-size:.9rem}.fv button:not(.it){border:1.5px solid #16200F;background:#fff;color:#16200F;border-radius:999px;padding:7px 14px;font:inherit;font-size:.85rem;font-weight:500;cursor:pointer;white-space:nowrap}.fv button:not(.it):hover{background:#E6EFDC}.fv input[type=range]{accent-color:#5C8A3E;flex:1}.fv a{color:#4E7A35}.fv label{margin-top:8px}.fv small,.fv .note{display:block;color:#587269;font-size:.82rem}
.fv ul{list-style:none;margin:6px 0;padding:0}.fv .it{display:flex;justify-content:space-between;gap:10px;width:100%;background:#fff;border:1px solid #dfe5dc;
border-radius:10px;padding:8px 10px;margin:5px 0;font-weight:500;text-align:left;min-height:0}.fv .it span:last-child{color:#587269;font-size:.85rem;white-space:nowrap}
.fv details{margin:6px 0}.fv summary{cursor:pointer;font-weight:600}.fv dl{display:grid;grid-template-columns:110px 1fr;gap:4px 10px;font-size:.9rem}
.fv dt{color:#587269}.fv dd{margin:0;overflow-wrap:anywhere}.fv .pill{display:inline-block;background:#c8ef88;border-radius:99px;padding:2px 9px;font-size:.8rem;margin-right:4px}
.fv .pill.soft{background:#eef1e9}.fv li.shop{padding:6px 2px;border-bottom:1px solid #eef1e9}.fv li.shop span{color:#587269;font-size:.85rem}.fv .fco2{background:#fff;border:1px solid #dfe5dc;border-radius:12px;padding:10px 12px;margin-bottom:12px}
.fv .fco2 b{display:block;font-size:1.2rem;margin:4px 0}.fv .label{font-size:.75rem;letter-spacing:.08em;text-transform:uppercase;color:#587269}@media(max-width:600px){.fv .it{flex-direction:column}.fv dl{grid-template-columns:1fr}}`;
  document.head.append(css);

  async function load() {
    // pages elsewhere (the 3D viewer) set window.FITWELL_CATALOG_URLS; first one that loads wins
    for (const u of window.FITWELL_CATALOG_URLS || ['./data/vendor_catalog.json']) {
      if (catalog) break;
      try { const r = await fetch(u); if (r.ok) catalog = await r.json(); } catch {}
    }
    if (!catalog) throw Error('catalogue not found');
    return catalog;
  }
  function setPlace(p) { place = p; try { localStorage.setItem(KEY, JSON.stringify(p)); } catch {} render(); }

  function bar() {
    const i = Math.max(0, RADII.indexOf(radius));
    return `<div class="row"><button type="button" data-act="gps">Use my location</button>
      <form data-act="city"><input type="text" name="q" placeholder="or type a city, e.g. Barcelona" aria-label="City or address"><button>Search</button></form></div>
      <label>Within <b>${RADII[i]} km</b><input type="range" min="0" max="${RADII.length - 1}" value="${i}" data-act="radius" aria-label="Search radius"></label>
      <span class="note" data-msg>${place ? 'Showing vendors near <b>' + esc(place.label) + '</b>.' : 'Set a location to see vendors, prices and stock notes for this material.'}</span>`;
  }
  const item = h => `<li><button type="button" class="it" data-id="${esc(h.p.id)}"><span>${esc(h.p.name)}<small>${esc(h.p.spec)}</small></span><span>${esc(price(h.p))} · ${kmText(h.km)}</span></button></li>`;

  function listHtml(group) {
    if (!group) return '<p class="note">No vendor catalogue for this material yet.</p>';
    if (!place) return '';
    const all = search(group, place), inside = all.filter(h => h.km <= radius);
    const look = search(group, place, true).filter(h => h.km <= radius);
    const cl = clusters(inside);
    let s = `<h3>${esc(NAMES[group])} · ${inside.length} product${inside.length === 1 ? '' : 's'} within ${radius} km</h3>`;
    if (!cl.length) s += `<p class="note">No product lists within ${radius} km.${all.length ? ' Nearest: <b>' + esc(all[0].p.vendor) + '</b>, ' + kmText(all[0].km) + ' away. Widen the radius to see it.' : ' The catalogue has no products for this material yet.'}</p>`;
    s += cl.slice(0, 12).map(c => `<details${cl.length === 1 ? ' open' : ''}><summary>${esc(c.vendor)}${c.collection ? ' · ' + esc(c.collection) : ''}
      <small>${c.hits.length} product${c.hits.length === 1 ? '' : 's'}${c.min != null ? ' · from €' + c.min.toFixed(2) : ''} · ${kmText(c.km)}</small></summary>
      <ul>${c.hits.slice(0, 30).map(item).join('')}</ul></details>`).join('');
    if (cl.length > 12) s += `<p class="note">and ${cl.length - 12} more collections. Lower the radius or open the Next.js site to see all.</p>`;
    if (look.length) s += `<details><summary>Similar look in other materials · ${look.length} nearby</summary><ul>${look.slice(0, 12).map(item).join('')}</ul></details>`;
    const shops = shopsNear(group);
    if (shops.length) s += `<details${cl.length ? '' : ' open'}><summary>Other shops nearby that may sell ${esc((NAMES[group] || group).toLowerCase())} · ${shops.length}</summary>
      <ul>${shops.slice(0, 15).map(shopItem).join('')}</ul><small>No product list or prices for these shops. ${esc(catalog.shops_licence || '')}</small></details>`;
    return s;
  }

  function passportHtml(p) {
    const ref = catalog.carbon_reference[p.group], here = place && nearest(p, place);
    const co2 = p.carbon_kgco2e != null ? p.carbon_kgco2e + ' kg CO₂e (product figure)'
      : ref ? `${ref.value} ${esc(unitText(ref.unit))}<small>Reference for ${esc((NAMES[p.group] || p.group).toLowerCase())}, not this product: ${esc(ref.source)}, ${esc(ref.record)}, ${esc(ref.stage)}. ${ref.url ? '<a target="_blank" rel="noopener" href="' + esc(ref.url) + '">Example source record</a>' : ''}</small>` : 'No figure yet';
    const where = p.locations.map(l => `${esc(l.address)}${here && here.loc.address === l.address ? ' · ' + kmText(here.km) + ' away' : ''}
      <a target="_blank" rel="noopener" href="https://www.openstreetmap.org/?mlat=${l.lat}&mlon=${l.lon}#map=15/${l.lat}/${l.lon}">map</a><small>Map position approximate (${esc(l.precision)})</small>`).join('<br>');
    return `<button type="button" data-act="back">← Back to vendors</button>
      <h3>${esc(p.name)}</h3><span class="pill">${esc(NAMES[p.group] || p.group)}</span>${p.looks_like.map(l => '<span class="pill soft">looks like ' + esc((NAMES[l] || l).toLowerCase()) + '</span>').join('')}
      <dl><dt>Vendor</dt><dd>${esc(p.vendor)}${p.brand ? ' · ' + esc(p.brand) : ''}${p.collection ? ' · ' + esc(p.collection) + ' collection' : ''}</dd>
      <dt>Specification</dt><dd>${esc(p.spec) || 'Not given'}</dd>
      <dt>Price</dt><dd>${esc(price(p))}${p.box_price_incl_vat != null ? ' · €' + p.box_price_incl_vat.toFixed(2) + ' per box incl. VAT' + (p.m2_per_box ? ' (' + p.m2_per_box + ' m²)' : '') : ''}${p.price != null && p.price_note ? '<small>' + esc(p.price_note) + '</small>' : ''}</dd>
      <dt>Where</dt><dd>${where}<small>${esc(p.location_note)}</small></dd>
      <dt>Stock</dt><dd>${esc(p.stock || 'Not verified')}${p.lead_time_days ? ' · lead time ' + esc(p.lead_time_days) + ' days' : ''}</dd>
      <dt>CO₂</dt><dd>${co2}</dd>
      <dt>Product page</dt><dd>${p.url ? '<a target="_blank" rel="noopener" href="' + esc(p.url) + '">' + esc(p.url) + '</a>' : 'Not given'}</dd>
      <dt>Checked</dt><dd>${esc(p.checked || 'Not given')}${p.notes ? '<small>' + esc(p.notes) + '</small>' : ''}</dd>
      <dt>Data</dt><dd><small>${esc(p.source)}</small></dd></dl>
      ${similar(p).length ? '<h3>Similar products</h3><ul>' + similar(p).map(item).join('') + '</ul>' : ''}`;
  }

  // Same CO₂ card as the camera page (docs/index.html), for pages that don't have their own
  function carbonHtml(group) {
    const ref = group && catalog.carbon_reference[group];
    if (!ref) return '';
    return `<div class="fco2"><div class="label">CO₂ · ${esc(NAMES[group] || group)}</div>
      <b>${esc(ref.value)} ${esc(unitText(ref.unit))}</b>
      <small>${esc(ref.indicator || 'GWP')} · ${esc(ref.stage)} · ${esc(ref.datasets)} ÖKOBAUDAT dataset${ref.datasets === 1 ? '' : 's'}${ref.url ? ' · <a target="_blank" rel="noopener" href="' + esc(ref.url) + '">example source record</a>' : ''}</small>
      <small>A reference for the material type, not a specific product, and production only. ${ref.value < 0 ? 'A negative value can reflect carbon stored in the material. ' : ''}Later lifecycle stages can change the total.</small></div>`;
  }

  function render(productId) {
    if (!host) return;
    const p = productId && catalog.products.find(q => q.id === productId);
    host.innerHTML = '<div class="fv">' + (p ? passportHtml(p) : (withCarbon ? carbonHtml(groupFor(current)) : '') + '<div class="label">Vendors near you</div>' + bar() + listHtml(groupFor(current))) + '</div>';
    if (p) host.scrollIntoView({block: 'nearest'});
  }

  // opts.carbon: also show the CO₂ card (the camera page has its own, the 3D viewer doesn't)
  async function show(materialName, el, opts = {}) {
    host = el; current = materialName; withCarbon = !!opts.carbon;
    host.innerHTML = '<div class="fv"><p class="note">Loading vendors…</p></div>';
    try { await load(); render(); }
    catch { host.innerHTML = '<div class="fv"><p class="note">The vendor catalogue could not be loaded.</p></div>'; return; }
    if (host.dataset.wired) return;
    host.dataset.wired = '1';
    const msg = t => { const m = host.querySelector('[data-msg]'); if (m) m.textContent = t; };
    host.addEventListener('click', e => {
      const b = e.target.closest('button'); if (!b || !host.contains(b)) return;
      if (b.dataset.id) render(b.dataset.id);
      else if (b.dataset.act === 'back') render();
      else if (b.dataset.act === 'gps') {
        if (!navigator.geolocation) return msg('This browser cannot share its location. Type a city instead.');
        msg('Finding your location…');
        navigator.geolocation.getCurrentPosition(pos => setPlace({lat: pos.coords.latitude, lon: pos.coords.longitude, label: 'Your location'}),
          () => msg('Location was not shared. Type a city instead.'), {timeout: 10000, maximumAge: 600000});
      }
    });
    host.addEventListener('submit', async e => {
      e.preventDefault();
      const q = new FormData(e.target).get('q')?.toString().trim(); if (!q) return;
      msg('Finding the place…');
      try {
        const r = await fetch('https://nominatim.openstreetmap.org/search?format=json&limit=1&q=' + encodeURIComponent(q), {headers: {'Accept-Language': 'en'}});
        const [hit] = r.ok ? await r.json() : [];
        if (!hit) return msg('"' + q + '" was not found. Try a city name, e.g. Barcelona.');
        setPlace({lat: +hit.lat, lon: +hit.lon, label: hit.display_name.split(',').slice(0, 2).join(',')});
      } catch { msg('Place search is not available right now. Try again in a moment.'); }
    });
    // while dragging only update the label; re-list when the slider is released
    host.addEventListener('input', e => {
      if (e.target.dataset.act === 'radius') e.target.previousElementSibling.textContent = RADII[+e.target.value] + ' km';
    });
    host.addEventListener('change', e => {
      if (e.target.dataset.act === 'radius') { radius = RADII[+e.target.value]; render(); }
    });
  }
  window.FitwellVendors = {show, groupFor};
})();
