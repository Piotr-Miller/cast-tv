"""The static UI: six files, exact match, nothing else."""
from tests.conftest import request


def test_static_exact_match_only(server):
    srv, base = server
    status, headers, body, conn = request(base, "GET", "/ui/")
    assert status == 200
    assert headers["Content-Type"].startswith("text/html")
    assert headers["Content-Length"] == str(len(body))
    assert b"cast-tv" in body and b"x-data" in body
    for path, ctype in (("/ui/app.js", "application/javascript"),
                        ("/ui/style.css", "text/css"),
                        ("/ui/alpine.min.js", "application/javascript"),
                        ("/ui/qrcode.js", "application/javascript"),
                        ("/ui/icon.png", "image/png")):
        status, headers, body, _ = request(base, "GET", path, conn=conn)
        assert status == 200, path
        assert headers["Content-Type"].startswith(ctype)
        assert headers["Content-Length"] == str(len(body)) and body
    for path in ("/ui/index.html", "/ui/../castlib/server.py", "/ui/app.js/", "/ui/x", "/ui/qrcode.mjs",
                 "/ui/%2e%2e/pyproject.toml", "/ui/APP.JS",
                 "/ui/cast-tv.ico"):
        status, headers, body, _ = request(base, "GET", path, conn=conn)
        assert status == 404, path
        assert headers["Content-Type"].startswith("application/json")
    status, headers, _, _ = request(base, "GET", "/ui", conn=conn)
    assert status == 302 and headers["Location"] == "/ui/"
    s1, h1, b1, _ = request(base, "HEAD", "/ui/", conn=conn)
    assert s1 == 200 and b1 == b"" and h1["Content-Length"] == str(len(open_ui_bytes()))
    status, _, _, _ = request(base, "POST", "/ui/", conn=conn)
    assert status == 404


def test_root_redirects(server):
    srv, base = server
    status, headers, _, _ = request(base, "GET", "/")
    assert status == 302 and headers["Location"] == "/ui/"


def test_ui_needs_a_local_host_header(server):
    srv, base = server
    status, _, _, _ = request(base, "GET", "/ui/", {"Host": "evil.example"})
    assert status == 403


def test_ui_is_self_contained():
    """The LAN UI loads nothing from the internet: no fonts, no preconnect, no CDN."""
    from castlib.server import UI_DIR
    import os
    for name in ("index.html", "style.css", "app.js"):
        with open(os.path.join(UI_DIR, name), encoding="utf-8") as fh:
            text = fh.read()
        assert "https://" not in text and "http://" not in text, name
        assert "preconnect" not in text, name


def test_ui_has_the_gopro_gate_and_list():
    """Phase 4: the paste gate, the expired banner over the list and the variant chooser are in the markup."""
    from castlib.server import UI_DIR
    import os
    with open(os.path.join(UI_DIR, "index.html"), encoding="utf-8") as fh:
        html = fh.read()
    assert 'saveToken(tab)' in html and 'x-model="tokenInput"' in html
    assert 'class="banner warn expired"' in html and 'listVisible(tab)' in html
    assert 'class="chooser"' in html and "castNow(it, v.quality)" in html
    assert 'loadList(tab, true)' in html
    with open(os.path.join(UI_DIR, "app.js"), encoding="utf-8") as fh:
        js = fh.read()
    assert "'/api/sources/' + name + '/list'" in js and "x-html" not in html and "innerHTML" not in js


def test_ui_offers_a_share_link_before_any_sign_in():
    """The link field sits on the Google Photos gate too; a link lists without a sign-in."""
    from castlib.server import UI_DIR
    import os
    with open(os.path.join(UI_DIR, "index.html"), encoding="utf-8") as fh:
        html = fh.read()
    gate = html[html.index('<section class="gate">'):html.index('<template x-if="listVisible(tab)">')]
    assert 'addLink()' in gate and 'x-model="linkInput"' in gate and 'linkNote' in gate
    assert '<template x-if="!connected(tab)">' in html and 'connected(tab) && !pickWaiting()' in html
    with open(os.path.join(UI_DIR, "app.js"), encoding="utf-8") as fh:
        js = fh.read()
    assert "s.detail.picks > 0" in js and "this.linkNote = String" in js


def _ui_text(name):
    from castlib.server import UI_DIR
    import os
    with open(os.path.join(UI_DIR, name), encoding="utf-8") as fh:
        return fh.read()


def test_gopro_gate_offers_the_window_first():
    """S-13: the GoPro gate is the window step; the paste form sits only inside a fallback block; the banner offers the window again."""
    import re
    html, js = _ui_text("index.html"), _ui_text("app.js")
    assert '<template x-if="gate(tab).window">' in html and "connectStep(tab) === 'browser'" in html
    assert 'openWindow(tab)' in html and "connect(name, { fresh: true })" in js
    forms = [m.start() for m in re.finditer(r"saveToken\(tab\)", html)]
    assert len(forms) == 2                                   # the gate's copy and the banner's copy
    for pos in forms:                                        # each under the nearest x-if, which is the fallback rule
        opener = html.rfind('<template x-if="', 0, pos)
        tag = html[opener:html.index(">", opener)]
        assert "fallback(tab)" in tag, tag
    start = html.index('class="banner warn expired"')
    banner = html[start:html.index("<h2>", start)]
    assert "gate(tab).again" in banner and "openWindow(tab)" in banner and "fallback(tab)" in banner
    assert "again: 'Open gopro.com again'" in js and "cta: 'Open gopro.com'" in js and "window: true" in js
    assert "paste: true" not in js and "steps: [" not in js and "gate(tab).paste" not in html


def test_gopro_gate_texts():
    """S-13: the decided wording; the phone line comes from the server's note; no "GoPro sign-in", no hours."""
    from castlib.sources.gopro import ON_HOST_NOTE
    html, js = _ui_text("index.html"), _ui_text("app.js")
    assert ("body: 'A gopro.com window opens on the computer running cast-tv. Sign in in that window. "
            "cast-tv then uses that browser session to access your GoPro media and closes the window.'") in js
    assert "expired: 'cast-tv couldn’t access your GoPro media with this session.'" in js
    assert "expiredBody: 'Open gopro.com again to reconnect.'" in js
    assert "A gopro.com window is open on the computer running cast-tv. Sign in in that window; this page continues by itself." in html
    block = html[html.index("connectStep(tab) === 'browser'"):html.index('<template x-if="!connecting(tab)">')]
    assert "source(tab).detail.note" in block and "cancelConnect(tab)" in block and "expires_in" in block
    assert ON_HOST_NOTE == ("The gopro.com window opens on the computer running cast-tv, not on the device "
                            "showing this page.")
    assert "'gopro.com window open…'" in js and "'reconnect needed'" in js
    for text in (js, html):
        assert "GoPro sign-in" not in text and "lasts a few hours" not in text


def test_gopro_steps_are_not_duplicated_in_the_ui():
    """S-13: the devtools steps have one source (gopro.TOKEN_STEPS); the UI lists them from detail.fallback."""
    html, js = _ui_text("index.html"), _ui_text("app.js")
    assert "F12" not in js and "F12" not in html and "gp_access_token" not in js
    assert "fallback(tab).steps" in html and "fallbackText(tab)" in html


