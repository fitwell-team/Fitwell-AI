"""Fitwell material pipeline: v10 when fitwell_v10_bundle.zip is in the Space, else v9, else v8. CPU or GPU.

v10: type + pattern + texture + colour + look & feel from one model (v10.py, training/v10/). DINOv2-base.

v9: one learned similarity for type + texture + colour (similarity.py, training/similarity/).
    Matches and products are ranked by that one score; the type is a label, not a filter.

board mode : SAM cuts every sample -> DINOv2 + Fitwell head -> group per type -> search + colour -> passport
single mode: one centre crop of a single material photo -> same search
"""
import io, json, base64, zipfile, os, hashlib
import numpy as np, torch, torch.nn as nn, torch.nn.functional as Fn
import torchvision.transforms as T
from PIL import Image
from transformers import AutoModel, pipeline as hf_pipeline
from sklearn.cluster import AgglomerativeClustering
from skimage.color import rgb2lab, lab2rgb
try:
    import similarity as SIM          # v9; the server still runs v8 without it
except Exception as _e:
    SIM = None
try:
    import v10 as V10                 # v10; without it the server runs v9 or v8
except Exception as _e:
    V10 = None

BUNDLE = os.environ.get("FITWELL_BUNDLE") or ("bundle" if os.path.isdir("bundle") else ".")
DEV = os.environ.get("FITWELL_DEVICE") or ("cuda" if torch.cuda.is_available() else "cpu")
W = 0.5                    # 0.5 * Fitwell head + 0.5 * DINOv2
FLAG_BELOW = 0.40          # CLIP material probability under this -> "Check: may include an object"
AGREE_MIN = 0.5           # Fitwell model type agreement under this -> also "Check"
MATERIAL = ["a close-up photo of a material sample", "a flat texture of fabric, wood, stone, tile or metal",
            "a wall or floor surface"]
OBJECT = ["a lamp", "a plant, leaves or flowers", "dried grass or a feather", "a chair, sofa or table",
          "a vase, bowl or cup", "a tap, faucet or sink", "text, a logo or a brand label",
          "a printed card or label with writing", "a person or hand", "a ball of yarn or thread"]


class Head(nn.Module):
    def __init__(s):
        super().__init__()
        s.enc = nn.Sequential(nn.Linear(768, 256), nn.ReLU(), nn.Linear(256, 32))
        s.dec = nn.Sequential(nn.Linear(32, 256), nn.ReLU(), nn.Linear(256, 768))


