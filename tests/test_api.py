"""The JSON routes, end to end over the in-process server."""
import http.client
import json
import os
import urllib.parse

import pytest

from castlib import net
from castlib.api import MAX_SHOW_ITEMS
from castlib.errors import CastError
from castlib.items import Upstream
from castlib.sources import gopro
from castlib.sources.base import Listing
from castlib.sources.local import item_for_path
from tests.conftest import request, wait_for
from tests.fixtures import make
from tests.test_gopro import FakeGoPro, use_fake_handoffs


def _json(base, method, path, body=None, headers=None):
    host = base.split("://", 1)[1]
    conn = http.client.HTTPConnection(host, timeout=5)
    hdrs = dict(headers or {})
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8") if not isinstance(body, bytes) else body
        hdrs["Content-Type"] = "application/json"
    conn.request(method, path, body=data, headers=hdrs)
    resp = conn.getresponse()
    raw = resp.read()
    conn.close()
    return resp.status, resp.headers, (json.loads(raw) if raw else None)


def test_status_shape(app):
    status, headers, d = _json(app.base_url, "GET", "/api/status")
    assert status == 200
    assert headers["Content-Type"].startswith("application/json")
    assert d["app"] == "cast-tv" and d["version"]
    assert d["tv"] == {"ip": "127.0.0.1", "name": "Fake TV", "state": "ready"}
    assert d["tvs"] == [] and d["cast"] is None and d["show"] is None
    assert d["sources"] == {"gopro": {"state": "disconnected", "detail": {"stored": False}},
                            "onedrive": {"state": "disconnected", "detail": {"stored": False}},
                            "gphotos": {"state": "disconnected", "detail": {"stored": False}},
                            "nextcloud": {"state": "disconnected", "detail": {"stored": False}},
                            "folders": {"state": "disconnected", "detail": {"roots": []}}}
    assert d["session"] == []
    assert isinstance(d["addresses"], list) and d["errors"] == 0 and d["errors_seq"] == 0
    assert d["settings"]["interval"] == 8
    assert "firewall_hint" in d
    assert d["window"] is False and d["host"] is True     # a tab on this machine: the UI offers Quit


def _from_the_lan(monkeypatch):
    from castlib.server import Handler
    monkeypatch.setattr(Handler, "from_loopback", lambda self: False)


def test_window_show_is_loopback_only(app, monkeypatch):
    from castlib import window
    status, _, d = _json(app.base_url, "POST", "/api/window")
    assert status == 200 and d == {"window": False}       # no window in this process
    monkeypatch.setattr(window, "show", lambda: True)
    assert _json(app.base_url, "POST", "/api/window")[2] == {"window": True}
    status, headers, d = _json(app.base_url, "GET", "/api/window")
    assert status == 405 and headers["Allow"] == "POST"
    _from_the_lan(monkeypatch)
    status, _, d = _json(app.base_url, "POST", "/api/window")
    assert status == 403 and d["error"]["code"] == "forbidden_host_only"


def test_instance_identity_is_loopback_only(app, monkeypatch):
    instance = _json(app.base_url, "GET", "/api/status")[2]["instance"]
    assert instance == {"id": app.server.instance_id, "pid": os.getpid(), "parent_pid": os.getppid(),
                        "ui_ready_at": None, "shown_at": None}
    _from_the_lan(monkeypatch)
    assert "instance" not in _json(app.base_url, "GET", "/api/status")[2]


def test_ready_mark_is_loopback_only_and_keeps_the_first_time(app, monkeypatch):
    """s16: the page's Ready mark and the window's shown time reach startup_time.py through the loopback status only."""
    import time
    before = time.time()
    status, headers, d = _json(app.base_url, "GET", "/api/ready")
    assert status == 405 and headers["Allow"] == "POST"
    status, _, d = _json(app.base_url, "POST", "/api/ready")
    assert status == 200 and d == {"ok": True}
    first = _json(app.base_url, "GET", "/api/status")[2]["instance"]["ui_ready_at"]
    assert first is not None and before <= first <= time.time()
    assert _json(app.base_url, "POST", "/api/ready")[2] == {"ok": True}
    assert _json(app.base_url, "GET", "/api/status")[2]["instance"]["ui_ready_at"] == first   # the first mark stays
    app.mark_shown()
    shown = _json(app.base_url, "GET", "/api/status")[2]["instance"]["shown_at"]
    app.mark_shown()
    assert shown is not None and _json(app.base_url, "GET", "/api/status")[2]["instance"]["shown_at"] == shown
    _from_the_lan(monkeypatch)
    status, _, d = _json(app.base_url, "POST", "/api/ready")
    assert status == 403 and d["error"]["code"] == "forbidden_host_only"
    s = _json(app.base_url, "GET", "/api/status")[2]
    assert "instance" not in s and "ui_ready_at" not in s and "shown_at" not in s


