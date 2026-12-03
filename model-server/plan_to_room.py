"""Fitwell room3d · floor plan -> walkable 3D rooms with selectable floors, walls and ceilings.

    python room3d/plan_to_room.py path/to/plan.png --width-m 11.5

Reads a clean architectural floor plan (PNG/JPG; for a PDF, export the page as an image first):
  1. thick dark lines  -> walls       (thin lines, text and door arcs are ignored)
  2. enclosed spaces   -> rooms       (door gaps are bridged so each room stays separate)
  3. gaps in walls     -> doors inside the flat, windows on the outside walls
  4. everything extruded to real height, in metres, one clickable surface per room floor,
     room walls and ceiling, so materials can be changed room by room in the viewer.

Scale: give --width-m (real width of the whole drawn plan, outside wall to outside wall), or
--scale (metres per pixel). Without either it assumes walls are --wall-m thick (default 0.15 m).
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from build_room import update_index, write_glb  # noqa: E402

COL = {"floor": (0.80, 0.68, 0.53), "walls": (0.94, 0.93, 0.90), "ceiling": (0.98, 0.98, 0.97),
       "exterior": (0.86, 0.85, 0.81), "tops": (0.30, 0.34, 0.28), "heads": (0.94, 0.93, 0.90)}


def _ink_curve(dark, ks):
    import cv2
    areas = np.array([cv2.morphologyEx(dark, cv2.MORPH_OPEN, np.ones((k, k), np.uint8)).sum() // 255 for k in ks], float)
    return areas / max(areas[0], 1)


def _sharp_steps(r, ks, start=1):
    """k values where a big share of the remaining ink vanishes at once (= a common stroke thickness)."""
    rel = [(ks[i], (r[i] - r[i + 1]) / max(r[i], 1e-9)) for i in range(start, len(ks) - 1) if r[i] > 0.002]
    return [k for k, d in rel if d > 0.12]


def _fill_outlined_walls(dark, stroke):
    """Walls drawn as two parallel lines: fill the narrow closed gaps between them so they become solid."""
    import cv2
    white = (dark == 0).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(white, 4)
    dt = cv2.distanceTransform(white, cv2.DIST_L2, 5)
    h, w = dark.shape
    mx = np.zeros(n, np.float32)
    np.maximum.at(mx, lab.ravel(), dt.ravel())
    x, y, ww, hh = st[:, 0], st[:, 1], st[:, 2], st[:, 3]
    inner = (x > 0) & (y > 0) & (x + ww < w) & (y + hh < h)
    fill = inner & (mx <= 2.0 * stroke + 0.5)
    fill[0] = False
    return np.where(fill[lab], 255, dark).astype(np.uint8)


def wall_mask(gray):
    """Dark, thick, long strokes = walls. Text, dimension lines, door arcs, window symbols and
    furniture drawn with thin lines are removed. Works for solid walls and for walls drawn as
    two parallel lines. Returns (mask, thinnest wall px, thickest wall px)."""
    import cv2
    otsu, _ = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    dark = ((gray <= min(otsu, 128)) * 255).astype(np.uint8)  # grey room fills are not walls
    ks = list(range(1, 60))
    r = _ink_curve(dark, ks)
    if r[0] == 0 or dark.max() == 0:
        sys.exit("No dark lines found - is this a floor plan with dark walls on a light background?")
    sharp = _sharp_steps(r, ks)
    start = 1
    # line drawing: nearly all ink is one stroke width -> walls are outlines; make them solid first
    drop, kbig = max((r[i] - r[i + 1], ks[i]) for i in range(1, 12))
    filled = _fill_outlined_walls(dark, kbig) if (drop > 0.5 and kbig <= 9) else None
    if filled is not None and (filled > 0).sum() > 1.4 * (dark > 0).sum():
        stroke = kbig
        dark = filled
        r = _ink_curve(dark, ks)
        start = ks.index(stroke + 1)
        sharp = _sharp_steps(r, ks, start)
        print(f"   walls drawn as outlines ({stroke}px lines) - filled them in")
    if sharp:
        thin, thick = sharp[0], sharp[-1]
    else:
        thin = next((ks[i] for i in range(start, len(ks) - 2) if r[i] - r[i + 2] < 0.01 and r[i] > 0.05), 3) + 2
        thick = thin
    k_open = max(2, thin - 1 if thin >= 4 else thin)  # one px of slack for anti-aliased walls
    walls = cv2.morphologyEx(dark, cv2.MORPH_OPEN, np.ones((k_open, k_open), np.uint8)) > 0
    n, comp, stats, _ = cv2.connectedComponentsWithStats(walls.astype(np.uint8), 8)
    keep = np.zeros(n, bool)
    side = np.maximum(stats[:, cv2.CC_STAT_WIDTH], stats[:, cv2.CC_STAT_HEIGHT])
    keep[1:] = (stats[1:, cv2.CC_STAT_AREA] > thin * thin * 6) & (side[1:] > thin * 5)  # drop specks and leftover letters
    return keep[comp], thin, thick


def rectangles(mask):
    """Greedy split of a boolean grid into axis-aligned rectangles (y0, y1, x0, x1), end-exclusive."""
    m = mask.copy()
    out = []
    h, w = m.shape
    ys, xs = np.nonzero(m)
    for y, x in zip(ys, xs):
        if not m[y, x]:
            continue
        x1 = x
        while x1 < w and m[y, x1]:
            x1 += 1
        y1 = y + 1
        while y1 < h and m[y1, x:x1].all():
            y1 += 1
        m[y:y1, x:x1] = False
        out.append((y, y1, x, x1))
    return out


class Surface:
    def __init__(self, name, kind, room=None):
        self.name, self.kind, self.room = name, kind, room
        self.pos, self.uv, self.faces = [], [], []
        self.n = 0

    def quad(self, a, b, c, d, uv):
        """a,b,c,d corners (counter-clockwise seen from the visible side), uv = 4 (u,v) in metres."""
        self.pos += [a, b, c, d]
        self.uv += uv
        i = self.n
        self.faces += [(i, i + 1, i + 2), (i, i + 2, i + 3)]
        self.n += 4

    def mesh(self):
        if not self.faces:
            return None
        pos = np.array(self.pos, np.float32)
        col = np.tile(np.array(COL[self.kind], np.float32), (len(pos), 1))
        return {"name": self.name, "pos": pos, "col": col, "uv": np.array(self.uv, np.float32),
                "faces": np.array(self.faces, np.uint32)}


def _wall_segments(W):
    """Wall mask (cells) -> axis-aligned wall boxes, with pieces split at junctions merged back."""
    rs = [list(r) for r in rectangles(W)]  # (y0, y1, x0, x1)
    def try_merge(a, b):
        ta = min(a[1] - a[0], a[3] - a[2]); tb = min(b[1] - b[0], b[3] - b[2])
        tol = max(1, round(0.3 * min(ta, tb)))
        # side by side along x (same rows)
        if abs(a[0] - b[0]) <= tol and abs(a[1] - b[1]) <= tol and b[2] <= a[3] + 1 and a[2] <= b[3] + 1:
            k = a if (a[3] - a[2]) >= (b[3] - b[2]) else b
            return [k[0], k[1], min(a[2], b[2]), max(a[3], b[3])]
        # stacked along y (same columns)
        if abs(a[2] - b[2]) <= tol and abs(a[3] - b[3]) <= tol and b[0] <= a[1] + 1 and a[0] <= b[1] + 1:
            k = a if (a[1] - a[0]) >= (b[1] - b[0]) else b
            return [min(a[0], b[0]), max(a[1], b[1]), k[2], k[3]]
        return None
    changed = True
    while changed and len(rs) < 3000:
        changed = False
        rs.sort(key=lambda r: -((r[1] - r[0]) * (r[3] - r[2])))
        i = 0
        while i < len(rs):
            j = i + 1
            while j < len(rs):
                m = try_merge(rs[i], rs[j])
                if m:
                    rs[i] = m; rs.pop(j); changed = True
                else:
                    j += 1
            i += 1
    segs = []
    for y0, y1, x0, x1 in rs:
        if (x1 - x0) >= (y1 - y0):
            segs.append({"o": "h", "c": (y0 + y1) / 2, "s0": x0, "s1": x1, "t": y1 - y0})
        else:
            segs.append({"o": "v", "c": (x0 + x1) / 2, "s0": y0, "s1": y1, "t": x1 - x0})
    if segs:  # slivers along wall edges (resizing leftovers) are not walls of their own
        tm = float(np.median([g["t"] for g in segs if g["s1"] - g["s0"] > 3 * g["t"]] or [g["t"] for g in segs]))
        segs = [g for g in segs if g["t"] >= max(2, 0.35 * tm)]
    return segs


def _band(W, seg, pos):
    """Fraction of wall cells across the wall's thickness at position pos along its axis."""
    h, w = W.shape
    lo, hi = int(round(seg["c"] - seg["t"] / 2)), int(round(seg["c"] + seg["t"] / 2))
    lo, hi = max(lo, 0), max(lo + 1, hi)
    if seg["o"] == "h":
        if not 0 <= pos < w: return None
        return W[lo:min(hi, h), pos].mean()
    if not 0 <= pos < h: return None
    return W[pos, lo:min(hi, w)].mean()


