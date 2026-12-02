"""Run ONCE from the Fitwell-AI folder:  python export_segmenter.py
Converts your trained model (training/runs/dms-all-research/best.pt) into a file the website can run in the browser.
Needs:  pip install onnx onnxruntime
Writes: web_models/dms_segmenter.onnx  and  web_models/dms_classes.json   (copy the folder next to index.html)"""
import argparse, csv, json
from pathlib import Path
import numpy as np, torch
from torchvision.models.segmentation import deeplabv3_mobilenet_v3_large

p = argparse.ArgumentParser()
p.add_argument("--checkpoint", default="training/runs/dms-all-research/best.pt")
p.add_argument("--classes", default="datasets/dms/model_classes.csv")
p.add_argument("--out", default="web_models")
p.add_argument("--image", help="optional photo to check that the web model agrees with the PyTorch model")
a = p.parse_args()

saved = torch.load(a.checkpoint, map_location="cpu", weights_only=True)
size = int(saved.get("size", 256))
m = deeplabv3_mobilenet_v3_large(weights=None, weights_backbone=None, num_classes=46, aux_loss=True)
m.classifier[-1] = torch.nn.Conv2d(m.classifier[-1].in_channels, 46, 1)
m.aux_classifier[-1] = torch.nn.Conv2d(m.aux_classifier[-1].in_channels, 46, 1)
m.load_state_dict(saved["state_dict"]); m.eval()

class Wrap(torch.nn.Module):          # same maths as camera_app.py: softmax -> best class + confidence
    def __init__(self, net): super().__init__(); self.net = net
    def forward(self, x):
        conf, cls = torch.softmax(self.net(x)["out"], 1).max(1)
        return cls.to(torch.uint8), (conf * 255).to(torch.uint8)

out = Path(a.out); out.mkdir(exist_ok=True)
dummy = torch.randn(1, 3, size, size); target = out / "dms_segmenter.onnx"
kw = dict(input_names=["image"], output_names=["classes", "confidence"], opset_version=17)
try: torch.onnx.export(Wrap(m).eval(), dummy, str(target), dynamo=False, **kw)
except TypeError: torch.onnx.export(Wrap(m).eval(), dummy, str(target), **kw)

names = [""] * 46
with open(a.classes, newline="", encoding="utf-8") as f:
    for r in csv.DictReader(f): names[int(r["model_channel"])] = r["material_name"]
(out / "dms_classes.json").write_text(json.dumps({"size": size, "names": names}))
print(f"Wrote {target} ({target.stat().st_size/1e6:.1f} MB) and dms_classes.json (input {size}x{size})")

if a.image:
    import cv2, onnxruntime as ort
    img = cv2.cvtColor(cv2.resize(cv2.imread(a.image), (size, size)), cv2.COLOR_BGR2RGB).astype(np.float32) / 255
    x = ((img - [.485, .456, .406]) / [.229, .224, .225]).transpose(2, 0, 1)[None].astype(np.float32)
    web = ort.InferenceSession(str(target)).run(None, {"image": x})[0][0]
    with torch.inference_mode(): ref = Wrap(m)(torch.from_numpy(x))[0][0].numpy()
    print(f"Check: browser model matches PyTorch on {100*(web==ref).mean():.1f}% of pixels (expect ~100%)")
