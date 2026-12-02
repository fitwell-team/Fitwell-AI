// Fitwell planner core: pure geometry, no three.js, so it can be tested on its own.
// Plan coordinates are metres, x to the right, y down the page (3D: X = x, Z = y, Y = up).

export const ROOM_TYPES = ['Living room', 'Bedroom', 'Kitchen', 'Bathroom', 'Dining room', 'Hall', 'Office', 'WC', 'Balcony', 'Storage', 'Room'];
export const DEFAULTS = { height: 2.6, doorHeight: 2.1, sill: 0.9, head: 2.2, cell: 0.05 };

export const sub = (a, b) => [a[0] - b[0], a[1] - b[1]];
export const add = (a, b) => [a[0] + b[0], a[1] + b[1]];
export const mul = (a, k) => [a[0] * k, a[1] * k];
export const dot = (a, b) => a[0] * b[0] + a[1] * b[1];
export const len = a => Math.hypot(a[0], a[1]);
export const dist = (a, b) => len(sub(a, b));

/** Frame of a wall or opening: origin a, unit direction u, unit normal n (left of a→b), length L. */
export function frame(w) {
  const d = sub(w.b, w.a), L = len(d);
  const u = L > 1e-9 ? mul(d, 1 / L) : [1, 0];
  return { a: w.a, u, n: [-u[1], u[0]], L, t: w.t };
}

/** Distance from point p to segment w, plus the position along it (0..L, clamped). */
export function toSegment(p, w) {
  const f = frame(w);
  const s = Math.max(0, Math.min(f.L, dot(sub(p, f.a), f.u)));
  const q = add(f.a, mul(f.u, s));
  return { d: dist(p, q), s, q, f };
}

/** The wall an opening sits in (same direction, centre within the wall's thickness), or null. */
export function hostWall(plan, o) {
  const fo = frame(o), mid = mul(add(o.a, o.b), 0.5);
  let best = null, bd = 1e9;
  for (const w of plan.walls) {
    const f = frame(w);
    if (Math.abs(dot(f.u, fo.u)) < 0.985) continue;
    const off = Math.abs(dot(sub(mid, f.a), f.n));
    if (off > w.t / 2 + 0.06) continue;
    const s = dot(sub(mid, f.a), f.u);
    if (s < -w.t / 2 - 0.05 || s > f.L + w.t / 2 + 0.05) continue;
    if (off < bd) { bd = off; best = w; }
  }
  return best;
}

/**
 * Split walls into 3D boxes. Each piece: {host (wall or opening), f (frame), s0, s1 (along the axis,
 * caps included), y0, y1, kind: 'wall' | 'header' | 'sill'}.
 */
export function wallPieces(plan, opt = {}) {
  const H = plan.height || DEFAULTS.height, dh = opt.doorHeight ?? DEFAULTS.doorHeight;
  const sill = opt.sill ?? DEFAULTS.sill, head = opt.head ?? DEFAULTS.head;
  const pieces = [];
  const onWall = new Map(plan.walls.map(w => [w, []]));
  const loose = [];
  for (const o of plan.openings) {
    const w = hostWall(plan, o);
    if (w) onWall.get(w).push(o); else loose.push(o);
  }
  const fills = (host, f, s0, s1, type) => {
    if (s1 - s0 < 1e-4) return;
    if (type === 'door') pieces.push({ host, f, s0, s1, y0: dh, y1: H, kind: 'header' });
    else if (type === 'window') {
      pieces.push({ host, f, s0, s1, y0: 0, y1: sill, kind: 'sill' });
      pieces.push({ host, f, s0, s1, y0: head, y1: H, kind: 'header' });
    } // 'opening' = full-height passage, nothing to build
  };
  for (const w of plan.walls) {
    const f = frame(w);
    const lo = -w.t / 2, hi = f.L + w.t / 2;
    const cuts = onWall.get(w).map(o => {
      const s = [dot(sub(o.a, f.a), f.u), dot(sub(o.b, f.a), f.u)].sort((p, q) => p - q);
      return { s0: Math.max(lo, s[0]), s1: Math.min(hi, s[1]), type: o.type };
    }).filter(c => c.s1 > c.s0).sort((p, q) => p.s0 - q.s0);
    let at = lo;
    for (const c of cuts) {
      if (c.s0 > at) pieces.push({ host: w, f, s0: at, s1: c.s0, y0: 0, y1: H, kind: 'wall' });
      fills(w, f, Math.max(c.s0, at), c.s1, c.type);
      at = Math.max(at, c.s1);
    }
    if (hi > at) pieces.push({ host: w, f, s0: at, s1: hi, y0: 0, y1: H, kind: 'wall' });
  }
  for (const o of loose) { const f = frame(o); fills(o, f, 0, f.L, o.type); }
  return pieces;
}

