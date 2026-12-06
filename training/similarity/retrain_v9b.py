# Fitwell v9b: the same model, trained harder against "same colour, different material".
# Runs inside the v9 notebook after sections 1-5 (it reuses the features already computed):
#     !cd /content/fw && git pull -q
#     %run -i /content/fw/training/similarity/retrain_v9b.py
# Changes from v9:
#   1. a penalty whenever two materials of different types with close colour (ΔE < 15) come out similar
#   2. twice as many colour hard negatives per batch, from the 8 closest colours of another type
#   3. colour features dropped 20% of the time, so texture and type have to carry the match
#   4. a validation set (10% of the training materials) picks the best checkpoint on R@5 and colour traps
import copy
B = dict(steps=5000, hard_negatives=128, hard_pool=8, trap_dE=15.0, trap_margin=0.2, trap_weight=2.0,
         colour_dropout=0.2, eval_every=500, val=0.10)
rng = np.random.default_rng(CFG['seed'] + 1)

# validation materials, taken from the training materials
tr_inst = np.array(sorted(set(INST[~TEST])))
val_inst = []
for t in range(len(S.TYPES)):
    ix = tr_inst[inst_type[tr_inst] == t]
    if len(ix) > 4: val_inst += list(rng.permutation(ix)[:max(1, int(len(ix) * B['val']))])
val_inst = np.array(sorted(val_inst)); VAL = np.isin(INST, val_inst)
fit_inst = np.array([i for i in tr_inst if i not in set(val_inst)])
rows_fit = {i: np.where(INST == i)[0] for i in fit_inst}
hardB = {}
for i in fit_inst:
    other = fit_inst[inst_type[fit_inst] != inst_type[i]]
    hardB[i] = other[np.argsort(np.linalg.norm(inst_lab[other] - inst_lab[i], axis=1))[:B['hard_pool']]]
print(f"fit {len(fit_inst)} materials, validation {len(val_inst)}, test {len(set(INST[TEST]))}")

model = SimHead().to(DEV)
opt = torch.optim.AdamW(model.parameters(), lr=CFG['lr'], weight_decay=1e-4)
sched = torch.optim.lr_scheduler.OneCycleLR(opt, CFG['lr'], total_steps=B['steps'], pct_start=0.05)

@torch.no_grad()
def embed_b(Fx, Cx):
    model.eval(); oe, op = [], []
    for k in range(0, len(Fx), 4096):
        e, lg = model(torch.tensor((Fx[k:k+4096].astype(np.float32) - fmu) / fsd, device=DEV), torch.tensor(Cx[k:k+4096], device=DEV))
        oe.append(e.cpu().numpy()); op.append(lg.softmax(1).cpu().numpy())
    return np.concatenate(oe), np.concatenate(op)

def scores(Emb, qmask):
    q = np.where(qmask & (VIEW == 1))[0]; g = np.where(VIEW == 0)[0]
    top = np.argsort(-(Emb[q] @ Emb[g].T), 1)[:, :5]; gi = INST[g][top]
    r5 = np.mean((gi == INST[q][:, None]).any(1)); r1 = np.mean(gi[:, 0] == INST[q])
    trap = np.mean((np.linalg.norm(L[g][top] - L[q][:, None], axis=2) < 12) & (TYPE[g][top] != TYPE[q][:, None]))
    return r1, r5, trap

best, best_state = -1e9, None
for step in range(B['steps']):
    model.train()
    a = np.random.choice(fit_inst, CFG['batch_instances'], replace=False)
    hn = np.array([np.random.choice(hardB[i]) for i in a[:B['hard_negatives']]])
    inst = np.concatenate([a, hn]); r = np.concatenate([np.random.choice(rows_fit[i], 2, replace=False) for i in inst])
    f, c = Ft[r].to(DEV), Ct[r].to(DEV); f = f + 0.05 * torch.randn_like(f)
    c = c * (torch.rand(len(r), 1, device=DEV) > B['colour_dropout']).float()
    e, logit = model(f, c)
    ins = torch.tensor(INST[r], device=DEV); ty = Tt[r].to(DEV); lab = Lt[r].to(DEV).float()
    same_i = ins[:, None] == ins[None]; same_t = ty[:, None] == ty[None]; dE = torch.cdist(lab, lab)
    target = torch.where(same_i, torch.ones_like(dE), torch.where(same_t, 0.5 * torch.exp(-dE / 12), torch.zeros_like(dE)))
    eye = torch.eye(len(r), device=DEV, dtype=torch.bool); target = target.masked_fill(eye, 0); target = target / target.sum(1, keepdim=True)
    cos = e @ e.T
    l_sim = -(target * Fn.log_softmax((cos / CFG['tau']).masked_fill(eye, -1e4), 1)).sum(1).mean()
    trap_pairs = (~same_t) & (dE < B['trap_dE'])
    l_trap = (Fn.relu(cos - B['trap_margin']) ** 2)[trap_pairs].mean() if trap_pairs.any() else cos.sum() * 0
    l_cls = Fn.cross_entropy(logit, ty, weight=cls_w)
    if minc:
        m = np.random.choice(len(Fm), CFG['minc_batch']); _, lm = model(Fmt[m].to(DEV), Cmt[m].to(DEV))
        l_cls = 0.5 * l_cls + 0.5 * Fn.cross_entropy(lm, Tmt[m].to(DEV), weight=cls_w)
    loss = l_sim + 0.5 * l_cls + B['trap_weight'] * l_trap
    opt.zero_grad(); loss.backward(); opt.step(); sched.step()
    if (step + 1) % B['eval_every'] == 0 or step == B['steps'] - 1:
        Ev, _ = embed_b(F, C); r1, r5, trap = scores(Ev, VAL); sc = r5 - 2 * trap
        print(f"step {step + 1:5d}  similarity {float(l_sim):.3f}  trap {float(l_trap):.4f}  | validation R@1 {r1:.1%}  R@5 {r5:.1%}  colour traps {trap:.1%}" + ("  ← best" if sc > best else ""))
        if sc > best: best, best_state = sc, copy.deepcopy(model.state_dict())

