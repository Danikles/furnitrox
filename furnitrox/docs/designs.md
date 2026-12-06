# Design versions – designs/<room>/<version>.yaml

```yaml
title: "Proposal – reading corner by the window"
summary: >-
  Bed against the inner wall, desk under the window, armchair and lamp in the corner.
rationale:
  - The desk gets daylight from the left; the bed is out of the window draught.
  - 800 mm free path from the door to the window.
notes: Keeps the existing 160 cm bed. Wardrobe depth 600 assumed.
items:
  - {id: bed, type: bed, label: Bed 160 × 200, at: [1300, 1100], rot: 0, params: {w: 1600}}
  - {id: desk, type: desk, label: Desk, at: [2400, 3650], rot: 180, params: {w: 1200, d: 600}}
  - id: wardrobe
    type: wardrobe
    label: Wardrobe
    at: [0, 4010]            # back-left corner: against the left wall, running up from y 4010
    rot: 90
    params: {fronts: [{w: 1000, kind: door, n: 2}, {w: 1000, kind: door, n: 2}]}
cameras:                     # optional extra views for this version (the room's views are added)
  Reading corner: {pos: [2900, 3600, 1300], look: [800, 1000, 900], fov: 62}
dims:                        # optional red dimensions on the plan (clearances you want to show)
  - {from: [1300, 2100], to: [1300, 2900], offset: 0, label: "800 path"}
```

`saved` (timestamp) and `chosen` are managed by furnitrox; you don't write them.

## Coordinates, rotation, anchors

- Millimetres in **the room's own coordinates** (as in its `poly`): x to the right, y down the page.
- `at: [x, y]` is the item's **anchor**; `rot` turns the item around it:
  `0` = the item's front faces **+y** (down the page), `90` = faces +x, `-90` = faces -x, `180` = faces -y.
  Any angle works (e.g. 45 for an armchair in a corner).
- Anchor per type (`get_catalog` lists it):
  - **centre** of the footprint - free-standing furniture (sofa, bed, table, chair, toilet ...)
  - **back-left** corner (back = against the wall, left = seen from the front) - cabinetry, wardrobes,
    panels, curtains, pictures: put `at` on the wall line and choose `rot` so the front faces the room.
    With `rot: 0` the item runs along +x from `at`; with `rot: 90` its back is on the left (-x) and it
    runs towards -y from `at`; with `rot: -90` its back is on the right and it runs towards +y;
    with `rot: 180` its back is at the bottom and it runs towards -x.
  - **tv**: back-centre of the bottom edge.
- `elev`: height of the item's base above the floor - wall cabinets (1450), TV (900-1100), pictures.
- Footprint after rotation: a 2000 × 600 item at `rot: 90` occupies 600 in x and 2000 in y.

Work out each item's rectangle (x0..x1, y0..y1) before writing it, keep it inside the outline, and let
`write_version`'s warnings catch the rest.

## Items

| key | meaning |
|---|---|
| `id` | unique in the version (`sofa`, `chair-2`) |
| `type` | catalogue type (`get_catalog`) |
| `label` | name on the plan and in the viewer, in the flat's language; include the size if it matters ("Sofa 240") |
| `at`, `rot`, `elev` | placement (above) |
| `params` | type parameters; unknown names are errors (they would be ignored) |
| `hidden` | `true` keeps the item in the file without showing it |

Colours: any material name from `get_catalog()` (e.g. `oak_solid`, `white_matt`, `boucle`, `linen_sand`)
or `'#rrggbb'`.

## Cameras and views

The plan numbers the cameras: the version's own `cameras` first, then the room's. `render_view`
takes a name or number, or a free `camera: {pos, look, fov}`. Eye level is z 1600; a seated view
1200; `fov` 55-70 looks natural. Keep cameras inside the room and out of furniture (warned).
