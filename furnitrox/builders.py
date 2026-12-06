"""Parametric furniture builders.

Each builder: params dict -> list of parts (see parts.py for the local frame).
Anchor (the item's `at` point and rotation pivot):
  * cabinetry / wall things  -> BACK-LEFT-BOTTOM corner  (easy to put against a wall)
  * free-standing furniture  -> CENTER of the footprint, floor level
`rot` in the design file: 0 = front faces +y (down the plan), 90 = front faces +x,
-90 = front faces -x, 180 = front faces -y.
"""

from __future__ import annotations

import math
import random

from .parts import box, cyl, light, mat, rbox, rotated, sphere

GAP = 3  # gap between fronts (mm)
FRONT = 19  # front thickness


# ---------------------------------------------------------------- helpers
def _handle(parts, x0, x1, z, y_front, length=300, kind="bar"):
    if kind in (None, "none", False):
        return
    w = x1 - x0
    length = min(length, w - 80)
    if length <= 20:
        return
    xc = (x0 + x1) / 2
    if kind == "bar":
        parts.append(box(xc - length / 2, xc + length / 2, y_front, y_front + 14, z - 6, z + 6, "handle_black"))
    elif kind == "knob":
        parts.append(cyl(xc, y_front + 10, z - 12, z + 12, 10, "handle_black", seg=12))


def _decor(parts, rng, x0, x1, y0, y1, z, max_h):
    """A few books / objects on a shelf so open shelving doesn't look dead."""
    x = x0 + rng.uniform(20, 80)
    palette = ["#2b2b2b", "#e8e2d4", "#7a6a58", "#bfb3a0", "#3c4a5a", "#9b8f7d", "#d9d4cc"]
    while x < x1 - 60:
        r = rng.random()
        if r < 0.45:  # row of books
            n = rng.randint(4, 12)
            for _ in range(n):
                t = rng.uniform(18, 40)
                if x + t > x1 - 20:
                    break
                h = min(max_h - 20, rng.uniform(180, 280))
                parts.append(box(x, x + t, y0 + 30, y0 + 30 + rng.uniform(150, 210), z, z + h,
                                 {"color": rng.choice(palette), "roughness": 0.8}, pick=False))
                x += t + 1
            x += rng.uniform(60, 160)
        elif r < 0.7:  # vase / object
            rr = rng.uniform(40, 80)
            h = min(max_h - 30, rng.uniform(100, 260))
            parts.append(cyl(x + rr, (y0 + y1) / 2, z, z + h, rr * 0.7,
                             {"color": rng.choice(["#1c1c1c", "#d8d2c4", "#c9b79c"]), "roughness": 0.4},
                             r_top=rr * 0.45, seg=16, pick=False))
            x += 2 * rr + rng.uniform(80, 200)
        else:
            x += rng.uniform(100, 250)


_SKIN = ["#f1d2b6", "#e8c09c", "#c98f68", "#f5ddc8"]
_HAIR = ["#141414", "#e0702a", "#2f8a3e", "#f0d25a", "#2d4fa8", "#e8e8e8", "#d2427a", "#6b3a1e"]
_CLOTH = ["#c8202a", "#1f3f8f", "#f2f2f2", "#2b2b2b", "#e9b21f", "#3a8f6a", "#7a3f9a", "#e06a1c", "#58b4d8"]