def test_conditional_quit_does_not_end_a_replacement_instance(app, monkeypatch):
    quit_calls = []
    monkeypatch.setattr(app, "quit", lambda: quit_calls.append(True))
    status, _, body = _json(app.base_url, "POST", "/api/quit", {"instance": "another-instance"})
    assert status == 409 and body["error"]["code"] == "instance_changed"
    assert quit_calls == []
    assert _json(app.base_url, "POST", "/api/quit", {"instance": app.server.instance_id})[0] == 200
    wait_for(lambda: quit_calls == [True])       # the handler invokes quit after writing the response


def test_host_only_routes_refuse_lan(app, monkeypatch):
    """The phone (any address but loopback, this machine's LAN address included) gets 403 and nothing happens."""
    _from_the_lan(monkeypatch)
    from castlib import shortcut
    monkeypatch.setattr(shortcut, "install", lambda: pytest.fail("the phone wrote the menu entry"))
    monkeypatch.setattr(shortcut, "remove", lambda: pytest.fail("the phone removed the menu entry"))
    for path, body in (("/api/window", {}), ("/api/quit", {}), ("/api/shortcut", {"action": "install"}),
                       ("/api/shortcut", {"action": "remove"}), ("/api/ready", {})):
        status, _, d = _json(app.base_url, "POST", path, body)
        assert status == 403 and d["error"]["code"] == "forbidden_host_only", path
    _, _, s = _json(app.base_url, "GET", "/api/status")
    assert s["host"] is False                             # the phone's UI shows no Quit
    assert not app._closed.is_set() and "Stop" not in app.tv_fake.actions()


def test_loopback_predicate():
    import types
    from castlib.server import Handler
    for addr, ok in (("127.0.0.1", True), ("::1", True), ("::ffff:127.0.0.1", True),
                     ("192.168.1.5", False), ("10.0.0.2", False), ("", False)):
        assert Handler.from_loopback(types.SimpleNamespace(client_address=(addr, 1234))) is ok, addr


def test_shortcut_route_writes_and_removes_the_entry(app, monkeypatch, tmp_path):
    """From this machine the menu entry is written and removed; /api/status carries its state."""
    from castlib import shortcut
    entry = shortcut.MenuEntry(platform="linux", environ={}, home=str(tmp_path), frozen=True,
                               executable="/opt/cast-tv", run=lambda *a, **k: None)
    monkeypatch.setattr(shortcut, "menu_entry", entry)
    assert _json(app.base_url, "GET", "/api/status")[2]["shortcut"] == {
        "installed": False, "current": False, "path": entry.path()}
    status, _, d = _json(app.base_url, "POST", "/api/shortcut", {"action": "install"})
    assert status == 200 and d == {"installed": True, "current": True, "path": entry.path()}
    assert os.path.isfile(entry.path())
    assert _json(app.base_url, "GET", "/api/status")[2]["shortcut"]["installed"] is True
    status, _, d = _json(app.base_url, "POST", "/api/shortcut", {"action": "remove"})
    assert status == 200 and d["installed"] is False and not os.path.exists(entry.path())
    status, _, d = _json(app.base_url, "POST", "/api/shortcut", {"action": "delete"})
    assert status == 400 and d["error"]["code"] == "bad_request"
    status, headers, _ = _json(app.base_url, "GET", "/api/shortcut")
    assert status == 405 and headers["Allow"] == "POST"


def test_status_has_no_shortcut_where_there_is_no_menu(app):
    assert _json(app.base_url, "GET", "/api/status")[2]["shortcut"] is None   # the suite's entry is platform "none"


