# Fitwell v10

One model that reads a material in five ways: **material type**, **pattern**, **texture**, **colour** and **look & feel**.
It also finds similar materials using all five together.

- `train_v10.py`: all the training code (data, features, training, test against v9, export).
- `fitwell_v10_kaggle.ipynb`: the Kaggle notebook. It clones this branch and runs `train_v10.main()`.
  `python make_notebook.py` writes the notebook again.
- `../../model-server/v10.py`: the label lists and the model head. The server uses the same file.

## Data

| Source | What it teaches |
|---|---|
| The team's checked photos (33 folders, 620 photos, private Kaggle dataset) | Type, pattern and texture on real rooms. 30% of each folder is kept aside for the test only. |
| 3,246 library materials, ambientCG (CC0), the 43 website textures | Type and "find similar". The pattern comes from the name where it says one. |
| Generated terrazzo, zellige, microcement and wall panels | The 4 types that are new since v9. |
| MINC-2500 | Type on real room photos. |
| DTD (Describable Textures) | Pattern and texture words (veined, speckled, grooved, porous …). |
| CLIP ViT-B/32 (teacher) | Look & feel: 12 words such as warm, rustic and minimal. |

Colour is measured from the pixels (CIELAB), so it needs no labels.

## Model

The backbone is DINOv2-base, and it is not trained. Its features and 20 colour numbers feed an MLP that gives a 256-number embedding.
From that embedding come the heads for type (17), pattern (14), texture (6) and feel (12).

Training uses these losses:
- **Soft contrastive loss** (as in v9). The target similarity for each pair is:
  - same photo or material: 1
  - same photo folder: 0.7·e^(−ΔE/15)
  - same type: 0.5·e^(−ΔE/12)
  - otherwise: 0
- **Colour-trap penalty** (from v9b), for pairs of a different type with nearly the same colour.
- A **cross-entropy** loss for each labelled head, and a **KL** loss for feel.

The best checkpoint is picked on R@5 − 2·traps over validation materials.

## Test

The report (`v10_out/report.md`) compares v10 with v9 on:
- held-out library materials;
- the team's photos that were kept aside, which neither model ever saw.

Team photos are not put into the bundle.
