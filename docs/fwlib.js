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
  // Second opinion from the Fitwell texture library: colour, grain and speckle of the picture
  // against the 43 library textures (helps where the model mixes up e.g. terrazzo and marble).
  const texmatch = (() => {
    let lib = null;
    const lab = (r, g, b) => { const f = v => { v /= 255; return v > .04045 ? Math.pow((v + .055) / 1.055, 2.4) : v / 12.92; };
      const R = f(r), G = f(g), B = f(b); const X = (R * .4124 + G * .3576 + B * .1805) / .9505, Y = R * .2126 + G * .7152 + B * .0722, Z = (R * .0193 + G * .1192 + B * .9505) / 1.089;
      const h = t => t > .008856 ? Math.cbrt(t) : 7.787 * t + 16 / 116; return [116 * h(Y) - 16, 500 * (h(X) - h(Y)), 200 * (h(Y) - h(Z))]; };
    function feat(img, kf = .8) {
      const N = 48, c = document.createElement('canvas'); c.width = c.height = N; const g = c.getContext('2d');
      const w = img.naturalWidth || img.width, h = img.naturalHeight || img.height, k = Math.min(w, h) * kf;
      g.drawImage(img, (w - k) / 2, (h - k) / 2, k, k, 0, 0, N, N); const d = g.getImageData(0, 0, N, N).data;
      const L = [], A = [], B = []; for (let i = 0; i < N * N; i++) { const x = lab(d[i * 4], d[i * 4 + 1], d[i * 4 + 2]); L.push(x[0]); A.push(x[1]); B.push(x[2]); }
      const mean = a => a.reduce((s, v) => s + v, 0) / a.length, sd = a => { const m = mean(a); return Math.sqrt(mean(a.map(v => (v - m) ** 2))); };
      let sp = 0, gx = 0, gy = 0, chro = [];
      for (let y = 2; y < N - 2; y++) for (let x = 2; x < N - 2; x++) { let s = 0; for (let j = -2; j <= 2; j++) for (let i = -2; i <= 2; i++) s += L[(y + j) * N + x + i];
        const v = L[y * N + x]; if (Math.abs(v - s / 25) > 9) sp++; gx += Math.abs(v - L[y * N + x - 1]); gy += Math.abs(v - L[(y - 1) * N + x]);
        chro.push(Math.hypot(A[y * N + x] - mean([A[y * N + x]]), 0)); }
      const cs = Math.hypot(sd(A), sd(B));
      return { L: mean(L), a: mean(A), b: mean(B), sdL: sd(L), sp: sp / ((N - 4) ** 2), cs, an: Math.abs(Math.log((gx + 1) / (gy + 1))) };
    }
    const dist = (p, q) => Math.abs(p.L - q.L) / 18 + Math.hypot(p.a - q.a, p.b - q.b) / 12 + Math.abs(p.sdL - q.sdL) / 6 + Math.abs(p.sp - q.sp) / .08 + Math.abs(p.cs - q.cs) / 4 + Math.abs(p.an - q.an) / .5;
    const loadImg = src => new Promise((ok, no) => { const i = new Image(); i.crossOrigin = 'anonymous'; i.onload = () => ok(i); i.onerror = no; i.src = src; });
    async function load(base) { if (lib) return lib; const items = await (await fetch(base + 'materials.json')).json();
      lib = (await Promise.all(items.map(async m => { try { return { ...m, base, f: await (async () => { const i = await loadImg(base + m.file); return [.8, .4].map(k => feat(i, k)); })() }; } catch (e) { return null; } }))).filter(Boolean); return lib; }
    // best library matches for a picture (src = url / data uri, or an <img>)
    async function closest(src, base = './materials/', n = 3) {
      const L = await load(base), im = typeof src === 'string' ? await loadImg(src) : src, fs = [.8, .53, .4, .27].map(k => feat(im, k));
      return L.map(m => ({ name: m.name, category: m.category, thumb: base + m.thumb, file: base + m.file, tile_m: m.tile_m, d: Math.min(...fs.flatMap(f => m.f.map(g => dist(f, g)))) })).sort((a, b) => a.d - b.d).slice(0, n);
    }
    // families the model is known to mix up; when the closest library texture is clearly another of these, trust the texture
    const MIX = ['marble', 'terrazzo', 'plaster', 'concrete', 'tile'];
    // top = closest(src, base, 43): the full ranked list
    function decide(modelType, top) { const mf = famOf(modelType || ''), b = top && top[0]; if (!b) return { fam: mf, by: 'model' };
      const fo = t => famOf(t.category + ' ' + t.name), tf = fo(b);
      if (!mf) return { fam: tf, by: 'library', match: b };
      const own = top.find(t => fo(t) === mf), margin = tf === 'terrazzo' ? .08 : .3;   // the model's own family must be clearly further away
      if (tf !== mf && MIX.includes(mf) && MIX.includes(tf) && (!own || own.d - b.d > margin)) return { fam: tf, by: 'library', match: b, model: mf };
      return { fam: mf, by: 'model', match: own || b }; }
    return { closest, decide, feat };
  })();

  /* ---------- accounts (Supabase email sign-in) and My library in the cloud ----------
     Signed out: the library lives in this browser. Signed in: every change is also saved to the user's own rows
     (table library_items, see supabase/library.sql), and the library follows them to any device. */
  const BASE = (document.currentScript && document.currentScript.src || location.href).replace(/[^/]*$/, '');
  const cfgReady = window.FITWELL_CONFIG ? Promise.resolve() : new Promise(ok => { const t = document.createElement('script'); t.src = BASE + 'fw-config.js'; t.onload = t.onerror = () => ok(); document.head.appendChild(t); });
  const SKEY = 'fw_session';
  const readS = () => { try { return JSON.parse(localStorage.getItem(SKEY) || 'null'); } catch (e) { return null; } };
  const writeS = v => { try { v ? localStorage.setItem(SKEY, JSON.stringify(v)) : localStorage.removeItem(SKEY); } catch (e) { } window.dispatchEvent(new CustomEvent('fwaccount')); };
  // the magic link comes back as #access_token=…&refresh_token=…: keep the session, then go to My library
  (() => { const h = new URLSearchParams(location.hash.slice(1));
    if (h.get('access_token')) { writeS({ access_token: h.get('access_token'), refresh_token: h.get('refresh_token'), expires_at: Date.now() / 1000 + (+h.get('expires_in') || 3600), email: '' });
      history.replaceState(null, '', location.pathname + '#library'); }
    else if (h.get('error_description')) { const msg = h.get('error_description'); history.replaceState(null, '', location.pathname + '#library'); setTimeout(() => alert('Sign-in link problem: ' + msg + '. Ask for a new link.'), 300); } })();
  const account = {
    async cfg() { await cfgReady; const c = window.FITWELL_CONFIG || {}; return c.supabaseUrl && c.supabaseAnonKey ? { url: c.supabaseUrl.replace(/\/$/, ''), key: c.supabaseAnonKey } : null; },
    user() { const s = readS(); return s ? { email: s.email } : null; },
    async token() { let s = readS(); if (!s) return null; const c = await account.cfg(); if (!c) return null;
      if (s.expires_at - Date.now() / 1000 < 60) {
        const r = await fetch(c.url + '/auth/v1/token?grant_type=refresh_token', { method: 'POST', headers: { apikey: c.key, 'Content-Type': 'application/json' }, body: JSON.stringify({ refresh_token: s.refresh_token }) });
        if (!r.ok) { writeS(null); return null; } const j = await r.json();
        s = { access_token: j.access_token, refresh_token: j.refresh_token, expires_at: Date.now() / 1000 + (j.expires_in || 3600), email: (j.user && j.user.email) || s.email }; writeS(s); }
      return s.access_token; },
    // sends a one-click sign-in link by email (no password)
    async signIn(email) { const c = await account.cfg(); if (!c) throw new Error('Accounts are not set up on this site yet.');
      const back = BASE + 'index.html';
      const r = await fetch(c.url + '/auth/v1/otp?redirect_to=' + encodeURIComponent(back), { method: 'POST', headers: { apikey: c.key, 'Content-Type': 'application/json' }, body: JSON.stringify({ email, create_user: true }) });
      if (!r.ok) { let m = r.status + ''; try { const j = await r.json(); m = j.msg || j.message || j.error_description || m; } catch (e) { } throw new Error(m); } },
    signOut() { writeS(null); },
    async rest(path, opt = {}) { const c = await account.cfg(), t = await account.token(); if (!c || !t) return null;
      const r = await fetch(c.url + '/rest/v1/' + path, { ...opt, headers: { apikey: c.key, Authorization: 'Bearer ' + t, 'Content-Type': 'application/json', ...(opt.headers || {}) } });
      if (!r.ok) throw new Error('library ' + r.status); return r.status === 204 ? null : r.json().catch(() => null); },
    async load() { const t = await account.token(); if (!t) return; const c = await account.cfg();
      const s = readS(); if (s && !s.email) { try { const u = await (await fetch(c.url + '/auth/v1/user', { headers: { apikey: c.key, Authorization: 'Bearer ' + t } })).json(); s.email = u.email || ''; writeS(s); } catch (e) { } }
      await sync.pull(); },
  };
  const sync = {
    async push(id, state, item) { if (!account.user()) return; try {
      if (!state) await account.rest('library_items?id=eq.' + encodeURIComponent(id), { method: 'DELETE' });
      else await account.rest('library_items?on_conflict=user_id,id', { method: 'POST', headers: { Prefer: 'resolution=merge-duplicates,return=minimal' }, body: JSON.stringify({ id, state, item, updated_at: new Date().toISOString() }) });
    } catch (e) { console.warn('library sync', e); } },
    // the cloud copy wins; anything only in this browser is uploaded (first sign-in brings the local library along)
    async pull() { let rows; try { rows = await account.rest('library_items?select=id,state,item'); } catch (e) { console.warn(e); return; } if (!rows) return;
      const d = read(), seen = new Set(rows.map(r => r.id));
      for (const k of ['saved', 'rejected']) for (const [id, it] of Object.entries(d[k])) if (!seen.has(id)) await sync.push(id, k, it);
      const n = { saved: {}, rejected: {} }; for (const r of rows) n[r.state][r.id] = r.item;
      for (const k of ['saved', 'rejected']) for (const [id, it] of Object.entries(d[k])) if (!seen.has(id)) n[k][id] = it;
      write(n); },
  };
  // every change made with ♥ / ✕ is also saved for the signed-in user
  const _save = lib.save, _reject = lib.reject;
  lib.save = item => { _save(item); const st = lib.state(item.id); sync.push(item.id, st, st ? read()[st][item.id] : null); };
  lib.reject = item => { _reject(item); const st = lib.state(item.id); sync.push(item.id, st, st ? read()[st][item.id] : null); };
  lib.put = item => { const d = read(); delete d.rejected[item.id]; d.saved[item.id] = { ...(d.saved[item.id] || {}), ...item, at: (d.saved[item.id] || {}).at || Date.now() }; write(d); sync.push(item.id, 'saved', d.saved[item.id]); };
  lib.remove = id => { const d = read(); delete d.saved[id]; delete d.rejected[id]; write(d); sync.push(id, null); };
  lib.images = () => Object.values(read().saved).filter(t => t.kind === 'image').sort((a, b) => (b.at || 0) - (a.at || 0));

  // Typical values per material family, for a picture with no product behind it. Estimates, not product data.
  const CARBON = { wood: [5, 15], tile: [10, 20], marble: [15, 45], terrazzo: [15, 25], terracotta: [10, 20], brick: [15, 30], plaster: [3, 8], concrete: [10, 25],
    panel: [5, 15], paint: [0.5, 1.5], wallpaper: [1, 4], carpet: [8, 20], metal: [30, 90] };
  const FIRE = { wood: 'Cfl-s1 (treated) to Dfl', tile: 'A1fl', marble: 'A1fl', terrazzo: 'A1fl', terracotta: 'A1fl', brick: 'A1', plaster: 'A1', concrete: 'A1fl',
    panel: 'B-s1,d0 (treated) to D-s2,d0', paint: 'as the wall behind it', wallpaper: 'B-s1,d0', carpet: 'Bfl-s1 to Cfl-s1', metal: 'A1' };
  const estimate = fam => fam ? { fam, label: (COST[fam] || {}).label || fam, cost: cost.perM2(fam), carbon: CARBON[fam] || null, fire: FIRE[fam] || null } : null;
  const toData = blob => new Promise(ok => { const fr = new FileReader(); fr.onload = () => ok(fr.result); fr.readAsDataURL(blob); });
  const hash = str => { let h = 0; for (let i = 0; i < str.length; i += 7) h = (h * 31 + str.charCodeAt(i)) | 0; return (h >>> 0).toString(36); };
  // Save a picture from Pinterest, Google or the user's files, then let Fitwell AI read it
  lib.addImage = async (src, meta = {}) => {
    if (src instanceof Blob) src = URL.createObjectURL(src);
    const blob = await shrink(src, 512), data = await toData(blob), id = 'img:' + hash(data) + data.length.toString(36);
    const from = meta.from || 'web', name = meta.name || ({ pinterest: 'From Pinterest', google: 'From Google', upload: 'My photo' }[from] || 'From the web');
    lib.put({ id, kind: 'image', name, src: data, thumb: data, from, url: meta.url || '', status: 'reading' });
    try { const d = await model.analyze(blob, 'single'), g = (d.materials || [])[0] || {}, r = g.read || {};
      const fam = famOf(g.type || '') || null;
      lib.put({ id, status: 'ready', model: d.model, type: g.type || '', fam, colour: g.colour || '',
        read: { pattern: (r.pattern || [])[0]?.name || '', texture: (r.texture || [])[0]?.name || '', feel: (r.feel || []).slice(0, 2).map(f => f.name) },
        est: estimate(fam), products: (g.products || []).slice(0, 6), similar: (g.matches || []).slice(0, 4).map(m => ({ name: (m.passport || {}).name || m.category, category: m.category, thumb: m.thumb, score: m.score })),
        name: meta.name || `${g.type || 'Material'} · ${name.toLowerCase()}` });
    } catch (e) { lib.put({ id, status: 'error', error: String(e.message || e) }); }
    return id; };
  lib.estimate = estimate;

  // Sign-in box usable on every page, and a one-time reminder after the first save
  const CSS = `.fwacc{position:fixed;z-index:9999;inset:0;background:rgba(10,20,8,.45);display:grid;place-items:center;font:14px/1.45 'DM Sans',system-ui,sans-serif}
.fwacc .bx{background:#fff;color:#16200F;border-radius:18px;padding:22px 24px;width:min(400px,92vw);box-shadow:0 20px 60px rgba(0,0,0,.25)}
.fwacc h3{margin:0 0 6px;font-size:19px}.fwacc p{margin:0 0 12px;color:#5C6B57}.fwacc input{width:100%;box-sizing:border-box;padding:11px 12px;border:1px solid #C9D3C3;border-radius:10px;font:inherit}
.fwacc .r{display:flex;gap:8px;margin-top:12px;justify-content:flex-end}.fwacc button{border:0;border-radius:999px;padding:9px 16px;font:inherit;font-weight:600;cursor:pointer;background:#EEF1EB;color:#16200F}
.fwacc button.go{background:#5E8C3E;color:#fff}.fwacc .m{font-size:12.5px;margin-top:8px;color:#5C6B57}
.fwnudge{position:fixed;z-index:9998;right:18px;bottom:18px;background:#AE7C2C;color:#FFFAF2;border-radius:16px;padding:14px 16px;max-width:320px;font:13.5px/1.45 'DM Sans',system-ui,sans-serif;box-shadow:0 12px 36px rgba(122,84,24,.28)}
.fwnudge b{display:block;font-size:14.5px;margin-bottom:3px}.fwnudge .r{display:flex;gap:8px;margin-top:10px}.fwnudge button{border:0;border-radius:999px;padding:7px 14px;font:inherit;font-weight:600;cursor:pointer;background:#FFFAF2;color:#7A5418}
.fwnudge button.x{background:transparent;color:#FFFAF2;opacity:.9}`;
  const accCss = () => { if (!document.getElementById('fwacc-css')) { const st = document.createElement('style'); st.id = 'fwacc-css'; st.textContent = CSS; document.head.appendChild(st); } };
  const escA = t => String(t).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  account.panel = () => { accCss(); const u = account.user(), w = document.createElement('div'); w.className = 'fwacc';
    w.innerHTML = u ? `<div class="bx"><h3>Your Fitwell account</h3><p>Signed in as <b>${escA(u.email || '…')}</b>. Your library, ♥ and ✕ are saved to your account and follow you to any device.</p><div class="r"><button data-k="out">Sign out</button><button class="go" data-k="close">Done</button></div></div>`
      : `<div class="bx"><h3>Sign in to Fitwell</h3><p>Keep your library, saved materials and moodboard on every device. No password: we email you a sign-in link.</p><input type="email" placeholder="you@email.com" autocomplete="email"><div class="m"></div><div class="r"><button data-k="close">Not now</button><button class="go" data-k="send">Send link</button></div></div>`;
    const close = () => w.remove(); w.onclick = e => { if (e.target === w) close(); };
    w.querySelector('[data-k=close]').onclick = close;
    const out = w.querySelector('[data-k=out]'); if (out) out.onclick = () => { account.signOut(); close(); };
    const send = w.querySelector('[data-k=send]'); if (send) { const inp = w.querySelector('input'), m = w.querySelector('.m');
      const go = async () => { const e = inp.value.trim(); if (!/^\S+@\S+\.\S+$/.test(e)) { m.textContent = 'Type your email address.'; return; } m.textContent = 'Sending…'; send.disabled = true;
        try { await account.signIn(e); m.innerHTML = 'Check your inbox and open the link <b>in this browser</b>.'; send.textContent = 'Sent ✓'; } catch (er) { m.textContent = 'Could not send the link: ' + er.message; send.disabled = false; } };
      send.onclick = go; inp.onkeydown = e => { if (e.key === 'Enter') go(); }; setTimeout(() => inp.focus(), 30); }
    document.body.appendChild(w); };
  const nudge = () => { try { if (account.user() || localStorage.getItem('fw_nudged')) return; localStorage.setItem('fw_nudged', '1'); } catch (e) { return; }
    setTimeout(() => { accCss(); const n = document.createElement('div'); n.className = 'fwnudge';
      n.innerHTML = `<b>Saved to your library ♥</b>It's kept in this browser for now. Sign in to keep it on every device.<div class="r"><button data-k="in">Sign in</button><button class="x" data-k="x">Later</button></div>`;
      n.querySelector('[data-k=in]').onclick = () => { n.remove(); account.panel(); }; n.querySelector('[data-k=x]').onclick = () => n.remove();
      document.body.appendChild(n); setTimeout(() => n.remove(), 15000); }, 900); };
  const _s2 = lib.save, _p2 = lib.put;
  lib.save = item => { const was = lib.state(item.id); _s2(item); if (!was && lib.state(item.id) === 'saved') nudge(); };
  lib.put = item => { const isNew = !read().saved[item.id]; _p2(item); if (isNew) nudge(); };
  window.FW = { lib, cost, model, shrink, texmatch, account };
  if (readS()) account.load();
})();
