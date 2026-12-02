"""Fitwell room3d · turn one room photo into a 3D room with selectable surfaces.

    python room3d/build_room.py path/to/room.jpg            (from the repo root)

Pipeline (all pretrained, no training needed):
  1. Geometry  · MoGe-2 (Microsoft)      -> metric 3D shape of every pixel + the camera's field of view
                 (fallback: Depth Anything V2 Metric Indoor)
  2. Surfaces  · SAM 3 (Meta)            -> clean outlines from words: floor, wall, sofa, rug, curtain…
                 (fallback: connected regions of one material)
  3. Materials · Apple DMS46             -> material name of every pixel (fitwell-dms/models)
  4. Each surface becomes its own 3D mesh; walls/floors/ceilings are fitted to flat planes and
     continue behind furniture; flat UVs in metres so a new material tiles at real scale.
  5. Writes outputs/<name>/room.glb + surfaces.json + preview images.
Optional: room3d/marble_world.py makes a full explorable world of the same photo (World Labs Marble).
Then open the viewer:  python room3d/serve.py  ->  http://localhost:8000
"""
import argparse
import json
import math
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
DMS_DIR = REPO / "fitwell-dms"

# Apple DMS46 output index -> taxonomy id (same as fitwell-dms/recognise.py)
DMS_IDS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 15, 16, 17, 18, 19, 20, 21, 23, 24, 26, 27, 29,
           30, 32, 33, 34, 35, 36, 37, 38, 39, 41, 43, 44, 46, 47, 48, 49, 50, 51, 52, 53, 56]
# Surfaces we never offer to re-material (open air, people, plants...)
NOT_A_SURFACE = {"Sky", "Skin/lips", "Hair", "Fur", "Foliage", "Food", "Fire", "Water", "Animal skin",
                 "Snow", "Ice", "No label"}


# ---------------------------------------------------------------- models ---
def pick_device():
    import torch
    if torch.cuda.is_available():
        return "cuda"
    return "cpu"


def estimate_depth(img, model_id, device):
    """Metric depth in metres, same size as img."""
    import torch
    from transformers import AutoImageProcessor, AutoModelForDepthEstimation
    proc = AutoImageProcessor.from_pretrained(model_id)
    model = AutoModelForDepthEstimation.from_pretrained(model_id).to(device).eval()
    with torch.inference_mode():
        inputs = proc(images=img, return_tensors="pt").to(device)
        pred = model(**inputs).predicted_depth  # (1, h, w)
        pred = torch.nn.functional.interpolate(pred[:, None], size=(img.height, img.width),
                                               mode="bicubic", align_corners=False)[0, 0]
    d = pred.float().cpu().numpy()
    if "Metric" not in model_id:  # relative model gives inverse depth: turn into rough metres
        d = d - d.min()
        d = 1.0 / (d / (d.max() + 1e-6) * 0.85 + 0.15)
        d = d / np.median(d) * 3.0
    return np.clip(d, 0.2, 30.0).astype(np.float32)


def segment_materials(img, device):
    """Per-pixel DMS46 material index and the 46 names, using the model already in the repo."""
    import torch
    taxonomy = json.loads((DMS_DIR / "taxonomy.json").read_text())
    names = [taxonomy["names"][i] for i in DMS_IDS]
    colors = np.array([taxonomy["srgb_colormap"][i] for i in DMS_IDS], dtype=np.uint8)
    ckpt = DMS_DIR / "models" / "DMS46_v1.pt"
    if not ckpt.is_file() or ckpt.stat().st_size < 10_000:
        sys.exit(f"Missing {ckpt}. From the repo root run:  git lfs pull --include=\"fitwell-dms/models/*\"")
    model = torch.jit.load(str(ckpt), map_location=device).eval()
    x = torch.from_numpy(np.array(img)).permute(2, 0, 1).float() / 255
    x = (x - torch.tensor([.485, .456, .406])[:, None, None]) / torch.tensor([.229, .224, .225])[:, None, None]
    with torch.inference_mode():
        out = model(x.unsqueeze(0).to(device))
        mask = out[0].cpu()[0, 0].numpy().astype(np.uint8)
    if mask.shape != (img.height, img.width):
        mask = np.array(Image.fromarray(mask).resize(img.size, Image.NEAREST))
    return mask, names, colors


MOGE_DEFAULT = "Ruicheng/moge-2-vitl-normal"   # best, for NVIDIA GPUs
MOGE_LAPTOP = "Ruicheng/moge-2-vits-normal"    # light, used automatically on a CPU
SAM3_ID = "facebook/sam3"
# (prompt, can the material be changed?)
SAM3_PROMPTS = [("floor", True), ("wall", True), ("ceiling", True), ("window", True), ("door", True),
                ("rug", True), ("sofa", True), ("armchair", True), ("chair", True), ("coffee table", True),
                ("table", True), ("cabinet", True), ("shelf", True), ("bed", True), ("curtain", True),
                ("kitchen countertop", True), ("cushion", True), ("plant", False), ("television", False),
                ("lamp", False), ("painting", False), ("picture frame", False), ("wall panel", True),
                ("tv unit", True), ("ottoman", True), ("throw blanket", True)]


