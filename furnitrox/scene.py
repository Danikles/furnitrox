"""Room spec (flat.yaml) + design version (designs/<room>/<version>.yaml) -> scene JSON for the viewer."""

from __future__ import annotations

import copy

from . import builders, i18n, plan, shell
from .parts import MATERIALS
from .workspace import Workspace, WorkspaceError

VERSION_KEYS = ("title", "saved", "chosen", "summary", "rationale", "notes", "items", "cameras", "dims", "based_on")


def build_item(it: dict) -> dict:
    t = it.get("type")
    if t not in builders.BUILDERS:
        raise ValueError(f"unknown type '{t}' (known: {', '.join(builders.BUILDERS)})")
    fn, defaults, anchor = builders.BUILDERS[t]
    params = copy.deepcopy(defaults)
    params.update(it.get("params") or {})
    at = it.get("at", [0, 0])
    return {
        "id": str(it["id"]),
        "type": t,
        "label": str(it.get("label", it["id"])),
        "group": it.get("group", "misc"),
        "at": [float(at[0]), float(at[1])],
        "elev": float(it.get("elev", 0)),
        "rot": float(it.get("rot", 0)),
        "movable": True,
        "hidden": bool(it.get("hidden", False)),
        "anchor": anchor,
        "params": params,
        "parts": fn(params),
    }


def bbox(poly) -> list[float]:
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    return [min(xs), min(ys), max(xs), max(ys)]


def auto_overview(spec: dict) -> dict:
    """Bird's-eye view from the +y side, for rooms that don't define one."""
    x0, y0, x1, y1 = bbox(spec["poly"])
    w, d = x1 - x0, y1 - y0
    s = max(w, d)
    return {"pos": [x0 + w / 2 + 0.25 * s, y1 + 0.75 * s + 1500, 1.2 * s + 2500], "look": [x0 + w / 2, y0 + d / 2, 0], "fov": 50}


def auto_walk(spec: dict) -> dict:
    """Eye-level start inside the room, looking along its longer side."""
    x0, y0, x1, y1 = bbox(spec["poly"])
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    if not shell.inside(spec["poly"], cx, cy):  # L-shaped rooms: centre of the biggest rectangle
        r = max(shell.rectangles(spec["poly"]), key=lambda q: (q[1] - q[0]) * (q[3] - q[2]))
        cx, cy = (r[0] + r[1]) / 2, (r[2] + r[3]) / 2
    look = [x1, cy, 1300] if (x1 - x0) >= (y1 - y0) else [cx, y1, 1300]
    return {"pos": [cx, cy, 1650], "look": look, "fov": 64}


def build_scene(ws: Workspace, rid: str, ver: str, data: dict | None = None) -> dict:
    """data: an already-loaded version (used to check a version before it is written)."""
    spec = ws.room_spec(rid)
    d = ws.load_version(rid, ver) if data is None else data
    lang = ws.lang
    items, errors = [], []
    r = shell.build_shell(spec)
    r["group"] = "room"
    items.append(r)
    seen = set()
    raw_items = d.get("items") or []
    if not isinstance(raw_items, list):
        errors.append("items: must be a list")
        raw_items = []
    for k, it in enumerate(raw_items):
        try:
            if not isinstance(it, dict) or "id" not in it:
                raise ValueError("each item needs at least 'id' and 'type'")
            if it["id"] in seen:
                raise ValueError(f"duplicate id '{it['id']}'")
            seen.add(it["id"])
            items.append(build_item(it))
        except Exception as e:  # noqa: BLE001 - keep the scene usable, report in UI
            ident = it.get("id", f"#{k}") if isinstance(it, dict) else f"#{k}"
            errors.append(f"{ident}: {e}")
    out = {
        "name": f"{rid}/{ver}",
        "room_id": rid,
        "version": ver,
        "title": str(d.get("title") or ver),
        "saved": str(d.get("saved") or ""),
        "chosen": bool(d.get("chosen", False)),
        "summary": d.get("summary") or "",
        "rationale": d.get("rationale") or [],
        "notes": d.get("notes") or "",
        "room": {"id": rid, "name": spec.get("name", rid), "code": spec.get("code", ""), "poly": spec["poly"],
                 "bbox": bbox(spec["poly"]), "origin": spec.get("origin", [0, 0]),
                 "height": r["info"]["height"],
                 "overview": {**(spec.get("overview") or auto_overview(spec)), "name": i18n.t(lang, "overview")},
                 "walk": {**(spec.get("walk") or auto_walk(spec)), "name": i18n.t(lang, "walk")}},
        "materials": MATERIALS,
        "items": items,
        "cameras": d.get("cameras") or {},
        "dims": d.get("dims") or [],
        "errors": errors,
    }
    out["views"] = plan.cameras_for(out, spec)
    return out
