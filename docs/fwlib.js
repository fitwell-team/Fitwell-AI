// Fitwell shared helpers for every tool (room, planner, 3D Studio, search):
//  - FW.lib: "My library" of saved ❤ and rejected ✕ materials, kept in this browser (localStorage "fw_library")
//  - FW.cost: rough renovation cost per m² (material + fitting) by material family. Estimates, work in progress.
//  - FW.model: calls the trained Fitwell model on Hugging Face (same REST calls as the main site).
(() => {
  const KEY = 'fw_library';
  const read = () => { try { return Object.assign({ saved: {}, rejected: {} }, JSON.parse(localStorage.getItem(KEY) || '{}')); } catch (e) { return { saved: {}, rejected: {} }; } };
  const write = d => { try { localStorage.setItem(KEY, JSON.stringify(d)); } catch (e) { /* storage full or blocked */ } window.dispatchEvent(new CustomEvent('fwlib')); };
  const lib = {
    all: read,
    state(id) { const d = read(); return d.saved[id] ? 'saved' : d.rejected[id] ? 'rejected' : ''; },
    save(item) { const d = read(); delete d.rejected[item.id]; if (d.saved[item.id]) delete d.saved[item.id]; else d.saved[item.id] = { ...item, at: Date.now() }; write(d); },
    reject(item) { const d = read(); delete d.saved[item.id]; if (d.rejected[item.id]) delete d.rejected[item.id]; else d.rejected[item.id] = { ...item, at: Date.now() }; write(d); },
    isRejected(id) { return !!read().rejected[id]; },
    // two small buttons for any material tile: ❤ save, ✕ reject
    buttons(item, onChange) {
      const w = document.createElement('span'); w.className = 'fwlb';
      const s = lib.state(item.id);
      w.innerHTML = `<button title="Save to my library" class="${s === 'saved' ? 'on' : ''}">♥</button><button title="Not for me: hide it" class="${s === 'rejected' ? 'on x' : 'x'}">✕</button>`;
      const [a, b] = w.querySelectorAll('button');
      a.onclick = e => { e.stopPropagation(); lib.save(item); onChange && onChange(); };
      b.onclick = e => { e.stopPropagation(); lib.reject(item); onChange && onChange(); };
      return w;
    },
  };
  const css = document.createElement('style');
  css.textContent = `.fwlb{position:absolute;top:4px;right:4px;display:flex;gap:3px;opacity:0;transition:opacity .15s;z-index:2}
  *:hover>.fwlb,.fwlb:has(.on){opacity:1}.fwlb button{width:22px;height:22px;border-radius:50%;border:0;background:rgba(255,255,255,.92);color:#8A9686;font-size:12px;line-height:22px;padding:0;cursor:pointer;box-shadow:0 1px 4px rgba(0,0,0,.2)}
  .fwlb button.on{background:#C2603F;color:#fff}.fwlb button.x.on{background:#3E4142}`;
  document.head.appendChild(css);

  // Rough Barcelona prices, € per m², supply only and fitting. Ranges, not quotes.
  const COST = {
    wood: { label: 'Wood flooring', mat: [30, 90], fit: [18, 30], waste: .10 },
    tile: { label: 'Tiles', mat: [20, 70], fit: [25, 45], waste: .10 },
    marble: { label: 'Marble & stone', mat: [60, 160], fit: [35, 55], waste: .10 },
    terrazzo: { label: 'Terrazzo', mat: [45, 120], fit: [30, 45], waste: .08 },
    terracotta: { label: 'Terracotta', mat: [25, 60], fit: [25, 40], waste: .10 },
    brick: { label: 'Brick', mat: [30, 75], fit: [35, 55], waste: .08 },
    plaster: { label: 'Plaster', mat: [12, 40], fit: [18, 35], waste: .05 },
    concrete: { label: 'Concrete & microcement', mat: [35, 80], fit: [25, 45], waste: .05 },
    panel: { label: 'Wall panels', mat: [45, 130], fit: [20, 40], waste: .08 },
    paint: { label: 'Paint', mat: [2, 6], fit: [8, 14], waste: 0 },
    wallpaper: { label: 'Wallpaper & fabric', mat: [10, 45], fit: [8, 16], waste: .10 },
    carpet: { label: 'Carpet', mat: [15, 55], fit: [6, 12], waste: .08 },
    metal: { label: 'Metal panels', mat: [60, 180], fit: [30, 50], waste: .05 },
  };
  const famOf = name => {
    const n = String(name || '').toLowerCase();
    if (/terrazzo/.test(n)) return 'terrazzo'; if (/marble|stone|granite|limestone|travertine|slate/.test(n)) return 'marble';
    if (/terracotta/.test(n)) return 'terracotta'; if (/zellige|tile|ceramic|porcelain|mosaic|glass/.test(n)) return 'tile';
    if (/panel|fluted|wainscot|cladding|slat/.test(n)) return 'panel'; if (/wood|oak|walnut|parquet|plank|bamboo|cork/.test(n)) return 'wood';
    if (/brick/.test(n)) return 'brick'; if (/plaster|stucco|lime/.test(n)) return 'plaster'; if (/concrete|cement/.test(n)) return 'concrete';
    if (/paint/.test(n)) return 'paint'; if (/carpet|rug/.test(n)) return 'carpet'; if (/fabric|leather|paper|wallpaper/.test(n)) return 'wallpaper';
    if (/metal|steel|copper|brass/.test(n)) return 'metal'; return null;
  };
  const cost = {
    table: COST, famOf,
    // { lo, hi } for an area in m², material + fitting + waste
    estimate(fam, m2) { const c = COST[fam] || COST.tile; const k = m2 * (1 + c.waste); return { lo: Math.round(k * c.mat[0] + m2 * c.fit[0]), hi: Math.round(k * c.mat[1] + m2 * c.fit[1]) }; },
    perM2(fam) { const c = COST[fam] || COST.tile; return { lo: c.mat[0] + c.fit[0], hi: c.mat[1] + c.fit[1] }; },
    eur: v => '€' + Math.round(v).toLocaleString('en-GB'),
  };

  // The trained model on Hugging Face (Gradio REST API)
  const HOST = 'https://hetakalyani-fitwell-model-server.hf.space';
  const uploads = new WeakMap();
  const model = {
    HOST,
    async upload(blob) { if (uploads.has(blob)) return uploads.get(blob); const fd = new FormData(); fd.append('files', blob, 'image.jpg');
      const r = await fetch(HOST + '/gradio_api/upload', { method: 'POST', body: fd }); if (!r.ok) throw new Error('upload ' + r.status);
      const p = (await r.json())[0]; uploads.set(blob, p); return p; },
    async analyze(blob, mode = 'single', x = .5, y = .5) {
      const path = await model.upload(blob);
      const c = await (await fetch(HOST + '/gradio_api/call/analyze', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ data: [{ path, meta: { _type: 'gradio.FileData' } }, mode, x, y] }) })).json();
      const t = await (await fetch(HOST + '/gradio_api/call/analyze/' + c.event_id)).text();
      const m = t.match(/event: complete\ndata: (.*)/); if (!m) throw new Error('The model did not answer. It may be waking up: try again in a minute.');
      let d = JSON.parse(m[1])[0]; if (typeof d === 'string') d = JSON.parse(d); return d;
    },
  };
  // shrink a picture before sending it (faster upload, same result)
  async function shrink(src, max = 1024) {
    const img = await new Promise((ok, no) => { const i = new Image(); i.crossOrigin = 'anonymous'; i.onload = () => ok(i); i.onerror = no; i.src = src; });
    const k = Math.min(1, max / Math.max(img.naturalWidth, img.naturalHeight)); const c = document.createElement('canvas');
    c.width = Math.round(img.naturalWidth * k); c.height = Math.round(img.naturalHeight * k); c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
    return await new Promise(ok => c.toBlob(ok, 'image/jpeg', .9));
  }
  window.FW = { lib, cost, model, shrink };
})();