def _join_through_openings(walls, openings):
    """wall | door | wall in one line -> one wall with the door in it, so the whole wall moves together when edited."""
    def axis(w):
        return "h" if abs(w["a"][1] - w["b"][1]) < 1e-6 else ("v" if abs(w["a"][0] - w["b"][0]) < 1e-6 else None)
    def span(w, ax):
        k = 0 if ax == "h" else 1
        lo, hi = sorted((w["a"][k], w["b"][k]))
        return lo, hi, w["a"][1 - k]
    changed = True
    while changed:
        changed = False
        for o in openings:
            ax = axis(o)
            if not ax:
                continue
            olo, ohi, oc = span(o, ax)
            near = []
            for w in walls:
                if axis(w) != ax:
                    continue
                lo, hi, c = span(w, ax)
                if abs(c - oc) > max(w["t"], o["t"]) / 2 or abs(w["t"] - o["t"]) > 0.35 * max(w["t"], o["t"]):
                    continue
                if abs((hi + w["t"] / 2) - olo) < 0.06 or abs((lo - w["t"] / 2) - ohi) < 0.06:
                    near.append((w, lo, hi))
            left = [n for n in near if n[2] <= olo + 0.06]
            right = [n for n in near if n[1] >= ohi - 0.06]
            if left and right:
                (wl, llo, _), (wr, _, rhi) = left[0], right[0]
                if wl is wr:
                    continue
                k = 0 if ax == "h" else 1
                c = (span(wl, ax)[2] * (span(wl, ax)[1] - llo) + span(wr, ax)[2] * (rhi - span(wr, ax)[0])) / max(1e-9, (span(wl, ax)[1] - llo) + (rhi - span(wr, ax)[0]))
                a, b = [0.0, 0.0], [0.0, 0.0]
                a[k], b[k], a[1 - k], b[1 - k] = llo, rhi, c, c
                merged = {"a": [round(a[0], 3), round(a[1], 3)], "b": [round(b[0], 3), round(b[1], 3)], "t": max(wl["t"], wr["t"])}
                walls = [w for w in walls if w is not wl and w is not wr] + [merged]
                o["t"] = merged["t"]
                for q in (o["a"], o["b"]):
                    q[1 - k] = round(c, 3)
                changed = True
                break
    return walls