/** Grid over the plan. */
export function makeGrid(plan, cell = DEFAULTS.cell, margin = 0.6) {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const w of [...plan.walls, ...plan.openings]) for (const p of [w.a, w.b]) {
    x0 = Math.min(x0, p[0]); y0 = Math.min(y0, p[1]); x1 = Math.max(x1, p[0]); y1 = Math.max(y1, p[1]);
  }
  if (!isFinite(x0)) { x0 = y0 = 0; x1 = y1 = 1; }
  x0 -= margin; y0 -= margin; x1 += margin; y1 += margin;
  const nx = Math.ceil((x1 - x0) / cell), ny = Math.ceil((y1 - y0) / cell);
  return { x0, y0, cell, nx, ny, data: new Int32Array(nx * ny) };
}
const cellOf = (g, p) => [Math.floor((p[0] - g.x0) / g.cell), Math.floor((p[1] - g.y0) / g.cell)];
const centre = (g, i, j) => [g.x0 + (i + 0.5) * g.cell, g.y0 + (j + 0.5) * g.cell];

/** Mark the cells covered by a box along frame f from s0 to s1, thickness t, with value v. */
function stamp(g, f, s0, s1, t, v) {
  const ht = Math.max(t / 2, g.cell * 0.75);
  const pts = [[s0, -ht], [s1, -ht], [s0, ht], [s1, ht]].map(([s, k]) => add(add(f.a, mul(f.u, s)), mul(f.n, k)));
  const [i0, j0] = cellOf(g, [Math.min(...pts.map(p => p[0])), Math.min(...pts.map(p => p[1]))]);
  const [i1, j1] = cellOf(g, [Math.max(...pts.map(p => p[0])), Math.max(...pts.map(p => p[1]))]);
  for (let j = Math.max(0, j0); j <= Math.min(g.ny - 1, j1); j++)
    for (let i = Math.max(0, i0); i <= Math.min(g.nx - 1, i1); i++) {
      const d = sub(centre(g, i, j), f.a), s = dot(d, f.u), k = dot(d, f.n);
      if (s >= s0 - g.cell * 0.5 && s <= s1 + g.cell * 0.5 && Math.abs(k) <= ht) g.data[j * g.nx + i] = v;
    }
}

/**
 * Rooms = spaces closed off by walls and openings. Returns
 * {grid (cell -> room index, -1 wall, -2 outside), rooms: [{name, type, area, cells, cx, cy, seed}], walk (bool grid: can stand)}
 */