def moge_geometry(img, model_id, device):
    """MoGe-2: metric depth, the camera's field of view and a mask of reliable pixels."""
    import torch
    from moge.model.v2 import MoGeModel
    model = MoGeModel.from_pretrained(model_id).to(device).eval()
    x = torch.tensor(np.array(img) / 255.0, dtype=torch.float32, device=device).permute(2, 0, 1)
    with torch.inference_mode():
        gpu = device == "cuda"
        try:  # half precision only works on an NVIDIA GPU; on a CPU also use a lower internal resolution
            out = model.infer(x, resolution_level=9 if gpu else 7, use_fp16=gpu)
        except TypeError:
            out = model.infer(x, use_fp16=gpu)
    depth = out["depth"].float().cpu().numpy()
    mask = out["mask"].cpu().numpy().astype(bool) & np.isfinite(depth) & (depth > 0)
    k = out["intrinsics"].float().cpu().numpy()
    fov = math.degrees(2 * math.atan(0.5 / float(k[0, 0])))  # intrinsics are normalised by image width
    depth = nearest_fill(np.where(mask, depth, 0).astype(np.float32), mask)
    return np.clip(depth, 0.2, 30.0).astype(np.float32), fov, mask


def sam3_surfaces(img, labels, names, prompts, device, min_area_pct, threshold):
    """SAM 3: one clean outline per thing we name; DMS46 tells us what each is made of."""
    import torch
    from transformers import Sam3Model, Sam3Processor
    model = Sam3Model.from_pretrained(SAM3_ID).to(device).eval()
    proc = Sam3Processor.from_pretrained(SAM3_ID)
    h, w = labels.shape
    min_px = h * w * min_area_pct / 100
    found = []
    # read the photo once and reuse it for every word (the slow part); older transformers: per word
    img_inputs = proc(images=img, return_tensors="pt").to(device)
    sizes = img_inputs.get("original_sizes").tolist()
    try:
        with torch.inference_mode():
            vision = model.get_vision_features(pixel_values=img_inputs.pixel_values)
    except (AttributeError, TypeError) as e:
        print(f"   (photo features not reusable in this transformers version: {type(e).__name__}; slower path)")
        vision = None
    for prompt, changeable in prompts:
        with torch.inference_mode():
            if vision is not None:
                out = model(vision_embeds=vision, **proc(text=prompt, return_tensors="pt").to(device))
            else:
                out = model(**proc(images=img, text=prompt, return_tensors="pt").to(device))
        res = proc.post_process_instance_segmentation(out, threshold=threshold, mask_threshold=0.5,
                                                      target_sizes=sizes)[0]
        n = 0
        for m, sc in zip(res["masks"], res["scores"]):
            m = np.asarray(m.cpu() if hasattr(m, "cpu") else m).astype(bool)
            if m.shape != (h, w):
                m = np.array(Image.fromarray(m.astype(np.uint8) * 255).resize((w, h), Image.NEAREST)) > 127
            if m.sum() >= min_px:
                found.append({"mask": m, "group": prompt.title(), "changeable": changeable, "score": float(sc)})
                n += 1
        print(f"   SAM 3 · {prompt:18s} {n} found")
    # close small gaps and ragged borders in each outline (stops the "staircase" and holes)
    import cv2
    kc = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    for f in found:
        m = cv2.morphologyEx(f["mask"].astype(np.uint8), cv2.MORPH_CLOSE, kc)
        n, lab, st, _ = cv2.connectedComponentsWithStats((1 - m).astype(np.uint8), 4)
        for c in range(1, n):  # fill small holes inside the outline (not big ones: those are real objects)
            x, y, ww, hh, a = st[c]
            if a < 0.02 * m.sum() and x > 0 and y > 0 and x + ww < w and y + hh < h:
                m[lab == c] = 1
        f["mask"] = m.astype(bool)
    # paint big things first so smaller things in front of them win the overlapping pixels
    owner = np.full((h, w), -1, np.int32)
    for i in sorted(range(len(found)), key=lambda i: -found[i]["mask"].sum()):
        owner[found[i]["mask"]] = i
    surfaces = []
    for i, f in enumerate(found):
        m = owner == i
        if m.sum() < min_px:
            continue
        mats = np.bincount(labels[m], minlength=len(names))
        f["mask"] = m
        f["material"] = names[int(mats.argmax())]
        surfaces.append(f)
    rest = owner < 0
    return surfaces, rest


MOBILE_SAM = REPO / "fitwell-v2" / "mobile_sam.pt"   # Ugo's MobileSAM checkpoint (40 MB, in the repo)


