"""The furniture catalogue as data: what an agent may put into `items:` of a design version."""

from __future__ import annotations

import copy
import math

from . import builders
from .parts import MATERIALS

# What each type is for, and what its parameters mean. Parameters not listed here keep their default
# and are still accepted (see `params` in describe()).
DOCS: dict[str, dict] = {
    "cabinet_run": {
        "what": "Row of cabinets (kitchen base/wall units, sideboards, TV units, bookcases, vitrines). "
                "Width = sum of fronts. Wall cabinets: same type with elev (e.g. 1450) and depth 350.",
        "params": {
            "fronts": "list of segments left->right: {w, kind, n, split, color, handle, shelf_color}. kind: door (n doors) | drawers "
                      "(n, or split=[heights from bottom]) | stack (drawers, tall) | open (shelves) | glass (n glass doors) "
                      "| appliance (integrated front, no handle) | blank (filler/end panel)",
            "depth": "carcass depth incl. front", "height": "total height incl. plinth", "plinth": "plinth height (0 for wall units)",
            "color": "carcass colour", "front_color": "front colour (default = color)", "interior_color": "inside/shelves",
            "handle": "bar | knob | none", "handle_pos": "top | middle | bottom", "shelves": "shelves in open/glass segments",
            "decor": "true = books/vases on open & glass shelves, figures = collectible figures on display bases, false = empty", "led_plinth": "LED strip under the plinth (evening light)",
            "led_under": "LED under wall units", "led_vertical": "vertical LED in glass segments",
        },
    },
    "wardrobe": {"what": "Full-height wardrobe (cabinet_run with wardrobe defaults: 600 deep, 2500 high, middle handles).",
                 "params": {"fronts": "as cabinet_run, e.g. [{w: 1000, kind: door, n: 2}]"}},
    "countertop": {"what": "Kitchen worktop slab with optional sink and hob. Put it on top of base cabinets (elev = cabinet height).",
                   "params": {"w": "length", "d": "depth", "t": "thickness", "sink": "{x: centre, w, d} or null",
                              "hob": "{x: centre, w, d} or null", "tap": "tap at the sink"}},
    "panel": {"what": "Plain board/box: backsplash, side panel, shelf, soffit, wall cladding.", "params": {"w": "width", "d": "depth", "h": "height"}},
    "tv": {"what": "Wall-mounted TV. Set elev = height of the bottom edge (~900-1100).", "params": {"inches": "screen diagonal", "depth": "body depth"}},
    "sofa": {"what": "Sofa, optionally with a chaise end.",
             "params": {"w": "width", "d": "seat depth", "seat_h": "seat height", "back_h": "back height", "arm_w": "armrest width",
                        "cushions": "seat cushions", "legs": "visible legs", "chaise": "depth of the chaise end (0 = straight sofa)",
                        "chaise_side": "left | right (seen from the front)", "rounded": "edge radius"}},
    "armchair": {"what": "Upholstered armchair.", "params": {"w": "width", "d": "depth", "seat_h": "seat height", "back_h": "back height"}},
    "chair": {"what": "Dining / desk chair.", "params": {"w": "width", "d": "depth", "seat_h": "seat height", "back_h": "back height", "legs": "leg material"}},
    "dining_table_round": {"what": "Round table on a pedestal.", "params": {"dia": "diameter", "h": "height", "base": "fluted | column"}},
    "dining_table_rect": {"what": "Rectangular table on four legs.", "params": {"w": "length", "d": "width", "h": "height", "legs": "leg material"}},
    "desk": {"what": "Desk (rectangular table, desk defaults 1400 x 650).", "params": {"w": "length", "d": "depth", "h": "height"}},
    "coffee_table_round": {"what": "Round coffee table.", "params": {"dia": "diameter", "h": "height"}},
    "side_table": {"what": "Small round side table.", "params": {"dia": "diameter", "h": "height"}},
    "rug": {"what": "Rug on the floor.", "params": {"w": "width", "d": "depth", "round": "round rug (w = diameter)"}},
    "curtain": {"what": "Pleated curtain hanging from the ceiling, along +x from the anchor. Put it ~100-150 in front of the window wall.",
                "params": {"w": "width", "h": "height (usually ceiling height - 50)", "folds": "number of folds", "depth": "fold depth", "track": "ceiling track"}},
    "pendant": {"what": "Pendant lamp (lit in the evening view).", "params": {"dia": "shade diameter", "drop_to": "height of the shade bottom", "ceiling": "ceiling height"}},
    "plant": {"what": "Potted plant.", "params": {"h": "height", "pot_r": "pot radius", "spread": "foliage spread factor", "seed": "variation"}},
    "wall_art": {"what": "Framed picture. elev = height of its bottom edge.", "params": {"w": "width", "h": "height", "frame": "frame width"}},
    "box": {"what": "Generic box, centre anchored: placeholder for anything not in the catalogue.", "params": {"w": "width", "d": "depth", "h": "height"}},
    "bed": {"what": "Bed with headboard, linen and a throw. Head at -y: rot 0 = head against the wall behind (y smaller).",
            "params": {"w": "mattress width (900/1400/1600/1800)", "l": "length", "h": "mattress top height", "linen": "duvet colour", "throw": "throw colour"}},
    "nightstand": {"what": "Bedside table with a drawer.", "params": {"w": "width", "d": "depth", "h": "height", "drawer": "drawer front colour"}},
    "toilet": {"what": "Toilet (wall-hung by default) with flush plate. Back at -y.", "params": {"w": "width", "d": "depth", "wall_hung": "wall-hung (else floor-standing)"}},
    "vanity": {"what": "Washbasin on a hanging cabinet with a mirror above. Back at -y.", "params": {"w": "width", "d": "depth", "h": "basin top height", "mirror": "mirror above"}},
    "bathtub": {"what": "Built-in bathtub with panel.", "params": {"w": "length", "d": "width", "h": "rim height"}},
    "shower": {"what": "Flush shower floor with glass panel along the front (+y) and a rain head.", "params": {"w": "width", "d": "depth", "glass": "glass panel", "glass_w": "glass panel width"}},
    "washer": {"what": "Washing machine (front +y); stacked = dryer on top.", "params": {"w": "width", "d": "depth", "h": "height", "stacked": "dryer on top"}},
}

