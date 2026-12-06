"""Checks for rooms (flat.yaml) and design versions, worded so an agent (or a person) can act on them.

level "error"   - the file is wrong: it doesn't load, or something in it is ignored or impossible.
                  write_room / write_version refuse to save while there are errors.
level "warning" - it loads, but probably isn't what was meant (furniture in a wall, two items in
                  the same place, a door that can't open, a camera inside a wardrobe ...).
"""

from __future__ import annotations

import math
from itertools import combinations

from . import builders, scene, shell
from .workspace import NAME, Workspace, WorkspaceError

ROOM_KEYS = {"name", "code", "area", "notes", "origin", "poly", "walls", "openings", "extra_walls", "railing", "floor", "loggia",
             "lights", "spot", "overview", "walk", "cameras", "hints", "dims", "params"}
VERSION_KEYS = {"title", "saved", "chosen", "summary", "rationale", "notes", "items", "cameras", "dims", "based_on", "archived"}
ITEM_KEYS = {"id", "type", "label", "at", "rot", "elev", "params", "hidden", "group"}
KINDS = ("door", "glass_door", "window", "opening")
SOFT = {"rug", "curtain"}           # never collide with anything
TOL = 30                            # mm of slack for "outside the room" and overlaps


def finding(level: str, where: str, msg: str) -> dict:
    return {"level": level, "where": where, "msg": msg}


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _pt(v, n=2) -> bool:
    return isinstance(v, list) and len(v) == n and all(_num(c) for c in v)


