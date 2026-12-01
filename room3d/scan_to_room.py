"""Fitwell room3d · 3D scan of a real room -> selectable floor, walls, ceiling and objects.

    python room3d/scan_to_room.py path/to/scan.glb

Works with a scan exported from a phone app as a mesh:
  - Polycam (LiDAR or Photo mode): Export -> GLB (or OBJ)
  - Apple RoomPlan-based apps (e.g. Polycam Room mode, Magicplan): export GLB/OBJ; their parts named
    Wall/Floor/Door/Window/Chair… are kept as they are
  - anything else that saves .glb / .gltf / .obj / .ply (mesh, not a point cloud)
For a .usdz, open it in Blender (File > Import > USD) and export as .glb first.

The scan is split into: Floor, Walls (one surface per wall), Ceiling, and Objects (each separate
piece of furniture). Colours come from the scan's own texture. UVs are flat, in metres, so a new
material tiles at real size.
"""
import argparse
import base64
import json
import math
import struct
import sys
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from build_room import planar_uv, update_index, write_glb  # noqa: E402

NAMED = {"floor": "Floor", "wall": "Wall", "ceiling": "Ceiling", "door": "Door", "window": "Window",
         "opening": "Opening", "chair": "Chair", "sofa": "Sofa", "table": "Table", "bed": "Bed",
         "storage": "Cabinet", "cabinet": "Cabinet", "refrigerator": "Fridge", "stove": "Stove", "sink": "Sink",
         "bathtub": "Bathtub", "toilet": "Toilet", "television": "Television", "fireplace": "Fireplace",
         "stairs": "Stairs", "washer": "Washer", "dishwasher": "Dishwasher", "oven": "Oven"}
NOT_CHANGEABLE = {"Television", "Fridge", "Stove", "Oven", "Washer", "Dishwasher", "Toilet", "Sink", "Opening"}


# ------------------------------------------------------------- loaders ---
class Part:
    def __init__(self, name, pos, col, faces):
        self.name, self.pos, self.col, self.faces = name, pos.astype(np.float32), col.astype(np.float32), faces.astype(np.int64)


def sample(tex, uv):
    """Nearest-pixel texture lookup with repeat wrapping; returns linear 0-1 sRGB colours."""
    w, h = tex.shape[1], tex.shape[0]
    x = np.mod(np.floor(uv[:, 0] * w).astype(np.int64), w)
    y = np.mod(np.floor(uv[:, 1] * h).astype(np.int64), h)
    return tex[y, x, :3].astype(np.float32) / 255.0