export function computeRooms(plan, cell = DEFAULTS.cell) {
  const g = makeGrid(plan, cell);
  const { nx, ny } = g, N = nx * ny;
  const WALL = -1, OUT = -2, FREE = -3;
  g.data.fill(FREE);
  for (const w of plan.walls) { const f = frame(w); stamp(g, f, -w.t / 2, f.L + w.t / 2, w.t, WALL); }
  for (const o of plan.openings) { const f = frame(o); stamp(g, f, 0, f.L, o.t, WALL); }
  // outside: flood from the border
  const q = new Int32Array(N);
  const flood = (start, from, to) => {
    let h = 0, t = 0; q[t++] = start; g.data[start] = to; const cells = [];
    while (h < t) {
      const c = q[h++]; cells.push(c);
      const i = c % nx, j = (c / nx) | 0;
      if (i > 0 && g.data[c - 1] === from) { g.data[c - 1] = to; q[t++] = c - 1; }
      if (i < nx - 1 && g.data[c + 1] === from) { g.data[c + 1] = to; q[t++] = c + 1; }
      if (j > 0 && g.data[c - nx] === from) { g.data[c - nx] = to; q[t++] = c - nx; }
      if (j < ny - 1 && g.data[c + nx] === from) { g.data[c + nx] = to; q[t++] = c + nx; }
    }
    return cells;
  };
  for (let i = 0; i < nx; i++) for (const c of [i, (ny - 1) * nx + i]) if (g.data[c] === FREE) flood(c, FREE, OUT);
  for (let j = 0; j < ny; j++) for (const c of [j * nx, j * nx + nx - 1]) if (g.data[c] === FREE) flood(c, FREE, OUT);
  // each remaining free region is a room
  const comps = [];
  for (let c = 0; c < N; c++) if (g.data[c] === FREE) {
    const id = -10 - comps.length;
    comps.push({ id, cells: flood(c, FREE, id) });
  }
  const minCells = 1.5 / (cell * cell);
  const big = comps.filter(r => r.cells.length >= minCells).sort((p, q2) => q2.cells.length - p.cells.length);
  for (const r of comps) if (r.cells.length < minCells) for (const c of r.cells) g.data[c] = WALL; // tiny voids inside walls
  const rooms = [];
  const used = new Set();
  big.forEach((r, k) => {
    for (const c of r.cells) g.data[c] = k;
    let sx = 0, sy = 0;
    for (const c of r.cells) { const [x, y] = centre(g, c % nx, (c / nx) | 0); sx += x; sy += y; }
    rooms.push({ index: k, cells: r.cells, area: r.cells.length * cell * cell, cx: sx / r.cells.length, cy: sy / r.cells.length });
  });
  // names come from the labels the user (or detection) placed; first label inside a room wins
  (plan.rooms || []).forEach((lab, li) => {
    const [i, j] = cellOf(g, [lab.x, lab.y]);
    if (i < 0 || j < 0 || i >= nx || j >= ny) return;
    const k = g.data[j * nx + i];
    if (k >= 0 && !rooms[k].label) { rooms[k].label = lab; used.add(li); }
  });
  let auto = 1;
  for (const r of rooms) {
    r.name = r.label?.name || `Room ${auto++}`;
    r.type = r.label?.type || guessType(r.name);
    const best = bestPoint(g, r);  // a point well inside, for the label
    r.lx = best[0]; r.ly = best[1];
  }
  // standing grid for walk mode: floor of rooms + door / passage openings
  const walk = new Uint8Array(N);
  for (let c = 0; c < N; c++) walk[c] = g.data[c] >= 0 ? 1 : 0;
  const doorG = makeGrid(plan, cell); // same extent
  for (const o of plan.openings) if (o.type !== 'window') { const f = frame(o); stamp(doorG, f, 0, f.L, o.t + 0.02, 1); }
  // door cells belong to the room next to them (so floors run through doorways)
  const doorCells = [];
  for (let c = 0; c < N; c++) if (doorG.data[c] === 1) { walk[c] = 1; doorCells.push(c); }
  let frontier = doorCells.filter(c => g.data[c] < 0), guard = 0;
  while (frontier.length && guard++ < 40) {
    const next = [];
    for (const c of frontier) {
      const i = c % nx, j = (c / nx) | 0;
      const nb = [i > 0 ? c - 1 : -1, i < nx - 1 ? c + 1 : -1, j > 0 ? c - nx : -1, j < ny - 1 ? c + nx : -1];
      const k = nb.map(n => (n >= 0 ? g.data[n] : -1)).find(v => v >= 0);
      if (k !== undefined) { g.data[c] = k; rooms[k].cells.push(c); } else next.push(c);
    }
    if (next.length === frontier.length) break;
    frontier = next;
  }
  return { grid: g, rooms, walk };
}