def test_quit_stops_the_tv_and_ends(app, tmp_path):
    clip = tmp_path / "clip.mp4"
    clip.write_bytes(b"\0" * 100)
    app.tv_fake.video_script = ["PLAYING"]
    cast = app.cast(item_for_path(str(clip)))
    assert cast.sent.wait(5)
    status, _, d = _json(app.base_url, "POST", "/api/quit")
    assert status == 200 and d == {"ok": True}
    wait_for(app._shut_down.is_set)
    assert app._closed.is_set() and app.tv_fake.actions().count("Stop") == 1
    app.quit()                                            # idempotent
    assert app.tv_fake.actions().count("Stop") == 1


def test_settings_interval_bounds(app, tmp_path):
    for bad in (1, 601, "8", True, None, -3):
        status, _, d = _json(app.base_url, "POST", "/api/settings", {"interval": bad})
        assert status == 400, bad
        assert d["error"]["code"] == "bad_interval"
    status, _, d = _json(app.base_url, "POST", "/api/settings", {"interval": 2})
    assert status == 200 and d["settings"]["interval"] == 2
    status, _, d = _json(app.base_url, "POST", "/api/settings", {"interval": 600})
    assert status == 200 and d["settings"]["interval"] == 600
    status, _, d = _json(app.base_url, "GET", "/api/settings")
    assert d["settings"]["interval"] == 600
    with open(os.path.join(str(tmp_path / "config"), "settings.json"), encoding="utf-8") as fh:
        assert json.load(fh)["interval"] == 600


def test_errors_ring_buffer(app):
    for i in range(60):
        app.errors.push(CastError("e%d" % i, "error %d" % i))
    status, _, d = _json(app.base_url, "GET", "/api/errors")
    assert status == 200
    errors = d["errors"]
    assert len(errors) == 50
    assert errors[0]["code"] == "e10" and errors[0]["n"] == 11
    assert errors[-1]["code"] == "e59" and errors[-1]["n"] == 60
    assert all("at" in e for e in errors)
    assert d["seq"] == 60
    _, _, s = _json(app.base_url, "GET", "/api/status")
    assert s["errors"] == 50 and s["errors_seq"] == 60       # the count caps, the sequence does not
    app.errors.push(CastError("e60", "error 60"))
    _, _, s = _json(app.base_url, "GET", "/api/status")
    assert s["errors"] == 50 and s["errors_seq"] == 61       # what the UI watches for new errors


def test_mutations_require_post(app):
    for path in ("/api/stop", "/api/cast", "/api/show", "/api/show/pause", "/api/tv/discover",
                 "/api/tv/select"):
        status, headers, d = _json(app.base_url, "GET", path)
        assert status == 405, path
        assert headers["Allow"] == "POST"
        assert d["error"]["code"] == "method_not_allowed"
    status, headers, _ = _json(app.base_url, "POST", "/api/status", {})
    assert status == 405 and headers["Allow"] == "GET"
    # and the connection is still usable afterwards: framing survived the 405
    status, _, body, conn = request(app.base_url, "GET", "/api/stop")
    assert status == 405
    status, _, _, _ = request(app.base_url, "GET", "/api/status", conn=conn)
    assert status == 200


def test_bad_bodies_are_400(app):
    status, _, d = _json(app.base_url, "POST", "/api/cast", b"{not json")
    assert status == 400 and d["error"]["code"] == "bad_request"
    status, _, d = _json(app.base_url, "POST", "/api/cast", [1, 2])
    assert status == 400
    status, _, d = _json(app.base_url, "POST", "/api/cast", {"source": "local"})
    assert status == 400 and "id" in d["error"]["message"]
    status, _, d = _json(app.base_url, "POST", "/api/show", {"items": []})
    assert status == 400


