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


def analyze(image, mode="board"):
    if image is None:
        raise gr.Error("Please upload an image.")
    result = model.analyse(image, mode=mode if mode in ("board", "single") else "board")
    return json.dumps(result)


@spaces.GPU(duration=10)
def gpu_check():
    """Not used by the website. A ZeroGPU Space must have at least one GPU function to start."""
    return "ok"


with gr.Blocks(title="Fitwell model server") as demo:
    gr.Markdown("# Fitwell model server\nMood board: every material on the board. Single: one material photo. "
                "Returns 5 matches from 3,246 CC0 materials, each with a material passport.")
    with gr.Row():
        with gr.Column():
            image = gr.Image(type="pil", label="Mood board or material photo")
            mode = gr.Radio(["board", "single"], value="board", label="Mode")
            run = gr.Button("Find materials", variant="primary")
        out = gr.Code(language="json", label="Materials, matches and passports (JSON)")
    run.click(analyze, inputs=[image, mode], outputs=out, api_name="analyze")
    gr.Button("GPU check", visible=False).click(gpu_check, outputs=out, api_name="gpu_check")

if __name__ == "__main__":
    demo.queue(max_size=20).launch(show_error=True)  # send the real error text to the website
