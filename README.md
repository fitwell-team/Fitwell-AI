# Fitwell AI

**From a picture you love to a material you can buy near your site.**

Fitwell recognises the materials in a mood board, a material photo or a room photo, matches them to real materials, shows where to buy them nearby with their carbon footprint, and lets designers see them in a 3D room before they choose.

IAAC studio project by **Hetashri Kalyani** ([@Shree123-gif](https://github.com/Shree123-gif)), **Samiha Abeda Nur** ([@samihaabedanur](https://github.com/samihaabedanur)) and **Ugo** ([@ugomegwa](https://github.com/ugomegwa)).

## Try it

| What | Link |
|---|---|
| Website (prototype) | https://fitwell-ai-web.onrender.com |
| 3D room: change any surface, buy nearby | https://fitwell-ai-web.onrender.com/room3d/viewer/?room=living_room |
| 2D floor plan → 3D | https://fitwell-ai-web.onrender.com/planner/ |
| 3D Studio | https://fitwell-ai-web.onrender.com/editor.html |
| Fitwell model (Hugging Face Space) | https://huggingface.co/spaces/HetaKalyani/fitwell-model-server |

## What it does

1. **Recognise.** Upload a mood board or photo on **Match**. The Fitwell model cuts out every material (SAM), names its type and finds the 5 closest of 3,246 CC0 materials, each with a material passport.
2. **Match and source.** Products are filtered to that material and ranked against your limits: budget, distance to site, delivery time, stock, carbon.
3. **See it in 3D.** The **3D room** turns one photo into a room where every surface can be clicked and re-finished at real tile size.
4. **Buy nearby.** Every surface shows the vendors near you, with prices, distance and a CO₂ reference, from a Barcelona catalogue.
5. **Offers, not live prices.** Designers request offers from their material board. Suppliers quote per project, and **Fitwell AI** ranks the offers on carbon, fire class, price, distance and delivery time.
6. **Community.** Designers post their boards as themes that others can follow.

## Where AI is used

| Step | Model | Where |
|---|---|---|
| Cut out materials on a board | SAM (facebook/sam-vit-base) | `model-server/` |
| Recognise the material | DINOv2-small + Fitwell head, trained on MINC-2500 + MatSynth | `model-server/` |
| Match to a library | 3,246 CC0 MatSynth materials, colour re-ranking | `model-server/` |
| Check for objects | CLIP | `model-server/` |
| Room photo → 3D | MoGe-2 (depth), SAM 3 (surfaces), Apple DMS46 (materials) | `room3d/` |
| Rank supplier offers | Weighted multi-criteria ranking on the designer's priorities | `docs/index.html` (Offers) |

## Repository map

| Folder | What it is |
|---|---|
| `docs/` | The live website (static, served by Render): homepage, Match, Themes, For suppliers, Offers, camera, Material Lab |
| `room3d/` | Photo / scan / floor plan → clickable 3D room (`build_room.py`), its viewer and planner |
| `model-server/` | The Fitwell model as a Gradio app; the same files run the Hugging Face Space |
| `data/` | Barcelona vendor catalogue (`vendor_catalog.json`) and the scripts that build it |
| `web/` | Next.js version of the upload pages (mood board, single material), calling the model server |
| `fitwell-v2/` | Ugo's material finder app and vendor catalogue (`data/materials.xlsx`) |
| `fitwell-dms/` | Apple DMS46 pretrained material segmentation, used by `room3d` |
| `matsynth/` | Scripts that index MatSynth metadata (GitHub Action: *Build MatSynth index*) |
| `datasets/`, `notebooks/`, `training/` | Dataset documentation, exploratory analysis and training scripts |
| `backend_app.py`, `camera_app.py` | Optional API for hosted AI features; live webcam material identification |
| `website_structure_2/`, `Notebooks/`, `images/`, `webapp Demo/`, `models/` | Earlier work merged in on 20 Nov 2026 (the 2024 "Materializer" facade-material project), kept for reference |

## Run it yourself

- **Website:** open `docs/index.html` through any static server, for example `python -m http.server` in `docs/`.
- **3D room:** `python room3d/build_room.py path/to/room.jpg`, then `python room3d/serve.py` and open http://localhost:8000/viewer/. See `room3d/README.md`.
- **Model server:** `pip install -r model-server/requirements.txt`, then `python model-server/app.py`. See `model-server/README.md`.
- **Next.js pages:** `cd web && npm install && npm run dev`, then open http://localhost:3000. See `web/README.md`.

## Deploying

Every merge to `main` that changes the website can deploy it to Render through the **Deploy website to Render** GitHub Action. It needs the `RENDER_DEPLOY_HOOK_URL` repository secret. The model runs on a Hugging Face ZeroGPU Space: copy changes in `model-server/` to the Space's Files.

## Data and licences

| Data | Source | Licence |
|---|---|---|
| Material library (3,246) | [MatSynth](https://huggingface.co/datasets/gvecchio/MatSynth), CC0 subset | CC0 |
| Recognition training | MINC-2500 (Bell et al. 2015) + MatSynth | CC BY 4.0 / CC0 |
| Barcelona vendors and prices | Compiled by the team from retailer websites, Nov–Dec 2026 (`data/Fitwell_Interior_Materials_Vendors_Prices.csv`) | Published prices; stock not confirmed |
| Shops near you | OpenStreetMap via Overpass API | © OpenStreetMap contributors, ODbL |
| Carbon (CO₂) references | [ÖKOBAUDAT](https://www.oekobaudat.de), A1–A3 production stage | Public database |

MatSynth also contains non-commercial (CC BY-NC-ND) materials. Fitwell only uses the CC0 and CC-BY ones.

## Limits of the prototype

- The homepage scan, Themes and supplier offers use **sample data**, which is labelled on the page. The 3D room vendors, CO₂ figures and the model results are real.
- Vendor stock is not verified, and fire classes are typical values for the material type.
- The model runs on a free shared GPU with a daily limit, so a few uploads per network per day.

## Licence

MIT, see `LICENSE`. Third-party models and data keep their own licences, listed above and in each folder.