def test_cast_unknown_source_is_404(app):
    status, _, d = _json(app.base_url, "POST", "/api/cast", {"source": "dropbox", "id": "x"})
    assert status == 404 and d["error"]["code"] == "unknown_source"
    status, _, d = _json(app.base_url, "POST", "/api/cast", {"source": "gopro", "id": "x"})
    assert status == 401 and d["error"]["code"] == "no_token"          # wired; nothing to look it up with
    status, _, d = _json(app.base_url, "POST", "/api/cast", {"source": "gphotos", "id": "x"})
    assert status == 404 and d["error"]["code"] == "unknown_item"      # wired; nothing picked in this process
    status, _, d = _json(app.base_url, "POST", "/api/cast", {"source": "local", "id": "/nope"})
    assert status == 404 and d["error"]["code"] == "unknown_item"
    status, _, d = _json(app.base_url, "GET", "/api/sources/local/list")
    assert status == 404
    status, _, d = _json(app.base_url, "GET", "/api/sources/dropbox/status")
    assert status == 404 and d["error"]["code"] == "unknown_source"
    status, _, d = _json(app.base_url, "POST", "/api/sources/gopro/pick", {})
    assert status == 404 and d["error"]["code"] == "not_found"         # a step only Google Photos offers
    status, _, d = _json(app.base_url, "GET", "/api/sources/gopro/status")
    assert status == 200 and d["state"] == "disconnected"


def test_cast_and_stop_over_api(app, tmp_path):
    clip = tmp_path / "clip.mp4"
    clip.write_bytes(b"\0" * 100)
    item = item_for_path(str(clip))
    app.local.remember(item)
    token = item.source_id
    assert token != str(clip) and "/" not in token and "\\" not in token   # opaque: the path never leaves the process
    app.tv_fake.video_script = ["PLAYING"]
    _, _, s = _json(app.base_url, "GET", "/api/status")
    assert s["session"] == [{"source": "local", "id": token, "name": "clip", "kind": "video",
                             "date": None, "width": None, "height": None, "duration": None,
                             "size": 100, "thumb": None, "warn": None, "variants": None,
                             "mime": "video/mp4"}]
    in_json = json.dumps(str(tmp_path))[1:-1]           # as JSON text shows it (Windows: \\ doubled)
    assert in_json not in json.dumps(s)
    status, _, d = _json(app.base_url, "POST", "/api/cast", {"source": "local", "id": str(clip)})
    assert status == 404 and d["error"]["code"] == "unknown_item"   # paths are not ids
    status, _, d = _json(app.base_url, "POST", "/api/cast", {"source": "local", "id": token})
    assert status == 202 and d["cast"]["state"] in ("preparing", "starting", "playing")
    assert d["cast"]["id"] is None or in_json not in json.dumps(d)

    def playing():
        _, _, s = _json(app.base_url, "GET", "/api/status")
        return s["cast"] and s["cast"]["state"] == "playing"
    wait_for(playing)
    _, _, s = _json(app.base_url, "GET", "/api/status")
    assert s["cast"]["name"] == "clip" and s["cast"]["position"] == "0:00:01"
    status, _, d = _json(app.base_url, "POST", "/api/stop")
    assert status == 200 and d["cast"]["state"] == "stopped"
    assert "Stop" in app.tv_fake.actions()


def test_show_over_api(app, tmp_path):
    ids = []
    for name in ("a.jpg", "b.jpg", "c.jpg"):
        p = tmp_path / name
        p.write_bytes(make.jpeg(64, 48))
        item = item_for_path(str(p))
        app.local.remember(item)
        ids.append(item.source_id)
    status, _, d = _json(app.base_url, "POST", "/api/show",
                         {"items": [{"source": "local", "id": i} for i in ids], "interval": 5})
    assert status == 202
    assert d["show"]["total"] == 3 and d["show"]["interval"] == 5
    wait_for(lambda: app.show_now.current is not None and app.show_now.current.sent.is_set())
    status, _, d = _json(app.base_url, "POST", "/api/show/next")
    assert status == 200
    wait_for(lambda: len(app.tv_fake.uris) == 2)
    status, _, d = _json(app.base_url, "POST", "/api/show/pause")
    assert d["show"]["state"] == "paused"
    status, _, d = _json(app.base_url, "POST", "/api/show/resume")
    assert d["show"]["state"] == "playing"
    status, _, d = _json(app.base_url, "POST", "/api/settings", {"interval": 3})
    assert status == 200 and app.show_now.interval == 3.0       # the running show follows
    status, _, d = _json(app.base_url, "POST", "/api/show/stop")
    assert status == 200
    wait_for(lambda: app.show_now.terminal)
    assert app.show_now.state == "stopped"
    status, _, d = _json(app.base_url, "POST", "/api/show/bogus")
    assert status == 404
    _, _, s = _json(app.base_url, "GET", "/api/status")
    assert s["show"]["state"] == "stopped" and s["show"]["id"] == app.show_now.generation