def mobile_sam_fill(img, labels, names, rest, min_area_pct):
    """Areas SAM 3 has no word for (paintings, wall panels, throws…): take MobileSAM's object outlines
    inside them and name each one by its DMS46 material. Returns (surfaces, what is still unclaimed)."""
    if not MOBILE_SAM.is_file():
        return [], rest
    try:
        from ultralytics import SAM
    except ImportError:
        print("   (MobileSAM gap fill skipped: pip install ultralytics)")
        return [], rest
    h, w = labels.shape
    min_px = h * w * min_area_pct / 100
    try:
        r = SAM(str(MOBILE_SAM))(np.asarray(img)[:, :, ::-1], verbose=False)[0]  # BGR, segment everything
    except Exception as e:
        print(f"   (MobileSAM failed: {type(e).__name__}: {str(e)[:120]})")
        return [], rest
    if r.masks is None:
        return [], rest
    masks = []
    for m in r.masks.data.cpu().numpy():
        m = m > 0.5
        if m.shape != (h, w):
            m = np.array(Image.fromarray(m.astype(np.uint8) * 255).resize((w, h), Image.NEAREST)) > 127
        masks.append(m)
    out, left = [], rest.copy()
    for m in sorted(masks, key=lambda m: m.sum()):  # small first: a painting before the wall area around it
        own = m & left
        if own.sum() < min_px or own.sum() < 0.6 * m.sum():  # mostly SAM 3's already, or too small
            continue
        mat = names[int(np.bincount(labels[own], minlength=len(names)).argmax())]
        out.append({"mask": own, "material": mat, "group": mat, "changeable": mat not in NOT_A_SURFACE})
        left &= ~own
    print(f"   MobileSAM · {len(out)} extra surfaces in areas SAM 3 left unnamed")
    return out, left


# -------------------------------------------------------------- surfaces ---
def find_surfaces(labels, names, min_area_pct, region=None):
    """Connected regions of one material (inside region) -> surfaces."""
    import cv2
    h, w = labels.shape
    min_px = h * w * min_area_pct / 100
    used = np.zeros((h, w), bool)
    out = []
    kernel = np.ones((5, 5), np.uint8)
    for li in np.unique(labels):
        name = names[li]
        m = (labels == li)
        if region is not None:
            m &= region
        m = m.astype(np.uint8)
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, kernel)
        n, comp, stats, _ = cv2.connectedComponentsWithStats(m, 8)
        for c in range(1, n):
            if stats[c, cv2.CC_STAT_AREA] >= min_px:
                cm = comp == c
                out.append((cm, name))
                used |= cm
    rest = ~used if region is None else (region & ~used)
    if rest.any():
        out.append((rest, "Other"))
    # biggest first, then number repeated names: "Wood 1", "Wood 2"
    out.sort(key=lambda s: -s[0].sum())
    count, seen = {}, {}
    for _, nm in out:
        count[nm] = count.get(nm, 0) + 1
    result = []
    for m, nm in out:
        seen[nm] = seen.get(nm, 0) + 1
        label = nm if count[nm] == 1 else f"{nm} {seen[nm]}"
        result.append({"mask": m, "material": nm, "group": nm, "name": label,
                       "changeable": nm not in NOT_A_SURFACE})
    return result


# ------------------------------------------------------------------ mesh ---
# materials that are almost always flat: walls, floors, ceilings, windows
PLANAR_HINTS = ("paint", "plaster", "wallpaper", "tile", "wood", "carpet", "ceiling", "concrete",
                "brick", "stone", "glass", "mirror", "asphalt", "wall", "floor", "window", "door", "rug")
NOT_FLAT_GROUPS = ("sofa", "armchair", "chair", "cushion", "plant", "lamp", "bed", "curtain")


def rays(h, w, fov_deg):
    """Direction of each pixel's ray (three.js axes: x right, y up, camera looks down -z), z = -1."""
    f = (w / 2) / math.tan(math.radians(fov_deg) / 2)
    u, v = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    return np.stack([(u - w / 2) / f, -(v - h / 2) / f, -np.ones_like(u)], -1)


def nearest_fill(values, valid):
    """Give every pixel the value of its nearest valid pixel (stops edge spikes)."""
    import cv2
    if valid.all():
        return values.copy()
    _, lab = cv2.distanceTransformWithLabels((~valid).astype(np.uint8), cv2.DIST_L2, 5,
                                             labelType=cv2.DIST_LABEL_PIXEL)
    ys, xs = np.nonzero(valid)
    idx = np.clip(lab - 1, 0, len(ys) - 1)
    return values[ys[idx], xs[idx]]


def fit_plane(pts, rng, iters=300):
    """RANSAC plane n.p + d = 0 -> (n, d, inlier fraction)."""
    if len(pts) < 50:
        return None
    best = (None, None, 0.0)
    scale = np.linalg.norm(pts, axis=1)
    for _ in range(iters):
        a, b, c = pts[rng.choice(len(pts), 3, replace=False)]
        n = np.cross(b - a, c - a)
        nn = np.linalg.norm(n)
        if nn < 1e-9:
            continue
        n /= nn
        d = -n @ a
        inl = np.abs(pts @ n + d) < 0.025 * scale
        frac = inl.mean()
        if frac > best[2]:
            best = (n, d, frac, inl)
    if best[0] is None:
        return None
    n, d, frac, inl = best
    q = pts[inl]  # refine with least squares on inliers
    centre = q.mean(0)
    n = np.linalg.svd(q - centre, full_matrices=False)[2][2]
    return n, -n @ centre, frac


