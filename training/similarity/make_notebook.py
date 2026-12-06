"""Writes fitwell_v9_similarity.ipynb (run: python training/similarity/make_notebook.py).
The cells are kept here as plain Python so they can be read and diffed."""
import json, pathlib

CELLS = []
def md(s): CELLS.append(("markdown", s.strip("\n")))
def code(s): CELLS.append(("code", s.strip("\n")))

md(r"""
# Fitwell v9: one learned similarity for material type + texture + colour

**What this trains.** One embedding where two materials are close only when they are the same *type*, have the same *texture* and the same *colour*:

| Pair | Target |
|---|---|
| same material, different photo (scale, angle, light, blur, JPEG) | very similar |
| same type, close colour | partly similar (more the closer the colour) |
| same colour, **different type** | not similar (mined on purpose as hard negatives) |

17 types: the 13 of v8 plus **Terrazzo, Zellige, Microcement, Wall panel**.

**How to run.** Runtime → Change runtime type → **T4 GPU**. Then Runtime → **Run all**. About 1–2 hours (most of it is downloading and cutting views).
At the end it downloads **`fitwell_v9_bundle.zip`**. Upload that one file to the Hugging Face Space (Files → Contribute → Upload files). The Space then switches to v9 by itself; without the file it keeps v8.

Nothing here needs a password or token: all data is public (CC0 textures, MINC-2500, the Fitwell Space files).
""")

code(r"""
# 1. Setup
!nvidia-smi -L || echo "No GPU: Runtime > Change runtime type > T4 GPU"
!pip -q install transformers huggingface_hub   # already on Colab; installs only if missing
!rm -rf /content/fw && git clone -q --depth 1 https://github.com/fitwell-team/Fitwell-AI.git /content/fw
import sys, os, json, zipfile, io, re, time, random, glob, urllib.request, shutil
sys.path.insert(0, '/content/fw/model-server')
import numpy as np, torch, torch.nn.functional as Fn
from PIL import Image
import similarity as S

CFG = dict(
    views_per_texture=10,     # different 'photos' of each texture
    gen_per_new_type=250,     # generated examples for each new type (terrazzo, zellige, microcement, wall panel)
    ambientcg_per_category=45,
    use_minc=True,            # real room photos (MINC-2500) to teach the type on real photos
    minc_per_class=900,
    steps=4000, batch_instances=192, hard_negatives=64, minc_batch=128,
    tau=0.07, lr=1e-3, seed=7, holdout=0.15)
random.seed(CFG['seed']); np.random.seed(CFG['seed']); torch.manual_seed(CFG['seed'])
DEV = 'cuda' if torch.cuda.is_available() else 'cpu'
OUT = '/content/out'; os.makedirs(OUT, exist_ok=True)
print('device', DEV, '| types', S.TYPES)
""")

md("## 2. Data\nEvery example becomes an *instance* (one material) with a type. Each instance is later cut into several views.")

code(r"""
# 2a. The 3,246 CC0 materials already in the Fitwell library (from the Space), relabelled where the name says terrazzo, zellige, ...
from huggingface_hub import hf_hub_download
SPACE = 'HetaKalyani/fitwell-model-server'
get = lambda f: hf_hub_download(SPACE, f, repo_type='space', local_dir='/content/space')
npz = np.load(get('fitwell_index.npz'), allow_pickle=True); passports = json.load(open(get('passports.json')))
get('fitwell_head_state.pt')
zipfile.ZipFile(get('thumbs.zip')).extractall('/content/space/thumbs')
TH = '/content/space/thumbs';
if os.path.isdir(f'{TH}/thumbs'): TH = f'{TH}/thumbs'
ylib = npz['ylib'].astype(str)
def ptext(p): return ' '.join(str(v) for v in (p.values() if isinstance(p, dict) else [p]) if isinstance(v, str))
items = []   # dict(src, path, type, name, lib_index)
moved = {}
for i, (t, p) in enumerate(zip(ylib, passports)):
    name = p.get('name', '') if isinstance(p, dict) else str(p)
    nt = S.relabel(name, t, ptext(p))
    if nt is None: continue
    if nt != t: moved[nt] = moved.get(nt, 0) + 1
    items.append(dict(src='lib', path=f'{TH}/{i}.jpg', type=nt, name=name, lib_index=i))
print(len(items), 'library materials; moved to new types:', moved)
print('thumb size', Image.open(items[0]['path']).size)
""")