def test_show_size_is_checked_before_any_resolve(app):
    src = _FakeSource("http://127.0.0.1:1")
    app.sources["fake"] = src
    too_many = [{"source": "fake", "id": str(i)} for i in range(MAX_SHOW_ITEMS + 1)]
    status, _, d = _json(app.base_url, "POST", "/api/show", {"items": too_many})
    assert status == 400 and d["error"]["code"] == "show_too_large"
    assert src.resolved == []                              # not one upstream call


def test_show_controls_without_show_are_400(app):
    status, _, d = _json(app.base_url, "POST", "/api/show/pause")
    assert status == 400 and d["error"]["code"] == "no_show"


class _FakeSource:
    name = "fake"

    def __init__(self, base):
        self.base = base
        self.connected_with = []
        self.resolved = []
        self.thumbed = []

    def status(self):
        return {"state": "connected", "detail": {}}

    def connect(self, params):
        self.connected_with.append(params)
        return self.status()

    def disconnect(self):
        pass

    def list(self, path=None, page=None):
        return Listing()

    def resolve(self, source_id, quality="auto"):
        self.resolved.append(source_id)
        raise CastError("nope", "no")

    def thumb(self, source_id):
        self.thumbed.append(source_id)
        if source_id == "none":
            return None
        return Upstream(self.base + "/" + urllib.parse.quote(source_id, safe=""),
                        headers={"Authorization": "Bearer t"})


def test_thumb_route_proxies_and_404s(app, upstream):
    up = upstream(b"\xff\xd8\xffthumb-bytes", ctype="image/jpeg", statuses={"/gone": 403})
    app.sources["fake"] = _FakeSource(up.base)
    status, headers, body, conn = request(app.base_url, "GET", "/api/sources/fake/thumb/ok")
    assert status == 200
    assert body == b"\xff\xd8\xffthumb-bytes"
    assert headers["Content-Type"] == "image/jpeg"
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["Cache-Control"] == "private, max-age=3600"
    assert up.requests[-1]["headers"].get("Authorization") == "Bearer t"
    # the id is decoded exactly once: an id holding a literal "%25" or "%2F" arrives intact,
    # and one holding a "/" (sent as %2F) arrives as "/"
    status, _, _, conn = request(app.base_url, "GET", "/api/sources/fake/thumb/a%2525b%252Fc", conn=conn)
    assert status == 200 and app.sources["fake"].thumbed[-1] == "a%25b%2Fc"
    status, _, _, conn = request(app.base_url, "GET", "/api/sources/fake/thumb/x%2Fy", conn=conn)
    assert status == 200 and app.sources["fake"].thumbed[-1] == "x/y"
    status, _, body, _ = request(app.base_url, "GET", "/api/sources/fake/thumb/none", conn=conn)
    assert status == 404
    status, _, body, _ = request(app.base_url, "GET", "/api/sources/fake/thumb/gone", conn=conn)
    assert status == 502
    assert json.loads(body)["error"]["code"] == "thumb_refused"
    # the source's other routes are delegated too
    status, _, body, _ = request(app.base_url, "GET", "/api/sources/fake/list", conn=conn)
    assert status == 200 and json.loads(body) == {"items": [], "folders": [], "next": None, "crumbs": []}
    status, _, body, _ = request(app.base_url, "GET", "/api/status", conn=conn)
    assert json.loads(body)["sources"]["fake"] == {"state": "connected", "detail": {}}


