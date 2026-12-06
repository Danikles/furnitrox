"""The local web viewer: serves the three.js page and the scenes of one workspace.

It is read-only (it never writes into the workspace). The page is also the renderer for agents:
the MCP server queues a render job here, an open viewer tab picks it up (long poll, works in a
background tab), renders the still with three.js and posts the image back.

    GET  /api/info                    app, version, workspace name, language, references
    GET  /api/rooms                   rooms with their versions
    GET  /api/scene/<room>/<version>  scene JSON        GET /api/plan/<room>/<version>  plan SVG
    GET  /api/version/<room>/<ver>    change stamp (the page reloads when it changes)
    GET  /ref/<n>                     reference image n from flat.yaml `references`
    GET  /api/jobs/next               long poll for a job (render / show)    POST /api/jobs/<id>  result
    POST /api/render                  queue a render and wait for the image (used by the MCP server)
    POST /api/show                    ask the open page to show a room/version
"""

from __future__ import annotations

import importlib
import itertools
import json
import mimetypes
import re
import sys
import threading
import time
import traceback
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable
from urllib.parse import unquote, urlparse

from . import __version__, builders, catalog, parts, plan, scene, shell, validate
from .workspace import NAME, Workspace, WorkspaceError

PKG = Path(__file__).resolve().parent
WEB = PKG / "web"

# Windows can map .js to text/plain via the registry -> module scripts refuse to load.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")

RV = r"([a-z0-9][a-z0-9\-]*)/([a-z0-9][a-z0-9\-]*)"
QUIET = ("/api/version", "/api/rooms", "/api/jobs/next")


class NoViewerPage(RuntimeError):
    """No browser tab with the viewer is connected, so nothing can render."""


class Viewer:
    def __init__(self, get_ws: Callable[[], Workspace | None], host: str = "127.0.0.1", port: int = 8765, dev: bool = False,
                 log_requests: bool = True):
        self.get_ws = get_ws
        self.log_requests = log_requests     # access log on stderr (off inside the MCP server: errors only)
        self.host, self.port, self.dev = host, port, dev
        self.httpd: ThreadingHTTPServer | None = None
        self.thread: threading.Thread | None = None
        self._jobs: deque[dict] = deque()
        self._results: dict[str, dict] = {}
        self._cv = threading.Condition()
        self._ids = itertools.count(1)
        self._polling = 0          # page long-polls currently waiting
        self._last_poll = 0.0
        self._code_mtime = 0.0
        self._boot = f"{time.time():.3f}"
        self._build_lock = threading.Lock()

    # ------------------------------------------------------------------ lifecycle
    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}/"

    def start(self, tries: int = 20) -> str:
        """Bind the first free port from `port` upward and serve in a background thread."""
        if self.httpd:
            return self.url
        ThreadingHTTPServer.allow_reuse_address = False  # on Windows reuse lets two servers share a port
        ThreadingHTTPServer.daemon_threads = True
        last = None
        for p in range(self.port, self.port + tries):
            try:
                self.httpd = ThreadingHTTPServer((self.host, p), _make_handler(self))
                self.port = p
                break
            except OSError as e:
                last = e
        if not self.httpd:
            raise OSError(f"no free port in {self.port}..{self.port + tries - 1}: {last}")
        self.thread = threading.Thread(target=self.httpd.serve_forever, name="furnitrox-viewer", daemon=True)
        self.thread.start()
        return self.url

    def serve_forever(self) -> None:
        self.start(tries=1)
        try:
            self.thread.join()
        except KeyboardInterrupt:
            pass

    def stop(self) -> None:
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None

    # ------------------------------------------------------------------ jobs
    def page_connected(self, within: float = 6.0) -> bool:
        with self._cv:
            return self._polling > 0 or time.time() - self._last_poll < within

    def wait_for_page(self, timeout: float) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            if self.page_connected(1.5):
                return True
            time.sleep(0.25)
        return False

    def submit(self, job: dict, wait: float | None = 60.0) -> dict | None:
        """Queue a job for the page. With wait: block until the page answers (or raise)."""
        with self._cv:
            jid = str(next(self._ids))
            job = {**job, "id": jid, "queued": time.time()}
            self._jobs.append(job)
            self._cv.notify_all()
            if wait is None:
                return None
            end = time.time() + wait
            while jid not in self._results:
                left = end - time.time()
                if left <= 0:
                    picked = job not in self._jobs
                    if not picked:
                        self._jobs.remove(job)
                    raise NoViewerPage("the viewer page took too long to render" if picked else
                                       "no viewer page picked up the job: open the viewer in a browser")
                self._cv.wait(min(left, 1.0))
            return self._results.pop(jid)

    def _next_job(self, timeout: float) -> dict | None:
        with self._cv:
            self._polling += 1
            try:
                end = time.time() + timeout
                while not self._jobs:
                    left = end - time.time()
                    if left <= 0:
                        return None
                    self._cv.wait(left)
                job = self._jobs.popleft()
                job["taken"] = time.time()
                return job
            finally:
                self._polling -= 1
                self._last_poll = time.time()

    def _post_result(self, jid: str, result: dict) -> None:
        with self._cv:
            self._results[jid] = result
            self._cv.notify_all()

    # ------------------------------------------------------------------ data
    def ws(self) -> Workspace:
        ws = self.get_ws()
        if ws is None or not ws.exists():
            raise WorkspaceError("no workspace: create one (furnitrox init <folder>) or open a folder with a flat.yaml")
        return ws

    def reload_code(self) -> None:
        """--dev: pick up edits of the engine (builders, shell, plan ...) without a restart."""
        if not self.dev:
            return
        m = max(f.stat().st_mtime for f in PKG.glob("*.py"))
        with self._build_lock:
            if m > self._code_mtime:
                if self._code_mtime:
                    for mod in (parts, shell, builders, plan, scene, catalog, validate):
                        importlib.reload(mod)
                self._code_mtime = m

    def stamp(self, rid: str, ver: str) -> float:
        m = self.ws().stamp(rid, ver)
        if self.dev:
            m = max([m] + [f.stat().st_mtime for f in PKG.glob("*.py")])
        return m

    def info(self) -> dict:
        ws = self.get_ws()
        boot = self._boot  # changes on a restart, and in --dev when the page's own files change: the page reloads itself
        if self.dev:
            boot += "-" + str(max(f.stat().st_mtime_ns for f in WEB.glob("*.*")))
        base = {"app": "furnitrox", "version": __version__, "boot": boot}
        if ws is None or not ws.exists():
            return {**base, "workspace": None, "lang": "en", "name": "furnitrox", "references": []}
        return {**base, "workspace": str(ws.root), "name": ws.name, "lang": ws.lang, "references": ws.references()}

    def rooms(self) -> list[dict]:
        ws = self.ws()
        out = []
        for rid, r in ws.rooms().items():
            if not NAME.fullmatch(rid) or not isinstance(r, dict):
                continue
            out.append({"id": rid, "name": r.get("name", rid), "code": r.get("code", ""), "area": r.get("area"),
                        "versions": ws.list_versions(rid), "default": ws.default_version(rid)})
        return out