def surface_mesh(ray, depth_s, own, cells, photo, filled, step, edge_ratio, planar, grazing=78.0):
    """Grid mesh over the cells of one surface, using that surface's own clean depth."""
    h, w = depth_s.shape
    ys = np.arange(0, h - step, step)
    xs = np.arange(0, w - step, step)
    gy, gx = np.meshgrid(ys, xs, indexing="ij")
    keep = cells[np.minimum(gy + step // 2, h - 1), np.minimum(gx + step // 2, w - 1)]
    if not planar:
        dq = np.stack([depth_s[gy, gx], depth_s[gy, gx + step], depth_s[gy + step, gx],
                       depth_s[gy + step, gx + step]], -1)
        keep &= (dq.max(-1) / dq.min(-1)) < edge_ratio
    if keep.sum() < 4:
        return None
    gy, gx = gy[keep], gx[keep]
    corners = [(gy, gx), (gy, gx + step), (gy + step, gx), (gy + step, gx + step)]
    flat = np.concatenate([cy * w + cx for cy, cx in corners])
    uniq, inv = np.unique(flat, return_inverse=True)
    ia, ib, ic, id_ = np.split(inv, 4)
    faces = np.concatenate([np.stack([ia, ic, ib], 1), np.stack([ib, ic, id_], 1)]).astype(np.uint32)
    vy, vx = uniq // w, uniq % w
    pos = (ray[vy, vx] * depth_s[vy, vx][:, None]).astype(np.float32)
    if not planar and grazing > 0:
        # drop "streak" triangles: faces seen almost edge-on are depth smears between an object and
        # whatever is behind it, never a real surface facing the camera
        p0, p1, p2 = pos[faces[:, 0]], pos[faces[:, 1]], pos[faces[:, 2]]
        nrm = np.cross(p1 - p0, p2 - p0)
        cen = (p0 + p1 + p2) / 3
        cosang = np.abs((nrm * cen).sum(1)) / (np.linalg.norm(nrm, axis=1) * np.linalg.norm(cen, axis=1) + 1e-9)
        faces = faces[cosang > math.cos(math.radians(grazing))]
        if len(faces) < 4:
            return None
        used = np.unique(faces)
        remap = np.full(len(pos), -1, np.int64)
        remap[used] = np.arange(len(used))
        faces = remap[faces].astype(np.uint32)
        pos, uniq = pos[used], uniq[used]
        vy, vx = uniq // w, uniq % w
    col = np.where(own[vy, vx][:, None], photo[vy, vx], filled[vy, vx]).astype(np.float32) / 255.0
    centre = pos.mean(0)
    _, _, vt = np.linalg.svd(pos - centre, full_matrices=False)
    ax_u, ax_v = vt[0], vt[1]
    if abs(vt[2][1]) > 0.8:  # floor/ceiling: keep texture aligned to the room, not the camera
        ax_u = np.array([1, 0, 0], np.float32); ax_v = np.array([0, 0, -1], np.float32)
    uv = np.stack([(pos - centre) @ ax_u, (pos - centre) @ ax_v], 1).astype(np.float32)
    return {"pos": pos, "col": col, "uv": uv, "faces": faces, "normal": vt[2].tolist(),
            "size_m": [round(float(np.ptp(uv[:, 0])), 2), round(float(np.ptp(uv[:, 1])), 2)]}


def build_meshes(img, depth, surfaces, fov, step, edge_ratio, extend_pct, grazing=78.0):
    """Clean depth per surface, flatten walls/floors, fill behind furniture, then mesh."""
    import cv2
    h, w = depth.shape
    ray = rays(h, w, fov)
    photo = np.array(img)
    rng = np.random.default_rng(0)
    med = float(np.median(depth))
    depth = cv2.bilateralFilter(depth, 7, 0.05 * med, 3)
    sid = np.full((h, w), -1, np.int32)
    for i, s in enumerate(surfaces):
        sid[s["mask"]] = i
    kernel = np.ones((5, 5), np.uint8)
    fields, planar = [], []
    for i, s in enumerate(surfaces):
        m = s["mask"]
        inner = cv2.erode(m.astype(np.uint8), kernel).astype(bool)
        if inner.sum() < 30:
            inner = m
        d_s = nearest_fill(depth, inner)  # edge pixels take depth from inside the surface
        is_planar = False
        group = s.get("group", s["material"]).lower()
        name = (group + " " + s["material"]).lower()
        area = m.mean()
        hinted = any(k in name for k in PLANAR_HINTS) and not any(k in group for k in NOT_FLAT_GROUPS)
        if group != s["material"].lower() and not any(k in group for k in PLANAR_HINTS):
            hinted = False  # SAM 3 named it as an object (table, cabinet…): only flatten if it really is flat
        if area > 0.015 and (hinted or area > 0.08):
            ys, xs = np.nonzero(inner)
            pick = rng.choice(len(ys), min(4000, len(ys)), replace=False)
            pts = ray[ys[pick], xs[pick]] * d_s[ys[pick], xs[pick]][:, None]
            plane = fit_plane(pts, rng)
            if plane and plane[2] > (0.7 if hinted else 0.9):
                s["plane"] = plane[:2]
                n, d, _ = plane
                denom = ray @ n
                with np.errstate(divide="ignore", invalid="ignore"):
                    pd = -d / denom
                far = float(np.percentile(d_s[inner], 98)) * 1.05  # never push the plane past the surface's own far edge
                ok = np.isfinite(pd) & (pd > 0.75 * d_s) & (pd < 1.3 * d_s) & (pd < far)
                d_s = np.where(ok, pd, d_s).astype(np.float32)
                s["plane_ok"] = ok
                is_planar = True
        s["planar"] = is_planar
        fields.append(d_s); planar.append(is_planar)
    # join pieces of the same flat surface that furniture split apart (Floor 1 + Floor 2 -> Floor)
    merged = True
    while merged:
        merged = False
        for i in range(len(surfaces)):
            for j in range(i + 1, len(surfaces)):
                a, b = surfaces[i], surfaces[j]
                if not (planar[i] and planar[j] and a.get("group", a["material"]) == b.get("group", b["material"])):
                    continue
                (n1, d1), (n2, d2) = a["plane"], b["plane"]
                if n1 @ n2 < 0:
                    n2, d2 = -n2, -d2
                if n1 @ n2 > 0.97 and abs(d1 - d2) < 0.08 * max(abs(d1), abs(d2), 0.5):
                    a["mask"] = a["mask"] | b["mask"]
                    sid[b["mask"]] = i
                    fields[i] = np.where(b["mask"], fields[j], fields[i])
                    a["plane_ok"] = a["plane_ok"] | b["plane_ok"]
                    del surfaces[j], fields[j], planar[j]
                    sid[sid > j] -= 1
                    merged = True
                    break
            if merged:
                break
    count, seen = {}, {}
    for s in surfaces:
        g = s.get("group", s["material"])
        count[g] = count.get(g, 0) + 1
    for s in surfaces:
        g = s.get("group", s["material"])
        seen[g] = seen.get(g, 0) + 1
        s["name"] = g if count[g] == 1 else f"{g} {seen[g]}"
    # an "empty room" photo: paint over furniture so walls/floor behind it get a believable colour
    obstacles = np.zeros((h, w), np.uint8)
    for i, s in enumerate(surfaces):
        if not planar[i]:
            obstacles[s["mask"]] = 255
    filled = cv2.inpaint(photo, cv2.dilate(obstacles, kernel), 7, cv2.INPAINT_TELEA) if obstacles.any() else photo
    ext_px = extend_pct / 100 * max(h, w)
    meshes = []
    for i, s in enumerate(surfaces):
        own = sid == i
        cells = cv2.dilate(own.astype(np.uint8), np.ones((4 * step + 9, 4 * step + 9), np.uint8)).astype(bool)  # 3D reaches past the outline (outline itself unchanged), so the touch-up brush can add pixels
        if planar[i] and s["mask"].mean() > 0.05 and ext_px > 0:
            # extend big walls/floors behind objects standing in front of them
            dist = cv2.distanceTransform((~own).astype(np.uint8), cv2.DIST_L2, 5)
            behind = (fields[i] > depth * 1.04) & (dist < ext_px) & s["plane_ok"]
            pts = ray * fields[i][..., None]
            for j in range(len(surfaces)):
                if planar[j] and j != i:
                    behind &= sid != j
                    if surfaces[j]["mask"].mean() < 0.04:
                        continue
                    # stay on the camera's side of every other wall/floor/ceiling
                    nj, dj = surfaces[j]["plane"]
                    behind &= np.sign(pts @ nj + dj + 0.03 * np.sign(dj)) == np.sign(dj)
            cells |= behind
        m = surface_mesh(ray, fields[i], own, cells, photo, filled, step, edge_ratio, planar[i], grazing)
        if m is None:
            continue
        m["name"] = s["name"]
        meshes.append((s, m))
    return meshes, depth


# ------------------------------------------------------------ GLB writer ---
def write_glb(path, meshes):
    """Minimal glTF 2.0 binary: one node per surface, POSITION + COLOR_0 + TEXCOORD_0."""
    blob = bytearray()
    views, accessors, gl_meshes, nodes = [], [], [], []

    def add(arr, target, comp, typ, minmax=False):
        nonlocal blob
        while len(blob) % 4:
            blob += b"\0"
        off = len(blob)
        data = np.ascontiguousarray(arr).tobytes()
        blob += data
        views.append({"buffer": 0, "byteOffset": off, "byteLength": len(data), "target": target})
        acc = {"bufferView": len(views) - 1, "componentType": comp, "count": int(arr.shape[0]), "type": typ}
        if minmax:
            acc["min"] = arr.min(0).tolist(); acc["max"] = arr.max(0).tolist()
        accessors.append(acc)
        return len(accessors) - 1

    for i, m in enumerate(meshes):
        p = add(m["pos"], 34962, 5126, "VEC3", True)
        c = add(m["col"], 34962, 5126, "VEC3")
        t = add(m["uv"], 34962, 5126, "VEC2")
        idx = add(m["faces"].reshape(-1), 34963, 5125, "SCALAR")
        gl_meshes.append({"name": m["name"], "primitives": [{"attributes": {"POSITION": p, "COLOR_0": c,
                          "TEXCOORD_0": t}, "indices": idx, "material": 0}]})
        nodes.append({"name": m["name"], "mesh": i, "extras": {"surface_id": i}})
    while len(blob) % 4:
        blob += b"\0"
    gltf = {"asset": {"version": "2.0", "generator": "Fitwell room3d"},
            "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}], "nodes": nodes, "meshes": gl_meshes,
            "materials": [{"name": "photo", "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1],
                           "metallicFactor": 0, "roughnessFactor": 1}, "doubleSided": True}],
            "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(blob)}]}
    js = json.dumps(gltf, separators=(",", ":")).encode()
    js += b" " * ((4 - len(js) % 4) % 4)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(blob)))
        f.write(struct.pack("<II", len(js), 0x4E4F534A)); f.write(js)
        f.write(struct.pack("<II", len(blob), 0x004E4942)); f.write(bytes(blob))


