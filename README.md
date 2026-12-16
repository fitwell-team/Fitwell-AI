# Fitwell

**One platform for interior materials: see them in your room, know the cost, buy from suppliers near you.**

![Fitwell start page](readme-images/platform/10-start.jpg)

Fitwell covers **interior building materials only** — floors, walls and ceilings (tiles, wood, plaster, panels, stone), not furniture. It has three sides, one for each kind of user:

| Side | Who | What they do |
|---|---|---|
| **My home** | Homeowners | Upload a room photo, try floors, walls and ceilings, enter the m², see a rough cost against a budget, and ask suppliers for quotes. |
| **Design studio** | Designers | Moodboard → materials with passports · 2D plan → 3D → materials · your own OBJ/GLB → materials · a designer community. |
| **Suppliers** | Material suppliers | A material passport, stock and price for each product; quotes and bids on homeowner and designer requests. |

AI reads the material, the library gives a second opinion, a person chooses. Every material picker has **♥ save** and **✕ reject**; saved materials go to **My library** and follow you to any device once you sign in (email link, no password).

**Research Studio: Operable Futures** · [IAAC](https://iaac.net), Institute for Advanced Architecture of Catalonia · 2026–27.

**Group:** **Hetashri Kalyani** ([Shree123-gif](https://github.com/Shree123-gif)), **Samiha Abeda Nur** ([samihaabedanur](https://github.com/samihaabedanur)) and **Ugo** ([ugomegwa](https://github.com/ugomegwa)) · **Faculty:** Rasha Sukkarieh, Nacho Monereo, Salvador Brañes.

---

## Try it

| What | Link |
|---|---|
| **Website** (start page) | https://fitwell-ai-web.onrender.com |
| My home (room photo → look and cost) | https://fitwell-ai-web.onrender.com/room.html |
| Moodboard → materials | https://fitwell-ai-web.onrender.com/#start |
| 2D floor plan → 3D | https://fitwell-ai-web.onrender.com/planner/ |
| 3D Studio (draw a room or upload OBJ/GLB) | https://fitwell-ai-web.onrender.com/editor.html |
| Community | https://fitwell-ai-web.onrender.com/#themes |
| Supplier portal | https://fitwell-ai-web.onrender.com/suppliers |
| **Fitwell model** (Hugging Face Space) | https://huggingface.co/spaces/HetaKalyani/fitwell-model-server |

The 3D pages need a browser with WebGL (Chrome, Edge, Firefox or Safari on a laptop).

---

## What's new (December 2026)

| | |
|---|---|
| ![Typed search: "green zellige" returns zellige tiles with price, delivery and distance](readme-images/platform/20-typed-search.jpg) | ![Material board: saved products with lead time, cost for the area and carbon](readme-images/platform/21-material-board.jpg) |

- **Type to search.** Write a material in the search bar at the top, for example `terrazzo`, `oak under €70` or `green zellige`. Results are ranked by your words first, then by your photo's colours. A budget or lead time you don't mention is not used as a limit. This search matches words against the catalogue; it does not use a model.
- **Save from the room page.** Every material option on **My home** now has **♥ save** and **✕ reject**; saved items go to **My library**, as on the other pages.
- **Library passports with a spectrum.** Materials saved from a moodboard open a passport with two tabs, **Passport** and **Material spectrum**, like the Match results.
- **Simpler moodboard.** The "Tell me what you're looking for" box is gone: type in the top search bar instead.
- **Home page.** Each section fills the screen, and one scroll step moves one section. Bottom buttons (**All matches**, **Compare**, Pinterest) are smaller and aligned; save messages use the site's ochre.

---

## What Fitwell does, in short

A designer or homeowner has a picture of a look they want — a Pinterest board, a listing photo, a room — but not the materials, the prices, or a supplier. Fitwell closes that gap:

1. **Reads the material.** Click a material on any photo; Fitwell cuts it out along its real edges and names it (type, pattern, texture, colour, feel).
2. **Finds real products of that material**, from Barcelona suppliers, each with a **material passport** (name, description, source, licence) and typical cost, carbon and fire class.

![Home: click a tagged material on the photo and get similar materials you can buy now, with price, distance and lead time](readme-images/platform/22-similar-materials.jpg)

3. **Shows it in place** — on the room photo, in a 2D-plan-to-3D model, or in the 3D Studio — at real tile size.
4. **Prices it** against a budget, with distance and delivery, and **collects quotes** from suppliers, which Fitwell ranks by what the user says matters.

Everything the AI reads stays a suggestion until the person keeps or rejects it. The cost figures are rough typical ranges, labelled as estimates, not product data.

---

## The three sides

### My home (homeowners)

![My home: a listing photo with a new honed-limestone floor and its rough cost against the budget](readme-images/platform/11-my-home.jpg)

Upload a photo (or start from a listing photo). **✨ Fit automatically** asks Fitwell AI to find the floor and ceiling; their edges give the back and side walls. Each surface is selected as one continuous piece straight from the photo — it follows gentle changes of light and stops at a corner, a skirting or a window frame, and carries on behind thin things like railing bars. Drag the corners to correct it. Enter the room size, pick a finish for each surface (library material, paint, or a picture from Pinterest/Google), and see a rough cost against the budget. **My quotes** brings supplier quotes back against the budget and the Fitwell estimate, and marks the cheapest, the fastest and the best value.

### Design studio (designers)

| 1 · Floor plan → rooms found | 2 · Rooms → 3D → materials, with cost |
|---|---|
| ![Planner: the walls, doors, windows and three rooms found on an uploaded floor plan, with their areas](readme-images/platform/14-plan-check.jpg) | ![Planner in 3D: the flat built from the plan; a wall is painted and the rough cost updates](readme-images/platform/15-plan-to-3d.jpg) |

- **Moodboard → materials:** click a material, get the closest real materials with a passport (and a **Material spectrum** tab) and products from suppliers near the site. Or type what you want in the top search bar.
- **2D plan → 3D:** upload a floor plan; Fitwell builds the rooms in 3D. Click any floor or wall to change its material; the rough cost updates.
- **3D Studio:** draw floors and walls, or upload an **OBJ (+MTL), GLB or GLTF** from Rhino, SketchUp or Revit; Fitwell splits it into floors, walls and ceilings to re-finish.
- **Community:** a live, Instagram-style feed — post boards and palettes, follow, like, comment, reuse palettes (Supabase).

![Community: designers share boards made of in-stock products](readme-images/platform/16-community.jpg)

### Suppliers

![Supplier portal](readme-images/platform/17-supplier-portal.jpg)

Suppliers keep a material passport, stock and price for each product, see requests from homeowners and designers near them on a map, list second-hand stock, and send quotes. Suppliers never see each other's offers. Fitwell AI tells each supplier how their offer ranks and whether it fits the client's budget.

---

## Material categories

Fitwell reads a material in **five ways** at once. The first four below are a learned classification (the fifth, colour, is measured from the pixels in CIELAB and needs no labels). The label lists are the single source of truth in [`model-server/v10.py`](model-server/v10.py), shared by training and the server.

### Material type — 17 classes

The 13 original types come from MatSynth; **Terrazzo, Zellige, Microcement and Wall panel** were added in v9/v10 because they matter for interiors and MatSynth does not name them.

| | | | |
|---|---|---|---|
| Ceramic | Concrete | Fabric | Ground |
| Leather | Marble | Metal | Misc |
| Plaster | Plastic | Stone | Terracotta |
| Wood | **Terrazzo** | **Zellige** | **Microcement** |
| **Wall panel** | | | |

### Pattern — 14 classes

Plain · Cloudy / mottled · Veined · Chips / speckles · Wood grain / planks · Herringbone / chevron · Square grid · Long tiles, stack bond · Brick / running bond · Hexagon · Octagon & dot · Vertical lines (fluted / slatted) · Framed panels · Patterned tile

### Texture — 6 classes

Polished / glossy · Smooth matte · Rough / porous · Wood grain · Uneven glaze · Ridged / relief

### Look & feel — 12 words

warm · cool · rustic · minimal · luxurious · natural · industrial · handmade · soft · bold · classic · modern

Feel is **distilled from CLIP** (used as a teacher), so it needs no hand labels. Colour is the CIELAB mean, spread and histograms of the cut-out pixels.

> A material outside the 17 types is named as its nearest type and labelled accordingly — the result is a starting point for the designer, not a specification. Known weak cases are listed under [How well it works](#how-well-it-works).

---

## The models

Fitwell uses AI in three places: **recognising materials** in photos, **building a clickable 3D room**, and **ranking supplier offers**. Only the first and second are learned models; offer ranking is a transparent weighted score.

### Material recognition — the Fitwell model (v8 → v9 → v10)

![How Fitwell AI reads a material: photo, cut out (SAM), check (CLIP), read (DINOv2 + the Fitwell v10 head), match by rules, and the person decides](readme-images/00-how-fitwell-ai-works.jpg)

The recognition model is served as a Gradio app on a Hugging Face Space ([HetaKalyani/fitwell-model-server](https://huggingface.co/spaces/HetaKalyani/fitwell-model-server)); the code is in [`model-server/`](model-server/). It grew in three versions, each fixing a real failure of the last:

| Version | Idea | Backbone | Types | Why it changed |
|---|---|---|---|---|
| **v8** | Decide the type first, then sort the rest by texture and colour | DINOv2-small, frozen | 13 | When the type was wrong (terrazzo → marble, paper → plaster) **every** match was wrong. |
| **v9** | Learn **one** embedding where two materials are close only when type, texture and colour all agree | DINOv2-small, frozen | 17 | One wrong head no longer breaks the whole match; adds the 4 interior types. |
| **v10** (live) | **One model, five readings** — type, pattern, texture, colour, feel — from one 256-number embedding, which is also the "find similar" vector | DINOv2-base, frozen | 17 | Richer, labelled readings; the embedding drives both recognition and matching. |

Older versions stay as fall-backs on the Space if the newer files are missing.

**v10 architecture** ([`training/v10/`](training/v10/), [`model-server/v10.py`](model-server/v10.py)). The DINOv2-base backbone is **frozen** (not trained). Its features plus 20 colour numbers feed an MLP that produces a **256-dimension embedding**. From that embedding hang four classification heads — type (17), pattern (14), texture (6), feel (12) — and the same embedding is the vector used to find similar materials. Training combines:

- a **soft contrastive loss** (target similarity: 1 for the same photo/material, `0.7·e^(−ΔE/15)` for the same photo folder, `0.5·e^(−ΔE/12)` for the same type, else 0);
- a **colour-trap penalty** for pairs of different types with nearly the same colour (so colour never fakes a match);
- **cross-entropy** for each labelled head and a **KL** loss for feel.

The best checkpoint is picked on **R@5 − 2·traps** over held-out validation materials. The v10-vs-v9 comparison report is written to `v10_out/report.md` at training time (held-out library materials, plus the team's held-out photos neither model ever saw); the trained bundle and report are not committed to Git.

### Training Fitwell v10, step by step

![How we trained Fitwell v10: open datasets and our own data, read by frozen pretrained models, then the Fitwell head trained by us, tested and shipped](readme-images/01-how-we-trained-v10.jpg)

We did **not** train a large model from scratch. Three pretrained models stay frozen and do the seeing; the part we trained is a small head on top of them. That needs far less data and can be retrained cheaply whenever we add photos. Training runs in one Kaggle notebook ([`training/v10/fitwell_v10_kaggle.ipynb`](training/v10/fitwell_v10_kaggle.ipynb)), which calls `train_v10.main()` in [`training/v10/train_v10.py`](training/v10/train_v10.py).

**Pretrained models (used as they are, not trained by us)**

| Model | By | Job in training | Job on the live site |
|---|---|---|---|
| DINOv2-base (`facebook/dinov2-base`) | Meta | Turns every image into texture features; frozen | Same, for every cut-out |
| CLIP ViT-B/32 (`openai/clip-vit-base-patch32`) | OpenAI | **Teacher**: scores the 12 look-and-feel words for each training image | Flags cut-outs that are objects, not materials |
| SAM (`facebook/sam-vit-base`) | Meta | Not used in training | Cuts out each sample or the clicked region |

**Ready-made datasets we used**

| Dataset | What we took | What it teaches |
|---|---|---|
| [MatSynth](https://huggingface.co/datasets/gvecchio/MatSynth), CC0 subset | 3,246 materials | Material type, and the library that "find similar" searches |
| [ambientCG](https://ambientcg.com) (CC0) | Up to 45 popular textures in each of 13 categories | Type, especially stone, plaster, terrazzo and wood |
| MINC-2500 (Bell et al., 2015) | Up to 700 photos per class | Type on real room photos, not flat swatches |
| DTD, Describable Textures | All classes we could map | Pattern and texture words: veined, speckled, grooved, porous… |

**Data we created ourselves**

| Data | Size | Why |
|---|---|---|
| Team photos of real samples | **620 photos in 33 folders**, every label checked by hand (private Kaggle dataset) | The only data that looks like what designers upload. Each folder gives a type and usually a pattern and texture |
| Fitwell website textures | 43 textures from [`docs/materials/`](docs/materials/) | The materials the site shows, so they read correctly |
| Generated images | 200 each of terrazzo, zellige, microcement and wall panels (800) | The 4 types added since v9, which open datasets barely cover |
| One shared vocabulary | 17 types · 14 patterns · 6 textures · 12 feels | Every source names things differently (travertine vs beige stone), so every label is mapped onto one list |

**The steps**

1. **Collect and relabel.** Load all sources above and map every label onto the shared vocabulary. Colour needs no labels: it is measured from the pixels in CIELAB.
2. **Split before anything else.** 30% of every team photo folder is kept aside for the final test only; 15% of library materials are held out and 10% used for validation (fixed seed 7), so no test image is ever trained on.
3. **Augment.** Each image is seen several times with crops, flips and light changes: 16 views per team photo, 8 per library material, 6 per generated image.
4. **Featurise once.** The frozen DINOv2-base turns every view into features, plus 20 colour numbers. CLIP scores the 12 feel words for each example; those scores become the targets for the feel head.
5. **Train the Fitwell v10 head.** A small MLP turns features into a **256-number fingerprint**, with four heads on top: type (17), pattern (14), texture (6) and feel (12). Losses: soft contrastive (as in v9), a colour-trap penalty, cross-entropy for each labelled head and KL for feel. 6,000 steps, batch 192 (plus 64 team photos and 96 hard negatives), AdamW, learning rate 1e-3 with a one-cycle schedule.
6. **Keep the best checkpoint.** Every 500 steps the model is scored on validation materials with **R@5 − 2 × colour traps**: it must find the right material in the top 5 without matching different materials just because they share a colour.
7. **Test against v9.** The report (`v10_out/report.md`) compares v10 with v9 on held-out library materials and on the team photos that neither model saw.
8. **Ship.** The notebook exports the head weights, the fingerprint index of the 3,246 library materials, the passports and thumbnails. These are uploaded to the Hugging Face Space; v9 and v8 stay there as fall-backs.

**The recognition pipeline, end to end** ([`model-server/pipeline.py`](model-server/pipeline.py)):

| Step | What happens | Model |
|---|---|---|
| Cut out | Finds every sample on a board, or the region under a click (for a click, the largest sensible region, so a whole tile is read) | SAM, `facebook/sam-vit-base` |
| Describe | Turns each cut-out into a texture description + colour (CIELAB) | DINOv2 (`-base` in v10, `-small` earlier) |
| Read | Five readings from one embedding: type, pattern, texture, colour, feel | Fitwell v10 head (team-trained) |
| Match | Closest library materials and supplier products to the embedding, re-ranked by colour | Fitwell index |
| Check | Flags cut-outs that are probably objects (a cup, a plant, a label), not materials | CLIP, `openai/clip-vit-base-patch32` |

![Moodboard: the model finds every sample on the board, the clicked one is read as Wood, and the closest library materials and Barcelona products follow](readme-images/platform/23-moodboard-wood.jpg)

*The live site, December 2026. Fitwell AI found wood, marble, plaster, terracotta, ceramic and a wall panel on the board; the clicked sample is read as Wood (wood grain, planks), and the closest library materials score 93–98%.*

**Modes & speed** (on the live Space, CPU — no daily usage limit): `point` ≈ 2 s first click, ≈ 0.3 s on the same photo; `board` ≈ 15 s; `single` < 1 s. See [`API_GUIDE.md`](API_GUIDE.md) and [`model-server/README.md`](model-server/README.md) for the request/response shapes.

### 3D room — a segmentation pipeline

The 3D room ([`room3d/`](room3d/)) turns a floor plan, a phone scan or one room photo into a room where every surface is a clickable piece, re-finishable at real tile size while keeping the room's own light. It composes four pretrained models plus plain geometry:

| Step | Model | Licence |
|---|---|---|
| 3D shape + camera field of view | **MoGe-2** (Microsoft), fallback Depth Anything V2 | MIT |
| Surface outlines from words ("floor", "wall", "sofa") | **SAM 3** (Meta), fallback material regions | SAM License (commercial use allowed) |
| What each surface is made of | Apple **DMS46** (in [`fitwell-dms/`](fitwell-dms/)) | Apple research licence |
| Full explorable world (optional, paid) | **World Labs Marble** API | World Labs terms |
| Flat walls/floors, fill behind furniture, UVs in metres | `build_room.py` (geometry, no AI) | — |
| View, select, change material | `viewer/` (Three.js + Spark) | MIT |

### Offer ranking — the Fitwell AI pick

Not a learned model: a transparent **weighted multi-criteria score**. Each supplier offer is scored 0–100 on carbon, price, distance, delivery time and fire class, weighted by the designer's sliders. The best is shown as the **Fitwell AI pick** with its reasons. It runs in the website ([`docs/index.html`](docs/index.html)).

![Supplier offers ranked by the Fitwell AI pick: a 0–100 fit score per offer, a map of suppliers around the site, and the reason for the pick](readme-images/platform/24-offers-ai-pick.jpg)

---

## Datasets used

Fitwell draws on nine external datasets (four of them used to train v10) plus the team's own photos and a Barcelona vendor catalogue. Each external dataset is documented in its own folder under [`datasets/`](datasets/) with a source reference, a licence note, CSV tables and an analysis notebook; large archives live under GitHub Releases. **Licences differ** — annotation, photograph and model rights are separate, and the project licence does not override them.

| Dataset | Size / contents | Role in Fitwell | Used to train? | Licence |
|---|---|---|---|---|
| **MatSynth** ([index](matsynth/)) | ~433 GB upstream; Fitwell indexes a **3,246-material CC0 subset** | The material **library** and the match index; type + "find similar" | Yes (v8/v9/v10) | CC0 (CC0 subset only) |
| **MINC-2500** | Real room photos, per Bell et al., 2015 | Material **type** on real rooms | Yes | CC BY 4.0 |
| **DTD** (Describable Textures) ([datasets/dtd](datasets/dtd/)) | **5,640 images, 47 categories**, 120 per category | **Pattern & texture** words (veined, grooved, porous…) | Yes (v10) | "other" / research use |
| **ambientCG** | 1K textures (terrazzo, tiles, concrete, plaster, marble, travertine, wood, bricks) | Similarity + type, match index | Yes | CC0 |
| **DMS** (Apple Dense Material Segmentation) ([datasets/dms](datasets/dms/)) | **~3M polygons over ~44k images**, 46 model classes; fused-label splits of **24,251 / 10,138 / 10,168** files | Dense material **segmentation** (3D room via DMS46); a fine-tuning pilot | DMS46 used as-is; custom pilot **not completed** | CC BY-NC 4.0 (annotations); Apple licence (model) |
| **OpenSurfaces** ([datasets/opensurfaces](datasets/opensurfaces/)) | Release 0 archive (~1.18 GB), material vocabulary, groups, photo licences | Material-region annotation **research** | Not yet | CC BY 4.0 (annotations); photos vary |
| **MatFuse** ([datasets/matfuse](datasets/matfuse/)) | 5 sample materials, 35 files | Study of material-map structure | No | MIT (code); weights/data separate |
| **ÖKOBAUDAT** ([datasets/oekobaudat](datasets/oekobaudat/)) | 2024-II; local `environmental_lookup.csv` (GWP A1–A3) | **Carbon** reference per material type | No (lookup only) | Public database |
| **EcoHome Studio** ([datasets/ecohome-studio](datasets/ecohome-studio/)) | Config/option tables, indexed as an application reference | Structure reference, not training data | No | References only |

Executed analysis from the dataset notebooks, straight from the repo:

| ÖKOBAUDAT carbon records by category | OpenSurfaces matched material labels | A MatFuse material (diffuse map) |
|---|---|---|
| ![ÖKOBAUDAT records by category](datasets/oekobaudat/analysis/records_by_category.png) | ![OpenSurfaces matched material labels](datasets/opensurfaces/analysis/matched_material_labels.png) | ![MatFuse old wood floor diffuse map](datasets/matfuse/sample_materials/old_wood_floor/diffuse.png) |

**The team's own photos.** **620 photos in 33 folders** (zellige, terrazzo, microcement, wall panels, herringbone, porcelain looks and more — the full folder→label map is in [`model-server/v10.py`](model-server/v10.py)), checked by the team; each folder gives a type, and usually a pattern and texture. **30% of each folder is held out for testing only** and neither v9 nor v10 ever sees it. The photos are a **private Kaggle dataset**, used for training and testing only, and are not published on the site.

**The Barcelona catalogue** ([`data/`](data/)). A vendor catalogue (`vendor_catalog.json`, built by `build_vendor_catalog.py` from retailer websites, Nov–Dec 2026) and **shops near you** from **OpenStreetMap** via the Overpass API (`fetch_osm_shops.py`). Prices are published prices; stock is not confirmed.

### Dataset notebooks

Each dataset has an executed analysis notebook under [`notebooks/`](notebooks/): `01_dtd`, `02_matfuse`, `03_opensurfaces`, `04_oekobaudat`, `05_dms`, `06_ecohome_studio`. The [`datasets/dataset_catalog.csv`](datasets/dataset_catalog.csv) records available analysis files and storage locations.

---

## Where AI is used (and where it is not)

AI **reads**; rules and people **decide**. The split, in the RightFit spirit:

| Job | Done by | Learned? | Status |
|---|---|---|---|
| Find each material on a board / under a click | SAM (`sam-vit-base`), SAM 3 for the 3D room | Pretrained | Live |
| Name a material (type, pattern, texture, feel) | Fitwell v10 head on frozen DINOv2-base | **Trained by the team** | Live (v10; v8/v9 as fall-backs) |
| Measure colour | CIELAB from pixels | No (deterministic) | Live |
| Find similar materials & products | 256-d embedding + colour re-rank | Partly (the embedding) | Live |
| Flag a cut-out that is really an object | CLIP (`clip-vit-base-patch32`) | Pretrained | Live |
| Depth / 3D shape of a room | MoGe-2, fallback Depth Anything V2 | Pretrained | In the 3D room |
| Dense material segmentation of a scene | Apple DMS46 | Pretrained (as-is) | In the 3D room |
| **Custom DMS fine-tune** (DeepLabV3-MobileNet) | [`training/`](training/) pipeline | Would be trained | **Pilot only — not completed end to end** |
| Rank supplier offers | Weighted 0–100 score on carbon/price/distance/time/fire | **No** — transparent rule | Live |
| Typed search in the top bar | Word matching against the catalogue, then colour re-rank | **No** | Live |
| Cost, carbon, fire class per material | Typical ranges / ÖKOBAUDAT lookup | No | Estimates, labelled as such |

**Deterministic by design:** colour, offer ranking, cost and the geometry in `build_room.py` use no AI and no network — the same input gives the same result. Every AI reading stays a suggestion until a person keeps or rejects it.

### How well it works

On a real mood board of physical samples the model named the marble, wood, ceramic mosaic and plaster correctly. It is weakest on:

- **Types with few training photos** — microcement, polished concrete, wainscot and slatted panels, cork, modern zellige, octagon tiles. More photos are planned for v10.1.
- **Materials outside the 17 types** — paper/card read as metal or plaster; terrazzo (pre-v9) read as marble or stone.
- **Glazed or painted objects** — a glazed plate read as fabric.
- **Very small or blurry samples.**

> Hard accuracy figures (R@5, per-head accuracy) are produced by the training report (`v10_out/report.md`) and the v9 Colab notebook, not committed to Git. Treat the qualitative results above as a demonstration on the team's samples, not a published benchmark.

---

## How it works: the architecture

| Part | What it is | Where |
|---|---|---|
| **Website** | Static HTML served by Render — home, Match, Themes, For suppliers, Offers, camera, Material Lab | [`docs/`](docs/) |
| **Model server** | Gradio app on a Hugging Face Space (CPU); the recognition pipeline | [`model-server/`](model-server/) |
| **3D room** | Photo / scan / plan → clickable 3D room; Three.js + Spark viewer | [`room3d/`](room3d/) |
| **Accounts & data** | Supabase Auth (email link) + Postgres, row-level security | [`supabase/`](supabase/) |
| **Next.js pages** | A React version of the upload/results/passport flow | [`web/`](web/) |

The website calls the model server over its Gradio API (upload → `/analyze` → poll result; see [`API_GUIDE.md`](API_GUIDE.md)). Without an account, **My library** lives in the browser; signed in, it is saved per-user in Supabase with row-level security ([`supabase/library.sql`](supabase/library.sql)) so each person sees only their own items. The community feed is shared live ([`supabase/community.sql`](supabase/community.sql)).

---

## Repository map

| Folder | What it is |
|---|---|
| [`docs/`](docs/) | **The live website** (static HTML, served by Render) |
| [`model-server/`](model-server/) | **The Fitwell model** as a Gradio app — same files run the Space (`pipeline.py`, `v10.py`, `similarity.py`, `app.py`) |
| [`room3d/`](room3d/) | Photo / scan / floor plan → clickable 3D room (`build_room.py`, `plan_to_room.py`), viewer and planner |
| [`fitwell-dms/`](fitwell-dms/) | Apple DMS46 material segmentation, used by `room3d` |
| [`datasets/`](datasets/) | Dataset docs, CSV tables and download scripts (DTD, MatFuse, OpenSurfaces, DMS, ÖKOBAUDAT, EcoHome) |
| [`matsynth/`](matsynth/) | Scripts that index the MatSynth dataset into a light index |
| [`training/`](training/) | Training code: `v10/` (the live head), `similarity/` (v9), and the `train_dms.py` segmentation pilot |
| [`notebooks/`](notebooks/) | Executed dataset-analysis notebooks (01–06) |
| [`models/`](models/) | Earlier trained artefacts (texture classifiers, scalers) from prior work |
| [`data/`](data/) | Barcelona vendor catalogue and the scripts that build it (incl. OSM shops) |
| [`supabase/`](supabase/) | Database setup: `community.sql` and `library.sql` |
| [`web/`](web/) | Next.js version of the upload pages |
| [`fitwell-v2/`](fitwell-v2/) | Ugo's material finder app and vendor catalogue |
| [`readme-images/`](readme-images/) | Screenshots used in this README |
| `website_structure_2/`, `Notebooks/`, `images/`, `webapp Demo/` | Earlier work (the 2024 "Materializer" facade-material project), kept for reference |

Root files of note: [`API_GUIDE.md`](API_GUIDE.md) (how the website calls the model), [`PROJECT_GOALS.md`](PROJECT_GOALS.md) (what the site must do), [`render.yaml`](render.yaml) (deploy), `backend_app.py` / `camera_app.py` (local helpers).

---

## Run it yourself

- **Website:** `cd docs && python -m http.server 8000`, then open http://localhost:8000. Match calls the live model server.
- **Model server:** `pip install -r model-server/requirements.txt`, then `python model-server/app.py`. The model files (`fitwell_head_state.pt`, `fitwell_index.npz`, `passports.json`, `thumbs.zip`) are in the Hugging Face Space's Files tab.
- **3D room:** see [`room3d/README.md`](room3d/README.md) — needs a GPU for SAM 3 (it falls back to material regions until approved), MoGe-2 for depth, and DMS46 for materials.
- **Next.js pages:** `cd web && npm install && npm run dev`.
- **Retrain v10:** open [`training/v10/fitwell_v10_kaggle.ipynb`](training/v10/fitwell_v10_kaggle.ipynb) on Kaggle (needs the private team photo dataset); it runs `train_v10.main()` and exports the bundle.
- **DMS segmentation pilot:** see [`training/README.md`](training/README.md) — downloads a label subset, fetches Open Images photos, and fine-tunes DeepLabV3-MobileNet. The scripts pass structural checks; a full end-to-end run is **not yet recorded**.

## Deploying

- **Website:** Render deploys `docs/` on every merge to `main` ([`render.yaml`](render.yaml)).
- **Model:** upload changed files from `model-server/` to the Space (**Files → Contribute → Upload files**); it restarts itself.
- **Accounts (once):** run [`supabase/library.sql`](supabase/library.sql) in Supabase, turn on **Email** auth, set the Site/redirect URLs, and put the project URL and public key in `docs/fw-config.js`.

---

## Status and limits (prototype)

- **Catalogue:** Match shows **49 sample products from 18 Barcelona suppliers**. Supplier offers, the demo replies in My quotes and the community accounts are **demo data**, labelled on the page.
- **Costs are rough estimates, work in progress** — typical €/m² ranges for supply and fitting per material type, plus 10% waste. The m² are entered by the user.
- **Recognition:** 17 material types; results are a starting point, not a specification. Weak cases listed above.
- **Carbon & fire class** are typical values for the material **type**, not product data — always ask the supplier for the Declaration of Performance.
- **Segmentation:** the custom DMS fine-tune is a **pilot**; the live 3D room uses pretrained DMS46. The browser camera in `docs/` uses CLIP.
- **Stock is not verified.** Room-photo surfaces are found from the photo itself; busy or dark photos may need the corners adjusted by hand.
- All results are a **demonstration** on the team's samples and one project's data, not a formal evaluation.

---

## Data and licences

| Data | Source | Licence |
|---|---|---|
| Material library (3,246) | [MatSynth](https://huggingface.co/datasets/gvecchio/MatSynth), CC0 subset only | CC0 |
| Recognition training | MINC-2500 (Bell et al., 2015), MatSynth, DTD, ambientCG | CC BY 4.0 / CC0 / research |
| Segmentation | DMS (Upchurch & Niu, ECCV 2022) | CC BY-NC 4.0 (annotations), Apple licence (model) |
| Pretrained models | SAM, SAM 3, DINOv2, CLIP, MoGe-2 | Apache 2.0 / MIT / SAM License |
| Barcelona vendors and prices | Compiled by the team from retailer websites, Nov–Dec 2026 | Published prices; stock not confirmed |
| Shops near you | OpenStreetMap via Overpass API | © OpenStreetMap contributors, ODbL |
| Carbon (CO₂) references | [ÖKOBAUDAT](https://www.oekobaudat.de), stage A1–A3 | Public database |

MatSynth also contains non-commercial (CC BY-NC-ND) materials; Fitwell uses only the CC0 ones. DMS annotations are non-commercial — the segmentation work is a non-commercial research pilot.

## Licence

MIT, see [`LICENSE`](LICENSE). Third-party models and data keep their own licences, listed above.