class Fitwell:
    def __init__(self, points_per_side=16):
        b = np.load(f"{BUNDLE}/fitwell_index.npz", allow_pickle=True)
        self.LIBV = b["LIBV"].astype(np.float32)
        self.LIB_LAB = b["LIB_LAB"]; self.ylib = b["ylib"].astype(str)
        self.TZ = b["TZ"].astype(np.float32); self.TY = b["TY"].astype(str)
        self.mu = b["mu"]; self.sd = b["sd"]
        self.NOWALL = self.TY != "Wallpaper"
        self.passports = json.load(open(f"{BUNDLE}/passports.json"))
        self.head = Head().to(DEV)
        self.head.load_state_dict(torch.load(f"{BUNDLE}/fitwell_head_state.pt", map_location=DEV))
        self.head.eval()
        half = DEV == "cuda"
        self.dino = AutoModel.from_pretrained("facebook/dinov2-small").to(DEV).eval()
        if half: self.dino = self.dino.half()
        dev_id = 0 if DEV == "cuda" else -1
        self.sam = hf_pipeline("mask-generation", model="facebook/sam-vit-base", device=dev_id)
        self.clip = hf_pipeline("zero-shot-image-classification",
                                model="openai/clip-vit-base-patch32", device=dev_id)
        self.pps = points_per_side
        self.norm = T.Compose([T.ToTensor(), T.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])])
        self.half = half
        self._thumbs = {}
        if not os.path.isdir(f"{BUNDLE}/thumbs") and os.path.exists(f"{BUNDLE}/thumbs.zip"):
            zipfile.ZipFile(f"{BUNDLE}/thumbs.zip").extractall(f"{BUNDLE}/thumbs")
        self.v9 = self.v10 = None
        try:
            if SIM: self._load_v9()
        except Exception as e: print("v9 not loaded, using v8:", e)
        try:
            if SIM and V10: self._load_v10()
        except Exception as e: print("v10 not loaded, using", "v9:" if self.v9 else "v8:", e); self.v10 = None

    # ---------- v9: learned similarity ----------
    def _load_v9(self):
        z, d = f"{BUNDLE}/fitwell_v9_bundle.zip", f"{BUNDLE}/v9"
        if not os.path.isdir(d):
            if not os.path.exists(z): return
            zipfile.ZipFile(z).extractall(d)
        ck = torch.load(f"{d}/v9_head.pt", map_location=DEV, weights_only=False)
        head = SIM.build_head()(n_types=len(ck["types"])).to(DEV); head.load_state_dict(ck["state"]); head.eval()
        ix = np.load(f"{d}/v9_index.npz", allow_pickle=True)
        self.v9 = dict(head=head, fmu=ck["fmu"].astype(np.float32), fsd=ck["fsd"].astype(np.float32), types=list(ck["types"]),
                       E=ix["E"].astype(np.float32), TYPE=ix["TYPE"].astype(str), LAB=ix["LAB"], LIB=ix["LIB"].astype(int),
                       extra=json.load(open(f"{d}/passports_extra.json")), dir=d, metrics=ck.get("metrics"))
        self.v9["n_lib"] = int((self.v9["LIB"] >= 0).sum())
        # the supplier products, embedded once, so they can be ranked by the same learned score
        here = os.path.dirname(os.path.abspath(__file__)); pdir = os.path.join(here, "products")
        if not os.path.isdir(pdir) and os.path.exists(f"{pdir}.zip"): zipfile.ZipFile(f"{pdir}.zip").extractall(pdir)
        self.products = []
        if os.path.exists(f"{pdir}/products.json"):
            P = [p for p in json.load(open(f"{pdir}/products.json")) if not p["id"].startswith("sc-")]   # sc-*: scene photos, not swatches
            crops = [self.centre_crop(Image.open(f"{pdir}/{p['id']}.jpg").convert("RGB"), 0.8)[0] for p in P]
            if crops:
                E, _ = self.v9_embed(self.feats(crops), crops)
                self.products = [(p["id"], e) for p, e in zip(P, E)]
        print(f"Fitwell v9 loaded: {len(self.v9['E'])} materials, {len(self.products)} products, types {self.v9['types']}")

    @torch.no_grad()
    def v9_embed(self, F, crops):
        v = self.v9; C = np.stack([SIM.colour_feats(c) for c in crops]).astype(np.float32)
        e, lg = v["head"](torch.tensor((F - v["fmu"]) / v["fsd"], dtype=torch.float32, device=DEV), torch.tensor(C, device=DEV))
        return e.cpu().numpy(), lg.softmax(1).cpu().numpy()

    def v9_item(self, j):
        v = self.v9; lib = int(v["LIB"][j])
        if lib >= 0: return self.thumb(lib), self.passports[lib]
        k = j - v["n_lib"]; key = f"x{k}"
        if key not in self._thumbs:
            self._thumbs[key] = to_b64(Image.open(f"{v['dir']}/thumbs_extra/{k}.jpg").convert("RGB"), 160)
        return self._thumbs[key], v["extra"][k]

    # ---------- v10: type + pattern + texture + colour + look & feel ----------
    def _load_v10(self):
        z, d = f"{BUNDLE}/fitwell_v10_bundle.zip", f"{BUNDLE}/v10"
        if not os.path.isdir(d):
            if not os.path.exists(z): return
            zipfile.ZipFile(z).extractall(d)
        ck = torch.load(f"{d}/v10_head.pt", map_location=DEV, weights_only=False)
        big = AutoModel.from_pretrained(ck["backbone"]).to(DEV).eval()
        if self.half: big = big.half()
        head = V10.build_head10()(dino_dim=len(ck["fmu"])).to(DEV); head.load_state_dict(ck["state"]); head.eval()
        ix = np.load(f"{d}/v10_index.npz", allow_pickle=True)
        self.v10 = dict(head=head, dino=big, fmu=np.asarray(ck["fmu"], np.float32), fsd=np.asarray(ck["fsd"], np.float32),
                        types=list(ck["types"]), patterns=list(ck["patterns"]), textures=list(ck["textures"]), feels=list(ck["feels"]),
                        E=ix["E"].astype(np.float32), TYPE=ix["TYPE"].astype(str), LAB=ix["LAB"], LIB=ix["LIB"].astype(int),
                        PATTERN=ix["PATTERN"].astype(np.float32), TEXTURE=ix["TEXTURE"].astype(np.float32),
                        extra=json.load(open(f"{d}/passports_extra.json")), dir=d, results=ck.get("results"))
        self.v10["n_lib"] = int((self.v10["LIB"] >= 0).sum())
        here = os.path.dirname(os.path.abspath(__file__)); pdir = os.path.join(here, "products")
        if not os.path.isdir(pdir) and os.path.exists(f"{pdir}.zip"): zipfile.ZipFile(f"{pdir}.zip").extractall(pdir)
        self.products10 = []
        if os.path.exists(f"{pdir}/products.json"):
            P = [p for p in json.load(open(f"{pdir}/products.json")) if not p["id"].startswith("sc-")]
            crops = [self.centre_crop(Image.open(f"{pdir}/{p['id']}.jpg").convert("RGB"), 0.8)[0] for p in P]
            if crops:
                out = self.v10_embed(crops)
                self.products10 = [(p["id"], e) for p, e in zip(P, out["emb"])]
                self.products10_lab = {p["id"]: np.asarray(SIM.lab_mean(c), np.float32) for p, c in zip(P, crops)}
                # what each product is: its material kind from the catalogue, and the model's pattern / texture / feel
                self.products10_info = {p["id"]: dict(kind=p.get("kind", ""), pattern=out["pattern"][i], texture=out["texture"][i],
                                                      feel=out["feel"][i]) for i, p in enumerate(P)}
        print(f"Fitwell v10 loaded: {len(self.v10['E'])} materials, {len(self.products10)} products, backbone {ck['backbone']}")

    @torch.no_grad()
    def v10_embed(self, crops):
        v = self.v10
        x = torch.stack([self.norm(c) for c in crops]).to(DEV)
        if self.half: x = x.half()
        h = v["dino"](pixel_values=x).last_hidden_state
        F = torch.cat([h[:, 0], h[:, 1:].mean(1)], 1).float().cpu().numpy()
        C = np.stack([SIM.colour_feats(c) for c in crops]).astype(np.float32)
        o = v["head"](torch.tensor((F - v["fmu"]) / v["fsd"], dtype=torch.float32, device=DEV), torch.tensor(C, device=DEV))
        out = {"emb": o["emb"].cpu().numpy()}
        for k in ("type", "pattern", "texture", "feel"): out[k] = o[k].softmax(1).cpu().numpy()
        return out

    def v10_item(self, j):
        v = self.v10; lib = int(v["LIB"][j])
        if lib >= 0: return self.thumb(lib), self.passports[lib]
        k = j - v["n_lib"]; key = f"y{k}"
        if key not in self._thumbs:
            self._thumbs[key] = to_b64(Image.open(f"{v['dir']}/thumbs_extra/{k}.jpg").convert("RGB"), 160)
        return self._thumbs[key], v["extra"][k]

    # ---------- features ----------
    @torch.no_grad()
    def feats(self, crops):
        x = torch.stack([self.norm(c) for c in crops]).to(DEV)
        if self.half: x = x.half()
        h = self.dino(pixel_values=x).last_hidden_state
        return torch.cat([h[:, 0], h[:, 1:].mean(1)], 1).float().cpu().numpy()

    @torch.no_grad()
    def enc(self, F):
        z = self.head.enc(torch.tensor((F - self.mu) / self.sd, dtype=torch.float32, device=DEV))
        return Fn.normalize(z, dim=1).cpu().numpy()

    @staticmethod
    def raw(F):
        return F / np.linalg.norm(F, axis=1, keepdims=True)

    def hyb(self, F):
        return np.concatenate([np.sqrt(W) * self.enc(F), np.sqrt(1 - W) * self.raw(F)], 1)

    def category(self, F, k=15):
        S = self.enc(F) @ self.TZ.T; S[:, ~self.NOWALL] = -9; out = []
        for row in S:
            vals, cnt = np.unique(self.TY[np.argpartition(-row, k)[:k]], return_counts=True)
            out.append((str(vals[cnt.argmax()]), float(cnt.max() / k)))
        return out

    # ---------- cutting samples ----------
    @staticmethod
    def edge_colour(arr):                       # colour of the board background (its edges)
        b = np.concatenate([arr[:8].reshape(-1, 3), arr[-8:].reshape(-1, 3),
                            arr[:, :8].reshape(-1, 3), arr[:, -8:].reshape(-1, 3)])
        return rgb2lab(np.median(b, 0)[None, None, :] / 255.)[0, 0]

    @staticmethod
    def is_background(crop, bg):                # plain AND the same colour as the board edge
        plain = np.asarray(crop.convert("L"), dtype=np.float32).std() < 10
        lab = rgb2lab(np.asarray(crop) / 255.).reshape(-1, 3).mean(0)
        return plain and np.linalg.norm(lab - bg) < 12

    def swatches(self, img, min_area=0.01, max_area=0.35, max_n=24):
        out = self.sam(img, points_per_batch=64, points_per_crop=self.pps)
        masks = sorted([np.array(m) for m in out["masks"]], key=lambda m: -m.sum())
        A = img.size[0] * img.size[1]; arr = np.array(img); bg = self.edge_colour(arr); kept, crops, boxes = [], [], []
        for m in masks:
            a = m.sum() / A
            if a < min_area or a > max_area: continue
            if any((m & k).sum() > 0.5 * m.sum() for k in kept): continue
            ys, xs = np.nonzero(m); box = None
            for lo, hi in [(20, 80), (30, 70), (38, 62)]:
                y0, y1 = np.percentile(ys, [lo, hi]).astype(int); x0, x1 = np.percentile(xs, [lo, hi]).astype(int)
                if y1 - y0 < 24 or x1 - x0 < 24: break
                if m[y0:y1, x0:x1].mean() >= 0.85: box = (y0, y1, x0, x1); break
            if box is None: continue
            y0, y1, x0, x1 = box
            crop = Image.fromarray(arr[y0:y1, x0:x1]).resize((224, 224))
            kept.append(m)
            if self.is_background(crop, bg): continue
            boxes.append([int(x0), int(y0), int(x1), int(y1)]); crops.append(crop)
            if len(crops) >= max_n: break
        return crops, boxes

    @staticmethod
    def centre_crop(img, frac=0.6):
        w, h = img.size; s = int(min(w, h) * frac)
        x0, y0 = (w - s) // 2, (h - s) // 2
        return img.crop((x0, y0, x0 + s, y0 + s)).resize((224, 224)), [x0, y0, x0 + s, y0 + s]

    def thumb(self, i, size=160):
        if i not in self._thumbs:
            self._thumbs[i] = to_b64(Image.open(f"{BUNDLE}/thumbs/{i}.jpg").convert("RGB"), size)
        return self._thumbs[i]

    # ---------- main ----------
    # ---------- click to select: SAM cuts out the material under one point ----------
    def _sam_point_setup(self):
        if getattr(self, "_sam_proc", None) is None:
            from transformers import SamProcessor
            self._sam_proc = SamProcessor.from_pretrained("facebook/sam-vit-base")
            self._emb_cache = {}                # image hash -> SAM image embedding (clicks on the same photo are fast)
        return self._sam_proc

    @torch.no_grad()
    def point_mask(self, img, x, y):
        """Mask (H x W bool) of the material under the point (x, y given as 0..1 of the image)."""
        proc = self._sam_point_setup(); W, H = img.size
        inputs = proc(img, input_points=[[[float(x) * W, float(y) * H]]], return_tensors="pt")
        key = hashlib.md5(img.tobytes()).hexdigest()
        if key not in self._emb_cache:
            if len(self._emb_cache) > 8: self._emb_cache.clear()
            self._emb_cache[key] = self.sam.model.get_image_embeddings(inputs["pixel_values"].to(DEV))
        out = self.sam.model(image_embeddings=self._emb_cache[key], input_points=inputs["input_points"].to(DEV),
                             multimask_output=True)
        masks = proc.image_processor.post_process_masks(out.pred_masks.cpu(), inputs["original_sizes"],
                                                        inputs["reshaped_input_sizes"])[0][0].numpy()   # 3 x H x W
        scores = out.iou_scores[0, 0].cpu().numpy()
        # SAM gives 3 answers (small part, part, whole object). Prefer the best-scored one that is a
        # real surface: not a speck and not the whole board.
        best, best_s = None, -1
        for m, s in zip(masks, scores):
            a = m.mean()
            s2 = s - (0.3 if a < 0.004 or a > 0.6 else 0)
            if s2 > best_s: best, best_s = m, s2
        # the largest sensible answer (often the whole sample when the best one is a single tile), for the whole view
        ok = [m for m, s in zip(masks, scores) if 0.004 <= m.mean() <= 0.6 and s > 0.6]
        self._point_whole = max(ok, key=lambda m: m.sum()) if ok else best
        return best

    @staticmethod
    def mask_crop(arr, m):
        """The largest clean square-ish crop inside the mask (same rule as the mood-board cut-outs)."""
        ys, xs = np.nonzero(m)
        if len(ys) < 50: return None
        for lo, hi in [(20, 80), (30, 70), (38, 62), (44, 56)]:
            y0, y1 = np.percentile(ys, [lo, hi]).astype(int); x0, x1 = np.percentile(xs, [lo, hi]).astype(int)
            if y1 - y0 < 12 or x1 - x0 < 12: break
            if m[y0:y1, x0:x1].mean() >= 0.85:
                return Image.fromarray(arr[y0:y1, x0:x1]).resize((224, 224)), [int(x0), int(y0), int(x1), int(y1)]
        x0, x1 = np.percentile(xs, [40, 60]).astype(int); y0, y1 = np.percentile(ys, [40, 60]).astype(int)
        x1, y1 = max(x1, x0 + 8), max(y1, y0 + 8)
        return Image.fromarray(arr[y0:y1, x0:x1]).resize((224, 224)), [int(x0), int(y0), int(x1), int(y1)]

    @staticmethod
    def mask_whole(arr, m, pad=0.04):
        """The clicked sample as a whole (its bounding box, trimmed 4% at the edges). Close-up patches of one tile look like
        flat glaze or paint; the grid, the joints and the layout only show when the whole sample is in view."""
        ys, xs = np.nonzero(m)
        if len(ys) < 50: return None
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        if m[y0:y1, x0:x1].mean() < 0.6: return None                # an odd shape: the bounding box is mostly background
        py, px = int((y1 - y0) * pad), int((x1 - x0) * pad)
        y0, x0 = max(0, y0 + py), max(0, x0 + px); y1, x1 = max(y0 + 8, y1 - py), max(x0 + 8, x1 - px)
        return Image.fromarray(arr[y0:y1, x0:x1]).resize((224, 224)), [int(x0), int(y0), int(x1), int(y1)]

    @staticmethod
    def mask_tiles(arr, m, max_n=12):
        """Patches that cover the whole clicked surface (each at least 85% inside it), so pattern, texture and
        colour are read from all of the surface, not one spot. Returns [(crop, box), ...]."""
        ys, xs = np.nonzero(m)
        if len(ys) < 50: return []
        y0, y1, x0, x1 = ys.min(), ys.max(), xs.min(), xs.max()
        side = int(np.clip(0.4 * min(y1 - y0, x1 - x0), 32, 420)); step = max(8, int(side * 0.6))
        cand = []
        for ty in range(y0, max(y0 + 1, y1 - side + 2), step):
            for tx in range(x0, max(x0 + 1, x1 - side + 2), step):
                cov = m[ty:ty + side, tx:tx + side].mean()
                if cov >= 0.85: cand.append((tx, ty))
        if len(cand) > max_n: cand = [cand[int(i)] for i in np.linspace(0, len(cand) - 1, max_n)]
        return [(Image.fromarray(arr[ty:ty + side, tx:tx + side]).resize((224, 224)), [int(tx), int(ty), int(tx + side), int(ty + side)])
                for tx, ty in cand]

    @staticmethod
    def mask_png(m, width=256):
        """Small transparent PNG of the mask, so the website can outline the selected material."""
        h = max(1, round(m.shape[0] * width / m.shape[1]))
        small = Image.fromarray((m * 255).astype(np.uint8)).resize((width, h), Image.NEAREST)
        buf = io.BytesIO(); small.save(buf, "PNG")
        return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()

    def analyse(self, img, mode="board", **kw):
        """The newest model that is loaded answers. If it fails on a photo, the next one answers that photo
        (v10 -> v9 -> v8) instead of an error."""
        saved = (self.v10, self.v9)
        try:
            for drop in (None, "v10", "v9"):
                if drop:
                    if getattr(self, drop) is None: continue
                    print(f"{drop} failed, trying the older model:", repr(err)); setattr(self, drop, None)
                try:
                    return self._analyse(img, mode, **kw)
                except Exception as e:
                    err = e
                    if not (self.v10 or self.v9): raise
            raise err
        finally:
            self.v10, self.v9 = saved

    def _analyse(self, img, mode="board", threshold=0.35, alpha=0.006, pool=120, top_k=5, bonus=0.05, x=0.5, y=0.5):
        img = img.convert("RGB")
        if max(img.size) > 1024: img.thumbnail((1024, 1024))
        mask_uri = None
        if mode == "point":
            m = self.point_mask(img, x, y); got = self.mask_crop(np.array(img), m) if m is not None else None
            if got is None:
                c, b = self.centre_crop(img); crops, boxes = [c], [b]
            else:
                tiles = self.mask_tiles(np.array(img), m)       # the whole surface, not one spot
                big = getattr(self, "_point_whole", None)
                if big is None or big.shape != m.shape or big.sum() < m.sum(): big = m
                whole = self.mask_whole(np.array(img), big)     # the whole sample at once: tile grids, joints, layout
                crops, boxes = [got[0]] + [t[0] for t in tiles], [got[1]] + [t[1] for t in tiles]
                if whole is not None: crops, boxes = [whole[0]] + crops, [whole[1]] + boxes
                mask_uri = self.mask_png(m)
        elif mode == "single":
            c, b = self.centre_crop(img); crops, boxes = [c], [b]
        else:
            crops, boxes = self.swatches(img)
            if not crops:                       # nothing cut out: treat as one material
                c, b = self.centre_crop(img); crops, boxes = [c], [b]
        if self.v10:
            O10 = self.v10_embed(crops); R = O10["emb"]
            cats = [(self.v10["types"][int(p.argmax())], float(p.max())) for p in O10["type"]]
        else:
            F = self.feats(crops); R, V = self.raw(F), self.hyb(F)
        if self.v10: pass
        elif self.v9:
            E9, P9 = self.v9_embed(F, crops); R = E9
            cats = [(self.v9["types"][int(p.argmax())], float(p.max())) for p in P9]
        else:
            cats = self.category(F)
        pm = [sum(s["score"] for s in r if s["label"] in MATERIAL)
              for r in self.clip(crops, candidate_labels=MATERIAL + OBJECT)]
        if mode in ("single", "point"): pm = [1.0] * len(crops)
        gid = np.zeros(len(crops), int); nxt = 0
        for c in sorted(set(cc for cc, _ in cats)):
            idx = [i for i, (cc, _) in enumerate(cats) if cc == c]
            sub = (AgglomerativeClustering(n_clusters=None, distance_threshold=threshold, metric="cosine",
                   linkage="average").fit_predict(R[idx]) if len(idx) > 1 else np.zeros(1, int))
            for i, s in zip(idx, sub): gid[i] = nxt + s
            nxt += int(max(sub)) + 1
        if mode == "point": gid[:] = 0                      # all patches are the one surface that was clicked
        elif (self.v9 or self.v10) and len(crops) > 1:
            # same type but clearly different colour (green zellige next to white tile) = two materials
            labs = np.array([SIM.lab_mean(c) for c in crops]); g2 = gid.copy(); nxt = int(gid.max()) + 1
            for g in sorted(set(gid)):
                idx = np.where(gid == g)[0]
                if len(idx) < 2: continue
                sub = AgglomerativeClustering(n_clusters=None, distance_threshold=20.0, linkage="average").fit_predict(labs[idx])
                for i, sb in zip(idx, sub):
                    if sb: g2[i] = nxt + sb - 1
                nxt += int(sub.max())
            gid = g2
        groups = []
        for g in sorted(set(gid)):
            idx = np.where(gid == g)[0]; mat = cats[idx[0]][0]
            agree = float(np.mean([cats[i][1] for i in idx]))
            if self.v10:
                groups.append(self._v10_group(idx, crops, boxes, O10, pm, mode)); continue
            if self.v9:
                groups.append(self._v9_group(idx, crops, boxes, E9, P9, pm, mode)); continue
            q = V[idx].mean(0); q /= np.linalg.norm(q)
            S = self.LIBV @ q
            qlab = np.mean([rgb2lab(np.array(crops[i])[56:168, 56:168] / 255.).reshape(-1, 3).mean(0) for i in idx], 0)
            # 1. MATERIAL: if the type vote is weak, decide it from the 15 most similar library materials
            if agree < 0.6:
                mc = list(self.ylib[np.argsort(-S)[:15]]); mat = max(set(mc), key=mc.count)
            # candidates: the most similar textures, kept to the recognised material when there are enough
            cand = np.argsort(-S)[:pool]
            same = cand[self.ylib[cand] == mat]
            if len(same) >= top_k: cand = same
            # 2. TEXTURE: similarity of the Fitwell + DINOv2 features (0..1)
            tex = np.clip(S[cand], 0, 1)
            # 3. COLOUR: CIELAB distance to the sample's colour, 0 = far (dE >= 50), 1 = identical
            col = np.clip(1 - np.linalg.norm(self.LIB_LAB[cand] - qlab, axis=1) / 50.0, 0, 1)
            # match = material (already filtered) + texture + colour
            final = 0.6 * tex + 0.4 * col + bonus * (self.ylib[cand] == mat)
            order = np.argsort(-final)[:top_k]
            best, best_tex, best_col, best_final = cand[order], tex[order], col[order], final[order]
            qrgb = np.clip(lab2rgb(qlab[None, None, :])[0, 0] * 255, 0, 255).astype(int)
            conf = float(np.mean([pm[i] for i in idx]))
            flagged = (conf < FLAG_BELOW or agree < AGREE_MIN) and mode == "board"
            groups.append({
                "type": mat,
                "flagged": bool(flagged),
                "label": "Check: may include an object" if flagged else mat,
                "material_confidence": round(conf, 2),
                "type_agreement": round(agree, 2),
                "samples": [{"box": boxes[i], "image": to_b64(crops[i])} for i in idx],
                "colour": "#%02x%02x%02x" % tuple(int(v) for v in qrgb),   # average colour of the sample
                "matches": [{"lib_index": int(b), "score": round(float(f), 3), "category": str(self.ylib[b]),
                             "material_match": bool(self.ylib[b] == mat), "texture": round(float(tx), 3),
                             "colour": round(float(cl), 3),
                             "thumb": self.thumb(int(b)), "passport": self.passports[int(b)]}
                            for b, tx, cl, f in zip(best, best_tex, best_col, best_final)],
            })
        groups.sort(key=lambda g: (g["flagged"], -g["material_confidence"]))
        out = {"model": "v10" if self.v10 else "v9" if self.v9 else "v8", "mode": mode, "width": img.size[0], "height": img.size[1], "materials": groups}
        if mask_uri: out["mask"] = mask_uri
        return out