export function guessType(name) {
  const n = (name || '').toLowerCase();
  const rules = [['bath', 'Bathroom'], ['shower', 'Bathroom'], ['wc', 'WC'], ['toilet', 'WC'], ['kitchen', 'Kitchen'],
    ['bed', 'Bedroom'], ['living', 'Living room'], ['lounge', 'Living room'], ['dining', 'Dining room'], ['hall', 'Hall'],
    ['corridor', 'Hall'], ['entr', 'Hall'], ['office', 'Office'], ['study', 'Office'], ['balcon', 'Balcony'], ['terrace', 'Balcony'],
    ['storage', 'Storage'], ['closet', 'Storage']];
  for (const [k, v] of rules) if (n.includes(k)) return v;
  return 'Room';
}

function bestPoint(g, r) {
  // cell with the largest distance to the room's edge (cheap chamfer on the room's bounding box)
  const { nx } = g;
  let i0 = 1e9, j0 = 1e9, i1 = -1, j1 = -1;
  for (const c of r.cells) { const i = c % nx, j = (c / nx) | 0; i0 = Math.min(i0, i); j0 = Math.min(j0, j); i1 = Math.max(i1, i); j1 = Math.max(j1, j); }
  const w = i1 - i0 + 3, h = j1 - j0 + 3, D = new Float32Array(w * h);
  const inside = new Uint8Array(w * h);
  for (const c of r.cells) inside[((c / nx | 0) - j0 + 1) * w + (c % nx) - i0 + 1] = 1;
  for (let k = 0; k < w * h; k++) D[k] = inside[k] ? 1e9 : 0;
  for (let j = 1; j < h; j++) for (let i = 1; i < w; i++) { const k = j * w + i; D[k] = Math.min(D[k], D[k - 1] + 1, D[k - w] + 1); }
  for (let j = h - 2; j >= 0; j--) for (let i = w - 2; i >= 0; i--) { const k = j * w + i; D[k] = Math.min(D[k], D[k + 1] + 1, D[k + w] + 1); }
  let bk = 0; for (let k = 0; k < w * h; k++) if (D[k] > D[bk]) bk = k;
  return centre(g, (bk % w) + i0 - 1, ((bk / w) | 0) + j0 - 1);
}

/** Split a room's cells into rectangles [x0, y0, x1, y1] in metres (for floor and ceiling meshes). */
export function roomRects(g, cells) {
  const { nx } = g;
  let i0 = 1e9, j0 = 1e9, i1 = -1, j1 = -1;
  for (const c of cells) { const i = c % nx, j = (c / nx) | 0; i0 = Math.min(i0, i); j0 = Math.min(j0, j); i1 = Math.max(i1, i); j1 = Math.max(j1, j); }
  const w = i1 - i0 + 1, h = j1 - j0 + 1, m = new Uint8Array(w * h);
  for (const c of cells) m[((c / nx | 0) - j0) * w + (c % nx) - i0] = 1;
  const out = [];
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    if (!m[y * w + x]) continue;
    let x2 = x; while (x2 < w && m[y * w + x2]) x2++;
    let y2 = y + 1;
    outer: while (y2 < h) { for (let k = x; k < x2; k++) if (!m[y2 * w + k]) break outer; y2++; }
    for (let yy = y; yy < y2; yy++) for (let k = x; k < x2; k++) m[yy * w + k] = 0;
    out.push([g.x0 + (x + i0) * g.cell, g.y0 + (y + j0) * g.cell, g.x0 + (x2 + i0) * g.cell, g.y0 + (y2 + j0) * g.cell]);
  }
  return out;
}

/** Room index on one side of a wall at position s (-1 = outside or unknown). */
export function roomAt(g, p) {
  const [i, j] = cellOf(g, p);
  if (i < 0 || j < 0 || i >= g.nx || j >= g.ny) return -1;
  const v = g.data[j * g.nx + i];
  return v >= 0 ? v : -1;
}

/**
 * Faces of every piece, split along the wall wherever the room on that side changes.
 * Returns [{piece, side (+1 = normal side, -1), s0, s1, room}] — room -1 = outside.
 */
