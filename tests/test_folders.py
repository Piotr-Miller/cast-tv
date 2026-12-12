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
from tests.conftest import request, wait_for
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


def _in_json(path):
    """``path`` as it appears inside JSON text (Windows backslashes doubled)."""
    return json.dumps(str(path))[1:-1]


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
    assert photo.thumb.startswith("/api/sources/folders/thumb/" + photo.id + "?v=") and listing.items[1].thumb is None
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


def test_paging_counts_folders(cfg, tmp_path):
    """Folders first, then files, 200 per page as one list: a page of tiles is not unbounded (impl review F5)."""
    big = tmp_path / "Big"
    big.mkdir()
    for i in range(PAGE_SIZE - 50):
        (big / ("d%03d" % i)).mkdir()
    for i in range(100):
        (big / ("f%03d.mp4" % i)).write_bytes(b"\0")
    src = FoldersSource()
    src.connect({"path": str(big)})
    rid = _rid(src, big)
    first = src.list(rid)
    assert len(first.folders) == PAGE_SIZE - 50 and len(first.items) == 50 and first.next == str(PAGE_SIZE)
    second = src.list(rid, first.next)
    assert second.folders == [] and [e.name for e in second.items] == ["f%03d.mp4" % i for i in range(50, 100)]
    assert second.next is None
    many = tmp_path / "Many"
    many.mkdir()
    for i in range(PAGE_SIZE + 3):
        (many / ("d%03d" % i)).mkdir()
    (many / "z.mp4").write_bytes(b"\0")
    src.connect({"path": str(many)})
    rid = _rid(src, many)
    first = src.list(rid)
    assert len(first.folders) == PAGE_SIZE and first.items == [] and first.next == str(PAGE_SIZE)
    second = src.list(rid, first.next)
    assert len(second.folders) == 3 and [e.name for e in second.items] == ["z.mp4"] and second.next is None


@pytest.mark.parametrize("step", ["connect", "remove", "disconnect"])
def test_failed_write_changes_nothing(cfg, tree, monkeypatch, step):
    """A write that fails leaves the list in memory and on disk as it was (impl review F2)."""
    media, _ = tree
    src = FoldersSource()
    src.connect({"path": str(media)})
    before = src.status()

    def full_disk(path, data):
        raise OSError(28, "No space left on device")
    write_json = config.write_json
    monkeypatch.setattr(config, "write_json", full_disk)
    with pytest.raises(OSError):
        if step == "connect":
            src.connect({"path": str(media / "Trips")})
        elif step == "remove":
            src.remove({"root": _rid(src, media)})
        else:
            src.disconnect()
    monkeypatch.setattr(config, "write_json", write_json)
    assert src.status() == before and FoldersSource().status() == before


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


def test_file_swapped_for_link_out_refused(cfg, tree):
    """A listed photo replaced by a link out of the folder: no thumbnail and no cast (impl review F1)."""
    media, outside = tree
    (outside / "private.jpg").write_bytes(make.jpeg(64, 48))
    src = FoldersSource()
    src.connect({"path": str(media)})
    beach = next(e for e in src.list(_rid(src, media)).items if e.name == "Beach.JPG")
    os.remove(media / "Beach.JPG")
    _symlink(outside / "private.jpg", media / "Beach.JPG")
    assert src.thumb_bytes(beach.id) is None
    with pytest.raises(NotMedia) as e:
        src.resolve(beach.id)
    assert e.value.code == "not_found"


def test_edited_photo_gets_a_new_thumb(cfg, tree):
    """Same path, same token, new content: a new thumbnail, a new thumb URL, a new version (impl review F6)."""
    media, _ = tree
    src = FoldersSource()
    src.connect({"path": str(media)})
    rid = _rid(src, media)
    old = next(e for e in src.list(rid).items if e.name == "Beach.JPG")
    old_bytes, _ = src.thumb_bytes(old.id)
    old_version = src.resolve(old.id).version
    path = media / "Beach.JPG"
    st = os.stat(path)
    path.write_bytes(make.jpeg(300, 900))
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 1000))   # within the same second
    new = next(e for e in src.list(rid).items if e.name == "Beach.JPG")
    assert new.id == old.id and new.thumb != old.thumb
    new_bytes, _ = src.thumb_bytes(new.id)
    assert new_bytes != old_bytes and src.resolve(new.id).version != old_version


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