def _v9_group(self, idx, crops, boxes, E9, P9, pm, mode, top_k=5):
    """v9: one learned score for type + texture + colour ranks library materials and products."""
    v = self.v9
    q = E9[idx].mean(0); q /= np.linalg.norm(q); p = P9[idx].mean(0)
    mat = v["types"][int(p.argmax())]; agree = float(p.max())
    S = v["E"] @ q; best = np.argsort(-S)[:top_k]
    qlab = np.mean([SIM.lab_mean(crops[i]) for i in idx], 0)
    col = np.clip(1 - np.linalg.norm(v["LAB"][best] - qlab, axis=1) / 50.0, 0, 1)
    qrgb = np.clip(lab2rgb(qlab[None, None, :])[0, 0] * 255, 0, 255).astype(int)
    conf = float(np.mean([pm[i] for i in idx]))
    flagged = (conf < FLAG_BELOW or agree < AGREE_MIN) and mode == "board"
    matches = []
    for b, c in zip(best, col):
        th, ps = self.v9_item(int(b))
        matches.append({"lib_index": int(v["LIB"][b]), "score": round(float(S[b]), 3), "category": str(v["TYPE"][b]),
                        "material_match": bool(v["TYPE"][b] == mat), "texture": round(float(S[b]), 3), "colour": round(float(c), 3),
                        "thumb": th, "passport": ps})
    prods = sorted(((pid, float(e @ q)) for pid, e in self.products), key=lambda t: -t[1])
    top3 = np.argsort(-p)[:3]
    return {"type": mat, "flagged": bool(flagged), "label": "Check: may include an object" if flagged else mat,
            "material_confidence": round(conf, 2), "type_agreement": round(agree, 2),
            "type_probs": {v["types"][int(i)]: round(float(p[i]), 3) for i in top3},
            "samples": [{"box": boxes[i], "image": to_b64(crops[i])} for i in idx],
            "colour": "#%02x%02x%02x" % tuple(int(x) for x in qrgb),
            "matches": matches, "products": [{"id": pid, "score": round(sc, 3)} for pid, sc in prods]}


