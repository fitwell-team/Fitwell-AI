"""Fitwell v9: one learned similarity for material type + texture + colour.

Shared by the training notebook (training/similarity/) and the model server (pipeline.py), so both
compute exactly the same features.

  DINOv2-small features (768: CLS + mean patch)  ┐
                                                  ├─> SimHead MLP -> 256-d embedding (L2-normalised)
  colour features (20: CIELAB mean, spread, hist) ┘                 └─> type classifier (17 types)

Training targets (see training/similarity/README.md):
  same material, different photo            -> similarity 1
  same type, close colour                    -> partly similar (more the closer the colour)
  same colour, different type                -> not similar (mined on purpose as hard negatives)
"""
import io, math, re
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageEnhance

TYPES = ["Ceramic", "Concrete", "Fabric", "Ground", "Leather", "Marble", "Metal", "Misc", "Plaster",
         "Plastic", "Stone", "Terracotta", "Wood",
         "Terrazzo", "Zellige", "Microcement", "Wall panel"]          # the last 4 are new in v9
NEW_TYPES = TYPES[13:]
T2I = {t: i for i, t in enumerate(TYPES)}

# ------------------------------------------------------------------ labels from names
# A name or description that clearly says one of the new types moves the material to it.
_KW = [("Terrazzo", r"terrazz"), ("Zellige", r"zellige|zelij|handmade glazed|moroccan tile"),
       ("Microcement", r"micro.?cement|microtopping|micro.?concrete|polished plaster floor|seamless (?:floor|cement)"),
       ("Wall panel", r"flut|wainscot|boiserie|slat(?:ted)? (?:wall|panel)|wall panel|panelling|paneling|cladding|siding|acoustic panel|reeded")]


def relabel(name, old_type="", text=""):
    s = f"{name} {text}".lower()
    for t, rx in _KW:
        if re.search(rx, s): return t
    return old_type if old_type in T2I else None


# ------------------------------------------------------------------ colour features
def _srgb_to_lab(a):
    a = a / 255.0
    a = np.where(a > 0.04045, ((a + 0.055) / 1.055) ** 2.4, a / 12.92)
    M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = a @ M.T / np.array([0.9505, 1.0, 1.089])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def lab_mean(img):
    """CIELAB mean of the middle of a 224 crop (same area pipeline v8 uses)."""
    a = np.asarray(img.convert("RGB").resize((224, 224)), dtype=np.float32)[56:168, 56:168]
    return _srgb_to_lab(a).reshape(-1, 3).mean(0)


COLOUR_DIM = 20


def colour_feats(img):
    """20 numbers: Lab mean (3), Lab spread (3), lightness histogram (6), a/b histogram (8)."""
    a = np.asarray(img.convert("RGB").resize((64, 64)), dtype=np.float32)
    lab = _srgb_to_lab(a).reshape(-1, 3)
    m, s = lab.mean(0), lab.std(0)
    hl = np.histogram(lab[:, 0], bins=6, range=(0, 100))[0] / len(lab)
    ha = np.histogram(lab[:, 1], bins=4, range=(-40, 40))[0] / len(lab)
    hb = np.histogram(lab[:, 2], bins=4, range=(-40, 60))[0] / len(lab)
    return np.concatenate([m / np.array([50, 30, 30]), s / 20, hl * 2, ha * 2, hb * 2]).astype(np.float32)


# ------------------------------------------------------------------ "a different photo of the same material"
def _rand_crop(img, rng, smin=0.25, smax=1.0):
    w, h = img.size; s = rng.uniform(smin, smax) * min(w, h); s = max(32, int(s))
    x0, y0 = rng.integers(0, w - s + 1), rng.integers(0, h - s + 1)
    return img.crop((x0, y0, x0 + s, y0 + s))


def _perspective(img, rng, k=0.18):
    w, h = img.size; d = lambda: rng.uniform(0, k)
    # a surface seen at an angle (floor or wall in a room photo)
    quad = (d() * w, d() * h, d() * w, h - d() * h, w - d() * w, h - d() * h, w - d() * w, d() * h)
    return img.transform((w, h), Image.QUAD, quad, Image.BICUBIC)


def _light(arr, rng):
    h, w = arr.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w] / max(h, w)
    ang = rng.uniform(0, 2 * np.pi); g = np.cos(ang) * xx + np.sin(ang) * yy
    g = 1 + rng.uniform(-0.25, 0.25) * (g - g.mean())                   # light falling across the surface
    if rng.random() < 0.3:                                             # a soft highlight (window, glaze)
        cx, cy, r = rng.uniform(0, 1), rng.uniform(0, 1), rng.uniform(0.15, 0.5)
        g = g + rng.uniform(0.1, 0.35) * np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * r * r))
    return arr * g[..., None]


