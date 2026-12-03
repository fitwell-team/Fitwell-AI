---
title: Fitwell Model Server
emoji: 🧱
colorFrom: green
colorTo: gray
sdk: gradio
sdk_version: 5.9.1
app_file: app.py
pinned: false
license: mit
short_description: Recognise materials and match them to real materials
---

# Fitwell model server

**The AI behind [Fitwell](https://fitwell-ai-web.onrender.com).** Give it a photo of a mood board, a material sample or a room. It finds the materials in the photo, names each one, and returns the 5 closest real materials from an open library of 3,246, each with a material passport.

On the Fitwell website, a designer clicks a material on a photo. This model cuts that material out, recognises it, and the website then lists only products of that material from suppliers near the site.

![Click a material on the Fitwell website: the model cuts it out and names it](https://raw.githubusercontent.com/fitwell-team/Fitwell-AI/main/readme-images/02-click-a-material.png)

*A real mood board on the Fitwell website. The model found wood, plaster, metal and fabric. The clicked green card is read as Plaster, and the 5 library matches are all plasters.*

IAAC studio project by Hetashri Kalyani, Samiha Abeda Nur and Ugo. Code: [github.com/fitwell-team/Fitwell-AI](https://github.com/fitwell-team/Fitwell-AI) (folder `model-server/`).

## What the model does

![How Fitwell AI reads a material](https://raw.githubusercontent.com/fitwell-team/Fitwell-AI/main/readme-images/00-how-fitwell-ai-works.png)

| Step | What happens | Model |
|---|---|---|
| 1. Cut out | **board:** finds every sample on the board and drops the plain background. **point:** cuts out the one material under a clicked point. **single:** takes the centre of a one-material photo | SAM, `facebook/sam-vit-base` |
| 2. Describe | Turns each cut-out (224 × 224 px) into a texture feature vector | DINOv2-small, `facebook/dinov2-small` |
| 3. Recognise | Maps the features to one of **13 material types** by a vote of the 15 nearest training examples | **Fitwell head** (768 → 256 → 32), trained by the team on MINC-2500 and MatSynth |
| 4. Group | On a board, samples of the same type that look alike are grouped (agglomerative clustering, cosine distance) | — |
| 5. Match | Searches the **3,246 CC0 materials** of MatSynth (50% Fitwell head, 50% DINOv2), then re-ranks by colour (CIELAB) with a small bonus for the same type | Fitwell index |
| 6. Check | Flags cut-outs that are probably objects (a cup, a plant, a label) as "Check: may include an object" | CLIP, `openai/clip-vit-base-patch32` |

The 13 material types (from MatSynth): **Ceramic, Concrete, Fabric, Ground, Leather, Marble, Metal, Misc, Plaster, Plastic, Stone, Terracotta, Wood.**

### Modes

| Mode | Input | Use it for | Time on this Space |
|---|---|---|---|
| `board` | A mood board or room photo | Every material on the photo | about 15 s |
| `point` | A photo + a point `x, y` (0 to 1) | The material the user clicked; also returns its outline as a mask | about 2 s first click, then 0.3 s on the same photo |
| `single` | A close-up of one material | One material | under 1 s |

The model runs on the Space's CPU, so there is no daily usage limit.

## Try it here

Upload a photo, choose a mode (for `point`, also set x and y), and click **Find materials**. The answer is JSON.

![The Space](https://raw.githubusercontent.com/fitwell-team/Fitwell-AI/main/readme-images/06-model-space.png)

## Use it from your own code

### From a website (plain `fetch`, no library)

```js
const HOST = "https://hetakalyani-fitwell-model-server.hf.space";

async function fitwell(imageBlob, mode = "point", x = 0.5, y = 0.5) {
  // 1. upload the photo
  const fd = new FormData(); fd.append("files", imageBlob, "photo.jpg");
  const [path] = await (await fetch(HOST + "/gradio_api/upload", { method: "POST", body: fd })).json();
  // 2. start the job
  const { event_id } = await (await fetch(HOST + "/gradio_api/call/analyze", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ data: [{ path, meta: { _type: "gradio.FileData" } }, mode, x, y] })
  })).json();
  // 3. read the result
  const text = await (await fetch(HOST + "/gradio_api/call/analyze/" + event_id)).text();
  const done = text.match(/event: complete\ndata: (.*)/);
  if (!done) throw new Error(text);
  return JSON.parse(JSON.parse(done[1])[0]);
}
```

This is what the Fitwell website uses. On another website, use this rather than `@gradio/client`: the library asks huggingface.co for a token with cookies, and browsers block that request from other sites.

### From Python

```python
from gradio_client import Client, handle_file
c = Client("HetaKalyani/fitwell-model-server")
board = c.predict(handle_file("board.jpg"), "board", 0.5, 0.5, api_name="/analyze")
click = c.predict(handle_file("board.jpg"), "point", 0.74, 0.62, api_name="/analyze")
```

### What comes back

```jsonc
{
  "mode": "point", "width": 498, "height": 741,
  "mask": "data:image/png;base64,...",          // point mode: outline of the clicked material
  "materials": [{
    "type": "Wood",                              // one of the 13 types
    "flagged": false,                            // true = may be an object, not a material
    "label": "Wood",
    "material_confidence": 1.0,                  // CLIP: how much it looks like a material
    "type_agreement": 0.67,                      // share of the 15 nearest examples that agree
    "samples": [{ "box": [338, 409, 412, 521], "image": "data:image/jpeg;base64,..." }],
    "matches": [{                                // 5 closest of 3,246 CC0 materials
      "lib_index": 1234, "score": 0.798, "category": "Wood",
      "thumb": "data:image/jpeg;base64,...",
      "passport": { "name": "...", "description": "...", "source": "MatSynth", "license": "CC0" }
    }]
  }]
}
```

## Tested results

The team ran these on a real mood board of physical samples:

| Clicked | Model says | 5 matches |
|---|---|---|
| Wood-look panel | Wood | all Wood |
| White marble tile | Marble | all Marble |
| Hexagon mosaic | Ceramic | all Ceramic |
| Grey background | Plaster | all Plaster |
| Second marble tile (polished) | Ceramic | Ceramic and Marble |

**Known limits:**

- Materials outside the 13 types are named as the nearest type. Terrazzo is read as plaster or stone, and paper or card as metal or plaster.
- Glazed or painted objects can mislead it. A glazed plate was read as fabric.
- Very small or blurry samples give weaker matches.

## Files

| File | What it is |
|---|---|
| `app.py` | Gradio app and API (`/analyze`: image, mode, x, y). Runs the model on CPU |
| `pipeline.py` | The pipeline described above |
| `fitwell_head_state.pt` | The trained Fitwell head |
| `fitwell_index.npz` | Features, colours and types of the 3,246 library materials, plus the training examples used for the type vote |
| `passports.json`, `thumbs.zip` | Material passports and thumbnails of the library |
| `requirements.txt` | Python packages |

## Data and licences

- Material library: [MatSynth](https://huggingface.co/datasets/gvecchio/MatSynth), CC0 subset only (3,246 materials).
- Training: MINC-2500 (Bell et al., 2015, CC BY 4.0) and MatSynth (CC0).
- Pretrained models: SAM (Apache 2.0), DINOv2 (Apache 2.0), CLIP (MIT).
- Code: MIT.
