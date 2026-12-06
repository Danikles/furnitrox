"""furnitrox as an MCP server: an agent models a flat and designs its rooms; furnitrox checks the
files and renders them (floor plans here, 3D stills through the open viewer page).

Run:  furnitrox mcp            (stdio; the workspace is $FURNITROX_WORKSPACE, $CLAUDE_PROJECT_DIR or the cwd)
"""

from __future__ import annotations

import base64
import importlib
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

from mcp.server.mcpserver import Image, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from . import __version__, builders, catalog, parts, plan, scene, shell, validate
from .docs import guide, topics
from .viewer import NoViewerPage, Viewer
from .workspace import LANGS, Workspace, WorkspaceError, parse_yaml, plain

INSTRUCTIONS = """\
furnitrox: interior design of a real flat in 3D. Everything is YAML in a workspace folder:
flat.yaml (the rooms: outline, walls, doors, windows, cameras) and designs/<room>/<version>.yaml
(furniture + title/summary/rationale). A person watches the result in a browser viewer.

Start with get_flat. New to furnitrox in this session? read_guide('workflow') first.
Loop: write_room / write_version -> fix every ERROR (nothing is saved while there are errors) ->
look at render_plan (cheap) and render_view (3D still; needs the viewer page, open_viewer opens it).
Units are millimetres; each room has its own coordinates (x right, y down the page); rot 0 = an item's
front faces +y. Write titles, labels and texts in the flat's language (get_flat tells it).
"""

RO = ToolAnnotations(readOnlyHint=True, openWorldHint=False)
WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False)
DELETE = ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=False, openWorldHint=False)

mcp = MCPServer("furnitrox", title="furnitrox – interior design in 3D", version=__version__, instructions=INSTRUCTIONS)


# ====================================================================== state
class State:
    def __init__(self):
        self.ws: Workspace | None = Workspace.find()
        self.viewer: Viewer | None = None     # our own viewer server (started on demand)
        self.remote: str | None = None        # or the URL of an already running viewer of the same workspace
        self.browser_opened = False
        self.lock = threading.Lock()

    def need_ws(self) -> Workspace:
        _reload_code()
        if self.ws is None or not self.ws.exists():
            hint = base_dir()
            raise ToolError(f"No furnitrox workspace yet (looked for flat.yaml in {hint}). "
                            "Create one with set_workspace(path='.', create=true, name='...', lang='en'|'sk'), "
                            "or point to an existing folder with set_workspace(path='...').")
        return self.ws


S = State()
PKG = Path(__file__).resolve().parent
_code_mtime = max(f.stat().st_mtime for f in PKG.glob("*.py"))


def _reload_code() -> None:
    """Pick up edits of the engine (new item types, parameters, builders) without restarting the server."""
    global _code_mtime
    m = max(f.stat().st_mtime for f in PKG.glob("*.py"))
    if m > _code_mtime:
        _code_mtime = m
        for mod in (parts, shell, builders, plan, scene, catalog, validate):
            try:
                importlib.reload(mod)
            except Exception as e:  # noqa: BLE001 - a half-written file: keep the old code, try again next call
                _code_mtime = 0.0
                print(f"furnitrox: reloading {mod.__name__} failed: {e}", file=sys.stderr)
                break


def base_dir() -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())


def _err(e: Exception) -> ToolError:
    return ToolError(str(e))


def _room_label(ws: Workspace, rid: str) -> str:
    return f"{ws.rooms()[rid].get('name', rid)} ({rid})"


# ====================================================================== viewer link
def viewer_url(start: bool = True) -> str | None:
    """Our viewer, or a running one that serves the same workspace; started when needed."""
    ws = S.need_ws()
    with S.lock:
        if S.viewer:
            return S.viewer.url
        if S.remote and _probe(S.remote, ws):
            return S.remote
        port = int(os.environ.get("FURNITROX_PORT", 8765))
        for p in range(port, port + 3):
            url = f"http://127.0.0.1:{p}/"
            if _probe(url, ws):
                S.remote = url
                return url
        if not start:
            return None
        S.viewer = Viewer(lambda: S.ws, port=port, log_requests=False)
        return S.viewer.start()


