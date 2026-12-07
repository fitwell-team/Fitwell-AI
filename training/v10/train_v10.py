"""Fitwell v10 training (Kaggle or Colab GPU). Run from the notebook fitwell_v10_kaggle.ipynb:

    import train_v10 as T
    T.main(smoke=True)    # 5-minute run of every step on a few examples: catches mistakes before the long run
    T.main()              # the real run, about 1-1.5 hours on a T4 / P100

What it trains: one 256-number embedding for "find similar" (same type + texture + colour, like v9) plus four heads
on top of it: material type, pattern, texture and look & feel. Colour is measured from the pixels.

Data
  * the team's checked photos (Kaggle dataset, 33 folders, ~620 photos): type, pattern and texture labels;
    30% of every folder is kept aside and only used for the final test
  * the 3,246 library materials + their v9 thumbnails (from the Hugging Face Space)
  * ambientCG CC0 textures, the 43 website textures, generated terrazzo / zellige / microcement / wall panels
  * MINC-2500 (real room photos, material type) and DTD (pattern and texture words)
  * look & feel: CLIP (openai/clip-vit-base-patch32) scores 12 words for every example; the head learns to copy it
Output: fitwell_v10_bundle.zip, metrics.json and report.md in the working folder.
"""
import os, sys, io, re, json, glob, time, math, random, zipfile, shutil, copy, tarfile, subprocess, urllib.request
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "model-server")))
import similarity as S
import v10 as V

Image.MAX_IMAGE_PIXELS = None
WORK = "/kaggle/working" if os.path.isdir("/kaggle/working") else ("/content" if os.path.isdir("/content") else os.path.abspath("work"))
CACHE = "/tmp/fw10cache"            # downloads; kept out of /kaggle/working so they are not saved as output
SPACE = "HetaKalyani/fitwell-model-server"
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))

FULL = dict(views=8, views_photo=16, views_gen=6, gen_per_new_type=200, ambientcg_per_category=45, minc_per_class=700,
            dtd_views=2, lib_limit=None, photo_limit=None, dtd_limit=None,
            steps=6000, batch=192, photo_batch=64, hard=96, hard_pool=8, minc_batch=128, dtd_batch=128,
            tau=0.07, lr=1e-3, wd=1e-4, trap_dE=15.0, trap_margin=0.2, trap_w=2.0, colour_dropout=0.2,
            w_type=0.5, w_pattern=0.3, w_texture=0.3, w_feel=0.2, eval_every=500,
            holdout=0.15, photo_test=0.30, val=0.10, seed=7,
            backbone="facebook/dinov2-base", teacher="openai/clip-vit-base-patch32")
SMOKE = dict(FULL, views=2, views_photo=2, views_gen=2, gen_per_new_type=6, ambientcg_per_category=2, minc_per_class=10,
             dtd_views=1, lib_limit=150, photo_limit=4, dtd_limit=5, steps=60, batch=48, photo_batch=16, hard=16,
             minc_batch=16, dtd_batch=16, eval_every=30)


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def fetch(url, timeout=120):
    req = urllib.request.Request(url, headers={"User-Agent": "Fitwell-training/1.0 (IAAC student project)"})
    return urllib.request.urlopen(req, timeout=timeout).read()


def check_internet():
    try:
        fetch("https://huggingface.co", 20); return True
    except Exception as e:
        raise SystemExit("No internet in this notebook. On Kaggle: right panel > Session options > Internet: On "
                         "(needs a phone-verified account). Then run again.\n" + str(e))


# ============================================================================ data
def find_photos(limit=None):
    """The checked photo folders, wherever the dataset was mounted (each folder has credits.csv)."""
    roots = ["/kaggle/input", "/content", WORK, "/tmp/mp/clean"]
    zips = [z for r in roots if os.path.isdir(r)
            for z in glob.glob(f"{r}/*.zip") + glob.glob(f"{r}/*/*.zip") if "fitwell_material_photos" in os.path.basename(z)]
    if zips:                                   # Colab: the zip uploaded as it is
        d = os.path.join(CACHE, "photos"); os.makedirs(d, exist_ok=True)
        if not os.listdir(d): zipfile.ZipFile(zips[0]).extractall(d)
        roots = [d] + roots
    seen, out = set(), []
    for r in roots:
        for c in sorted(glob.glob(f"{r}/**/credits.csv", recursive=True)):
            folder = os.path.basename(os.path.dirname(c))
            if folder not in V.FOLDERS or folder in seen: continue
            seen.add(folder)
            fs = sorted(f for f in glob.glob(os.path.dirname(c) + "/*") if re.search(r"\.(jpe?g|png|webp)$", f, re.I)
                        and not os.path.basename(f).startswith("_"))
            out += [(folder, f) for f in fs[:limit]]
    return out


