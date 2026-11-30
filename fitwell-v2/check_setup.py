"""Run:  python check_setup.py   - tests every part and tells you exactly what to fix."""
import sys, platform, importlib
print(f"Python {platform.python_version()} on {platform.system()}\n")
bad = 0
def check(name, fn, fix):
    global bad
    try: print(f"PASS  {name}: {fn() or ''}")
    except Exception as e:
        bad += 1; print(f"FAIL  {name}: {type(e).__name__}: {str(e)[:200]}\n      FIX: {fix}")
def ver(m): return lambda: getattr(importlib.import_module(m), "__version__", "ok")
for m, fix in [("flask","pip install -r requirements.txt"),("pandas","pip install -r requirements.txt"),("scipy","pip install -r requirements.txt"),
               ("skimage","pip install scikit-image"),("torch","pip install torch torchvision"),("torchvision","pip install torchvision"),
               ("transformers","pip install -U transformers"),("ultralytics","pip install ultralytics")]:
    check(m, ver(m), fix)
def clip():
    from transformers import CLIPModel, CLIPProcessor
    from PIL import Image
    n = "openai/clip-vit-base-patch32"; m = CLIPModel.from_pretrained(n).eval(); p = CLIPProcessor.from_pretrained(n)
    import torch
    inp = p(text=["wood", "fabric"], images=Image.new("RGB", (64, 64), (120, 90, 60)), return_tensors="pt", padding=True)
    with torch.no_grad(): m(**inp)
    return "loaded and ran"
check("CLIP model (downloads ~600 MB the first time)", clip,
      "check your internet/VPN, free disk space, then: pip install -U transformers torch torchvision")
def sam():
    from ultralytics import SAM
    import numpy as np
    r = SAM("mobile_sam.pt")(np.full((128, 128, 3), 128, np.uint8), points=[[64, 64]], labels=[1], verbose=False)
    return "loaded and ran"
check("MobileSAM", sam, "pip install -U ultralytics and check your internet connection")
import os
check("catalogue", lambda: f"{len(open('data/materials.csv').readlines())-1} rows" if os.path.exists("data/materials.csv") else (_ for _ in ()).throw(FileNotFoundError("data/materials.csv missing (demo rows only)")),
      "add data/materials.csv (columns are listed in README.md)")
print("\nAll good - run: python fitwell_app.py" if not bad else f"\n{bad} problem(s) above. Fix the first FAIL, then run this again.")