def update_index(out_root):
    """rooms.json lists every built room for the viewer's Room menu."""
    rooms = sorted({p.parent.name for p in Path(out_root).glob("*/room.glb")})
    (Path(out_root) / "rooms.json").write_text(json.dumps(rooms, indent=2))


def planar_uv(pos, normal=None):
    """Flat texture coordinates in metres on a surface's own plane."""
    centre = pos.mean(0)
    if normal is None:
        normal = np.linalg.svd(pos - centre, full_matrices=False)[2][2]
    normal = np.asarray(normal, np.float32)
    if abs(normal[1]) > 0.8:  # floor / ceiling
        ax_u, ax_v = np.array([1, 0, 0], np.float32), np.array([0, 0, -1], np.float32)
    else:  # wall-like: u along the wall, v straight up
        ax_v = np.array([0, 1, 0], np.float32)
        ax_u = np.cross(ax_v, normal); n = np.linalg.norm(ax_u)
        ax_u = ax_u / n if n > 1e-6 else np.array([1, 0, 0], np.float32)
    return np.stack([(pos - centre) @ ax_u, (pos - centre) @ ax_v], 1).astype(np.float32)


def guided_filter(I, p, r, eps):
    """Edge-aware smoothing (He et al. 2010): the result follows the edges of guide image I."""
    import cv2
    box = lambda x: cv2.boxFilter(x, -1, (2 * r + 1, 2 * r + 1))
    mI, mp = box(I), box(p)
    a = (box(I * p) - mI * mp) / (box(I * I) - mI * mI + eps)
    b = mp - a * mI
    return box(a) * I + box(b)