def _make_handler(V: Viewer):
    class Handler(BaseHTTPRequestHandler):
        server_version = "furnitrox"

        def log_message(self, fmt, *args):  # stderr only (stdout belongs to the MCP protocol)
            line = str(args[0]) if args else ""
            code = str(args[1]) if len(args) > 1 else ""
            if (V.log_requests or code[:1] in ("4", "5")) and not any(q in line for q in QUIET) and "favicon" not in line:
                sys.stderr.write("viewer: %s\n" % (fmt % args))

        def _send(self, code: int, body: bytes, ctype: str):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def _json(self, obj, code=200):
            self._send(code, json.dumps(obj).encode("utf-8"), "application/json; charset=utf-8")

        def _file(self, base: Path, rel: str):
            base = base.resolve()
            p = (base / rel).resolve()
            if (base not in p.parents and p != base) or not p.is_file():
                return self._send(404, b"not found", "text/plain")
            ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
            self._send(200, p.read_bytes(), ctype)

        def _body(self) -> dict:
            n = int(self.headers.get("Content-Length", 0) or 0)
            if n > 40_000_000:
                raise WorkspaceError("request too large")
            raw = self.rfile.read(n) if n else b"{}"
            return json.loads(raw or b"{}")

        def do_GET(self):  # noqa: N802
            path = unquote(urlparse(self.path).path)
            try:
                if path == "/":
                    return self._file(WEB, "index.html")
                if path == "/api/info":
                    return self._json(V.info())
                if path == "/api/rooms":
                    return self._json(V.rooms())
                m = re.fullmatch(r"/api/scene/" + RV, path)
                if m:
                    V.reload_code()
                    return self._json(scene.build_scene(V.ws(), *m.groups()))
                m = re.fullmatch(r"/api/plan/" + RV, path)
                if m:
                    V.reload_code()
                    ws = V.ws()
                    svg = plan.build_plan_svg(scene.build_scene(ws, *m.groups()), ws.room_spec(m.group(1)))
                    return self._send(200, svg.encode("utf-8"), "image/svg+xml; charset=utf-8")
                m = re.fullmatch(r"/api/version/" + RV, path)
                if m:
                    return self._json({"v": V.stamp(*m.groups())})
                m = re.fullmatch(r"/ref/(\d+)", path)
                if m:
                    ws = V.ws()
                    refs = ws.references()
                    k = int(m.group(1))
                    if k >= len(refs):
                        return self._send(404, b"not found", "text/plain")
                    return self._file(ws.root, refs[k]["file"])
                if path == "/api/jobs/next":
                    job = V._next_job(25.0)
                    return self._json(job) if job else self._send(204, b"", "text/plain")
                return self._file(WEB, path.lstrip("/"))
            except WorkspaceError as e:
                return self._json({"error": str(e)}, 404)
            except Exception as e:  # noqa: BLE001
                traceback.print_exc(file=sys.stderr)
                return self._json({"error": str(e)}, 500)

        def do_POST(self):  # noqa: N802
            path = unquote(urlparse(self.path).path)
            try:
                body = self._body()
                m = re.fullmatch(r"/api/jobs/(\d+)", path)
                if m:
                    V._post_result(m.group(1), body)
                    return self._json({"ok": True})
                if path == "/api/render":
                    if not V.page_connected():
                        return self._json({"error": "no viewer page is open", "url": V.url}, 503)
                    try:
                        res = V.submit({"type": "render", **{k: body.get(k) for k in ("room", "version", "view", "camera", "light", "width")}},
                                       wait=float(body.get("timeout", 60)))
                    except NoViewerPage as e:
                        return self._json({"error": str(e), "url": V.url}, 504)
                    return self._json(res, 200 if res.get("image") else 422)
                if path == "/api/show":
                    V.submit({"type": "show", "room": body.get("room"), "version": body.get("version")}, wait=None)
                    return self._json({"ok": True, "connected": V.page_connected()})
                return self._json({"error": "not found"}, 404)
            except Exception as e:  # noqa: BLE001
                traceback.print_exc(file=sys.stderr)
                return self._json({"error": str(e)}, 400)

    return Handler
