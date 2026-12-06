"""A workspace: one flat, kept as plain YAML files in a folder.

    flat.yaml                     the flat: name, language, rooms (outline, walls, doors, windows, cameras)
    designs/<room>/<version>.yaml design versions of a room: furniture + text (title, summary, rationale)
    designs/<room>/_deleted/      deleted versions are moved here, never really removed
    refs/                         optional reference images (the developer's plan, photos ...)

The engine (furnitrox package) never contains a flat; it always works on a workspace folder.
"""

from __future__ import annotations

import io
import os
import re
import shutil
import threading
from datetime import datetime
from pathlib import Path

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap

NAME = re.compile(r"[a-z0-9][a-z0-9\-]{0,63}")
LANGS = ("en", "sk")
META = ("title", "saved", "chosen", "based_on", "archived")

_rt = YAML()  # round-trip: keeps comments and key order
_rt.indent(mapping=2, sequence=4, offset=2)
_rt.width = 4096
_rt.preserve_quotes = True


class WorkspaceError(ValueError):
    """A problem the caller (person or agent) can fix: bad name, missing file, invalid YAML ..."""


def plain(x):
    """ruamel CommentedMap/Seq (or anything YAML) -> plain dict/list."""
    if isinstance(x, dict):
        return {str(k): plain(v) for k, v in x.items()}
    if isinstance(x, list):
        return [plain(v) for v in x]
    return x


def parse_yaml(text: str, what: str = "YAML"):
    """Round-trip parse; raises WorkspaceError with the line number on a syntax error."""
    try:
        return _rt.load(text)
    except Exception as e:  # noqa: BLE001 - ruamel raises many types
        raise WorkspaceError(f"{what} does not parse: {e}") from None


def dump_yaml(data) -> str:
    buf = io.StringIO()
    _rt.dump(data, buf)
    return buf.getvalue()


def check_name(kind: str, name: str) -> str:
    if not isinstance(name, str) or not NAME.fullmatch(name):
        raise WorkspaceError(f"invalid {kind} id '{name}': use lowercase letters, digits and '-' (e.g. 'living', 'cozy-corner')")
    return name


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def _stamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


FLAT_TEMPLATE = """\
# furnitrox workspace: the flat. Millimetres; each room has its own coordinates
# (x to the right, y down the page) and `origin` places it on the whole-flat plan.
# Room format: ask the furnitrox MCP server for read_guide('flat').
name: {name}
lang: {lang}
rooms: {{}}
"""