export function wallFaces(pieces, g) {
  const out = [];
  for (const p of pieces) {
    const t = p.host.t;
    for (const side of [1, -1]) {
      const off = side * (t / 2 + g.cell * 2.5);
      const steps = Math.max(1, Math.ceil((p.s1 - p.s0) / g.cell));
      let run = null;
      for (let k = 0; k < steps; k++) {
        const s = p.s0 + (k + 0.5) * (p.s1 - p.s0) / steps;
        const at = add(add(p.f.a, mul(p.f.u, s)), mul(p.f.n, off));
        const r = roomAt(g, at);
        const s0 = p.s0 + k * (p.s1 - p.s0) / steps, s1 = p.s0 + (k + 1) * (p.s1 - p.s0) / steps;
        if (run && run.room === r) run.s1 = s1;
        else { if (run) out.push(run); run = { piece: p, side, s0, s1, room: r }; }
      }
      if (run) out.push(run);
    }
  }
  return out;
}

/** Wall number per room (stable: by wall order), for surface names like "Bedroom · wall 2". */
export function faceKey(face) {
  const id = face.piece.host.id ?? 0;
  return `${face.room}:${id}:${face.side}`;
}

/** Can a person stand at point p (walk mode collision)? */
export function canStand(walk, g, p, r = 0.18) {
  for (const [dx, dy] of [[0, 0], [r, 0], [-r, 0], [0, r], [0, -r]]) {
    const [i, j] = cellOf(g, [p[0] + dx, p[1] + dy]);
    if (i < 0 || j < 0 || i >= g.nx || j >= g.ny || !walk[j * g.nx + i]) return false;
  }
  return true;
}

/** Snap helpers for drawing: to existing wall ends, then to 15° angles from the start point. */
export function snapPoint(plan, p, from = null, tol = 0.25) {
  let best = null, bd = tol;
  for (const w of plan.walls) for (const e of [w.a, w.b]) { const d = dist(p, e); if (d < bd) { bd = d; best = [e[0], e[1]]; } }
  if (best) return { p: best, kind: 'end' };
  for (const w of plan.walls) {
    const r = toSegment(p, w);
    if (r.d < Math.min(tol, w.t / 2 + 0.08) && r.s > 0 && r.s < r.f.L) return { p: r.q, kind: 'wall' };
  }
  if (from) {
    const d = sub(p, from), L = len(d);
    if (L > 0.05) {
      const ang = Math.round(Math.atan2(d[1], d[0]) / (Math.PI / 12)) * (Math.PI / 12);
      return { p: [from[0] + Math.cos(ang) * L, from[1] + Math.sin(ang) * L], kind: 'angle' };
    }
  }
  return { p, kind: 'free' };
}

/** Make sure every wall / opening / label has an id. */
export function normalise(plan) {
  let id = 1;
  const ids = new Set();
  for (const list of [plan.walls, plan.openings, plan.rooms]) for (const o of list || []) {
    if (o.id == null || ids.has(o.id)) { while (ids.has(id)) id++; o.id = id; }
    ids.add(o.id);
  }
  plan.walls ||= []; plan.openings ||= []; plan.rooms ||= [];
  plan.height ||= DEFAULTS.height;
  plan.finishes ||= {};
  plan.furniture ||= [];
  for (const r of plan.rooms) r.type ||= guessType(r.name);
  return plan;
}

/** Rescale the whole plan (scale tool). */
export function rescale(plan, k) {
  const sc = p => [p[0] * k, p[1] * k];
  for (const w of plan.walls) { w.a = sc(w.a); w.b = sc(w.b); w.t *= k; }
  for (const o of plan.openings) { o.a = sc(o.a); o.b = sc(o.b); o.t *= k; }
  for (const r of plan.rooms) { r.x *= k; r.y *= k; }
  for (const f of plan.furniture || []) { f.x *= k; f.y *= k; }
  if (plan.image_size_m) plan.image_size_m = sc(plan.image_size_m);
}