def load_gltf(path):
    path = Path(path)
    raw = path.read_bytes()
    if raw[:4] == b"glTF":
        jl = struct.unpack("<I", raw[12:16])[0]
        J = json.loads(raw[20:20 + jl])
        o = 20 + jl
        blob = raw[o + 8:o + 8 + struct.unpack("<I", raw[o:o + 4])[0]] if len(raw) > o else b""
        buffers = [blob]
    else:
        J = json.loads(raw)
        buffers = []
        for b in J.get("buffers", []):
            uri = b.get("uri", "")
            buffers.append(base64.b64decode(uri.split(",", 1)[1]) if uri.startswith("data:") else (path.parent / uri).read_bytes())
    if "KHR_draco_mesh_compression" in J.get("extensionsUsed", []):
        sys.exit("This GLB is Draco-compressed. Export it again without compression (or open in Blender and "
                 "re-export as GLB), then try again.")
    CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
    NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}

    def view_bytes(vi):
        v = J["bufferViews"][vi]
        b = buffers[v.get("buffer", 0)]
        return b[v.get("byteOffset", 0): v.get("byteOffset", 0) + v["byteLength"]], v.get("byteStride")

    def acc(i):
        a = J["accessors"][i]
        dt = np.dtype(CT[a["componentType"]])
        n = NC[a["type"]]
        data, stride = view_bytes(a["bufferView"])
        off = a.get("byteOffset", 0)
        if stride and stride != dt.itemsize * n:
            arr = np.ndarray((a["count"], n), dt, buffer=data, offset=off, strides=(stride, dt.itemsize)).copy()
        else:
            arr = np.frombuffer(data, dt, a["count"] * n, off).reshape(a["count"], n).copy()
        if a.get("normalized") and dt.kind in "ui":
            arr = arr.astype(np.float32) / np.iinfo(dt).max
        return arr

    tex_cache = {}

    def texture(ti):
        if ti in tex_cache:
            return tex_cache[ti]
        src = J["textures"][ti].get("source")
        if src is None:
            for ext in J["textures"][ti].get("extensions", {}).values():
                src = ext.get("source", src)
        im = J["images"][src]
        if "bufferView" in im:
            data = view_bytes(im["bufferView"])[0]
        elif im.get("uri", "").startswith("data:"):
            data = base64.b64decode(im["uri"].split(",", 1)[1])
        else:
            data = (path.parent / im["uri"]).read_bytes()
        arr = np.array(Image.open(BytesIO(data)).convert("RGB"))
        tex_cache[ti] = arr
        return arr

    def local(node):
        if "matrix" in node:
            return np.array(node["matrix"], np.float64).reshape(4, 4).T
        t = np.array(node.get("translation", [0, 0, 0]), np.float64)
        x, y, z, w = node.get("rotation", [0, 0, 0, 1])
        s = np.array(node.get("scale", [1, 1, 1]), np.float64)
        R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                      [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                      [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
        M = np.eye(4)
        M[:3, :3] = R * s
        M[:3, 3] = t
        return M

    parts = []

    def visit(ni, parent):
        node = J["nodes"][ni]
        M = parent @ local(node)
        if "mesh" in node:
            mesh = J["meshes"][node["mesh"]]
            name = node.get("name") or mesh.get("name") or f"part{ni}"
            for prim in mesh["primitives"]:
                if prim.get("mode", 4) != 4:
                    continue
                at = prim["attributes"]
                pos = acc(at["POSITION"]).astype(np.float64)
                pos = (np.c_[pos, np.ones(len(pos))] @ M.T)[:, :3]
                faces = acc(prim["indices"]).reshape(-1, 3) if "indices" in prim else np.arange(len(pos)).reshape(-1, 3)
                mat = J["materials"][prim["material"]] if "material" in prim and J.get("materials") else {}
                pbr = mat.get("pbrMetallicRoughness", {})
                factor = np.array(pbr.get("baseColorFactor", [1, 1, 1, 1])[:3], np.float32)
                col = np.tile(factor, (len(pos), 1))
                if "baseColorTexture" in pbr and "TEXCOORD_%d" % pbr["baseColorTexture"].get("texCoord", 0) in at:
                    uv = acc(at["TEXCOORD_%d" % pbr["baseColorTexture"].get("texCoord", 0)])
                    col = sample(texture(pbr["baseColorTexture"]["index"]), uv) * factor
                elif "COLOR_0" in at:
                    c = acc(at["COLOR_0"])[:, :3].astype(np.float32)
                    col = c * factor
                parts.append(Part(name, pos, col, faces))
        for c in node.get("children", []):
            visit(c, M)

    scene = J.get("scenes", [{"nodes": list(range(len(J.get("nodes", []))))}])[J.get("scene", 0)]
    for ni in scene["nodes"]:
        visit(ni, np.eye(4))
    return parts


def load_obj(path):
    path = Path(path)
    V, VT, mats, cur = [], [], {}, None
    groups = {}  # (name, material) -> list of (v idx, vt idx) triples
    name = "scan"
    for line in path.read_text(errors="ignore").splitlines():
        t = line.split()
        if not t:
            continue
        if t[0] == "v":
            V.append([float(x) for x in t[1:4]])
        elif t[0] == "vt":
            VT.append([float(t[1]), float(t[2]) if len(t) > 2 else 0.0])
        elif t[0] in ("o", "g") and len(t) > 1:
            name = " ".join(t[1:])
        elif t[0] == "usemtl":
            cur = " ".join(t[1:])
        elif t[0] == "mtllib":
            mf = path.parent / " ".join(t[1:])
            if mf.exists():
                m = None
                for ml in mf.read_text(errors="ignore").splitlines():
                    s = ml.split()
                    if not s:
                        continue
                    if s[0] == "newmtl":
                        m = " ".join(s[1:]); mats[m] = {"Kd": [0.8, 0.8, 0.8]}
                    elif s[0] == "Kd" and m:
                        mats[m]["Kd"] = [float(x) for x in s[1:4]]
                    elif s[0] == "map_Kd" and m:
                        mats[m]["map"] = path.parent / s[-1]
        elif t[0] == "f":
            idx = []
            for c in t[1:]:
                p = c.split("/")
                vi = int(p[0]); ti = int(p[1]) if len(p) > 1 and p[1] else 0
                idx.append((vi - 1 if vi > 0 else len(V) + vi, (ti - 1 if ti > 0 else len(VT) + ti) if ti else -1))
            for k in range(1, len(idx) - 1):  # fan-triangulate polygons
                groups.setdefault((name, cur), []).extend([idx[0], idx[k], idx[k + 1]])
    V, VT = np.array(V, np.float64), np.array(VT, np.float32) if VT else np.zeros((1, 2), np.float32)
    parts, texcache = [], {}
    for (nm, mat), corners in groups.items():
        c = np.array(corners)
        pos = V[c[:, 0]]
        m = mats.get(mat, {})
        if "map" in m and (c[:, 1] >= 0).any() and Path(m["map"]).exists():
            if m["map"] not in texcache:
                texcache[m["map"]] = np.array(Image.open(m["map"]).convert("RGB"))
            uv = VT[np.maximum(c[:, 1], 0)].copy()
            uv[:, 1] = 1 - uv[:, 1]  # OBJ v goes up
            col = sample(texcache[m["map"]], uv)
        else:
            col = np.tile(np.array(m.get("Kd", [0.8, 0.8, 0.8]), np.float32), (len(pos), 1))
        parts.append(Part(nm, pos, col, np.arange(len(pos)).reshape(-1, 3)))
    return parts


def load_ply(path):
    raw = Path(path).read_bytes()
    end = raw.index(b"end_header") + len(b"end_header")
    end = raw.index(b"\n", end) + 1
    header = raw[:end].decode(errors="ignore").splitlines()
    fmt = next(l.split()[1] for l in header if l.startswith("format"))
    elements, cur = [], None
    for l in header:
        s = l.split()
        if s[:1] == ["element"]:
            cur = {"name": s[1], "count": int(s[2]), "props": []}; elements.append(cur)
        elif s[:1] == ["property"] and cur:
            cur["props"].append(s[1:])
    T = {"char": "i1", "uchar": "u1", "int8": "i1", "uint8": "u1", "short": "i2", "ushort": "u2", "int16": "i2",
         "uint16": "u2", "int": "i4", "uint": "u4", "int32": "i4", "uint32": "u4", "float": "f4", "float32": "f4",
         "double": "f8", "float64": "f8"}
    end_ch = "<" if "little" in fmt else ">"
    body = raw[end:]
    data, off = {}, 0
    if fmt == "ascii":
        lines = body.decode(errors="ignore").split("\n")
        li = 0
        for el in elements:
            rows = [lines[li + i].split() for i in range(el["count"])]; li += el["count"]
            if el["name"] == "vertex":
                names = [p[-1] for p in el["props"]]
                arr = np.array(rows, np.float64)[:, :len(names)]
                data["vertex"] = {n: arr[:, i] for i, n in enumerate(names)}
            elif el["name"] == "face":
                data["face"] = [list(map(int, r[1:1 + int(r[0])])) for r in rows]
    else:
        for el in elements:
            if el["name"] == "face" and el["props"] and el["props"][0][0] == "list":
                _, ct, it, _n = el["props"][0]
                dt = np.dtype([("n", end_ch + T[ct]), ("i", end_ch + T[it], 3)])
                arr = np.frombuffer(body, dt, el["count"], off)
                if (arr["n"] == 3).all():
                    data["face"] = arr["i"].astype(np.int64); off += dt.itemsize * el["count"]
                else:
                    faces = []
                    cts, its = np.dtype(end_ch + T[ct]), np.dtype(end_ch + T[it])
                    for _ in range(el["count"]):
                        n = int(np.frombuffer(body, cts, 1, off)[0]); off += cts.itemsize
                        faces.append(np.frombuffer(body, its, n, off).tolist()); off += its.itemsize * n
                    data["face"] = faces
            else:
                dt = np.dtype([(p[-1], end_ch + T[p[0]]) for p in el["props"]])
                arr = np.frombuffer(body, dt, el["count"], off); off += dt.itemsize * el["count"]
                if el["name"] == "vertex":
                    data["vertex"] = {n: arr[n].astype(np.float64) for n in arr.dtype.names}
    v = data.get("vertex")
    if v is None or "face" not in data:
        sys.exit("This PLY has no faces (it's a point cloud). Export the scan as a mesh (GLB/OBJ) instead.")
    pos = np.stack([v["x"], v["y"], v["z"]], 1)
    if all(k in v for k in ("red", "green", "blue")):
        col = np.stack([v["red"], v["green"], v["blue"]], 1) / (255.0 if np.max(v["red"]) > 1 else 1.0)
    else:
        col = np.full((len(pos), 3), 0.8)
    f = data["face"]
    if isinstance(f, list):
        tri = [[p[0], p[k], p[k + 1]] for p in f for k in range(1, len(p) - 1)]
        f = np.array(tri, np.int64)
    return [Part(Path(path).stem, pos, col, f)]


def load_any(path):
    ext = Path(path).suffix.lower()
    if ext in (".glb", ".gltf"):
        return load_gltf(path)
    if ext == ".obj":
        return load_obj(path)
    if ext == ".ply":
        return load_ply(path)
    sys.exit(f"Unsupported file type {ext}. Use .glb, .gltf, .obj or .ply (convert .usdz in Blender).")


# ------------------------------------------------------------ geometry ---
def soup(parts):
    """All parts -> one triangle list with per-corner positions/colours and the part index of each face."""
    P, C, F, src = [], [], [], []
    for i, p in enumerate(parts):
        f = p.faces
        P.append(p.pos[f].reshape(-1, 3)); C.append(p.col[f].reshape(-1, 3)); src.append(np.full(len(f), i))
    P = np.concatenate(P); C = np.concatenate(C)
    return P.reshape(-1, 3, 3), C.reshape(-1, 3, 3), np.concatenate(src)


def simplify(tris, cols, src, cell):
    """Vertex clustering on a grid of `cell` metres: merges tiny triangles, keeps colours."""
    pts = tris.reshape(-1, 3)
    key = np.floor(pts / cell).astype(np.int64)
    uniq, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.reshape(-1)
    cnt = np.bincount(inv, minlength=len(uniq))[:, None]
    newp = np.zeros((len(uniq), 3)); np.add.at(newp, inv, pts); newp /= cnt
    newc = np.zeros((len(uniq), 3)); np.add.at(newc, inv, cols.reshape(-1, 3)); newc /= cnt
    f = inv.reshape(-1, 3)
    ok = (f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2])
    f = f[ok]
    return newp[f].astype(np.float32), newc[f].astype(np.float32), src[ok]


def components(tris, mask, tol=0.01):
    """Connected pieces among the faces in `mask` (faces sharing a corner within `tol` metres)."""
    idx = np.nonzero(mask)[0]
    if len(idx) == 0:
        return np.zeros(0, np.int64), idx
    key = np.round(tris[idx].reshape(-1, 3) / tol).astype(np.int64)
    _, vid = np.unique(key, axis=0, return_inverse=True)
    vid = vid.reshape(-1, 3)
    parent = np.arange(vid.max() + 1)

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]; a = parent[a]
        return a
    for a, b, c in vid:
        ra, rb, rc = find(a), find(b), find(c)
        parent[rb] = ra; parent[rc] = ra
    roots = np.array([find(v) for v in vid[:, 0]])
    _, lab = np.unique(roots, return_inverse=True)
    return lab, idx