model.load_state_dict(best_state)
E, P = embed_b(F, C)
embed = embed_b                     # the moodboard and export cells below use embed()
res9b = evaluate(E, 'v9b', P[Q].argmax(1))
print('v9 (last night) for comparison:', {k: round(float(v), 3) for k, v in res9.items()})
print('v8 (on the Space now)         :', {k: round(float(v), 3) for k, v in res8.items()})

# the 7 real samples on the moodboard
Eq, Pq = embed_b(Fq, Cq); g = np.where(VIEW == 0)[0]
for (b, truth), e_, p_ in zip(BOX, Eq, Pq):
    top = g[np.argsort(-(E[g] @ e_))[:3]]
    print(f"{truth:11s} v9b: {S.TYPES[p_.argmax()]:11s} ({p_.max():.0%}) | top 3: " + '; '.join(f"{items[INST[i]]['name'][:28]} ({items[INST[i]]['type']})" for i in top))

# export, same as section 6, as fitwell_v9b_bundle.zip
res9_night = res9; res9 = res9b
keep = [i for i, it in enumerate(items) if it['src'] in ('lib', 'ambientcg', 'fitwell')]
lib_rows = {i: (lambda e: e / np.linalg.norm(e))(E[INST == i].mean(0)) for i in keep}
lib = sorted([i for i in keep if items[i]['src'] == 'lib'], key=lambda i: items[i]['lib_index'])
extra = [i for i in keep if items[i]['src'] != 'lib']; order = lib + extra
shutil.rmtree(f'{OUT}/bundle', ignore_errors=True); os.makedirs(f'{OUT}/bundle/thumbs_extra', exist_ok=True); extra_pass = []
for n, i in enumerate(extra):
    it = items[i]; im = Image.open(it['path']).convert('RGB'); im.thumbnail((256, 256)); im.save(f'{OUT}/bundle/thumbs_extra/{n}.jpg', quality=88)
    extra_pass.append(dict(name=it['name'], category=it['type'], source='ambientCG' if it['src'] == 'ambientcg' else 'Fitwell library',
                           license='CC0', url=it.get('url', 'https://fitwell-ai-web.onrender.com')))
np.savez(f'{OUT}/bundle/v9_index.npz', E=np.stack([lib_rows[i] for i in order]).astype(np.float32), TYPE=np.array([items[i]['type'] for i in order]),
         LAB=np.stack([inst_lab[i] for i in order]).astype(np.float32), LIB=np.array([items[i].get('lib_index', -1) for i in order]))
json.dump(extra_pass, open(f'{OUT}/bundle/passports_extra.json', 'w'))
torch.save(dict(state=model.state_dict(), fmu=fmu, fsd=fsd, types=S.TYPES, cfg=dict(CFG, v9b=B),
                metrics=dict(v9=res9b, v9_night=res9_night, v8=res8)), f'{OUT}/bundle/v9_head.pt')
json.dump(dict(v9b=res9b, v9=res9_night, v8=res8, cfg=B), open(f'{OUT}/metrics_v9b.json', 'w'), indent=1, default=float)
shutil.make_archive('/content/fitwell_v9b_bundle', 'zip', f'{OUT}/bundle')
print('bundle ready: /content/fitwell_v9b_bundle.zip', os.path.getsize('/content/fitwell_v9b_bundle.zip') // 1_000_000, 'MB')
try:
    from google.colab import files; files.download('/content/fitwell_v9b_bundle.zip')
except Exception: print('Download /content/fitwell_v9b_bundle.zip from the Files panel')
