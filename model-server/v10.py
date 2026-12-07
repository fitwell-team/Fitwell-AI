"""Fitwell v10: five readings of a material from one model.

  material type (17, same as v9)  ·  pattern  ·  texture  ·  colour  ·  look & feel

Shared by the training script (training/v10/train_v10.py) and, later, the model server, so both use the same
labels. Colour is measured straight from the pixels (CIELAB, similarity.colour_feats), so it needs no labels;
the other four are learned heads on top of one 256-number embedding that is also used for "find similar".
"""
import re
import similarity as S

PATTERNS = ["Plain", "Cloudy / mottled", "Veined", "Chips / speckles", "Wood grain / planks", "Herringbone / chevron",
            "Square grid", "Long tiles, stack bond", "Brick / running bond", "Hexagon", "Octagon & dot",
            "Vertical lines (fluted / slatted)", "Framed panels", "Patterned tile"]
TEXTURES = ["Polished / glossy", "Smooth matte", "Rough / porous", "Wood grain", "Uneven glaze", "Ridged / relief"]
FEELS = ["warm", "cool", "rustic", "minimal", "luxurious", "natural", "industrial", "handmade", "soft", "bold",
         "classic", "modern"]
P2I = {p: i for i, p in enumerate(PATTERNS)}
X2I = {x: i for i, x in enumerate(TEXTURES)}

# The team's checked photo folders -> (type, pattern, texture). None = the folder mixes several, so no label.
FOLDERS = {
    "brick_floor": ("Terracotta", "Brick / running bond", "Rough / porous"),
    "brick_wall": ("Terracotta", "Brick / running bond", "Rough / porous"),
    "concrete_polished": ("Concrete", "Cloudy / mottled", "Polished / glossy"),
    "concrete_raw": ("Concrete", "Cloudy / mottled", "Rough / porous"),
    "cork": ("Misc", "Chips / speckles", "Rough / porous"),
    "marble_dark": ("Marble", "Veined", "Polished / glossy"),
    "marble_white_veined": ("Marble", "Veined", "Polished / glossy"),
    "microcement": ("Microcement", "Cloudy / mottled", "Smooth matte"),
    "paint_matte": ("Plaster", "Plain", "Smooth matte"),
    "panel_fluted": ("Wall panel", "Vertical lines (fluted / slatted)", "Ridged / relief"),
    "panel_slatted": ("Wall panel", "Vertical lines (fluted / slatted)", "Ridged / relief"),
    "panel_wainscot": ("Wall panel", "Framed panels", "Ridged / relief"),
    "plaster_lime": ("Plaster", "Cloudy / mottled", "Smooth matte"),
    "plaster_venetian": ("Plaster", "Cloudy / mottled", "Polished / glossy"),
    "porcelain_marble_look": ("Ceramic", "Veined", "Polished / glossy"),
    "porcelain_wood_look": ("Ceramic", "Wood grain / planks", "Smooth matte"),
    "stone_limestone": ("Stone", "Cloudy / mottled", "Smooth matte"),
    "stone_slate": ("Stone", None, "Rough / porous"),
    "stone_travertine": ("Stone", None, "Rough / porous"),
    "terracotta_floor": ("Terracotta", None, "Rough / porous"),
    "terrazzo_large_chip": ("Terrazzo", "Chips / speckles", "Polished / glossy"),
    "terrazzo_small_chip": ("Terrazzo", "Chips / speckles", "Polished / glossy"),
    "tile_encaustic": ("Ceramic", "Patterned tile", "Smooth matte"),
    "tile_hexagon": ("Ceramic", "Hexagon", None),
    "tile_long_stack": ("Ceramic", "Long tiles, stack bond", None),
    "tile_octagon_dot": ("Ceramic", "Octagon & dot", None),
    "tile_subway": ("Ceramic", "Brick / running bond", "Polished / glossy"),
    "wood_dark_walnut": ("Wood", "Wood grain / planks", "Wood grain"),
    "wood_oak_herringbone": ("Wood", "Herringbone / chevron", "Wood grain"),
    "wood_oak_planks": ("Wood", "Wood grain / planks", "Wood grain"),
    "wood_whitewashed": ("Wood", "Wood grain / planks", "Wood grain"),
    "zellige": ("Zellige", "Square grid", "Uneven glaze"),
    "zellige_modern": ("Zellige", None, "Uneven glaze"),
}

