# furnitrox workflow

furnitrox shows a real flat in 3D. You (the agent) write YAML; furnitrox checks it, draws floor plans
and renders stills; the person watches everything live in a browser viewer, where they can switch
versions and compare two of them side by side.

```
<workspace>/flat.yaml                      the flat: name, lang, rooms (outline, walls, doors, windows, cameras)
<workspace>/designs/<room>/<version>.yaml  design versions of a room: furniture + title, summary, rationale
<workspace>/refs/                          reference images (the developer's plan, photos) - optional
```

Tools: `get_flat` (start here) · `read_room` / `write_room` · `read_version` / `write_version` ·
`get_catalog` · `check` · `render_plan` · `render_view` · `open_viewer` · `read_guide`.
Nothing is saved while a check reports an **error**; **warnings** are saved but usually mean a mistake.

## A. Model the flat (when it has no rooms yet)

You need a floor plan: an image or PDF from the person (the developer's sales plan is ideal), plus
anything they measured. Work room by room.

1. **Scale.** Find printed dimensions (e.g. "3260") and use them to read everything else. Prefer
   printed numbers and the plan's room areas over measuring pixels. Ask the person for what the plan
   doesn't say (ceiling height, window sill heights) or state your assumption in the room's `notes`.
2. **One room per space**: living room, bedrooms, kitchen, hall, bathrooms, WC, storage, balcony/loggia.
   Room ids are short lowercase (`living`, `bedroom`, `bath`); names are in the flat's language.
3. **Outline** (`poly`): the room's interior corners in mm, in its own coordinates - x to the right,
   y down the page, (0, 0) usually at the top-left interior corner. Only horizontal and vertical edges.
   Edge *i* runs from `poly[i]` to `poly[i+1]`; `walls` gives each edge's wall thickness (0 = open side).
4. **Doors and windows** (`openings`) sit on an edge: `at: [a, b]` is the span along that edge's axis
   (x for horizontal edges, y for vertical ones). Doors have a hinge side and swing; windows a sill
   and head height. `read_room` lists the numbered edges after you write the room.
5. **Area check**: put the plan's room area into `area`; a warning appears if your outline differs by
   more than 2 % - then a corner is wrong.
6. **Placement** (`origin`): where the room's (0, 0) lies on the whole-flat plan, so rooms line up.
   `get_flat` / `check` warn when rooms overlap.
7. **Cameras**: 2-3 eye-level views per room (`pos` z = 1600, `fov` 60-70), from corners or the doorway
   looking across the room. The bird's-eye overview and the walk start are automatic unless given.
8. **First version** of every room: `write_version(room, 'empty', ...)` with a title and no items, or the
   furniture the person already has. Then `render_plan` each room and compare with the source plan.

Details of every key: `read_guide('flat')`.

## B. Design a room

1. `get_flat`, `read_room(room)`, `read_version` of the existing versions, and what the person asked
   for. Keep their constraints (furniture they keep, budget, style words) in the version's `notes`.
2. `get_catalog()` for the item types, `get_catalog(type)` for parameters and default sizes.
3. Write a **new version id** for every proposal (`reading-corner`, `two-desks`); don't overwrite the
   person's versions unless they ask. A good version has:
   - `title` - short, shown in the version menu ("Proposal – reading corner by the window")
   - `summary` - one or two sentences: what this layout is
   - `rationale` - bullet points: why (light, paths, storage, what it fixes)
   - `items` - the furniture; labels in the flat's language
4. `write_version` -> fix all errors, read every warning (overlap, item in a wall, door can't open,
   window covered, camera inside furniture) and fix it unless it is intended.
5. `render_plan` (cheap) after every change; `render_view` for the eye-level views once the plan is
   right. Look at the images critically: proportions, paths, what you see when you enter.
6. Tell the person what you made and why, and `open_viewer(room, version)` so they can see it and
   compare it with another version in the viewer (the Compare button).

Practical sizes and clearances: `read_guide('taste')`. Version format: `read_guide('designs')`.

## Rules

- Write titles, labels, summaries and notes in the flat's language (`lang` in `get_flat`).
- `set_chosen` records the person's decision - only when they say so. Don't delete their versions
  unless asked (deleting moves files to `_deleted/`, but still ask).
- Limits: rooms are axis-aligned, ceilings are flat, furniture comes from the catalogue
  (use `box` as a placeholder for anything missing and say so).
- `render_view` needs the viewer page open in a browser (it opens once by itself; it may stay in a
  background tab). If it can't connect, give the person the URL.