code(r"""
# 2b. ambientCG (CC0) textures, 1K, more examples for building types and real terrazzo / wall panels
AMB = {'Terrazzo': 'Terrazzo', 'Tiles': 'Ceramic', 'Concrete': 'Concrete', 'Plaster': 'Plaster', 'PaintedPlaster': 'Plaster',
       'Marble': 'Marble', 'Travertine': 'Stone', 'PavingStones': 'Stone', 'Wood': 'Wood', 'WoodFloor': 'Wood',
       'Planks': 'Wood', 'WoodSiding': 'Wall panel', 'Bricks': 'Terracotta'}
os.makedirs('/content/amb', exist_ok=True); amb_n = {}
def fetch(url, timeout=60):
    req = urllib.request.Request(url, headers={'User-Agent': 'Fitwell-training/1.0 (IAAC student project)'})
    return urllib.request.urlopen(req, timeout=timeout).read()
for cat, t in AMB.items():
    try:
        js = json.loads(fetch(f'https://ambientcg.com/api/v2/full_json?type=Material&category={cat}&limit={CFG["ambientcg_per_category"]}&sort=Popular'))
        ids = [a['assetId'] for a in js.get('foundAssets', [])]
    except Exception as e:
        print('ambientCG list failed for', cat, '-', e, '-> trying the usual ids'); ids = []
    if not ids: ids = [f'{cat}{n:03d}' for n in range(1, CFG['ambientcg_per_category'] + 1)]
    for aid in ids:
        dst = f'/content/amb/{aid}.jpg'
        if not os.path.exists(dst):
            try:
                z = zipfile.ZipFile(io.BytesIO(fetch(f'https://ambientcg.com/get?file={aid}_1K-JPG.zip', 120)))
                col = [n for n in z.namelist() if re.search(r'_Color\.(jpg|png)$', n)]
                if not col: continue
                Image.open(io.BytesIO(z.read(col[0]))).convert('RGB').save(dst, quality=92)
            except Exception as e:
                print('  fail', aid, str(e)[:80]); continue
        tt = S.relabel(aid, t)
        items.append(dict(src='ambientcg', path=dst, type=tt, name=aid, url=f'https://ambientcg.com/view?id={aid}'))
        amb_n[tt] = amb_n.get(tt, 0) + 1
print('ambientCG:', amb_n)
""")

code(r"""
# 2c. The 43 Fitwell library textures (website), and generated examples for the 4 new types
FWCAT = {'wood': 'Wood', 'terrazzo': 'Terrazzo', 'marble': 'Marble', 'tile': 'Ceramic', 'terracotta': 'Terracotta',
         'brick': 'Terracotta', 'plaster': 'Plaster', 'concrete': 'Concrete', 'panel': 'Wall panel'}
for m in json.load(open('/content/fw/docs/materials/materials.json')):
    t = S.relabel(m['name'], FWCAT[m['category']])
    items.append(dict(src='fitwell', path='/content/fw/docs/materials/' + m['file'], type=t, name=m['name']))
rng = np.random.default_rng(CFG['seed']); os.makedirs('/content/gen', exist_ok=True)
woods = [it['path'] for it in items if it['type'] == 'Wood' and it['src'] != 'lib'][:40]
for t, g in S.GENERATORS.items():
    for k in range(CFG['gen_per_new_type']):
        im = g(rng, 512, Image.open(random.choice(woods))) if t == 'Wall panel' and woods else g(rng, 512)
        p = f'/content/gen/{t.replace(" ", "_")}_{k}.jpg'; im.save(p, quality=92)
        items.append(dict(src='generated', path=p, type=t, name=f'{t} (generated {k})'))
from collections import Counter
print(Counter(it['type'] for it in items))
""")

