"""Shared fixtures: an in-process cast-tv server, and a scriptable upstream for the relay."""
from __future__ import annotations

import http.client
import http.server
import socketserver
import threading

import pytest

from castlib.items import MediaItem
from castlib.server import Server


@pytest.fixture
def server():
    """A ``Server`` on 127.0.0.1:0 in a thread; yields ``(server, base_url)``."""
    srv = Server(("127.0.0.1", 0))
    thread = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    try:
        yield srv, "http://127.0.0.1:%d" % srv.port
    finally:
        srv.shutdown()
        srv.server_close()


@pytest.fixture
def local_file(tmp_path):
    """A 500-byte file of distinct bytes and a registered video item for it."""
    def make(server, name="clip.mp4", data=None):
        data = bytes(range(256)) * 2 if data is None else data
        data = data[:500] if len(data) > 500 else data
        path = tmp_path / name
        path.write_bytes(data)
        item = server.registry.add(MediaItem(kind="video", title=name, mime="video/mp4",
                                             source="local", source_id=str(path),
                                             path=str(path), size=len(data)))
        return item, data
    return make


def request(base_url, method, path, headers=None, conn=None):
    """One request, the whole response read; returns ``(status, headers, body, conn)``."""
    if conn is None:
        host = base_url.split("://", 1)[1]
        conn = http.client.HTTPConnection(host, timeout=5)
    conn.request(method, path, headers=headers or {})
    resp = conn.getresponse()
    body = resp.read()
    return resp.status, resp.headers, body, conn


class _StubHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_GET(self):
        self._answer(True)

    def do_HEAD(self):
        self._answer(False)

    def _answer(self, body):
        spec = self.server.spec
        self.server.requests.append({"path": self.path, "headers": dict(self.headers)})
        status = spec["statuses"].get(self.path)
        if status is None:
            status = 200
        data = spec["body"]
        if status >= 400:
            self.send_response(status)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if spec.get("chunked_cut"):             # a chunked answer cut after its first chunk: no closing chunk
            self.send_response(200)
            self.send_header("Content-Type", spec["ctype"] or "video/mp4")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            if body:
                self.wfile.write(b"%x\r\n%s\r\n" % (100, data[:100]))
            self.close_connection = True
            return
        rng = self.headers.get("Range")
        if rng and spec["honour_range"]:
            a, b = rng.replace("bytes=", "").split("-")
            start = int(a)
            end = int(b) if b else len(data) - 1
            chunk = data[start:end + 1]
            self.send_response(206)
            self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, len(data)))
        else:
            chunk = data
            self.send_response(200)
        if spec["ctype"] is not None:          # None: no Content-Type header at all
            self.send_header("Content-Type", spec["ctype"])
        self.send_header("Content-Length", str(len(chunk)))
        self.end_headers()
        if body:
            cut = spec.get("cut")
            self.wfile.write(chunk if cut is None else chunk[:cut])
            if cut is not None:                # broke off: fewer bytes than promised, then the end
                self.close_connection = True


class StubUpstream(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True


@pytest.fixture
def upstream():
    """``upstream(body, honour_range=True, ctype=..., statuses={path: code}, cut=n)`` -> stub server.

    ``cut`` sends only the first ``n`` bytes of an answer, then closes: an upstream that broke off.
    ``chunked_cut=True`` answers chunked and closes after a first chunk of 100 bytes.
    """
    servers = []

    def make(body=b"", honour_range=True, ctype="video/mp4", statuses=None, cut=None, chunked_cut=False):
        srv = StubUpstream(("127.0.0.1", 0), _StubHandler)
        srv.spec = {"body": body, "honour_range": honour_range, "ctype": ctype,
                    "statuses": statuses or {}, "cut": cut, "chunked_cut": chunked_cut}
        srv.requests = []
        srv.base = "http://127.0.0.1:%d" % srv.server_address[1]
        threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05},
                         daemon=True).start()
        servers.append(srv)
        return srv
    yield make
    for srv in servers:
        srv.shutdown()
        srv.server_close()