def view(img, rng, size=224, strength=1.0):
    """One random 'photo' of a material: crop and scale, rotation, angle, light, white balance, blur, JPEG.
    Colour changes stay small on purpose: colour is part of what makes two materials the same."""
    im = img.convert("RGB")
    im = _rand_crop(im, rng, 0.2 if strength > 0.5 else 0.5, 1.0)
    if rng.random() < 0.5: im = im.transpose(Image.FLIP_LEFT_RIGHT)
    if rng.random() < 0.5: im = im.rotate(rng.choice([90, 180, 270]) if rng.random() < 0.5 else rng.uniform(-12, 12),
                                          resample=Image.BICUBIC, expand=False)
    im = im.resize((size, size), Image.BICUBIC)
    if rng.random() < 0.5 * strength: im = _perspective(im, rng)
    a = np.asarray(im, dtype=np.float32)
    a = _light(a, rng) if rng.random() < 0.7 * strength else a
    a = a * rng.uniform(0.85, 1.12) * (1 + rng.normal(0, 0.025 * strength, 3))[None, None, :]   # exposure + white balance
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    if rng.random() < 0.3: im = ImageEnhance.Contrast(im).enhance(rng.uniform(0.85, 1.15))
    if rng.random() < 0.3 * strength: im = im.filter(ImageFilter.GaussianBlur(rng.uniform(0.3, 1.4)))
    if rng.random() < 0.5:
        buf = io.BytesIO(); im.save(buf, "JPEG", quality=int(rng.integers(45, 90))); im = Image.open(buf).convert("RGB")
    return im


# ------------------------------------------------------------------ generated examples for the new types
def _noise(rng, n, scale, octaves=4):
    out = np.zeros((n, n))
    for o in range(octaves):
        s = max(2, int(scale * 2 ** o))
        a = Image.fromarray((rng.random((s, s)) * 255).astype(np.uint8)).resize((n, n), Image.BICUBIC)
        out += np.asarray(a) / 255 / 2 ** o
    out -= out.min(); return out / max(out.max(), 1e-6)


def _img(a): return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def _rand_col(rng, light=None, chroma=1.0):
    L = rng.uniform(25, 95) if light is None else light
    a, b = rng.normal(0, 10) * chroma, rng.normal(6, 14) * chroma
    # Lab -> sRGB (rough)
    fy = (L + 16) / 116; fx = fy + a / 500; fz = fy - b / 200
    inv = lambda t: t ** 3 if t ** 3 > 0.008856 else (t - 16 / 116) / 7.787
    X, Y, Z = inv(fx) * 0.9505, inv(fy), inv(fz) * 1.089
    rgb = np.array([[3.2406, -1.5372, -0.4986], [-0.9689, 1.8758, 0.0415], [0.0557, -0.2040, 1.0570]]) @ [X, Y, Z]
    rgb = np.where(rgb > 0.0031308, 1.055 * np.clip(rgb, 0, None) ** (1 / 2.4) - 0.055, 12.92 * rgb)
    return np.clip(rgb * 255, 0, 255)


def gen_terrazzo(rng, n=512):
    base = _rand_col(rng, rng.uniform(55, 95), 0.5)
    a = np.ones((n, n, 3)) * base * (0.95 + 0.06 * _noise(rng, n, 8, 3)[..., None])
    im = _img(a); d = ImageDraw.Draw(im)
    pal = [_rand_col(rng) for _ in range(int(rng.integers(2, 6)))]
    big = rng.random() < 0.3                                          # Venetian / large-chip terrazzo
    for _ in range(int(rng.integers(300, 1600) * (0.3 if big else 1))):
        cx, cy = rng.integers(0, n, 2); r = rng.integers(2, 26 if big else 11)
        c = tuple(int(v) for v in pal[rng.integers(len(pal))] * rng.uniform(0.85, 1.1))
        k = int(rng.integers(4, 8))
        pts = [(cx + r * math.cos(t) * rng.uniform(.5, 1.3), cy + r * math.sin(t) * rng.uniform(.5, 1.3))
               for t in np.linspace(0, 2 * np.pi, k + 1)[:-1] + rng.uniform(0, 1)]
        d.polygon(pts, fill=c)
    return im.filter(ImageFilter.GaussianBlur(rng.uniform(0.3, 0.8)))


ZELLIGE = [(236, 232, 222), (52, 98, 78), (30, 110, 90), (35, 70, 140), (128, 160, 182), (20, 24, 26), (180, 90, 60),
           (210, 160, 160), (150, 170, 140), (230, 210, 160), (60, 140, 160), (110, 40, 40)]