# ====================================================================== rooms
def check_room_spec(rid: str, spec, height: float = 2650) -> list[dict]:
    F: list[dict] = []
    W = f"room {rid}"

    def err(m, where=W):
        F.append(finding("error", where, m))

    def warn(m, where=W):
        F.append(finding("warning", where, m))

    if not NAME.fullmatch(rid):
        err("room id must be lowercase letters, digits and '-'")
    if not isinstance(spec, dict):
        err("a room must be a mapping (name, poly, walls, ...)")
        return F
    for k in spec:
        if k not in ROOM_KEYS:
            warn(f"unknown key '{k}' is ignored (known: {', '.join(sorted(ROOM_KEYS))})")
    if not spec.get("name"):
        warn("no 'name': the room is listed by its id")
    poly = spec.get("poly")
    if not (isinstance(poly, list) and len(poly) >= 4 and all(_pt(p) for p in poly)):
        err("'poly' must be a list of at least 4 [x, y] corners (mm, axis-aligned outline)")
        return F
    n = len(poly)
    for i in range(n):
        (x0, y0), (x1, y1) = poly[i], poly[(i + 1) % n]
        if (x0 != x1) == (y0 != y1):
            err(f"edge {i} from {poly[i]} to {poly[(i + 1) % n]} is " + ("zero-length" if x0 == x1 else "not horizontal or vertical")
                + ": every edge must change exactly one coordinate")
            return F
    for i in range(n):  # consecutive edges must turn (no collinear duplicates)
        a, b, c = poly[i - 1], poly[i], poly[(i + 1) % n]
        if (a[0] == b[0] == c[0]) or (a[1] == b[1] == c[1]):
            warn(f"corner {i} {b} lies on a straight line: remove it (edges are counted per corner, so it shifts edge indices)")
    if _self_intersects(poly):
        err("the outline crosses itself")
        return F
    walls = spec.get("walls")
    if not (isinstance(walls, list) and len(walls) == n and all(_num(t) and 0 <= t <= 1000 for t in walls)):
        err(f"'walls' must list one thickness (mm, 0..1000, 0 = no wall) per edge: {n} numbers for {n} corners")
        return F
    area = abs(shell.signed_area(poly)) / 1e6
    if _num(spec.get("area")) and spec["area"] > 0:
        diff = area - spec["area"]
        if abs(diff) / spec["area"] > 0.02:
            warn(f"outline area is {area:.2f} m² but 'area' says {spec['area']} m² ({diff:+.2f} m²): check the corners against the plan")
    if "origin" in spec and not _pt(spec["origin"]):
        err("'origin' must be [x, y]: where the room's (0, 0) lies on the whole-flat plan")
    H = (spec.get("params") or {}).get("height", height)
    E = shell.edges({"poly": poly, "walls": walls})
    by_edge: dict[int, list] = {}
    for k, o in enumerate(spec.get("openings") or []):
        w = f"{W} openings[{k}]"
        if not isinstance(o, dict):
            err("each opening must be a mapping {edge, kind, at, ...}", w)
            continue
        kind = o.get("kind")
        if kind not in KINDS:
            err(f"kind must be one of {', '.join(KINDS)} (got {kind!r})", w)
            continue
        e = o.get("edge")
        if not (isinstance(e, int) and 0 <= e < n):
            err(f"edge must be an index 0..{n - 1} (edge i runs from poly[i] to poly[i+1])", w)
            continue
        at = o.get("at")
        if not (_pt(at) and at[0] < at[1]):
            err("at must be [a, b] with a < b: the span along the edge's axis (x for horizontal edges, y for vertical)", w)
            continue
        ed = E[e]
        horiz = ed["a"][1] == ed["b"][1]
        lo, hi = sorted((ed["a"][0], ed["b"][0]) if horiz else (ed["a"][1], ed["b"][1]))
        if at[0] < lo - 1 or at[1] > hi + 1:
            err(f"at {at} is outside edge {e}, which spans {'x' if horiz else 'y'} {lo}..{hi}", w)
            continue
        if walls[e] <= 0 and kind != "opening":
            err(f"edge {e} has no wall (thickness 0), so it can't hold a {kind}", w)
        if kind in ("door", "glass_door"):
            if o.get("hinge", "a") not in ("a", "b"):
                err("hinge must be 'a' (hinge at the first value of at) or 'b'", w)
            if o.get("swing", "in") not in ("in", "out"):
                err("swing must be 'in' (opens into this room) or 'out'", w)
        sill, head = o.get("sill", 0 if kind != "window" else 500), o.get("head", 2100)
        if not (_num(sill) and _num(head) and 0 <= sill < head <= H):
            err(f"need 0 <= sill < head <= ceiling height ({H}); got sill {sill}, head {head}", w)
        by_edge.setdefault(e, []).append((at[0], at[1], k))
    for e, spans in by_edge.items():
        spans.sort()
        for (a0, a1, k0), (b0, b1, k1) in zip(spans, spans[1:]):
            if b0 < a1:
                err(f"openings[{k0}] and openings[{k1}] overlap on edge {e}")
    for k, w in enumerate(spec.get("extra_walls") or []):
        if not (isinstance(w, list) and len(w) in (4, 5) and all(_num(v) for v in w) and w[0] < w[1] and w[2] < w[3]):
            err("extra wall must be [x0, x1, y0, y1] or [x0, x1, y0, y1, height] with x0 < x1, y0 < y1", f"{W} extra_walls[{k}]")
    for k in spec.get("railing") or []:
        if not (isinstance(k, int) and 0 <= k < n):
            err(f"railing lists edge indices 0..{n - 1}; got {k!r}")
    lg = spec.get("loggia")
    if lg is not None and not (isinstance(lg, dict) and _pt(lg.get("x")) and _pt(lg.get("y"))):
        err("loggia must be {x: [x0, x1], y: [y0, y1]} (outside the facade)")
    for k, p in enumerate(spec.get("lights") or []):
        if not _pt(p):
            err("each light must be [x, y]", f"{W} lights[{k}]")
        elif not shell.inside(poly, *p):
            warn(f"ceiling light {p} is outside the room", f"{W} lights[{k}]")
    for key in ("overview", "walk"):
        if spec.get(key) is not None:
            F += _check_camera(spec[key], f"{W} {key}", poly, H, eye_level=key == "walk")
    cams = spec.get("cameras")
    if cams is not None:
        if not isinstance(cams, dict):
            err("cameras must be a mapping: name -> {pos: [x, y, z], look: [x, y, z], fov}")
        else:
            for name, c in cams.items():
                F += _check_camera(c, f"{W} camera '{name}'", poly, H)
    return F