def _probe(url: str, ws: Workspace) -> bool:
    try:
        with urllib.request.urlopen(url + "api/info", timeout=1.5) as r:
            info = json.loads(r.read())
        return info.get("app") == "furnitrox" and info.get("workspace") and Path(info["workspace"]) == ws.root
    except (OSError, ValueError):
        return False


def _post(url: str, path: str, body: dict, timeout: float) -> tuple[int, dict]:
    req = urllib.request.Request(url + path.lstrip("/"), data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except ValueError:
            return e.code, {"error": str(e)}


def _open_browser(url: str) -> None:
    if not S.browser_opened and not os.environ.get("FURNITROX_NO_BROWSER"):
        S.browser_opened = True
        try:
            webbrowser.open(url)
        except Exception:  # noqa: BLE001 - headless machines
            pass


def _render(job: dict, timeout: float = 60) -> dict:
    url = viewer_url()
    if S.viewer:  # in-process
        if not S.viewer.page_connected():
            _open_browser(url)
            if not S.viewer.wait_for_page(25):
                raise ToolError(f"No viewer page is open, and none connected within 25 s. Ask the person to open {url} "
                                "in a browser (it can stay in a background tab), then try again.")
        try:
            return S.viewer.submit(job, wait=timeout)
        except NoViewerPage as e:
            raise ToolError(f"{e} ({url})") from None
    end = time.time() + 25
    while True:  # a viewer started by someone else (e.g. `furnitrox serve`)
        code, res = _post(url, "/api/render", {**job, "timeout": timeout}, timeout + 5)
        if code != 503 or time.time() > end:
            break
        _open_browser(url)
        time.sleep(1.5)
    if code == 503:
        raise ToolError(f"No viewer page is open. Ask the person to open {url} in a browser, then try again.")
    if code != 200 and not res.get("image"):
        raise ToolError(res.get("error") or f"render failed (HTTP {code})")
    return res


# ====================================================================== workspace & flat
@mcp.tool(annotations=RO, structured_output=False)
def get_flat() -> str:
    """Overview of the workspace: flat name and language, every room (id, name, stated vs outline area,
    versions with the chosen one), references, the viewer URL if it runs, and problems found by check.
    Call this first."""
    ws = S.need_ws()
    lines = [f"Workspace: {ws.root}", f"Flat: {ws.name}   language: {ws.lang} (write titles, labels and texts in it)"]
    rooms = ws.rooms()
    if not rooms:
        lines.append("No rooms yet: model the flat first (read_guide('flat'), then write_room).")
    for rid, r in rooms.items():
        try:
            area = abs(shell.signed_area(r["poly"])) / 1e6
            a = f"{area:.2f} m²" + (f" (stated {r['area']})" if r.get("area") else "")
        except Exception:  # noqa: BLE001
            a = "outline invalid"
        vs = ws.list_versions(rid)
        vtxt = ", ".join(f"{v['id']}{' *chosen*' if v['chosen'] else ''}" for v in vs) or "no versions"
        lines.append(f"- {rid}: {r.get('name', rid)} · {a} · versions: {vtxt}")
    refs = ws.references()
    if refs:
        lines.append("References: " + ", ".join(f"{x['file']} ({x['title']})" for x in refs))
    url = viewer_url(start=False)
    lines.append(f"Viewer: {url}" if url else "Viewer: not running (open_viewer starts it)")
    F = validate.check(ws)
    if F:
        lines.append("")
        lines.append(validate.report(F))
    return "\n".join(lines)


@mcp.tool(annotations=WRITE, structured_output=False)
def set_workspace(path: str = ".", create: bool = False, name: str | None = None, lang: str = "en") -> str:
    """Switch to the workspace folder at `path` (relative to the project directory), or create it.

    create=true makes flat.yaml + designs/ there (folder may exist; flat.yaml must not).
    name: the flat's name shown in the viewer; lang: 'en' or 'sk' (viewer language, and the language
    to write texts in)."""
    p = Path(path).expanduser()
    p = p if p.is_absolute() else base_dir() / p
    try:
        if create:
            p.mkdir(parents=True, exist_ok=True)
            ws = Workspace.create(p, name or p.resolve().name, lang)
        else:
            ws = Workspace(p)
            if not ws.exists():
                raise ToolError(f"{ws.flat_path} does not exist (use create=true to start a new flat there)")
    except WorkspaceError as e:
        raise _err(e) from None
    S.ws = ws
    S.remote = None
    return f"Workspace: {ws.root}\nFlat: {ws.name} ({ws.lang}), {len(ws.rooms())} room(s)."


@mcp.tool(annotations=WRITE, structured_output=False)
def update_flat(name: str | None = None, lang: str | None = None, references: list[dict] | None = None) -> str:
    """Change the flat's name, language ('en' | 'sk') or reference images.

    references: list of {file: path relative to the workspace (e.g. refs/plan.png), title} - images the
    person can open in the viewer (the developer's plan, photos). Replaces the whole list."""
    ws = S.need_ws()
    try:
        ws.update_flat(name=name, lang=lang, references=references)
    except WorkspaceError as e:
        raise _err(e) from None
    missing = [r.get("file") for r in references or [] if not (ws.root / str(r.get("file", ""))).is_file()]
    return f"Saved. Flat: {ws.name} ({ws.lang})." + (f" Missing files (not shown): {', '.join(missing)}" if missing else "")


@mcp.tool(annotations=RO, structured_output=False)
def read_guide(topic: str = "workflow") -> str:
    """furnitrox documentation. Topics: workflow (how to model a flat and design rooms, start here),
    flat (room format in flat.yaml), designs (version format, coordinates, rotation, anchors),
    taste (practical design rules: clearances, sizes, light)."""
    try:
        return guide(topic)
    except KeyError:
        raise ToolError(f"unknown topic '{topic}'; topics: {', '.join(topics())}") from None


# ====================================================================== rooms
def _room_derived(ws: Workspace, rid: str) -> str:
    spec = ws.room_spec(rid)
    try:
        E = shell.edges(spec)
    except Exception as e:  # noqa: BLE001
        return f"(outline can't be analysed: {e})"
    lines = [f"Outline area: {abs(shell.signed_area(spec['poly'])) / 1e6:.2f} m²", "Edges (index: from -> to, length, wall, outside is):"]
    side = {(0, -1): "-y (up)", (0, 1): "+y (down)", (-1, 0): "-x (left)", (1, 0): "+x (right)"}
    for e in E:
        L = abs(e["b"][0] - e["a"][0]) + abs(e["b"][1] - e["a"][1])
        ops = [o for o in spec.get("openings") or [] if o.get("edge") == e["i"]]
        otxt = "; ".join(f"{o['kind']} {o['at']}" for o in ops)
        lines.append(f"  {e['i']}: {list(e['a'])} -> {list(e['b'])}, {L:.0f} mm, wall {e['t']}, outside {side.get(tuple(e['n']), e['n'])}"
                     + (f"  [{otxt}]" if otxt else ""))
    return "\n".join(lines)


@mcp.tool(annotations=RO, structured_output=False)
def read_room(room: str) -> str:
    """A room's YAML from flat.yaml plus derived facts: area and the numbered edges (openings refer to
    edges by index; `at` spans along the edge's axis)."""
    ws = S.need_ws()
    try:
        return f"{ws.room_text(room)}\n---\n{_room_derived(ws, room)}"
    except WorkspaceError as e:
        raise _err(e) from None


@mcp.tool(annotations=WRITE, structured_output=False)
def write_room(room: str, yaml: str) -> str:
    """Create or replace a room in flat.yaml. `yaml` is the room mapping (name, area, origin, poly, walls,
    openings, cameras ...; see read_guide('flat')). Checked first: with errors nothing is saved.
    Comments in your YAML are kept."""
    ws = S.need_ws()
    try:
        spec = parse_yaml(yaml, f"room '{room}'")
        F = validate.check_room_spec(room, plain(spec))
        if any(f["level"] == "error" for f in F):
            raise ToolError("NOT SAVED.\n" + validate.report(F))
        new = ws.write_room(room, spec)
    except WorkspaceError as e:
        raise _err(e) from None
    F += [f for f in validate.check(ws, room) if f not in F]
    F += [f for f in validate.check_flat(ws) if f["where"] == "flat"]
    out = [f"Saved room '{room}' ({'new' if new else 'updated'}).", _room_derived(ws, room)]
    if not ws.list_versions(room):
        out.append("The room has no design version yet: write_version(room, 'empty' or a proposal) to see it rendered.")
    out.append(validate.report(F))
    return "\n".join(out)


@mcp.tool(annotations=DELETE, structured_output=False)
def delete_room(room: str) -> str:
    """Remove a room from flat.yaml. Its versions are moved to designs/_deleted/ (recoverable)."""
    ws = S.need_ws()
    try:
        moved = ws.delete_room(room)
    except WorkspaceError as e:
        raise _err(e) from None
    return f"Room '{room}' removed." + (f" Its versions are in {moved}." if moved else "")


# ====================================================================== versions
@mcp.tool(annotations=RO, structured_output=False)
def read_version(room: str, version: str) -> str:
    """A design version's YAML (designs/<room>/<version>.yaml)."""
    ws = S.need_ws()
    try:
        return ws.version_text(room, version)
    except WorkspaceError as e:
        raise _err(e) from None


@mcp.tool(annotations=WRITE, structured_output=False)
def write_version(room: str, version: str, yaml: str) -> str:
    """Create or replace a design version of a room. `yaml`: title, summary, rationale (list), notes,
    items (furniture), optional cameras and dims; see read_guide('designs') and get_catalog.
    Checked first: with errors nothing is saved. Warnings (overlaps, furniture in walls, blocked doors,
    cameras inside furniture) are returned - fix them unless they are intended. `saved` is set
    automatically; the chosen flag of a replaced version is kept. The viewer reloads by itself."""
    ws = S.need_ws()
    try:
        ws.room_spec(room)
        data = parse_yaml(yaml, f"version '{version}'")
        if data is None or not isinstance(data, dict):
            raise ToolError("NOT SAVED: the version must be a YAML mapping (title, summary, items, ...)")
        F = validate.check_version_data(ws, room, version, plain(data))
        if any(f["level"] == "error" for f in F):
            raise ToolError("NOT SAVED.\n" + validate.report(F))
        new = ws.write_version(room, version, data)
    except WorkspaceError as e:
        raise _err(e) from None
    return (f"Saved designs/{room}/{version}.yaml ({'new' if new else 'updated'}).\n"
            + validate.report(F, "No problems found.") + "\nNext: render_plan to check the layout, render_view to see it.")


@mcp.tool(annotations=DELETE, structured_output=False)
def delete_version(room: str, version: str) -> str:
    """Delete a version (moved to designs/<room>/_deleted/, recoverable by moving it back)."""
    ws = S.need_ws()
    try:
        moved = ws.delete_version(room, version)
    except WorkspaceError as e:
        raise _err(e) from None
    return f"Moved to {moved}."


@mcp.tool(annotations=WRITE, structured_output=False)
def set_chosen(room: str, version: str = "") -> str:
    """Mark the version the person decided on (listed first, opened by default). Empty version clears it.
    Only on the person's request: it records their decision."""
    ws = S.need_ws()
    try:
        ws.set_chosen(room, version or None)
    except WorkspaceError as e:
        raise _err(e) from None
    return f"Chosen version of {room}: {version}" if version else f"No chosen version in {room}."


@mcp.tool(annotations=RO, structured_output=False)
def check(room: str | None = None, version: str | None = None) -> str:
    """Check the whole workspace, one room (its outline and all versions) or one version."""
    ws = S.need_ws()
    try:
        return validate.report(validate.check(ws, room, version))
    except WorkspaceError as e:
        raise _err(e) from None


@mcp.tool(annotations=RO, structured_output=False)
def get_catalog(type: str | None = None) -> str:  # noqa: A002 - the parameter name agents expect
    """The furniture catalogue. Without `type`: all item types (what they are, anchor point) and the
    material names. With `type`: its parameters with defaults and meaning, and its default size."""
    if type:
        try:
            return json.dumps(catalog.describe(type), ensure_ascii=False, indent=1)
        except ValueError as e:
            raise _err(e) from None
    lines = ["Item keys: " + "; ".join(f"{k}: {v}" for k, v in catalog.COMMON.items()), "", "Types (anchor):"]
    lines += [f"- {c['type']} ({c['anchor']}): {c['what']}" for c in catalog.catalog()]
    lines += ["", "Materials (name: colour) - use for any colour parameter, or '#rrggbb':"]
    lines += [", ".join(f"{k} {v}" for k, v in catalog.materials().items())]
    return "\n".join(lines)


# ====================================================================== pictures
@mcp.tool(annotations=RO, structured_output=False)
def render_plan(room: str, version: str, width: int = 1200) -> list:
    """The floor plan of a version as a PNG: walls, doors with swings, windows, furniture with labels,
    dimensions, and numbered camera positions (the views render_view can show). Cheap - use it after
    every change."""
    ws = S.need_ws()
    try:
        sc = scene.build_scene(ws, room, version)
        png = plan.plan_png(plan.build_plan_svg(sc, ws.room_spec(room)), width)
    except WorkspaceError as e:
        raise _err(e) from None
    views = ", ".join(f"{i}: {v['name']}" for i, v in enumerate(sc["views"], 1)) or "none"
    return [f"{_room_label(ws, room)} / {version}: {sc['title']}\nCameras on the plan: {views}", Image(data=png, format="png")]


@mcp.tool(annotations=RO, structured_output=False)
def render_view(room: str, version: str, view: str | None = None, camera: dict | None = None,
                light: str = "day", width: int = 1024) -> list:
    """A rendered 3D still (JPEG) of a version, the way the person sees it in the viewer.

    view: a camera name or number from render_plan / the room; default = the bird's-eye overview.
    camera: instead of view, {pos: [x, y, z], look: [x, y, z], fov} in room mm (z = height; eye level 1600).
    light: 'day' or 'evening' (ceiling lights, lamps and LEDs on).
    Needs the viewer page open in a browser: it is opened automatically the first time."""
    ws = S.need_ws()
    try:
        sc = scene.build_scene(ws, room, version)
    except WorkspaceError as e:
        raise _err(e) from None
    if light not in ("day", "evening"):
        raise ToolError("light must be 'day' or 'evening'")
    views = [sc["room"]["overview"], *sc["views"]]
    if camera is not None:
        F = validate._check_camera(camera, "camera", sc["room"]["poly"], sc["room"]["height"])
        if any(f["level"] == "error" for f in F):
            raise ToolError(validate.report(F))
        cam, vname = {"fov": 60, **camera, "name": "custom"}, "custom camera"
    else:
        if view in (None, "", "0"):
            cam = views[0]
        elif str(view).isdigit() and 0 < int(view) < len(views):
            cam = views[int(view)]
        else:
            cam = next((v for v in views if v["name"] == view), None)
            if cam is None:
                raise ToolError(f"no view '{view}'. Views: 0: {views[0]['name']}, "
                                + ", ".join(f"{i}: {v['name']}" for i, v in enumerate(views[1:], 1)))
        vname = cam["name"]
    width = max(320, min(int(width), 1920))
    res = _render({"type": "render", "room": room, "version": version, "camera": cam, "light": light, "width": width})
    if not res.get("image"):
        raise ToolError(f"render failed: {res.get('error', 'unknown error')}")
    head, _, b64 = res["image"].partition(",")
    fmt = "png" if "png" in head else "jpeg"
    return [f"{_room_label(ws, room)} / {version}: {sc['title']} - {vname}, {light}", Image(data=base64.b64decode(b64), format=fmt)]


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False), structured_output=False)
def open_viewer(room: str | None = None, version: str | None = None) -> str:
    """Start the browser viewer for the person (opens a tab once) and optionally show them a room/version.
    The viewer is read-only and reloads whenever files change."""
    ws = S.need_ws()
    url = viewer_url()
    connected = S.viewer.page_connected() if S.viewer else True
    if not connected:
        _open_browser(url)
    if room:
        try:
            ws.room_spec(room)
            if version:
                ws.version_text(room, version)
        except WorkspaceError as e:
            raise _err(e) from None
        job = {"type": "show", "room": room, "version": version}
        if S.viewer:
            S.viewer.submit(job, wait=None)
        else:
            _post(url, "/api/show", job, 5)
    return f"Viewer: {url}" + ("" if connected else " (opening it in the browser)")


def main() -> None:
    if S.ws:
        print(f"furnitrox MCP: workspace {S.ws.root}", file=sys.stderr)
    else:
        print(f"furnitrox MCP: no workspace yet (no flat.yaml in {base_dir()})", file=sys.stderr)
    mcp.run("stdio")


if __name__ == "__main__":
    main()