def _figure(parts, rng, cx, cy, z, H):
    """One stylised collectible figure on a round display base, facing +y."""
    m = lambda c: {"color": c, "roughness": 0.45}
    skin, hair = m(rng.choice(_SKIN)), m(rng.choice(_HAIR))
    top, legs_c = m(rng.choice(_CLOTH)), m(rng.choice(_CLOTH))
    chibi = rng.random() < 0.25
    br = H * (0.24 if chibi else 0.2)
    parts.append(cyl(cx, cy, z, z + 12, br, "pot_black", seg=24, pick=False))
    z += 12
    h = H - 12
    head_r = h * (0.2 if chibi else 0.085)
    leg_h = h * (0.25 if chibi else 0.45)
    torso_h = h - leg_h - 2 * head_r
    tw = head_r * (2.0 if chibi else 3.2)
    lw = tw * 0.3
    spread = rng.uniform(0.0, 0.25) * tw  # stance
    for s in (-1, 1):  # legs
        lx = cx + s * (tw / 4 + spread / 2)
        parts.append(box(lx - lw / 2, lx + lw / 2, cy - lw / 2, cy + lw / 2, z, z + leg_h, legs_c, pick=False))
    zt = z + leg_h
    parts.append(rbox(cx - tw / 2, cx + tw / 2, cy - tw * 0.28, cy + tw * 0.28, zt, zt + torso_h, top,
                      r=tw * 0.15, pick=False))
    aw = lw * 0.8
    raised = rng.choice([-1, 1, 0])
    for s in (-1, 1):  # arms: one may be raised
        ax = cx + s * (tw / 2 + aw / 2)
        if s == raised:
            parts.append(box(ax - aw / 2, ax + aw / 2, cy - aw / 2, cy + aw / 2, zt + torso_h * 0.6,
                             zt + torso_h * 0.6 + torso_h * 0.95, skin, pick=False))
        else:
            parts.append(box(ax - aw / 2, ax + aw / 2, cy - aw / 2, cy + aw / 2, zt + torso_h * 0.15,
                             zt + torso_h * 0.95, top, pick=False))
    zh = zt + torso_h + head_r
    parts.append(sphere(cx, cy, zh, head_r, skin, pick=False))
    parts.append(sphere(cx, cy - head_r * 0.15, zh + head_r * 0.25, head_r * 1.08, hair,
                        sx=1.05, sy=1.0, sz=0.85, pick=False))
    acc = rng.random()
    if acc < 0.3:  # wide-brim hat
        hat = m(rng.choice(["#e3c46a", "#2b2b2b", "#f2f2f2"]))
        zb = zh + head_r * 0.55
        parts.append(cyl(cx, cy, zb, zb + 6, head_r * 1.9, hat, seg=24, pick=False))
        parts.append(cyl(cx, cy, zb, zb + head_r * 0.8, head_r * 0.95, hat, seg=24, pick=False))
    elif acc < 0.6:  # sword held on the side
        s = rng.choice([-1, 1])
        sx = cx + s * (tw / 2 + aw * 1.6)
        parts.append(box(sx - 4, sx + 4, cy + aw, cy + aw + 8, zt - leg_h * 0.3, zt + torso_h * 1.3,
                         "metal_brushed", pick=False))
    elif acc < 0.75:  # cape
        parts.append(box(cx - tw * 0.6, cx + tw * 0.6, cy - tw * 0.38, cy - tw * 0.3, z + leg_h * 0.25,
                         zt + torso_h, m(rng.choice(_CLOTH)), pick=False))


def _figures(parts, rng, x0, x1, y0, y1, z, max_h):
    """Collectible (anime) figures on a shelf instead of books."""
    yc = (y0 + y1) / 2 + 20
    x = x0 + rng.uniform(20, 50)
    while True:
        H = min(max_h - 30, rng.uniform(200, 360))
        if H < 90:
            return
        fw = H * 0.55
        if x + fw > x1 - 15:
            return
        _figure(parts, rng, x + fw / 2, yc, z, H)
        x += fw + rng.uniform(50, 140)


# ---------------------------------------------------------------- cabinetry
CABINET_RUN = dict(
    depth=600, height=870, plinth=96, plinth_recess=50,
    color="ivory", front_color=None, interior_color="oak_veneer", back_color=None,
    frame_color="black_frame", handle="bar", handle_pos="top", handle_len=300,
    shelves=4, decor=True, led_plinth=False, led_vertical=False, led_under=False,
    fronts=[{"w": 600, "kind": "door"}],
)