def save_id_map(img, built, out, image_path=None, max_side=2048):
    """ids.png: which surface owns each pixel, at the photo's full resolution (value = surface id + 1).
    The viewer cuts every surface along this outline, so edges are sharp instead of blocky."""
    import cv2
    full = ImageOps.exif_transpose(Image.open(image_path)) if image_path else img
    sc = min(1.0, max_side / max(full.size))
    W, H = round(full.width * sc), round(full.height * sc)
    best = np.zeros((H, W), np.float32)
    ids = np.zeros((H, W), np.uint8)
    ids_v1 = np.zeros((H, W), np.uint8)   # previous rule (each outline cut at 50 %), kept for comparison
    guide = np.asarray(full.convert("RGB").resize((W, H), Image.LANCZOS), np.float32) / 255
    r = max(5, round(W / 200))  # how far an outline may move to reach a real edge
    for k, (s_, _) in enumerate(built[:254]):
        up = cv2.resize(s_["mask"].astype(np.float32), (W, H), interpolation=cv2.INTER_LINEAR)
        up = cv2.GaussianBlur(up, (0, 0), r / 2)  # soft band around the rough outline…
        # …that the guided filter snaps onto the real edges in the photo (per colour channel, averaged)
        up = np.mean([guided_filter(guide[..., c], up, r, 1e-4) for c in range(3)], 0)
        ids_v1[(up > 0.5) & (up >= best)] = k + 1
        # new rule: each pixel goes to the surface most likely there (surfaces compared with each other),
        # so where two outlines meet there is no strip that belongs to nobody
        take = (up > 0.02) & (up > best)
        ids[take] = k + 1
        best[take] = up[take]
    # default = each outline cut at 50 % (slightly over-covers: trim with the touch-up brush);
    # ids_v2.png = "most likely surface" rule (slightly under-covers), viewer: ?outline=v2
    Image.fromarray(ids_v1, "L").save(out / "ids.png")
    Image.fromarray(ids, "L").save(out / "ids_v2.png")