code(r"""
# 2d. MINC-2500: real photos of surfaces in rooms, only to teach the type (not for the match index)
MINC = {'brick': 'Terracotta', 'ceramic': 'Ceramic', 'tile': 'Ceramic', 'fabric': 'Fabric', 'carpet': 'Fabric', 'leather': 'Leather',
        'metal': 'Metal', 'painted': 'Plaster', 'plastic': 'Plastic', 'polishedstone': 'Marble', 'stone': 'Stone', 'wood': 'Wood'}
minc = []
if CFG['use_minc']:
    if not os.path.isdir('/content/minc-2500'):
        import subprocess
        r = subprocess.run('wget -q -O /content/minc.tar.gz http://opensurfaces.cs.cornell.edu/static/minc/minc-2500.tar.gz && tar -xzf /content/minc.tar.gz -C /content && rm /content/minc.tar.gz', shell=True)
        if r.returncode: print('MINC download failed: training goes on without real-room photos')
    for cls, t in MINC.items():
        fs = sorted(glob.glob(f'/content/minc-2500/images/{cls}/*.jpg')); random.shuffle(fs)
        minc += [dict(src='minc', path=f, type=t, name=f'MINC {cls}') for f in fs[:CFG['minc_per_class']]]
print(len(minc), 'MINC photos')
""")

code(r"""
# 2e. Hold out 15% of the materials (per type) to test on materials the model never saw
rng = np.random.default_rng(CFG['seed'])
for it in items: it['test'] = False
by = {}
for i, it in enumerate(items): by.setdefault(it['type'], []).append(i)
for t, ix in by.items():
    for i in rng.permutation(ix)[:max(1, int(len(ix) * CFG['holdout']))]: items[i]['test'] = True
print('train', sum(not i['test'] for i in items), '| test', sum(i['test'] for i in items))
""")

md("## 3. Features\nDINOv2-small (frozen) + 20 colour numbers for every view. The heavy part; it runs once.")

code(r"""
from transformers import AutoModel
import torchvision.transforms as T
dino = AutoModel.from_pretrained('facebook/dinov2-small').to(DEV).eval().half()
norm = T.Compose([T.ToTensor(), T.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])])

@torch.no_grad()
def dino_feats(crops):
    x = torch.stack([norm(c) for c in crops]).to(DEV).half()
    h = dino(pixel_values=x).last_hidden_state
    return torch.cat([h[:, 0], h[:, 1:].mean(1)], 1).float().cpu().numpy()

class Views(torch.utils.data.Dataset):
    def __init__(s, its, n, strength): s.its, s.n, s.st = its, n, strength
    def __len__(s): return len(s.its) * s.n
    def __getitem__(s, k):
        i, v = divmod(k, s.n); rng = np.random.default_rng(k * 7919 + 1)
        im = Image.open(s.its[i]['path']).convert('RGB')
        if v == 0 and s.n > 1:          # view 0: a clean centre crop, like the server's 'single' mode
            w, h = im.size; z = int(min(w, h) * 0.6); im = im.crop(((w - z) // 2, (h - z) // 2, (w + z) // 2, (h + z) // 2)).resize((224, 224))
        else: im = S.view(im, rng, 224, s.st)
        return np.asarray(im), S.colour_feats(im), S.lab_mean(im), i

def featurise(its, n, strength):
    dl = torch.utils.data.DataLoader(Views(its, n, strength), batch_size=128, num_workers=2, collate_fn=lambda b: b)
    F, C, L, I = [], [], [], []; t0 = time.time()
    for k, b in enumerate(dl):
        F.append(dino_feats([Image.fromarray(x[0]) for x in b])); C.append(np.stack([x[1] for x in b]))
        L.append(np.stack([x[2] for x in b])); I.append(np.array([x[3] for x in b]))
        if k % 50 == 0: print(f'  {k * 128}/{len(dl.dataset)}  {time.time() - t0:.0f}s')
    return np.concatenate(F).astype(np.float16), np.concatenate(C), np.concatenate(L).astype(np.float32), np.concatenate(I)

V = CFG['views_per_texture']
F, C, L, INST = featurise(items, V, 1.0)
VIEW = np.tile(np.arange(V), len(items))
TYPE = np.array([S.T2I[items[i]['type']] for i in INST]); TEST = np.array([items[i]['test'] for i in INST])
if minc:
    Fm, Cm, Lm, Im = featurise(minc, 1, 0.3); Tm = np.array([S.T2I[m['type']] for m in minc])
np.savez(f'{OUT}/features.npz', F=F, C=C, L=L, INST=INST)
print(F.shape, 'views')
""")

md("## 4. Train\nSoft contrastive loss: each view should find its own material first, then same-type materials of close colour; different types are pushed away even when the colour is the same.")

