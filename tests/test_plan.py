import pytest

from furnitrox import plan, scene


@pytest.mark.parametrize("room,ver", [("living", "starter"), ("living", "open-dining"), ("bedroom", "starter"),
                                      ("bath", "starter"), ("hall", "starter")])
def test_plan_svg_and_png(ws, room, ver):
    sc = scene.build_scene(ws, room, ver)
    assert not sc["errors"]
    svg = plan.build_plan_svg(sc, ws.room_spec(room))
    assert svg.startswith("<svg") and "</svg>" in svg
    png = plan.plan_png(svg, 600)
    assert png[:8] == b"\x89PNG\r\n\x1a\n" and len(png) > 5000


def test_scene_has_views(ws):
    sc = scene.build_scene(ws, "living", "starter")
    names = [v["name"] for v in sc["views"]]
    assert "From the hall" in names and sc["room"]["overview"]["name"]
    assert len(sc["items"]) >= 15
