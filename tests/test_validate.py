from furnitrox import validate
from furnitrox.workspace import parse_yaml, plain


def check(ws, room, text):
    return validate.check_version_data(ws, room, "t", plain(parse_yaml(text)))


def msgs(F, level):
    return [f["msg"] for f in F if f["level"] == level]


def test_sample_is_clean(ws):
    assert validate.check(ws) == []


def test_structure_errors(ws):
    F = check(ws, "bedroom", "title: x\nfoo: 1\nitems:\n"
                             "  - {id: a, type: sofaa, at: [100, 100]}\n"
                             "  - {id: b, type: desk, at: [100, 100], params: {width: 3}}\n"
                             "  - {id: b, type: chair, at: [1, 2, 3]}\n")
    errors = " | ".join(msgs(F, "error"))
    assert "sofaa" in errors and "'width'" in errors and "duplicate" in errors.lower()


def test_geometry_warnings(ws):
    W = " | ".join(msgs(check(ws, "bedroom", """
items:
  - {id: bed, type: bed, label: Bed, at: [1800, 1200]}
  - {id: desk, type: desk, label: Desk, at: [1800, 1500]}
  - {id: far, type: chair, label: Far, at: [5000, 1000]}
  - {id: block, type: box, label: Block, at: [600, 3000], params: {w: 600, d: 600, h: 900}}
  - {id: tall, type: wardrobe, label: Tall, at: [1200, 0], rot: 0, params: {fronts: [{w: 600, kind: door, n: 1}]}}
"""), "warning"))
    assert "intersect" in W                       # bed and desk
    assert "outside the room" in W                # chair beyond the wall
    assert "can't open fully" in W                # box in the door swing
    assert "cover it above the sill" in W         # wardrobe in front of the window


def test_picture_in_an_opening(ws):
    W = msgs(check(ws, "hall", "items:\n  - {id: art, type: wall_art, label: Art, at: [1500, 1050], rot: 180, elev: 900, params: {w: 500, h: 600}}\n"), "warning")
    assert any("no wall" in w for w in W)


def test_room_spec_errors():
    F = validate.check_room_spec("x", {"name": "X", "poly": [[0, 0], [1000, 500], [0, 1000]], "walls": [100]})
    assert msgs(F, "error")
    F = validate.check_room_spec("x", {"name": "X", "area": 2.0, "poly": [[0, 0], [1000, 0], [1000, 1000], [0, 1000]],
                                       "walls": [100] * 4, "openings": [{"edge": 7, "kind": "door", "at": [0, 800]}]})
    assert any("edge" in m for m in msgs(F, "error"))
    assert any("area" in m for m in msgs(F, "warning"))