class Workspace:
    def __init__(self, root: str | Path):
        self.root = Path(root).expanduser().resolve()
        self.lock = threading.RLock()
        self._flat_cache: tuple[float, dict] | None = None

    # ------------------------------------------------------------------ locating
    def __repr__(self) -> str:
        return f"Workspace({str(self.root)!r})"

    @property
    def flat_path(self) -> Path:
        return self.root / "flat.yaml"

    @property
    def designs(self) -> Path:
        return self.root / "designs"

    @property
    def refs(self) -> Path:
        return self.root / "refs"

    def exists(self) -> bool:
        return self.flat_path.is_file()

    @classmethod
    def find(cls, explicit: str | Path | None = None) -> "Workspace | None":
        """explicit path > $FURNITROX_WORKSPACE > $CLAUDE_PROJECT_DIR > current directory.

        Returns the first candidate that contains a flat.yaml, else None."""
        cands = [explicit, os.environ.get("FURNITROX_WORKSPACE"), os.environ.get("CLAUDE_PROJECT_DIR"), os.getcwd()]
        for c in cands:
            if c and (Path(c).expanduser() / "flat.yaml").is_file():
                return cls(c)
        return None

    @classmethod
    def create(cls, root: str | Path, name: str, lang: str = "en") -> "Workspace":
        ws = cls(root)
        if ws.exists():
            raise WorkspaceError(f"{ws.flat_path} already exists")
        if lang not in LANGS:
            raise WorkspaceError(f"lang must be one of {', '.join(LANGS)}")
        safe = (name or "My flat").replace("\n", " ").strip()
        _atomic_write(ws.flat_path, FLAT_TEMPLATE.format(name=_yaml_scalar(safe), lang=lang))
        ws.designs.mkdir(exist_ok=True)
        return ws

    # ------------------------------------------------------------------ flat.yaml
    def _load_flat_rt(self):
        if not self.exists():
            raise WorkspaceError(f"no flat.yaml in {self.root}")
        d = parse_yaml(self.flat_path.read_text(encoding="utf-8"), "flat.yaml")
        if d is None:
            d = CommentedMap()
        if not isinstance(d, dict):
            raise WorkspaceError("flat.yaml must be a mapping with 'name', 'lang' and 'rooms'")
        if d.get("rooms") is None:
            d["rooms"] = CommentedMap()
        return d

    def flat(self) -> dict:
        """flat.yaml as plain data (cached until the file changes)."""
        with self.lock:
            m = self.flat_path.stat().st_mtime_ns if self.exists() else 0
            if self._flat_cache and self._flat_cache[0] == m:
                return self._flat_cache[1]
            d = plain(self._load_flat_rt())
            if not isinstance(d.get("rooms"), dict):
                raise WorkspaceError("flat.yaml: 'rooms' must be a mapping of room id -> room")
            self._flat_cache = (m, d)
            return d

    @property
    def name(self) -> str:
        return str(self.flat().get("name") or self.root.name)

    @property
    def lang(self) -> str:
        lang = self.flat().get("lang", "en")
        return lang if lang in LANGS else "en"

    def references(self) -> list[dict]:
        out = []
        for r in self.flat().get("references") or []:
            if isinstance(r, str):
                r = {"file": r}
            f = str(r.get("file", ""))
            if f and (self.root / f).is_file():
                out.append({"file": f.replace("\\", "/"), "title": str(r.get("title", Path(f).stem))})
        return out

    def rooms(self) -> dict:
        return self.flat()["rooms"]

    def room_spec(self, rid: str) -> dict:
        check_name("room", rid)
        r = self.rooms().get(rid)
        if not isinstance(r, dict):
            raise WorkspaceError(f"unknown room '{rid}' (rooms: {', '.join(self.rooms()) or 'none yet'})")
        return r

    def room_text(self, rid: str) -> str:
        self.room_spec(rid)
        d = self._load_flat_rt()
        return dump_yaml(d["rooms"][rid])

    def write_room(self, rid: str, spec) -> bool:
        """Insert or replace a room (spec: round-trip mapping). Returns True if it is new."""
        check_name("room", rid)
        with self.lock:
            d = self._load_flat_rt()
            new = rid not in d["rooms"]
            d["rooms"][rid] = spec
            _atomic_write(self.flat_path, dump_yaml(d))
            self._flat_cache = None
            return new

    def delete_room(self, rid: str) -> str | None:
        """Remove a room from flat.yaml; its versions folder is moved to designs/_deleted/."""
        self.room_spec(rid)
        with self.lock:
            d = self._load_flat_rt()
            del d["rooms"][rid]
            _atomic_write(self.flat_path, dump_yaml(d))
            self._flat_cache = None
            src = self.designs / rid
            if src.is_dir():
                dst = self.designs / "_deleted" / f"{rid}-{datetime.now():%Y%m%d-%H%M%S}"
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), str(dst))
                return str(dst.relative_to(self.root))
            return None

    def update_flat(self, name: str | None = None, lang: str | None = None, references: list | None = None) -> None:
        with self.lock:
            d = self._load_flat_rt()
            if name is not None:
                d["name"] = name
            if lang is not None:
                if lang not in LANGS:
                    raise WorkspaceError(f"lang must be one of {', '.join(LANGS)}")
                d["lang"] = lang
            if references is not None:
                d["references"] = references
            _atomic_write(self.flat_path, dump_yaml(d))
            self._flat_cache = None

    # ------------------------------------------------------------------ versions
    def version_path(self, rid: str, ver: str) -> Path:
        check_name("room", rid)
        check_name("version", ver)
        return self.designs / rid / f"{ver}.yaml"

    def _version_meta(self, f: Path) -> dict:
        try:
            d = plain(parse_yaml(f.read_text(encoding="utf-8"), f.name)) or {}
            if not isinstance(d, dict):
                raise WorkspaceError("not a mapping")
        except WorkspaceError as e:
            d = {"title": f"{f.stem} (broken: {e})"}
        return {"id": f.stem, "title": str(d.get("title") or f.stem), "saved": str(d.get("saved") or ""),
                "chosen": bool(d.get("chosen", False))}

    def list_versions(self, rid: str) -> list[dict]:
        """Versions of a room, newest first."""
        check_name("room", rid)
        folder = self.designs / rid
        out = [self._version_meta(f) for f in folder.glob("*.yaml") if NAME.fullmatch(f.stem)] if folder.is_dir() else []
        out.sort(key=lambda v: (v["saved"], v["id"]), reverse=True)
        return out

    def default_version(self, rid: str) -> str | None:
        """The version a room opens with: the chosen one, else the newest."""
        vs = self.list_versions(rid)
        for v in vs:
            if v["chosen"]:
                return v["id"]
        return vs[0]["id"] if vs else None

    def version_text(self, rid: str, ver: str) -> str:
        p = self.version_path(rid, ver)
        if not p.is_file():
            known = ", ".join(v["id"] for v in self.list_versions(rid)) or "none yet"
            raise WorkspaceError(f"room '{rid}' has no version '{ver}' (versions: {known})")
        return p.read_text(encoding="utf-8")

    def load_version(self, rid: str, ver: str) -> dict:
        d = plain(parse_yaml(self.version_text(rid, ver), f"designs/{rid}/{ver}.yaml"))
        if d is None:
            d = {}
        if not isinstance(d, dict):
            raise WorkspaceError(f"designs/{rid}/{ver}.yaml must be a mapping")
        return d

    def write_version(self, rid: str, ver: str, data) -> bool:
        """Write a version (round-trip mapping). Stamps `saved`; keeps the `chosen` flag of the file it replaces.
        Returns True if the version is new."""
        self.room_spec(rid)
        p = self.version_path(rid, ver)
        with self.lock:
            new = not p.exists()
            was_chosen = (not new) and self._version_meta(p)["chosen"]
            data.pop("chosen", None)
            data.pop("saved", None)
            pos = 1 if "title" in data else 0
            data.insert(pos, "saved", _stamp())
            if was_chosen:
                data.insert(pos + 1, "chosen", True)
            _atomic_write(p, dump_yaml(data))
            return new

    def delete_version(self, rid: str, ver: str) -> str:
        p = self.version_path(rid, ver)
        self.version_text(rid, ver)  # raises a helpful error when missing
        with self.lock:
            dst = self.designs / rid / "_deleted" / f"{ver}-{datetime.now():%Y%m%d-%H%M%S}.yaml"
            dst.parent.mkdir(exist_ok=True)
            shutil.move(str(p), str(dst))
            return str(dst.relative_to(self.root))

    def set_chosen(self, rid: str, ver: str | None) -> None:
        """Mark one version as the chosen one (shown first, opened by default); None clears it."""
        if ver:
            self.version_text(rid, ver)
        with self.lock:
            for v in self.list_versions(rid):
                p = self.version_path(rid, v["id"])
                want = v["id"] == ver
                if v["chosen"] == want:
                    continue
                d = parse_yaml(p.read_text(encoding="utf-8"), p.name)
                if want:
                    d.insert(2 if "saved" in d else 1, "chosen", True)
                else:
                    d.pop("chosen", None)
                _atomic_write(p, dump_yaml(d))

    # ------------------------------------------------------------------ change tracking
    def stamp(self, rid: str | None = None, ver: str | None = None) -> float:
        """Latest modification time of what a view of (room, version) depends on."""
        m = self.flat_path.stat().st_mtime if self.exists() else 0.0
        if rid and ver:
            try:
                m = max(m, self.version_path(rid, ver).stat().st_mtime)
            except (OSError, WorkspaceError):
                pass
        return m


def _yaml_scalar(s: str) -> str:
    """A one-line string as a safe YAML scalar."""
    buf = io.StringIO()
    YAML().dump({"v": s}, buf)
    return buf.getvalue().split(":", 1)[1].strip()