def _check_camera(c, where, poly, H, eye_level=None) -> list[dict]:
    if not (isinstance(c, dict) and _pt(c.get("pos"), 3) and _pt(c.get("look"), 3)):
        return [finding("error", where, "a camera needs pos: [x, y, z] and look: [x, y, z] (mm; z = height, eyes ~1600)")]
    F = []
    if "fov" in c and not (_num(c["fov"]) and 20 <= c["fov"] <= 120):
        F.append(finding("error", where, "fov is the vertical field of view in degrees, 20..120 (55-70 looks natural)"))
    x, y, z = c["pos"]
    inside_h = z < H
    if (eye_level or (eye_level is None and inside_h)) and not shell.inside(poly, x, y) and not c.get("clip"):
        F.append(finding("warning", where, f"camera at ({x:.0f}, {y:.0f}) is outside the room: walls will block the view"))
    if c["pos"] == c["look"]:
        F.append(finding("error", where, "pos and look are the same point"))
    return F


def _self_intersects(poly) -> bool:
    n = len(poly)
    segs = [(poly[i], poly[(i + 1) % n]) for i in range(n)]
    for i, j in combinations(range(n), 2):
        if abs(i - j) in (1, n - 1):
            continue
        (a, b), (c, d) = segs[i], segs[j]
        if _seg_cross(a, b, c, d):
            return True
    return False


def _seg_cross(a, b, c, d) -> bool:
    """Axis-aligned segments: do they touch or cross?"""
    ax0, ax1 = sorted((a[0], b[0]))
    ay0, ay1 = sorted((a[1], b[1]))
    cx0, cx1 = sorted((c[0], d[0]))
    cy0, cy1 = sorted((c[1], d[1]))
    return ax0 <= cx1 and cx0 <= ax1 and ay0 <= cy1 and cy0 <= ay1


def check_flat(ws: Workspace) -> list[dict]:
    """All rooms, plus rooms that overlap each other on the whole-flat plan."""
    F: list[dict] = []
    d = ws.flat()
    if d.get("lang", "en") not in ("en", "sk"):
        F.append(finding("warning", "flat", f"lang {d.get('lang')!r} is not supported (en, sk): the page falls back to English"))
    rooms = ws.rooms()
    ok = {}
    for rid, spec in rooms.items():
        fs = check_room_spec(rid, spec)
        F += fs
        if not any(f["level"] == "error" for f in fs):
            ok[rid] = spec
    placed = {rid: s for rid, s in ok.items() if "origin" in s}
    rects = {rid: [(r[0] + s["origin"][0], r[1] + s["origin"][0], r[2] + s["origin"][1], r[3] + s["origin"][1])
                   for r in shell.rectangles(s["poly"])] for rid, s in placed.items()}
    for a, b in combinations(placed, 2):
        ov = sum(max(0, min(p[1], q[1]) - max(p[0], q[0])) * max(0, min(p[3], q[3]) - max(p[2], q[2]))
                 for p in rects[a] for q in rects[b]) / 1e6
        if ov > 0.05:
            F.append(finding("warning", "flat", f"rooms '{a}' and '{b}' overlap by {ov:.2f} m² on the whole-flat plan: check their origin and outline"))
    return F


# ====================================================================== versions
def _rotmat(rx, ry, rz):
    """three.js Euler 'XYZ' -> 3x3 matrix (Y-up coordinates)."""
    cx, sx = math.cos(math.radians(rx)), math.sin(math.radians(rx))
    cy, sy = math.cos(math.radians(ry)), math.sin(math.radians(ry))
    cz, sz = math.cos(math.radians(rz)), math.sin(math.radians(rz))
    return [[cy * cz, -cy * sz, sy],
            [cx * sz + sx * sy * cz, cx * cz - sx * sy * sz, -sx * cy],
            [sx * sz - cx * sy * cz, sx * cz + cx * sy * sz, cx * cy]]


