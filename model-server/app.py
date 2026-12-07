"""Fitwell model server (Gradio): upload an image, get every material with matches, groups and passports.

The model runs on the Space's CPU, not on ZeroGPU. ZeroGPU gives website visitors only a few minutes of GPU
a day, which stopped Fitwell AI after one or two photos. The models are small (DINOv2-small, a small Fitwell
head, SAM-base, CLIP-base), so CPU is fast enough and has no daily limit.
"""
import os
os.environ["FITWELL_DEVICE"] = "cpu"   # must be set before pipeline is imported

import json
import spaces
import gradio as gr
import gradio_client.utils as gcu
from pipeline import Fitwell

# Work around a Gradio/pydantic bug ("argument of type 'bool' is not iterable") when building the API page
_orig_schema = gcu._json_schema_to_python_type
def _safe_schema(schema, defs=None):
    return "Any" if isinstance(schema, bool) else _orig_schema(schema, defs)
gcu._json_schema_to_python_type = _safe_schema

# A 24 x 24 grid of SAM points finds small samples (mosaics, chips) and keeps a board at ~20 s on CPU.
model = Fitwell(points_per_side=24)


def analyze(image, mode="board", x=0.5, y=0.5):
    """board: every material on a mood board. single: one material photo.
    point: the material under the point (x, y from 0 to 1) that the user clicked, with its outline."""
    if image is None:
        raise gr.Error("Please upload an image.")
    mode = mode if mode in ("board", "single", "point") else "board"
    result = model.analyse(image, mode=mode, x=float(x if x is not None else 0.5), y=float(y if y is not None else 0.5))
    return json.dumps(result)


def plan(image, width_m=0):
    """2D floor plan image -> walls, doors, windows and rooms (metres), for the Fitwell planner."""
    import tempfile, plan_to_room
    if image is None:
        raise gr.Error("Please upload a floor plan image.")
    with tempfile.NamedTemporaryFile(suffix=".png") as f:
        image.convert("RGB").save(f.name)
        try:
            detected = plan_to_room.detect(f.name, width_m=float(width_m) if width_m else None)
        except SystemExit as e:
            raise gr.Error(str(e) or "No walls found. Use a clean plan with dark walls on white.")
    return json.dumps(detected["plan"])


@spaces.GPU(duration=10)
def gpu_check():
    """Not used by the website. A ZeroGPU Space must have at least one GPU function to start."""
    return "ok"


with gr.Blocks(title="Fitwell model server") as demo:
    gr.Markdown("# Fitwell model server\nMood board: every material on the board. Single: one material photo. "
                "Point: the material under a clicked point. "
                "Returns 5 matches from 3,246 CC0 materials, each with a material passport.")
    with gr.Row():
        with gr.Column():
            image = gr.Image(type="pil", label="Mood board or material photo")
            mode = gr.Radio(["board", "single", "point"], value="board", label="Mode")
            with gr.Row():
                x = gr.Number(0.5, label="Point x (0-1, point mode)")
                y = gr.Number(0.5, label="Point y (0-1, point mode)")
            run = gr.Button("Find materials", variant="primary")
        out = gr.Code(language="json", label="Materials, matches and passports (JSON)")
    run.click(analyze, inputs=[image, mode, x, y], outputs=out, api_name="analyze")
    with gr.Row(visible=False):
        plan_img = gr.Image(type="pil"); plan_w = gr.Number(0); plan_out = gr.Code()
        gr.Button("plan").click(plan, inputs=[plan_img, plan_w], outputs=plan_out, api_name="plan")
    gr.Button("GPU check", visible=False).click(gpu_check, outputs=out, api_name="gpu_check")

if __name__ == "__main__":
    demo.queue(max_size=20).launch(show_error=True, ssr_mode=False)  # send the real error text to the website