def gen_zellige(rng, n=512):
    base = np.array(ZELLIGE[rng.integers(len(ZELLIGE))], float) * rng.uniform(0.85, 1.1) + rng.normal(0, 8, 3); var = rng.uniform(5, 18); k = int(rng.integers(4, 9)); s = n // k
    a = np.zeros((n, n, 3))
    for i in range(k):
        for j in range(k):
            c = base * (1 + rng.normal(0, var / 100)) + rng.normal(0, var / 4, 3)
            nn_ = _noise(rng, s, 3, 2)[..., None] * 34 - 17
            pool = np.exp(-(((np.mgrid[0:s, 0:s][0] - rng.uniform(0, s)) ** 2 + (np.mgrid[0:s, 0:s][1] - rng.uniform(0, s)) ** 2)
                            / (2 * (s * rng.uniform(.2, .5)) ** 2)))[..., None] * rng.uniform(-25, 25)   # uneven glaze
            a[i * s:(i + 1) * s, j * s:(j + 1) * s] = (c + nn_ + pool)[:s, :s]
    x = np.arange(n); g = int(rng.integers(2, 7)); gl = np.zeros((n, n)); gl[(x % s) < g, :] = 1; gl[:, (x % s) < g] = 1
    grout = np.array([205, 200, 190]) * rng.uniform(0.6, 1.05)
    a = a * (1 - gl[..., None]) + grout * gl[..., None]
    a = np.clip(a, 0, 255) * rng.uniform(0.9, 1.0)
    return _img(a).filter(ImageFilter.GaussianBlur(rng.uniform(0.5, 1.0)))


def gen_microcement(rng, n=512):
    base = _rand_col(rng, rng.uniform(45, 92), 0.35)
    n1, n2 = _noise(rng, n, rng.uniform(2, 5), 6), _noise(rng, n, rng.uniform(25, 60), 2)
    a = base * (0.92 + rng.uniform(0.06, 0.14) * n1[..., None]) + (n2[..., None] * 6 - 3)
    # trowel marks: soft arcs
    im = _img(a); d = ImageDraw.Draw(im, "RGBA")
    for _ in range(int(rng.integers(6, 30))):
        x0, y0 = rng.integers(-n // 2, n, 2); r = rng.integers(n // 6, n)
        v = int(rng.choice([-1, 1]) * rng.integers(3, 9)); col = tuple(int(np.clip(c + v, 0, 255)) for c in base) + (60,)
        d.arc([x0, y0, x0 + r, y0 + r * rng.uniform(.3, .8)], rng.uniform(0, 360), rng.uniform(0, 360), fill=col, width=int(rng.integers(6, 30)))
    return im.filter(ImageFilter.GaussianBlur(rng.uniform(2, 5)))


def gen_wall_panel(rng, n=512, wood=None):
    """Fluted, reeded, slatted or framed (wainscot) panels, painted or wood."""
    kind = rng.choice(["fluted", "slat", "frame", "reeded"])
    if wood is not None and rng.random() < 0.5:
        a = np.asarray(wood.convert("RGB").resize((n, n)), dtype=np.float32)
    else:
        a = np.ones((n, n, 3)) * _rand_col(rng) * (0.97 + 0.05 * _noise(rng, n, 8, 3)[..., None])
    x = np.arange(n)
    if kind in ("fluted", "reeded", "slat"):
        k = int(rng.integers(6, 28)); ph = (x % (n / k)) / (n / k)
        if kind == "fluted": prof = 0.72 + 0.28 * np.sin(np.pi * ph) ** 0.6; prof[(ph < .04) | (ph > .96)] *= .55
        elif kind == "reeded": prof = 0.8 + 0.2 * np.abs(np.cos(np.pi * ph)) ** 0.5
        else: prof = np.where(ph < rng.uniform(.12, .35), rng.uniform(.25, .5), 1.0)   # slats with dark gaps
        a = a * prof[None, :, None]
    else:
        f = np.ones((n, n)); m = int(rng.integers(30, 80)); g = int(rng.integers(6, 14)); cols = int(rng.integers(1, 4))
        for i in range(cols):
            x0, x1, y0, y1 = i * n // cols + m, (i + 1) * n // cols - m, m, n - m
            f[y0:y0 + g, x0:x1] = 1.08; f[y0:y1, x0:x0 + g] = 1.08; f[y1 - g:y1, x0:x1] = .8; f[y0:y1, x1 - g:x1] = .82
        a = a * np.asarray(_img(f * 200).filter(ImageFilter.GaussianBlur(2)), dtype=np.float32)[..., None] / 200
    im = _img(a)
    return im.rotate(90, expand=True) if rng.random() < 0.15 else im


GENERATORS = {"Terrazzo": gen_terrazzo, "Zellige": gen_zellige, "Microcement": gen_microcement, "Wall panel": gen_wall_panel}


# ------------------------------------------------------------------ the learned head (needs torch)
def build_head():
    import torch, torch.nn as nn, torch.nn.functional as Fn

    class SimHead(nn.Module):
        def __init__(s, dino_dim=768, col_dim=COLOUR_DIM, emb=256, n_types=len(TYPES)):
            super().__init__()
            s.col = nn.Sequential(nn.Linear(col_dim, 64), nn.GELU())
            s.mlp = nn.Sequential(nn.Linear(dino_dim + 64, 768), nn.GELU(), nn.Dropout(0.1),
                                  nn.Linear(768, 512), nn.GELU(), nn.Linear(512, emb))
            s.cls = nn.Linear(emb, n_types)

        def forward(s, f, c):
            z = s.mlp(torch.cat([f, s.col(c)], 1))
            return Fn.normalize(z, dim=1), s.cls(z)

    return SimHead