def photo_items(cfg, rng):
    ph = find_photos(cfg["photo_limit"])
    if not ph:
        raise SystemExit("The checked photos were not found. On Kaggle: Add Input > Your Datasets > the Fitwell photo dataset.")
    items, by = [], {}
    for folder, f in ph:
        t, p, x = V.FOLDERS[folder]
        by.setdefault(folder, []).append(len(items))
        items.append(dict(src="photo", path=f, type=t, pattern=V.lab(p, V.P2I), texture=V.lab(x, V.X2I), group=folder,
                          name=folder, test=False))
    for folder, ix in by.items():
        k = max(2, int(round(len(ix) * cfg["photo_test"]))) if len(ix) >= 4 else 1
        for i in rng.permutation(ix)[:k]: items[i]["test"] = True
    log(f"photos: {len(items)} in {len(by)} folders ({sum(i['test'] for i in items)} kept aside for the test)")
    missing = sorted(set(V.FOLDERS) - set(by))
    if missing: log("  folders not found:", missing)
    return items


def space_file(f):
    from huggingface_hub import hf_hub_download
    return hf_hub_download(SPACE, f, repo_type="space", local_dir=f"{CACHE}/space")


def library_items(cfg):
    npz = np.load(space_file("fitwell_index.npz"), allow_pickle=True)
    passports = json.load(open(space_file("passports.json")))
    th = f"{CACHE}/space/thumbs"
    if not os.path.isdir(th): zipfile.ZipFile(space_file("thumbs.zip")).extractall(th)
    if os.path.isdir(f"{th}/thumbs"): th = f"{th}/thumbs"
    ptext = lambda p: " ".join(str(v) for v in (p.values() if isinstance(p, dict) else [p]) if isinstance(v, str))
    items = []
    for i, (t, p) in enumerate(zip(npz["ylib"].astype(str), passports)):
        if cfg["lib_limit"] and i >= cfg["lib_limit"]: break
        name = p.get("name", "") if isinstance(p, dict) else str(p)
        nt = S.relabel(name, t, ptext(p))
        if nt is None or not os.path.exists(f"{th}/{i}.jpg"): continue
        items.append(dict(src="lib", path=f"{th}/{i}.jpg", type=nt, name=name, lib_index=i,
                          pattern=V.pattern_from_name(name, nt), texture=V.texture_default(nt)))
    log(len(items), "library materials")
    return items


AMB = {"Terrazzo": "Terrazzo", "Tiles": "Ceramic", "Concrete": "Concrete", "Plaster": "Plaster", "PaintedPlaster": "Plaster",
       "Marble": "Marble", "Travertine": "Stone", "PavingStones": "Stone", "Wood": "Wood", "WoodFloor": "Wood",
       "Planks": "Wood", "WoodSiding": "Wall panel", "Bricks": "Terracotta"}


def ambientcg_items(cfg):
    d = f"{CACHE}/amb"; os.makedirs(d, exist_ok=True); items = []
    for cat, t in AMB.items():
        try:
            js = json.loads(fetch(f"https://ambientcg.com/api/v2/full_json?type=Material&category={cat}"
                                  f"&limit={cfg['ambientcg_per_category']}&sort=Popular", 60))
            ids = [a["assetId"] for a in js.get("foundAssets", [])]
        except Exception as e:
            log("ambientCG list failed for", cat, str(e)[:80]); ids = []
        for aid in ids[:cfg["ambientcg_per_category"]]:
            dst = f"{d}/{aid}.jpg"
            if not os.path.exists(dst):
                try:
                    z = zipfile.ZipFile(io.BytesIO(fetch(f"https://ambientcg.com/get?file={aid}_1K-JPG.zip")))
                    col = [n for n in z.namelist() if re.search(r"_Color\.(jpg|png)$", n)]
                    if not col: continue
                    Image.open(io.BytesIO(z.read(col[0]))).convert("RGB").save(dst, quality=92)
                except Exception as e:
                    log("  ambientCG fail", aid, str(e)[:60]); continue
            tt = S.relabel(aid, t)
            items.append(dict(src="ambientcg", path=dst, type=tt, name=aid, url=f"https://ambientcg.com/view?id={aid}",
                              pattern=V.pattern_from_name(aid, tt), texture=V.texture_default(tt)))
    log(len(items), "ambientCG textures")
    return items


def website_and_generated_items(cfg, rng, woods):
    FWCAT = {"wood": "Wood", "terrazzo": "Terrazzo", "marble": "Marble", "tile": "Ceramic", "terracotta": "Terracotta",
             "brick": "Terracotta", "plaster": "Plaster", "concrete": "Concrete", "panel": "Wall panel"}
    items = []
    for m in json.load(open(f"{REPO}/docs/materials/materials.json")):
        t = S.relabel(m["name"], FWCAT[m["category"]])
        items.append(dict(src="fitwell", path=f"{REPO}/docs/materials/" + m["file"], type=t, name=m["name"],
                          pattern=V.pattern_from_name(m["name"], t), texture=V.texture_default(t)))
    d = f"{CACHE}/gen"; os.makedirs(d, exist_ok=True)
    for t, g in S.GENERATORS.items():
        p_, x_ = V.GEN_LABELS[t]
        for k in range(cfg["gen_per_new_type"]):
            p = f'{d}/{t.replace(" ", "_")}_{k}.jpg'
            if not os.path.exists(p):
                im = g(rng, 512, Image.open(random.choice(woods))) if t == "Wall panel" and woods else g(rng, 512)
                im.save(p, quality=92)
            items.append(dict(src="generated", path=p, type=t, name=f"{t} (generated {k})",
                              pattern=V.lab(p_, V.P2I), texture=V.lab(x_, V.X2I)))
    log(len(items), "website + generated")
    return items


