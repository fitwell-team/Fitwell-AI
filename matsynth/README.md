# MatSynth integration

Fitwell uses the public `gvecchio/MatSynth` dataset on Hugging Face as its
external PBR source. The raw dataset is intentionally not copied into this
repository: Hugging Face reports it at roughly 433 GB and stores it in many
Parquet shards.

## Build the lightweight index

From a Python environment with `datasets` installed:

```bash
pip install datasets
python matsynth/index_matsynth.py --output web/public/matsynth/index.json
```

The command streams metadata only and writes a small searchable index. It does
not download the embedded PBR images into the repository.

The web viewer should load a selected material's maps on demand through the
cache/API layer rather than downloading the whole dataset.

Source: https://huggingface.co/datasets/gvecchio/MatSynth

MatSynth includes CC0 and CC-BY source materials. The generated index keeps
the source, license, author, and source link fields so they can be shown in
the material passport.
