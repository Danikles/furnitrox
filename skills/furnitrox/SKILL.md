---
name: furnitrox
description: Design the interior of a real flat or house in 3D with the furnitrox tools - model rooms from a floor plan (image or PDF), furnish them as design versions, check clearances, render floor plans and 3D views, and let the person compare versions in a browser viewer. Use when the person wants to plan furniture, try room layouts, model their apartment from a plan, or see a room in 3D.
---

# Interior design with furnitrox

The furnitrox MCP tools keep a flat as YAML in a workspace folder (`flat.yaml` + `designs/<room>/<version>.yaml`).
You write the YAML; furnitrox validates it, draws plans and renders stills; the person watches in a
browser viewer (`open_viewer`) and compares versions there.

1. **Orient.** Call `get_flat`. No workspace yet → ask where it should live (default: the current
   project folder) and the flat's name and language, then `set_workspace(path, create=true, name, lang)`.
   First time in this session → `read_guide('workflow')`; it is short and has the rules.
2. **No rooms yet?** Model them from the person's floor plan: `read_guide('flat')`, then one
   `write_room` per space, checking each with `render_plan` against the source plan. Ask about anything
   the plan doesn't show (ceiling height, sills) or write your assumption in the room's `notes`.
3. **Design.** For every proposal write a *new* version (`write_version(room, '<new-id>', yaml)`) with
   `title`, `summary`, `rationale` and `items`; never overwrite the person's versions unless asked.
   `get_catalog()` lists item types; `read_guide('designs')` explains coordinates and anchors;
   `read_guide('taste')` has clearances and typical sizes.
4. **Check and look.** Fix every error (nothing is saved while there are errors) and treat warnings as
   probable mistakes. Look at `render_plan` after each change and at `render_view` (3D, needs the viewer
   page; it opens itself once) before you present a version. Judge the images critically.
5. **Hand over.** Tell the person what changed and why, then `open_viewer(room, version)` so they can
   compare it with other versions. Record a decision with `set_chosen` only when they make one.

Write all titles, labels and texts in the flat's language (`lang` from `get_flat`). Units are
millimetres; each room has its own coordinates (x right, y down the page).