def test_thumb_route_falls_back_to_thumb(app, upstream):
    """``thumb_bytes`` first (a frame cast-tv made); when it gives nothing, the source's ``thumb()`` (S-19)."""
    up = upstream(b"\xff\xd8\xffupstream", ctype="image/jpeg")
    made = b"\xff\xd8\xff\xe0made\xff\xd9"

    class Making(_FakeSource):
        def thumb_bytes(self, source_id):
            return {"made": (made, "image/jpeg"), "html": (b"<html>", "image/jpeg")}.get(source_id)
    src = Making(up.base)
    app.sources["fake"] = src
    status, headers, body, conn = request(app.base_url, "GET", "/api/sources/fake/thumb/made")
    assert status == 200 and body == made and headers["Content-Type"] == "image/jpeg" and src.thumbed == []
    status, _, _, conn = request(app.base_url, "GET", "/api/sources/fake/thumb/html", conn=conn)
    assert status == 404 and src.thumbed == []               # made, but not an image: no second try
    status, _, body, conn = request(app.base_url, "GET", "/api/sources/fake/thumb/film", conn=conn)
    assert status == 200 and body == b"\xff\xd8\xffupstream" and src.thumbed == ["film"]
    status, _, _, _ = request(app.base_url, "GET", "/api/sources/fake/thumb/none", conn=conn)
    assert status == 404 and src.thumbed == ["film", "none"]


PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 8
JPEG = b"\xff\xd8\xff\xe0" + b"\0" * 8
WEBP = b"RIFF\x10\0\0\0WEBPVP8 "
GIF = b"GIF89a" + b"\0" * 8


def test_thumb_route_serves_raster_images_only(app, upstream):
    """HTML or SVG proxied under /api would be a same-origin document: the declared type must
    be raster (or absent / octet-stream, as GoPro's CDN labels its JPEGs - Phase 4 probe), the
    bytes must carry a raster signature, and the answer is typed from the signature."""
    refused = (("text/html", b"<script>1</script>"), ("image/svg+xml", b"<svg/>"),
               ("text/html", PNG),                     # a raster body under a document type
               ("image/jpeg", b"<html>not a jpeg"),    # a document under a raster type
               ("image/svg+xml", JPEG),                # SVG is never accepted, whatever the bytes
               (None, b"<svg/>"), ("", b"x"), ("application/octet-stream", b"<html>"))
    for ctype, body in refused:
        up = upstream(body, ctype=ctype)
        app.sources["fake"] = _FakeSource(up.base)
        status, headers, out, _ = request(app.base_url, "GET", "/api/sources/fake/thumb/x")
        assert status == 502, (ctype, body)
        assert json.loads(out)["error"]["code"] == "thumb_not_image", (ctype, body)
        assert headers["Content-Type"].startswith("application/json")
    accepted = (("image/png", PNG, "image/png"), ("image/webp", WEBP, "image/webp"),
                ("image/gif", GIF, "image/gif"), ("IMAGE/JPEG; charset=binary", JPEG, "image/jpeg"),
                ("binary/octet-stream", JPEG, "image/jpeg"), ("application/octet-stream", PNG, "image/png"),
                (None, JPEG, "image/jpeg"), ("", PNG, "image/png"),
                ("image/png", JPEG, "image/jpeg"))         # the bytes win over the label
    for ctype, body, expect in accepted:
        up = upstream(body, ctype=ctype)
        app.sources["fake"] = _FakeSource(up.base)
        status, headers, out, _ = request(app.base_url, "GET", "/api/sources/fake/thumb/x")
        assert status == 200 and out == body, (ctype, expect)
        assert headers["Content-Type"] == expect and headers["X-Content-Type-Options"] == "nosniff"


def test_connect_body_is_one_dict(app):
    src = _FakeSource("http://127.0.0.1:1")
    app.sources["fake"] = src
    status, _, d = _json(app.base_url, "POST", "/api/sources/fake/connect", {"self": 1, "token": "t"})
    assert status == 200 and d == {"state": "connected", "detail": {}}
    assert src.connected_with == [{"self": 1, "token": "t"}]   # "self" is data, not a parameter name


# ---------------------------------------------------------------- GoPro (S-13)
@pytest.fixture
def gopro_fake(monkeypatch):
    """A scripted api.gopro.com and scripted hand-offs behind the ``app`` fixture's real ``GoProSource``."""
    f = FakeGoPro()
    monkeypatch.setattr(net, "fetch", f.fetch)
    monkeypatch.setattr(gopro, "probe_media", f.probe)
    use_fake_handoffs(monkeypatch, f)
    return f


