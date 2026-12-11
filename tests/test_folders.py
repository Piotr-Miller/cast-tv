"""The Folders source (s18): added folders on this computer, browsed and cast from this computer only."""
from __future__ import annotations

import json
import os
import sys

import pytest

from castlib import config
from castlib.errors import ConfigError, NotMedia
from castlib.sources.folders import PAGE_SIZE, FoldersSource
from castlib.sources.local import item_for_path
from tests.conftest import wait_for
from tests.fixtures import make
from tests.test_api import _json


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "_CONFIG", str(tmp_path / "config"))
    return tmp_path


@pytest.fixture
def tree(tmp_path):
    """``Media/`` with films, photos, a subfolder, hidden and unknown files; ``Outside/`` beside it."""
    media = tmp_path / "Media"
    (media / "Trips" / "2024").mkdir(parents=True)
    (media / "Empty").mkdir()
    (media / "clip.mp4").write_bytes(b"\0" * 300)
    (media / "Beach.JPG").write_bytes(make.jpeg(800, 600))
    (media / "shelf.heic").write_bytes(make.heic(640, 480))
    (media / ".hidden.mp4").write_bytes(b"\0" * 10)
    (media / "notes.txt").write_text("x")
    (media / "song.mp3").write_bytes(b"\0" * 10)
    (media / "anim.gif").write_bytes(make.gif())
    (media / "Trips" / "2024" / "a.mov").write_bytes(b"\0" * 50)
    outside = tmp_path / "Outside"
    outside.mkdir()
    (outside / "secret.mp4").write_bytes(b"\0" * 20)
    return media, outside


def _symlink(target, link):
    try:
        os.symlink(target, link)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are not available here")


def _rid(src, path):
    return next(r["id"] for r in src.status()["detail"]["roots"] if r["path"] == os.path.realpath(path))


# ------------------------------------------------------------------ roots

def test_add_and_persist(cfg, tree):
    media, _ = tree
    src = FoldersSource()
    assert src.status() == {"state": "disconnected", "detail": {"roots": []}}
    st = src.connect({"path": str(media)})
    assert st["state"] == "connected"
    [root] = st["detail"]["roots"]
    assert root["name"] == "Media" and root["path"] == os.path.realpath(media) and root["missing"] is False
    assert FoldersSource().status() == st                     # folders.json survives a restart
    saved = json.loads((cfg / "config" / "folders.json").read_text())
    assert saved["version"] == 1 and saved["roots"][0]["id"] == root["id"]


def test_add_twice_refused(cfg, tree, tmp_path):
    media, _ = tree
    src = FoldersSource()
    src.connect({"path": str(media)})
    with pytest.raises(ConfigError) as e:
        src.connect({"path": str(media) + os.sep})
    assert e.value.code == "already_added"
    link = tmp_path / "MediaLink"
    _symlink(media, link)
    with pytest.raises(ConfigError) as e:
        src.connect({"path": str(link)})                      # the same folder by another name
    assert e.value.code == "already_added"


def test_add_refuses_file_and_missing(cfg, tree):
    media, _ = tree
    src = FoldersSource()
    for path, code in ((str(media / "clip.mp4"), "not_a_folder"), (str(media / "nope"), "not_a_folder"),
                       ("relative/dir", "bad_path"), ("", "bad_path"), (str(media) + "\x00x", "bad_path")):
        with pytest.raises(ConfigError) as e:
            src.connect({"path": path})
        assert e.value.code == code, path
    assert src.status()["state"] == "disconnected"


def test_nested_roots_allowed(cfg, tree):
    media, _ = tree
    src = FoldersSource()
    src.connect({"path": str(media)})
    src.connect({"path": str(media / "Trips")})
    assert [f.name for f in src.list("").folders] == ["Media", "Trips"]


def test_disconnect_forgets_all(cfg, tree):
    media, outside = tree
    src = FoldersSource()
    src.disconnect()                                          # no folders: nothing happens
    src.connect({"path": str(media)})
    src.connect({"path": str(outside)})
    src.disconnect()
    assert src.status()["state"] == "disconnected"
    assert FoldersSource().status()["state"] == "disconnected"


