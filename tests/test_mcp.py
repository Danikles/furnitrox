import asyncio

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from furnitrox import mcp_server as M


@pytest.fixture
def srv(ws, monkeypatch):
    monkeypatch.setenv("FURNITROX_NO_BROWSER", "1")
    M.S.ws = ws
    yield M
    if M.S.viewer:
        M.S.viewer.stop()
        M.S.viewer = None


def test_tools_listed(srv):
    tools = {t.name for t in asyncio.run(srv.mcp.list_tools())}
    assert {"get_flat", "write_version", "render_plan", "render_view", "open_viewer", "read_guide"} <= tools


def test_flat_and_guides(srv):
    out = srv.get_flat()
    assert "Sample flat" in out and "living" in out
    for topic in ("workflow", "flat", "designs", "taste"):
        assert len(srv.read_guide(topic)) > 500
    with pytest.raises(ToolError):
        srv.read_guide("nope")


def test_write_version_refuses_errors(srv, ws):
    with pytest.raises(ToolError, match="NOT SAVED"):
        srv.write_version("bath", "x", "items:\n  - {id: a, type: nope, at: [0, 0]}\n")
    assert not ws.version_path("bath", "x").exists()
    out = srv.write_version("bath", "x", "title: X\nitems:\n  - {id: wc, type: toilet, label: WC, at: [1920, 1300], rot: -90}\n")
    assert "Saved" in out and ws.version_path("bath", "x").exists()


def test_render_plan_via_call_tool(srv):
    res = asyncio.run(srv.mcp.call_tool("render_plan", {"room": "living", "version": "starter", "width": 600}))
    kinds = [c.type for c in res.content]
    assert kinds == ["text", "image"] and not res.is_error


def test_write_and_delete_room(srv, ws):
    out = srv.write_room("store", "name: Store\narea: 1.0\norigin: [6000, 0]\npoly: [[0,0],[1000,0],[1000,1000],[0,1000]]\nwalls: [100,100,100,100]\n")
    assert "Saved room 'store'" in out and "store" in ws.rooms()
    with pytest.raises(ToolError, match="NOT SAVED"):
        srv.write_room("bad", "name: Bad\npoly: [[0,0],[10,0]]\n")
    srv.delete_room("store")
    assert "store" not in ws.rooms()


def test_no_workspace(srv):
    srv.S.ws = None
    with pytest.raises(ToolError, match="set_workspace"):
        srv.get_flat()
