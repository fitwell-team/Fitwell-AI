"""Fitwell room3d · add Fitwell material matches + passports to every surface of a built room.

    python room3d/build_room.py room3d/samples/living_room.jpg       (first: builds the room, saves crops/)
    python room3d/fitwell_match.py room3d/samples/living_room.jpg    (then: Fitwell type + 5 matches per surface)

Runs the trained Fitwell model ON THIS COMPUTER (no quota, no internet after the first run), using the
bundle exported from Kaggle. Put its 4 files in room3d/fitwell_bundle/:
    fitwell_head_state.pt  fitwell_index.npz  passports.json  thumbs.zip
Each surface has up to 3 cut-outs (crops/<id>.jpg, <id>_1.jpg, <id>_2.jpg); their features are averaged.
Same pipeline as the model server: DINOv2-small + Fitwell head, 0.5/0.5 mix, colour re-ranking.
--server uses the Hugging Face Space instead (needs a Hugging Face login; free quota is small).
"""
import argparse
import base64
import io
import json
import sys
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
BUNDLE = HERE / "fitwell_bundle"
SPACE = "HetaKalyani/fitwell-model-server"
W = 0.5


def rgb2lab(rgb):
    """sRGB 0-1 (..., 3) -> CIE Lab (same as skimage.color.rgb2lab, D65)."""
    c = np.where(rgb > 0.04045, ((rgb + 0.055) / 1.055) ** 2.4, rgb / 12.92)
    xyz = c @ np.array([[0.412453, 0.357580, 0.180423], [0.212671, 0.715160, 0.072169],
                        [0.019334, 0.119193, 0.950227]]).T
    xyz = xyz / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