# ---------------------------------------------------------------- Phase 3
class FakeTV:
    """A scripted renderer behind ``dlna.soap``: records every action, answers transport states.

    Each ``SetAVTransportURI`` starts a fresh script chosen by the item's
    kind: a photo reports ``PLAYING`` for ever (as the Samsung does), a video
    walks ``video_script`` one state per ``GetTransportInfo`` and repeats the
    last one. ``fail`` makes every call raise, as an unplugged TV would.
    ``hooks[action]`` is a callable run once, on the calling thread, after that
    action is recorded and before it answers: the deterministic way to land an
    ``app.stop()`` or a second cast *during* a SOAP round-trip.
    """

    def __init__(self, registry_getter):
        self._registry = registry_getter
        self.video_script = ["TRANSITIONING", "PLAYING", "PLAYING", "STOPPED"]
        self.photo_script = ["PLAYING"]
        self.play_delay = 0.0
        self.faults = {}         # action -> UPnP error code to answer with, e.g. {"Play": "701"}
        self.faults_once = {}    # action -> code answered the first time only; the next call succeeds
        self.hooks = {}          # action -> callable, run once during that action
        self.fail = False
        self.calls = []          # (action, body, t_start, t_end)
        self.uris = []
        self._script = []
        self._index = 0
        self._lock = threading.Lock()

    def soap(self, url, svc, action, body=""):
        import re
        import time
        from xml.sax.saxutils import unescape
        if self.fail:
            raise OSError("unreachable")
        t0 = time.perf_counter()          # fine-grained on Windows too, where monotonic ticks every ~15 ms
        answer = ""
        with self._lock:
            if action == "SetAVTransportURI":
                m = re.search(r"<CurrentURI>(.*?)</CurrentURI>", body)
                uri = unescape(m.group(1)) if m else ""
                self.uris.append(uri)
                item = self._registry().get(uri.rsplit("/", 1)[-1])
                self._script = list(self.photo_script if item is not None and item.kind == "photo"
                                    else self.video_script)
                self._index = 0
            elif action == "GetTransportInfo":
                if self._script:
                    state = self._script[min(self._index, len(self._script) - 1)]
                    self._index += 1
                else:
                    state = "STOPPED"
                answer = "<CurrentTransportState>%s</CurrentTransportState>" % state
            elif action == "GetPositionInfo":
                answer = "<RelTime>0:00:01</RelTime><TrackDuration>0:00:10</TrackDuration>"
        if action == "Play" and self.play_delay:
            time.sleep(self.play_delay)
        with self._lock:
            self.calls.append((action, body, t0, time.perf_counter()))
            hook = self.hooks.pop(action, None)
        if hook is not None:
            hook()
        with self._lock:
            code = self.faults_once.pop(action, None) or self.faults.get(action)
        if code:
            import io
            import urllib.error
            desc = {"701": "Transition not available", "716": "Resource not found"}.get(code, "Fault")
            fault = ("<s:Envelope><s:Body><s:Fault><detail><UPnPError>"
                     "<errorCode>%s</errorCode><errorDescription>%s</errorDescription>"
                     "</UPnPError></detail></s:Fault></s:Body></s:Envelope>" % (code, desc)).encode()
            raise urllib.error.HTTPError(url, 500, "Internal Server Error", {}, io.BytesIO(fault))
        return answer

    def actions(self):
        with self._lock:
            return [c[0] for c in self.calls]

    def times(self, action):
        """``[(t_start, t_end)]`` for every call of ``action``."""
        with self._lock:
            return [(c[2], c[3]) for c in self.calls if c[0] == action]

    def uri_ids(self):
        with self._lock:
            return [u.rsplit("/", 1)[-1] for u in self.uris]


def _no_browser_launch(args, **kwargs):
    raise OSError("the test suite never launches a browser (replace browser.launch or browser.Handoff)")


@pytest.fixture(autouse=True)
def _no_stay_awake(monkeypatch):
    """No test spawns ``systemd-inhibit``, touches the Windows execution state, hooks the console or the session, writes a menu entry, or launches a browser.

    A GoPro round started without a fake ``Handoff`` would otherwise open a
    real Chrome on the developer's desktop (it did once, 2026-09-22); with
    ``launch`` refused it ends in ``browser_failed`` instead. Tests of the
    engine replace ``launch`` themselves.
    """
    from castlib import platform
    from castlib.auth import browser
    monkeypatch.setattr(platform, "default_backend", lambda: platform.NullBackend())
    monkeypatch.setattr(platform, "end_on_console_close", lambda: False)
    monkeypatch.setattr(platform, "end_on_session_end", lambda on_end: None)   # no hidden native window
    monkeypatch.setattr(platform, "leave_terminal_tab", lambda: False)      # never start a second cast-tv
    monkeypatch.setattr(platform, "show_console", lambda: False)            # the runner's console stays as it is
    monkeypatch.setattr(platform, "report_startup_error", lambda message: False)   # a message box would block
    monkeypatch.setattr(platform, "firewall_policy", platform.FirewallPolicy(platform="none"))
    from castlib import shortcut
    monkeypatch.setattr(shortcut, "menu_entry", shortcut.MenuEntry(platform="none"))   # no Start menu or ~/.local
    monkeypatch.setattr(browser, "launch", _no_browser_launch)


