# furnitrox

Design the interior of a real flat in 3D, together with Claude.

## Quick start (run it locally)

Needs [uv](https://docs.astral.sh/uv/getting-started/installation/) and Claude Code. Below, `C:\path\to\furnitrox`
is this repo and `C:\path\to\my-flat` your flat's folder (a workspace with `flat.yaml`).

1. **Once: install and register the MCP server** for all your Claude Code projects:
   ```
   cd C:\path\to\furnitrox
   uv sync
   uv run furnitrox init C:\path\to\my-flat --name "My flat" --lang en     # only if you have no workspace yet
   claude mcp add furnitrox --scope user -e FURNITROX_WORKSPACE=C:\path\to\my-flat -- uv run --project C:\path\to\furnitrox --quiet furnitrox mcp
   ```
   Optional: copy `skills/furnitrox` to `~/.claude/skills/furnitrox`, so Claude follows the furnitrox workflow.
2. **Each time: start the viewer** and leave it running:
   ```
   uv run furnitrox serve -w C:\path\to\my-flat      # http://127.0.0.1:8765
   ```
   Keep the tab open, even in the background: Claude's 3D views are rendered in it.
3. **Start Claude Code** (restart it after step 1; `/mcp` should list `furnitrox` as connected) and ask:
   *"Model the rooms from plan.pdf"*, or *"Propose a living-room layout with a corner sofa"*. Claude
   writes the YAML and the viewer reloads by itself.

If the viewer isn't running, the MCP server starts one itself when Claude needs it.

You give Claude your floor plan (the developer's sales plan, a sketch with measurements). Claude
models the rooms and proposes furniture layouts as **versions**, and furnitrox:

- **checks** every version: furniture in walls, pieces overlapping, doors that can't open, blocked
  passages, covered windows, wrong room areas
- **draws floor plans** with dimensions and camera positions, as images Claude can look at
- **renders 3D views** (day or evening light) through the browser viewer, so Claude sees what you see
- **shows everything in a browser viewer**: rooms, versions, photo-like stills, a live 3D
  walk-through, and side-by-side **compare** of two versions

Everything is plain YAML in a folder you own. There is no account, database or cloud: you can
commit it to git and edit it by hand.

## Install (Claude Code plugin)

Needs [uv](https://docs.astral.sh/uv/getting-started/installation/) on your PATH: it installs
Python and the dependencies on the first start, into the plugin's data folder.

```
/plugin install furnitrox --marketplace Danikles/furnitrox
```

Or in two steps: `/plugin marketplace add Danikles/furnitrox`, then `/plugin install furnitrox@furnitrox`.

Then open a folder for your flat and ask, for example:

> Here is the plan of my flat (plan.pdf). Model the rooms, then propose two layouts for the
> living room: one with a corner sofa, one with a dining table for six.

Claude creates the workspace (`flat.yaml`) in the project folder, works through the rooms and
opens the viewer in your browser. The plugin ships a skill that teaches it the workflow, and the
MCP server has guides (`read_guide`) with the file format and practical design rules (clearances,
typical sizes).

To try it on a ready-made flat, copy [`examples/sample-flat`](examples/sample-flat) somewhere and
open that folder.

## The viewer

`http://127.0.0.1:8765` (started by the MCP server when needed, or by `furnitrox serve`).

- **Rooms** on the left; the open version's summary and reasoning below the room.
- **Version** menu: every proposal of the room; ★ marks the one you chose.
- **Renders**: one large still per camera, filmstrip below (← / →). **3D**: orbit, or walk with W A S D.
- **Compare**: pick another version; the still and the floor plan show both, split by a divider you drag.
- **Plan** on the right: the cameras are numbered there; click one to switch. **References** shows the
  images listed in `flat.yaml` (e.g. the developer's plan of the whole flat).
- **Day / Evening** light.

The viewer is read-only and reloads by itself when files change. Claude's 3D stills are rendered
in this page, so keep it open (a background tab is fine).

## Workspace

```
my-flat/
  flat.yaml                     name, language (en | sk), references, rooms
  designs/<room>/<version>.yaml furniture versions: title, summary, rationale, notes, items, cameras
  designs/<room>/_deleted/      deleted versions (recoverable)
  refs/                         reference images
```

A room in `flat.yaml`:

```yaml
rooms:
  bedroom:
    name: Bedroom
    area: 12.78                          # from the plan; a warning appears if the outline disagrees
    origin: [2350, 0]                    # where (0, 0) lies on the whole-flat plan
    poly: [[0, 0], [3600, 0], [3600, 3550], [0, 3550]]   # interior corners, mm, x right, y down
    walls: [300, 300, 150, 150]          # thickness behind each edge
    openings:
      - {edge: 0, kind: window, at: [900, 2700], sill: 850, head: 2350}
      - {edge: 3, kind: door, at: [2600, 3450], hinge: b}
    cameras:
      From the door: {pos: [400, 3000, 1600], look: [3000, 1200, 900], fov: 66}
```

A version:

```yaml
title: "Proposal – desk by the window"
summary: Bed against the outer wall, desk in the daylight.
rationale:
  - 650 mm between the bed and the wardrobe.
items:
  - {id: bed, type: bed, label: Bed 160 × 200, at: [2550, 1500], rot: -90, params: {w: 1600}}
  - {id: desk, type: desk, label: Desk, at: [325, 1200], rot: 90, params: {w: 1200, d: 650}}
```

The full format is in [`furnitrox/docs`](furnitrox/docs): `workflow.md`, `flat.md`, `designs.md` and
`taste.md` (the same texts the MCP server's `read_guide` returns). Item types: sofas, armchairs,
chairs, tables, beds, desks, wardrobes, kitchen cabinet runs and worktops, TV, rugs, curtains, pendant lights,
plants, pictures, bathroom fixtures, washer, and a plain box for anything else (`get_catalog` lists
them with every parameter).

## Command line

```
uv run furnitrox serve -w my-flat            # the viewer (default command)
uv run furnitrox check -w my-flat [room [version]]   # validate; exit code 1 on errors
uv run furnitrox plan living starter -w my-flat -o plan.png
uv run furnitrox init my-flat --name "My flat" --lang en
uv run furnitrox mcp                         # the MCP server on stdio
```

The workspace is `-w`, else `$FURNITROX_WORKSPACE`, else the Claude Code project folder, else the
current folder. Other settings: `FURNITROX_PORT` (viewer port, default 8765) and
`FURNITROX_NO_BROWSER=1` (never open a browser tab).

### Other MCP clients

```json
{ "mcpServers": { "furnitrox": {
    "command": "uv",
    "args": ["run", "--project", "/path/to/furnitrox", "furnitrox", "mcp"],
    "env": { "FURNITROX_WORKSPACE": "/path/to/my-flat" } } } }
```

The tools are: `get_flat`, `set_workspace`, `update_flat`, `read_guide`, `read_room`, `write_room`,
`delete_room`, `read_version`, `write_version`, `delete_version`, `set_chosen`, `check`,
`get_catalog`, `render_plan`, `render_view` and `open_viewer`.

## Limits

Rooms are axis-aligned polygons with flat ceilings. Furniture is parametric (sizes, colours, fronts)
rather than real products. Each room is modelled on its own, so through a door you see outside, not
the next room. The renders are for judging space and proportions; they are not photorealistic.

## Development

```
uv sync
uv run pytest
uv run furnitrox serve -w examples/sample-flat --dev   # reloads the engine code on change
claude plugin validate . --strict
```

three.js (MIT, licence in `furnitrox/web/vendor/three/LICENSE`) is vendored in `furnitrox/web/vendor`. Plans are rasterised with resvg.

## License

MIT