def save_crops(img, built, out, image_path=None, per_surface=3):
    """Up to 3 sharp square cut-outs from inside each surface, taken from the FULL-resolution photo,
    for Fitwell's material search (room3d/fitwell_match.py)."""
    import cv2
    d = out / "crops"
    d.mkdir(exist_ok=True)
    for f in d.glob("*.jpg"):
        f.unlink()
    full = ImageOps.exif_transpose(Image.open(image_path)).convert("RGB") if image_path else img
    k_ = full.width / img.width
    for k, (s_, _) in enumerate(built):
        m = s_["mask"].astype(np.uint8)
        for j in range(per_surface):
            dist = cv2.distanceTransform(np.pad(m, 1), cv2.DIST_L2, 5)[1:-1, 1:-1]
            r = float(dist.max())
            if r < 6:  # too thin to show its material
                break
            cy, cx = np.unravel_index(int(dist.argmax()), dist.shape)
            half = r * 0.7  # square fully inside the surface
            box = [int((cx - half) * k_), int((cy - half) * k_), int((cx + half) * k_), int((cy + half) * k_)]
            full.crop(box).resize((224, 224), Image.LANCZOS).save(d / (f"{k}.jpg" if j == 0 else f"{k}_{j}.jpg"), quality=92)
            cv2.circle(m, (int(cx), int(cy)), int(r * 1.2), 0, -1)  # next cut-out elsewhere on the surface


