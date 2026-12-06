"""Writes fitwell_v10_kaggle.ipynb (run: python training/v10/make_notebook.py). The training code is in train_v10.py."""
import json, pathlib

CELLS = [("markdown", """# Fitwell v10: type + pattern + texture + colour + look & feel

One model that reads a material five ways and finds similar ones by all of them together.

**Before you run (Kaggle, right panel):**
1. *Add Input* > *Your Datasets* > the Fitwell photo dataset (the 33 checked folders).
2. *Session options* > *Accelerator*: **GPU T4 x2** (or P100).
3. *Session options* > *Internet*: **On**. It downloads DINOv2, CLIP, the library from the Hugging Face Space, ambientCG, MINC-2500 and DTD.

**Run:** *Save Version* > *Save & Run All (Commit)*. It runs on Kaggle's computers, so the laptop can sleep or close. About 1-1.5 hours.

The first cell after setup is a 5-minute test of every step on a few examples. If something is wrong it stops there,
before the long run. When it finishes, the *Output* tab has **fitwell_v10_bundle.zip** (for the Hugging Face Space)
and **v10_out/report.md** (v10 against v9 on the photos it never saw)."""),
("code", """# Setup: the training code from GitHub (branch v10)
!nvidia-smi -L || echo "No GPU: Session options > Accelerator > GPU"
!rm -rf /tmp/fw && git clone -q --depth 1 -b v10 https://github.com/fitwell-team/Fitwell-AI.git /tmp/fw
import sys; sys.path.insert(0, '/tmp/fw/training/v10'); sys.path.insert(0, '/tmp/fw/model-server')
import train_v10 as T
print('photos found:', len(T.find_photos()))"""),
("code", """# 1. Quick test of every step (about 5 minutes)
T.main(smoke=True)"""),
("code", """# 2. The real run (about 1-1.5 hours)
results = T.main()"""),
("markdown", """**Next:** download `fitwell_v10_bundle.zip` from the Output tab and share `v10_out/report.md`.
The Space only switches to v10 after the pipeline update; until then it keeps v9.""")]


def build():
    nb = {"nbformat": 4, "nbformat_minor": 5,
          "metadata": {"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"},
                       "language_info": {"name": "python"}},
          "cells": []}
    for k, (kind, src) in enumerate(CELLS):
        cell = {"cell_type": kind, "metadata": {}, "source": src.splitlines(keepends=True), "id": f"c{k}"}
        if kind == "code": cell.update(execution_count=None, outputs=[])
        nb["cells"].append(cell)
    p = pathlib.Path(__file__).with_name("fitwell_v10_kaggle.ipynb")
    p.write_text(json.dumps(nb, indent=1)); print("wrote", p)


if __name__ == "__main__":
    build()