# Names say a lot about the pattern ("Oak herringbone", "Hexagon tile 04") -------------------------------
_PAT_KW = [("Herringbone / chevron", r"herringbone|chevron|parquet"), ("Hexagon", r"hexagon|\bhex\b"),
           ("Octagon & dot", r"octagon|cabochon"), ("Long tiles, stack bond", r"stack.?bond|stacked"),
           ("Brick / running bond", r"subway|brick|running.?bond|metro tile"), ("Chips / speckles", r"terrazz|speckl|chips?\b"),
           ("Vertical lines (fluted / slatted)", r"flut|slat|reeded|ribbed|grooved"), ("Framed panels", r"wainscot|boiserie|moulding|molding"),
           ("Patterned tile", r"encaustic|cement tile|hydraulic|patterned tile|majolica"), ("Veined", r"marble|vein|calacatta|carrara"),
           ("Square grid", r"zellige|square tile|mosaic"), ("Wood grain / planks", r"plank|wood ?floor|floorboard")]
_PAT_BY_TYPE = {"Wood": "Wood grain / planks", "Marble": "Veined", "Terrazzo": "Chips / speckles",
                "Microcement": "Cloudy / mottled", "Concrete": "Cloudy / mottled"}
_TEX_BY_TYPE = {"Wood": "Wood grain", "Zellige": "Uneven glaze", "Marble": "Polished / glossy", "Terrazzo": "Polished / glossy",
                "Concrete": "Rough / porous", "Stone": "Rough / porous", "Terracotta": "Rough / porous",
                "Plaster": "Smooth matte", "Microcement": "Smooth matte"}


def pattern_from_name(name, typ):
    s = (name or "").lower()
    for p, rx in _PAT_KW:
        if re.search(rx, s): return P2I[p]
    return P2I[_PAT_BY_TYPE[typ]] if typ in _PAT_BY_TYPE else -1


def texture_default(typ):
    return X2I[_TEX_BY_TYPE[typ]] if typ in _TEX_BY_TYPE else -1


GEN_LABELS = {"Terrazzo": ("Chips / speckles", "Polished / glossy"), "Zellige": ("Square grid", "Uneven glaze"),
              "Microcement": ("Cloudy / mottled", "Smooth matte"), "Wall panel": (None, "Ridged / relief")}

# Describable Textures Dataset (DTD) classes that say something about a building surface -> (pattern, texture)
DTD_MAP = {"bumpy": (None, "Rough / porous"), "cracked": (None, "Rough / porous"), "porous": (None, "Rough / porous"),
           "pitted": (None, "Rough / porous"), "grooved": ("Vertical lines (fluted / slatted)", "Ridged / relief"),
           "honeycombed": ("Hexagon", None), "marbled": ("Veined", "Polished / glossy"), "veined": ("Veined", None),
           "smeared": ("Cloudy / mottled", None), "stained": ("Cloudy / mottled", None), "blotchy": ("Cloudy / mottled", None),
           "speckled": ("Chips / speckles", None), "sprinkled": ("Chips / speckles", None), "grid": ("Square grid", None),
           "chequered": ("Square grid", None), "pleated": (None, "Ridged / relief")}


def lab(p, table):
    return -1 if p is None else table[p]


def build_head10():
    import torch, torch.nn as nn, torch.nn.functional as Fn

    class Head10(nn.Module):
        def __init__(s, dino_dim=1536, col_dim=S.COLOUR_DIM, emb=256):
            super().__init__()
            s.col = nn.Sequential(nn.Linear(col_dim, 64), nn.GELU())
            s.mlp = nn.Sequential(nn.Linear(dino_dim + 64, 1024), nn.GELU(), nn.Dropout(0.1),
                                  nn.Linear(1024, 512), nn.GELU(), nn.Linear(512, emb))
            # (not called 'type': nn.Module already has a .type() method)
            s.h_type = nn.Linear(emb, len(S.TYPES)); s.h_pattern = nn.Linear(emb, len(PATTERNS))
            s.h_texture = nn.Linear(emb, len(TEXTURES)); s.h_feel = nn.Linear(emb, len(FEELS))

        def forward(s, f, c):
            z = s.mlp(torch.cat([f, s.col(c)], 1))
            return dict(emb=Fn.normalize(z, dim=1), type=s.h_type(z), pattern=s.h_pattern(z),
                        texture=s.h_texture(z), feel=s.h_feel(z))

    return Head10