# ------------------------------------------------------------------ main ---
def build(image_path, out_root, size=512, fov=None, step=2, min_area=0.8, edge_ratio=1.25,
          geometry="moge", moge_model=MOGE_DEFAULT, depth_model="depth-anything/Depth-Anything-V2-Metric-Indoor-Small-hf",
          surfaces_mode="sam3", sam3_threshold=0.4, extend=0.0, grazing=78.0, labels=None, depth=None, test_names=None):
    import cv2
    img = ImageOps.exif_transpose(Image.open(image_path)).convert("RGB")
    s = size / max(img.size)
    img = img.resize((round(img.width * s) // 2 * 2, round(img.height * s) // 2 * 2), Image.LANCZOS)
    name = Path(image_path).stem + ("_mobilesam" if surfaces_mode == "mobilesam" else "")
    out = Path(out_root) / name
    out.mkdir(parents=True, exist_ok=True)
    img.save(out / "photo.jpg", quality=92)
    device = pick_device() if (depth is None or labels is None) else "cpu"
    print(f"Device: {device}")
    used = {}

    # 1 · geometry
    if depth is None:
        if geometry == "moge":
            if moge_model == MOGE_DEFAULT and device != "cuda":
                moge_model = MOGE_LAPTOP  # the big model needs lots of memory without an NVIDIA GPU
            try:
                print(f"1/5 Geometry (MoGe-2 · {moge_model.split('/')[-1]})…")
                depth, est_fov, _ = moge_geometry(img, moge_model, device)
                used["geometry"] = moge_model
                if fov is None:
                    fov = est_fov
                print(f"   camera field of view ≈ {est_fov:.0f}°")
            except ImportError:
                print("   MoGe is not installed -> using Depth Anything. Install it with:\n"
                      "   pip install git+https://github.com/microsoft/MoGe.git")
                geometry = "depth-anything"
            except Exception as e:  # out of memory, interrupted download…
                print(f"   MoGe-2 failed ({type(e).__name__}: {str(e)[:200]})\n"
                      "   -> using Depth Anything instead. Try --moge-model Ruicheng/moge-2-vits-normal")
                geometry = "depth-anything"
        if geometry != "moge":
            print("1/5 Geometry (Depth Anything V2)…")
            depth = estimate_depth(img, depth_model, device)
            used["geometry"] = depth_model
    fov = fov or 60.0

    # 2 · materials (always: they name what each surface is made of)
    if labels is None:
        print("2/5 Materials (Apple DMS46)…")
        labels, names, colors = segment_materials(img, device)
    else:
        names = test_names or [f"Material {i}" for i in range(int(labels.max()) + 1)]
        colors = (np.random.default_rng(0).integers(40, 230, (len(names), 3))).astype(np.uint8)
    labels = cv2.medianBlur(labels.astype(np.uint8), 7)  # smoother material borders

    # 3 · surfaces
    surfaces, rest = [], None
    if surfaces_mode == "sam3":
        try:
            print("3/5 Surfaces (SAM 3)…")
            surfaces, rest = sam3_surfaces(img, labels, names, SAM3_PROMPTS, device, min_area, sam3_threshold)
            used["surfaces"] = SAM3_ID
        except Exception as e:  # not installed, not approved on Hugging Face, out of memory…
            print(f"   SAM 3 unavailable ({type(e).__name__}: {str(e)[:160]})\n"
                  "   -> using material regions instead. See README 'SAM 3 access'.")
            surfaces, rest = [], None
    if surfaces_mode == "mobilesam":  # Ugo's segmentation alone, to compare with SAM 3 in the viewer
        print("3/5 Surfaces (MobileSAM only, named by material)…")
        rest = np.ones(labels.shape, bool)
        used["surfaces"] = "MobileSAM (fitwell-v2/mobile_sam.pt)"
    elif not surfaces:
        print("3/5 Surfaces (material regions)…")
        used["surfaces"] = "DMS46 regions"
    if rest is not None and rest.any():
        extra, rest = mobile_sam_fill(img, labels, names, rest, min_area)
        surfaces += extra
        if extra:
            used["gap_fill"] = "MobileSAM (fitwell-v2/mobile_sam.pt)"
    if rest is None or rest.any():
        surfaces += find_surfaces(labels, names, min_area, region=rest)

    # 4 · 3D
    print("4/5 Building 3D…")
    built, depth = build_meshes(img, depth, surfaces, fov, step, edge_ratio, extend, grazing)
    meshes, meta = [], []
    for s_, m in built:
        meshes.append(m)
        meta.append({"id": len(meta), "name": s_["name"], "detected_material": s_["material"],
                     "changeable": bool(s_.get("changeable", True)), "flat": bool(s_["planar"]),
                     "image_area_pct": round(float(s_["mask"].mean() * 100), 1),
                     "size_m": m["size_m"], "normal": [round(v, 3) for v in m["normal"]],
                     "triangles": int(len(m["faces"]))})

    # cushions belong to the sofa / armchair / chair / bed they sit on (so "whole sofa" includes its cushions)
    import cv2 as _cv
    FURN = ("sofa", "armchair", "chair", "bed", "couch")
    for k, (s_, _) in enumerate(built):
        g = s_.get("group", "").lower()
        if "cushion" not in g and "pillow" not in g:
            continue
        a = s_["mask"].sum() or 1
        best, bk = 0.0, None
        for j, (t_, _) in enumerate(built):
            if j == k or not any(f in t_.get("group", "").lower() for f in FURN):
                continue
            near = _cv.dilate(t_["mask"].astype(np.uint8), np.ones((21, 21), np.uint8)).astype(bool)
            ov = (s_["mask"] & near).sum() / a
            if ov > best:
                best, bk = ov, j
        if bk is not None and best > 0.3:
            meta[k]["part_of"] = bk

    # 5 · files
    print("5/5 Writing files…")
    write_glb(out / "room.glb", meshes)
    save_crops(img, built, out, image_path)  # for room3d/fitwell_match.py
    save_id_map(img, built, out, image_path)  # sharp outlines for the viewer
    np.save(out / "depth.npy", depth.astype(np.float16))
    dv = (depth - depth.min()) / (np.ptp(depth) + 1e-6)
    Image.fromarray((255 - dv * 255).astype(np.uint8)).save(out / "depth.png")
    Image.blend(img, Image.fromarray(colors[labels]), 0.45).save(out / "materials.jpg", quality=90)
    seg = np.zeros((img.height, img.width, 3), np.uint8)
    rng = np.random.default_rng(3)
    for s_, _ in built:
        seg[s_["mask"]] = rng.integers(60, 240, 3)
    Image.blend(img, Image.fromarray(seg), 0.5).save(out / "surfaces.jpg", quality=90)
    info = {"kind": "photo", "image": "photo.jpg", "ids": "ids.png", "fov_deg": round(float(fov), 2), "aspect": round(img.width / img.height, 4),
            "models": used, "median_depth_m": round(float(np.median(depth)), 2), "surfaces": meta}
    world = out / "world" / "world.json"
    if world.exists():
        info["world"] = json.loads(world.read_text())
    (out / "surfaces.json").write_text(json.dumps(info, indent=2))
    index = Path(out_root) / "rooms.json"
    rooms = sorted({p.parent.name for p in Path(out_root).glob("*/room.glb")})
    index.write_text(json.dumps(rooms, indent=2))
    print(f"Done: {len(meta)} surfaces, {sum(m['triangles'] for m in meta):,} triangles -> {out}")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image")
    ap.add_argument("--out", default=str(HERE / "outputs"))
    ap.add_argument("--size", type=int, default=896, help="working resolution (longest side)")
    ap.add_argument("--geometry", choices=["moge", "depth-anything"], default="moge")
    ap.add_argument("--moge-model", default=MOGE_DEFAULT,
                    help="default: vitl (best) on an NVIDIA GPU, vits (light) on a CPU; or Ruicheng/moge-2-vitb-normal")
    ap.add_argument("--surfaces", choices=["sam3", "mobilesam", "materials"], default="sam3",
                    help="sam3 = outlines from words (needs Hugging Face access); mobilesam = Ugo's MobileSAM only, saved as <photo>_mobilesam to compare; materials = DMS46 regions")
    ap.add_argument("--sam3-threshold", type=float, default=0.4, help="lower finds more, higher is stricter")
    ap.add_argument("--fov", type=float, default=None, help="override the camera field of view (degrees)")
    ap.add_argument("--step", type=int, default=2, help="mesh detail: 1 = every pixel, 4 = lighter")
    ap.add_argument("--min-area", type=float, default=0.8, help="smallest surface, %% of the photo")
    ap.add_argument("--edge", type=float, default=4.0, help="cut furniture meshes where depth jumps more than this ratio")
    ap.add_argument("--extend", type=float, default=0, help="continue walls/floor behind furniture (%% of photo, e.g. 25); off by default because the photo view never shows it")
    ap.add_argument("--grazing", type=float, default=0, help="remove furniture triangles seen more edge-on than this angle (lower = cleaner, more holes; 0 = off)")
    ap.add_argument("--depth-model", default="depth-anything/Depth-Anything-V2-Metric-Indoor-Small-hf")
    a = ap.parse_args()
    build(a.image, a.out, a.size, a.fov, a.step, a.min_area, a.edge, a.geometry, a.moge_model, a.depth_model,
          a.surfaces, a.sam3_threshold, a.extend, a.grazing)
