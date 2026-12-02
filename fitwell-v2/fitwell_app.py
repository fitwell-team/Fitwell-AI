"""FITWELL Material Finder v2
Click-to-segment -> material label -> vendor catalogue -> PBR maps for 3D.
Run locally:  python fitwell_app.py      Render: see render.yaml
"""
import base64, io, json, math, os, threading, urllib.error, urllib.request, uuid
from collections import OrderedDict, Counter
from pathlib import Path

import numpy as np, pandas as pd
from PIL import Image
from flask import Flask, jsonify, request, send_from_directory
from scipy import ndimage as ndi
from skimage.color import rgb2lab
from skimage.segmentation import slic

ROOT = Path(__file__).parent
DATA = ROOT / "data"
app = Flask(__name__, static_folder="static")
PROJECT_LATLON = (41.3995, 2.2000)   # distance-to-site; change to your project site
MAX_SIDE = 1024
CACHE = OrderedDict()                # image_id -> session dict (LRU, 8 items)

# ---- optional hooks: adapt these two to YOUR existing files ----------------
try:   # Apple DMS: must return (HxW int class map, list of class names)
    from apple_dms import predict_dms          # TODO: match your function name
except Exception:
    predict_dms = None
try:   # your trained classifier from fitwell_training.ipynb
    from fitwell_model import predict_patch
    print("Using trained model: models/fitwell_materials.pt")
except Exception as e:
    print("Trained model not used, falling back to CLIP zero-shot:", e)
    predict_patch = None

# ---- one taxonomy for DMS / MINC / OpenSurfaces / DTD / catalogue ----------
TAXONOMY = {
    "wood": ["wood", "timber", "plywood", "bamboo", "parquet"],
    "brick": ["brick"],
    "concrete": ["concrete", "cement", "asphalt"],
    "stone": ["stone", "granite", "marble", "rock", "slate", "sandstone"],
    "metal": ["metal", "steel", "aluminium", "aluminum", "iron", "copper", "brass"],
    "glass": ["glass", "mirror", "window"],
    "ceramic": ["tile", "ceramic", "porcelain"],
    "plaster": ["plaster", "paint", "wall", "stucco", "gypsum", "painted"],
    "fabric": ["fabric", "carpet", "cloth", "textile", "wool", "leather"],
    "plastic": ["plastic", "rubber", "vinyl", "laminate"],
    "insulation": ["insulation", "foam", "cork"],
}
def unify(raw):
    r = str(raw).lower()
    for cat, keys in TAXONOMY.items():
        if any(k in r for k in keys):
            return cat
    return "other"

# ---- catalogue --------------------------------------------------------------
# data/materials.csv columns (rename in COLS if yours differ):
COLS = dict(name="name", category="category", vendor="vendor", vendor_url="vendor_url",
            price="price_eur_m2", gwp="gwp_kgco2e_m2", country="country", city="city",
            lat="lat", lon="lon", image="image", lead="lead_time_days", specs="specs")

