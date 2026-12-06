"""2D floor plan (SVG, and PNG for agents) of a built scene, drawn like an architect's furniture plan.

Same geometry as the 3D view: every item's parts are projected onto the floor.
SVG units = millimetres in the room's own coordinates: x to the right, y down the page.
"""

from __future__ import annotations

import math
from html import escape

from .parts import MATERIALS
from .shell import edges

TEX_COLORS = {"oak_planks": "#d8bd92", "oak_veneer": "#cfa877", "marble": "#ecebe8"}
NO_LABEL = {"chair", "curtain", "plant", "wall_art", "pendant", "panel", "countertop", "tv", "rug",
            "coffee_table_round", "side_table", "box", "nightstand"}
LABEL_FONT = 150
WALL_FILL = "#2b2b2b"


def _color(m) -> str:
    d = MATERIALS.get(m, {}) if isinstance(m, str) else (m or {})
    if d.get("tex") in TEX_COLORS:
        return TEX_COLORS[d["tex"]]
    return d.get("color", "#cccccc")


def _rot(x, y, deg):
    a = math.radians(deg)
    # three.js rotation.y: x' = x cos + z sin, z' = -x sin + z cos  (z = room y)
    return x * math.cos(a) + y * math.sin(a), -x * math.sin(a) + y * math.cos(a)


def _to_room(item, lx, ly):
    rx, ry = _rot(lx, ly, item["rot"])
    return rx + item["at"][0], ry + item["at"][1]


def _poly(pts):
    return " ".join(f"{x:.0f},{y:.0f}" for x, y in pts)


def _part_shape(item, p):
    """Return ('poly', pts) or ('circle', cx, cy, r) in room mm, or None."""
    if p["s"] in ("box", "rbox"):
        w, _, d = p["size"]
        cx, _, cy = p["pos"]
        pr = (p.get("rot") or [0, 0, 0])[1]
        corners = [(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)]
        pts = []
        for ux, uy in corners:
            ux, uy = _rot(ux, uy, pr)
            pts.append(_to_room(item, cx + ux, cy + uy))
        return ("poly", pts)
    if p["s"] in ("cyl", "sphere"):
        r = max(p["r"], p.get("r_top", p["r"])) * (max(p.get("scale", [1, 1, 1])[0], p.get("scale", [1, 1, 1])[2]))
        cx, cy = _to_room(item, p["pos"][0], p["pos"][2])
        return ("circle", cx, cy, r)
    return None


def _shape_svg(shape, fill, stroke, extra=""):
    if shape[0] == "poly":
        return f'<polygon points="{_poly(shape[1])}" fill="{fill}" stroke="{stroke}" {extra}/>'
    _, cx, cy, r = shape
    return f'<circle cx="{cx:.0f}" cy="{cy:.0f}" r="{r:.0f}" fill="{fill}" stroke="{stroke}" {extra}/>'


def _dim(x1, y1, x2, y2, off, text=None, cls="dim"):
    """Dimension line between two points, offset perpendicular by `off` mm."""
    L = math.hypot(x2 - x1, y2 - y1)
    if L < 1:
        return ""
    nx, ny = -(y2 - y1) / L, (x2 - x1) / L
    a = (x1 + nx * off, y1 + ny * off)
    b = (x2 + nx * off, y2 + ny * off)
    t = 60
    ang = math.degrees(math.atan2(y2 - y1, x2 - x1))
    if ang > 90 or ang <= -90:
        ang -= 180
    mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    label = text if text is not None else f"{L:.0f}"
    return (
        f'<g class="{cls}">'
        f'<line x1="{x1:.0f}" y1="{y1:.0f}" x2="{a[0]:.0f}" y2="{a[1]:.0f}" class="ext"/>'
        f'<line x1="{x2:.0f}" y1="{y2:.0f}" x2="{b[0]:.0f}" y2="{b[1]:.0f}" class="ext"/>'
        f'<line x1="{a[0]:.0f}" y1="{a[1]:.0f}" x2="{b[0]:.0f}" y2="{b[1]:.0f}"/>'
        f'<line x1="{a[0] - t:.0f}" y1="{a[1] + t:.0f}" x2="{a[0] + t:.0f}" y2="{a[1] - t:.0f}"/>'
        f'<line x1="{b[0] - t:.0f}" y1="{b[1] + t:.0f}" x2="{b[0] + t:.0f}" y2="{b[1] - t:.0f}"/>'
        f'<text x="{mx:.0f}" y="{my:.0f}" transform="rotate({ang:.1f} {mx:.0f} {my:.0f}) translate(0 -45)">{escape(str(label))}</text>'
        "</g>"
    )