def cabinet_run(p):
    """Row of cabinet segments. fronts: list of {w, kind, n|split, color, handle}.
    kinds: door (n doors), drawers (n or split=[heights from bottom]), stack (= drawers,
           for tall units), open (shelves), glass (n glass doors with black frame),
           appliance (integrated front, no handle), blank (filler / end panel).
    """
    parts = []
    D, Htot, PL = p["depth"], p["height"], p["plinth"]
    body = mat(p["color"], "ivory")
    front_m = mat(p["front_color"] or p["color"], "ivory")
    inner = mat(p["interior_color"], "oak_veneer")
    back_m = mat(p["back_color"] or p["interior_color"], "oak_veneer")
    frame = mat(p["frame_color"], "black_frame")
    rng = random.Random(hash((D, Htot, len(p["fronts"]))) & 0xFFFF)
    W = sum(f["w"] for f in p["fronts"])
    cd = D - FRONT  # carcass depth
    if PL > 0:
        parts.append(box(0, W, 0, D - p["plinth_recess"], 0, PL, body))
        if p["led_plinth"]:
            parts.append(box(0, W, D - p["plinth_recess"] - 4, D - p["plinth_recess"], 2, 8, "led_warm", pick=False))
            for i in range(max(1, int(W // 1200))):
                parts.append(light(W * (i + 0.5) / max(1, int(W // 1200)), D + 60, 40, intensity=0.25, distance=1.2))
    z0, z1 = PL, Htot
    x = 0
    for f in p["fronts"]:
        w, kind = f["w"], f.get("kind", "door")
        fm = mat(f.get("color"), front_m) if f.get("color") else front_m
        handle = f.get("handle", p["handle"])
        hz = {"top": lambda a, b: b - 40, "middle": lambda a, b: min(b - 40, 1050)}.get(p["handle_pos"], lambda a, b: a + 40)
        x0, x1 = x, x + w
        if kind in ("open", "glass"):
            t = 18
            parts.append(box(x0, x1, 0, 8, z0, z1, back_m))  # back
            # sides: outer ends of the run show the carcass colour, inner divisions the interior
            parts.append(box(x0, x0 + t, 0, cd, z0, z1, body if x0 == 0 else inner))
            parts.append(box(x1 - t, x1, 0, cd, z0, z1, body if abs(x1 - W) < 0.5 else inner))
            parts.append(box(x0, x1, 0, cd, z0, z0 + t, inner))  # bottom
            parts.append(box(x0, x1, 0, cd, z1 - t, z1, inner))  # top
            ns = f.get("shelves", p["shelves"])
            step = (z1 - z0 - 2 * t) / (ns + 1)
            for i in range(ns + 1):
                zs = z0 + t + i * step
                if i > 0:
                    parts.append(box(x0 + t, x1 - t, 8, cd - 10, zs - 9, zs + 9, f.get("shelf_color", "shelf_grey")))
                dec = f.get("decor", p["decor"])
                if dec == "figures":
                    _figures(parts, rng, x0 + t, x1 - t, 8, cd - 10, zs + 9, step - 20)
                elif dec:
                    _decor(parts, rng, x0 + t, x1 - t, 8, cd - 10, zs + 9, step - 20)
            if p["led_vertical"]:
                parts.append(box(x0 + t, x0 + t + 6, cd - 30, cd - 20, z0 + t, z1 - t, "led_warm", pick=False))
                parts.append(box(x1 - t - 6, x1 - t, cd - 30, cd - 20, z0 + t, z1 - t, "led_warm", pick=False))
                parts.append(light((x0 + x1) / 2, cd - 60, (z0 + z1) / 2, intensity=0.35, distance=1.5))
            if kind == "glass":
                n = f.get("n", 1)
                dw = w / n
                fr = f.get("frame", 22)
                for i in range(n):
                    a, b = x0 + i * dw + GAP / 2, x0 + (i + 1) * dw - GAP / 2
                    yf0, yf1 = cd, D
                    parts.append(box(a, b, yf0, yf1, z1 - fr, z1, frame))
                    parts.append(box(a, b, yf0, yf1, z0, z0 + fr, frame))
                    parts.append(box(a, a + fr, yf0, yf1, z0, z1, frame))
                    parts.append(box(b - fr, b, yf0, yf1, z0, z1, frame))
                    parts.append(box(a + fr, b - fr, yf0 + 6, yf0 + 10, z0 + fr, z1 - fr, "glass", pick=True))
        else:
            parts.append(box(x0, x1, 0, cd, z0, z1, body))
            if kind == "blank":
                parts.append(box(x0, x1, cd, D, z0, z1, fm))
            elif kind in ("drawers", "stack"):
                if "split" in f:
                    hs = f["split"]
                else:
                    n = f.get("n", 2)
                    hs = [(z1 - z0) / n] * n
                zz = z0
                for h in hs:
                    a, b = zz + GAP / 2, zz + h - GAP / 2
                    parts.append(box(x0 + GAP / 2, x1 - GAP / 2, cd, D, a, b, fm))
                    if kind == "drawers":
                        _handle(parts, x0, x1, b - 40, D, p["handle_len"], handle)
                    else:
                        _handle(parts, x0, x1, hz(a, b), D, p["handle_len"], handle)
                    zz += h
            else:  # door / appliance
                n = f.get("n", 1) if kind == "door" else 1
                dw = w / n
                for i in range(n):
                    a, b = x0 + i * dw + GAP / 2, x0 + (i + 1) * dw - GAP / 2
                    parts.append(box(a, b, cd, D, z0 + GAP / 2, z1 - GAP / 2, fm))
                    if kind == "door":
                        _handle(parts, a, b, hz(z0, z1), D, p["handle_len"], handle)
                if kind == "appliance":
                    _handle(parts, x0, x1, z1 - 40, D, p["handle_len"], handle)
        x = x1
    if p["led_under"]:
        parts.append(box(0, W, cd - 60, cd - 50, z0 - 6, z0, "led_warm", pick=False))
        for i in range(max(1, int(W // 900))):
            parts.append(light(W * (i + 0.5) / max(1, int(W // 900)), cd - 50, z0 - 80, intensity=0.5, distance=1.6))
    return parts


COUNTERTOP = dict(
    w=3950, d=620, t=38, color="marble",
    sink=None,  # {x: center, w: 500, d: 400}
    hob=None,  # {x: center, w: 590, d: 520}
    tap=True,
)


def countertop(p):
    W, D, T = p["w"], p["d"], p["t"]
    m = mat(p["color"], "marble")
    parts = [box(0, W, 0, D, 0, T, m)]
    s = p["sink"]
    if s:
        sw, sd = s.get("w", 500), s.get("d", 400)
        sx, sy = s["x"], s.get("y", D / 2)
        parts.append(box(sx - sw / 2, sx + sw / 2, sy - sd / 2, sy + sd / 2, T - 1, T + 1, "sink_black"))
        if p["tap"]:
            ty = sy - sd / 2 - 50
            parts.append(cyl(sx, ty, T, T + 330, 16, "handle_black", seg=16))
            parts.append(box(sx - 10, sx + 10, ty, ty + 200, T + 310, T + 330, "handle_black"))
            parts.append(cyl(sx, ty + 195, T + 260, T + 330, 11, "handle_black", seg=12))
    h = p["hob"]
    if h:
        hw, hd = h.get("w", 590), h.get("d", 520)
        hx, hy = h["x"], h.get("y", D / 2)
        parts.append(box(hx - hw / 2, hx + hw / 2, hy - hd / 2, hy + hd / 2, T, T + 5, "hob_glass"))
    return parts


PANEL = dict(w=1000, d=20, h=1000, color="ivory")


def panel(p):
    """Generic box. Anchor back-left-bottom. Use for backsplash, side panels, soffits, shelves."""
    return [box(0, p["w"], 0, p["d"], 0, p["h"], mat(p["color"], "ivory"))]


TV = dict(inches=65, depth=28)


def tv(p):
    """Wall-mounted TV. Anchor: back-centre of the BOTTOM edge (set elev = bottom height)."""
    diag = p["inches"] * 25.4
    w, h = diag * 16 / math.hypot(16, 9), diag * 9 / math.hypot(16, 9)
    d = p["depth"]
    return [
        box(-w / 2, w / 2, 0, d, 0, h, "tv_body"),
        box(-w / 2 + 6, w / 2 - 6, d, d + 1, 6, h - 6, "tv_screen"),
    ]


# ---------------------------------------------------------------- seating
SOFA = dict(w=2400, d=980, seat_h=420, back_h=780, arm_w=180, color="boucle", rounded=120, cushions=3, legs=False,
            chaise=0, chaise_side="left")  # chaise = total depth of the chaise end in mm (0 = straight sofa)


def sofa(p):
    """Sofa. Anchor centre, floor. Front +y."""
    W, D = p["w"], p["d"]
    m = mat(p["color"], "boucle")
    r = p["rounded"]
    x0, x1, y0, y1 = -W / 2, W / 2, -D / 2, D / 2
    base_z = 60 if p["legs"] else 0
    parts = []
    if p["legs"]:
        for lx in (x0 + 60, x1 - 60):
            for ly in (y0 + 60, y1 - 60):
                parts.append(cyl(lx, ly, 0, base_z, 18, "black_wood", seg=12))
    aw = p["arm_w"]
    n = max(1, p["cushions"])
    cw = (W - 2 * aw) / n
    ch = max(0, p.get("chaise", 0) - D)  # how far the chaise sticks out past the normal seat
    left = p.get("chaise_side", "left") == "left"
    yl = y1 + ch if (ch and left) else y1  # front edge, left / right end
    yr = y1 + ch if (ch and not left) else y1
    parts.append(rbox(x0, x1, y0, y0 + 220, base_z, p["back_h"], m, r))  # back
    parts.append(rbox(x0, x0 + aw, y0, yl, base_z, p["seat_h"] + 180, m, r))  # arms
    parts.append(rbox(x1 - aw, x1, y0, yr, base_z, p["seat_h"] + 180, m, r))
    parts.append(rbox(x0 + aw - 20, x1 - aw + 20, y0 + 150, y1, base_z, p["seat_h"] - 120, m, 60))  # base
    if ch:
        cx0, cx1 = (x0 + aw - 20, x0 + aw + cw) if left else (x1 - aw - cw, x1 - aw + 20)
        parts.append(rbox(cx0, cx1, y1 - 100, y1 + ch, base_z, p["seat_h"] - 120, m, 60))
    for i in range(n):
        a = x0 + aw + i * cw
        ext = ch if ch and ((left and i == 0) or (not left and i == n - 1)) else 0
        parts.append(rbox(a + 4, a + cw - 4, y0 + 200, y1 - 10 + ext, p["seat_h"] - 130, p["seat_h"], m, 70))
        parts.append(rbox(a + 10, a + cw - 10, y0 + 150, y0 + 330, p["seat_h"], p["back_h"] - 20, m, 80))
    return parts


ARMCHAIR = dict(w=1000, d=900, seat_h=420, back_h=720, color="boucle")


def armchair(p):
    """Rounded tub armchair. Anchor centre, front +y."""
    W, D = p["w"], p["d"]
    m = mat(p["color"], "boucle")
    parts = [
        rbox(-W / 2, W / 2, -D / 2, -D / 2 + 260, 0, p["back_h"], m, 120),
        rbox(-W / 2, -W / 2 + 230, -D / 2, D / 2, 0, p["seat_h"] + 160, m, 110),
        rbox(W / 2 - 230, W / 2, -D / 2, D / 2, 0, p["seat_h"] + 160, m, 110),
        rbox(-W / 2 + 200, W / 2 - 200, -D / 2 + 200, D / 2, 0, p["seat_h"], m, 90),
    ]
    return parts


CHAIR = dict(seat_h=470, w=520, d=540, back_h=800, color="fabric_grey", legs="metal_brushed")


def chair(p):
    """Dining chair with a wrap-around shell back. Anchor centre, front +y."""
    W, D, S = p["w"], p["d"], p["seat_h"]
    m = mat(p["color"], "fabric_grey")
    legm = mat(p["legs"], "metal_brushed")
    parts = []
    for lx in (-W / 2 + 60, W / 2 - 60):
        for ly in (-D / 2 + 60, D / 2 - 60):
            parts.append(cyl(lx, ly, 0, S - 60, 10, legm, seg=10))
    parts.append(rbox(-W / 2 + 20, W / 2 - 20, -D / 2 + 40, D / 2, S - 70, S, m, 30))
    # shell back: 5 segments around an arc
    R = W / 2 - 10
    for i, ang in enumerate(range(-70, 71, 35)):
        a = math.radians(ang)
        cx, cy = R * math.sin(a) * 0.95, -R * math.cos(a) * 0.55 - 20
        seg = rbox(cx - 75, cx + 75, cy - 22, cy + 22, S - 20, p["back_h"] - abs(ang) * 1.6, m, 18)
        rotated(seg, -ang)
        parts.append(seg)
    return parts


# ---------------------------------------------------------------- tables
DINING_TABLE = dict(dia=1100, h=750, top=30, color="oak_solid", base="fluted")


def dining_table_round(p):
    """Round table on a fluted wooden pedestal. Anchor centre."""
    R, H = p["dia"] / 2, p["h"]
    m = mat(p["color"], "oak_solid")
    parts = [cyl(0, 0, H - p["top"], H, R, m, seg=64)]
    if p["base"] == "fluted":
        n = 22
        for i in range(n):
            a = 2 * math.pi * i / n
            parts.append(cyl(170 * math.cos(a), 170 * math.sin(a), 0, H - p["top"], 22, m, seg=8, pick=True))
        parts.append(cyl(0, 0, 0, H - p["top"], 160, m, seg=32))
    else:
        parts.append(cyl(0, 0, 0, H - p["top"], 45, m, seg=16))
        parts.append(cyl(0, 0, 0, 25, 280, m, seg=32))
    return parts


DINING_TABLE_RECT = dict(w=1800, d=900, h=750, top=30, color="oak_solid", legs="black_frame")


def dining_table_rect(p):
    W, D, H = p["w"], p["d"], p["h"]
    m, lm = mat(p["color"], "oak_solid"), mat(p["legs"], "black_frame")
    parts = [box(-W / 2, W / 2, -D / 2, D / 2, H - p["top"], H, m)]
    for lx in (-W / 2 + 80, W / 2 - 120):
        for ly in (-D / 2 + 80, D / 2 - 120):
            parts.append(box(lx, lx + 40, ly, ly + 40, 0, H - p["top"], lm))
    return parts


COFFEE_TABLE = dict(dia=800, h=380, color="black_wood")


def coffee_table_round(p):
    R, H = p["dia"] / 2, p["h"]
    m = mat(p["color"], "black_wood")
    return [
        cyl(0, 0, H - 25, H, R, m, seg=64),
        cyl(0, 0, H - 5, H + 25, R, m, seg=64, r_top=R),  # raised rim
        cyl(0, 0, H - 4, H + 26, R - 25, m, seg=64),  # inner top (slightly lower visual)
        cyl(0, 0, 0, H - 25, R * 0.62, m, seg=48),
    ]


SIDE_TABLE = dict(dia=450, h=520, color="black_wood")


def side_table(p):
    R, H = p["dia"] / 2, p["h"]
    m = mat(p["color"], "black_wood")
    return [cyl(0, 0, H - 20, H, R, m, seg=40), cyl(0, 0, 0, H - 20, 30, m, seg=12), cyl(0, 0, 0, 15, R * 0.6, m, seg=32)]


# ---------------------------------------------------------------- soft stuff
RUG = dict(w=2000, d=2900, t=12, color="rug_olive", round=False)


def rug(p):
    m = mat(p["color"], "rug_olive")
    if p["round"]:
        return [cyl(0, 0, 0, p["t"], p["w"] / 2, m, seg=64, pick=True)]
    return [box(-p["w"] / 2, p["w"] / 2, -p["d"] / 2, p["d"] / 2, 0, p["t"], m)]


CURTAIN = dict(w=1600, h=2600, folds=10, depth=110, color="curtain_sheer", track=True)


def curtain(p):
    """Pleated curtain hanging from the ceiling. Anchor back-left at floor, runs along +x."""
    W, H, n, dd = p["w"], p["h"], max(2, p["folds"]), p["depth"]
    m = mat(p["color"], "curtain_sheer")
    parts = []
    seg = W / (2 * n)
    L = math.hypot(seg, dd)
    ang = math.degrees(math.atan2(dd, seg))
    for i in range(2 * n):
        cx = seg * (i + 0.5)
        cy = dd / 2
        s = box(cx - L / 2, cx + L / 2, cy - 3, cy + 3, 15, H, m, pick=True)
        rotated(s, ang if i % 2 == 0 else -ang)
        parts.append(s)
    if p["track"]:
        parts.append(box(0, W, dd / 2 - 15, dd / 2 + 15, H, H + 30, "white_matt"))
    return parts


PENDANT = dict(dia=500, shade_h=180, drop_to=1450, ceiling=2650, color="lamp_shade", cord="metal_dark")


def pendant(p):
    """Pendant lamp. Anchor centre on the floor plan; drop_to = bottom of shade above floor."""
    R, zb, C = p["dia"] / 2, p["drop_to"], p["ceiling"]
    sh = p["shade_h"]
    return [
        cyl(0, 0, zb + sh, C, 3, mat(p["cord"], "metal_dark"), seg=6, pick=False),
        cyl(0, 0, C - 15, C, 45, "metal_dark", seg=16),
        cyl(0, 0, zb, zb + sh, R, mat(p["color"], "lamp_shade"), r_top=40, seg=48, open=True),
        sphere(0, 0, zb + 30, 45, "bulb"),
        light(0, 0, zb - 20, intensity=4.0, distance=4.0),
    ]


PLANT = dict(h=1500, pot_r=160, pot_h=320, color="plant_green", pot="pot_black", spread=1.0, seed=1)


def plant(p):
    H, pr, ph = p["h"], p["pot_r"], p["pot_h"]
    rng = random.Random(p["seed"])
    leaf = mat(p["color"], "plant_green")
    parts = [cyl(0, 0, 0, ph, pr, mat(p["pot"], "pot_black"), r_top=pr * 1.05, seg=32)]
    parts.append(cyl(0, 0, ph, H * 0.85, 10, "black_wood", seg=6, pick=False))
    for i in range(14):
        z = ph + (H - ph) * (0.25 + 0.75 * rng.random())
        a = rng.random() * 2 * math.pi
        d = rng.uniform(40, 260) * p["spread"]
        r = rng.uniform(90, 170) * p["spread"]
        parts.append(sphere(d * math.cos(a), d * math.sin(a), z, r, leaf, 1.0, 0.55, 1.0, pick=True))
    return parts


WALL_ART = dict(w=700, h=1000, frame=25, color="art_canvas", frame_color="black_frame")


def wall_art(p):
    """Framed picture. Anchor back-left-bottom (use elev for hanging height)."""
    W, H, f = p["w"], p["h"], p["frame"]
    fm = mat(p["frame_color"], "black_frame")
    return [
        box(0, W, 0, 30, 0, H, fm),
        box(f, W - f, 30, 32, f, H - f, mat(p["color"], "art_canvas")),
    ]


# ---------------------------------------------------------------- bedroom
BED = dict(w=1600, l=2000, h=480, color="oak_solid", linen="linen_white", throw="linen_sand",
           headboard_h=1000, headboard="fabric_grey", pillows=2)


def bed(p):
    """Bed with upholstered headboard. Anchor centre of the footprint; head at -y, foot +y."""
    W, L, H = p["w"], p["l"], p["h"]
    hb = 80
    y0 = -(L + hb) / 2
    ym = y0 + hb
    y1 = ym + L
    frame = mat(p["color"], "oak_solid")
    linen = mat(p["linen"], "linen_white")
    parts = [
        box(-W / 2 - 20, W / 2 + 20, ym, y1 + 20, 60, H - 200, frame),
        rbox(-W / 2 - 20, W / 2 + 20, y0, ym, 0, p["headboard_h"], mat(p["headboard"], "fabric_grey"), 30),
        rbox(-W / 2 + 5, W / 2 - 5, ym + 5, y1 - 5, H - 220, H, linen, 40),
        rbox(-W / 2 - 10, W / 2 + 10, ym + 520, y1 + 10, H - 30, H + 70, linen, 45),
        rbox(-W / 2 - 15, W / 2 + 15, y1 - 650, y1 + 15, H + 40, H + 90, mat(p["throw"], "linen_sand"), 25),
    ]
    for lx in (-W / 2 + 40, W / 2 - 80):
        for ly in (ym + 40, y1 - 40):
            parts.append(box(lx, lx + 40, ly - 20, ly + 20, 0, 60, frame))
    n = max(1, p["pillows"])
    pw = (W - 80) / n
    for i in range(n):
        a = -W / 2 + 40 + i * pw
        parts.append(rbox(a + 20, a + pw - 20, ym + 40, ym + 420, H, H + 160, linen, 70))
    return parts


DESK = dict(w=1400, d=650, h=750, top=25, color="oak_solid", legs="black_frame")

NIGHTSTAND = dict(w=450, d=400, h=500, color="oak_solid", drawer="ivory")


def nightstand(p):
    """Bedside table with one drawer. Anchor centre."""
    W, D, H = p["w"], p["d"], p["h"]
    m = mat(p["color"], "oak_solid")
    return [
        box(-W / 2, W / 2, -D / 2, D / 2, 120, H, m),
        box(-W / 2 + 30, W / 2 - 30, -D / 2 + 40, D / 2 - 40, 0, 120, "black_frame"),
        box(-W / 2 + 20, W / 2 - 20, D / 2, D / 2 + 5, H - 180, H - 20, mat(p["drawer"], "ivory")),
    ]


WARDROBE = dict(CABINET_RUN, depth=600, height=2500, plinth=60, color="white_matt", interior_color="oak_veneer",
                handle="bar", handle_pos="middle", handle_len=400, decor=False,
                fronts=[{"w": 1000, "kind": "door", "n": 2}, {"w": 1000, "kind": "door", "n": 2}])


# ---------------------------------------------------------------- bathroom / laundry
TOILET = dict(w=370, d=560, wall_hung=True, color="ceramic_white")


def toilet(p):
    """Toilet bowl with cistern panel at the back. Anchor centre of the footprint, back at -y."""
    W, D = p["w"], p["d"]
    m = mat(p["color"], "ceramic_white")
    y0 = -D / 2
    z0 = 160 if p["wall_hung"] else 0
    parts = [
        rbox(-W / 2, W / 2, y0 + 40, D / 2, z0, 400, m, 90),
        rbox(-W / 2 + 10, W / 2 - 10, y0 + 60, D / 2 - 10, 400, 420, "ceramic_white", 60),
        box(-W / 2 - 60, W / 2 + 60, y0, y0 + 40, 0, 1150, "white_matt"),
        rbox(-60, 60, y0 + 40, y0 + 46, 980, 1080, "metal_brushed", 3),
    ]
    if not p["wall_hung"]:
        parts.append(box(-W / 2 + 60, W / 2 - 60, y0 + 100, D / 2 - 120, 0, z0 + 40, m))
    return parts


VANITY = dict(w=600, d=460, h=850, color="white_matt", top="ceramic_white", mirror=True)


def vanity(p):
    """Washbasin on a hanging cabinet, mirror above. Anchor centre, back at -y."""
    W, D, H = p["w"], p["d"], p["h"]
    y0 = -D / 2
    parts = [
        box(-W / 2, W / 2, y0, D / 2 - 20, 300, H - 120, mat(p["color"], "white_matt")),
        rbox(-W / 2, W / 2, y0, D / 2, H - 120, H, mat(p["top"], "ceramic_white"), 20),
        box(-W / 2 + 60, W / 2 - 60, y0 + 60, D / 2 - 60, H - 2, H + 1, "ceramic_shadow"),
        cyl(0, y0 + 50, H, H + 180, 14, "metal_brushed", seg=12),
        box(-15, 15, y0 + 40, y0 + 150, H + 160, H + 180, "metal_brushed"),
    ]
    if p["mirror"]:
        parts.append(box(-W / 2 + 20, W / 2 - 20, y0, y0 + 15, H + 300, H + 1000, "mirror"))
    return parts


BATHTUB = dict(w=1700, d=750, h=560, color="ceramic_white")


def bathtub(p):
    """Built-in bathtub with a panel front. Anchor centre."""
    W, D, H = p["w"], p["d"], p["h"]
    m = mat(p["color"], "ceramic_white")
    t = 70
    return [
        box(-W / 2, W / 2, -D / 2, D / 2, 0, H - 200, m),
        box(-W / 2, W / 2, -D / 2, -D / 2 + t, H - 200, H, m),
        box(-W / 2, W / 2, D / 2 - t, D / 2, H - 200, H, m),
        box(-W / 2, -W / 2 + t, -D / 2, D / 2, H - 200, H, m),
        box(W / 2 - t, W / 2, -D / 2, D / 2, H - 200, H, m),
        box(-W / 2 + t, W / 2 - t, -D / 2 + t, D / 2 - t, H - 200, H - 190, "ceramic_shadow"),
        cyl(W / 2 - 160, -D / 2 + 35, H, H + 140, 14, "metal_brushed", seg=12),
    ]


SHOWER = dict(w=1200, d=800, glass=True, glass_w=900)


def shower(p):
    """Flush shower floor, glass panel along the front, rain head. Anchor centre."""
    W, D = p["w"], p["d"]
    parts = [box(-W / 2, W / 2, -D / 2, D / 2, 0, 8, "shower_tray"),
             box(-W / 2 + 40, W / 2 - 40, D / 2 - 50, D / 2 - 40, 1, 9, "metal_dark")]
    if p["glass"]:
        gw = min(p["glass_w"], W)
        parts.append(box(W / 2 - gw, W / 2, D / 2 - 6, D / 2 + 2, 10, 2000, "glass", pick=False))
        parts.append(box(W / 2 - gw, W / 2, D / 2 - 10, D / 2 + 6, 1990, 2010, "metal_dark"))
    parts.append(cyl(0, -D / 2 + 300, 2150, 2160, 140, "metal_brushed", seg=24))
    parts.append(box(-10, 10, -D / 2, -D / 2 + 300, 2160, 2180, "metal_brushed"))
    return parts


WASHER = dict(w=600, d=600, h=850, color="ceramic_white", stacked=False)


def washer(p):
    """Washing machine (and a dryer on top when stacked). Anchor centre, front +y."""
    W, D, H = p["w"], p["d"], p["h"]
    m = mat(p["color"], "ceramic_white")
    parts = []
    for k in range(2 if p["stacked"] else 1):
        z = k * H
        parts.append(rbox(-W / 2, W / 2, -D / 2, D / 2, z, z + H - 5, m, 15))
        door = cyl(0, D / 2 + 4, 0, 10, 190, "appliance_steel", seg=40)  # axis turned to face +y
        door.update(rot=[90, 0, 0], pos=[0, z + H * 0.45, D / 2 + 4])
        parts.append(door)
        parts.append(box(-W / 2 + 30, W / 2 - 30, D / 2, D / 2 + 3, z + H - 110, z + H - 30, "anthracite"))
    return parts


BOX = dict(w=500, d=500, h=500, color="ivory")


def generic_box(p):
    """Anchor centre-bottom."""
    return [box(-p["w"] / 2, p["w"] / 2, -p["d"] / 2, p["d"] / 2, 0, p["h"], mat(p["color"], "ivory"))]


BUILDERS = {
    "cabinet_run": (cabinet_run, CABINET_RUN, "back-left"),
    "countertop": (countertop, COUNTERTOP, "back-left"),
    "panel": (panel, PANEL, "back-left"),
    "tv": (tv, TV, "back-centre of bottom edge"),
    "sofa": (sofa, SOFA, "centre"),
    "armchair": (armchair, ARMCHAIR, "centre"),
    "chair": (chair, CHAIR, "centre"),
    "dining_table_round": (dining_table_round, DINING_TABLE, "centre"),
    "dining_table_rect": (dining_table_rect, DINING_TABLE_RECT, "centre"),
    "coffee_table_round": (coffee_table_round, COFFEE_TABLE, "centre"),
    "side_table": (side_table, SIDE_TABLE, "centre"),
    "rug": (rug, RUG, "centre"),
    "curtain": (curtain, CURTAIN, "back-left"),
    "pendant": (pendant, PENDANT, "centre"),
    "plant": (plant, PLANT, "centre"),
    "wall_art": (wall_art, WALL_ART, "back-left"),
    "box": (generic_box, BOX, "centre"),
    "bed": (bed, BED, "centre"),
    "desk": (dining_table_rect, DESK, "centre"),
    "nightstand": (nightstand, NIGHTSTAND, "centre"),
    "wardrobe": (cabinet_run, WARDROBE, "back-left"),
    "toilet": (toilet, TOILET, "centre"),
    "vanity": (vanity, VANITY, "centre"),
    "bathtub": (bathtub, BATHTUB, "centre"),
    "shower": (shower, SHOWER, "centre"),
    "washer": (washer, WASHER, "centre"),
}