@pytest.fixture(autouse=True)
def _keep_sigint():
    """A test whose cast-tv window closed leaves Ctrl+C ignored, as the real exit does; pytest gets it back."""
    import signal
    before = signal.getsignal(signal.SIGINT)
    yield
    signal.signal(signal.SIGINT, before)


@pytest.fixture
def fast_supervisor(monkeypatch):
    """Poll and budget constants scaled so a whole cast lifecycle takes well under a second."""
    from castlib import supervisor
    monkeypatch.setattr(supervisor, "POLL_INTERVAL", 0.02)
    monkeypatch.setattr(supervisor, "BUDGET_TRANSITIONING", 0.6)
    monkeypatch.setattr(supervisor, "BUDGET_OTHER", 0.3)
    monkeypatch.setattr(supervisor, "TICK", 0.02)
    monkeypatch.setattr(supervisor, "PLAY_701_GRACE", 0.1)
    monkeypatch.setattr(supervisor, "PLAY_701_STEP", 0.02)
    monkeypatch.setattr(supervisor, "check_codecs", lambda path: ([], None))


@pytest.fixture
def app(server, monkeypatch, tmp_path, fast_supervisor):
    """An ``App`` on the in-process server, talking to a ``FakeTV``; yields the app (``app.tv_fake`` is the TV)."""
    from castlib import config, dlna
    from castlib.app import App
    monkeypatch.setattr(config, "_CONFIG", str(tmp_path / "config"))
    monkeypatch.setattr(config, "_CACHE", str(tmp_path / "cache"))
    monkeypatch.setattr(config, "VIDEO_BASE", str(tmp_path))   # the startup sweep never sees the real /var/tmp
    monkeypatch.delenv("GOPRO_TOKEN", raising=False)      # the developer's own token never leaks in
    monkeypatch.delenv("ONEDRIVE_CLIENT_ID", raising=False)
    srv, base = server
    a = App(srv)
    use_frames(a, which=lambda name: None)                # no test runs the developer's own ffmpeg by accident
    tv = FakeTV(lambda: srv.registry)
    monkeypatch.setattr(dlna, "soap", tv.soap)
    a.use_tv("127.0.0.1", "http://127.0.0.1:1/avt", "Fake TV")
    a.tv_fake = tv
    a.base_url = base
    try:
        yield a
    finally:
        a.close()


def _no_ffmpeg(cmd, **kwargs):
    raise AssertionError("this test runs no ffmpeg: %r" % (cmd,))


def use_frames(app, which=lambda name: "/usr/bin/ffmpeg", run=_no_ffmpeg, **kwargs):
    """Give ``app`` a frame maker with a stand-in ``which`` and ``run``; returns it."""
    from castlib import config, frames
    maker = frames.FrameMaker(config.cache_dir(), app.errors.push, which=which, run=run, **kwargs)
    app.frames = maker
    for name in ("nextcloud", "folders"):
        app.sources[name].frames = maker
    return maker


def wait_for(predicate, timeout=5.0, step=0.01):
    """Poll ``predicate`` until true; fail loudly otherwise."""
    import time
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(step)
    raise AssertionError("condition not met within %.1fs" % timeout)


def finish_or_dump(proc, timeout):
    """The child's remaining output once it exits; on a timeout, fail with every thread's stack.

    The child must run with ``PYTHONFAULTHANDLER=1``: SIGABRT then makes it print
    where each thread waits before it dies, so a hang names its frame instead of
    ending in a bare ``TimeoutExpired``. POSIX only, like the tests that use it.
    """
    import signal
    import subprocess
    try:
        out, _ = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.send_signal(signal.SIGABRT)
        out, _ = proc.communicate(timeout=10)        # keeps what the first call had read
        if isinstance(out, bytes):
            out = out.decode(errors="replace")
        pytest.fail("the child did not exit within %gs; its output and threads:\n%s" % (timeout, out),
                    pytrace=False)
    return out.decode(errors="replace") if isinstance(out, bytes) else out
