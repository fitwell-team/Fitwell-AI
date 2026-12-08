# Fitwell

**One platform for interior materials: see them in your room, know the cost, buy from suppliers near you.**

![Fitwell start page](readme-images/platform/10-start.jpg)

Fitwell has three sides, one for each kind of user. It covers interior building materials only (floors, walls, ceilings), not furniture.

| Side | Who | What they do |
|---|---|---|
| **My home** | Homeowners | Upload a room photo, try floors, walls and ceilings, enter the m², see a rough cost against a budget, and ask suppliers for quotes. Keep pictures from Pinterest or Google in **My library** and use them in every tool |
| **Design studio** | Designers | Moodboard → materials with passports · 2D plan → 3D → materials · your own OBJ/GLB → materials · a designer community |
| **Suppliers** | Material suppliers | Material passport, stock and price for each product; quotes and bids on homeowner and designer requests |

Every material picker has **♥ save** and **✕ reject**. Saved materials go to **My library**; rejected ones stop showing up. Sign in with your email (a one-click link, no password) to keep your library on every device.

IAAC studio project by **Hetashri Kalyani** ([Shree123-gif](https://github.com/Shree123-gif)), **Samiha Abeda Nur** ([samihaabedanur](https://github.com/samihaabedanur)) and **Ugo** ([ugomegwa](https://github.com/ugomegwa)).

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

## My home: for homeowners

![My home: a listing photo with a new floor and wall](readme-images/platform/11-my-home.jpg)

1. **Upload a photo** of your room, or start from one of the listing photos. **✨ Fit automatically** asks Fitwell AI to find the floor and ceiling; their edges give the back wall and side walls. Each surface is then selected as one continuous piece straight from the photo: it follows gentle changes of light and stops where the surface folds or breaks (a wall corner, a skirting, a window frame). Windows and doors stay visible, the floor carries on behind thin things like railing bars and chair legs, and the green outline follows the real edge. You can drag the corners to correct it.
2. **Enter the room size.** Fitwell fills in the m² of each surface; change any of them (for example, take away a big window).
3. **Pick a finish** for each surface: library materials grouped by type with a €/m² range, paints, or a picture from **Pinterest or Google** (paste, drop or link). Materials are shown at real size (plank and tile size from the room dimensions).
4. **See the rough cost** against your budget, then **ask suppliers for quotes**.

### Compare quotes

![My quotes: supplier quotes against the budget](readme-images/platform/12-my-quotes.jpg)

Quotes from the supplier portal come back under **My quotes**: each quote against your budget and the Fitwell estimate, with days to finish and distance. Fitwell AI marks the cheapest, the fastest and the best value.

### A material from the web

![A terrazzo picture from the web, checked against the library](readme-images/platform/13-web-material-terrazzo.jpg)

Fitwell AI reads the picture, and the **Fitwell texture library** gives a second opinion (colour, grain and speckle against 43 library textures). The model has no terrazzo type and often says marble; when the library is clearly closer to terrazzo, Fitwell says so and prices it as terrazzo.

### My library

Saw a material you love on Pinterest or Google? Copy the picture and press **Ctrl+V** on the **My library** page (or drop it, choose a file, or paste its link). Fitwell AI reads it:

- **What it is:** material type, pattern, texture, colour and feel (for example *Terrazzo · chips / speckles · polished · natural, warm*).
- **Typical properties for that material:** cost per m² fitted, carbon (kg CO₂e/m²) and fire class. These are estimates for the material type, not product data, and are labelled so.
- **The closest real products** from Barcelona suppliers, with price, carbon, fire class, lead time and distance, and their material passport.

From the library, each picture can be **tried on your room photo**, used in the **2D plan → 3D** and **3D Studio** (a *My library* group at the top of the material list), put on **My moodboard** (download it, or search materials from the whole moodboard), or used to **find similar** materials.

Without an account the library is kept in the browser. **Signed in** (email link, Supabase Auth), it is saved to your account and follows you to any device; each user can only see their own items ([`supabase/library.sql`](supabase/library.sql), row-level security).

## Design studio: for designers

| Plan → 3D → materials, with cost | Your own OBJ → materials |
|---|---|
| ![Floor plan to 3D](readme-images/platform/14-plan-to-3d.jpg) | ![3D Studio with an OBJ](readme-images/platform/15-3d-studio-obj.jpg) |

- **Moodboard → materials:** upload a moodboard, click a material, get the closest real materials with a **material passport** and products from suppliers near the site (details below).
- **2D plan → 3D:** upload a floor plan; Fitwell builds the rooms in 3D. Look from the top or rotate with the mouse to see any angle. Click any floor or wall to change its material; the rough cost updates.
- **3D Studio:** draw floors and walls, or upload an **OBJ (+MTL), GLB or GLTF** from Rhino, SketchUp or Revit. Fitwell splits it into floors, walls and ceilings you can re-finish.
- **Community:** designers follow each other, like and comment on boards, and reuse palettes. It is shared live between everyone on Fitwell (Supabase).

![Designer community](readme-images/platform/16-community.jpg)

## Suppliers

![Supplier portal](readme-images/platform/17-supplier-portal.jpg)

Suppliers keep a **material passport**, stock and price for each product, see requests from homeowners and designers near them on a map, and send quotes. Fitwell AI tells them how their offer ranks and whether it fits the client's budget.

---

## Moodboard search in detail


![How Fitwell AI reads a material](readme-images/00-how-fitwell-ai-works.png)

### 1. Click a material on any photo

Open **Match**, then upload a mood board, a material sample or a room photo. Fitwell AI reads the whole photo and puts a name pin on every material it finds. **Click any material** (or a pin) and it is cut out along its real edges, outlined in green, and named.

![Click a material: Fitwell AI cuts it out and names it](readme-images/02-click-a-material.png)

*Your own mood board: Fitwell AI found wood, plaster, metal and fabric. The clicked green card is read as **Plaster**, and the 5 closest real materials from the library are all plasters.*

### 2. Search by material, not by colour

Once Fitwell AI knows the material, the results show **only products of that material** from Barcelona suppliers. Colour only orders the products inside that material. Each product is checked against your limits (budget, distance to site, delivery time, stock, carbon), and products that break a limit stay visible and are marked.

![Material search: only fabric products](readme-images/03-material-search-fabric.png)

*The linen sample is read as **Fabric**: 5 library fabrics, then the fabric products (wool carpet, jute, sisal, bouclé) with price, delivery and distance.*

If no supplier sells that material yet (for example metal), Fitwell says so and offers to request it from suppliers.

### 3. Collect a board, ask for offers

Add products to your **material board**. It totals the cost for your area (with 10% waste), the longest delivery time and the average carbon. **Request offers** sends the board to suppliers near your site.

### 4. Suppliers bid, Fitwell AI picks the best fit

Suppliers don't publish live prices. They answer each request with an offer, and they never see each other's offers. You set what matters most (low carbon, price, distance, delivery time, fire safety), and **Fitwell AI ranks the offers** on those weights and explains its pick.

![Offers ranked by Fitwell AI](readme-images/04-offers-ai-pick.png)

### 5. A showroom for suppliers

Each supplier keeps price, stock and lead time up to date, lists second-hand stock, and answers designer requests. The page shows how many products currently pass designers' searches. The more designers use Fitwell, the more requests suppliers get.

![Supplier showroom](readme-images/05-suppliers.png)

### 6. See it in 3D

The **3D room** turns a room photo, a phone scan or a 2D floor plan into a room where every wall and floor can be clicked and re-finished at real tile size, with the vendors near you for each surface.

---

## What the AI does

Fitwell uses AI in two places: **recognising materials** in photos, and **ranking supplier offers**.

### The Fitwell model (material recognition)

It runs on a Hugging Face Space: [HetaKalyani/fitwell-model-server](https://huggingface.co/spaces/HetaKalyani/fitwell-model-server). The code is in [`model-server/`](model-server/), and its README explains the API.

The live model is **Fitwell v10** (older versions v9 and v8 stay as fall-backs if the v10 files are missing).

| Step | What happens | Model |
|---|---|---|
| Cut out | Finds every sample on a mood board, or the region under a click. For a click it also takes the largest sensible region, so a whole tile sample is read, not just one tile | SAM, `facebook/sam-vit-base` |
| Describe | Turns each cut-out into a texture description, plus colour measured from the pixels (CIELAB) | DINOv2-base, `facebook/dinov2-base` |
| Read | Five readings from one model: **material type** (17: Ceramic, Concrete, Fabric, Ground, Leather, Marble, Metal, Misc, Plaster, Plastic, Stone, Terracotta, Wood, Terrazzo, Zellige, Microcement, Wall panel), **pattern** (14, e.g. veined, chips / speckles, herringbone, hexagon), **texture** (6, e.g. polished, rough / porous), **colour**, and **look and feel** (12, e.g. warm, minimal, rustic) | **Fitwell v10 head**, trained by the team ([`training/v10/`](training/v10/)) |
| Match | Finds the closest materials and supplier products to the 256-number v10 description, then re-ranks by colour | Fitwell index |
| Check | Flags cut-outs that are probably objects (a cup, a plant, a label), not materials | CLIP, `openai/clip-vit-base-patch32` |

**Training data for v10:** MINC-2500 and MatSynth, plus **620 photos in 33 folders** collected and checked by the team (zellige, terrazzo, microcement, wall panels, herringbone, porcelain looks and more). Each folder gives the type, pattern and texture. The look-and-feel head learns from CLIP, used as a teacher. The team's photos are used for training and testing only and are not published on the site.

Each match comes with a **material passport**: name, description, source and licence.

**Speed** (measured on the live Space): first click on a new photo about 2 s, next clicks on the same photo about 0.3 s, a whole mood board about 15 s. The model runs on the Space's CPU, so there is no daily usage limit.

**How well it works.** On a real mood board (photo of physical samples), it named the marble, wood, ceramic mosaic and plaster correctly. It struggles with:

- Types with few training photos: microcement, polished concrete, wainscot and slatted panels, cork, modern zellige and octagon tiles are the weakest. More photos for these are planned for v10.1. Paper and card are read as metal or plaster.
- Glazed or painted objects. A glazed plate was read as fabric.
- Very small or blurry samples.

### Offer ranking (Fitwell AI pick)

A weighted multi-criteria score: each offer is scored 0–100 on carbon, price, distance, delivery time and fire class, weighted by the designer's sliders. The best one is shown as the **Fitwell AI pick** with its reasons. This runs in the website ([`docs/index.html`](docs/index.html)).

### 3D room

The 3D room pipeline ([`room3d/`](room3d/)) uses MoGe-2 for depth, SAM 3 for surfaces and Apple DMS46 for material segmentation, then adds Fitwell matches to each surface.

---

## Repository map

| Folder | What it is |
|---|---|
| [`docs/`](docs/) | **The live website** (static HTML, served by Render): home, Match, Themes, For suppliers, Offers, camera, Material Lab |
| [`model-server/`](model-server/) | **The Fitwell model** as a Gradio app. The same files run the Hugging Face Space |
| [`room3d/`](room3d/) | Photo, scan or floor plan → clickable 3D room (`build_room.py`), its viewer and planner |
| [`data/`](data/) | Barcelona vendor catalogue (`vendor_catalog.json`) and the scripts that build it |
| [`supabase/`](supabase/) | Database setup: `community.sql` (designer community) and `library.sql` (My library accounts) |
| [`web/`](web/) | Next.js version of the upload pages, calling the model server |
| [`fitwell-v2/`](fitwell-v2/) | Ugo's material finder app and vendor catalogue |
| [`fitwell-dms/`](fitwell-dms/) | Apple DMS46 material segmentation, used by `room3d` |
| [`matsynth/`](matsynth/) | Scripts that index the MatSynth dataset |
| [`datasets/`](datasets/), [`notebooks/`](notebooks/), [`training/`](training/) | Dataset notes, exploratory analysis and training scripts |
| [`readme-images/`](readme-images/) | Screenshots used in this README |
| `website_structure_2/`, `Notebooks/`, `images/`, `webapp Demo/`, `models/` | Earlier work (the 2024 "Materializer" facade-material project), kept for reference |

## Run it yourself

- **Website:** `cd docs && python -m http.server 8000`, then open http://localhost:8000. Match calls the live model server.
- **Model server:** `pip install -r model-server/requirements.txt`, then `python model-server/app.py`. The model files (`fitwell_head_state.pt`, `fitwell_index.npz`, `passports.json`, `thumbs.zip`) are in the Hugging Face Space's Files tab.
- **3D room:** `python room3d/build_room.py path/to/room.jpg`, then `python room3d/serve.py`. See [`room3d/README.md`](room3d/README.md).
- **Next.js pages:** `cd web && npm install && npm run dev`.

## Deploying

- **Website:** Render deploys `docs/` automatically on every merge to `main` (static site `fitwell-site`, see [`render.yaml`](render.yaml)).
- **Model:** copy changed files from `model-server/` to the Space (**Files → Contribute → Upload files**). The Space restarts by itself.
- **Accounts (once):** in Supabase, run [`supabase/library.sql`](supabase/library.sql) in the SQL Editor, turn on **Email** under Authentication → Sign In / Providers, and set the Site URL and a redirect URL to `https://fitwell-ai-web.onrender.com/index.html` under Authentication → URL Configuration. The project URL and public key go in `docs/fw-config.js`.

## Data and licences

| Data | Source | Licence |
|---|---|---|
| Material library (3,246) | [MatSynth](https://huggingface.co/datasets/gvecchio/MatSynth), CC0 subset only | CC0 |
| Recognition training | MINC-2500 (Bell et al., 2015) and MatSynth | CC BY 4.0 / CC0 |
| Barcelona vendors and prices | Compiled by the team from retailer websites, Nov–Dec 2026 | Published prices; stock not confirmed |
| Shops near you | OpenStreetMap via the Overpass API | © OpenStreetMap contributors, ODbL |
| Carbon (CO₂) references | [ÖKOBAUDAT](https://www.oekobaudat.de), production stage A1–A3 | Public database |

MatSynth also contains non-commercial (CC BY-NC-ND) materials. Fitwell uses only the CC0 ones.

## Limits of the prototype

- The product catalogue on Match is 49 sample products from 18 Barcelona suppliers. Supplier offers, the demo supplier replies in My quotes and the community accounts are **demo data**, labelled on the page.
- Costs are **rough estimates, work in progress**: typical €/m² ranges for supply and fitting per material type, plus waste. The m² are entered by the user.
- Stock is not verified. Fire classes are typical values for the material type: always ask the supplier for the Declaration of Performance.
- The model recognises 17 material types (see above). Results are a starting point for the designer, not a specification.
- Room photo surfaces are found from the photo itself; very busy or dark photos may need the corners adjusted by hand.

## Licence

MIT, see [`LICENSE`](LICENSE). Third-party models and data keep their own licences, listed above.