def drive_ui(steps, scripts=(), *, manual_render=False):
    """Run the page's component in node against scripted answers (tests/ui_driver.js); skipped without node.

    ``scripts`` are other files under /ui/ the page loads before app.js, such as qrcode.js."""
    import json
    import os
    import shutil
    import subprocess
    import pytest
    from castlib.server import UI_DIR
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    driver = os.path.join(os.path.dirname(__file__), "ui_driver.js")
    done = subprocess.run([node, driver, os.path.join(UI_DIR, "app.js")] + [os.path.join(UI_DIR, s) for s in scripts],
                          input=json.dumps({"steps": steps, "manualRender": manual_render}),
                          capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def _status(gopro):
    return {"tv": None, "tvs": [], "interfaces": [], "cast": None, "show": None, "sources": {"gopro": gopro},
            "session": [], "errors": 0, "settings": {"interval": 8}}


def test_gopro_expired_list_survives_a_failed_reconnect():
    """S-13 review F1: a round from the expired banner that ends without a session keeps the last list
    under the banner; the list is fetched again only once the source is connected again."""
    connected = {"state": "connected", "detail": {"stored": True, "age": "session captured just now"}}
    expired = {"state": "expired", "detail": {"stored": True, "age": "session captured 9 h ago",
                                              "error": {"code": "token_rejected", "message": "GoPro rejected the token (401)"}}}
    connecting = {"state": "connecting", "detail": {"stored": True, "step": "browser", "expires_in": 299, "note": "n"}}
    out = drive_ui([
        {"answer": {"path": "/api/sources/gopro/list", "body": {"items": [{"source": "gopro", "id": "a", "name": "A.MP4", "kind": "video"}]}}},
        {"status": _status(connected)}, {"call": "refresh"},
        {"read": "listVisible", "args": ["gopro"]},                       # the list is on screen
        {"status": _status(expired)}, {"call": "refresh"},
        {"read": "listVisible", "args": ["gopro"]},                       # expired: the banner sits over that list
        {"answer": {"path": "/api/sources/gopro/connect", "body": dict(connecting, step="browser")}},
        {"status": _status(connecting)},
        {"call": "openWindow", "args": ["gopro"]},                        # "Open gopro.com again"
        {"read": "listVisible", "args": ["gopro"]},                       # the gate shows the waiting block
        {"status": _status(expired)}, {"call": "refresh"},                # the window was closed, cancelled or timed out
        {"read": "listVisible", "args": ["gopro"]},                       # the banner over the last list again
        {"read": "items", "args": ["gopro"]},
        {"status": _status(connected)}, {"call": "refresh"},              # a session was captured
        {"read": "listVisible", "args": ["gopro"]},
    ])
    on_screen, over_list, gate, kept, items, again = out["reads"]
    assert on_screen is True and over_list is True and gate is False
    assert kept is True, "a failed reconnect must not drop the list the banner sits over"
    assert [it["id"] for it in items] == ["a"]
    assert again is True
    assert "POST /api/sources/gopro/connect" in out["requests"]
    assert out["requests"].count("GET /api/sources/gopro/list") == 2      # once connected, once reconnected


def test_gphotos_links_stay_usable_after_the_consent_expires():
    """A share link needs no consent: with the Google consent expired, the field is still offered (on
    the gate and under the list) and the pasted links still list, under the expired banner."""
    html = _ui_text("index.html")
    forms = [line for line in html.splitlines() if 'class="paste linkpaste"' in line]
    assert len(forms) == 2
    for form in forms:
        assert "expired" not in form, form
    expired = {"state": "expired", "detail": {"stored": True, "picks": 1, "picks_seq": 1,
                                              "error": {"code": "refresh_rejected", "message": "Connect again."}}}
    status = dict(_status({"state": "disconnected", "detail": {"stored": False}}))
    status["sources"] = {"gphotos": expired}
    out = drive_ui([
        {"answer": {"path": "/api/sources/gphotos/list", "body": {"items": [
            {"source": "gphotos", "id": "link-1", "name": "QT9rQWxXYDDfSpKD8", "kind": "photo"}]}}},
        {"status": status},
        {"call": "refresh"}, {"call": "ensureList", "args": ["gphotos"]},   # what opening the tab runs
        {"read": "listVisible", "args": ["gphotos"]},
        {"read": "items", "args": ["gphotos"]},
    ])
    visible, items = out["reads"]
    assert "GET /api/sources/gphotos/list" in out["requests"]
    assert visible is True and [it["id"] for it in items] == ["link-1"]


def _host_status(host, window):
    return dict(_status({"state": "disconnected", "detail": {"stored": False}}), host=host, window=window)


def test_quit_control_only_in_a_host_tab():
    """Quit shows in a browser tab on the computer running cast-tv; not in the window, not on the phone."""
    html = _ui_text("index.html")
    assert 'x-show="canQuit()"' in html and 'quitApp()' in html and 'x-text="quitNote"' in html
    assert 'x-show="offline && !ended"' in html
    out = drive_ui([
        {"status": _host_status(True, False)}, {"call": "refresh"}, {"read": "canQuit"},
        {"status": _host_status(True, True)}, {"call": "refresh"}, {"read": "canQuit"},
        {"status": _host_status(False, False)}, {"call": "refresh"}, {"read": "canQuit"},
    ])
    assert out["reads"] == [True, False, False]


def test_quit_keeps_its_message_across_polls():
    """Quit's answer is its own state (lessons.md): no poll overwrites it, and none is sent once it ended."""
    out = drive_ui([
        {"status": _host_status(True, False)}, {"call": "refresh"},
        {"answer": {"path": "/api/quit", "body": {"error": {"code": "internal", "message": "cast-tv hit an internal error: x"}}}},
        {"call": "quitApp"}, {"call": "refresh"},
        {"read": "quitNote"}, {"read": "ended"}, {"read": "canQuit"},
        {"answer": {"path": "/api/quit", "body": {"ok": True}}},
        {"call": "quitApp"},
        {"read": "quitNote"}, {"read": "ended"}, {"read": "canQuit"},
        {"call": "refresh"}, {"call": "refresh"},
        {"read": "quitNote"}, {"read": "offline"},
    ])
    failed, failed_ended, still_offered, note, ended, offered, kept, offline = out["reads"]
    assert failed == "cast-tv hit an internal error: x" and failed_ended is False and still_offered is True
    assert note == "cast-tv has ended; you can close this tab." and ended is True and offered is False
    assert kept == note and offline is False
    assert out["requests"].count("POST /api/quit") == 2
    assert out["requests"][-1] == "POST /api/quit"         # nothing polled after it ended


def open_ui_bytes():
    from castlib.server import UI_DIR
    import os
    with open(os.path.join(UI_DIR, "index.html"), "rb") as fh:
        return fh.read()


ADDRESSES = ["http://localhost:8895/ui/", "http://192.168.50.198:8895/ui/", "http://172.21.80.1:8895/ui/"]


def _phone_status(host=True, addresses=ADDRESSES, blocked=None, advice=""):
    return dict(_host_status(host, True), addresses=list(addresses), firewall_blocked=blocked,
                firewall_advice=advice)


def test_phone_panel_lists_lan_addresses():
    """S-12 Phase 3: every LAN address in the server's order, the default route first; localhost dropped."""
    html = _ui_text("index.html")
    assert html.index('src="/ui/qrcode.js"') < html.index('src="/ui/app.js"')
    panel = html[html.index('<section class="phone-panel"'):html.index("</section>", html.index('<section class="phone-panel"'))]
    assert "Open on your phone" in panel and 'x-for="a in phoneAddresses()"' in panel
    assert "copy(a, 'address')" in panel and "toggleQr(a)" in panel and "qrSvg(a).d" in panel
    # row 3.9: the HTML parser lowercases ":viewBox", and an SVG without its viewBox drew a 37 px code
    assert ":view-box.camel=" in panel and "viewBox" not in panel
    out = drive_ui([
        {"status": _phone_status(addresses=ADDRESSES + ["http://127.0.0.1:8895/ui/"])}, {"call": "refresh"},
        {"read": "phoneAddresses"},
    ])
    assert out["reads"] == [ADDRESSES[1:]]


def test_phone_panel_qr_codes():
    """Each address gets its own QR code, from the vendored qrcode.js, toggled one at a time."""
    out = drive_ui([
        {"status": _phone_status()}, {"call": "refresh"},
        {"call": "toggleQr", "args": [ADDRESSES[1]]}, {"read": "qrOpen"},
        {"read": "qrSvg", "args": [ADDRESSES[1]]}, {"read": "qrSvg", "args": [ADDRESSES[2]]},
        {"call": "toggleQr", "args": [ADDRESSES[2]]}, {"read": "qrOpen"},
        {"call": "toggleQr", "args": [ADDRESSES[2]]}, {"read": "qrOpen"},
    ], scripts=["qrcode.js"])
    open1, wifi, other, open2, closed = out["reads"]
    assert (open1, open2, closed) == (ADDRESSES[1], ADDRESSES[2], "")
    for qr in (wifi, other):
        modules = qr["size"] - 8                          # a 4-cell quiet zone on each side
        assert modules >= 21 and (modules - 17) % 4 == 0   # a QR version's side: 17 + 4 * version
        assert qr["d"].startswith("M4 4h1v1h-1z")           # the top-left finder pattern starts at the quiet zone
    assert wifi["d"] != other["d"]
    plain = drive_ui([{"status": _phone_status()}, {"call": "refresh"}, {"read": "qrSvg", "args": [ADDRESSES[1]]}])
    assert plain["reads"] == [None]                       # no qrcode.js: no code, no error


def test_phone_panel_only_on_localhost():
    """The phone's page (not on this machine's loopback) shows no phone panel."""
    out = drive_ui([
        {"status": _phone_status(host=True)}, {"call": "refresh"}, {"read": "phoneVisible"},
        {"status": _phone_status(host=False)}, {"call": "refresh"}, {"read": "phoneVisible"},
    ])
    assert out["reads"] == [True, False]


def test_phone_panel_offline():
    """With no LAN address the panel says so, instead of an empty list."""
    html = _ui_text("index.html")
    assert "This computer has no network address. Connect it to Wi-Fi or Ethernet." in html
    assert '<template x-if="!phoneAddresses().length">' in html
    out = drive_ui([{"status": _phone_status(addresses=ADDRESSES[:1])}, {"call": "refresh"},
                    {"read": "phoneAddresses"}, {"read": "phoneVisible"}])
    assert out["reads"] == [[], True]


def test_firewall_banner_follows_status():
    """The block-all policy banner shows the server's advice while firewall_blocked is set, and goes with it."""
    html = _ui_text("index.html")
    assert 'x-show="firewallBlocked()"' in html and 'x-text="status.firewall_advice"' in html
    advice = "This computer's firewall policy blocks every incoming connection"
    out = drive_ui([
        {"status": _phone_status(blocked=None)}, {"call": "refresh"}, {"read": "firewallBlocked"},
        {"status": _phone_status(blocked="Block all", advice=advice)}, {"call": "refresh"},
        {"read": "firewallBlocked"},
        {"status": _phone_status(blocked=None)}, {"call": "refresh"}, {"read": "firewallBlocked"},
    ])
    assert out["reads"] == [False, True, False]


def test_diagnostics_entry_offers_its_command_to_copy():
    """An error with a command shows it in its own box with a Copy command button (owner decision 2026-12-20)."""
    html = _ui_text("index.html")
    block = html[html.index('<template x-if="e.command">'):]
    block = block[:block.index("</template>")]
    assert 'class="cmd" x-text="e.command"' in block and '@click="copy(e.command)">Copy command<' in block
    out = drive_ui([{"call": "copy", "args": ["winget install Gyan.FFmpeg"]}, {"read": "toast"}])
    assert out["reads"] == ["Copied."]
    assert out["copied"] == ["copy: winget install Gyan.FFmpeg"]


def test_copy_works_without_the_clipboard_permission():
    """Row 3.9: in the cast-tv window navigator.clipboard never settles; execCommand copies inside the click."""
    out = drive_ui([
        {"status": _phone_status()}, {"call": "refresh"},
        {"call": "copy", "args": [ADDRESSES[1], "address"]}, {"read": "toast"},
    ])
    assert out["reads"] == ["Copied."]                      # no navigator in node: had it been asked, this fails
    refused = drive_ui([{"copy": False}, {"call": "copy", "args": [ADDRESSES[1], "address"]}])
    assert refused["copied"] == ["prompt: Copy this address: " + ADDRESSES[1]]


LNK = r"C:\Users\u\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\cast-tv.lnk"
DESKTOP = "/home/u/.local/share/applications/cast-tv.desktop"


def _menu_status(shortcut, host=True):
    return dict(_host_status(host, True), shortcut=shortcut)


def test_menu_control_labels_follow_the_entry():
    """One button, on the host only: Add, Update when the entry starts another file, Remove when it is current."""
    html = _ui_text("index.html")
    assert 'x-show="menuVisible()"' in html and 'menuAction()' in html and 'x-text="menuNote"' in html
    out = drive_ui([
        {"status": _menu_status({"installed": False, "current": False, "path": LNK})}, {"call": "refresh"},
        {"read": "menuVisible"}, {"read": "menuLabel"},
        {"status": _menu_status({"installed": False, "current": False, "path": DESKTOP})}, {"call": "refresh"},
        {"read": "menuLabel"},
        {"status": _menu_status({"installed": True, "current": False, "path": DESKTOP})}, {"call": "refresh"},
        {"read": "menuLabel"},
        {"status": _menu_status({"installed": True, "current": True, "path": DESKTOP})}, {"call": "refresh"},
        {"read": "menuLabel"},
        {"status": _menu_status(None)}, {"call": "refresh"}, {"read": "menuVisible"},
        {"status": _menu_status({"installed": False, "current": False, "path": DESKTOP}, host=False)},
        {"call": "refresh"}, {"read": "menuVisible"},
    ])
    assert out["reads"] == [True, "Add to Start menu", "Add to menu",
                            "Update menu entry (points to another file)", "Remove from menu", False, False]


def test_menu_action_keeps_its_message_across_polls():
    """The button's answer is its own state (lessons.md); Update installs, a current entry is removed."""
    stale = {"installed": True, "current": False, "path": DESKTOP}
    out = drive_ui([
        {"status": _menu_status(stale)}, {"call": "refresh"},
        {"answer": {"path": "/api/shortcut", "body": {"error": {"code": "menu_failed",
                                                                 "message": "The menu entry could not be written: denied"}}}},
        {"call": "menuAction"}, {"call": "refresh"}, {"read": "menuNote"},
        {"answer": {"path": "/api/shortcut", "body": {"installed": True, "current": True, "path": DESKTOP}}},
        {"call": "menuAction"}, {"read": "menuLabel"}, {"call": "refresh"}, {"read": "menuNote"},
    ])
    failed, label, note = out["reads"]
    assert failed == "The menu entry could not be written: denied"
    assert label == "Remove from menu"                       # the answer counts before the next poll
    assert note == "Added: find cast-tv in the applications menu."
    assert out["requests"].count("POST /api/shortcut") == 2


# ------------------------------------------------------------- the Ready mark (s16-faster-start)

def _ready_status(**extra):
    s = {"tv": None, "tvs": [], "interfaces": [], "cast": None, "show": None, "sources": {}, "session": [],
         "errors": 0, "errors_seq": 0, "settings": {"interval": 8}, "host": True}
    s.update(extra)
    return s


def _ready_posts(out):
    return out["requests"].count("POST /api/ready")


def test_page_runs_init_once():
    """Alpine calls a component's init() by itself; an x-init on the same element would start it twice."""
    html = _ui_text("index.html")
    assert '<body x-data="castTv()" x-cloak>' in html and 'x-init="init()"' not in html


def test_ready_mark_follows_the_first_rendered_status_once():
    out = drive_ui([{"status": _ready_status()}, {"call": "init"}, {"wait": True},
                    {"call": "refresh"}, {"call": "refresh"}, {"wait": True}])
    assert _ready_posts(out) == 1
    first_status = out["requests"].index("GET /api/status")
    assert out["requests"].index("POST /api/ready") > first_status


def test_ready_mark_waits_for_the_render_tick_and_two_distinct_frames():
    out = drive_ui([{"status": _ready_status()}, {"call": "init"}, {"requests": True},
                    {"frame": True}, {"requests": True},  # a frame before the render tick cannot mark
                    {"tick": True}, {"requests": True},
                    {"frame": True}, {"requests": True},
                    {"frame": True}, {"requests": True}], manual_render=True)
    assert [_ready_posts({"requests": r}) for r in out["reads"]] == [0, 0, 0, 0, 1]


def test_ready_mark_waits_for_a_delayed_first_status_and_ignores_a_second_init():
    """Review F1: a second init() while the first status is still on its way finds _refreshing set and
    returns at once; that must not mark Ready on the default status."""
    out = drive_ui([{"status": _ready_status()}, {"hold": "/api/status"},
                    {"start": "init"}, {"start": "init"}, {"wait": True},
                    {"read": "_readyMarked"},
                    {"release": "/api/status"}, {"wait": True},
                    {"read": "_readyMarked"}])
    before, after = out["reads"]
    assert before is False and after is True
    assert _ready_posts(out) == 1


def test_ready_mark_skips_a_failed_status_and_marks_after_a_later_success():
    out = drive_ui([{"status": _ready_status()}, {"fail": "/api/status"}, {"call": "refresh"}, {"wait": True},
                    {"read": "offline"},
                    {"fail": "/api/status", "value": False}, {"call": "refresh"}, {"wait": True}])
    assert out["reads"] == [True]
    assert _ready_posts(out) == 1
    assert out["requests"].index("POST /api/ready") > out["requests"].index("GET /api/status", 1)


def test_ready_mark_does_not_wait_for_the_errors_fetch():
    """The status says there are errors, so refresh() awaits /api/errors next; Ready goes out meanwhile."""
    out = drive_ui([{"status": _ready_status(errors=1, errors_seq=1)}, {"hold": "/api/errors"},
                    {"start": "refresh"}, {"wait": True},
                    {"read": "_readyMarked"}])
    assert out["reads"] == [True]
    assert "GET /api/errors" in out["requests"] and _ready_posts(out) == 1


def test_ready_controls_work_during_initial_errors_fetch():
    sources = {"gopro": {"state": "disconnected", "detail": {"stored": True}},
               "onedrive": {"state": "connected", "detail": {}}}
    out = drive_ui([{"status": _ready_status(sources=sources, errors_seq=1)},
                    {"answer": {"path": "/api/sources/gopro/connect", "body": {}}},
                    {"answer": {"path": "/api/sources/onedrive/list", "body": {"items": [{"id": "one"}]}}},
                    {"hold": "/api/errors"}, {"start": "init"}, {"wait": True},
                    {"requests": True}, {"set": {"tab": "onedrive"}}, {"wait": True},
                    {"read": "items", "args": ["onedrive"]}])
    before_click, items = out["reads"]
    assert "POST /api/ready" in before_click and "GET /api/errors" in before_click
    assert before_click.count("POST /api/sources/gopro/connect") == 1
    assert items == [{"id": "one"}]


def test_failed_initial_status_retries_initial_source_setup_once():
    sources = {"gopro": {"state": "disconnected", "detail": {"stored": True}}}
    out = drive_ui([{"status": _ready_status(sources=sources)}, {"fail": "/api/status"},
                    {"call": "init"}, {"wait": True}, {"requests": True},
                    {"fail": "/api/status", "value": False},
                    {"answer": {"path": "/api/sources/gopro/connect", "body": {}}},
                    {"call": "refresh"}, {"call": "refresh"}, {"wait": True}])
    assert "POST /api/ready" not in out["reads"][0]
    assert out["requests"].count("POST /api/sources/gopro/connect") == 1
    assert _ready_posts(out) == 1


def test_held_status_keeps_the_answer_from_request_time():
    out = drive_ui([{"status": _ready_status()}, {"hold": "/api/status"},
                    {"start": "refresh"}, {"status": _ready_status(host=False)},
                    {"release": "/api/status"}, {"wait": True}, {"read": "status"}])
    assert out["reads"][0]["host"] is True
    assert _ready_posts(out) == 1


def test_driver_reports_a_started_async_failure_before_exiting(tmp_path, monkeypatch):
    import pytest
    from castlib import server
    (tmp_path / "app.js").write_text(
        "function castTv() { return { async fail() { throw new Error('started task failed'); } }; }",
        encoding="utf-8")
    monkeypatch.setattr(server, "UI_DIR", str(tmp_path))
    with pytest.raises(AssertionError, match="started task failed"):
        drive_ui([{"start": "fail"}])


def test_phone_page_never_marks_ready():
    out = drive_ui([{"status": _ready_status(host=False)}, {"call": "refresh"}, {"call": "refresh"}, {"wait": True}])
    assert _ready_posts(out) == 0


# ------------------------------------------------------------- Nextcloud, Disconnect, the shared list fixes (s17)

NC_LIST = "/api/sources/nextcloud/list"
NC_LOGIN = "https://cloud.example.test/index.php/login/v2/flow/abc"


def _sources(**sources):
    return {"tv": None, "tvs": [], "interfaces": [], "cast": None, "show": None, "sources": sources,
            "session": [], "errors": 0, "settings": {"interval": 8}}


def _nc(state, **detail):
    base = {"stored": state != "disconnected"}
    base.update(detail)
    return {"state": state, "detail": base}


def _nc_login():
    return _nc("connecting", step="login", login_url=NC_LOGIN, expires_in=1199, server="https://cloud.example.test")


def _gate_html():
    html = _ui_text("index.html")
    return html[html.index('<section class="gate">'):html.index('<template x-if="listVisible(tab)">')]


def _tile(i, source="nextcloud", **extra):
    return dict({"source": source, "id": str(i), "name": "P%d.JPG" % i, "kind": "photo"}, **extra)


def test_nextcloud_gate_posts_server():
    """Before a flow: the address field (prefilled from detail.server) and Connect, which posts {server}."""
    gate = _gate_html()
    assert '<template x-if="addressForm(tab)">' in gate and 'x-model="serverInput"' in gate
    assert 'connectServer(tab)' in gate
    assert "{ name: 'nextcloud', label: 'Nextcloud' }" in _ui_text("app.js")
    out = drive_ui([
        {"status": _sources(nextcloud=_nc("disconnected", server="https://old.example.test"))}, {"call": "refresh"},
        {"read": "listVisible", "args": ["nextcloud"]}, {"read": "addressForm", "args": ["nextcloud"]},
        {"read": "serverInput"},
        {"set": {"serverInput": "  cloud.example.test  "}},
        {"answer": {"path": "/api/sources/nextcloud/connect", "body": _nc_login()}},
        {"status": _sources(nextcloud=_nc_login())},
        {"call": "connectServer", "args": ["nextcloud"]},
        {"read": "addressForm", "args": ["nextcloud"]},
    ])
    visible, form, prefilled, form_during_flow = out["reads"]
    assert visible is False and form is True and prefilled == "https://old.example.test"
    assert ["POST /api/sources/nextcloud/connect", {"server": "cloud.example.test"}] in out["bodies"]
    assert form_during_flow is False
    empty = drive_ui([{"status": _sources(nextcloud=_nc("disconnected"))}, {"call": "refresh"},
                      {"call": "connectServer", "args": ["nextcloud"]}])
    assert "POST /api/sources/nextcloud/connect" not in empty["requests"]   # an empty field sends nothing


def test_nextcloud_login_step_shows_link():
    """During the flow: the link (new tab), Copy link, Cancel and the minutes left; no list, no address field."""
    gate = _gate_html()
    block = gate[gate.index("connectStep(tab) === 'login'"):gate.index('<template x-if="addressForm(tab)">')]
    assert "Open this link on any device, sign in to Nextcloud and grant access" in block
    assert ':href="source(tab).detail.login_url" target="_blank" rel="noopener"' in block
    assert "copyLogin(tab)" in block and "cancelConnect(tab)" in block and "expires_in" in block
    out = drive_ui([
        {"status": _sources(nextcloud=_nc_login())}, {"call": "refresh"},
        {"read": "connecting", "args": ["nextcloud"]}, {"read": "connectStep", "args": ["nextcloud"]},
        {"read": "listVisible", "args": ["nextcloud"]}, {"read": "addressForm", "args": ["nextcloud"]},
        {"read": "sourceHint", "args": ["nextcloud"]},
        {"answer": {"path": "/api/sources/nextcloud/connect", "body": _nc("disconnected")}},
        {"call": "cancelConnect", "args": ["nextcloud"]},
    ])
    assert out["reads"] == [True, "login", False, False, "waiting for access…"]
    assert ["POST /api/sources/nextcloud/connect", {"cancel": True}] in out["bodies"]


def test_nextcloud_copy_link_copies_login_url():
    out = drive_ui([{"status": _sources(nextcloud=_nc_login())}, {"call": "refresh"},
                    {"call": "copyLogin", "args": ["nextcloud"]}, {"read": "toast"}])
    assert out["copied"] == ["copy: " + NC_LOGIN] and out["reads"] == ["Copied."]
    refused = drive_ui([{"status": _sources(nextcloud=_nc_login())}, {"call": "refresh"}, {"copy": False},
                        {"call": "copyLogin", "args": ["nextcloud"]}])
    assert refused["copied"] == ["prompt: Copy this link: " + NC_LOGIN]


def test_nextcloud_address_note_survives_poll():
    """A refused address answers in gateNote, which the status poll leaves alone (lessons.md)."""
    message = "cast-tv talks to Nextcloud only over HTTPS: type the address with https://, or without a scheme."
    out = drive_ui([
        {"status": _sources(nextcloud=_nc("disconnected"))}, {"call": "refresh"},
        {"answer": {"path": "/api/sources/nextcloud/connect",
                    "body": {"error": {"code": "http_refused", "message": message}}}},
        {"set": {"serverInput": "http://192.168.50.10"}},
        {"call": "connectServer", "args": ["nextcloud"]},
        {"call": "refresh"}, {"call": "refresh"},
        {"read": "gateNote"}, {"read": "serverInput"}, {"read": "addressForm", "args": ["nextcloud"]},
    ])
    notes, typed, form = out["reads"]
    assert notes["nextcloud"] == message and typed == "http://192.168.50.10" and form is True
    assert 'x-show="gateNote[tab]" x-text="gateNote[tab]"' in _gate_html()


def test_nextcloud_connect_again_posts_empty():
    """Expired: Connect again (gate or banner) posts {} for the stored server; no address field."""
    expired = _nc("expired", account="Pat (pat@example.test)", server="https://cloud.example.test",
                  error={"code": "nextcloud_unauthorized", "message": "Nextcloud no longer accepts the password."})
    out = drive_ui([
        {"status": _sources(nextcloud=expired)}, {"call": "refresh"},
        {"read": "addressForm", "args": ["nextcloud"]}, {"read": "listVisible", "args": ["nextcloud"]},
        {"answer": {"path": "/api/sources/nextcloud/connect", "body": _nc_login()}},
        {"status": _sources(nextcloud=_nc_login())},
        {"call": "connect", "args": ["nextcloud"]},
        {"read": "connectStep", "args": ["nextcloud"]},
    ])
    assert out["reads"] == [False, False, "login"]
    assert ["POST /api/sources/nextcloud/connect", {}] in out["bodies"]
    gate = _gate_html()
    assert "x-if=\"!connecting(tab) && !addressForm(tab)\"" in gate and "'Connect again'" in gate


SIGNED_IN = {
    "gopro": {"state": "connected", "detail": {"stored": True, "age": "session captured just now"}},
    "onedrive": {"state": "connected", "detail": {"stored": True, "account": "pat@example.test"}},
    "gphotos": {"state": "connected", "detail": {"stored": True, "picks": 1, "picks_seq": 1}},
    "nextcloud": _nc("connected", account="Pat (pat)", server="https://cloud.example.test"),
}


def _expired_of(name):
    s = SIGNED_IN[name]
    return {"state": "expired", "detail": dict(s["detail"], picks=0,
                                               error={"code": "x", "message": "The sign-in expired."})}


def test_disconnect_every_source():
    """Every signed-in tab offers Disconnect: in the list header when a list is on screen, on the gate when
    an expired tab has none; each posts the source's disconnect route."""
    html = _ui_text("index.html")
    header = html[html.index("<h2>", html.index('<template x-if="listVisible(tab)">')):]
    header = header[:header.index("</h2>")]
    assert 'x-show="canDisconnect(tab)" @click="disconnectClick(tab)"' in header
    assert 'x-show="(canDisconnect(tab) || disconnecting === tab) && !connecting(tab)"' in _gate_html()
    assert "disconnect(tab)" in _gate_html()
    for name in SIGNED_IN:
        listed = {"answer": {"path": "/api/sources/%s/list" % name, "body": {"items": [_tile(1, name)]}}}
        gone = {"answer": {"path": "/api/sources/%s/disconnect" % name, "body": {"state": "disconnected",
                                                                                  "detail": {"stored": False}}}}
        cases = [
            ("connected", [{"status": _sources(**{name: SIGNED_IN[name]})}, {"call": "refresh"},
                           {"call": "ensureList", "args": [name]}, {"wait": True}], True),
            ("expired with a list", [{"status": _sources(**{name: SIGNED_IN[name]})}, {"call": "refresh"},
                                     {"call": "ensureList", "args": [name]}, {"wait": True},
                                     {"status": _sources(**{name: _expired_of(name)})}, {"call": "refresh"}], True),
            ("expired without a list", [{"status": _sources(**{name: _expired_of(name)})}, {"call": "refresh"}], False),
        ]
        for label, steps, list_on_screen in cases:
            out = drive_ui([listed, gone] + steps + [
                {"read": "listVisible", "args": [name]}, {"read": "canDisconnect", "args": [name]},
                {"status": _sources(**{name: {"state": "disconnected", "detail": {"stored": False}}})},
                {"call": "disconnect", "args": [name]},
                {"read": "listVisible", "args": [name]},
            ])
            visible, offered, after = out["reads"]
            assert (visible, offered, after) == (list_on_screen, True, False), (name, label)
            assert out["requests"].count("POST /api/sources/%s/disconnect" % name) == 1, (name, label)
    out = drive_ui([{"status": _sources(onedrive={"state": "disconnected", "detail": {"stored": False}})},
                    {"call": "refresh"}, {"read": "canDisconnect", "args": ["onedrive"]}])
    assert out["reads"] == [False]


def test_disconnect_clears_list_and_selection():
    od = "/api/sources/onedrive/list"
    out = drive_ui([
        {"answer": {"path": od, "body": {"items": [_tile(1, "onedrive"), _tile(2, "onedrive")],
                                         "folders": [{"id": "f", "name": "F"}]}}},
        {"answer": {"path": "/api/sources/gopro/list", "body": {"items": [_tile(9, "gopro")]}}},
        {"answer": {"path": "/api/sources/onedrive/disconnect", "body": {"state": "disconnected",
                                                                         "detail": {"stored": False}}}},
        {"status": _sources(onedrive=SIGNED_IN["onedrive"], gopro=SIGNED_IN["gopro"])}, {"call": "refresh"},
        {"call": "loadList", "args": ["onedrive"]},
        {"call": "toggle", "args": [_tile(1, "onedrive")]}, {"call": "toggle", "args": [_tile(9, "gopro")]},
        {"status": _sources(onedrive={"state": "disconnected", "detail": {"stored": False}}, gopro=SIGNED_IN["gopro"])},
        {"call": "disconnect", "args": ["onedrive"]},
        {"read": "items", "args": ["onedrive"]}, {"read": "listVisible", "args": ["onedrive"]},
        {"read": "selection"}, {"read": "items", "args": ["gopro"]},
    ])
    items, visible, selection, gopro = out["reads"]
    assert items == [] and visible is False
    assert [(s["source"], s["id"]) for s in selection] == [("gopro", "9")]
    assert [it["id"] for it in gopro] == ["9"]


def test_disconnect_shows_revoke_error():
    """A revoke the server did not confirm: the local sign-in is gone, and the gate says so from the status."""
    message = ("The Nextcloud server did not confirm that cast-tv's app password was removed; "
               "cast-tv may still be listed under Settings -> Security on the server.")
    after = _nc("disconnected", server="https://cloud.example.test",
                revoke_error={"code": "revoke_failed", "message": message})
    out = drive_ui([
        {"answer": {"path": NC_LIST, "body": {"items": [_tile(1)]}}},
        {"answer": {"path": "/api/sources/nextcloud/disconnect", "body": after}},
        {"status": _sources(nextcloud=SIGNED_IN["nextcloud"])}, {"call": "refresh"},
        {"read": "revokeError", "args": ["nextcloud"]},
        {"status": _sources(nextcloud=after)},
        {"call": "disconnect", "args": ["nextcloud"]}, {"call": "refresh"},
        {"read": "listVisible", "args": ["nextcloud"]}, {"read": "revokeError", "args": ["nextcloud"]},
        {"read": "addressForm", "args": ["nextcloud"]}, {"read": "serverInput"},
    ])
    assert out["reads"] == ["", False, message, True, "https://cloud.example.test"]
    assert 'x-show="revokeError(tab) && !connecting(tab)" x-text="revokeError(tab)"' in _gate_html()


def test_nextcloud_tile_shows_date():
    """The last-modified date on Nextcloud tiles only, with the tooltip; no date text without one."""
    html = _ui_text("index.html")
    assert html.count(':title="metaTitle(it)"') == 2
    out = drive_ui([
        {"read": "metaOf", "args": [_tile(1, size=2048, date="2026-11-01")]},
        {"read": "metaTitle", "args": [_tile(1, size=2048, date="2026-11-01")]},
        {"read": "metaOf", "args": [_tile(2, size=2048, date=None)]},
        {"read": "metaTitle", "args": [_tile(2, size=2048, date=None)]},
        {"read": "metaOf", "args": [_tile(3, kind="video", mime="video/quicktime", date="2026-11-01")]},
        {"read": "metaOf", "args": [_tile(4, "onedrive", size=2048, date="2026-11-01")]},
        {"read": "metaTitle", "args": [_tile(4, "onedrive", size=2048, date="2026-11-01")]},
    ])
    assert out["reads"] == ["2 KB · 2026-11-01", "last modified", "2 KB", "", "video/quicktime · 2026-11-01",
                            "2 KB", ""]


def test_nextcloud_load_more_keeps_folders():
    """Every folder arrives on the first page; Load more appends media and keeps them (once per id)."""
    folders = [{"id": "Pictures", "name": "Pictures"}, {"id": "Video", "name": "Video"}]
    out = drive_ui([
        {"answer": {"path": NC_LIST, "body": {"items": [_tile(1), _tile(2)], "folders": folders, "next": "2",
                                              "crumbs": [{"id": "", "name": "Nextcloud"}]}}},
        {"status": _sources(nextcloud=SIGNED_IN["nextcloud"])}, {"call": "refresh"},
        {"call": "loadList", "args": ["nextcloud"]},
        {"answer": {"path": NC_LIST, "body": {"items": [_tile(3)], "folders": [folders[1], {"id": "X", "name": "X"}],
                                              "next": None, "crumbs": [{"id": "", "name": "Nextcloud"}]}}},
        {"call": "loadList", "args": ["nextcloud", True]},
        {"read": "listOf", "args": ["nextcloud"]},
    ])
    l = out["reads"][0]
    assert [f["id"] for f in l["folders"]] == ["Pictures", "Video", "X"]
    assert [it["id"] for it in l["items"]] == ["1", "2", "3"] and l["next"] is None
    assert "GET /api/sources/nextcloud/list?page=2" in out["requests"]


def test_nextcloud_failed_folder_keeps_list():
    """A folder that answers 401: the same items, folders and crumbs stay, under the expired banner."""
    crumbs = [{"id": "", "name": "Nextcloud"}, {"id": "Pictures", "name": "Pictures"}]
    expired = _nc("expired", account="Pat (pat)", server="https://cloud.example.test",
                  error={"code": "nextcloud_unauthorized", "message": "Nextcloud no longer accepts the password."})
    out = drive_ui([
        {"answer": {"path": NC_LIST, "body": {"items": [_tile(1)], "crumbs": crumbs,
                                              "folders": [{"id": "Pictures/OM Workspace", "name": "OM Workspace"}]}}},
        {"status": _sources(nextcloud=SIGNED_IN["nextcloud"])}, {"call": "refresh"},
        {"call": "openFolder", "args": ["nextcloud", "Pictures"]},
        {"answer": {"path": NC_LIST, "body": {"error": {"code": "nextcloud_unauthorized",
                                                        "message": "Nextcloud no longer accepts the password."}}}},
        {"status": _sources(nextcloud=expired)},
        {"call": "openFolder", "args": ["nextcloud", "Pictures/OM Workspace"]},
        {"read": "listOf", "args": ["nextcloud"]},
        {"read": "listVisible", "args": ["nextcloud"]}, {"read": "expired", "args": ["nextcloud"]},
    ])
    l, visible, banner = out["reads"]
    assert l["path"] == "Pictures" and l["crumbs"] == crumbs and [it["id"] for it in l["items"]] == ["1"]
    assert [f["name"] for f in l["folders"]] == ["OM Workspace"]
    assert visible is True and banner is True
    failed = out["requests"].index("GET /api/sources/nextcloud/list?path=Pictures%2FOM%20Workspace")
    assert "GET /api/status" in out["requests"][failed:]        # the 401 code refreshes the status at once


def test_onedrive_open_folder_unchanged():
    """A successful open still replaces path, items, folders and crumbs, for every source."""
    od = "/api/sources/onedrive/list"
    opened = [
        {"answer": {"path": od, "body": {"items": [_tile(1, "onedrive")], "folders": [{"id": "f1", "name": "F1"}],
                                         "next": "tok", "crumbs": [{"id": None, "name": "OneDrive"}]}}},
        {"status": _sources(onedrive=SIGNED_IN["onedrive"])}, {"call": "refresh"},
        {"call": "loadList", "args": ["onedrive"]},
        {"answer": {"path": od, "body": {"items": [_tile(2, "onedrive")], "folders": [],
                                         "crumbs": [{"id": None, "name": "OneDrive"}, {"id": "f1", "name": "F1"}]}}},
        {"call": "openFolder", "args": ["onedrive", "f1"]},
    ]
    inside = drive_ui(opened + [{"read": "listOf", "args": ["onedrive"]}])["reads"][0]   # reads hold the live list
    out = drive_ui(opened + [{"call": "openFolder", "args": ["onedrive", None]}, {"read": "listOf", "args": ["onedrive"]}])
    root = out["reads"][0]
    assert inside["path"] == "f1" and [it["id"] for it in inside["items"]] == ["2"] and inside["folders"] == []
    assert [c["name"] for c in inside["crumbs"]] == ["OneDrive", "F1"] and inside["next"] is None
    assert root["path"] is None
    assert "GET /api/sources/onedrive/list?path=f1" in out["requests"]
    assert out["requests"][-1].startswith("GET /api/sources/onedrive/list") and "path=" not in out["requests"][-1]


def test_nextcloud_unchecked_stored_sign_in_checks_again():
    """Review F1 (phase 3): a stored sign-in whose check failed (no network at start) is checked again by
    Connect ({}), never replaced by a fresh flow that would leave the old app password live; and it can
    be disconnected from the gate."""
    stored = _nc("disconnected", stored=True, account="Pat (pat)", server="https://cloud.example.test")
    out = drive_ui([
        {"status": _sources(nextcloud=stored)}, {"call": "refresh"},
        {"read": "listVisible", "args": ["nextcloud"]}, {"read": "addressForm", "args": ["nextcloud"]},
        {"read": "canDisconnect", "args": ["nextcloud"]},
        {"answer": {"path": "/api/sources/nextcloud/connect", "body": SIGNED_IN["nextcloud"]}},
        {"call": "connect", "args": ["nextcloud"]},             # the gate's Connect, as the button sends it
    ])
    assert out["reads"] == [False, False, True]
    assert [b for b in out["bodies"] if b[0] == "POST /api/sources/nextcloud/connect"] == [
        ["POST /api/sources/nextcloud/connect", {}]]
    gate = _gate_html()
    assert '<template x-if="!connecting(tab) && !addressForm(tab)">' in gate and "@click=\"connect(tab)\"" in gate


def test_disconnect_clears_the_list_before_the_server_answers():
    """Review F2 (phase 3): the revoke may take up to 30 s; the list goes at once and the gate says
    Disconnecting… on that tab only, until the answer lands."""
    gone = _nc("disconnected", server="https://cloud.example.test")
    out = drive_ui([
        {"answer": {"path": NC_LIST, "body": {"items": [_tile(1)]}}},
        {"answer": {"path": "/api/sources/onedrive/list", "body": {"items": [_tile(2, "onedrive")]}}},
        {"answer": {"path": "/api/sources/nextcloud/disconnect", "body": gone}},
        {"status": _sources(nextcloud=SIGNED_IN["nextcloud"], onedrive=SIGNED_IN["onedrive"])}, {"call": "refresh"},
        {"call": "loadList", "args": ["nextcloud"]}, {"call": "loadList", "args": ["onedrive"]},
        {"call": "toggle", "args": [_tile(1)]},
        {"hold": "/api/sources/nextcloud/disconnect"},
        {"start": "disconnect", "args": ["nextcloud"]}, {"wait": True},
        {"status": _sources(nextcloud=gone, onedrive=SIGNED_IN["onedrive"])}, {"call": "refresh"},
        {"read": "listVisible", "args": ["nextcloud"]}, {"read": "items", "args": ["nextcloud"]},
        {"read": "selection"}, {"read": "disconnecting"}, {"read": "listVisible", "args": ["onedrive"]},
        {"release": "/api/sources/nextcloud/disconnect"},
        {"read": "disconnecting"}, {"read": "listVisible", "args": ["nextcloud"]},
    ])
    visible, items, selection, busy, other, after, still_gate = out["reads"]
    assert visible is False and items == [] and selection == [] and busy == "nextcloud"
    assert other is True                                        # another tab's list is untouched
    assert after == "" and still_gate is False
    assert "Disconnecting…" in _gate_html()


# ------------------------------------------------------------------ S-18: the Folders tab

FL = "/api/sources/folders/list"
ROOTS = [{"id": "r1", "name": "Videos", "path": "/home/p/Videos", "missing": False},
         {"id": "r2", "name": "USB", "path": "/run/media/p/USB", "missing": True}]


def _folders_status(roots=ROOTS, host=True, window=True):
    state = {"state": "connected" if roots else "disconnected", "detail": {"roots": list(roots)}}
    return dict(_sources(folders=state), host=host, window=window)


def _roots_listing():
    return {"items": [], "folders": [{"id": r["id"], "name": r["name"]} for r in ROOTS], "next": None,
            "crumbs": [{"id": "", "name": "Folders"}]}


def test_folders_tab_only_on_this_computer():
    """The Folders tab exists on this computer only: a phone (host false) never lists it."""
    html = _ui_text("index.html")
    assert '<template x-for="s in visibleTabs()" :key="s.name">' in html
    assert "{ name: 'folders', label: 'Folders', hostOnly: true }" in _ui_text("app.js")
    out = drive_ui([
        {"status": _folders_status(host=True)}, {"call": "refresh"}, {"read": "visibleTabs"},
        {"status": dict(_sources(folders={"state": "host_only"}), host=False, window=False)}, {"call": "refresh"},
        {"read": "visibleTabs"}, {"read": "sourceHint", "args": ["folders"]},
    ])
    here, phone, hint = out["reads"]
    assert [t["name"] for t in here][-1] == "folders"
    assert "folders" not in [t["name"] for t in phone] and [t["name"] for t in phone][:4] == [
        "gopro", "onedrive", "gphotos", "nextcloud"]
    assert not any(r.startswith("GET " + FL) for r in out["requests"])   # nothing fetched on the phone


def test_folders_choose_only_in_the_window():
    """Choose folder… shows only with status.window, on the gate and above the tiles; a cancelled dialog changes nothing."""
    html = _ui_text("index.html")
    assert html.count('x-show="status.window" @click="chooseFolder()"') == 2
    out = drive_ui([
        {"status": _folders_status(roots=[])}, {"call": "refresh"},
        {"answer": {"path": "/api/sources/folders/choose", "body": {"added": None}}},
        {"call": "chooseFolder"}, {"requests": True},
        {"answer": {"path": "/api/sources/folders/choose", "body": {"added": ROOTS[0]}}},
        {"answer": {"path": FL, "body": _roots_listing()}},
        {"status": _folders_status()},
        {"call": "chooseFolder"},
        {"read": "listOf", "args": ["folders"]}, {"read": "folderNote"},
    ])
    after_cancel, listing, note = out["reads"]
    assert not any(r.startswith("GET " + FL) for r in after_cancel)  # cancelled: nothing listed again
    assert [f["id"] for f in listing["folders"]] == ["r1", "r2"] and note == ""
    assert out["requests"].count("POST /api/sources/folders/choose") == 2
    assert out["requests"].count("GET " + FL) == 1                   # listed after the added folder only


def test_folders_add_error_kept_across_polls():
    """An Add that failed keeps its message through the status polls; the next attempt clears it."""
    msg = "/nowhere is not a folder on this computer."
    out = drive_ui([
        {"status": _folders_status(roots=[])}, {"call": "refresh"},
        {"answer": {"path": "/api/sources/folders/connect", "body": {"error": {"code": "not_a_folder", "message": msg}}}},
        {"set": {"folderInput": "  /nowhere  "}}, {"call": "addFolder"},
        {"call": "refresh"}, {"call": "refresh"}, {"read": "folderNote"}, {"read": "folderInput"},
        {"answer": {"path": "/api/sources/folders/connect", "body": _folders_status()["sources"]["folders"]}},
        {"answer": {"path": FL, "body": _roots_listing()}},
        {"status": _folders_status()},
        {"set": {"folderInput": "/home/p/Videos"}}, {"call": "addFolder"},
        {"read": "folderNote"}, {"read": "folderInput"}, {"read": "listVisible", "args": ["folders"]},
    ])
    kept, typed, cleared, emptied, visible = out["reads"]
    assert kept == msg and typed == "  /nowhere  "
    assert cleared == "" and emptied == "" and visible is True
    assert ["POST /api/sources/folders/connect", {"path": "/nowhere"}] in out["bodies"]


def test_folders_form_above_the_root_tiles():
    """Once folders exist, Choose and Add stay above the root tiles; inside a folder only the crumbs lead back."""
    html = _ui_text("index.html")
    section = html[html.index('<template x-if="listVisible(tab)">'):]
    assert section.index('<template x-if="folderBar(tab)">') < section.index('<div class="folders"')
    bar = section[section.index('<template x-if="folderBar(tab)">'):section.index('<div class="folders"')]
    assert 'chooseFolder()' in bar and 'addFolder()' in bar and 'x-text="folderNote"' in bar
    out = drive_ui([
        {"answer": {"path": FL, "body": _roots_listing()}},
        {"status": _folders_status()}, {"call": "refresh"}, {"call": "ensureList", "args": ["folders"]},
        {"read": "folderBar", "args": ["folders"]}, {"read": "atRoots", "args": ["folders"]},
        {"read": "rootMissing", "args": ["r1"]}, {"read": "rootMissing", "args": ["r2"]},
        {"read": "sourceHint", "args": ["folders"]},
        {"answer": {"path": FL, "body": {"items": [], "folders": [], "next": None,
                                         "crumbs": [{"id": "", "name": "Folders"}, {"id": "r1", "name": "Videos"}]}}},
        {"call": "openFolder", "args": ["folders", "r1"]},
        {"read": "folderBar", "args": ["folders"]}, {"read": "atRoots", "args": ["folders"]},
    ])
    assert out["reads"] == [True, True, False, True, "2 folders", False, False]


def test_folders_remove_asks_then_posts():
    """Remove arms on the first click and posts {root} on the second; Remove all folders works the same way."""
    out = drive_ui([
        {"answer": {"path": FL, "body": _roots_listing()}},
        {"answer": {"path": "/api/sources/folders/remove", "body": _folders_status(ROOTS[1:])["sources"]["folders"]}},
        {"answer": {"path": "/api/sources/folders/disconnect", "body": {"state": "disconnected", "detail": {"roots": []}}}},
        {"status": _folders_status()}, {"call": "refresh"}, {"call": "ensureList", "args": ["folders"]},
        {"call": "removeFolder", "args": ["r1"]}, {"requests": True}, {"read": "confirmRemove"},
        {"status": _folders_status(ROOTS[1:])},
        {"call": "removeFolder", "args": ["r1"]}, {"read": "confirmRemove"},
        {"read": "disconnectLabel", "args": ["folders"]}, {"call": "disconnectClick", "args": ["folders"]},
        {"read": "disconnectLabel", "args": ["folders"]}, {"read": "disconnectLabel", "args": ["onedrive"]},
        {"status": _folders_status(roots=[])},
        {"call": "disconnectClick", "args": ["folders"]}, {"read": "listVisible", "args": ["folders"]},
    ])
    first, armed, done, label, asking, other, visible = out["reads"]
    assert "POST /api/sources/folders/remove" not in first          # the first click only arms it
    assert armed == "r1" and done == ""
    assert (label, asking, other) == ("Remove all folders", "Remove all folders?", "Disconnect")
    assert visible is False
    assert out["requests"].count("POST /api/sources/folders/remove") == 1
    assert ["POST /api/sources/folders/remove", {"root": "r1"}] in out["bodies"]
    assert out["requests"].count("POST /api/sources/folders/disconnect") == 1
    html = _ui_text("index.html")
    assert 'x-show="atRoots(tab)" @click="removeFolder(f.id)"' in html and "confirm(" not in _ui_text("app.js")


def test_folders_selection_survives_refresh():
    """A Folders photo keeps its id across Refresh, so it stays selected."""
    tile = {"source": "folders", "id": "a1b2c3", "name": "Beach.JPG", "kind": "photo",
            "thumb": "/api/sources/folders/thumb/a1b2c3?v=1-2"}
    inside = {"items": [tile], "folders": [], "next": None,
              "crumbs": [{"id": "", "name": "Folders"}, {"id": "r1", "name": "Videos"}]}
    out = drive_ui([
        {"answer": {"path": FL, "body": inside}},
        {"status": _folders_status()}, {"call": "refresh"},
        {"call": "openFolder", "args": ["folders", "r1"]}, {"call": "toggle", "args": [tile]},
        {"call": "loadList", "args": ["folders"]},
        {"read": "isSelected", "args": [tile]}, {"read": "selection"},
    ])
    selected, selection = out["reads"]
    assert selected is True and [(s["source"], s["id"]) for s in selection] == [("folders", "a1b2c3")]
    assert out["requests"].count("GET " + FL + "?path=r1") == 2


def test_restart_hidden_for_a_show_without_ids():
    """A Folders show seen from the phone has id null: From the start is hidden there, and posts nothing."""
    assert 'x-show="canRestart()" @click="restartShow()"' in _ui_text("index.html")
    show = {"id": 3, "state": "finished", "index": 2, "total": 2, "interval": 8, "skipped": 0,
            "current": None, "next": None, "remaining": None}
    phone = dict(show, items=[{"source": "folders", "id": None, "name": "Beach", "kind": "photo"},
                              {"source": "onedrive", "id": "x", "name": "Hill", "kind": "photo"}])
    here = dict(show, items=[{"source": "folders", "id": "a1", "name": "Beach", "kind": "photo"}])
    out = drive_ui([
        {"status": dict(_sources(), show=phone)}, {"call": "refresh"}, {"read": "canRestart"},
        {"call": "restartShow"},
        {"status": dict(_sources(), show=here)}, {"call": "refresh"}, {"read": "canRestart"},
    ])
    assert out["reads"] == [False, True]
    assert "POST /api/show" not in out["requests"]


def test_folder_tiles_from_a_second_page():
    """More than 200 subfolders continue on the next page: Load more appends folder tiles too."""
    crumbs = [{"id": "", "name": "Folders"}, {"id": "r1", "name": "Videos"}]
    out = drive_ui([
        {"answer": {"path": FL, "body": {"items": [], "folders": [{"id": "r1/d%03d" % i, "name": "d%03d" % i}
                                                                   for i in range(200)],
                                         "next": "200", "crumbs": crumbs}}},
        {"status": _folders_status()}, {"call": "refresh"},
        {"call": "openFolder", "args": ["folders", "r1"]},
        {"answer": {"path": FL, "body": {"items": [_tile(1, "folders")], "folders": [{"id": "r1/z", "name": "z"}],
                                         "next": None, "crumbs": crumbs}}},
        {"call": "loadList", "args": ["folders", True]},
        {"read": "listOf", "args": ["folders"]},
    ])
    l = out["reads"][0]
    assert len(l["folders"]) == 201 and l["folders"][-1]["id"] == "r1/z"
    assert [it["id"] for it in l["items"]] == ["1"] and l["next"] is None
    assert "GET " + FL + "?path=r1&page=200" in out["requests"]


def test_failed_tile_shows_again_with_a_new_url():
    """S-19 review F4: a failed tile image hides, that element only; the same tile given a new URL (&r=) shows again.

    A tile made again (the folder opened again) is a new element and tries its picture again, as before S-19.
    """
    html = _ui_text("index.html")
    assert html.count('@error="thumbFailed($el, it.thumb)"') == 2 and html.count('x-effect="thumbRetry($el, it.thumb)"') == 2
    assert "thumbHidden" not in html and "failedThumbs" not in _ui_text("app.js")
    # review F9: the tile's own display: block must not undo the hidden attribute
    assert ".tile .thumb img[hidden] { display: none; }" in _ui_text("style.css")
    old = "/api/sources/nextcloud/thumb/103?v=e103"
    new = old + "&r=1"
    probes = {"same": {}, "new": {}, "fine": {}, "new_failed": {}}
    out = drive_ui([
        {"set": {name: {"hidden": False, "dataset": {}} for name in probes}},
        {"call": "thumbFailed", "args": [{"$": "same"}, old]},
        {"call": "thumbRetry", "args": [{"$": "same"}, old]},       # a listing again, the URL unchanged
        {"call": "thumbFailed", "args": [{"$": "new"}, old]},
        {"call": "thumbRetry", "args": [{"$": "new"}, new]},        # the failure expired: a new URL
        {"call": "thumbRetry", "args": [{"$": "fine"}, old]},
        {"call": "thumbFailed", "args": [{"$": "new_failed"}, old]},
        {"call": "thumbRetry", "args": [{"$": "new_failed"}, new]},
        {"call": "thumbFailed", "args": [{"$": "new_failed"}, new]},  # the new URL failed too
        {"call": "thumbRetry", "args": [{"$": "new_failed"}, new]},
        {"read": "same"}, {"read": "new"}, {"read": "fine"}, {"read": "new_failed"},
    ])
    same, shown, fine, failed_again = out["reads"]
    assert same["hidden"] is True and shown["hidden"] is False and fine["hidden"] is False
    assert failed_again["hidden"] is True and failed_again["dataset"]["failed"] == new


# ------------------------------------------------------------------ S-20: Select all

def _mixed(*kinds, source="nextcloud"):
    """Tiles 1..n of the given kinds, in list order."""
    return [_tile(i + 1, source, kind=k) for i, k in enumerate(kinds)]


def _keys(selection):
    return [(s["source"], s["id"]) for s in selection]


def test_select_all_appends_the_visible_tiles_once():
    """The tiles not yet ticked go after the earlier picks, in on-screen order, once per file; the
    show plays them in that order."""
    tiles = _mixed("photo", "video", "photo", "photo")
    out = drive_ui([
        {"answer": {"path": NC_LIST, "body": {"items": tiles + [dict(tiles[1])]}}},   # the same file twice
        {"answer": {"path": "/api/sources/gopro/list", "body": {"items": [_tile(9, "gopro")]}}},
        {"answer": {"path": "/api/show", "body": {"show": None}}},
        {"status": _sources(nextcloud=SIGNED_IN["nextcloud"], gopro=SIGNED_IN["gopro"])}, {"call": "refresh"},
        {"call": "loadList", "args": ["nextcloud"]},
        {"call": "toggle", "args": [_tile(9, "gopro")]}, {"call": "toggle", "args": [tiles[2]]},
        {"read": "selectAllLabel", "args": ["nextcloud"]}, {"read": "shownAllSelected", "args": ["nextcloud"]},
        {"call": "selectAll", "args": ["nextcloud"]},
        {"read": "selection"}, {"read": "selectAllLabel", "args": ["nextcloud"]},
        {"read": "shownAllSelected", "args": ["nextcloud"]},
        {"call": "startShow"},
    ])
    before, all_before, selection, after, all_after = out["reads"]
    assert before == "Select all (4)" and all_before is False
    assert _keys(selection) == [("gopro", "9"), ("nextcloud", "3"), ("nextcloud", "1"), ("nextcloud", "2"),
                                ("nextcloud", "4")]
    assert selection[2] == {"source": "nextcloud", "id": "1", "name": "P1.JPG", "kind": "photo"}   # as toggle() keeps it
    assert after == "Deselect all (4)" and all_after is True
    show = [b for b in out["bodies"] if b[0] == "POST /api/show"]
    assert [(i["source"], i["id"]) for i in show[0][1]["items"]] == _keys(selection)


def test_select_all_honours_the_filter():
    """With Photos on, only the photos shown are ticked; back on All the videos are still to tick."""
    out = drive_ui([
        {"answer": {"path": NC_LIST, "body": {"items": _mixed("photo", "video", "photo")}}},
        {"status": _sources(nextcloud=SIGNED_IN["nextcloud"])}, {"call": "refresh"},
        {"call": "loadList", "args": ["nextcloud"]},
        {"set": {"filter": "photo"}},
        {"read": "selectAllLabel", "args": ["nextcloud"]},
        {"call": "selectAll", "args": ["nextcloud"]},
        {"read": "selection"}, {"read": "selectAllLabel", "args": ["nextcloud"]},
        {"set": {"filter": "all"}},
        {"read": "selectAllLabel", "args": ["nextcloud"]}, {"read": "shownAllSelected", "args": ["nextcloud"]},
        {"set": {"filter": "video"}},
        {"call": "selectAll", "args": ["nextcloud"]}, {"read": "selection"},
    ])
    photos, selection, ticked, all_label, all_ticked, with_video = out["reads"]
    assert photos == "Select all (2)"
    assert _keys(selection) == [("nextcloud", "1"), ("nextcloud", "3")]
    assert ticked == "Deselect all (2)"
    assert all_label == "Select all (3)" and all_ticked is False
    assert _keys(with_video) == [("nextcloud", "1"), ("nextcloud", "3"), ("nextcloud", "2")]


def test_deselect_all_removes_only_the_visible_tiles():
    """Deselect all unticks the tiles shown and nothing else: another tab's pick stays, and so do the
    tiles the filter hides."""
    out = drive_ui([
        {"answer": {"path": NC_LIST, "body": {"items": _mixed("photo", "video", "photo")}}},
        {"answer": {"path": "/api/sources/gopro/list", "body": {"items": [_tile(9, "gopro")]}}},
        {"status": _sources(nextcloud=SIGNED_IN["nextcloud"], gopro=SIGNED_IN["gopro"])}, {"call": "refresh"},
        {"call": "loadList", "args": ["nextcloud"]},
        {"call": "toggle", "args": [_tile(9, "gopro")]},
        {"call": "selectAll", "args": ["nextcloud"]}, {"read": "selection"},
        {"call": "selectAll", "args": ["nextcloud"]}, {"read": "selection"},
        {"read": "selectAllLabel", "args": ["nextcloud"]},
        {"call": "selectAll", "args": ["nextcloud"]},
        {"set": {"filter": "photo"}},
        {"read": "selectAllLabel", "args": ["nextcloud"]},
        {"call": "selectAll", "args": ["nextcloud"]}, {"read": "selection"},
    ])
    ticked, unticked, label, photo_label, kept = out["reads"]
    assert _keys(ticked) == [("gopro", "9"), ("nextcloud", "1"), ("nextcloud", "2"), ("nextcloud", "3")]
    assert _keys(unticked) == [("gopro", "9")] and label == "Select all (3)"
    assert photo_label == "Deselect all (2)"
    assert _keys(kept) == [("gopro", "9"), ("nextcloud", "2")]


def test_select_all_hint_follows_load_more():
    """The hint shows exactly while Load more does; Select all after Load more adds only the new tiles."""
    out = drive_ui([
        {"answer": {"path": NC_LIST, "body": {"items": _mixed("photo", "photo"), "next": "2"}}},
        {"status": _sources(nextcloud=SIGNED_IN["nextcloud"])}, {"call": "refresh"},
        {"call": "loadList", "args": ["nextcloud"]},
        {"read": "moreToLoad", "args": ["nextcloud"]},
        {"call": "selectAll", "args": ["nextcloud"]},
        {"answer": {"path": NC_LIST, "body": {"items": [_tile(3)], "next": None}}},
        {"call": "loadList", "args": ["nextcloud", True]},
        {"read": "moreToLoad", "args": ["nextcloud"]}, {"read": "selectAllLabel", "args": ["nextcloud"]},
        {"call": "selectAll", "args": ["nextcloud"]}, {"read": "selection"},
    ])
    more, last_page, label, selection = out["reads"]
    assert more is True and last_page is False and label == "Select all (3)"
    assert _keys(selection) == [("nextcloud", "1"), ("nextcloud", "2"), ("nextcloud", "3")]
    expired = _nc("expired", account="Pat (pat)", server="https://cloud.example.test",
                  error={"code": "nextcloud_unauthorized", "message": "Nextcloud no longer accepts the password."})
    banner = drive_ui([
        {"answer": {"path": NC_LIST, "body": {"items": _mixed("photo"), "next": "2"}}},
        {"status": _sources(nextcloud=SIGNED_IN["nextcloud"])}, {"call": "refresh"},
        {"call": "loadList", "args": ["nextcloud"]},
        {"status": _sources(nextcloud=expired)}, {"call": "refresh"},
        {"read": "listVisible", "args": ["nextcloud"]}, {"read": "moreToLoad", "args": ["nextcloud"]},
    ])
    assert banner["reads"] == [True, False]          # the expired list stays on screen; no Load more, no hint


def test_select_all_row_sits_above_the_tiles():
    """The row is in the list section between the folder chips and the grid, outside the tab bar whose
    filters the phone hides, and no phone rule hides it; with nothing shown it does nothing."""
    import re
    html, css = _ui_text("index.html"), _ui_text("style.css")
    section = html[html.index('<template x-if="listVisible(tab)">'):]
    row = section.index('<div class="selectbar"')
    assert section.index('<div class="folders"') < row < section.index('<div class="grid"')
    tag = section[row:section.index("</div>", row)]
    assert 'x-show="visible(items(tab)).length"' in tag and '@click="selectAll(tab)"' in tag
    assert 'x-text="selectAllLabel(tab)"' in tag and 'x-show="moreToLoad(tab)"' in tag
    assert "Only the tiles loaded so far; Load more at the bottom brings the rest." in tag
    tabs = html[html.index('<nav class="tabs">'):html.index("</nav>", html.index('<nav class="tabs">'))]
    assert "selectbar" not in tabs and "selectAll" not in tabs
    blocks = re.findall(r"@media[^{]*\{(.*?)\n\}", css, re.S)
    assert any(".filters { display: none; }" in b for b in blocks)   # the phone rule that hides the filters is read
    for block in blocks:
        assert "selectbar" not in block, block
    assert ".selectbar {" in css
    out = drive_ui([
        {"status": _sources(nextcloud=SIGNED_IN["nextcloud"])}, {"call": "refresh"},
        {"call": "selectAll", "args": ["nextcloud"]},
        {"read": "selection"}, {"read": "shownAllSelected", "args": ["nextcloud"]},
        {"read": "selectAllLabel", "args": ["nextcloud"]},
    ])
    assert out["reads"] == [[], False, "Select all (0)"]
