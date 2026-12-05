# Fitwell v9: one learned similarity (type + texture + colour)

v8 decided the material type first and threw away everything else, then sorted what was left by texture and colour.
When the type was wrong (terrazzo read as marble, paper read as plaster), every match was wrong.

v9 learns **one** embedding in which two materials are close only when type, texture and colour all agree.

| Pair in training | Target similarity |
|---|---|
| same material, a different "photo" of it (scale, angle, light, white balance, blur, JPEG) | 1 |
| same type, close colour | 0.5 × e^(−ΔE/12) |
| same colour, **different type** (mined on purpose) | 0 |

**Types:** the 13 of v8 plus **Terrazzo, Zellige, Microcement, Wall panel**.

**Model:** DINOv2-small (frozen) features + 20 colour numbers (CIELAB mean, spread, histograms) → MLP → 256-d embedding, plus a type classifier on the same embedding. Code: [`model-server/similarity.py`](../../model-server/similarity.py), shared by training and the server.

**Data**

| Source | Used for | Licence |
|---|---|---|
| The 3,246 MatSynth materials of the Fitwell library (relabelled by name to the new types where it says so) | similarity + type, match index | CC0 |
| ambientCG textures, 1K: terrazzo, tiles, concrete, plaster, marble, travertine, wood, wood siding, bricks | similarity + type, match index | CC0 |
| The 43 Fitwell website textures | similarity + type, match index | CC0 / generated |
| Generated terrazzo, zellige, microcement and wall panels (250 each, random colours and sizes) | similarity + type only, **not** in the match index | generated |
| MINC-2500 real room photos | type only | CC BY 4.0 |

## Run it

1. Open [`fitwell_v9_similarity.ipynb`](fitwell_v9_similarity.ipynb) in Google Colab (File → Open notebook → GitHub → `fitwell-team/Fitwell-AI`).
2. Runtime → Change runtime type → **T4 GPU**. Runtime → **Run all**. About 1–2 hours.
3. Read section 5: v9 against v8 on held-out materials and on the 7 samples of the building-materials moodboard.
4. If v9 is better, upload to the Hugging Face Space (Files → Contribute → Upload files), in one commit:
   - `fitwell_v9_bundle.zip` (downloaded by the notebook)
   - `model-server/pipeline.py`, `model-server/similarity.py`, `model-server/products.zip` from this repo
5. The Space restarts and loads v9. Its answers then carry `"model": "v9"`, and the website ranks products by the learned score. Without the bundle, the Space keeps answering with v8.

To change the notebook, edit `make_notebook.py` and run `python training/similarity/make_notebook.py`.

## Limits

- The backbone (DINOv2) is frozen; only the head is trained. Fine-tuning the last blocks is the next step if the scores plateau.
- Zellige and microcement have few real CC0 examples; they lean on generated ones, so real photos of them are the weakest case.
- "Different photo of the same material" is simulated from texture scans. Real paired photos would be better.