def haversine(lat, lon):
    if pd.isna(lat) or pd.isna(lon): return None
    p1, p2 = math.radians(PROJECT_LATLON[0]), math.radians(lat)
    dl = math.radians(lon - PROJECT_LATLON[1]); dp = p2 - p1
    a = math.sin(dp/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return round(6371*2*math.asin(math.sqrt(a)))

def load_catalog():
    fx, fc = DATA / "materials.xlsx", DATA / "materials.csv"
    if fx.exists() or fc.exists():
        df = (pd.read_excel(fx, sheet_name="materials") if fx.exists() else pd.read_csv(fc))
        df = df.rename(columns={v: k for k, v in COLS.items()})
        if "name" in df:   # drop empty rows and the template's EXAMPLE rows
            df = df[df["name"].notna() & ~df["name"].astype(str).str.upper().str.startswith("EXAMPLE")].reset_index(drop=True)
    else:  # demo rows so the app boots before your data is wired in
        df = pd.DataFrame([
            dict(name="Oak parquet", category="wood", vendor="Demo Timber", price=62, gwp=-9.1, city="Girona", country="ES", lat=41.98, lon=2.82),
            dict(name="Facing brick", category="brick", vendor="Demo Ceramics", price=48, gwp=14.0, city="Valencia", country="ES", lat=39.47, lon=-0.38),
            dict(name="Board-marked concrete", category="concrete", vendor="Demo Cement", price=55, gwp=38.0, city="Lyon", country="FR", lat=45.76, lon=4.84)])
    fg = DATA / "generic_materials.xlsx"
    if fg.exists():
        g = pd.read_excel(fg, sheet_name="materials").rename(columns={v: k for k, v in COLS.items()})
        df = pd.concat([df, g], ignore_index=True)
    f0 = DATA / "cc0_materials.xlsx"          # CC0 reference textures (ambientCG)
    if f0.exists():
        g0 = pd.read_excel(f0, sheet_name="materials").rename(columns={v: k for k, v in COLS.items()})
        df = pd.concat([df, g0[g0["name"].notna()]], ignore_index=True)
    for c in COLS:
        if c not in df: df[c] = None
    df["id"] = range(len(df))
    df["category"] = [unify(c) if isinstance(c, str) and c.strip() else unify(n) for c, n in zip(df.category, df.name)]
    df["distance_km"] = [haversine(a, b) for a, b in zip(df.lat, df.lon)]
    return df

CAT = load_catalog()

def clean(df):
    return df.astype(object).where(df.notna(), None).to_dict("records")

# ---- cheap texture/colour descriptor (works with zero training) --------------
def feat(img):
    im = img.convert("RGB").resize((96, 96))
    hsv = np.asarray(im.convert("HSV"), dtype=np.float32)
    h = np.histogramdd(hsv.reshape(-1, 3), bins=(8, 4, 4), range=((0, 256),)*3)[0].ravel()
    g = np.asarray(im.convert("L"), dtype=np.float32)
    gy, gx = np.gradient(g); mag = np.hypot(gx, gy)
    t = np.histogram(mag, bins=12, range=(0, 60))[0]
    ang = np.histogram(np.arctan2(gy, gx), bins=8, weights=mag, range=(-math.pi, math.pi))[0]
    v = np.concatenate([h/h.sum(), t/t.sum(), ang/(ang.sum()+1e-6)])
    return v / (np.linalg.norm(v) + 1e-9)

def build_index():
    f = DATA / "feats.npy"
    srcs = [p for p in (DATA / "materials.xlsx", DATA / "materials.csv", DATA / "generic_materials.xlsx", DATA / "cc0_materials.xlsx") if p.exists()]
    fresh = f.exists() and (os.environ.get("RENDER") or all(f.stat().st_mtime >= p.stat().st_mtime for p in srcs))
    if fresh:
        arr = np.load(f)
        if len(arr) == len(CAT): return arr
    zero = np.zeros(8*4*4 + 12 + 8, dtype=np.float32); out = []
    for p in CAT.image:
        if not (isinstance(p, str) and (DATA / p).is_file()): out.append(zero); continue
        try: out.append(feat(Image.open(DATA / p)))
        except Exception: out.append(zero)
    arr = np.stack(out); np.save(f, arr); return arr

FEATS = build_index()

def similar(img, category=None, k=8):
    sims = FEATS @ feat(img)
    ids = np.argsort(-sims)
    if category and category != "other":
        ids = [i for i in ids if CAT.category.iloc[i] == category]   # none in catalogue -> empty, not unrelated items
    rows = []
    for i in list(ids)[:k]:
        r = clean(CAT.iloc[[i]])[0]; r["similarity"] = round(float(sims[i]), 3); rows.append(r)
    return rows

# ---- zero-shot material recognition (CLIP): no training or catalogue needed ----
PROMPTS = {
    "wood": "natural wood", "brick": "red brick", "concrete": "grey concrete",
    "stone": "stone or marble", "metal": "brushed metal", "glass": "glass",
    "ceramic": "glazed ceramic tile", "plaster": "painted plaster wall",
    "fabric": "woven fabric textile or upholstery", "plastic": "plastic",
    "insulation": "foam insulation", "leather": "leather",
}
STATUS = {"sam": "not loaded yet", "clip": "not loaded yet", "api": "ready (Gemini free tier)" if (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")) else "ready (Claude)" if os.environ.get("ANTHROPIC_API_KEY") else "no key", "catalogue_rows": len(CAT)}
_lock = threading.Lock()
_clip = None; CLIP_ERR = None
def load_clip():
    global _clip, CLIP_ERR
    with _lock:
        if _clip is None:
            STATUS["clip"] = "loading"
            try:
                import torch
                from transformers import CLIPModel, CLIPProcessor
                name = "openai/clip-vit-base-patch32"       # ~600 MB, downloads on first use
                _clip = (CLIPModel.from_pretrained(name).eval(), CLIPProcessor.from_pretrained(name), torch)
                STATUS["clip"] = "ready"
            except Exception as e:
                import traceback; traceback.print_exc()
                _clip = False; CLIP_ERR = f"{type(e).__name__}: {e}"[:300]
                STATUS["clip"] = "failed: " + CLIP_ERR; print("CLIP failed:", CLIP_ERR)
    return _clip or None

def clip_classify(img):
    """PIL image -> (material, confidence) or None if CLIP could not be loaded."""
    c = load_clip()
    if c is None: return None
    try:
        model, proc, torch = c
        texts = [f"a close-up photo of {d}" for d in PROMPTS.values()]
        inp = proc(text=texts, images=img, return_tensors="pt", padding=True)
        with torch.no_grad():
            p = model(**inp).logits_per_image.softmax(1)[0]
        i = int(p.argmax()); return list(PROMPTS)[i], float(p[i])
    except Exception as e:
        import traceback; traceback.print_exc()
        global CLIP_ERR
        CLIP_ERR = f"{type(e).__name__}: {e}"[:300]; STATUS["clip"] = "failed: " + CLIP_ERR; return None

# ---- recognition via Google Gemini (free tier: key from aistudio.google.com, no card needed) ----
GEMINI_ERR = None; _gem_model = None
def _gemini_model(key):
    """Pick a current Gemini 'flash' model from the live model list (names change over time)."""
    global _gem_model
    if os.environ.get("GEMINI_MODEL"): return os.environ["GEMINI_MODEL"]
    if _gem_model: return _gem_model
    req = urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models?pageSize=200",
                                 headers={"x-goog-api-key": key})
    with urllib.request.urlopen(req, timeout=20) as r: models = json.load(r).get("models", [])
    bad = ("image", "tts", "live", "audio", "embedding", "robotics", "computer", "learnlm")
    ok = [m["name"].split("/")[-1] for m in models
          if "generateContent" in m.get("supportedGenerationMethods", []) and "flash" in m["name"]
          and not any(b in m["name"] for b in bad)]
    stable = [n for n in ok if "preview" not in n and "exp" not in n] or ok
    full = [n for n in stable if "lite" not in n] or stable
    if not full: raise RuntimeError("no Gemini flash model available for this key")
    _gem_model = max(full); return _gem_model

def gemini_classify(img):
    """PIL image -> (material, confidence), or None if no key / the call failed."""
    global GEMINI_ERR
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not key: return None
    try:
        im = img.convert("RGB").copy(); im.thumbnail((512, 512))
        b = io.BytesIO(); im.save(b, "JPEG", quality=85)
        prompt = (f"This is a close-up crop of one surface from a photo. Which building or interior material is it? "
                  f"Choose exactly one of: {', '.join(PROMPTS)}, other. "
                  'Reply with JSON only: {"material": "...", "confidence": 0.0-1.0}')
        body = {"contents": [{"parts": [{"text": prompt},
                                        {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(b.getvalue()).decode()}}]}],
                "generationConfig": {"temperature": 0, "maxOutputTokens": 512}}
        req = urllib.request.Request(
            f"https://generativelanguage.googleapis.com/v1beta/models/{_gemini_model(key)}:generateContent",
            data=json.dumps(body).encode(), headers={"x-goog-api-key": key, "content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r: out = json.load(r)
        t = out["candidates"][0]["content"]["parts"][0]["text"]
        j = json.loads(t[t.index("{"): t.rindex("}") + 1])
        mat = str(j["material"]).lower().strip()
        STATUS["api"] = "ready (Gemini free tier)"; GEMINI_ERR = None
        return (mat if mat in PROMPTS else "other"), float(j.get("confidence", .7))
    except urllib.error.HTTPError as e:
        why = {429: "free-tier limit reached - wait a minute and click again", 400: "key rejected (check it was copied fully)",
               403: "key not allowed (create a new key at aistudio.google.com)"}.get(e.code, f"HTTP {e.code}")
        GEMINI_ERR = f"Gemini: {why}"; STATUS["api"] = "failed"; print(GEMINI_ERR); return None
    except Exception as e:
        GEMINI_ERR = f"Gemini call failed: {type(e).__name__}: {e}"[:300]; STATUS["api"] = "failed"; print(GEMINI_ERR); return None

# ---- recognition via the Claude API (needs only ANTHROPIC_API_KEY; no local model) ----
API_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-haiku-5-5")
API_ERR = None
def api_classify(img):
    """PIL image -> (material, confidence), or None if no key / the call failed."""
    global API_ERR
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key: return None
    try:
        im = img.convert("RGB").copy(); im.thumbnail((512, 512))
        b = io.BytesIO(); im.save(b, "JPEG", quality=85)
        mats = ", ".join(PROMPTS)
        body = {"model": API_MODEL, "max_tokens": 100, "messages": [{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                         "data": base64.b64encode(b.getvalue()).decode()}},
            {"type": "text", "text": f"This is a close-up crop of one surface from a photo. Which building or interior "
                                     f"material is it? Choose exactly one of: {mats}, other. "
                                     'Reply with JSON only: {"material": "...", "confidence": 0.0-1.0}'}]}]}
        req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=json.dumps(body).encode(),
                                     headers={"x-api-key": key, "anthropic-version": "2023-06-01",
                                              "content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r: out = json.load(r)
        t = out["content"][0]["text"]; j = json.loads(t[t.index("{"): t.rindex("}") + 1])
        mat = str(j["material"]).lower().strip()
        STATUS["api"] = "ready (Claude)"; API_ERR = None
        return (mat if mat in PROMPTS else "other"), float(j.get("confidence", .7))
    except Exception as e:
        API_ERR = f"Claude API call failed: {type(e).__name__}: {e}"[:300]; STATUS["api"] = "failed"; print(API_ERR); return None

# ---- segmentation -----------------------------------------------------------
def segment(img):
    if predict_dms:
        try:
            lab, names = predict_dms(img)
            return np.asarray(lab).astype(np.int32), names, "dms"
        except Exception as e:
            print("DMS failed, using superpixels:", e)
    arr = np.asarray(img)
    return slic(arr, n_segments=250, compactness=12, start_label=0), None, "superpixel"

def png64(arr_rgba):
    b = io.BytesIO(); Image.fromarray(arr_rgba, "RGBA").save(b, "PNG")
    return "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()

def region_mask(s, x, y, tol):
    lab = s["labels"]
    if s["mode"] == "dms":
        m = lab == lab[y, x]
    else:   # magic-wand on superpixels: grow by Lab distance from the clicked superpixel
        seed = s["lab"][lab == lab[y, x]].mean(0)
        smooth = ndi.uniform_filter(s["lab"], size=(5, 5, 1))
        m = np.linalg.norm(smooth - seed, axis=2) < tol
    comp, _ = ndi.label(m)
    return comp == comp[y, x] if comp[y, x] else lab == lab[y, x]

def crop_around(img, m, x, y):
    ys, xs = np.where(m)
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    cx, cy = (x0+x1)//2 if (x1-x0) < 224 else x, (y0+y1)//2 if (y1-y0) < 224 else y
    h = min(112, max(48, max(x1-x0, y1-y0)//2))
    box = (max(cx-h, 0), max(cy-h, 0), min(cx+h, img.width), min(cy+h, img.height))
    crop = np.asarray(img).copy()
    crop[~m] = crop[m].mean(0).astype(np.uint8)       # blank out other materials
    return Image.fromarray(crop).crop(box)

# ---- object masks: MobileSAM (click -> clean object), magic-wand as fallback ----
_sam = None
def load_sam():
    global _sam
    with _lock:
        if _sam is None:
            STATUS["sam"] = "loading"
            try:
                from ultralytics import SAM
                _sam = SAM("mobile_sam.pt")          # ~40 MB, downloads on first use
                STATUS["sam"] = "ready"
            except Exception as e:
                _sam = False; STATUS["sam"] = f"failed: {type(e).__name__}: {e}"[:300]
                print("MobileSAM failed:", STATUS["sam"])
    return _sam or None

def sam_mask(img, x, y):
    """One click -> object mask via MobileSAM. None if unavailable (falls back to magic-wand)."""
    model = load_sam()
    if model is None: return None
    try:
        r = model(np.asarray(img), points=[[int(x), int(y)]], labels=[1], verbose=False)
        m = r[0].masks.data[0].cpu().numpy() > 0.5
        if m.shape != (img.height, img.width):
            m = np.asarray(Image.fromarray(m.astype(np.uint8) * 255).resize(img.size, Image.NEAREST)) > 0
        return m
    except Exception as e:
        print("SAM prediction failed:", repr(e)[:200]); return None

def clean_mask(m, x, y):
    """Fill holes, drop specks, smooth the outline, keep only the clicked object."""
    m = ndi.binary_fill_holes(m)
    m = ndi.binary_opening(m, iterations=2)
    m = ndi.binary_closing(m, iterations=3)
    comp, _ = ndi.label(m)
    if comp[y, x]: m = comp == comp[y, x]
    m = ndi.gaussian_filter(m.astype(np.float32), 2.0) > 0.5
    return m

def get_mask(s, x, y, tol):
    m = sam_mask(s["img"], x, y); engine = "sam"
    if m is None or m.sum() < 50:
        m = region_mask(s, x, y, tol); engine = s["mode"]
    return clean_mask(m, x, y), engine

def inner_crop(img, m):
    """Largest square fully inside the object = pure material texture, no background."""
    dt = ndi.distance_transform_edt(m)
    cy, cx = np.unravel_index(dt.argmax(), dt.shape); r = int(dt.max() / 1.41)
    return img.crop((cx - r, cy - r, cx + r, cy + r)) if r >= 16 else None

# ---- PBR maps from a 2D photo (cheap SVBRDF estimate) -----------------------
def pbr_maps(img, category="other", size=512):
    im = img.convert("RGB").resize((size, size), Image.LANCZOS)
    a = np.asarray(im, dtype=np.float32) / 255
    g = a @ np.array([.299, .587, .114], dtype=np.float32)
    flat = ndi.gaussian_filter(g, size/8)
    albedo = np.clip(a / (flat[..., None] + 1e-3) * flat.mean(), 0, 1)     # de-light
    h = ndi.gaussian_filter(np.clip(g / (flat + 1e-3), 0, 2), 1.0)
    h = (h - h.min()) / (np.ptp(h) + 1e-6)
    gx, gy = ndi.sobel(h, 1), ndi.sobel(h, 0)
    n = np.dstack([-gx * 2.5, -gy * 2.5, np.ones_like(h)])
    n = n / np.linalg.norm(n, axis=2, keepdims=True) * .5 + .5
    sd = np.sqrt(np.maximum(ndi.uniform_filter(h**2, 9) - ndi.uniform_filter(h, 9)**2, 0))
    rough = np.clip(.95 - 3 * sd, .25, 1.0)
    if category == "metal": rough = np.clip(rough * .5, .15, .6)
    if category == "glass": rough = np.full_like(rough, .05)
    f = lambda x: "data:image/png;base64," + base64.b64encode(
        (lambda b: (Image.fromarray((x*255).astype(np.uint8)).save(b, "PNG"), b.getvalue())[1])(io.BytesIO())).decode()
    return dict(albedo=f(albedo), normal=f(n), roughness=f(rough), height=f(h),
                metalness=1.0 if category == "metal" else 0.0, opacity=0.25 if category == "glass" else 1.0)

# ---- routes -----------------------------------------------------------------
@app.get("/")
def home():
    c = [p for p in (ROOT / "static" / "index.html", ROOT / "index.html") if p.exists()]
    p = max(c, key=lambda q: q.stat().st_mtime)
    return send_from_directory(p.parent, "index.html")

@app.get("/data/<path:p>")
def data_files(p): return send_from_directory(DATA, p)

@app.post("/api/segment")
def api_segment():
    img = Image.open(request.files["file"].stream).convert("RGB")
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    labels, names, mode = segment(img)
    sid = uuid.uuid4().hex[:10]
    CACHE[sid] = dict(img=img, labels=labels, names=names, mode=mode,
                      lab=rgb2lab(np.asarray(img)))
    while len(CACHE) > 8: CACHE.popitem(last=False)
    return jsonify(image_id=sid, width=img.width, height=img.height, mode=mode)

@app.post("/api/pick")
def api_pick():
    j = request.get_json(); s = CACHE.get(j["image_id"])
    if not s: return jsonify(error="session expired, re-upload"), 410
    x = int(np.clip(j["x"], 0, s["img"].width-1)); y = int(np.clip(j["y"], 0, s["img"].height-1))
    m, engine = get_mask(s, x, y, float(j.get("tolerance", 14)))
    crop = inner_crop(s["img"], m)
    if crop is None: crop = crop_around(s["img"], m, x, y)
    how = None
    if s["mode"] == "dms":
        raw = s["names"][s["labels"][y, x]]; conf = 1.0; how = "Apple DMS"
    elif predict_patch:
        raw, conf = predict_patch(crop); how = "trained model"
    else:
        z = gemini_classify(crop)
        if z: how = "Gemini (free tier)"
        else:
            z = api_classify(crop)
            if z: how = "Claude API"
            else:
                z = clip_classify(crop)
                if z: how = "CLIP zero-shot"
        if z: raw, conf = z
        else:   # last resort: vote over catalogue swatches
            top = similar(crop, k=10); votes = Counter()
            for r in top: votes[r["category"]] += max(r["similarity"], 0)
            tot = sum(votes.values())
            if tot > 0.05 and len(CAT) >= 20:   # voting over a few demo rows is meaningless
                raw, w = votes.most_common(1)[0]; conf = round(w / tot, 2); how = "swatch similarity (weak)"
            else:
                raw, conf, how = "unknown", 0.0, "no classifier available"
    cat = unify(raw)
    ov = np.zeros((*m.shape, 4), np.uint8); ov[~m] = (0, 0, 0, 115)       # dim everything else
    edge = ndi.binary_dilation(m, iterations=2) & ~ndi.binary_erosion(m, iterations=1)
    ov[edge] = (255, 255, 255, 255)                                         # crisp outline
    return jsonify(engine=engine, classifier=how, label=raw, category=cat, confidence=round(float(conf), 2),
                   area_pct=round(100*m.mean(), 1), mask=png64(ov),
                   matches=[] if raw == "unknown" else similar(crop, cat), pbr=pbr_maps(crop, cat),
                   note=((GEMINI_ERR or API_ERR or CLIP_ERR or "") + (" | Tip: set GEMINI_API_KEY (free key from aistudio.google.com) to enable recognition" if not (os.environ.get("GEMINI_API_KEY") or os.environ.get("ANTHROPIC_API_KEY")) else "")) if how in ("no classifier available", "swatch similarity (weak)") else None)

@app.get("/api/materials")
def api_materials():
    df = CAT
    if not request.args.get("show_generic"):   # hide OEKOBAUDAT generic-dataset rows from the browse list
        df = df[~df.vendor.fillna("").astype(str).str.lower().str.contains("generic dataset")]
    q, cat = request.args.get("q", "").lower(), request.args.get("category")
    if q: df = df[df.name.fillna("").str.lower().str.contains(q) | df.vendor.fillna("").str.lower().str.contains(q)]
    if cat: df = df[df.category == cat]
    if request.args.get("max_price"): df = df[pd.to_numeric(df.price, errors="coerce") <= float(request.args["max_price"])]
    if request.args.get("max_gwp"): df = df[pd.to_numeric(df.gwp, errors="coerce") <= float(request.args["max_gwp"])]
    return jsonify(total=len(df), items=clean(df.head(2000)), categories=sorted(CAT.category.unique()))

BASE_RGB = {"wood": (150, 105, 65), "brick": (160, 80, 60), "concrete": (140, 140, 138), "stone": (190, 188, 182),
            "metal": (150, 155, 160), "glass": (170, 200, 210), "ceramic": (225, 225, 220), "plaster": (232, 228, 220),
            "fabric": (190, 175, 150), "plastic": (200, 200, 205), "insulation": (225, 200, 110), "other": (160, 160, 160)}
def placeholder_swatch(category, size=256):
    rng = np.random.default_rng(sum(map(ord, str(category))))
    n = ndi.gaussian_filter(rng.standard_normal((size, size)), 2.5); n /= (np.abs(n).max() + 1e-6)
    base = np.array(BASE_RGB.get(category, BASE_RGB["other"]), dtype=np.float32)
    return Image.fromarray(np.clip(base + n[..., None] * 28, 0, 255).astype(np.uint8))

@app.post("/api/pbr/<int:mid>")
def api_pbr(mid):
    r = CAT.iloc[mid]
    p = DATA / r.image if isinstance(r.image, str) and r.image.strip() else None
    real = bool(p and p.is_file())
    out = pbr_maps(Image.open(p) if real else placeholder_swatch(r.category), r.category)
    out["placeholder"] = not real
    return jsonify(out)

@app.get("/api/status")
def api_status(): return jsonify(STATUS)

def warmup():
    """Load both models in the background at startup and print a clear report."""
    def run():
        print("\nLoading MobileSAM + CLIP (first run downloads ~650 MB, please wait)...")
        load_sam()
        if os.environ.get("GEMINI_API_KEY") or os.environ.get("ANTHROPIC_API_KEY"): STATUS["clip"] = "skipped (using cloud AI)"
        else: clip_classify(Image.new("RGB", (64, 64), (128, 128, 128)))
        print("\n===== SETUP STATUS =====")
        for k, v in STATUS.items(): print(f"  {k:<15} {v}")
        print("========================\n")
    threading.Thread(target=run, daemon=True).start()

if __name__ == "__main__":
    warmup()
    app.run(debug=True, use_reloader=False, port=int(os.environ.get("PORT", 5000)))