def solids(item: dict) -> list[dict]:
    """The item's parts as footprints in room coordinates: {pts: [(x, y)...] convex, z0, z1}."""
    out = []
    a = math.radians(item["rot"])
    ca, sa = math.cos(a), math.sin(a)
    for p in item["parts"]:
        s = p.get("s")
        if s in ("box", "rbox"):
            w, h, d = p["size"]
            hw, hh, hd = w / 2, h / 2, d / 2
            corners = [(sx_ * hw, sy_ * hh, sz_ * hd) for sx_ in (-1, 1) for sy_ in (-1, 1) for sz_ in (-1, 1)]
        elif s in ("cyl", "sphere"):
            r = max(p.get("r", 0), p.get("r_top", 0))
            sc = p.get("scale") or [1, 1, 1]
            hh = p.get("h", 2 * p.get("r", 0)) / 2 * (sc[1] if s == "sphere" else 1)
            corners = [(r * sc[0] * math.cos(t), y_, r * sc[2] * math.sin(t))
                       for t in [k * math.pi / 4 for k in range(8)] for y_ in (-hh, hh)]
        else:
            continue
        if p.get("rot"):
            M = _rotmat(*p["rot"])
            corners = [(M[0][0] * x + M[0][1] * y + M[0][2] * z, M[1][0] * x + M[1][1] * y + M[1][2] * z,
                        M[2][0] * x + M[2][1] * y + M[2][2] * z) for x, y, z in corners]
        px, py, pz = p["pos"]
        pts, zs = [], []
        for x, y, z in corners:
            x, y, z = x + px, y + py, z + pz
            # item rotation about the vertical axis (three.js rotation.y), then placement
            pts.append((x * ca + z * sa + item["at"][0], -x * sa + z * ca + item["at"][1]))
            zs.append(y + item["elev"])
        out.append({"pts": _hull(pts), "z0": min(zs), "z1": max(zs), "m": p.get("m"), "s": s})
    return out


def _hull(pts):
    pts = sorted(set((round(x, 1), round(y, 1)) for x, y in pts))
    if len(pts) <= 2:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def _penetration(A, B) -> float:
    """Separating-axis test for two convex polygons: how deep they overlap (<= 0: apart)."""
    best = math.inf
    for P in (A, B):
        for i in range(len(P)):
            (x0, y0), (x1, y1) = P[i], P[(i + 1) % len(P)]
            nx, ny = y1 - y0, x0 - x1
            L = math.hypot(nx, ny)
            if L < 1e-9:
                continue
            nx, ny = nx / L, ny / L
            pa = [x * nx + y * ny for x, y in A]
            pb = [x * nx + y * ny for x, y in B]
            ov = min(max(pa), max(pb)) - max(min(pa), min(pb))
            if ov <= 0:
                return ov
            best = min(best, ov)
    return best


def _dist_outside(poly, x, y) -> float:
    """0 inside the polygon, else the distance to its boundary."""
    if shell.inside(poly, x, y):
        return 0.0
    best = math.inf
    n = len(poly)
    for i in range(n):
        (x0, y0), (x1, y1) = poly[i], poly[(i + 1) % n]
        dx, dy = x1 - x0, y1 - y0
        L2 = dx * dx + dy * dy or 1
        t = max(0.0, min(1.0, ((x - x0) * dx + (y - y0) * dy) / L2))
        best = min(best, math.hypot(x - (x0 + t * dx), y - (y0 + t * dy)))
    return best


def _in_convex(P, x, y) -> bool:
    sign = 0
    for i in range(len(P)):
        (x0, y0), (x1, y1) = P[i], P[(i + 1) % len(P)]
        c = (x1 - x0) * (y - y0) - (y1 - y0) * (x - x0)
        if abs(c) < 1e-9:
            continue
        if sign == 0:
            sign = 1 if c > 0 else -1
        elif (c > 0) != (sign > 0):
            return False
    return True