def build(scan_path, out_root, units="auto", z_up=False, max_tris=400_000):
    parts = load_any(scan_path)
    if not parts:
        sys.exit("No triangles found in this file.")
    tris, cols, src = soup(parts)
    if z_up:  # Z-up (some OBJ/PLY exports) -> Y-up
        tris = tris[..., [0, 2, 1]] * np.array([1, 1, -1], np.float32)
    diag = float(np.linalg.norm(tris.reshape(-1, 3).max(0) - tris.reshape(-1, 3).min(0)))
    k = {"m": 1.0, "cm": 0.01, "mm": 0.001}.get(units, 0.01 if diag > 60 else 1.0)
    tris = tris * k
    print(f"Loaded {len(parts)} part(s), {len(tris):,} triangles, size ≈ {diag * k:.1f} m diagonal")
    if len(tris) > max_tris:
        cell = 0.01
        while True:
            t2, c2, s2 = simplify(tris, cols, src, cell)
            if len(t2) <= max_tris or cell > 0.08:
                break
            cell *= 1.5
        tris, cols, src = t2, c2, s2
        print(f"   simplified to {len(tris):,} triangles ({cell * 100:.0f} cm detail)")
    # put the floor at y = 0 and centre the room
    pts = tris.reshape(-1, 3)
    y0 = np.percentile(pts[:, 1], 1)
    centre = np.array([(pts[:, 0].min() + pts[:, 0].max()) / 2, y0, (pts[:, 2].min() + pts[:, 2].max()) / 2], np.float32)
    tris = tris - centre
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    area = np.linalg.norm(n, axis=1) / 2
    n = n / (2 * area[:, None] + 1e-12)
    cen = tris.mean(1)
    ymax = np.percentile(cen[:, 1], 99)

    label = np.full(len(tris), -1)
    groups = []  # (name, changeable)

    # 1) parts the scanning app already named (RoomPlan-style: Wall0, Floor0, Chair2…)
    for i, p in enumerate(parts):
        low = p.name.lower()
        hit = next((v for k_, v in NAMED.items() if k_ in low), None)
        if hit:
            groups.append((f"{hit} {sum(1 for g in groups if g[0].startswith(hit)) + 1}", hit not in NOT_CHANGEABLE))
            label[src == i] = len(groups) - 1
    named = label >= 0
    rest = ~named
    # 2) floor and ceiling: horizontal faces at the bottom / top
    floor = rest & (n[:, 1] > 0.9) & (cen[:, 1] < 0.15)
    ceil = rest & (n[:, 1] < -0.9) & (cen[:, 1] > ymax - 0.25)
    for m_, nm in ((floor, "Floor"), (ceil, "Ceiling")):
        if area[m_].sum() > 0.5:
            groups.append((nm, True)); label[m_] = len(groups) - 1
    # 3) walls: repeatedly take the biggest vertical plane (any faces within 8 cm and 25°) on the room's outside
    vert = rest & (label < 0) & (np.abs(n[:, 1]) < 0.3)
    ang = np.round(np.degrees(np.arctan2(n[:, 2], n[:, 0])) / 10).astype(int) % 36
    off = np.round((cen * n).sum(1) / 0.1).astype(int)
    wi, tried = 0, 0
    while tried < 40:
        cand = np.nonzero(vert & (label < 0))[0]
        if len(cand) == 0:
            break
        keys = {}
        for i in cand:
            keys.setdefault((ang[i], off[i]), []).append(i)
        seed = np.array(max(keys.values(), key=lambda v: area[v].sum()))
        nn = (n[seed] * area[seed, None]).sum(0); nn /= np.linalg.norm(nn) + 1e-9
        d = float(((cen[seed] @ nn) * area[seed]).sum() / area[seed].sum())
        inl = cand[(n[cand] @ nn > 0.9) & (np.abs(cen[cand] @ nn - d) < 0.08)]
        tried += 1
        if area[inl].sum() < 1.0:  # at least 1 m² of flat vertical surface
            break
        side = cen @ nn - d  # a wall has (almost) the whole room on one side
        if min((side > 0.1).mean(), (side < -0.1).mean()) > 0.15:
            vert[inl] = False  # a flat side of furniture, not a wall: leave it for objects
            continue
        wi += 1
        groups.append((f"Wall {wi}", True)); label[inl] = len(groups) - 1
    # 4) everything else: separate objects
    other = label < 0
    lab, idx = components(tris, other)
    if len(idx):
        sizes = np.bincount(lab, weights=area[idx])
        small = []
        for c in np.argsort(-sizes):
            fa = idx[lab == c]
            if sizes[c] < 0.15:
                small.append(fa); continue
            groups.append((f"Object {sum(1 for g in groups if g[0].startswith('Object')) + 1}", True))
            label[fa] = len(groups) - 1
        if small:
            groups.append(("Small items", False)); label[np.concatenate(small)] = len(groups) - 1

    meshes, meta = [], []
    for gi, (name, changeable) in enumerate(groups):
        fa = np.nonzero(label == gi)[0]
        if len(fa) == 0:
            continue
        pos = tris[fa].reshape(-1, 3).astype(np.float32)
        col = np.clip(cols[fa].reshape(-1, 3), 0, 1).astype(np.float32)
        normal = n[fa].T @ area[fa]
        normal = normal / (np.linalg.norm(normal) + 1e-9)
        uv = planar_uv(pos, normal if np.linalg.norm(n[fa].mean(0)) > 0.6 else None)
        meshes.append({"name": name, "pos": pos, "col": col, "uv": uv,
                       "faces": np.arange(len(pos), dtype=np.uint32).reshape(-1, 3)})
        meta.append({"id": len(meta), "name": name, "detected_material": "", "changeable": changeable,
                     "flat": name.split()[0] in ("Floor", "Ceiling", "Wall"), "kind": name.split()[0].lower(),
                     "image_area_pct": round(float(area[fa].sum()), 1),
                     "size_m": [round(float(np.ptp(pos[:, 0])), 2), round(float(np.ptp(pos[:, 2])), 2)],
                     "triangles": int(len(fa))})
    out = Path(out_root) / Path(scan_path).stem
    out.mkdir(parents=True, exist_ok=True)
    write_glb(out / "room.glb", meshes)
    allp = tris.reshape(-1, 3)
    info = {"kind": "scan", "size_m": [round(float(np.ptp(allp[:, 0])), 2), round(float(np.ptp(allp[:, 1])), 2),
            round(float(np.ptp(allp[:, 2])), 2)], "models": {"geometry": "3D scan", "surfaces": "planes + objects"},
            "surfaces": meta}
    (out / "surfaces.json").write_text(json.dumps(info, indent=2))
    update_index(out_root)
    print(f"Done: {len(meta)} surfaces ({', '.join(m['name'] for m in meta[:12])}{'…' if len(meta) > 12 else ''}) -> {out}")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scan")
    ap.add_argument("--units", default="auto", choices=["auto", "m", "cm", "mm"])
    ap.add_argument("--z-up", action="store_true", help="the scan uses Z as 'up' (try this if the room lies on its side)")
    ap.add_argument("--max-triangles", type=int, default=400_000)
    ap.add_argument("--out", default=str(HERE / "outputs"))
    a = ap.parse_args()
    build(a.scan, a.out, a.units, a.z_up, a.max_triangles)
