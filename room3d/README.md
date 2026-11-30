# Fitwell · Room 3D

Put in a **floor plan**, a **phone scan** or **one room photo**, get back a **3D room** where every surface
(floor, walls, sofa, rug…) is its own clickable piece. Hover to see it, click it, and swap in a
new material at real-world tile size, keeping the room's own light and shadow. Optionally, also
get a **full walk-around world** of the same photo.

| Step | Model | Licence |
|---|---|---|
| 3D shape + camera field of view | **MoGe-2** (Microsoft) · fallback Depth Anything V2 | MIT |
| Surface outlines from words ("floor", "wall", "sofa"…) | **SAM 3** (Meta) · fallback material regions | SAM License (commercial use allowed) |
| What each surface is made of | Apple **DMS46** (already in `fitwell-dms/models/`) | Apple research licence |
| Full explorable world (optional, paid) | **World Labs Marble** API | World Labs terms |
| Flat walls/floors, fill behind furniture, UVs in metres | `build_room.py` (geometry, no AI) | – |
| View, select, change material | `viewer/` (Three.js + Spark) | MIT |

---

## 1 · One-time setup (from the repo root, `Fitwell-AI/`)

```powershell
python -m venv .venv-room3d
.venv-room3d\Scripts\python.exe -m pip install torch torchvision
.venv-room3d\Scripts\python.exe -m pip install -r room3d\requirements.txt
git lfs pull --include="fitwell-dms/models/*"
.venv-room3d\Scripts\python.exe room3d\get_textures.py
```

### SAM 3 access (one time, free)
SAM 3's weights are gated on Hugging Face:
1. Make a free account at https://huggingface.co and open https://huggingface.co/facebook/sam3
2. Fill in the short form and wait for approval (an email).
3. Create a token at https://huggingface.co/settings/tokens (type **Read**), then:
   ```powershell
   .venv-room3d\Scripts\hf.exe auth login
   ```
Until you're approved, `build_room.py` says "SAM 3 unavailable" and falls back to material regions.
SAM 3 is large (about 0.9B parameters): fine on an NVIDIA GPU, slow (minutes) on a laptop CPU.

### World Labs Marble (optional, paid)
Create an API key at https://platform.worldlabs.ai and add credits (about $1.20 per world on
Marble 1.1). In each new terminal: `$env:WLT_API_KEY = "your-key"`

## 2 · Three ways to bring a room in

| You have | Run | What you get in the viewer |
|---|---|---|
| **A floor plan** (PNG/JPG) | `plan_to_room.py` | Clean walk-around 3D flat: each room's floor, walls and ceiling clickable |
| **A phone scan** (GLB/OBJ/PLY) | `scan_to_room.py` | The real room in 3D: floor, each wall, ceiling, each piece of furniture |
| **One photo** | `build_room.py` | The photo itself, with real perspective: surfaces clickable, gentle look-around |

All three appear in the same viewer's **Room** menu, and work the same way: hover, click, pick a material.

### 2a · From a floor plan: the Planner (recommended)
```powershell
.venv-room3d\Scripts\python.exe room3d\serve.py
```
It opens **http://localhost:8000/planner/** (leave the terminal running).
1. **New** → drop a plan (PNG, JPG or PDF) → **Detect walls**. Optional: the plan's real width in metres.
   Fitwell finds the walls (solid or drawn as double lines), doors, windows and rooms, ignores text and
   fixtures, names the rooms (stove = kitchen, toilet = bath, biggest = living room, the rest bedrooms)
   and opens the 3D straight away.
2. **Fix (only if needed):** **← Edit plan** shows what it found on top of your plan:
   - **Select** (V): drag a wall to move it, drag its round ends to stretch it, drag a door along its wall.
     The box at the bottom right edits length, thickness, door/window/passage type and width. Delete key removes.
   - **Wall** (W): click, click, click… (snaps to wall ends and straight angles), Esc to stop.
   - **Door** (D) / **Window** (N) / **Passage** (P): click on a wall.
   - **Room** (R): click inside a room to name it; or type names and pick types in the ROOMS list.
   - **Scale** (S): drag along a length you know (e.g. a dimension on the plan) and type the real length.
   - Ctrl+Z / Ctrl+Y undo and redo. Everything saves automatically to `outputs\<project>\plan.json`.
3. **Build 3D →**: click any floor or wall (or pick it in the list) and choose a paint colour or a texture.
   **All walls in room** / **All floors** copies a finish. **Walk** / **Walk in**: W A S D + mouse, Esc to stop.
   **Ceilings** shows them. **Export GLB** downloads the model with its materials. **Save image** takes a picture.

No plan image? **New → Start blank** and draw the walls yourself.

Command-line version (no editing): `room3d\plan_to_room.py plan.png --width-m 11.5 --rooms "Living room,Bedroom"`.