Fitwell._v9_group = _v9_group


def _v10_group(self, idx, crops, boxes, O, pm, mode, top_k=5):
    """v10: the learned score ranks library materials and products; the heads say type, pattern, texture and feel."""
    v = self.v10
    w = np.ones(len(idx))
    if mode == "point" and len(idx) > 2: w[0] = len(idx) - 1              # the whole sample counts as much as all patches
    w = w / w.sum()
    q = (O["emb"][idx] * w[:, None]).sum(0); q /= np.linalg.norm(q)
    avg = {k: (O[k][idx] * w[:, None]).sum(0) for k in ("type", "pattern", "texture", "feel")}
    p = avg["type"]; mat = v["types"][int(p.argmax())]; agree = float(p.max())
    S = v["E"] @ q
    qlab = np.mean([SIM.lab_mean(crops[i]) for i in idx], 0)
    # how plain the sample is: spread of lightness inside it (a painted wall ~2-4, marble or terrazzo 10+)
    qsd = float(np.mean([SIM._srgb_to_lab(np.asarray(crops[i].convert("RGB").resize((64, 64)), dtype=np.float32))[..., 0].std() for i in idx]))
    plain = qsd < 5.0
    pat, tex, feel = avg["pattern"].copy(), avg["texture"].copy(), avg["feel"].copy()
    if plain:   # a plain, even surface: say so, whatever the heads guessed from a few shadows
        if "Plain" in v["patterns"]: pat[v["patterns"].index("Plain")] = max(pat.max() + 0.05, 0.6)
        if "Smooth matte" in v["textures"]: tex[v["textures"].index("Smooth matte")] = max(tex.max() + 0.05, 0.5)
        for f in ("bold", "rustic", "industrial"):
            if f in v["feels"]: feel[v["feels"].index(f)] *= 0.2
        for f in ("minimal", "soft"):
            if f in v["feels"]: feel[v["feels"].index(f)] += 0.15
    # THE MATCHING ORDER (team spec):
    #   1. the same material type only (plaster finds plaster, wood finds wood)
    #   2. inside that type: pattern + colour, together
    #   3. then texture
    #   4. then look & feel
    # Each step weighs less than the one before, so a later step only decides between materials that are close on
    # the earlier ones. For library materials the look & feel step is the learned v10 likeness (trained on feel).
    cos = lambda A, b: (A @ b) / (np.linalg.norm(A, axis=-1) * np.linalg.norm(b) + 1e-9)
    colsim = lambda L: np.clip(1 - np.linalg.norm(L - qlab, axis=-1) / 50.0, 0, 1)
    W_PC, W_TEX, W_FEEL = 1.0, 0.30, 0.12
    cand = np.where(v["TYPE"] == mat)[0]
    if len(cand) < top_k: cand = np.argsort(-S)[:200]                   # type with almost no library materials
    s_pat, s_col, s_tex = cos(v["PATTERN"][cand], pat), colsim(v["LAB"][cand]), cos(v["TEXTURE"][cand], tex)
    s_feel = (S[cand] - S[cand].min()) / max(1e-6, float(S[cand].max() - S[cand].min()))
    score = W_PC * (0.5 * s_pat + 0.5 * s_col) + W_TEX * s_tex + W_FEEL * s_feel
    order = np.argsort(-score); best = cand[order[:top_k]]
    why = {int(cand[j]): (float(s_pat[j]), float(s_col[j]), float(s_tex[j]), float(score[j])) for j in order[:top_k]}
    col = np.clip(1 - np.linalg.norm(v["LAB"][best] - qlab, axis=1) / 50.0, 0, 1)
    qrgb = np.clip(lab2rgb(qlab[None, None, :])[0, 0] * 255, 0, 255).astype(int)
    conf = float(np.mean([pm[i] for i in idx]))
    flagged = (conf < FLAG_BELOW or agree < AGREE_MIN) and mode == "board"
    top = lambda probs, names, n: [{"name": names[int(i)], "p": round(float(probs[i]), 3)} for i in np.argsort(-probs)[:n]]
    matches = []
    for b, c in zip(best, col):
        th, ps = self.v10_item(int(b))
        wp, wc, wt, ws = why.get(int(b), (0, float(c), 0, float(S[b])))
        matches.append({"lib_index": int(v["LIB"][b]), "score": round(ws / (W_PC + W_TEX + W_FEEL), 3), "category": str(v["TYPE"][b]),
                        "material_match": bool(v["TYPE"][b] == mat), "pattern": round(wp, 3), "texture": round(wt, 3), "colour": round(float(c), 3),
                        "pattern_name": v["patterns"][int(v["PATTERN"][b].argmax())],
                        "texture_name": v["textures"][int(v["TEXTURE"][b].argmax())],
                        "thumb": th, "passport": ps})
    # products: the same four steps; the material kind comes from the supplier catalogue
    KINDS = {"Ceramic": {"ceramic", "porcelain"}, "Zellige": {"ceramic"}, "Marble": {"stone", "porcelain"}, "Stone": {"stone"},
             "Plaster": {"plaster"}, "Microcement": {"cement", "plaster"}, "Concrete": {"cement"}, "Terrazzo": {"stone", "cement"},
             "Terracotta": {"terracotta", "brick"}, "Wood": {"wood"}, "Wall panel": {"wood", "plaster"}, "Fabric": {"textile"},
             "Misc": {"cork"}, "Ground": {"stone", "terracotta"}, "Leather": {"textile"}, "Metal": set(), "Plastic": set()}
    INFO, PL, want = getattr(self, "products10_info", {}), getattr(self, "products10_lab", {}), KINDS.get(mat, set())
    prods = []
    for pid, e in self.products10:
        f = INFO.get(pid)
        if f is None: prods.append((pid, float(e @ q), 0)); continue
        sp = float(cos(f["pattern"][None], pat)[0]); sc = float(colsim(PL.get(pid, qlab))); st = float(cos(f["texture"][None], tex)[0])
        sf = float(cos(f["feel"][None], feel)[0])
        sc_all = (W_PC * (0.5 * sp + 0.5 * sc) + W_TEX * st + W_FEEL * sf) / (W_PC + W_TEX + W_FEEL)
        prods.append((pid, sc_all, 1 if f["kind"] in want else 0))
    prods.sort(key=lambda t: (-t[2], -t[1]))                            # same kind first, then the score
    prods = [(pid, sc) for pid, sc, _ in prods]
    read = {"pattern": top(pat, v["patterns"], 3), "texture": top(tex, v["textures"], 2),
            "feel": top(feel, v["feels"], 3), "lab": [round(float(x), 1) for x in qlab], "plain": plain}
    return {"type": mat, "flagged": bool(flagged), "label": "Check: may include an object" if flagged else mat,
            "material_confidence": round(conf, 2), "type_agreement": round(agree, 2),
            "type_probs": {t["name"]: t["p"] for t in top(p, v["types"], 3)}, "read": read,
            "samples": [{"box": boxes[i], "image": to_b64(crops[i])} for i in idx],
            "colour": "#%02x%02x%02x" % tuple(int(x) for x in qrgb),
            "matches": matches, "products": [{"id": pid, "score": round(sc, 3)} for pid, sc in prods]}


Fitwell._v10_group = _v10_group


def to_b64(im, size=160):
    im = im.copy(); im.thumbnail((size, size)); buf = io.BytesIO()
    im.save(buf, "JPEG", quality=80)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
