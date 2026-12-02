# Room photo to 3D: handover for the website

**What it does:** one room photo becomes a 3D room. Every surface (floor, walls, sofa, rug, table…) can be clicked, shows what it's made of (Fitwell type + 5 similar materials with material passports), and can be given a new material. The photo's light and shadow are kept.

## What's in this repo

| Path | What it is |
|---|---|
| `room3d/build_room.py` | photo → 3D room (MoGe-2 depth, SAM 3 outlines, DMS46 materials) |
| `room3d/fitwell_match.py` | adds Fitwell matches + passports to each surface (trained model, runs locally) |
| `room3d/viewer/` | the 3D viewer (plain HTML + Three.js, no build step) |
| `room3d/serve.py` | local server for the viewer, planner, uploads and the touch-up brush |
| `room3d/make_demo.py` | packs built rooms into a static demo for the website |
| `docs/index.html` | **Room photo** link added to the site's top bar |
| `web/app/room/page.tsx` | the same page for the Next.js version (`web/`) |

Building a room needs a GPU or a strong laptop, plus the model files that stay off GitHub (`room3d/fitwell_bundle/`, SAM 3 access). So for now rooms are **built on Hetashri's laptop** and the website shows them as a **static demo**.

## How a surface gets its material (best of both models)

Tested on 3 room photos against Ugo's fitwell-v2 models (see the comparison report):
- **Outlines:** SAM 3 names the surfaces (floor, wall, sofa…, plus painting, wall panel, tv unit, ottoman,
  throw blanket). Areas SAM 3 has no word for get clean outlines from **MobileSAM**
  (`fitwell-v2/mobile_sam.pt`, needs `pip install ultralytics`) instead of rough colour regions.
  SAM 3 now reads the photo once for all words (faster on a laptop).
- **Material type:** walls, ceilings, doors, windows, paint and glass → **DMS46** (25/26 right in the test).
  Textured things → the **Fitwell model** when it is sure (≥ 90 % agree; a cushion can only be fabric or
  leather), otherwise DMS46. The 5 Fitwell matches come only from the chosen type.
- Ugo's material classifier (`models/fitwell_materials.pt`) is not used: it knows only brick, concrete, wood.

## Vendors near you

Clicking a surface also lists vendors near the visitor (their location or a typed city, radius 5–500 km),
grouped by vendor and collection, with a vendor passport (price, address, stock note, CO₂, link) and
similar products. Data: `data/vendor_catalog.json`, built by `python data/build_vendor_catalog.py` from the
Barcelona price list and Ugo's Paris catalogue. Same panel on the upload pages of both websites.

## Put the demo on the website (2 steps)

1. Hetashri runs, from the repo root:
   ```powershell
   .venv-room3d\Scripts\python.exe room3d\make_demo.py --web living_room
   ```
   (After changing `build_room.py`/`fitwell_match.py`, first rebuild the room: see "Rebuild" below.)
   This writes the demo (viewer, materials, built room, vendor catalogue) to **`docs/room3d/`** and to `web/public/room3d-demo/`. Commit and push both folders.
2. On the site (`docs/`), the top bar's **Room photo** link opens `./room3d/viewer/?room=living_room`.
   In the Next.js version, the **Room photo** link opens `/room`. Nothing else to set up.

Until step 1 is pushed, the Room photo link shows "not found".

## Rebuild a room with the new pipeline

```powershell
.venv-room3d\Scripts\python.exe -m pip install ultralytics
.venv-room3d\Scripts\python.exe room3d\build_room.py room3d\samples\living_room.jpg
.venv-room3d\Scripts\python.exe room3d\fitwell_match.py room3d\samples\living_room.jpg
```
Then the 2 steps above.

## Works on the website / needs a server later

- **Works (static):** choosing a room, clicking surfaces, Fitwell matches and passports, vendors near you, changing materials, "Apply to all walls", "Apply to whole sofa", saving an image.
- **Needs `serve.py` on a GPU server (later):** uploading a new photo, saving touch-up brush edits.

## Known limits

- Surface edges are good but not perfect on every photo; the touch-up brush fixes them (on Hetashri's laptop, before packing).
- Tested mostly on living rooms; kitchens, bathrooms and bedrooms are next.
- Licences: SAM 3 (SAM License), MoGe-2 (MIT), DMS46 (Apple research licence, non-commercial), textures CC0. See `room3d/README.md`.