### 2b · From a phone scan
On an iPhone/iPad with LiDAR, scan with **Polycam** (or any RoomPlan app), then **Export → GLB** and copy
the file to your PC. On other phones use Polycam's Photo mode.
```powershell
.venv-room3d\Scripts\python.exe room3d\scan_to_room.py path\to\scan.glb
```
- Finds the floor, each wall, the ceiling and each separate object; parts the app already named
  (Wall, Floor, Chair…) keep their names.
- Room lying on its side? add `--z-up`. Wrong size? add `--units cm` (or `m`, `mm`).
- `.usdz`: open in Blender (File → Import → USD) and export as `.glb`. Draco-compressed GLBs: re-export without compression.

### 2c · From one photo
```powershell
.venv-room3d\Scripts\python.exe room3d\build_room.py path\to\living_room.jpg
```

This writes `room3d\outputs\living_room\`:

| File | What it is |
|---|---|
| `room.glb` | the 3D room, one mesh per surface (opens in Blender/Windows 3D Viewer too) |
| `surfaces.json` | each surface: name, detected material, size in metres, % of photo |
| `materials.jpg` | the photo coloured by detected material (DMS46) |
| `surfaces.jpg` | the photo coloured by surface (SAM 3 outlines) |
| `depth.png`, `depth.npy` | the depth map (white = near) |

It prints which models it used. Useful options:

- `--moge-model Ruicheng/moge-2-vits-normal` · faster, lighter 3D model (default is the best, `-vitl-normal`).
- `--surfaces materials` · skip SAM 3; `--sam3-threshold 0.3` finds more objects, `0.5` is stricter.
- `--fov 70` · force the camera field of view (MoGe-2 normally measures it for you).
- `--step 1` for more detail, `--step 4` for a lighter file.
- `--min-area 1.5` for fewer, bigger surfaces; `0.4` for more, smaller ones (default 0.8).
- `--extend 0` turns off filling walls/floor in behind furniture (default 25 = up to 25% of the photo).
- `--edge 1.4` keeps more of furniture edges; `1.15` cuts more stretchy edges (default 1.25).
- `--geometry depth-anything` · use Depth Anything V2 instead of MoGe-2.

### Optional: full walk-around world with Marble

```powershell
$env:WLT_API_KEY = "your-key"
.venv-room3d\Scripts\python.exe room3d\marble_world.py path\to\living_room.jpg
```
About 5 minutes. Saves `outputs\living_room\world\` (splat world, collider mesh, panorama). In the
viewer an **Explore (Marble)** button appears for that room. Marble invents what the photo can't
see; materials are changed in the normal (photo) view, not in the Marble world.

## 3 · Open the viewer and change materials

```powershell
.venv-room3d\Scripts\python.exe room3d\serve.py
```

Your browser opens `http://localhost:8000/viewer/`:

- **Hover** a surface to highlight it, **click** to select (or pick it from the left list).
- Click a **swatch** to apply it. Matching materials are listed first (wood surfaces show wood first).
- **Tile size** sets how big one texture repeat is in metres; **Rotate 90°** turns planks/tiles.
- **+** uses any image from your computer as the material.
- **Photo rooms:** the view stays at the photo's camera with a gentle look-around (one photo can't show
  what's behind things). **Photo view** jumps back.
- **Plan and scan rooms:** drag to turn all the way round, right-drag to move, scroll to zoom.
  **Eye level** puts you inside at 1.6 m to look around; **Ceilings** shows/hides ceilings; **Overview** jumps back.
- **Save image** downloads the current view as a PNG.
- **Explore (Marble)** (if you ran `marble_world.py`) walks around the full imagined world;
  **Flip world** if it appears upside down.

## 4 · What to train next (optional; everything above already works without training)

| Mode | Train | On what | Why |
|---|---|---|---|
| Floor plan | a wall/door/window detector to replace the line rules | your own labelled plans (CubiCasa5k is non-commercial) | messy or hand-drawn plans, furniture symbols, curved walls |
| Phone scan | object names for "Object 1, 2…" (sofa, table…) | render each object, label with SAM 3 / DMS46 | friendlier names and smarter material suggestions |
| One photo | fine-tune DMS46 on Fitwell's material classes | `training/` in this repo | more accurate "detected material" per surface |
## Licences (check before shipping; not legal advice)

- MoGe-2: MIT (code and weights). Depth Anything V2 Small: Apache-2.0 (check the Metric-Indoor card).
- SAM 3: Meta SAM License, royalty-free and allows commercial use, with conditions in its licence.
- Apple DMS46 model and DMS annotations: see `fitwell-dms/LICENSE-Apple.txt` (research use).
- World Labs Marble: paid API; check World Labs' output-licensing terms before commercial use.
- Textures: Poly Haven CC0; MatSynth mostly CC0. Three.js and Spark: MIT.