def test_choose_adds_the_folder(cfg, tree):
    """The dialog's folder is added; a cancelled dialog adds nothing; no window is an error the UI shows."""
    media, _ = tree
    src = FoldersSource()
    picks = [str(media), None]
    src._chooser = lambda: picks.pop(0)
    d = src.choose({})
    assert d["added"]["name"] == "Media" and d["added"]["path"] == os.path.realpath(media)
    assert d["status"]["state"] == "connected"
    d = src.choose({})
    assert d["added"] is None and len(d["status"]["detail"]["roots"]) == 1

    def no_window():
        raise ConfigError("no_window", "The folder dialog opens in the cast-tv window; type the path instead.")
    src._chooser = no_window
    with pytest.raises(ConfigError) as e:
        src.choose({})
    assert e.value.code == "no_window"


def test_choose_without_a_window_answers_no_window(app):
    """Over HTTP, with no cast-tv window in this process: the error, not a crash."""
    status, _, d = _json(app.base_url, "POST", "/api/sources/folders/choose", {})
    assert status == 400 and d["error"]["code"] == "no_window"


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
                               ("POST", "/api/sources/folders/choose", {}),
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
    assert _in_json(media) not in json.dumps(s)


def test_cast_summary_has_no_path_on_lan(app, tree, monkeypatch):
    media, _ = tree
    lan = _Lan(monkeypatch)
    _, _, film = _cast_folder_film(app, media)
    app.tv_fake.video_script = ["PLAYING"]
    status, _, d = _json(app.base_url, "POST", "/api/cast", {"source": "folders", "id": film["id"]})
    assert status == 202 and d["cast"]["id"] == film["id"]        # this computer sees the id
    wait_for(lambda: _json(app.base_url, "GET", "/api/status")[2]["cast"]["state"] == "playing")
    assert app.tv_fake.uris                                        # served from disk
    uri = app.tv_fake.uris[-1]
    s206, _, part, _ = request(app.base_url, "GET", uri[uri.index("/m/"):], {"Range": "bytes=10-19"})
    assert s206 == 206 and part == (media / "clip.mp4").read_bytes()[10:20]
    lan.on = True
    _, _, s = _json(app.base_url, "GET", "/api/status")
    assert s["cast"]["name"] == "clip" and s["cast"]["id"] is None and s["cast"]["source"] == "folders"
    assert s["cast"]["state"] == "playing" and not {"size", "mime", "width", "height"} & set(s["cast"])
    dumped = json.dumps(s)
    assert _in_json(media) not in dumped and film["id"] not in dumped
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
    assert _in_json(media) in json.dumps(mine)                 # this computer keeps the detail
    lan.on = True
    _, _, theirs = _json(app.base_url, "GET", "/api/errors")
    err = next(e for e in theirs["errors"] if e["source"] == "folders")
    assert err["code"] == "photo_unreadable" and err["hint"] is None and err["item"] is None
    assert err["message"].startswith("A Folders cast failed")
    _, _, s = _json(app.base_url, "GET", "/api/status")
    for dumped in (json.dumps(theirs), json.dumps(s)):
        assert _in_json(media) not in dumped and photo.id not in dumped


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
    assert err["hint"] is None and _in_json(media) not in json.dumps(theirs)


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
    wanted = [{"source": "folders", "id": photos_[0].id}, {"source": "local", "id": item.source_id},
              {"source": "folders", "id": photos_[1].id}]               # a Folders item beyond next
    status, _, d = _json(app.base_url, "POST", "/api/show", {"items": wanted, "interval": 5})
    assert status == 202
    wait_for(lambda: app.show_now.current is not None and app.show_now.current.sent.is_set())
    lan.on = True
    _, _, s = _json(app.base_url, "GET", "/api/status")
    show = s["show"]
    assert [it["name"] for it in show["items"]] == ["Beach", "cli", "shelf"]
    assert [it["id"] for it in show["items"]] == [None, item.source_id, None]   # only Folders entries redacted
    for it in (show["items"][0], show["items"][2], show["current"]):          # name and kind, nothing else
        assert set(it) == {"source", "id", "name", "kind"}, it
    assert show["items"][1]["size"] and show["next"]["id"] == item.source_id   # other sources keep it all
    dumped = json.dumps(s)
    assert _in_json(media) not in dumped and all(p.id not in dumped for p in photos_)


def test_malformed_source_is_400(app):
    """A source that is not a string is a bad request, not a crash, in a cast and a show (impl review F3)."""
    for bad in ({"a": 1}, ["folders"], 7):
        status, _, d = _json(app.base_url, "POST", "/api/cast", {"source": bad, "id": "x"})
        assert status == 400, bad
        status, _, d = _json(app.base_url, "POST", "/api/show", {"items": [{"source": bad, "id": "x"}]})
        assert status == 400, bad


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