code(r"""
SimHead = S.build_head()
model = SimHead().to(DEV)
ftr = ~TEST
fmu = F[ftr].astype(np.float32).mean(0); fsd = F[ftr].astype(np.float32).std(0) + 1e-6
Ft = torch.tensor((F.astype(np.float32) - fmu) / fsd); Ct = torch.tensor(C); Lt = torch.tensor(L); Tt = torch.tensor(TYPE)
if minc: Fmt = torch.tensor((Fm.astype(np.float32) - fmu) / fsd); Cmt = torch.tensor(Cm); Tmt = torch.tensor(Tm)

train_inst = np.array(sorted(set(INST[ftr]))); inst_type = np.array([S.T2I[it['type']] for it in items])
inst_lab = np.stack([L[INST == i].mean(0) for i in range(len(items))])
rows_of = {i: np.where(INST == i)[0] for i in train_inst}
# hard negatives: for each material, the 5 closest-colour materials of another type
hard = {}
for i in train_inst:
    other = train_inst[inst_type[train_inst] != inst_type[i]]
    d = np.linalg.norm(inst_lab[other] - inst_lab[i], axis=1); hard[i] = other[np.argsort(d)[:5]]
cnt = np.bincount(np.concatenate([TYPE[ftr], Tm if minc else []]).astype(int), minlength=len(S.TYPES))
cls_w = torch.tensor((cnt.sum() / (cnt + 50)) ** 0.5, dtype=torch.float32, device=DEV); cls_w /= cls_w.mean()

def batch():
    a = np.random.choice(train_inst, CFG['batch_instances'], replace=False)
    hn = np.array([np.random.choice(hard[i]) for i in a[:CFG['hard_negatives']]])
    inst = np.concatenate([a, hn]); rows = np.concatenate([np.random.choice(rows_of[i], 2, replace=False) for i in inst])
    return rows

opt = torch.optim.AdamW(model.parameters(), lr=CFG['lr'], weight_decay=1e-4)
sched = torch.optim.lr_scheduler.OneCycleLR(opt, CFG['lr'], total_steps=CFG['steps'], pct_start=0.05)
log = []
for step in range(CFG['steps']):
    model.train(); r = batch()
    f, c = Ft[r].to(DEV), Ct[r].to(DEV); f = f + 0.05 * torch.randn_like(f)
    e, logit = model(f, c)
    ins = torch.tensor(INST[r], device=DEV); ty = Tt[r].to(DEV); lab = Lt[r].to(DEV)
    same_i = ins[:, None] == ins[None]; same_t = ty[:, None] == ty[None]
    dE = torch.cdist(lab, lab)
    target = torch.where(same_i, torch.ones_like(dE), torch.where(same_t, 0.5 * torch.exp(-dE / 12), torch.zeros_like(dE)))
    eye = torch.eye(len(r), device=DEV, dtype=torch.bool); target = target.masked_fill(eye, 0)
    target = target / target.sum(1, keepdim=True)
    sim = (e @ e.T / CFG['tau']).masked_fill(eye, -1e4)
    l_sim = -(target * Fn.log_softmax(sim, 1)).sum(1).mean()
    l_cls = Fn.cross_entropy(logit, ty, weight=cls_w)
    if minc:
        m = np.random.choice(len(Fm), CFG['minc_batch']); _, lm = model(Fmt[m].to(DEV), Cmt[m].to(DEV))
        l_cls = 0.5 * l_cls + 0.5 * Fn.cross_entropy(lm, Tmt[m].to(DEV), weight=cls_w)
    loss = l_sim + 0.5 * l_cls
    opt.zero_grad(); loss.backward(); opt.step(); sched.step()
    if step % 250 == 0 or step == CFG['steps'] - 1:
        log.append((step, float(l_sim), float(l_cls))); print(f'step {step:5d}  similarity {float(l_sim):.3f}  type {float(l_cls):.3f}')
""")

md("## 5. Test on materials it never saw: v9 against v8\n- **Same material found**: a new photo of a held-out material, does its own material come first (R@1) / in the top 5 (R@5)?\n- **Type right**: share of held-out photos with the right type.\n- **Colour traps**: of the top 5, how many have the same colour but a *different* type (lower is better).")

