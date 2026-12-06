"""Primitive parts + material palette.

Every builder thinks in millimetres in its own local frame:
    x = width   (left -> right, as seen standing in front of the item)
    y = depth   (0 = back / wall side, grows toward the front)
    z = height  (0 = floor / item base)

The viewer (three.js, Y-up) receives parts as  pos=[x, z, y]  size=[w, h, d]
so a builder never has to care about that swap: use the helpers below.
"""

from __future__ import annotations

# --------------------------------------------------------------------------
# Materials. `tex` names a procedural texture made in the browser,
# `tex_size` = how many metres one texture tile covers.
# --------------------------------------------------------------------------
MATERIALS: dict[str, dict] = {
    # shell
    "wall": {"color": "#f4f3f0", "roughness": 0.95},
    "ceiling": {"color": "#fafafa", "roughness": 1.0},
    "floor_oak": {"color": "#ffffff", "roughness": 0.55, "tex": "oak_planks", "tex_size": 2.4},
    "loggia_tiles": {"color": "#9a9894", "roughness": 0.9},
    "outside_ground": {"color": "#7d9a6a", "roughness": 1.0},
    "window_frame": {"color": "#f2f2f2", "roughness": 0.5},
    "window_frame_dark": {"color": "#3b3e42", "roughness": 0.5},
    "glass": {"color": "#eef6f8", "roughness": 0.05, "opacity": 0.12, "metalness": 0.0},
    "sill": {"color": "#ececec", "roughness": 0.4},
    "railing_glass": {"color": "#cfe3ea", "roughness": 0.05, "opacity": 0.25},
    "metal_dark": {"color": "#2a2a2a", "roughness": 0.45, "metalness": 0.6},
    # cabinetry
    "ivory": {"color": "#e9e3d7", "roughness": 0.6},
    "cream": {"color": "#ddd5c6", "roughness": 0.6},
    "taupe": {"color": "#b3a089", "roughness": 0.6},
    "white_matt": {"color": "#f1f0ec", "roughness": 0.7},
    "anthracite": {"color": "#3a3b3d", "roughness": 0.6},
    "oak_veneer": {"color": "#ffffff", "roughness": 0.6, "tex": "oak_veneer", "tex_size": 1.2},
    "black_frame": {"color": "#141414", "roughness": 0.4, "metalness": 0.4},
    "shelf_grey": {"color": "#8f8d89", "roughness": 0.6},
    "handle_black": {"color": "#111111", "roughness": 0.35, "metalness": 0.5},
    "marble": {"color": "#ffffff", "roughness": 0.25, "tex": "marble", "tex_size": 1.6},
    "sink_black": {"color": "#1d1d1d", "roughness": 0.4},
    "hob_glass": {"color": "#0b0b0b", "roughness": 0.08, "metalness": 0.2},
    "appliance_steel": {"color": "#9ea1a3", "roughness": 0.3, "metalness": 0.8},
    # living
    "tv_screen": {"color": "#050505", "roughness": 0.12, "metalness": 0.3},
    "tv_body": {"color": "#121212", "roughness": 0.5},
    "boucle": {"color": "#ddd7cf", "roughness": 1.0},
    "fabric_grey": {"color": "#c9c8c5", "roughness": 1.0},
    "rug_olive": {"color": "#8a8266", "roughness": 1.0},
    "black_wood": {"color": "#1b1917", "roughness": 0.45},
    "oak_solid": {"color": "#ffffff", "roughness": 0.55, "tex": "oak_veneer", "tex_size": 0.8},
    "metal_brushed": {"color": "#b8b6b2", "roughness": 0.35, "metalness": 0.8},
    "plant_green": {"color": "#3f5a32", "roughness": 0.9},
    "pot_black": {"color": "#1a1a1a", "roughness": 0.5},
    "pot_terracotta": {"color": "#b06a48", "roughness": 0.85},
    "curtain_sheer": {"color": "#ffffff", "roughness": 1.0, "opacity": 0.55, "double": True},
    "curtain_linen": {"color": "#d8cbb3", "roughness": 1.0, "double": True},
    "lamp_shade": {"color": "#f3efe6", "roughness": 0.8, "double": True},
    "art_canvas": {"color": "#cfc6b8", "roughness": 0.9},
    "linen_white": {"color": "#f2efe9", "roughness": 1.0},
    "ceramic_white": {"color": "#f7f7f5", "roughness": 0.15},
    "ceramic_shadow": {"color": "#dcdedf", "roughness": 0.2},
    "shower_tray": {"color": "#d9d6d0", "roughness": 0.6},
    "mirror": {"color": "#e9eef0", "roughness": 0.08, "metalness": 0.85},
    "tiles_grey": {"color": "#d6d3cd", "roughness": 0.45},
    "linen_sand": {"color": "#cbb89a", "roughness": 1.0},
    "linen_sage": {"color": "#a7b29a", "roughness": 1.0},
    # emissive
    "led_warm": {"color": "#ffd9a0", "emissive": "#ffc477", "emissive_intensity": 2.5, "light_only": True},
    "downlight": {"color": "#ffffff", "emissive": "#fff2dd", "emissive_intensity": 3.0, "light_only": True},
    "bulb": {"color": "#ffffff", "emissive": "#ffe2b5", "emissive_intensity": 4.0, "light_only": True},
}