COMMON = {
    "id": "unique id within the version (lowercase, e.g. sofa, chair-1)",
    "type": "one of the catalogue types",
    "label": "name shown on the plan and in the 3D view (write it in the flat's language)",
    "at": "[x, y] in mm, room coordinates: the item's anchor point",
    "rot": "degrees: 0 = front faces +y, 90 = +x, -90 = -x, 180 = -y",
    "elev": "height of the item's base above the floor (wall cabinets, TV, pictures)",
    "params": "type-specific parameters (see each type); colours are material names or '#rrggbb'",
    "hidden": "true = keep in the file but don't show",
}


def _footprint(t: str) -> dict:
    fn, defaults, _ = builders.BUILDERS[t]
    xs, ys, zs = [], [], []
    for p in fn(copy.deepcopy(defaults)):
        if p["s"] in ("box", "rbox"):
            w, h, d = p["size"]
            cx, cz, cy = p["pos"]
            xs += [cx - w / 2, cx + w / 2]
            ys += [cy - d / 2, cy + d / 2]
            zs += [cz - h / 2, cz + h / 2]
        elif p["s"] in ("cyl", "sphere"):
            r = p["r"]
            cx, cz, cy = p["pos"]
            h = p.get("h", 2 * r)
            xs += [cx - r, cx + r]
            ys += [cy - r, cy + r]
            zs += [cz - h / 2, cz + h / 2]
    if not xs:
        return {}
    return {"x": [round(min(xs)), round(max(xs))], "y": [round(min(ys)), round(max(ys))], "z": [round(min(zs)), round(max(zs))]}


def _json_safe(v):
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    return v


def describe(t: str) -> dict:
    if t not in builders.BUILDERS:
        raise ValueError(f"unknown type '{t}' (known: {', '.join(builders.BUILDERS)})")
    _, defaults, anchor = builders.BUILDERS[t]
    doc = DOCS.get(t, {})
    pd = doc.get("params", {})
    params = {k: {"default": _json_safe(copy.deepcopy(v)), **({"doc": pd[k]} if k in pd else {})} for k, v in defaults.items()}
    return {"type": t, "what": doc.get("what", ""), "anchor": anchor,
            "default_extent_mm": _footprint(t), "params": params}


def catalog() -> list[dict]:
    return [{"type": t, "what": DOCS.get(t, {}).get("what", ""), "anchor": a}
            for t, (_, _, a) in builders.BUILDERS.items()]


def materials() -> dict[str, str]:
    """Material name -> colour (textured materials report their base colour)."""
    return {k: v.get("color", "") + (f" (texture {v['tex']})" if v.get("tex") else "") for k, v in MATERIALS.items()}