code(r"""
import torch.nn as nn
@torch.no_grad()
def embed(Fx, Cx):
    model.eval(); out_e, out_p = [], []
    for k in range(0, len(Fx), 4096):
        e, lg = model(torch.tensor((Fx[k:k+4096].astype(np.float32) - fmu) / fsd, device=DEV), torch.tensor(Cx[k:k+4096], device=DEV))
        out_e.append(e.cpu().numpy()); out_p.append(lg.softmax(1).cpu().numpy())
    return np.concatenate(out_e), np.concatenate(out_p)
E, P = embed(F, C)

# v8 (the model on the Space now): Fitwell head + DINOv2 hybrid
class Head8(nn.Module):
    def __init__(s):
        super().__init__(); s.enc = nn.Sequential(nn.Linear(768, 256), nn.ReLU(), nn.Linear(256, 32)); s.dec = nn.Sequential(nn.Linear(32, 256), nn.ReLU(), nn.Linear(256, 768))
h8 = Head8(); h8.load_state_dict(torch.load('/content/space/fitwell_head_state.pt', map_location='cpu')); h8.eval()
with torch.no_grad(): z8 = Fn.normalize(h8.enc(torch.tensor((F.astype(np.float32) - npz['mu']) / npz['sd'], dtype=torch.float32)), dim=1).numpy()
raw = F.astype(np.float32) / np.linalg.norm(F.astype(np.float32), axis=1, keepdims=True)
E8 = np.concatenate([np.sqrt(.5) * z8, np.sqrt(.5) * raw], 1)
TZ, TY = npz['TZ'].astype(np.float32), npz['TY'].astype(str)
def type8(z):   # v8 type vote over its 15 nearest training examples
    s = z @ TZ.T; out = []
    for row in s:
        v, c = np.unique(TY[np.argpartition(-row, 15)[:15]], return_counts=True); out.append(str(v[c.argmax()]))
    return np.array(out)

Q = np.where(TEST & (VIEW == 1))[0]                           # one new photo of each held-out material
def evaluate(Emb, name, types_pred):
    q = Q
    g = np.where(VIEW == 0)[0]                                  # gallery: clean view of every material (train + test)
    S_ = Emb[q] @ Emb[g].T; top = np.argsort(-S_, 1)[:, :5]
    gi = INST[g][top]; r1 = np.mean(gi[:, 0] == INST[q]); r5 = np.mean((gi == INST[q][:, None]).any(1))
    gt, gl = TYPE[g][top], L[g][top]
    trap = np.mean((np.linalg.norm(gl - L[q][:, None], axis=2) < 12) & (gt != TYPE[q][:, None]))
    tp = types_pred; tacc = np.mean(tp == TYPE[q]); old = TYPE[q] < 13
    tnew = np.mean(tp[~old] == TYPE[q][~old]) if (~old).any() else float('nan')
    print(f'{name}:  same material R@1 {r1:.1%}  R@5 {r5:.1%} | type right {tacc:.1%} (13 old types {np.mean(tp[old] == TYPE[q][old]):.1%}, 4 new {tnew:.1%}) | colour traps in top 5 {trap:.1%}')
    return dict(r1=r1, r5=r5, type=tacc, type_new=tnew, trap=trap)

res9 = evaluate(E, 'v9', P[Q].argmax(1))
t8 = np.array([S.T2I.get(t, -1) for t in type8(z8[Q])])
res8 = evaluate(E8, 'v8', t8)
json.dump(dict(v9=res9, v8=res8, cfg=CFG, log=log), open(f'{OUT}/metrics.json', 'w'), indent=1)
""")

code(r"""
# Per-type: where v9 still mixes types up (held-out photos)
from sklearn.metrics import confusion_matrix
q = np.where(TEST & (VIEW >= 1))[0]; cm = confusion_matrix(TYPE[q], P[q].argmax(1), labels=range(len(S.TYPES)))
for i, t in enumerate(S.TYPES):
    if cm[i].sum(): print(f'{t:12s} {cm[i, i] / cm[i].sum():6.1%}  mostly confused with: ' + ', '.join(f'{S.TYPES[j]} {cm[i, j]}' for j in np.argsort(-cm[i])[:4] if j != i and cm[i, j]))
""")