MINC = {"brick": "Terracotta", "ceramic": "Ceramic", "tile": "Ceramic", "fabric": "Fabric", "carpet": "Fabric", "leather": "Leather",
        "metal": "Metal", "painted": "Plaster", "plastic": "Plastic", "polishedstone": "Marble", "stone": "Stone", "wood": "Wood"}


def minc_items(cfg):
    root = next(iter(glob.glob("/kaggle/input/**/minc-2500/images", recursive=True)), None) or f"{CACHE}/minc-2500/images"
    if not os.path.isdir(root):
        log("downloading MINC-2500 (2.5 GB) ...")
        r = subprocess.run(f"wget -q -O {CACHE}/minc.tar.gz http://opensurfaces.cs.cornell.edu/static/minc/minc-2500.tar.gz"
                           f" && tar -xzf {CACHE}/minc.tar.gz -C {CACHE} && rm {CACHE}/minc.tar.gz", shell=True)
        if r.returncode: log("MINC download failed: training goes on without it"); return []
    items = []
    for cls, t in MINC.items():
        fs = sorted(glob.glob(f"{root}/{cls}/*.jpg")); random.Random(1).shuffle(fs)
        items += [dict(src="minc", path=f, type=t, name=f"MINC {cls}", pattern=-1, texture=-1) for f in fs[:cfg["minc_per_class"]]]
    log(len(items), "MINC photos")
    return items


def dtd_items(cfg):
    root = None
    for c in glob.glob("/kaggle/input/**/images/banded", recursive=True) + glob.glob(f"{CACHE}/dtd/images/banded"):
        root = os.path.dirname(c); break
    if root is None:
        log("downloading DTD (600 MB) ...")
        r = subprocess.run(f"wget -q -O {CACHE}/dtd.tar.gz https://www.robots.ox.ac.uk/~vgg/data/dtd/download/dtd-r1.0.1.tar.gz"
                           f" && tar -xzf {CACHE}/dtd.tar.gz -C {CACHE} && rm {CACHE}/dtd.tar.gz", shell=True)
        if r.returncode or not os.path.isdir(f"{CACHE}/dtd/images"):
            log("DTD download failed: pattern and texture learn from the other data only"); return []
        root = f"{CACHE}/dtd/images"
    items = []
    for cls, (p, x) in V.DTD_MAP.items():
        fs = sorted(glob.glob(f"{root}/{cls}/*.jpg"))[:cfg["dtd_limit"]]
        items += [dict(src="dtd", path=f, type=None, name=f"DTD {cls}", pattern=V.lab(p, V.P2I), texture=V.lab(x, V.X2I)) for f in fs]
    log(len(items), "DTD textures")
    return items


