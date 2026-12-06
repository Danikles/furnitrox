import json
import threading
import urllib.request

import pytest

from furnitrox.viewer import NoViewerPage, Viewer


@pytest.fixture
def viewer(ws):
    v = Viewer(lambda: ws, port=8840, log_requests=False)
    v.start()
    yield v
    v.stop()


def get(v, path, timeout=5):
    with urllib.request.urlopen(v.url + path.lstrip("/"), timeout=timeout) as r:
        return json.loads(r.read())


def post(v, path, body, timeout=10):
    req = urllib.request.Request(v.url + path.lstrip("/"), data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read() or b"{}")


def test_api(viewer, ws):
    info = get(viewer, "/api/info")
    assert info["app"] == "furnitrox" and info["name"] == "Sample flat"
    rooms = {r["id"]: r for r in get(viewer, "/api/rooms")}
    assert rooms["living"]["default"] in ("starter", "open-dining")
    sc = get(viewer, "/api/scene/living/starter")
    assert sc["room"]["id"] == "living" and sc["items"]


def test_render_job_through_a_fake_page(viewer):
    """A thread plays the browser page: long-poll a job, answer with an image."""
    def page():
        job = get(viewer, "/api/jobs/next", timeout=30)
        post(viewer, f"/api/jobs/{job['id']}", {"image": "data:image/jpeg;base64,/9j/AA==", "for": job["room"]})
    t = threading.Thread(target=page, daemon=True)
    t.start()
    res = post(viewer, "/api/render", {"type": "render", "room": "living", "version": "starter",
                                       "camera": {"pos": [1, 1, 1600], "look": [2, 2, 1000]}, "width": 400, "timeout": 20}, timeout=30)
    t.join(5)
    assert res["image"].startswith("data:image/jpeg") and res["for"] == "living"


def test_submit_without_page_times_out(viewer):
    with pytest.raises(NoViewerPage, match="no viewer page"):
        viewer.submit({"type": "render"}, wait=0.5)
    assert not viewer.page_connected(0.1)