def _structure(data, rid: str, ver: str) -> list[dict]:
    F: list[dict] = []
    W = f"{rid}/{ver}"
    if not isinstance(data, dict):
        return [finding("error", W, "a version must be a mapping with title, summary, items, ...")]
    for k in data:
        if k == "room":
            F.append(finding("warning", W, "'room' is ignored: the room's walls, doors and windows live in flat.yaml (write_room)"))
        elif k not in VERSION_KEYS:
            F.append(finding("warning", W, f"unknown key '{k}' is ignored (known: {', '.join(sorted(VERSION_KEYS - {'archived', 'based_on'}))})"))
    if not data.get("title"):
        F.append(finding("warning", W, "no title: give the version a short title shown in the version menu"))
    items = data.get("items")
    if items is None:
        items = []
    if not isinstance(items, list):
        return F + [finding("error", W, "items must be a list")]
    seen_ids: set[str] = set()
    for k, it in enumerate(items):
        w = f"{W} items[{k}]"
        if not isinstance(it, dict):
            F.append(finding("error", w, "each item must be a mapping {id, type, at, ...}"))
            continue
        w = f"{W} {it.get('id', f'items[{k}]')}"
        for key in it:
            if key not in ITEM_KEYS:
                F.append(finding("error", w, f"unknown item key '{key}' (item keys: {', '.join(sorted(ITEM_KEYS))}; type-specific values go under params)"))
        if "id" not in it:
            F.append(finding("error", w, "missing id"))
        elif str(it["id"]) in seen_ids:
            F.append(finding("error", w, f"duplicate id '{it['id']}': every item needs its own id"))
        else:
            seen_ids.add(str(it["id"]))
        t = it.get("type")
        if t not in builders.BUILDERS:
            F.append(finding("error", w, f"unknown type {t!r} (catalogue: {', '.join(builders.BUILDERS)})"))
            continue
        if not _pt(it.get("at")):
            F.append(finding("error", w, "at must be [x, y] (mm, room coordinates)"))
        for key in ("rot", "elev"):
            if key in it and not _num(it[key]):
                F.append(finding("error", w, f"{key} must be a number"))
        params = it.get("params") or {}
        if not isinstance(params, dict):
            F.append(finding("error", w, "params must be a mapping"))
            continue
        known = builders.BUILDERS[t][1]
        for key in params:
            if key not in known:
                F.append(finding("error", w, f"'{key}' is not a {t} parameter, it would be ignored (parameters: {', '.join(known)})"))
        if t in ("cabinet_run", "wardrobe"):
            fronts = params.get("fronts", known.get("fronts"))
            if not (isinstance(fronts, list) and fronts and all(isinstance(f, dict) and _num(f.get("w")) for f in fronts)):
                F.append(finding("error", w, "fronts must be a non-empty list of {w: width, kind: door|drawers|open|glass|...}"))
    cams = data.get("cameras")
    if cams is not None and not isinstance(cams, dict):
        F.append(finding("error", W, "cameras must be a mapping: name -> {pos, look, fov}"))
    for k, d in enumerate(data.get("dims") or []):
        if not (isinstance(d, dict) and _pt(d.get("from")) and _pt(d.get("to"))):
            F.append(finding("error", f"{W} dims[{k}]", "a dimension needs from: [x, y] and to: [x, y]"))
    return F


def check_version_data(ws: Workspace, rid: str, ver: str, data) -> list[dict]:
    """Structure + build + geometry checks of a (possibly not yet saved) version."""
    F = _structure(data, rid, ver)
    if any(f["level"] == "error" for f in F):
        return F
    spec = ws.room_spec(rid)
    try:
        sc = scene.build_scene(ws, rid, ver, data=data)
    except Exception as e:  # noqa: BLE001
        return F + [finding("error", f"{rid}/{ver}", f"cannot be built: {e}")]
    for e in sc["errors"]:
        F.append(finding("error", f"{rid}/{ver}", e))
    F += _geometry(sc, spec, rid, ver)
    poly, H = spec["poly"], sc["room"]["height"]
    for name, c in (data.get("cameras") or {}).items():
        F += _check_camera(c, f"{rid}/{ver} camera '{name}'", poly, H)
    return F