# ============================================================================ features
class Views:
    """Item k*n+v = view v of item k. View 0 is a clean centre crop (like the server's single mode)."""
    def __init__(s, its, n, strength): s.its, s.n, s.st = its, n, strength
    def __len__(s): return len(s.its) * s.n
    def __getitem__(s, k):
        i, v = divmod(k, s.n); rng = np.random.default_rng(k * 7919 + 1)
        im = Image.open(s.its[i]["path"]).convert("RGB")
        if v == 0:
            w, h = im.size; z = int(min(w, h) * 0.6)
            im = im.crop(((w - z) // 2, (h - z) // 2, (w + z) // 2, (h + z) // 2)).resize((224, 224), Image.BICUBIC)
        else:
            im = S.view(im, rng, 224, s.st)
        return np.asarray(im), S.colour_feats(im), S.lab_mean(im), i, v


class Backbones:
    """DINOv2 features (CLS + mean of patches) from the v10 backbone, and from DINOv2-small for comparing with v9."""
    def __init__(s, cfg, dev):
        import torch
        from transformers import AutoModel
        s.torch, s.dev = torch, dev
        s.big = AutoModel.from_pretrained(cfg["backbone"]).to(dev).eval().half()
        s.small = AutoModel.from_pretrained("facebook/dinov2-small").to(dev).eval().half()
        s.mean = torch.tensor([0.485, 0.456, 0.406], device=dev).view(1, 3, 1, 1)
        s.std = torch.tensor([0.229, 0.224, 0.225], device=dev).view(1, 3, 1, 1)

    def __call__(s, arrs):
        torch = s.torch
        with torch.no_grad():
            x = torch.from_numpy(np.stack(arrs)).to(s.dev).permute(0, 3, 1, 2).float() / 255
            x = ((x - s.mean) / s.std).half(); out = []
            for m in (s.big, s.small):
                h = m(pixel_values=x).last_hidden_state
                out.append(torch.cat([h[:, 0], h[:, 1:].mean(1)], 1).float().cpu().numpy().astype(np.float16))
        return out


class Teacher:
    """CLIP scores the 12 look-and-feel words for an image (a probability over the words)."""
    def __init__(s, cfg, dev):
        import torch
        from transformers import CLIPModel, CLIPProcessor
        s.torch, s.dev = torch, dev
        s.m = CLIPModel.from_pretrained(cfg["teacher"]).to(dev).eval()
        s.p = CLIPProcessor.from_pretrained(cfg["teacher"])
        s.tx = s.p(text=[f"a photo of a {w} interior surface finish" for w in V.FEELS], return_tensors="pt", padding=True)
        s.tx = {k: v.to(dev) for k, v in s.tx.items()}

    def __call__(s, ims):
        torch = s.torch
        with torch.no_grad():
            px = s.p(images=ims, return_tensors="pt")["pixel_values"].to(s.dev)
            out = s.m(input_ids=s.tx["input_ids"], attention_mask=s.tx["attention_mask"], pixel_values=px)
            return out.logits_per_image.float().softmax(1).cpu().numpy().astype(np.float32)


def featurise(bb, its, n, strength, teacher=None, bs=128):
    import torch
    workers = min(4, os.cpu_count() or 2)
    dl = torch.utils.data.DataLoader(Views(its, n, strength), batch_size=bs, num_workers=workers, collate_fn=lambda b: b)
    Fb, Fs, C, L, I, VW, T = [], [], [], [], [], [], []; t0 = time.time()
    for k, b in enumerate(dl):
        fb, fs = bb([x[0] for x in b]); Fb.append(fb); Fs.append(fs)
        C.append(np.stack([x[1] for x in b])); L.append(np.stack([x[2] for x in b]))
        I.append(np.array([x[3] for x in b])); VW.append(np.array([x[4] for x in b]))
        if teacher is not None:
            v0 = [x for x in b if x[4] == 0]
            if v0: T.append((np.array([x[3] for x in v0]), teacher([Image.fromarray(x[0]) for x in v0])))
        if k % 40 == 0: log(f"  {min((k + 1) * bs, len(dl.dataset))}/{len(dl.dataset)}  {time.time() - t0:.0f}s")
    out = dict(Fb=np.concatenate(Fb), Fs=np.concatenate(Fs), C=np.concatenate(C), L=np.concatenate(L).astype(np.float32),
               I=np.concatenate(I), VIEW=np.concatenate(VW))
    if teacher is not None:
        feel = np.zeros((len(its), len(V.FEELS)), np.float32)
        for ii, pp in T: feel[ii] = pp
        out["feel_item"] = feel
    return out


# ============================================================================ main
def main(smoke=False):
    import torch, torch.nn.functional as Fn
    cfg = dict(SMOKE if smoke else FULL)
    tag = "smoke" if smoke else "v10"
    OUT = f"{WORK}/{'smoke_test' if smoke else 'v10_out'}"; os.makedirs(OUT, exist_ok=True); os.makedirs(CACHE, exist_ok=True)
    random.seed(cfg["seed"]); np.random.seed(cfg["seed"]); torch.manual_seed(cfg["seed"])
    rng = np.random.default_rng(cfg["seed"])
    DEV = "cuda" if torch.cuda.is_available() else "cpu"
    if DEV == "cpu" and not smoke:
        raise SystemExit("No GPU. On Kaggle: right panel > Session options > Accelerator: GPU T4 x2 (or P100).")
    log(f"=== Fitwell {tag} on {DEV} ===")
    check_internet()
    t_start = time.time()

    # ---------------------------------------------------------------- data
    photos = photo_items(cfg, rng)
    lib = library_items(cfg)
    amb = ambientcg_items(cfg)
    woods = [it["path"] for it in amb if it["type"] == "Wood"][:40]
    webgen = website_and_generated_items(cfg, rng, woods)
    items = lib + amb + webgen                                        # materials (not photos) for "find similar"
    for it in items: it["test"] = False; it["group"] = "T:" + it["type"]
    by = {}
    for i, it in enumerate(items): by.setdefault(it["type"], []).append(i)
    for t, ix in by.items():                                          # 15% of the materials kept aside per type
        for i in rng.permutation(ix)[:max(1, int(len(ix) * cfg["holdout"]))]: items[i]["test"] = True
    minc = minc_items(cfg); dtd = dtd_items(cfg)
    log(f"materials {len(items)} | photos {len(photos)} | MINC {len(minc)} | DTD {len(dtd)}")

    # ---------------------------------------------------------------- features (the slow part)
    log("loading DINOv2 and CLIP"); bb = Backbones(cfg, DEV); teacher = Teacher(cfg, DEV)
    sim_items = items + photos                                        # one list; INST indexes into it
    parts = []
    for src_group, n in [([i for i, it in enumerate(sim_items) if it["src"] == "generated"], cfg["views_gen"]),
                         ([i for i, it in enumerate(sim_items) if it["src"] not in ("generated", "photo")], cfg["views"]),
                         ([i for i, it in enumerate(sim_items) if it["src"] == "photo"], cfg["views_photo"])]:
        if not src_group: continue
        log(f"features: {len(src_group)} examples x {n} views")
        f = featurise(bb, [sim_items[i] for i in src_group], n, 1.0, teacher)
        f["I"] = np.array(src_group)[f["I"]]; f["group_index"] = np.array(src_group)
        parts.append(f)
    cat = lambda k: np.concatenate([p[k] for p in parts])
    Fb, Fs, C, L, INST, VIEW = cat("Fb"), cat("Fs"), cat("C"), cat("L"), cat("I"), cat("VIEW")
    FEEL_ITEM = np.zeros((len(sim_items), len(V.FEELS)), np.float32)       # CLIP's look-and-feel scores per example
    for p in parts: FEEL_ITEM[p["group_index"]] = p["feel_item"]
    log(f"features done: {len(Fb)} views, {time.time() - t_start:.0f}s so far")
    aux = {}
    for name, its, n in [("minc", minc, 1), ("dtd", dtd, cfg["dtd_views"])]:
        if its:
            log(f"features: {name} {len(its)} x {n}"); aux[name] = featurise(bb, its, n, 0.3, None)

    # ---------------------------------------------------------------- labels per view
    TYPE = np.array([S.T2I[sim_items[i]["type"]] for i in INST])
    PAT = np.array([sim_items[i]["pattern"] for i in INST]); TEX = np.array([sim_items[i]["texture"] for i in INST])
    gid = {g: k for k, g in enumerate(sorted(set(it["group"] for it in sim_items)))}
    GROUP = np.array([gid[sim_items[i]["group"]] for i in INST])
    TEST = np.array([sim_items[i]["test"] for i in INST]); PHOTO = np.array([sim_items[i]["src"] == "photo" for i in INST])
    inst_type = np.array([S.T2I[it["type"]] for it in sim_items])
    inst_lab = np.zeros((len(sim_items), 3), np.float32)
    for i in np.unique(INST): inst_lab[i] = L[INST == i].mean(0)

    tr_inst = np.array(sorted(set(INST[~TEST])))
    nonphoto_tr = np.array([i for i in tr_inst if sim_items[i]["src"] != "photo"])
    val_inst = rng.permutation(nonphoto_tr)[:max(2, int(len(nonphoto_tr) * cfg["val"]))]
    fit_np = np.setdiff1d(nonphoto_tr, val_inst); fit_ph = np.array([i for i in tr_inst if sim_items[i]["src"] == "photo"])
    fit_all = np.concatenate([fit_np, fit_ph])
    rows_of = {i: np.where(INST == i)[0] for i in fit_all}
    hard = {}
    for i in fit_all:
        other = fit_np[inst_type[fit_np] != inst_type[i]]
        d = np.linalg.norm(inst_lab[other] - inst_lab[i], axis=1); hard[i] = other[np.argsort(d)[:cfg["hard_pool"]]]

    fit_rows = np.isin(INST, fit_all)
    fmu = Fb[fit_rows].astype(np.float32).mean(0); fsd = Fb[fit_rows].astype(np.float32).std(0) + 1e-6
    nb = lambda F: torch.tensor((F.astype(np.float32) - fmu) / fsd)
    Ft, Ct, Lt = nb(Fb), torch.tensor(C), torch.tensor(L)
    Tt, Pt, Xt, Gt = torch.tensor(TYPE), torch.tensor(PAT), torch.tensor(TEX), torch.tensor(GROUP)
    FEELt = torch.tensor(FEEL_ITEM[INST])
    A = {k: dict(F=nb(v["Fb"]), C=torch.tensor(v["C"])) for k, v in aux.items()}
    if "minc" in aux: A["minc"]["y"] = torch.tensor([S.T2I[minc[i]["type"]] for i in aux["minc"]["I"]])
    if "dtd" in aux:
        A["dtd"]["p"] = torch.tensor([dtd[i]["pattern"] for i in aux["dtd"]["I"]])
        A["dtd"]["x"] = torch.tensor([dtd[i]["texture"] for i in aux["dtd"]["I"]])

    cnt = np.bincount(np.concatenate([TYPE[fit_rows], A["minc"]["y"].numpy() if "minc" in A else []]).astype(int), minlength=len(S.TYPES))
    cls_w = torch.tensor((cnt.sum() / (cnt + 50)) ** 0.5, dtype=torch.float32, device=DEV); cls_w /= cls_w.mean()

    def ce(logit, y, w=None):
        m = y >= 0
        return Fn.cross_entropy(logit[m], y[m], weight=w) if m.any() else logit.sum() * 0

    # ---------------------------------------------------------------- train
    Head10 = V.build_head10(); model = Head10(dino_dim=Fb.shape[1]).to(DEV)
    opt = torch.optim.AdamW(model.parameters(), lr=cfg["lr"], weight_decay=cfg["wd"])
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, cfg["lr"], total_steps=cfg["steps"], pct_start=0.05)

    def embed(Fx, Cx, normed=False):
        model.eval(); out = {k: [] for k in ("emb", "type", "pattern", "texture", "feel")}
        with torch.no_grad():
            for k in range(0, len(Fx), 4096):
                f = Fx[k:k + 4096] if normed else nb(Fx[k:k + 4096])
                o = model(f.to(DEV), torch.as_tensor(Cx[k:k + 4096]).to(DEV))
                out["emb"].append(o["emb"].cpu().numpy())
                for h in ("type", "pattern", "texture", "feel"): out[h].append(o[h].softmax(1).cpu().numpy())
        return {k: np.concatenate(v) for k, v in out.items()}

    gal0 = np.where((VIEW == 0) & ~PHOTO)[0]                          # gallery: clean view of every material

    def retrieval(Emb, q, g=gal0):
        top = np.argsort(-(Emb[q] @ Emb[g].T), 1)[:, :5]; gi = INST[g][top]
        r1 = np.mean(gi[:, 0] == INST[q]); r5 = np.mean((gi == INST[q][:, None]).any(1))
        trap = np.mean((np.linalg.norm(L[g][top] - L[q][:, None], axis=2) < 12) & (TYPE[g][top] != TYPE[q][:, None]))
        return r1, r5, trap

    VALQ = np.where(np.isin(INST, val_inst) & (VIEW == 1))[0]
    best, best_state, hist = -1e9, None, []
    log(f"training {cfg['steps']} steps")
    for step in range(cfg["steps"]):
        model.train()
        a = np.random.choice(fit_np, min(cfg["batch"], len(fit_np)), replace=False)
        p = np.random.choice(fit_ph, min(cfg["photo_batch"], len(fit_ph)), replace=False) if len(fit_ph) else np.array([], int)
        base = np.concatenate([a, p])
        hn = np.array([np.random.choice(hard[i]) for i in base[np.random.permutation(len(base))[:cfg["hard"]]]])
        inst = np.concatenate([base, hn]).astype(int)
        r = np.concatenate([np.random.choice(rows_of[i], 2, replace=len(rows_of[i]) < 2) for i in inst])
        f, c = Ft[r].to(DEV), Ct[r].to(DEV)
        f = f + 0.05 * torch.randn_like(f)
        c = c * (torch.rand(len(r), 1, device=DEV) > cfg["colour_dropout"]).float()
        o = model(f, c); e = o["emb"]
        ins = torch.tensor(INST[r], device=DEV); ty = Tt[r].to(DEV); gr = Gt[r].to(DEV); lab = Lt[r].to(DEV)
        same_i = ins[:, None] == ins[None]; same_t = ty[:, None] == ty[None]; same_g = gr[:, None] == gr[None]
        dE = torch.cdist(lab, lab)
        target = torch.where(same_i, torch.ones_like(dE),
                 torch.where(same_g & same_t & torch.tensor(PHOTO[r], device=DEV)[:, None] & torch.tensor(PHOTO[r], device=DEV)[None],
                             0.7 * torch.exp(-dE / 15), torch.where(same_t, 0.5 * torch.exp(-dE / 12), torch.zeros_like(dE))))
        eye = torch.eye(len(r), device=DEV, dtype=torch.bool); target = target.masked_fill(eye, 0)
        target = target / target.sum(1, keepdim=True).clamp_min(1e-6)
        cos = e @ e.T; sim = (cos / cfg["tau"]).masked_fill(eye, -1e4)
        l_sim = -(target * Fn.log_softmax(sim, 1)).sum(1).mean()
        trap_pairs = (~same_t) & (dE < cfg["trap_dE"])
        l_trap = (Fn.relu(cos - cfg["trap_margin"]) ** 2)[trap_pairs].mean() if trap_pairs.any() else cos.sum() * 0
        l_type = ce(o["type"], ty, cls_w)
        l_pat = ce(o["pattern"], Pt[r].to(DEV)); l_tex = ce(o["texture"], Xt[r].to(DEV))
        ft = FEELt[r].to(DEV); has = ft.sum(1) > 0
        l_feel = (ft[has] * (torch.log(ft[has] + 1e-8) - Fn.log_softmax(o["feel"][has], 1))).sum(1).mean() if has.any() else e.sum() * 0
        if "minc" in A:
            m = np.random.choice(len(A["minc"]["F"]), cfg["minc_batch"])
            om = model(A["minc"]["F"][m].to(DEV), A["minc"]["C"][m].to(DEV))
            l_type = 0.5 * l_type + 0.5 * ce(om["type"], A["minc"]["y"][m].to(DEV), cls_w)
        if "dtd" in A:
            m = np.random.choice(len(A["dtd"]["F"]), cfg["dtd_batch"])
            od = model(A["dtd"]["F"][m].to(DEV), A["dtd"]["C"][m].to(DEV))
            l_pat = 0.5 * l_pat + 0.5 * ce(od["pattern"], A["dtd"]["p"][m].to(DEV))
            l_tex = 0.5 * l_tex + 0.5 * ce(od["texture"], A["dtd"]["x"][m].to(DEV))
        loss = (l_sim + cfg["trap_w"] * l_trap + cfg["w_type"] * l_type + cfg["w_pattern"] * l_pat
                + cfg["w_texture"] * l_tex + cfg["w_feel"] * l_feel)
        opt.zero_grad(); loss.backward(); opt.step(); sched.step()
        if (step + 1) % cfg["eval_every"] == 0 or step == cfg["steps"] - 1:
            ev = embed(Ft, C, normed=True); r1, r5, trap = retrieval(ev["emb"], VALQ)
            sc = r5 - 2 * trap; hist.append(dict(step=step + 1, sim=float(l_sim), type=float(l_type), pattern=float(l_pat),
                                                 texture=float(l_tex), feel=float(l_feel), val_r1=r1, val_r5=r5, val_trap=trap))
            log(f"step {step + 1:5d}  similarity {float(l_sim):.3f}  type {float(l_type):.3f}  pattern {float(l_pat):.3f}  "
                f"texture {float(l_tex):.3f}  feel {float(l_feel):.3f}  | check R@5 {r5:.1%}  traps {trap:.1%}" + ("  <- best" if sc > best else ""))
            if sc > best: best, best_state = sc, copy.deepcopy(model.state_dict())
    model.load_state_dict(best_state)
    ev = embed(Ft, C, normed=True); E, P = ev["emb"], ev["type"]

    # ---------------------------------------------------------------- test: v10 against v9 (the model on the Space now)
    v9 = None
    try:
        z9 = f"{CACHE}/v9"
        if not os.path.isdir(z9): zipfile.ZipFile(space_file("fitwell_v9_bundle.zip")).extractall(z9)
        hp = glob.glob(f"{z9}/**/v9_head.pt", recursive=True)[0]
        ck = torch.load(hp, map_location="cpu", weights_only=False)
        m9 = S.build_head()(); m9.load_state_dict(ck["state"]); m9.eval()
        with torch.no_grad():
            e9, l9 = [], []
            for k in range(0, len(Fs), 4096):
                a_, b_ = m9(torch.tensor(((Fs[k:k + 4096].astype(np.float32) - np.asarray(ck["fmu"], np.float32)) / np.asarray(ck["fsd"], np.float32)).astype(np.float32)), torch.tensor(C[k:k + 4096]))
                e9.append(a_.numpy()); l9.append(b_.softmax(1).numpy())
        v9 = dict(E=np.concatenate(e9), P=np.concatenate(l9))
    except Exception as ex:
        log("v9 comparison skipped:", str(ex)[:200])

    res = {}
    Q = np.where(TEST & ~PHOTO & (VIEW == 1))[0]                    # a new photo of each held-out material
    old = TYPE[Q] < 13
    def lib_scores(Emb, Pr):
        r1, r5, trap = retrieval(Emb, Q); tp = Pr[Q].argmax(1)
        return dict(r1=r1, r5=r5, trap=trap, type=np.mean(tp == TYPE[Q]),
                    type_new=float(np.mean(tp[~old] == TYPE[Q][~old])) if (~old).any() else None)
    res["library_v10"] = lib_scores(E, P)
    if v9: res["library_v9"] = lib_scores(v9["E"], v9["P"])

    # real photos the model never saw: is the right kind of material in the top 5 among the training photos?
    qp = np.where(TEST & PHOTO)[0]; gp = np.where(~TEST & PHOTO & (VIEW == 0))[0]
    def photo_scores(Emb, Pr, Pp=None, Px=None):
        out = dict(n=int(len(np.unique(INST[qp]))))
        if len(gp):
            top = np.argsort(-(Emb[qp] @ Emb[gp].T), 1)[:, :5]; gg = GROUP[gp][top]
            out["same_kind_top1"] = float(np.mean(gg[:, 0] == GROUP[qp])); out["same_kind_top5"] = float(np.mean((gg == GROUP[qp][:, None]).any(1)))
            out["colour_traps_top5"] = float(np.mean((np.linalg.norm(L[gp][top] - L[qp][:, None], axis=2) < 12) & (TYPE[gp][top] != TYPE[qp][:, None])))
        out["type"] = float(np.mean(Pr[qp].argmax(1) == TYPE[qp]))
        for name, Pz, Y in [("pattern", Pp, PAT), ("texture", Px, TEX)]:
            if Pz is not None:
                m = Y[qp] >= 0; out[name] = float(np.mean(Pz[qp][m].argmax(1) == Y[qp][m])) if m.any() else None
        return out
    res["photos_v10"] = photo_scores(E, P, ev["pattern"], ev["texture"])
    if v9: res["photos_v9"] = photo_scores(v9["E"], v9["P"])

    per_folder = {}
    for g_name in sorted(set(sim_items[i]["group"] for i in INST[qp])):
        m = np.array([sim_items[i]["group"] == g_name for i in INST[qp]])
        per_folder[g_name] = dict(v10=float(np.mean(P[qp][m].argmax(1) == TYPE[qp][m])),
                                  v9=float(np.mean(v9["P"][qp][m].argmax(1) == TYPE[qp][m])) if v9 else None,
                                  pattern=V.PATTERNS[int(np.bincount(ev["pattern"][qp][m].argmax(1)).argmax())])
    res["per_folder_type"] = per_folder

    # ---------------------------------------------------------------- report
    pct = lambda x: "-" if x is None else f"{x:.0%}"
    lines = [f"# Fitwell {tag} results", "", f"Run took {(time.time() - t_start) / 60:.0f} min. Data: {len(items)} materials, "
             f"{len(photos)} team photos, {len(minc)} MINC, {len(dtd)} DTD.", "",
             "## Library materials kept aside (a new photo of each)", "", "| | v9 (now on the Space) | v10 |", "|---|---|---|"]
    lv9, lv10 = res.get("library_v9", {}), res["library_v10"]
    for k, n in [("r1", "Right material 1st"), ("r5", "Right material in top 5"), ("type", "Type right"),
                 ("type_new", "Type right, 4 new types"), ("trap", "Colour traps in top 5 (lower is better)")]:
        lines.append(f"| {n} | {pct(lv9.get(k))} | {pct(lv10.get(k))} |")
    pv9, pv10 = res.get("photos_v9", {}), res["photos_v10"]
    lines += ["", f"## The team's photos kept aside ({pv10['n']} real photos the model never saw)", "",
              "| | v9 | v10 |", "|---|---|---|"]
    for k, n in [("type", "Type right"), ("same_kind_top1", "Same kind of material 1st"), ("same_kind_top5", "Same kind in top 5"),
                 ("colour_traps_top5", "Colour traps in top 5 (lower is better)"), ("pattern", "Pattern right"), ("texture", "Texture right")]:
        lines.append(f"| {n} | {pct(pv9.get(k))} | {pct(pv10.get(k))} |")
    lines += ["", "## Type right, per photo folder", "", "| Folder | v9 | v10 | v10 pattern (most common) |", "|---|---|---|---|"]
    for g_name, d in per_folder.items(): lines.append(f"| {g_name} | {pct(d['v9'])} | {pct(d['v10'])} | {d['pattern']} |")
    report = "\n".join(lines); print("\n" + report + "\n", flush=True)
    open(f"{OUT}/report.md", "w").write(report)
    json.dump(dict(results=res, history=hist, cfg=cfg), open(f"{OUT}/metrics.json", "w"), indent=1, default=float)

    # ---------------------------------------------------------------- bundle for the Space (no team photos inside)
    keep = [i for i, it in enumerate(sim_items) if it["src"] in ("lib", "ambientcg", "fitwell")]
    lib_order = sorted([i for i in keep if sim_items[i]["src"] == "lib"], key=lambda i: sim_items[i]["lib_index"])
    extra = [i for i in keep if sim_items[i]["src"] != "lib"]; order = lib_order + extra
    def avg(key, i):
        v = ev[key][INST == i].mean(0) if key != "emb" else E[INST == i].mean(0)
        return v / np.linalg.norm(v) if key == "emb" else v
    B = f"{OUT}/bundle"; os.makedirs(f"{B}/thumbs_extra", exist_ok=True)
    extra_pass = []
    for n, i in enumerate(extra):
        it = sim_items[i]; im = Image.open(it["path"]).convert("RGB"); im.thumbnail((256, 256)); im.save(f"{B}/thumbs_extra/{n}.jpg", quality=88)
        extra_pass.append(dict(name=it["name"], category=it["type"], source="ambientCG" if it["src"] == "ambientcg" else "Fitwell library",
                               license="CC0", url=it.get("url", "https://fitwell-ai-web.onrender.com")))
    np.savez(f"{B}/v10_index.npz", E=np.stack([avg("emb", i) for i in order]).astype(np.float32),
             TYPE=np.array([sim_items[i]["type"] for i in order]), LAB=np.stack([inst_lab[i] for i in order]).astype(np.float32),
             LIB=np.array([sim_items[i].get("lib_index", -1) for i in order]),
             PATTERN=np.stack([avg("pattern", i) for i in order]).astype(np.float16),
             TEXTURE=np.stack([avg("texture", i) for i in order]).astype(np.float16),
             FEEL=np.stack([avg("feel", i) for i in order]).astype(np.float16))
    json.dump(extra_pass, open(f"{B}/passports_extra.json", "w"))
    torch.save(dict(state=model.state_dict(), fmu=fmu, fsd=fsd, backbone=cfg["backbone"], types=S.TYPES, patterns=V.PATTERNS,
                    textures=V.TEXTURES, feels=V.FEELS, cfg=cfg, results=res), f"{B}/v10_head.pt")
    shutil.copy(f"{OUT}/report.md", f"{B}/report.md")
    name = f"{WORK}/fitwell_{tag}_bundle"
    shutil.make_archive(name, "zip", B)
    log(f"done in {(time.time() - t_start) / 60:.0f} min -> {name}.zip ({os.path.getsize(name + '.zip') // 1_000_000} MB)")
    if smoke: log("Smoke test passed: every step works. The real run starts now.")
    return res