def test_remove_one(cfg, tree):
    media, outside = tree
    src = FoldersSource()
    src.connect({"path": str(media)})
    src.connect({"path": str(outside)})
    st = src.remove({"root": _rid(src, outside)})
    assert [r["name"] for r in st["detail"]["roots"]] == ["Media"]
    with pytest.raises(NotMedia):
        src.remove({"root": "nope"})


def test_missing_root_listed_not_found(cfg, tree, tmp_path):
    gone = tmp_path / "Usb"
    gone.mkdir()
    src = FoldersSource()
    src.connect({"path": str(gone)})
    gone.rmdir()
    [root] = src.status()["detail"]["roots"]
    assert root["missing"] is True                            # kept, marked, never dropped silently
    with pytest.raises(NotMedia) as e:
        src.list(root["id"])
    assert e.value.code == "not_found"


# ---------------------------------------------------------------- listing

def test_list_hides_dotfiles_and_unknown(cfg, tree):
    media, _ = tree
    src = FoldersSource()
    src.connect({"path": str(media)})
    rid = _rid(src, media)
    listing = src.list(rid)
    assert [f.name for f in listing.folders] == ["Empty", "Trips"]
    assert [(e.name, e.kind) for e in listing.items] == [("Beach.JPG", "photo"), ("clip.mp4", "video"),
                                                         ("shelf.heic", "photo")]
    assert listing.crumbs == [{"id": "", "name": "Folders"}, {"id": rid, "name": "Media"}]
    photo = listing.items[0]
    assert photo.thumb == "/api/sources/folders/thumb/" + photo.id and listing.items[1].thumb is None
    deep = src.list(rid + "/Trips/2024")
    assert [e.name for e in deep.items] == ["a.mov"]
    assert deep.crumbs[-2:] == [{"id": rid + "/Trips", "name": "Trips"}, {"id": rid + "/Trips/2024", "name": "2024"}]


def test_empty_folder(cfg, tree):
    media, _ = tree
    src = FoldersSource()
    src.connect({"path": str(media)})
    listing = src.list(_rid(src, media) + "/Empty")
    assert listing.items == [] and listing.folders == [] and listing.next is None


def test_paging(cfg, tmp_path):
    big = tmp_path / "Big"
    big.mkdir()
    for i in range(PAGE_SIZE + 5):
        (big / ("f%03d.mp4" % i)).write_bytes(b"\0")
    src = FoldersSource()
    src.connect({"path": str(big)})
    rid = _rid(src, big)
    first = src.list(rid)
    assert len(first.items) == PAGE_SIZE and first.next == str(PAGE_SIZE)
    second = src.list(rid, first.next)
    assert [e.name for e in second.items] == ["f%03d.mp4" % i for i in range(PAGE_SIZE, PAGE_SIZE + 5)]
    assert second.next is None and second.folders == []


def test_traversal_refused(cfg, tree):
    media, _ = tree
    src = FoldersSource()
    src.connect({"path": str(media)})
    rid = _rid(src, media)
    for path in (rid + "/..", rid + "/../Outside", rid + "/Trips/../..", rid + "//etc", rid + "/./Trips",
                 rid + "/Trips\\..", rid + "/a\x00b", "nope", "nope/Trips", rid + "/" + str(media)):
        with pytest.raises(NotMedia) as e:
            src.list(path)
        assert e.value.code in ("bad_path", "not_found"), path


def test_symlink_out_of_root_hidden_and_refused(cfg, tree):
    media, outside = tree
    _symlink(outside, media / "escape")
    _symlink(outside / "secret.mp4", media / "secret.mp4")
    src = FoldersSource()
    src.connect({"path": str(media)})
    rid = _rid(src, media)
    listing = src.list(rid)
    assert "escape" not in [f.name for f in listing.folders]
    assert "secret.mp4" not in [e.name for e in listing.items]
    with pytest.raises(NotMedia):
        src.list(rid + "/escape")
    token = src._token(os.path.realpath(outside / "secret.mp4"))
    with pytest.raises(NotMedia):
        src.resolve(token)


# --------------------------------------------------------------- identity