def _guess_room_types(gray, scale, comp, room_ids, stats, cell, step):
    """Name rooms from what is drawn in them: a stove (four rings) = kitchen, a toilet bowl = bath,
    the biggest other room = living room, the rest = bedrooms, tiny ones = closets."""
    import cv2
    areas = [float(stats[i, cv2.CC_STAT_AREA] * cell * cell) for i in room_ids]
    where = {i: k for k, i in enumerate(room_ids)}
    blur = cv2.medianBlur(gray, 3)

    def circles(r0, r1):
        r0, r1 = max(3, int(r0 / scale)), max(4, int(r1 / scale))
        c = cv2.HoughCircles(blur, cv2.HOUGH_GRADIENT, dp=1, minDist=max(6, r0 * 2), param1=120, param2=22, minRadius=r0, maxRadius=r1)
        return [] if c is None else [tuple(map(float, v)) for v in c[0]]

    def room_of(x, y):
        cy, cx = int(y // step), int(x // step)
        if 0 <= cy < comp.shape[0] and 0 <= cx < comp.shape[1]:
            return where.get(int(comp[cy, cx]))
        return None

    kitchen, bath = set(), set()
    small = circles(0.04, 0.14)
    for a in small:  # a stove: four similar rings in a 2 x 2 block
        near = [b for b in small if abs(b[2] - a[2]) < a[2] * 0.5 and np.hypot(b[0] - a[0], b[1] - a[1]) < a[2] * 5]
        if len(near) >= 4:
            xs, ys = [b[0] for b in near], [b[1] for b in near]
            if np.ptp(xs) > a[2] * 1.5 and np.ptp(ys) > a[2] * 1.5:
                k = room_of(a[0], a[1])
                if k is not None:
                    kitchen.add(k)
    for x, y, r in circles(0.15, 0.3):  # a toilet bowl
        k = room_of(x, y)
        if k is not None and k not in kitchen and areas[k] < 12:
            bath.add(k)
    names = [None] * len(room_ids)
    for k in kitchen:
        names[k] = "Kitchen"
    for k in sorted(bath, key=lambda k: -areas[k]):
        names[k] = "Bath" if "Bath" not in names else f"Bath {sum(1 for n in names if n and n.startswith('Bath')) + 1}"
    rest = [k for k in range(len(room_ids)) if names[k] is None]
    rest.sort(key=lambda k: -areas[k])
    if rest and areas[rest[0]] >= 9:
        names[rest[0]] = "Living room"
        rest = rest[1:]
    beds = [k for k in rest if areas[k] >= 5.5]
    beds.sort(key=lambda k: (stats[room_ids[k], cv2.CC_STAT_TOP] // 40, stats[room_ids[k], cv2.CC_STAT_LEFT]))
    for n, k in enumerate(beds):
        names[k] = f"Bedroom {n + 1}" if len(beds) > 1 else "Bedroom"
    for k in rest:
        if names[k] is None:
            names[k] = "Closet" if areas[k] < 3 else "Room"
    seen = {}
    for k, n in enumerate(names):  # keep names unique
        seen[n] = seen.get(n, 0) + 1
        if seen[n] > 1:
            names[k] = f"{n} {seen[n]}"
    return names


def _keeps_cover(wall, key, axis, new):
    """Moving a wall end is fine if it lengthens the wall, or shortens it by less than its end cap."""
    other = wall["b" if key == "a" else "a"][axis]
    cur = wall[key][axis]
    shrink = abs(cur - other) - abs(new - other)
    return shrink <= wall["t"] * 0.45


def detect(plan_path, width_m=None, scale=None, wall_m=0.15, max_side=1600, room_names=None):
    """Read a floor plan image -> walls, doors, windows and rooms (grid masks + an editable vector plan)."""
    import cv2
    img = Image.open(plan_path).convert("L")
    s = min(1.0, max_side / max(img.size))
    img = img.resize((round(img.width * s), round(img.height * s)), Image.LANCZOS)
    gray = np.array(img)
    walls, thin, thick = wall_mask(gray)
    ys, xs = np.nonzero(walls)
    if not len(xs):
        sys.exit("No walls found - is this a floor plan with dark walls on a light background?")
    if scale is None:
        scale = (width_m / (xs.max() - xs.min() + 1)) if width_m else wall_m / thin
    print(f"Walls ≈ {thin}-{thick} px thick · scale {scale * 100:.2f} cm per pixel · plan {gray.shape[1] * scale:.1f} × {gray.shape[0] * scale:.1f} m")
    # work on a grid of ~5 cm cells
    step = max(1, int(round(0.05 / scale)))
    cell = step * scale
    h, w = gray.shape[0] // step, gray.shape[1] // step
    W = cv2.resize(walls.astype(np.uint8) * 255, (w, h), interpolation=cv2.INTER_AREA) > 100
    otsu, _ = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    ink = ((gray <= min(otsu, 128)) & ~walls).astype(np.float32)  # thin lines: window symbols, arcs, text
    INK = cv2.resize(ink, (w, h), interpolation=cv2.INTER_AREA)
    segs = _wall_segments(W)

    # doors and windows: walk out from every wall end along the wall; a gap that ends at another wall
    # in line (up to 3.6 m) or at a crossing wall (up to 1.3 m, a door beside a corner) is an opening
    m = lambda metres: max(1, int(round(metres / cell)))
    found = {}
    for sg in segs:
        if sg["s1"] - sg["s0"] < sg["t"] * 0.8:
            continue
        for end, d in ((sg["s0"] - 1, -1), (sg["s1"], 1)):
            for k in range(0, m(3.6) + 1):
                pos = end + d * k
                f = _band(W, sg, pos)
                if f is None:
                    break
                if f > 0.5:
                    gap = k
                    if gap < m(0.25):
                        break
                    inline = any(o is not sg and o["o"] == sg["o"] and abs(o["c"] - sg["c"]) <= max(o["t"], sg["t"]) / 2
                                 and o["s0"] - 1 <= pos <= o["s1"] for o in segs)
                    if not inline and gap > m(1.3):
                        break
                    a, b = sorted((end, end + d * (gap - 1)))
                    key = (sg["o"], round(sg["c"]), a, b + 1)
                    found.setdefault(key, {"o": sg["o"], "c": sg["c"], "s0": a, "s1": b + 1, "t": sg["t"]})
                    break
    openings = []
    for o in sorted(found.values(), key=lambda o: o["s0"]):  # the same gap found from both of its ends
        q = next((q for q in openings if q["o"] == o["o"] and abs(q["c"] - o["c"]) <= max(q["t"], o["t"]) / 2
                  and o["s0"] <= q["s1"] + 1 and q["s0"] <= o["s1"] + 1), None)
        if q:
            q["s0"], q["s1"] = min(q["s0"], o["s0"]), max(q["s1"], o["s1"])
        else:
            openings.append(o)

    def box(sg, grow=0):
        lo, hi = int(round(sg["c"] - sg["t"] / 2)), int(round(sg["c"] + sg["t"] / 2))
        if sg["o"] == "h":
            return slice(max(lo - grow, 0), hi + grow), slice(sg["s0"], sg["s1"])
        return slice(sg["s0"], sg["s1"]), slice(max(lo - grow, 0), hi + grow)

    OPEN = np.zeros_like(W)
    for o in openings:
        OPEN[box(o)] = True
    Wc = W | OPEN
    ff = np.pad((~Wc).astype(np.uint8), 1, constant_values=1)
    cv2.floodFill(ff, None, (0, 0), 2)
    outside = ff[1:-1, 1:-1] == 2
    inside = ~outside & ~Wc
    n, comp, stats, _ = cv2.connectedComponentsWithStats(inside.astype(np.uint8), 4)
    min_cells = 1.5 / (cell * cell)  # rooms of at least 1.5 m²
    room_ids = sorted([i for i in range(1, n) if stats[i, cv2.CC_STAT_AREA] >= min_cells],
                      key=lambda i: -stats[i, cv2.CC_STAT_AREA])  # biggest room first
    room = np.full((h, w), -1, np.int32)
    for r, i in enumerate(room_ids):
        room[comp == i] = r
    # door or window: window symbols draw lines inside the gap; an empty gap is a door,
    # except wide empty gaps in outside walls, which are windows drawn without a symbol
    ext = cv2.dilate(outside.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    door = np.zeros_like(W); window = np.zeros_like(W)
    for o in openings:
        L = o["s1"] - o["s0"]
        inner = dict(o, s0=o["s0"] + int(L * 0.2), s1=o["s1"] - int(L * 0.2))
        o["ink"] = float(INK[box(inner)].mean()) if L > 2 else 0.0
        o["exterior"] = bool(ext[box(o, 1)].any())
        width = L * cell
        # inside the home every gap is a door (closet doors are often drawn with lines too);
        # in outside walls, lines in the gap or a wide gap mean a window
        o["type"] = "window" if o["exterior"] and (o["ink"] > 0.04 or width > 1.25) else "door"
        (window if o["type"] == "window" else door)[box(o)] = True

    guessed = _guess_room_types(gray, scale, comp, room_ids, stats, cell, step)
    names = (room_names or []) + [guessed[i] for i in range(len(room_names or []), len(room_ids))]
    rooms = []
    for r, i in enumerate(room_ids):
        mask = (comp == i).astype(np.uint8)
        dist = cv2.distanceTransform(np.pad(mask, 1), cv2.DIST_L2, 5)[1:-1, 1:-1]
        yy, xx = np.unravel_index(int(dist.argmax()), dist.shape)
        rooms.append({"name": names[r], "x": round((xx + 0.5) * cell, 3), "y": round((yy + 0.5) * cell, 3),
                      "area_m2": round(float(stats[i, cv2.CC_STAT_AREA] * cell * cell), 1)})

    def vec(sg, cap):
        """grid box -> centre line in metres (cap: walls extend half their thickness past each end)."""
        t = sg["t"] * cell
        s0, s1 = sg["s0"] * cell + (t / 2 if cap else 0), sg["s1"] * cell - (t / 2 if cap else 0)
        if s1 < s0:
            s0 = s1 = (s0 + s1) / 2
        c = sg["c"] * cell
        a, b = ((s0, c), (s1, c)) if sg["o"] == "h" else ((c, s0), (c, s1))
        return {"a": [round(a[0], 3), round(a[1], 3)], "b": [round(b[0], 3), round(b[1], 3)], "t": round(t, 3)}

    vwalls = [vec(sg, True) for sg in segs]
    # snap wall ends onto the centre line of a crossing wall they touch, so corners and T-joins connect
    for wa in vwalls:
        for key in ("a", "b"):
            P = wa[key]
            for wb in vwalls:
                if wb is wa:
                    continue
                horiz_b = abs(wb["a"][1] - wb["b"][1]) < 1e-6
                horiz_a = abs(wa["a"][1] - wa["b"][1]) < 1e-6
                if horiz_a == horiz_b and not (wb["a"] == wb["b"]):
                    continue
                reach = (wa["t"] + wb["t"]) / 2 + cell
                if horiz_b:
                    lo, hi = sorted((wb["a"][0], wb["b"][0]))
                    if abs(P[1] - wb["a"][1]) <= reach and lo - reach <= P[0] <= hi + reach:
                        if not _keeps_cover(wa, key, 1, wb["a"][1]):
                            continue
                        P[1] = wb["a"][1]
                        for k2 in ("a", "b"):  # corner: pull the crossing wall's end onto this wall's line
                            if abs(wb[k2][0] - P[0]) <= reach and _keeps_cover(wb, k2, 0, P[0]):
                                wb[k2][0] = P[0]
                        break
                else:
                    lo, hi = sorted((wb["a"][1], wb["b"][1]))
                    if abs(P[0] - wb["a"][0]) <= reach and lo - reach <= P[1] <= hi + reach:
                        if not _keeps_cover(wa, key, 0, wb["a"][0]):
                            continue
                        P[0] = wb["a"][0]
                        for k2 in ("a", "b"):
                            if abs(wb[k2][1] - P[1]) <= reach and _keeps_cover(wb, k2, 1, P[1]):
                                wb[k2][1] = P[1]
                        break
    vopen = [dict(vec(o, False), type=o["type"]) for o in openings]
    vwalls = _join_through_openings(vwalls, vopen)
    plan = {"version": 1, "image_size_m": [round(gray.shape[1] * scale, 3), round(gray.shape[0] * scale, 3)],
            "scale_m_per_px": scale / s, "walls": vwalls, "openings": vopen, "rooms": rooms}
    return {"img": img, "gray": gray, "scale": scale, "cell": cell, "step": step, "W": W, "door": door,
            "window": window, "outside": outside, "room": room, "room_ids": room_ids, "names": names,
            "openings": openings, "plan": plan}



def build(plan_path, out_root, width_m=None, scale=None, wall_m=0.15, height=2.6, door_h=2.1,
          sill=0.9, head=2.2, room_names=None, max_side=1600):
    import cv2
    D = detect(plan_path, width_m, scale, wall_m, max_side, room_names)
    img, scale, cell, W, door, window, outside = D["img"], D["scale"], D["cell"], D["W"], D["door"], D["window"], D["outside"]
    room, room_ids = D["room"], D["room_ids"]
    h, w = W.shape
    if not room_ids:
        sys.exit("No enclosed rooms found. Try --scale/--width-m, or a cleaner plan image.")
    openings = door | window
    # give every free cell, including door gaps, to its nearest room
    floor = ~W & ~outside
    floor |= openings
    valid = room >= 0
    _, lab = cv2.distanceTransformWithLabels((~valid).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    vy, vx = np.nonzero(valid)
    near = room[vy[lab - 1], vx[lab - 1]]
    room = np.where(floor, near, -1)
    op_n = len(D["openings"]) + 1

    nroom = len(room_ids)
    names = D["names"]
    areas = [(room == r).sum() for r in range(nroom)]
    X0, Z0 = w * cell / 2, h * cell / 2
    X = lambda c: c * cell - X0
    Z = lambda r: r * cell - Z0
    surf = {}

    def S(key, name, kind, r=None):
        if key not in surf:
            surf[key] = Surface(name, kind, r)
        return surf[key]

    # floors and ceilings (one quad per cell row-run)
    for r in range(nroom):
        rects = rectangles(room == r)
        fl = S(("floor", r), f"{names[r]} · floor", "floor", r)
        ce = S(("ceil", r), f"{names[r]} · ceiling", "ceiling", r)
        for y0, y1, x0, x1 in rects:
            a, b, c, d = (X(x0), Z(y0)), (X(x0), Z(y1)), (X(x1), Z(y1)), (X(x1), Z(y0))
            uv = [(p[0], -p[1]) for p in (a, b, c, d)]
            fl.quad(*[(p[0], 0.0, p[1]) for p in (a, b, c, d)], uv)
            ce.quad(*[(p[0], height, p[1]) for p in (a, d, c, b)], [uv[0], uv[3], uv[2], uv[1]])

    # wall boxes (+ heads over doors, heads and sills at windows)
    def owner(y, x):
        if 0 <= y < h and 0 <= x < w:
            if W[y, x] or (openings[y, x] and not room[y, x] >= 0):
                return "wall"
            if room[y, x] >= 0:
                return int(room[y, x])
        return "out"

    def side_faces(y0, y1, x0, x1, ybot, ytop, solid):
        """Vertical faces of a box, split into runs by what lies next to each face."""
        sides = [  # (cells along the side, neighbour offset, face corner fn)
            ([(y0, x) for x in range(x0, x1)], (-1, 0), lambda a, b: ((X(a), Z(y0)), (X(b), Z(y0)))),
            ([(y1 - 1, x) for x in range(x0, x1)], (1, 0), lambda a, b: ((X(b), Z(y1)), (X(a), Z(y1)))),
            ([(y, x0) for y in range(y0, y1)], (0, -1), lambda a, b: ((X(x0), Z(b)), (X(x0), Z(a)))),
            ([(y, x1 - 1) for y in range(y0, y1)], (0, 1), lambda a, b: ((X(x1), Z(a)), (X(x1), Z(b)))),
        ]
        for cells, (dy, dx), corners in sides:
            run, start = None, 0
            seq = [owner(cy + dy, cx + dx) for cy, cx in cells] + ["end"]
            along = [cx if dy != 0 else cy for cy, cx in cells]
            for i, o in enumerate(seq):
                if o != run:
                    if run not in (None, "wall", "end") and not (run in solid):
                        a, b = along[start], along[i - 1] + 1
                        (p0x, p0z), (p1x, p1z) = corners(a, b)
                        L = float(np.hypot(p1x - p0x, p1z - p0z))
                        sf = S(("ext",), "Exterior walls", "exterior") if run == "out" else S(("walls", run), f"{names[run]} · walls", "walls", run)
                        u0 = float(p0x + p0z)
                        sf.quad((p0x, ybot, p0z), (p1x, ybot, p1z), (p1x, ytop, p1z), (p0x, ytop, p0z),
                                [(u0, ybot), (u0 + L, ybot), (u0 + L, ytop), (u0, ytop)])
                    run, start = o, i

    tops = S(("tops",), "Wall tops", "tops")

    def box(rect, ybot, ytop, solid=()):
        y0, y1, x0, x1 = rect
        side_faces(y0, y1, x0, x1, ybot, ytop, solid)
        a, b, c, d = (X(x0), Z(y0)), (X(x0), Z(y1)), (X(x1), Z(y1)), (X(x1), Z(y0))
        tops.quad(*[(p[0], ytop, p[1]) for p in (a, b, c, d)], [(p[0], -p[1]) for p in (a, b, c, d)])
        if ybot > 0.01:  # underside of a door/window head, or of nothing
            tops.quad(*[(p[0], ybot, p[1]) for p in (a, d, c, b)], [(p[0], -p[1]) for p in (a, d, c, b)])

    for rect in rectangles(W):
        box(rect, 0.0, height)
    for rect in rectangles(door):
        box(rect, door_h, height)
    for rect in rectangles(window):
        box(rect, head, height)
        box(rect, 0.0, sill)

    meshes, meta = [], []
    order = sorted(surf.values(), key=lambda s_: (s_.room if s_.room is not None else 999, s_.kind))
    for s_ in order:
        m = s_.mesh()
        if m is None:
            continue
        meshes.append(m)
        pos = m["pos"]
        meta.append({"id": len(meta), "name": s_.name, "detected_material": {"floor": "Floor", "walls": "Wall paint",
                     "ceiling": "Ceiling", "exterior": "Exterior wall", "tops": "Wall section"}.get(s_.kind, s_.kind),
                     "changeable": s_.kind != "tops", "flat": True, "kind": s_.kind, "room": names[s_.room] if s_.room is not None else None,
                     "image_area_pct": round(float((room == s_.room).mean() * 100), 1) if s_.room is not None else 0,
                     "size_m": [round(float(np.ptp(pos[:, 0])), 2), round(float(np.ptp(pos[:, 2])), 2)],
                     "triangles": int(len(m["faces"]))})
    name = Path(plan_path).stem
    out = Path(out_root) / name
    out.mkdir(parents=True, exist_ok=True)
    write_glb(out / "room.glb", meshes)
    img.convert("RGB").save(out / "photo.jpg", quality=92)
    # preview: rooms coloured on the plan
    rng = np.random.default_rng(4)
    pal = rng.integers(80, 230, (nroom + 1, 3)).astype(np.uint8)
    prev = np.full((h, w, 3), 255, np.uint8)
    prev[room >= 0] = pal[room[room >= 0]]
    prev[W] = (40, 46, 36); prev[door] = (220, 120, 60); prev[window] = (70, 140, 210)
    Image.fromarray(prev).resize((w * 2, h * 2), Image.NEAREST).save(out / "plan_rooms.png")
    rooms_info = [{"name": names[r], "area_m2": round(float(areas[r] * cell * cell), 1)} for r in range(nroom)]
    info = {"kind": "plan", "image": "photo.jpg", "height_m": height, "scale_m_per_px": scale,
            "size_m": [round(w * cell, 2), round(h * cell, 2)], "rooms": rooms_info,
            "models": {"geometry": "floor plan (walls extruded)", "surfaces": "rooms"}, "surfaces": meta}
    (out / "surfaces.json").write_text(json.dumps(info, indent=2))
    D["plan"].update({"name": name, "image": "photo.jpg", "height": height})
    (out / "plan.json").write_text(json.dumps(D["plan"], indent=1))
    update_index(out_root)
    listing = ", ".join("%s %.1f m²" % (r["name"], r["area_m2"]) for r in rooms_info)
    print(f"Done: {nroom} rooms ({listing}), {op_n - 1} doors/windows, {len(meta)} surfaces -> {out}")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plan")
    ap.add_argument("--width-m", type=float, help="real width of the whole plan in metres")
    ap.add_argument("--scale", type=float, help="metres per pixel (overrides --width-m)")
    ap.add_argument("--wall-m", type=float, default=0.15, help="wall thickness used when no scale is given")
    ap.add_argument("--height", type=float, default=2.6, help="ceiling height in metres")
    ap.add_argument("--rooms", default="", help='room names, biggest first, e.g. "Living room,Bedroom,Kitchen,Bath"')
    ap.add_argument("--out", default=str(HERE / "outputs"))
    a = ap.parse_args()
    build(a.plan, a.out, a.width_m, a.scale, a.wall_m, a.height,
          room_names=[r.strip() for r in a.rooms.split(",") if r.strip()] or None)
