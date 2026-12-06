"""Generic room shell from a flat.yaml room spec: axis-aligned outline, walls, doors, windows."""

from __future__ import annotations

from .parts import box, light, mat

DEFAULTS = {"height": 2650, "door_head": 2050, "opening_head": 2100, "sill": 500, "head": 2400}


def signed_area(poly) -> float:
    a = 0.0
    for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]):
        a += x0 * y1 - x1 * y0
    return a / 2


def rectangles(poly):
    """Split an axis-aligned polygon into rectangles [x0, x1, y0, y1] (horizontal bands)."""
    ys = sorted({y for _, y in poly})
    out = []
    edges = [(a, b) for a, b in zip(poly, poly[1:] + poly[:1]) if a[0] == b[0]]
    for y0, y1 in zip(ys, ys[1:]):
        ym = (y0 + y1) / 2
        xs = sorted(a[0] for a, b in edges if min(a[1], b[1]) < ym < max(a[1], b[1]))
        out += [[xs[i], xs[i + 1], y0, y1] for i in range(0, len(xs) - 1, 2)]
    return out


def inside(poly, x, y) -> bool:
    c = False
    for (xi, yi), (xj, yj) in zip(poly, poly[-1:] + poly[:-1]):
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            c = not c
    return c


def edges(spec):
    """Each edge with direction, outward normal, thickness and whether its corners are convex."""
    poly = spec["poly"]
    n = len(poly)
    sgn = 1 if signed_area(poly) > 0 else -1
    out = []
    for i in range(n):
        (x0, y0), (x1, y1) = poly[i], poly[(i + 1) % n]
        dx, dy = (x1 > x0) - (x1 < x0), (y1 > y0) - (y1 < y0)
        out.append({"i": i, "a": (x0, y0), "b": (x1, y1), "d": (dx, dy), "n": (dy * sgn, -dx * sgn),
                    "t": spec["walls"][i]})
    for i, e in enumerate(out):
        prev, nxt = out[i - 1], out[(i + 1) % n]
        cross = lambda d1, d2: d1[0] * d2[1] - d1[1] * d2[0]  # noqa: E731
        e["ext_a"] = prev["t"] if cross(prev["d"], e["d"]) * sgn > 0 else 0
        e["ext_b"] = nxt["t"] if cross(e["d"], nxt["d"]) * sgn > 0 else 0
    return out