def test_token_stable_across_refresh(cfg, tree):
    media, _ = tree
    src = FoldersSource()
    src.connect({"path": str(media)})
    rid = _rid(src, media)
    first = [e.id for e in src.list(rid).items]
    src._snapshots.clear()                                    # a snapshot evicted
    assert [e.id for e in src.list(rid).items] == first
    assert all(len(i) == 24 and "/" not in i and str(media) not in i for i in first)


def test_overlapping_roots_same_token(cfg, tree):
    media, _ = tree
    src = FoldersSource()
    src.connect({"path": str(media)})
    src.connect({"path": str(media / "Trips")})
    via_media = src.list(_rid(src, media) + "/Trips/2024").items[0].id
    via_trips = src.list(_rid(src, media / "Trips") + "/2024").items[0].id
    assert via_media == via_trips


def test_removed_root_token_not_found(cfg, tree):
    media, _ = tree
    src = FoldersSource()
    src.connect({"path": str(media)})
    token = src.list(_rid(src, media)).items[1].id
    item = src.resolve(token)
    assert item.path == os.path.realpath(media / "clip.mp4") and item.download is False
    assert item.kind == "video" and item.mime == "video/mp4" and item.size == 300 and item.version
    src.remove({"root": _rid(src, media)})
    with pytest.raises(NotMedia) as e:
        src.resolve(token)
    assert e.value.code == "not_found"


def test_unknown_token_not_found(cfg):
    with pytest.raises(NotMedia):
        FoldersSource().resolve("0" * 24)


# ------------------------------------------------------------- thumbnails

def test_photo_thumb(cfg, tree):
    media, _ = tree
    src = FoldersSource()
    src.connect({"path": str(media)})
    items = src.list(_rid(src, media)).items
    for entry in (items[0], items[2]):                        # JPEG and HEIC
        data, ctype = src.thumb_bytes(entry.id)
        assert ctype == "image/jpeg" and data.startswith(b"\xff\xd8\xff")
        from PIL import Image
        import io
        with Image.open(io.BytesIO(data)) as im:
            assert max(im.size) <= 512
    assert src.thumb_bytes(items[1].id) is None              # a film keeps the placeholder


def test_bad_photo_thumb_is_404(app, tree):
    media, _ = tree
    (media / "broken.jpg").write_bytes(b"not a jpeg")
    src = app.sources["folders"]
    src.connect({"path": str(media)})
    broken = next(e for e in src.list(_rid(src, media)).items if e.name == "broken.jpg")
    assert src.thumb_bytes(broken.id) is None
    status, _, d = _json(app.base_url, "GET", "/api/sources/folders/thumb/" + broken.id)
    assert status == 404
    good = next(e for e in src.list(_rid(src, media)).items if e.name == "Beach.JPG")
    import http.client
    conn = http.client.HTTPConnection(app.base_url.split("://", 1)[1], timeout=5)
    conn.request("GET", good.thumb)
    resp = conn.getresponse()
    body = resp.read()
    assert resp.status == 200 and resp.headers["Content-Type"] == "image/jpeg"
    assert resp.headers["X-Content-Type-Options"] == "nosniff" and body.startswith(b"\xff\xd8\xff")


# ------------------------------------------------------- this computer only

class _Lan:
    """Make every request come from the LAN while ``on`` (the server binds to 127.0.0.1 in tests)."""

    def __init__(self, monkeypatch):
        from castlib.server import Handler
        self.on = False
        orig = Handler.from_loopback
        monkeypatch.setattr(Handler, "from_loopback", lambda h: False if self.on else orig(h))


def _cast_folder_film(app, media):
    src = app.sources["folders"]
    _, _, st = _json(app.base_url, "POST", "/api/sources/folders/connect", {"path": str(media)})
    rid = next(r["id"] for r in st["detail"]["roots"] if r["name"] == "Media")
    _, _, listing = _json(app.base_url, "GET", "/api/sources/folders/list?path=" + rid)
    film = next(e for e in listing["items"] if e["kind"] == "video")
    return src, rid, film