def cameras_for(scene: dict, spec: dict) -> list[dict]:
    """Viewpoints shown as markers on the plan and rendered as stills (numbered 1..n):
    the version's own cameras first, then the room's standard ones."""
    out = []
    for name, c in (scene.get("cameras") or {}).items():
        out.append({"name": name, **c})
    for name, c in (spec.get("cameras") or {}).items():
        out.append({"name": name, **c})
    return out


def build_plan_svg(scene: dict, spec: dict) -> str:
    items = scene["items"]
    room = next(i for i in items if i["type"] == "room")
    H = room["info"]["height"]
    poly = spec["poly"]
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    bx0, by0, bx1, by1 = min(xs), min(ys), max(xs), max(ys)
    out = []
    vb = (bx0 - 1000, by0 - 850, bx1 - bx0 + 2350, by1 - by0 + 1970)
    out.append(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb[0]} {vb[1]} {vb[2]} {vb[3]}" class="plan">'
        "<style>"
        ".dim line{stroke:#8a8f96;stroke-width:7}.dim .ext{stroke-width:4;stroke-dasharray:30 25}"
        ".dim text,.dimx text{font:130px system-ui,sans-serif;fill:#6b7077;text-anchor:middle}"
        ".dimx line{stroke:#c2410c;stroke-width:10}.dimx .ext{stroke-width:5;stroke-dasharray:30 25}.dimx text{fill:#c2410c;font-weight:600;font-size:140px}"
        f".lbl{{font:500 {LABEL_FONT}px system-ui,sans-serif;fill:#1d1d1f;text-anchor:middle;dominant-baseline:central;pointer-events:none;paint-order:stroke;stroke:rgba(255,255,255,.75);stroke-width:30px}}"
        ".cam{cursor:pointer}.cam .wedge{opacity:0;transition:opacity .15s}.cam.active .wedge,.cam:hover .wedge{opacity:1}"
        ".cam circle{fill:#1d1d1f}.cam.active circle{fill:#c2410c}"
        ".cam text{font:600 120px system-ui;fill:#fff;text-anchor:middle;dominant-baseline:central;pointer-events:none}"
        ".hidden-lbl .lbl{display:none}.hidden-dim .dim,.hidden-dim .dimx{display:none}.hidden-cam .cam{display:none}"
        "</style>"
    )
    out.append('<g id="plan-main">')
    # floor
    out.append(f'<polygon points="{_poly(poly)}" fill="#f7f1e6" stroke="none"/>')
    # neighbouring spaces (loggia, hall)
    for h in spec.get("hints") or []:
        hx, hy, hw, hh = h["rect"]
        out.append(f'<rect x="{hx}" y="{hy}" width="{hw}" height="{hh}" fill="#ebe9e5"/>')
        out.append(f'<text x="{hx + hw / 2:.0f}" y="{hy + hh / 2:.0f}" class="lbl" style="font-size:130px;fill:#8a8f96">{escape(h["label"])}</text>')

    # room shell: full-height wall pieces + glass
    for p in room["parts"]:
        if p["s"] != "box":
            continue
        z0 = p["pos"][1] - p["size"][1] / 2
        z1 = p["pos"][1] + p["size"][1] / 2
        if p.get("wall") and z0 <= 0 and z1 >= H - 1:
            sh = _part_shape(room, p)
            out.append(_shape_svg(sh, WALL_FILL, WALL_FILL, 'stroke-width="4"'))
        elif p["m"] == "glass" or (p.get("railing") and p["m"] == "railing_glass"):
            sh = _part_shape(room, p)
            out.append(_shape_svg(sh, "#bfe0ef", "#4a90b8", 'stroke-width="8"'))
    for w in spec.get("extra_walls") or []:
        x_0, x_1, y_0, y_1 = w[:4]
        partial = len(w) > 4 and w[4] < H - 1  # e.g. a bathroom installation wall: lighter
        fill = "#c9c6c0" if partial else WALL_FILL
        out.append(f'<rect x="{x_0}" y="{y_0}" width="{x_1 - x_0}" height="{y_1 - y_0}" fill="{fill}"/>')
    # wall stubs drawn without the 'wall' flag (corridor) are omitted on purpose
    out += _door_swings(spec)

    # items: floor things first, overhead (wall cabinets, pendants) last as dashed outlines
    def top_z(it):
        zs = [it["elev"] + p["pos"][1] + p["size"][1] / 2 for p in it["parts"] if p["s"] in ("box", "rbox")]
        return max(zs) if zs else it["elev"] + 500

    def overhead(it):
        return it["elev"] >= 1200 or it["type"] == "pendant"

    order = sorted((i for i in items if i["type"] != "room" and not i.get("hidden")),
                   key=lambda i: (i["type"] != "rug", overhead(i), top_z(i)))
    for it in order:
        dashed = overhead(it)
        out.append(f'<g class="item" data-id="{escape(it["id"])}"><title>{escape(it["label"])}</title>')
        if it["type"] == "cabinet_run":
            p = it["params"]
            W = sum(f["w"] for f in p["fronts"])
            D = p["depth"]
            pts = [_to_room(it, x, y) for x, y in ((0, 0), (W, 0), (W, D), (0, D))]
            glass = any(f.get("kind") == "glass" for f in p["fronts"])
            fill = "none" if dashed else _color(p.get("interior_color") if glass else (p.get("front_color") or p.get("color")))
            extra = 'stroke-width="10" stroke-dasharray="50 35"' if dashed else 'stroke-width="9"'
            out.append(f'<polygon points="{_poly(pts)}" fill="{fill}" stroke="#333" {extra}/>')
            if not dashed:  # front divisions
                x = 0
                for f in p["fronts"][:-1]:
                    x += f["w"]
                    a, b = _to_room(it, x, D - 120), _to_room(it, x, D)
                    out.append(f'<line x1="{a[0]:.0f}" y1="{a[1]:.0f}" x2="{b[0]:.0f}" y2="{b[1]:.0f}" stroke="#333" stroke-width="6"/>')
                if any(f.get("kind") == "glass" for f in p["fronts"]):
                    a, b = _to_room(it, 0, D - 25), _to_room(it, W, D - 25)
                    out.append(f'<line x1="{a[0]:.0f}" y1="{a[1]:.0f}" x2="{b[0]:.0f}" y2="{b[1]:.0f}" stroke="#4a90b8" stroke-width="14"/>')
        else:
            for p in it["parts"]:
                if p["s"] == "light" or p["s"] not in ("box", "rbox", "cyl", "sphere"):
                    continue
                sh = _part_shape(it, p)
                if not sh:
                    continue
                if dashed:
                    out.append(_shape_svg(sh, "none", "#555", 'stroke-width="8" stroke-dasharray="40 30"'))
                else:
                    m = p["m"]
                    op = MATERIALS.get(m, {}).get("opacity", 1) if isinstance(m, str) else 1
                    out.append(_shape_svg(sh, _color(m), "#333", f'stroke-width="6" fill-opacity="{0.85 if op == 1 else 0.4}"'))
        out.append("</g>")

    # labels on top
    out.append('<g id="labels">')
    for it in order:
        if it["type"] in NO_LABEL or it.get("params", {}).get("plan_label") is False:
            continue
        xs, ys = [], []
        for p in it["parts"]:
            sh = _part_shape(it, p) if p["s"] != "light" else None
            if sh and sh[0] == "poly":
                xs += [q[0] for q in sh[1]]
                ys += [q[1] for q in sh[1]]
            elif sh:
                xs += [sh[1] - sh[3], sh[1] + sh[3]]
                ys += [sh[2] - sh[3], sh[2] + sh[3]]
        if not xs:
            continue
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        w, d = max(xs) - min(xs), max(ys) - min(ys)
        if it["elev"] >= 1200:
            continue  # overhead cabinets: the floor item below carries the label
        vertical = d > w
        room_len = (d if vertical else w) + 300
        text = None
        lbl = it["label"]
        base = lbl.split(" (")[0]
        no_num = " ".join(w for w in base.split(" ") if not any(c.isdigit() or c in "×Ø" for c in w))
        two = "" if " – " in base else " ".join(base.split(" ")[:2])
        for cand in (lbl, lbl.split(" – ")[-1].split(" (")[0], no_num, two, base.split(" ")[0]):
            if not cand:
                continue
            if len(cand) * LABEL_FONT * 0.55 <= room_len:
                text = cand
                break
        if not text:
            continue
        rot = f' transform="rotate(-90 {cx:.0f} {cy:.0f})"' if vertical else ""
        out.append(f'<text class="lbl" x="{cx:.0f}" y="{cy:.0f}"{rot}>{escape(text)}<title>{escape(it["label"])} · {_item_size(it)}</title></text>')
    out.append("</g>")

    # room dimensions: given in flat.yaml, else every edge of the outline
    if spec.get("dims"):
        for d in spec["dims"]:
            (a1, b1), (a2, b2) = d["from"], d["to"]
            out.append(_dim(a1, b1, a2, b2, d.get("offset", -500), d.get("label")))
    else:
        for e in edges(spec):
            (a1, b1), (a2, b2) = e["a"], e["b"]
            if abs(a2 - a1) + abs(b2 - b1) >= 400:
                out.append(_dim(a1, b1, a2, b2, -(e["t"] + 300)))
    # design-specific dimensions (clearances etc.)
    for d in scene.get("dims") or []:
        (x1, y1), (x2, y2) = d["from"], d["to"]
        out.append(_dim(x1, y1, x2, y2, d.get("offset", 0), d.get("label"), cls="dimx"))
    out.append("</g>")

    # camera markers
    out.append('<g id="cams">')
    for i, c in enumerate(cameras_for(scene, spec), 1):
        if "pos" not in c:
            continue
        x, y = c["pos"][0], c["pos"][1]
        lx, ly = c["look"][0], c["look"][1]
        a = math.atan2(ly - y, lx - x)
        hf = 2 * math.atan(math.tan(math.radians(c.get("fov", 55)) / 2) * 16 / 9)
        L = 1500
        p1 = (x + L * math.cos(a - hf / 2), y + L * math.sin(a - hf / 2))
        p2 = (x + L * math.cos(a + hf / 2), y + L * math.sin(a + hf / 2))
        out.append(f'<g class="cam" data-cam="{escape(c["name"])}"><title>{i}. {escape(c["name"])}</title>'
                   f'<polygon class="wedge" points="{x:.0f},{y:.0f} {p1[0]:.0f},{p1[1]:.0f} {p2[0]:.0f},{p2[1]:.0f}" fill="rgba(194,65,12,.16)" stroke="#c2410c" stroke-width="8"/>'
                   f'<circle cx="{x:.0f}" cy="{y:.0f}" r="105"/><text x="{x:.0f}" y="{y:.0f}">{i}</text></g>')
    out.append("</g>")
    # live camera (moved by the page)
    out.append('<g id="livecam" style="display:none"><polygon points="0,0 1100,-520 1100,520" fill="rgba(194,65,12,.18)" stroke="#c2410c" stroke-width="10"/>'
               '<circle r="90" fill="#c2410c"/></g>')
    # scale bar
    out.append(f'<g transform="translate({bx0 - 700} {by1 + 920})"><rect width="1000" height="40" fill="#6b7077"/>'
               '<text x="500" y="-110" class="lbl" style="font-size:120px;fill:#6b7077">1 m</text></g>')
    out.append("</svg>")
    return "".join(out)