# Named colour shortcuts usable in any `color:` param in a design file.
# Anything else is taken as a literal (#rrggbb) and becomes an ad-hoc material.


def mat(name_or_hex: str | None, fallback: str) -> str | dict:
    """Resolve a material param: palette name, '#hex' colour, or fallback."""
    if not name_or_hex:
        return fallback
    if name_or_hex in MATERIALS:
        return name_or_hex
    if isinstance(name_or_hex, str) and name_or_hex.startswith("#"):
        return {"color": name_or_hex, "roughness": 0.6}
    return fallback


# --------------------------------------------------------------------------
# Primitive helpers (all mm, builder-local frame, see module doc)
# --------------------------------------------------------------------------
def box(x0, x1, y0, y1, z0, z1, m, **extra) -> dict:
    """Axis-aligned box from min/max corners."""
    x0, x1 = sorted((x0, x1))
    y0, y1 = sorted((y0, y1))
    z0, z1 = sorted((z0, z1))
    p = {
        "s": "box",
        "size": [x1 - x0, z1 - z0, y1 - y0],
        "pos": [(x0 + x1) / 2, (z0 + z1) / 2, (y0 + y1) / 2],
        "m": m,
    }
    p.update(extra)
    return p


def rbox(x0, x1, y0, y1, z0, z1, m, r=40, **extra) -> dict:
    """Box with rounded edges (radius r mm)."""
    p = box(x0, x1, y0, y1, z0, z1, m, **extra)
    p["s"] = "rbox"
    p["r"] = min(r, p["size"][0] / 2 - 1, p["size"][1] / 2 - 1, p["size"][2] / 2 - 1)
    return p


def cyl(cx, cy, z0, z1, r, m, r_top=None, seg=32, **extra) -> dict:
    """Vertical cylinder (or cone when r_top differs) standing on z0."""
    p = {
        "s": "cyl",
        "r": r,
        "r_top": r if r_top is None else r_top,
        "h": z1 - z0,
        "pos": [cx, (z0 + z1) / 2, cy],
        "seg": seg,
        "m": m,
    }
    p.update(extra)
    return p


def sphere(cx, cy, cz, r, m, sx=1.0, sy=1.0, sz=1.0, **extra) -> dict:
    p = {"s": "sphere", "r": r, "pos": [cx, cz, cy], "scale": [sx, sz, sy], "m": m}
    p.update(extra)
    return p


def light(x, y, z, kind="point", color="#ffd7a8", intensity=1.0, distance=6.0, **extra) -> dict:
    """A light source. Only switched on in the viewer's 'evening' mode."""
    p = {"s": "light", "kind": kind, "pos": [x, z, y], "color": color,
         "intensity": intensity, "distance": distance}
    p.update(extra)
    return p


def rotated(part: dict, ry_deg: float) -> dict:
    part["rot"] = [0, ry_deg, 0]
    return part