def test_folders_refused_from_lan_address(app, tree, monkeypatch):
    media, _ = tree
    lan = _Lan(monkeypatch)
    _, rid, film = _cast_folder_film(app, media)
    lan.on = True
    for method, path, body in (("GET", "/api/sources/folders", None), ("GET", "/api/sources/folders/status", None),
                               ("GET", "/api/sources/folders/list?path=" + rid, None),
                               ("GET", "/api/sources/folders/thumb/" + film["id"], None),
                               ("POST", "/api/sources/folders/connect", {"path": str(media)}),
                               ("POST", "/api/sources/folders/remove", {"root": rid}),
                               ("POST", "/api/sources/folders/disconnect", {})):
        status, _, d = _json(app.base_url, method, path, body)
        assert status == 403 and d["error"]["code"] == "forbidden_host_only", path
    assert app.sources["folders"].status()["state"] == "connected"   # nothing happened
    status, _, d = _json(app.base_url, "GET", "/api/sources/onedrive/status")
    assert status == 200                                              # only Folders is host-only


def test_folders_cast_refused_from_lan(app, tree, monkeypatch):
    media, _ = tree
    lan = _Lan(monkeypatch)
    _, _, film = _cast_folder_film(app, media)
    lan.on = True
    for fid in (film["id"], "0" * 24):                        # known or not: the same 403, nothing resolved
        status, _, d = _json(app.base_url, "POST", "/api/cast", {"source": "folders", "id": fid})
        assert status == 403 and d["error"]["code"] == "forbidden_host_only"
        status, _, d = _json(app.base_url, "POST", "/api/show", {"items": [{"source": "folders", "id": fid}]})
        assert status == 403 and d["error"]["code"] == "forbidden_host_only"
    assert app.tv_fake.uris == []


def test_status_redacted_for_lan(app, tree, monkeypatch):
    media, _ = tree
    lan = _Lan(monkeypatch)
    _cast_folder_film(app, media)
    _, _, s = _json(app.base_url, "GET", "/api/status")
    assert s["sources"]["folders"]["state"] == "connected"
    lan.on = True
    _, _, s = _json(app.base_url, "GET", "/api/status")
    assert s["sources"]["folders"] == {"state": "host_only"}
    assert s["sources"]["onedrive"]["state"] == "disconnected"
    assert str(media) not in json.dumps(s)


def test_cast_summary_has_no_path_on_lan(app, tree, monkeypatch):
    media, _ = tree
    lan = _Lan(monkeypatch)
    _, _, film = _cast_folder_film(app, media)
    app.tv_fake.video_script = ["PLAYING"]
    status, _, d = _json(app.base_url, "POST", "/api/cast", {"source": "folders", "id": film["id"]})
    assert status == 202 and d["cast"]["id"] == film["id"]        # this computer sees the id
    wait_for(lambda: _json(app.base_url, "GET", "/api/status")[2]["cast"]["state"] == "playing")
    assert app.tv_fake.uris                                        # served from disk
    lan.on = True
    _, _, s = _json(app.base_url, "GET", "/api/status")
    assert s["cast"]["name"] == "clip" and s["cast"]["id"] is None and s["cast"]["source"] == "folders"
    dumped = json.dumps(s)
    assert str(media) not in dumped and film["id"] not in dumped
    status, _, d = _json(app.base_url, "POST", "/api/stop")
    assert status == 200 and d["cast"]["id"] is None and film["id"] not in json.dumps(d)


def test_lan_errors_redacted_unreadable_photo(app, tree, monkeypatch):
    media, _ = tree
    lan = _Lan(monkeypatch)
    src = app.sources["folders"]
    src.connect({"path": str(media)})
    photo = next(e for e in src.list(_rid(src, media)).items if e.name == "Beach.JPG")
    from castlib import photos
    from castlib.errors import NotMedia as NM

    def unreadable(item):                                 # as photos._fetch words a failed open, path and all
        raise NM("photo_unreadable", "Could not read %s: [Errno 13] Permission denied" % item.path,
                 source=item.source, item=item.id or item.source_id)
    monkeypatch.setattr(photos, "_fetch", unreadable)
    _json(app.base_url, "POST", "/api/cast", {"source": "folders", "id": photo.id})
    wait_for(lambda: any(e["code"] == "photo_unreadable" for e in app.errors.list()))
    _, _, mine = _json(app.base_url, "GET", "/api/errors")
    assert str(media) in json.dumps(mine)                 # this computer keeps the detail
    lan.on = True
    _, _, theirs = _json(app.base_url, "GET", "/api/errors")
    err = next(e for e in theirs["errors"] if e["source"] == "folders")
    assert err["code"] == "photo_unreadable" and err["hint"] is None and err["item"] is None
    assert err["message"].startswith("A Folders cast failed")
    _, _, s = _json(app.base_url, "GET", "/api/status")
    for dumped in (json.dumps(theirs), json.dumps(s)):
        assert str(media) not in dumped and photo.id not in dumped