def build_shell(spec: dict, over: dict | None = None) -> dict:
    P = {**DEFAULTS, **(spec.get("params") or {}), **(over or {})}
    H = P["height"]
    poly = [tuple(p) for p in spec["poly"]]
    parts: list[dict] = []
    openings = spec.get("openings") or []

    railings = set(spec.get("railing") or [])
    for e in edges(spec):
        (x0, y0), (x1, y1) = e["a"], e["b"]
        nx, ny = e["n"]
        t = e["t"]
        horizontal = y0 == y1
        if e["i"] in railings:
            parts += _railing(horizontal, x0, x1, y0, y1, (ny if horizontal else nx))
        if t <= 0:
            continue
        lo, hi = sorted((x0, x1) if horizontal else (y0, y1))
        ext_lo, ext_hi = (e["ext_a"], e["ext_b"]) if (x1 > x0 or y1 > y0) else (e["ext_b"], e["ext_a"])
        lo, hi = lo - ext_lo, hi + ext_hi
        face = y0 if horizontal else x0
        out_a, out_b = sorted((face, face + (ny if horizontal else nx) * t))
        normal = [nx, 0, ny]

        def piece(a, b, z0, z1):
            if b - a < 1 or z1 - z0 < 1:
                return
            if horizontal:
                parts.append(box(a, b, out_a, out_b, z0, z1, "wall", wall=normal, pick=False))
            else:
                parts.append(box(out_a, out_b, a, b, z0, z1, "wall", wall=normal, pick=False))

        mine = sorted((o for o in openings if o["edge"] == e["i"]), key=lambda o: o["at"][0])
        cur = lo
        for o in mine:
            a, b = o["at"]
            kind = o["kind"]
            sill = 0 if kind in ("door", "opening", "glass_door") else o.get("sill", P["sill"])
            head = o.get("head", {"door": P["door_head"], "opening": P["opening_head"]}.get(kind, P["head"]))
            piece(cur, a, 0, H)
            piece(a, b, 0, sill)
            piece(a, b, head, H)
            cur = b
            mid = face + (ny if horizontal else nx) * t * 0.5
            if kind == "door":
                parts += _door(horizontal, a, b, face, (ny if horizontal else nx), t, head, o.get("hinge", "a"),
                               o.get("swing", "in"), o.get("color"))
            elif kind in ("window", "glass_door"):
                parts += _window(horizontal, a, b, mid, face, (ny if horizontal else nx), sill, head,
                                 o.get("mullions", 0 if kind == "glass_door" else 1), door=kind == "glass_door")
            elif kind == "opening" and o.get("stub", 0) > 0:
                parts += _stub(horizontal, a, b, face, (ny if horizontal else nx), t, o["stub"], H, spec.get("floor", "floor_oak"))
        piece(cur, hi, 0, H)

    for w in spec.get("extra_walls") or []:
        x0, x1, y0, y1 = w[:4]
        parts.append(box(x0, x1, y0, y1, 0, w[4] if len(w) > 4 else H, "wall", pick=False))

    floor = spec.get("floor", "floor_oak")
    for x0, x1, y0, y1 in rectangles(poly):
        parts.append(box(x0, x1, y0, y1, -20, 0, floor, floor=True, pick=False))
    for o in openings:
        e = edges(spec)[o["edge"]]
        a, b = o["at"]
        if o["kind"] in ("door", "opening", "glass_door") and e["t"] > 0:
            face = e["a"][1] if e["a"][1] == e["b"][1] else e["a"][0]
            sgn = e["n"][1] if e["a"][1] == e["b"][1] else e["n"][0]
            u0, u1 = sorted((face, face + sgn * e["t"]))
            if e["a"][1] == e["b"][1]:
                parts.append(box(a, b, u0, u1, -20, 0, floor, floor=True, pick=False))
            else:
                parts.append(box(u0, u1, a, b, -20, 0, floor, floor=True, pick=False))

    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    T = max(spec["walls"])
    parts.append(box(min(xs) - T, max(xs) + T, min(ys) - T, max(ys) + T, H, H + 150, "ceiling", ceiling=True, pick=False))

    lg = spec.get("loggia")
    if lg:
        (lx0, lx1), (ly0, ly1) = lg["x"], lg["y"]
        parts.append(box(lx0, lx1, ly0 - 20, ly1, -60, -20, "loggia_tiles", pick=False))
        parts.append(box(lx0, lx1, ly1 - 20, ly1, 0, 1100, "railing_glass", pick=False))
        parts.append(box(lx0, lx1, ly1 - 40, ly1, 1080, 1120, "metal_dark", pick=False))
        if lg.get("slab", True):  # the balcony above; a ceiling, so it hides in views from above
            parts.append(box(lx0, lx1, ly0, ly1, H, H + 250, "wall", pick=False, ceiling=True))
    parts.append(box(-60000, 60000, -60000, 60000, -12500, -12400, "outside_ground", pick=False))

    lights = spec.get("lights")
    spot = {"intensity": 8.0, "distance": 6.0, "angle": 70, **(spec.get("spot") or {})}
    for sx, sy in [[(min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2]] if lights is None else lights:
        parts.append(box(sx - 40, sx + 40, sy - 40, sy + 40, H - 4, H, "downlight", pick=False, ceiling=True))
        parts.append(light(sx, sy, H - 120, kind="spot", **spot))

    return {
        "id": "room",
        "type": "room",
        "label": f'Room shell ({spec.get("code", "")})',
        "at": [0, 0],
        "elev": 0,
        "rot": 0,
        "movable": False,
        "parts": parts,
        "info": {"area_m2": round(abs(signed_area(poly)) / 1e6, 2), "height": H, "params": P},
    }


def _door(horizontal, a, b, face, out, t, head, hinge, swing="in", color=None):
    """Frame + closed leaf, flush with the side of the wall the door opens to."""
    parts = []
    f = 60
    u0, u1 = sorted((face, face + out * t))
    leaf = sorted((face + out * 15, face + out * 55) if swing != "out" else (face + out * (t - 55), face + out * (t - 15)))

    def bx(p0, p1, q0, q1, z0, z1, m):
        return box(p0, p1, q0, q1, z0, z1, m) if horizontal else box(q0, q1, p0, p1, z0, z1, m)

    parts.append(bx(a - f, a, u0 - 15, u1 + 15, 0, head + f, "white_matt"))
    parts.append(bx(b, b + f, u0 - 15, u1 + 15, 0, head + f, "white_matt"))
    parts.append(bx(a - f, b + f, u0 - 15, u1 + 15, head, head + f, "white_matt"))
    parts.append(bx(a + 2, b - 2, leaf[0], leaf[1], 8, head - 3, mat(color, "white_matt")))
    hx = b - 90 if hinge == "a" else a + 90
    handle_q = face - out * 0 + out * 5
    hq0, hq1 = sorted((handle_q, handle_q - out * 60))
    parts.append(bx(hx - 70, hx + 70, hq0, hq1, 1030, 1050, "metal_brushed"))
    return parts


def _railing(horizontal, x0, x1, y0, y1, out):
    """Glass balustrade on the room side of an open edge."""
    def bx(q0, q1, z0, z1, m):
        if horizontal:
            return box(min(x0, x1), max(x0, x1), q0, q1, z0, z1, m, pick=False, railing=True)
        return box(q0, q1, min(y0, y1), max(y0, y1), z0, z1, m, pick=False, railing=True)
    face = y0 if horizontal else x0
    return [bx(*sorted((face, face - out * 20)), 0, 1100, "railing_glass"),
            bx(*sorted((face, face - out * 40)), 1080, 1120, "metal_dark")]


def _stub(horizontal, a, b, face, out, t, depth, H, floor):
    """A short closed passage behind an opening, so the view through it isn't the outside world."""
    T = 150
    q0, q1 = sorted((face + out * t, face + out * (t + depth)))
    qe = sorted((face + out * (t + depth), face + out * (t + depth + T)))

    def bx(p0, p1, r0, r1, z0, z1, m, **kw):
        return box(p0, p1, r0, r1, z0, z1, m, pick=False, **kw) if horizontal else box(r0, r1, p0, p1, z0, z1, m, pick=False, **kw)

    return [bx(a, b, q0, q1, -20, 0, floor, floor=True),
            bx(a - T, a, q0, q1, 0, H, "wall"), bx(b, b + T, q0, q1, 0, H, "wall"),
            bx(a - T, b + T, qe[0], qe[1], 0, H, "wall"),
            bx(a - T, b + T, q0, qe[1], H, H + 150, "ceiling", ceiling=True)]


def _window(horizontal, a, b, mid, face, out, sill, head, mullions=1, door=False):
    parts = []
    f = 70

    def bx(p0, p1, q0, q1, z0, z1, m, **kw):
        return box(p0, p1, q0, q1, z0, z1, m, **kw) if horizontal else box(q0, q1, p0, p1, z0, z1, m, **kw)

    q0, q1 = mid - 35, mid + 35
    parts.append(bx(a, b, q0, q1, head - f, head, "window_frame"))
    parts.append(bx(a, b, q0, q1, sill, sill + (30 if door else f), "window_frame"))
    parts.append(bx(a, a + f, q0, q1, sill, head, "window_frame"))
    parts.append(bx(b - f, b, q0, q1, sill, head, "window_frame"))
    for i in range(1, mullions + 1):
        m = a + (b - a) * i / (mullions + 1)
        parts.append(bx(m - 35, m + 35, q0, q1, sill, head, "window_frame"))
    parts.append(bx(a + f, b - f, mid - 4, mid + 4, sill + f, head - f, "glass", pick=False))
    if sill > 0:
        s0, s1 = sorted((face - out * 60, face + out * 150))
        parts.append(bx(a - 20, b + 20, s0, s1, sill - 20, sill, "sill"))
    return parts
