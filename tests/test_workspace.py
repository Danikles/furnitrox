import pytest

from furnitrox import shell
from furnitrox.workspace import Workspace, WorkspaceError, parse_yaml


def test_sample_rooms_and_areas(ws):
    rooms = ws.rooms()
    assert set(rooms) == {"living", "bedroom", "bath", "hall"}
    for rid, spec in rooms.items():
        assert abs(abs(shell.signed_area(spec["poly"])) / 1e6 - spec["area"]) < 0.01, rid


def test_create_and_find(tmp_path, monkeypatch):
    w = Workspace.create(tmp_path / "new", "Test flat", "sk")
    assert w.exists() and w.name == "Test flat" and w.lang == "sk" and w.rooms() == {}
    monkeypatch.delenv("FURNITROX_WORKSPACE", raising=False)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path / "new"))
    assert Workspace.find().root == w.root
    with pytest.raises(WorkspaceError):
        Workspace.create(tmp_path / "new", "again")


def test_version_roundtrip_keeps_comments_and_chosen(ws):
    text = "title: A  # my comment\nitems: []\n"
    assert ws.write_version("bath", "alt", parse_yaml(text)) is True
    saved = ws.version_text("bath", "alt")
    assert "# my comment" in saved and "saved:" in saved
    ws.set_chosen("bath", "alt")
    assert ws.default_version("bath") == "alt"
    assert ws.write_version("bath", "alt", parse_yaml("title: B\nitems: []\n")) is False
    assert ws.load_version("bath", "alt")["chosen"] is True        # kept on rewrite
    ws.set_chosen("bath", None)
    assert not any(v["chosen"] for v in ws.list_versions("bath"))


def test_delete_moves_to_deleted(ws):
    moved = ws.delete_version("living", "open-dining")
    assert "_deleted" in moved and (ws.root / moved).is_file()
    assert [v["id"] for v in ws.list_versions("living")] == ["starter"]
    moved = ws.delete_room("hall")
    assert "hall" not in ws.rooms() and (ws.root / moved).is_dir()


@pytest.mark.parametrize("bad", ["Living", "../x", "", "a b", "x" * 70])
def test_names_are_checked(ws, bad):
    with pytest.raises(WorkspaceError):
        ws.version_path("living", bad)
