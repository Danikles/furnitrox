"""Command line:

    furnitrox [serve] [-w FOLDER] [--port 8765] [--no-browser] [--dev]   the browser viewer
    furnitrox mcp                                                         MCP server (stdio)
    furnitrox check [-w FOLDER] [ROOM [VERSION]]                          check rooms and versions
    furnitrox plan ROOM VERSION -o plan.png [-w FOLDER]                   floor plan as PNG
    furnitrox init FOLDER [--name NAME] [--lang en|sk]                    start a new flat
"""

from __future__ import annotations

import argparse
import sys
import webbrowser
from pathlib import Path

from . import __version__
from .workspace import LANGS, Workspace, WorkspaceError


def _ws(a) -> Workspace:
    ws = Workspace.find(a.workspace)
    if ws is None:
        where = a.workspace or "the current folder"
        sys.exit(f"furnitrox: no flat.yaml in {where}. Start one with: furnitrox init <folder>")
    return ws


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="furnitrox", description="Interior design of a real flat in 3D.")
    ap.add_argument("--version", action="version", version=f"furnitrox {__version__}")
    sub = ap.add_subparsers(dest="cmd")

    def wsarg(p):
        p.add_argument("-w", "--workspace", help="folder with flat.yaml (default: $FURNITROX_WORKSPACE or the current folder)")

    s = sub.add_parser("serve", help="run the browser viewer (default)")
    wsarg(s)
    s.add_argument("--port", type=int, default=8765)
    s.add_argument("--no-browser", action="store_true")
    s.add_argument("--dev", action="store_true", help="reload the engine code when it changes")
    sub.add_parser("mcp", help="run the MCP server on stdio")
    c = sub.add_parser("check", help="check rooms and versions")
    wsarg(c)
    c.add_argument("room", nargs="?")
    c.add_argument("version", nargs="?")
    p = sub.add_parser("plan", help="render a floor plan to PNG")
    wsarg(p)
    p.add_argument("room")
    p.add_argument("version")
    p.add_argument("-o", "--out", default="plan.png")
    p.add_argument("--width", type=int, default=1400)
    i = sub.add_parser("init", help="create a new flat workspace")
    i.add_argument("folder")
    i.add_argument("--name", default=None)
    i.add_argument("--lang", choices=LANGS, default="en")

    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0].startswith("-") and argv[0] not in ("-h", "--help", "--version"):
        argv = ["serve", *argv]
    a = ap.parse_args(argv)

    try:
        if a.cmd == "mcp":
            from .mcp_server import main as mcp_main
            mcp_main()
        elif a.cmd == "serve":
            from .viewer import Viewer
            ws = _ws(a)
            v = Viewer(lambda: ws, port=a.port, dev=a.dev)
            url = v.start(tries=1)
            print(f"furnitrox {__version__}: {ws.name} at {url}  (Ctrl+C to stop)\nworkspace: {ws.root}")
            if not a.no_browser and not v.wait_for_page(5):   # a tab left open from before reconnects by itself
                webbrowser.open(url)
            try:
                v.thread.join()
            except KeyboardInterrupt:
                v.stop()
        elif a.cmd == "check":
            from . import validate
            ws = _ws(a)
            F = validate.check(ws, a.room, a.version)
            print(validate.report(F))
            sys.exit(1 if any(f["level"] == "error" for f in F) else 0)
        elif a.cmd == "plan":
            from . import plan, scene
            ws = _ws(a)
            svg = plan.build_plan_svg(scene.build_scene(ws, a.room, a.version), ws.room_spec(a.room))
            Path(a.out).write_bytes(plan.plan_png(svg, a.width))
            print(f"wrote {a.out}")
        elif a.cmd == "init":
            ws = Workspace.create(Path(a.folder), a.name or Path(a.folder).resolve().name, a.lang)
            print(f"created {ws.flat_path}\nnext: add rooms (furnitrox MCP server: write_room), then run: furnitrox serve -w {a.folder}")
    except WorkspaceError as e:
        sys.exit(f"furnitrox: {e}")
    except OSError as e:
        sys.exit(f"furnitrox: {e}")


if __name__ == "__main__":
    main()