def test_gopro_connect_fresh_starts_the_round(app, gopro_fake):
    """The route needs no change: ``{"fresh": true}`` reaches the source as it is, and the status shows the round."""
    status, _, d = _json(app.base_url, "POST", "/api/sources/gopro/connect", {"fresh": True})
    assert status == 200 and d["step"] == "browser" and d["state"] == "connecting"
    assert d["detail"]["step"] == "browser" and d["detail"]["note"] == gopro.ON_HOST_NOTE
    _, _, s = _json(app.base_url, "GET", "/api/status")
    assert s["sources"]["gopro"]["state"] == "connecting" and s["sources"]["gopro"]["detail"]["step"] == "browser"
    assert len(gopro_fake.handoffs) == 1
    status, _, d = _json(app.base_url, "POST", "/api/sources/gopro/connect", {})
    assert status == 200 and d["step"] == "browser" and len(gopro_fake.handoffs) == 1   # the same round
    gopro_fake.handoffs[0].offer(gopro_fake.good)
    wait_for(lambda: _json(app.base_url, "GET", "/api/sources/gopro")[2]["state"] == "connected")
    _, _, d = _json(app.base_url, "GET", "/api/sources/gopro")
    assert d["detail"]["captured_by"] == "window" and d["detail"]["age"] == "session captured just now"
    status, _, d = _json(app.base_url, "GET", "/api/sources/gopro/list")
    assert status == 200 and d["items"]
    # cancel while nothing runs is a no-op; a closed window leaves a note and no fallback
    status, _, d = _json(app.base_url, "POST", "/api/sources/gopro/connect", {"cancel": True})
    assert status == 200 and d["state"] == "connected"
    status, _, d = _json(app.base_url, "POST", "/api/sources/gopro/disconnect")
    assert status == 200 and d == {"state": "disconnected", "detail": {"stored": False}}
    _json(app.base_url, "POST", "/api/sources/gopro/connect", {"fresh": True})
    gopro_fake.handoffs[-1].close_window()
    wait_for(lambda: "flow_error" in _json(app.base_url, "GET", "/api/sources/gopro")[2]["detail"])
    _, _, d = _json(app.base_url, "GET", "/api/sources/gopro")
    assert d["detail"]["flow_error"]["code"] == "browser_closed" and "fallback" not in d["detail"]
    _, _, e = _json(app.base_url, "GET", "/api/errors")
    assert e["errors"] == []                                  # a closed window is not a Diagnostics card


def test_first_401_lands_one_diagnostics_card(app, gopro_fake):
    """The App hands the source its error ring; the first refusal is one ``token_rejected`` card with the period."""
    status, _, d = _json(app.base_url, "POST", "/api/sources/gopro/connect", {"token": gopro_fake.good})
    assert status == 200 and d["state"] == "connected"
    status, _, d = _json(app.base_url, "GET", "/api/sources/gopro/list")
    assert status == 200
    _, _, e = _json(app.base_url, "GET", "/api/errors")
    assert e["errors"] == []
    gopro_fake.good = "eyJrotated"                            # the session dies
    for _ in range(2):
        status, _, d = _json(app.base_url, "GET", "/api/sources/gopro/list")
        assert status == 401 and d["error"]["code"] == "token_rejected"
        assert d["error"]["hint"].startswith("Token pasted")   # the route's own answer carries it too
    status, _, _ = _json(app.base_url, "GET", "/api/sources/gopro/thumb/vid-heavy")
    assert status == 401                                      # a refused thumb: the same 401, no second card
    _, _, e = _json(app.base_url, "GET", "/api/errors")
    cards = [x for x in e["errors"] if x["code"] == "token_rejected"]
    assert len(cards) == 1 and len(e["errors"]) == 1
    hint = cards[0]["hint"]
    assert hint.startswith("Token pasted 20") and "Worked for at least" in hint and "First refusal" in hint
    assert cards[0]["source"] == "gopro" and cards[0]["message"].startswith("GoPro rejected the token (401)")
    _, _, s = _json(app.base_url, "GET", "/api/status")
    assert s["sources"]["gopro"]["state"] == "expired" and s["errors"] == 1
    assert s["sources"]["gopro"]["detail"]["first_401_at"]