def _geometry(sc: dict, spec: dict, rid: str, ver: str) -> list[dict]:
    F: list[dict] = []
    poly = spec["poly"]
    H = sc["room"]["height"]
    items = [i for i in sc["items"] if i["type"] != "room" and not i.get("hidden")]
    S = {it["id"]: solids(it) for it in items}

    # --- outside the room / inside a wall
    for it in items:
        worst = 0.0
        for s in S[it["id"]]:
            if s["z0"] >= H:
                continue
            for x, y in s["pts"]:
                worst = max(worst, _dist_outside(poly, x, y))
        if worst > TOL:
            F.append(finding("warning", f"{rid}/{ver} {it['id']}",
                             f"{it['label']} ({it['type']}) reaches {worst:.0f} mm outside the room outline, i.e. into a wall or "
                             f"beyond it: move or turn it (at {_fmt(it['at'])}, rot {it['rot']:.0f})"))

    # --- items in each other
    def body(it):
        if it["type"] in SOFT:
            return []
        if it["type"] == "plant":  # foliage may brush things; the pot may not
            return [s for s in S[it["id"]] if s["s"] == "cyl" and s["z0"] < 50]
        return S[it["id"]]
    bodies = {it["id"]: body(it) for it in items}
    for a, b in combinations(items, 2):
        depth = 0.0
        for p in bodies[a["id"]]:
            for q in bodies[b["id"]]:
                if min(p["z1"], q["z1"]) - max(p["z0"], q["z0"]) <= TOL:
                    continue
                depth = max(depth, _penetration(p["pts"], q["pts"]))
        if depth > TOL:
            F.append(finding("warning", f"{rid}/{ver} {a['id']}",
                             f"{a['label']} and {b['label']} ({b['id']}) intersect by about {depth:.0f} mm: move one of them"))

    # --- doors, passages and windows
    E = shell.edges(spec)
    for k, o in enumerate(spec.get("openings") or []):
        e = E[o["edge"]]
        horiz = e["a"][1] == e["b"][1]
        face = e["a"][1] if horiz else e["a"][0]
        inward = -(e["n"][1] if horiz else e["n"][0])
        a, b = o["at"]
        P = (lambda u, v: (u, v)) if horiz else (lambda u, v: (v, u))
        name = f"{o['kind']} on edge {o['edge']} ({a:.0f}..{b:.0f})"
        # anything hung or standing in the plane of the opening (a picture on a "wall" that is a hole)
        lo = o.get("sill", 500) if o["kind"] == "window" else 30
        hi = o.get("head", shell.DEFAULTS[{"door": "door_head", "opening": "opening_head"}.get(o["kind"], "head")])
        flat_pts = [P(a + (b - a) * i / 16, face + inward * 15) for i in range(1, 16)]
        hits = _hits([i for i in items if i["type"] != "curtain"], S, flat_pts, lo + 20, hi - 20)
        if hits:
            F.append(finding("warning", f"{rid}/{ver}", f"{', '.join(hits)} sit(s) in the {name}, where there is no wall"))
        if o["kind"] in ("door", "glass_door") and o.get("swing", "in") == "in":
            h, f = (a, b) if o.get("hinge", "a") == "a" else (b, a)
            r = abs(b - a)
            pts = []
            for i in range(1, 12):
                for j in range(1, 12):
                    u, v = h + (f - h) * i / 12, inward * r * j / 12
                    if (u - h) ** 2 + v ** 2 <= r * r:
                        pts.append(P(u, face + v))
            hits = _hits(items, S, pts, 30, 1900)
            if hits:
                F.append(finding("warning", f"{rid}/{ver}", f"the {name} can't open fully: {', '.join(hits)} in its swing"))
        elif o["kind"] in ("door", "opening", "glass_door"):
            pts = [P(a + (b - a) * i / 8, face + inward * 400 * j / 4) for i in range(1, 8) for j in range(1, 5)]
            hits = _hits(items, S, pts, 30, 1900)
            if hits:
                F.append(finding("warning", f"{rid}/{ver}", f"the passage through the {name} is blocked by {', '.join(hits)}"))
        elif o["kind"] == "window":
            sill = o.get("sill", 500)
            pts = [P(a + (b - a) * i / 8, face + inward * 250 * j / 2) for i in range(1, 8) for j in range(1, 3)]
            hits = _hits([i for i in items if i["type"] != "curtain"], S, pts, sill + 250, 1900)
            if hits:
                F.append(finding("warning", f"{rid}/{ver}", f"{', '.join(hits)} stand(s) in front of the {name} and cover it above the sill"))

    # --- cameras inside furniture
    walk = sc["room"]["walk"]
    for v in [*sc["views"], walk]:
        if "pos" not in v or v.get("clip"):
            continue
        x, y, z = v["pos"]
        if z >= H:
            continue
        for it in items:
            if it["type"] in SOFT or it["type"] == "plant":
                continue
            if any(s["z0"] - 50 <= z <= s["z1"] + 50 and _in_convex(_grow(s["pts"], 80), x, y) for s in S[it["id"]]):
                F.append(finding("warning", f"{rid}/{ver} view '{v['name']}'",
                                 f"the camera at ({x:.0f}, {y:.0f}, {z:.0f}) is inside {it['label']} ({it['id']}): the view will be blocked"))
                break
    return F