def test_lan_errors_redacted_dts_hint(app, tree, monkeypatch):
    media, _ = tree
    lan = _Lan(monkeypatch)
    _, _, film = _cast_folder_film(app, media)
    from castlib import supervisor
    monkeypatch.setattr(supervisor, "check_codecs",
                        lambda path: (["dts"], 'ffmpeg -i "%s" -c:v copy -c:a eac3 out.mkv' % path))
    app.tv_fake.video_script = ["PLAYING"]
    _json(app.base_url, "POST", "/api/cast", {"source": "folders", "id": film["id"]})
    wait_for(lambda: any(e["code"] == "dts_audio" for e in app.errors.list()))
    lan.on = True
    _, _, theirs = _json(app.base_url, "GET", "/api/errors")
    err = next(e for e in theirs["errors"] if e["code"] == "dts_audio")
    assert err["hint"] is None and str(media) not in json.dumps(theirs)


def test_lan_show_redacted_mixed(app, tree, tmp_path, monkeypatch):
    media, _ = tree
    lan = _Lan(monkeypatch)
    src = app.sources["folders"]
    src.connect({"path": str(media)})
    photos_ = [e for e in src.list(_rid(src, media)).items if e.kind == "photo"]
    cli = tmp_path / "cli.jpg"
    cli.write_bytes(make.jpeg(64, 48))
    item = item_for_path(str(cli))
    app.local.remember(item)
    wanted = [{"source": "folders", "id": p.id} for p in photos_] + [{"source": "local", "id": item.source_id}]
    status, _, d = _json(app.base_url, "POST", "/api/show", {"items": wanted, "interval": 5})
    assert status == 202
    wait_for(lambda: app.show_now.current is not None and app.show_now.current.sent.is_set())
    lan.on = True
    _, _, s = _json(app.base_url, "GET", "/api/status")
    show = s["show"]
    assert [it["name"] for it in show["items"]] == ["Beach", "shelf", "cli"]
    assert [it["id"] for it in show["items"]] == [None, None, item.source_id]   # only Folders entries redacted
    assert show["current"]["id"] is None and show["next"]["id"] is None and show["next"]["name"] == "shelf"
    dumped = json.dumps(s)
    assert str(media) not in dumped and all(p.id not in dumped for p in photos_)


def test_lan_control_answers_redacted(app, tree, monkeypatch):
    media, _ = tree
    lan = _Lan(monkeypatch)
    src = app.sources["folders"]
    src.connect({"path": str(media)})
    ids = [e.id for e in src.list(_rid(src, media)).items if e.kind == "photo"]
    _json(app.base_url, "POST", "/api/show", {"items": [{"source": "folders", "id": i} for i in ids]})
    wait_for(lambda: app.show_now.current is not None and app.show_now.current.sent.is_set())
    lan.on = True                                         # the phone may still pause and stop the TV
    for control in ("pause", "resume", "next", "stop"):
        status, _, d = _json(app.base_url, "POST", "/api/show/" + control)
        assert status == 200 and all(i not in json.dumps(d) for i in ids), control
    status, _, d = _json(app.base_url, "POST", "/api/stop")
    assert status == 200 and all(i not in json.dumps(d) for i in ids)


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permissions")
def test_unreadable_folder_is_an_error_not_a_crash(cfg, tree):
    media, _ = tree
    locked = media / "Locked"
    locked.mkdir()
    src = FoldersSource()
    src.connect({"path": str(media)})
    os.chmod(locked, 0)
    try:
        if os.access(locked, os.R_OK):
            pytest.skip("running with permissions that ignore the mode")
        with pytest.raises(NotMedia) as e:
            src.list(_rid(src, media) + "/Locked")
        assert e.value.code == "folder_unreadable"
    finally:
        os.chmod(locked, 0o755)