class LocalFitwell:
    def __init__(self, bundle=BUNDLE):
        import torch
        import torch.nn as nn
        from transformers import AutoModel
        need = ["fitwell_head_state.pt", "fitwell_index.npz", "passports.json", "thumbs.zip"]
        missing = [f for f in need if not (bundle / f).exists()]
        if missing:
            sys.exit(f"Missing {', '.join(missing)} in {bundle}\nCopy the 4 files from fitwell_server_bundle.zip there.")
        self.torch = torch
        b = np.load(bundle / "fitwell_index.npz", allow_pickle=False)
        self.LIBV = b["LIBV"].astype(np.float32); self.LIB_LAB = b["LIB_LAB"]; self.ylib = b["ylib"].astype(str)
        self.TZ = b["TZ"].astype(np.float32); self.TY = b["TY"].astype(str); self.mu = b["mu"]; self.sd = b["sd"]
        self.passports = json.loads((bundle / "passports.json").read_text())
        self.thumbs = zipfile.ZipFile(bundle / "thumbs.zip")

        class Head(nn.Module):
            def __init__(s):
                super().__init__()
                s.enc = nn.Sequential(nn.Linear(768, 256), nn.ReLU(), nn.Linear(256, 32))
                s.dec = nn.Sequential(nn.Linear(32, 256), nn.ReLU(), nn.Linear(256, 768))
        self.head = Head(); self.head.load_state_dict(torch.load(bundle / "fitwell_head_state.pt", map_location="cpu"))
        self.head.eval()
        print("   loading DINOv2-small (downloads ~90 MB the first time)…")
        self.dino = AutoModel.from_pretrained("facebook/dinov2-small").eval()

    def feats(self, imgs):
        t = self.torch
        x = np.stack([np.asarray(i.convert("RGB").resize((224, 224)), np.float32) / 255 for i in imgs])
        x = (x - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
        with t.inference_mode():
            h = self.dino(pixel_values=t.tensor(x, dtype=t.float32).permute(0, 3, 1, 2)).last_hidden_state
            return t.cat([h[:, 0], h[:, 1:].mean(1)], 1).numpy()

    def enc(self, F):
        t = self.torch
        with t.inference_mode():
            z = self.head.enc(t.tensor((F - self.mu) / self.sd, dtype=t.float32)).numpy()
        return z / np.linalg.norm(z, axis=1, keepdims=True)

    def thumb(self, i):
        data = self.thumbs.read(f"{i}.jpg")
        im = Image.open(io.BytesIO(data)).convert("RGB"); im.thumbnail((160, 160)); buf = io.BytesIO()
        im.save(buf, "JPEG", quality=80)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()

    def match(self, imgs, top_k=5, pool=40, alpha=0.006, bonus=0.05, k=15, choose=None):
        """choose(fitwell_type, agreement) -> final type (see choose_type). The 5 matches then come only
        from that type, so a painted wall gets plaster samples, never "Copper Old"."""
        F = self.feats(imgs)
        Z = self.enc(F)
        R = F / np.linalg.norm(F, axis=1, keepdims=True)
        # type: vote of the 15 nearest training samples, over all cut-outs (never "Wallpaper": not in the library)
        S = Z @ self.TZ.T; S[:, self.TY == "Wallpaper"] = -9
        votes = {}
        for row in S:
            for c in self.TY[np.argpartition(-row, k)[:k]]:
                votes[c] = votes.get(c, 0) + 1
        fw_type = max(votes, key=votes.get); agree = votes[fw_type] / (k * len(imgs))
        mat, source = choose(fw_type, agree) if choose else (fw_type, "Fitwell model")
        q = np.concatenate([np.sqrt(W) * Z.mean(0), np.sqrt(1 - W) * R.mean(0)]); q /= np.linalg.norm(q)
        Sl = self.LIBV @ q
        same = self.ylib == mat
        if choose and not same.any():  # e.g. Glass: no such samples in the library -> no matches
            return {"type": mat, "type_source": source, "fitwell_type": fw_type,
                    "type_agreement": round(float(agree), 2), "matches": []}
        if choose:
            cand = np.argsort(-np.where(same, Sl, -9))[:pool]
            cand = cand[same[cand]]
        else:
            cand = np.argsort(-Sl)[:pool]
        lab = np.mean([rgb2lab(np.asarray(i.convert("RGB").resize((224, 224)), np.float32)[56:168, 56:168] / 255).reshape(-1, 3).mean(0) for i in imgs], 0)
        final = Sl[cand] - alpha * np.linalg.norm(self.LIB_LAB[cand] - lab, axis=1) + bonus * (self.ylib[cand] == mat)
        best = cand[np.argsort(-final)[:top_k]]
        return {"type": mat, "type_source": source, "fitwell_type": fw_type, "type_agreement": round(float(agree), 2),
                "matches": [{"lib_index": int(b), "score": round(float(Sl[b]), 3), "category": str(self.ylib[b]),
                             "thumb": self.thumb(int(b)), "passport": self.passports[int(b)]} for b in best]}


# ---- which material type to trust (tested on 3 room photos: DMS46 25/26 on clear cases, Fitwell 10/26;
# Fitwell is right on textured things (fabric, wood, marble) and wrong on plain paint and glass) ----
DMS_TO_FITWELL = {  # DMS46 name -> Fitwell library types to try, in order
    "Paint/plaster/enamel": ["Plaster"], "Glass": ["Glass"], "Mirror": ["Glass"], "Wood": ["Wood"],
    "Fabric/cloth": ["Fabric"], "Carpet/rug": ["Fabric"], "Leather": ["Leather"], "Tile": ["Ceramic"],
    "Ceramic": ["Ceramic"], "Stone, natural": ["Stone"], "Stone, polished": ["Marble", "Stone"],
    "Concrete": ["Concrete"], "Brickwork": ["Terracotta", "Ceramic"], "Metal": ["Metal"], "Plastic": ["Plastic"],
    "Wallpaper": ["Wallpaper", "Plaster"], "Asphalt": ["Concrete", "Ground"], "Cork/corkboard": ["Wood"],
}
STRUCTURE = ("wall", "ceiling", "door", "window")      # plain building surfaces: DMS46 decides
DMS_DECIDES = ("Paint/plaster/enamel", "Glass", "Mirror")
SURE = 0.9                                             # Fitwell decides when this many neighbours agree
SOFT = ("cushion", "curtain", "sofa", "armchair", "rug", "throw", "ottoman", "bed", "blanket")
SOFT_TYPES = ("Fabric", "Leather")                     # a cushion is never metal, whatever the texture says
HARD = ("table", "shelf", "cabinet", "tv unit", "countertop", "sideboard", "bookshelf", "desk")
SOFT_DMS = ("Fabric/cloth", "Carpet/rug", "Leather")   # …and a coffee table is never fabric


def type_chooser(surface, known):
    """Returns choose(fitwell_type, agreement) -> (type, source) for one surface."""
    dms = surface.get("detected_material", "")
    dms_type = next((t for t in DMS_TO_FITWELL.get(dms, []) if t in known or t == "Glass"), None)
    base = surface.get("name", "").lower()

    def choose(fw_type, agree):
        if dms_type and (any(w in base for w in STRUCTURE) or dms in DMS_DECIDES):
            return dms_type, "DMS46 (plain building surface)"
        if agree >= SURE and not (any(w in base for w in SOFT) and fw_type not in SOFT_TYPES):
            return fw_type, "Fitwell model"
        if any(w in base for w in HARD) and dms in SOFT_DMS:
            return fw_type, "Fitwell model (DMS46 said fabric on hard furniture)"
        if dms_type:
            return dms_type, "DMS46 (Fitwell unsure)"
        return fw_type, "Fitwell model"
    return choose


def crops_for(crops, sid):
    return sorted(crops.glob(f"{sid}.jpg")) + sorted(crops.glob(f"{sid}_*.jpg"))


def match_room(out_dir, use_server=False, redo=True, space=SPACE):
    out_dir = Path(out_dir)
    info_path = out_dir / "surfaces.json"
    if not info_path.exists():
        sys.exit(f"No {info_path}. Run build_room.py on the photo first.")
    info = json.loads(info_path.read_text())
    crops = out_dir / "crops"
    if not crops.is_dir():
        sys.exit(f"No {crops}. Run the new build_room.py on the photo again.")
    if use_server:
        from gradio_client import Client, handle_file
        try:
            from huggingface_hub import get_token
            token = get_token()
        except Exception:
            token = None
        try:
            client = Client(space, token=token) if token else Client(space)
        except TypeError:
            client = Client(space, hf_token=token)
    else:
        print("Loading the Fitwell model on this computer…")
        fw = LocalFitwell()
        known = set(fw.ylib)
    done = 0
    for s in info["surfaces"]:
        files = crops_for(crops, s["id"])
        if not s.get("changeable", True) or not files or (s.get("fitwell") and not redo):
            continue
        try:
            if use_server:
                raw = client.predict(handle_file(str(files[0])), "single", api_name="/analyze")
                g = (json.loads(raw) if isinstance(raw, str) else raw)["materials"][0]
            else:
                g = fw.match([Image.open(f) for f in files], choose=type_chooser(s, known))
            s["fitwell"] = {"type": g["type"], "type_source": g.get("type_source", "Fitwell model"),
                            "matches": g["matches"]}
            done += 1
            best = g["matches"][0]["passport"]["name"] if g["matches"] else "(no library samples)"
            said = f"Fitwell said {g['fitwell_type']} {g['type_agreement']:.0%}" if "fitwell_type" in g else ""
            print(f"   {s['name']:16s} -> {g['type']:9s} [{g.get('type_source', '')}] {said} · best: {best}")
        except Exception as e:
            print(f"   {s['name']:20s} skipped ({type(e).__name__}: {str(e)[:120]})")
    info["fitwell_model"] = "server " + space if use_server else "local bundle"
    info_path.write_text(json.dumps(info, indent=2))
    print(f"Done: Fitwell matches for {done} surfaces -> {info_path}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image", help="the same room photo you gave build_room.py (or its output folder)")
    ap.add_argument("--out", default=str(HERE / "outputs"))
    ap.add_argument("--server", action="store_true", help="use the Hugging Face Space instead of this computer")
    ap.add_argument("--redo", action="store_true", help="(kept for old commands; every run now redoes all surfaces)")
    a = ap.parse_args()
    p = Path(a.image)
    match_room(p if p.is_dir() else Path(a.out) / p.stem, a.server)
