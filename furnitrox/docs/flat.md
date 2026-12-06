# flat.yaml – the flat and its rooms

```yaml
name: Flat on Elm Street        # shown in the viewer
lang: en                        # en | sk: viewer language and the language to write texts in
references:                     # optional images the person can open in the viewer
  - {file: refs/plan.png, title: Developer's floor plan}
rooms:
  bedroom:                      # room id: lowercase letters, digits, '-'
    name: Bedroom
    code: "1.05"                # optional label from the plan
    area: 13.1                  # m² from the plan: outline is checked against it
    notes: Window sill height assumed 850.
    origin: [4050, 2420]        # where this room's (0, 0) lies on the whole-flat plan (mm)
    poly: [[0, 0], [3260, 0], [3260, 4010], [0, 4010]]   # interior corners, axis-aligned
    walls: [100, 180, 400, 100] # wall thickness behind each edge (edge i = poly[i] -> poly[i+1]); 0 = no wall
    openings:
      - {edge: 0, kind: door, at: [1230, 2030], hinge: a, swing: in}
      - {edge: 2, kind: window, at: [660, 2650], sill: 500, head: 2400}
    cameras:                    # eye-level views (render_view, numbered on the plan)
      From the door: {pos: [1650, 350, 1600], look: [1500, 4010, 900], fov: 64}
      From the window: {pos: [2300, 3700, 1600], look: [900, 0, 1000], fov: 64}
```

All lengths in millimetres. Coordinates: x to the right, y down the page, z up (height above floor).

## Keys

| key | meaning |
|---|---|
| `name`, `code`, `area`, `notes` | label, plan code, plan area in m² (checked), assumptions |
| `origin` | `[x, y]` of the room's (0, 0) in whole-flat coordinates |
| `poly` | interior outline, ≥ 4 corners, every edge horizontal or vertical, order either way round |
| `walls` | one thickness per edge; 0 = no wall (open side, e.g. a balcony edge) |
| `openings` | doors, windows, openings on edges (below) |
| `extra_walls` | `[x0, x1, y0, y1]` or `[x0, x1, y0, y1, height]`: a column, a short wall, a 1.2 m installation wall |
| `railing` | list of edge indices that get a glass balustrade (balconies, loggias; give them wall 0) |
| `floor` | floor material, default `floor_oak` (bathrooms: `tiles_grey`, balconies: `loggia_tiles`) |
| `loggia` | `{x: [x0, x1], y: [y0, y1]}`: a balcony floor outside the room, seen through the windows |
| `lights` | `[[x, y], ...]` ceiling downlights (lit in the evening view); default one in the middle; `[]` none |
| `spot` | `{intensity, distance, angle}` of those lights |
| `params` | `{height: 2650}` ceiling height and defaults `door_head` 2050, `opening_head` 2100, `sill` 500, `head` 2400 |
| `cameras` | `name: {pos: [x, y, z], look: [x, y, z], fov}`; fov is vertical degrees |
| `overview` | bird's-eye camera; automatic if missing |
| `walk` | where walking starts in the 3D view; automatic if missing |
| `hints` | `[{rect: [x, y, w, h], label}]` grey neighbouring spaces drawn on the plan ("hall") |
| `dims` | `[{from: [x, y], to: [x, y], offset, label}]` plan dimensions; default: one per edge |

## Openings

```yaml
- {edge: 1, kind: door, at: [1450, 2250], hinge: b, swing: out, head: 2050, color: anthracite}
- {edge: 3, kind: glass_door, at: [6730, 7830], hinge: a, head: 2400}     # balcony door: glass, frame
- {edge: 4, kind: window, at: [900, 2900], sill: 500, head: 2400, mullions: 1}
- {edge: 1, kind: opening, at: [1220, 2320], head: 2100, stub: 1600}      # doorless opening
```

- `edge`: index into the edges (see `read_room`). `at`: `[a, b]` along the edge's axis - x for a
  horizontal edge, y for a vertical one - inside the edge's span; openings on one edge must not overlap.
- `door`: `hinge` a = hinge at `at[0]`, b = at `at[1]`; `swing` in (into this room, default) or out
  (away from it; the same door seen from the next room is usually `out`). `color` = leaf colour.
- `glass_door`: framed glass door (balconies), hinge/swing as doors.
- `window`: `sill` and `head` heights; `mullions` vertical bars (default 1).
- `opening`: a doorless gap up to `head`; `stub` = depth of a short closed passage drawn behind it.

## The same wall from two rooms

Each room is built on its own, with its own walls, so a door between two rooms appears in both:
as `swing: in` in the room it opens into and `swing: out` in the other. Keep the span consistent
through the origins: a door at flat x 5280..6080 is `at: [1230, 2030]` in a room with origin x 4050.