code(r"""
# Real photos: the 7 samples on the Fitwell building-materials moodboard (they are not in the training data)
board = Image.open('/content/fw/docs/samples/moodboard_materials.jpg').convert('RGB'); k = 1500 / 800
BOX = [((60, 70, 320, 240), 'Wood'), ((390, 50, 545, 210), 'Stone'), ((605, 85, 750, 280), 'Concrete'), ((95, 310, 245, 460), 'Terracotta'),
       ((290, 310, 415, 435), 'Zellige'), ((470, 280, 585, 440), 'Ceramic'), ((640, 330, 750, 505), 'Wall panel')]
crops = [board.crop(tuple(int(v * k) for v in b)).resize((224, 224)) for b, _ in BOX]
Fq = dino_feats(crops); Cq = np.stack([S.colour_feats(c) for c in crops]); Eq, Pq = embed(Fq, Cq)
z8q = Fn.normalize(h8.enc(torch.tensor((Fq - npz['mu']) / npz['sd'], dtype=torch.float32)), dim=1).detach().numpy()
g = np.where(VIEW == 0)[0]
for (b, truth), e, p, t8_ in zip(BOX, Eq, Pq, type8(z8q)):
    top = g[np.argsort(-(E[g] @ e))[:3]]
    print(f'{truth:11s} v9: {S.TYPES[p.argmax()]:11s} ({p.max():.0%}) | v8: {t8_:10s} | v9 top 3: ' + '; '.join(f"{items[INST[i]]['name'][:28]} ({items[INST[i]]['type']})" for i in top))
""")

md("## 6. Export the bundle for the Space\nThe match index holds the library materials, the ambientCG textures and the 43 Fitwell textures (not the generated ones, which are not real products). Each is the average of its views.")

code(r"""
keep = [i for i, it in enumerate(items) if it['src'] in ('lib', 'ambientcg', 'fitwell')]
lib_rows = {}
for i in keep:
    e = E[INST == i].mean(0); lib_rows[i] = e / np.linalg.norm(e)
lib = sorted([i for i in keep if items[i]['src'] == 'lib'], key=lambda i: items[i]['lib_index'])
extra = [i for i in keep if items[i]['src'] != 'lib']
order = lib + extra
IDX = np.stack([lib_rows[i] for i in order]).astype(np.float32)
ITYPE = np.array([items[i]['type'] for i in order]); ILAB = np.stack([inst_lab[i] for i in order]).astype(np.float32)
ILIB = np.array([items[i].get('lib_index', -1) for i in order])
os.makedirs(f'{OUT}/bundle/thumbs_extra', exist_ok=True); extra_pass = []
for n, i in enumerate(extra):
    it = items[i]; im = Image.open(it['path']).convert('RGB'); im.thumbnail((256, 256)); im.save(f'{OUT}/bundle/thumbs_extra/{n}.jpg', quality=88)
    extra_pass.append(dict(name=it['name'], category=it['type'], source='ambientCG' if it['src'] == 'ambientcg' else 'Fitwell library',
                           license='CC0', url=it.get('url', 'https://fitwell-ai-web.onrender.com')))
np.savez(f'{OUT}/bundle/v9_index.npz', E=IDX, TYPE=ITYPE, LAB=ILAB, LIB=ILIB)
json.dump(extra_pass, open(f'{OUT}/bundle/passports_extra.json', 'w'))
torch.save(dict(state=model.state_dict(), fmu=fmu, fsd=fsd, types=S.TYPES, cfg=CFG, metrics=dict(v9=res9, v8=res8)), f'{OUT}/bundle/v9_head.pt')
shutil.make_archive('/content/fitwell_v9_bundle', 'zip', f'{OUT}/bundle')
print('bundle', os.path.getsize('/content/fitwell_v9_bundle.zip') // 1_000_000, 'MB:', len(lib), 'library +', len(extra), 'extra materials')
try:
    from google.colab import files; files.download('/content/fitwell_v9_bundle.zip')
except Exception: print('Download /content/fitwell_v9_bundle.zip from the Files panel')
""")


def build():
    nb = {"nbformat": 4, "nbformat_minor": 5,
          "metadata": {"accelerator": "GPU", "colab": {"provenance": [], "gpuType": "T4"},
                       "kernelspec": {"name": "python3", "display_name": "Python 3"}, "language_info": {"name": "python"}},
          "cells": []}
    for k, (kind, src) in enumerate(CELLS):
        cell = {"cell_type": kind, "metadata": {}, "source": src.splitlines(keepends=True), "id": f"c{k}"}
        if kind == "code": cell.update(execution_count=None, outputs=[])
        nb["cells"].append(cell)
    p = pathlib.Path(__file__).with_name("fitwell_v9_similarity.ipynb")
    p.write_text(json.dumps(nb, indent=1)); print("wrote", p)


if __name__ == "__main__":
    build()
