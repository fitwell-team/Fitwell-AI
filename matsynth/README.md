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

With the Supabase environment variables configured, add `--upload` to store
the index in the configured bucket:

```bash
python matsynth/index_matsynth.py --output web/public/matsynth/index.json --upload
```

The repository also includes a manual GitHub Actions workflow named
**Build MatSynth index**. Add `SUPABASE_URL` and
`SUPABASE_SERVICE_ROLE_KEY` as GitHub repository secrets, then run that
workflow from the Actions tab. The secret key is used only by the runner and
is never written to the repository.

The command streams metadata only and writes a small searchable index. It does
not download the embedded PBR images into the repository.

The web viewer should load a selected material's maps on demand through the
cache/API layer rather than downloading the whole dataset. Supabase Free is
the optional cache for selected, optimized maps; it is not intended to hold
the complete 433 GB source.

Source: https://huggingface.co/datasets/gvecchio/MatSynth

MatSynth includes CC0 and CC-BY source materials. The generated index keeps
the source, license, author, and source link fields so they can be shown in
the material passport.

## Supabase configuration

Set `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, and
`SUPABASE_STORAGE_BUCKET=fitwell-material-cache` on the API service. Keep the
service-role key server-side only; never expose it to browser JavaScript.