def _grow(P, d):
    cx = sum(p[0] for p in P) / len(P)
    cy = sum(p[1] for p in P) / len(P)
    out = []
    for x, y in P:
        L = math.hypot(x - cx, y - cy) or 1
        out.append((x + (x - cx) / L * d, y + (y - cy) / L * d))
    return out


def _hits(items, S, pts, z0, z1) -> list[str]:
    hits = []
    for it in items:
        if it["type"] in SOFT:
            continue
        for s in S.get(it["id"], []):
            if s["z1"] <= z0 or s["z0"] >= z1 or len(s["pts"]) < 3:
                continue
            if any(_in_convex(s["pts"], x, y) for x, y in pts):
                hits.append(f"{it['label']} ({it['id']})")
                break
    return hits


def _fmt(p) -> str:
    return "[" + ", ".join(f"{v:.0f}" for v in p) + "]"


# ====================================================================== whole workspace
def check(ws: Workspace, rid: str | None = None, ver: str | None = None) -> list[dict]:
    F: list[dict] = []
    if rid is None:
        F += check_flat(ws)
        rooms = list(ws.rooms())
    else:
        F += check_room_spec(rid, ws.room_spec(rid))
        rooms = [rid]
    for r in rooms:
        if any(f["level"] == "error" and f["where"].startswith(f"room {r}") for f in F):
            continue
        vers = [ver] if ver else [v["id"] for v in ws.list_versions(r)]
        for v in vers:
            try:
                F += check_version_data(ws, r, v, ws.load_version(r, v))
            except WorkspaceError as e:
                F.append(finding("error", f"{r}/{v}", str(e)))
    return F


def report(F: list[dict], ok_text: str = "No problems found.") -> str:
    if not F:
        return ok_text
    errs = [f for f in F if f["level"] == "error"]
    warns = [f for f in F if f["level"] == "warning"]
    lines = [f"{len(errs)} error(s), {len(warns)} warning(s)"]
    lines += [f"ERROR   {f['where']}: {f['msg']}" for f in errs]
    lines += [f"WARNING {f['where']}: {f['msg']}" for f in warns]
    return "\n".join(lines)