def _item_size(it) -> str:
    p = it.get("params", {})
    t = it["type"]
    if t == "cabinet_run":
        return f'{sum(f["w"] for f in p["fronts"]):.0f}×{p["depth"]:.0f}'
    if "dia" in p:
        return f'Ø{p["dia"]:.0f}'
    if "w" in p and "d" in p:
        return f'{p["w"]:.0f}×{p["d"]:.0f}'
    return ""


def _door_swings(spec: dict) -> list[str]:
    """Quarter-circle door swings into the room, hinge at the `hinge` end of the opening."""
    out = []
    for e in edges(spec):
        horizontal = e["a"][1] == e["b"][1]
        face = e["a"][1] if horizontal else e["a"][0]
        for o in spec.get("openings") or []:
            if o["edge"] != e["i"] or o["kind"] not in ("door", "glass_door"):
                continue
            inward = -(e["n"][1] if horizontal else e["n"][0])
            if o.get("swing") == "out":  # opens away from this room: swing drawn on the other side of the wall
                inward, face = -inward, (e["a"][1] if horizontal else e["a"][0]) - inward * e["t"]
            else:
                face = e["a"][1] if horizontal else e["a"][0]
            a, b = o["at"]
            h, f = (a, b) if o.get("hinge", "a") == "a" else (b, a)
            r = abs(b - a)
            leaf = face + inward * r
            P = (lambda u, v: (u, v)) if horizontal else (lambda u, v: (v, u))
            hx, hy = P(h, face)
            fx, fy = P(f, face)
            lx, ly = P(h, leaf)
            sweep = 1 if ((f - h) * inward > 0) == horizontal else 0
            out.append(f'<path d="M {lx:.0f} {ly:.0f} L {hx:.0f} {hy:.0f} M {lx:.0f} {ly:.0f} A {r:.0f} {r:.0f} 0 0 {sweep} {fx:.0f} {fy:.0f}" '
                       'fill="none" stroke="#777" stroke-width="7" stroke-dasharray="40 30"/>')
    return out


def plan_png(svg: str, width: int = 1400) -> bytes:
    """Rasterize a plan SVG (white background) for clients that need an image."""
    import resvg_py  # imported lazily: only agents asking for images need it

    width = max(400, min(int(width), 3000))
    return bytes(resvg_py.svg_to_bytes(svg_string=svg, width=width, background="#ffffff"))
