"""Folders on this computer that the owner added: browsed and cast from this computer only.

The owner's rule (2026-11-24): only folders the owner adds, browsable only
from the window or a browser on localhost, never from the phone. This source
declares ``host_only``; the API refuses every Folders route, and casts and
shows naming it, to a client whose address is not loopback, and redacts
Folders items and errors in every answer to such a client (``api.redact_for_lan``).

Roots are stored by real path in ``folders.json`` under a short id (the first
hex digits of the SHA-256 of the normalised real path). A folder id in a
listing is ``<root id>`` or ``<root id>/<relative path>``; a file id is an
HMAC of the file's real path under a key made for this run, so the same file
keeps its id across refreshes and under overlapping roots, and no id carries
a path. Every lookup joins the relative path to its root, resolves symlinks,
and refuses anything whose real path is not the root or below it.

A film's tile shows a frame the app's frame maker grabs with the system's
ffmpeg (``castlib.frames``, S-19), from the file's real path checked again once
a grab slot is held; without ffmpeg the tile keeps its placeholder.
"""
from __future__ import annotations

import collections
import contextlib
import hashlib
import hmac
import io
import json
import os
import secrets
import stat
import threading
import time

from castlib import config, photos   # photos registers the HEIF opener with Pillow
from castlib.errors import ConfigError, NotMedia
from castlib.items import MediaItem
from castlib.media import MIME, is_allowed_photo, kind_of_extension
from castlib.sources.base import Entry, Folder, Listing

NAME = "folders"
FILE = "folders.json"
PAGE_SIZE = 200
SNAPSHOTS = 8
THUMB_SIZE = 512
THUMB_CACHE = 200
THUMB_READ_LIMIT = 200 * 1024 * 1024      # as photos.FETCH_LIMIT: larger photos keep the placeholder
ROOT_CRUMB = {"id": "", "name": "Folders"}


def _norm(path: str) -> str:
    return os.path.normcase(os.path.realpath(path))


def _version(st) -> str:
    """A file's version for the caches: nanosecond mtime and size, as ``photos.cache_key`` uses for files."""
    return "%d:%d" % (st.st_mtime_ns, st.st_size)


def _root_id(real: str) -> str:
    return hashlib.sha256(os.path.normcase(real).encode("utf-8", "surrogatepass")).hexdigest()[:12]


def _inside(real: str, root_real: str) -> bool:
    a, b = os.path.normcase(real), os.path.normcase(root_real)
    try:
        return os.path.commonpath([a, b]) == b
    except ValueError:                      # different drives on Windows
        return False


def _hidden(entry) -> bool:
    if entry.name.startswith("."):
        return True
    attrs = getattr(entry.stat(follow_symlinks=False), "st_file_attributes", 0)
    return bool(attrs & getattr(stat, "FILE_ATTRIBUTE_HIDDEN", 0))


def _castable(name: str):
    """``(kind, mime)`` for a film or a photo the TV is sent, else ``None``."""
    ext = os.path.splitext(name)[1].lower()
    kind = kind_of_extension(ext)
    mime = MIME.get(ext)
    if kind == "video":
        return kind, mime
    if kind == "photo" and is_allowed_photo(mime):
        return kind, mime
    return None


def _bad_rel(rel: str) -> bool:
    if rel.startswith(("/", "\\")) or "\\" in rel:
        return True
    if any(ord(c) < 32 or ord(c) == 127 for c in rel):
        return True
    return any(seg in ("", ".", "..") for seg in rel.split("/"))


def _frame_key(real: str) -> str:
    """A film's identity for its frame: the normalised real path (the frame maker hashes it, never stores it)."""
    return os.path.normcase(real)


class FoldersSource:
    name = NAME
    host_only = True
    frames = None                           # the app's FrameMaker: film tiles get a frame cast-tv makes

    def __init__(self):
        self._lock = threading.Lock()
        self._key = secrets.token_bytes(32)                         # this run's file-id key
        self._files: dict[str, tuple[str, str, str]] = {}           # token -> (real path, kind, mime)
        self._snapshots: collections.OrderedDict = collections.OrderedDict()
        self._thumbs: collections.OrderedDict = collections.OrderedDict()
        self._roots = self._load()
        self._chooser = None                                        # tests: a stand-in for the window's dialog

    # ------------------------------------------------------------ storage
    def _path(self) -> str:
        return os.path.join(config.config_dir(), FILE)

    def _load(self) -> list[dict]:
        try:
            with open(self._path(), encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return []
        roots = data.get("roots") if isinstance(data, dict) else None
        out = []
        for r in roots or []:
            if isinstance(r, dict) and isinstance(r.get("path"), str) and isinstance(r.get("id"), str):
                out.append({"id": r["id"], "path": r["path"],
                            "name": r.get("name") or os.path.basename(r["path"]) or r["path"]})
        return out

    def _save(self, roots: list[dict]) -> None:
        """Write ``roots``; the caller publishes them in memory only after this returns."""
        config.write_json(self._path(), {"version": 1, "roots": roots})

    def _root(self, root_id: str) -> dict | None:
        for r in self._roots:
            if r["id"] == root_id:
                return r
        return None

    def _forget_cached(self) -> None:
        self._snapshots.clear()
        self._thumbs.clear()

    # --------------------------------------------------------- the contract
    def status(self) -> dict:
        with self._lock:
            roots = [{"id": r["id"], "name": r["name"], "path": r["path"],
                      "missing": not os.path.isdir(r["path"])} for r in self._roots]
        return {"state": "connected" if roots else "disconnected", "detail": {"roots": roots}}

    def connect(self, params: dict) -> dict:
        """Add the folder at ``params["path"]``: absolute, existing, a directory, not added already."""
        raw = params.get("path") if isinstance(params, dict) else None
        if not isinstance(raw, str) or not raw.strip():
            raise ConfigError("bad_path", "Type the full path of a folder on this computer.", source=NAME)
        raw = os.path.expanduser(raw.strip().strip('"'))
        if "\x00" in raw or not os.path.isabs(raw):
            raise ConfigError("bad_path", "Give the folder's full path (it starts with / or a drive letter).",
                              source=NAME)
        real = os.path.realpath(raw)
        if not os.path.isdir(real):
            raise ConfigError("not_a_folder", "%s is not a folder on this computer." % raw, source=NAME)
        rid = _root_id(real)
        with self._lock:
            if self._root(rid) is not None:
                raise ConfigError("already_added", "%s is already in the list." % real, source=NAME)
            roots = self._roots + [{"id": rid, "path": real,
                                    "name": os.path.basename(real.rstrip("/\\")) or real}]
            self._save(roots)
            self._roots = roots
        return self.status()

    def choose(self, params: dict) -> dict:
        """Open the system folder dialog over the window and add the folder chosen: ``{added, status}``.

        ``added`` is the new root, or ``None`` when the dialog was cancelled.
        The dialog comes from ``castlib.window`` unless a test sets ``_chooser``.
        """
        chooser = self._chooser
        if chooser is None:
            from castlib import window
            chooser = window.choose_folder
        path = chooser()
        if not path:
            return {"added": None, "status": self.status()}
        st = self.connect({"path": path})
        rid = _root_id(os.path.realpath(path))
        added = next((r for r in st["detail"]["roots"] if r["id"] == rid), None)
        return {"added": added, "status": st}

    def remove(self, params: dict) -> dict:
        rid = params.get("root") if isinstance(params, dict) else None
        with self._lock:
            roots = [r for r in self._roots if r["id"] != rid]
            if len(roots) == len(self._roots):
                raise NotMedia("not_found", "That folder is not in the list.", source=NAME)
            self._save(roots)
            self._roots = roots
            self._forget_cached()
        return self.status()

    def disconnect(self) -> None:
        with self._lock:
            self._save([])
            self._roots = []
            self._forget_cached()
        if self.frames is not None:
            self.frames.clear(NAME)          # last: a thumb request checked before this grabs nothing

    # ------------------------------------------------------------ listing
    def _locate(self, path: str) -> tuple[dict, str, str]:
        """``(root, rel, real dir)`` for a folder id, or ``NotMedia``."""
        rid, _, rel = path.partition("/")
        if rel and _bad_rel(rel):
            raise NotMedia("bad_path", "That is not a folder in the list.", source=NAME)
        with self._lock:
            root = self._root(rid)
        if root is None:
            raise NotMedia("not_found", "That folder is not in the list.", source=NAME)
        real = os.path.realpath(os.path.join(root["path"], *rel.split("/")) if rel else root["path"])
        if not _inside(real, root["path"]) or not os.path.isdir(real):
            raise NotMedia("not_found", "%s is not there any more." % (rel or root["name"]), source=NAME)
        return root, rel, real

    def _token(self, real: str) -> str:
        return hmac.new(self._key, os.path.normcase(real).encode("utf-8", "surrogatepass"),
                        hashlib.sha256).hexdigest()[:24]

    def _snapshot(self, root: dict, rel: str, real: str):
        folders, files = [], []
        try:
            entries = list(os.scandir(real))
        except OSError as e:
            raise NotMedia("folder_unreadable", "Could not read %s: %s" % (rel or root["name"], e.strerror),
                           source=NAME)
        for e in entries:
            try:
                if _hidden(e):
                    continue
                target = os.path.realpath(e.path)
                if not _inside(target, root["path"]):        # a symlink out of the added folder
                    continue
                if os.path.isdir(target):
                    folders.append((e.name, root["id"] + "/" + (rel + "/" if rel else "") + e.name))
                    continue
                cast = _castable(e.name)
                if cast is None or not os.path.isfile(target):
                    continue
                st = os.stat(target)
            except OSError:
                continue
            token = self._token(target)
            with self._lock:
                self._files[token] = (target, cast[0], cast[1])
            files.append(_File(token=token, name=e.name, kind=cast[0], mime=cast[1], size=st.st_size,
                               mtime=st.st_mtime, version=_version(st), real=target))
        folders.sort(key=lambda f: f[0].casefold())
        files.sort(key=lambda f: f.name.casefold())
        return [Folder(id=fid, name=name) for name, fid in folders], files

    def _entry(self, f: "_File") -> Entry:
        """A file's tile, made when its page is returned: a frame URL carries the retry round as it is now."""
        thumb = None
        if f.kind == "photo":                   # the version in the URL: an edited photo is fetched again
            thumb = "/api/sources/%s/thumb/%s?v=%s" % (NAME, f.token, f.version.replace(":", "-"))
        elif self.frames is not None and self.frames.available():
            thumb = "/api/sources/%s/thumb/%s?v=%s" % (NAME, f.token, f.version.replace(":", "-"))
            rounds = self.frames.retry_round(NAME, _frame_key(f.real), f.version)
            if rounds:                          # a grab that timed out may be tried again: a new URL
                thumb += "&r=%d" % rounds
        return Entry(source=NAME, id=f.token, name=f.name, kind=f.kind, size=f.size,
                     date=time.strftime("%Y-%m-%d", time.localtime(f.mtime)), mime=f.mime, thumb=thumb)

    def _crumbs(self, root: dict, rel: str) -> list:
        crumbs = [dict(ROOT_CRUMB), {"id": root["id"], "name": root["name"]}]
        acc = ""
        for seg in rel.split("/") if rel else []:
            acc = acc + "/" + seg if acc else seg
            crumbs.append({"id": root["id"] + "/" + acc, "name": seg})
        return crumbs

    def list(self, path: str | None = None, page: str | None = None) -> Listing:
        if not path:
            with self._lock:
                roots = list(self._roots)
            return Listing(folders=[Folder(id=r["id"], name=r["name"]) for r in roots], crumbs=[dict(ROOT_CRUMB)])
        offset = 0
        if page:
            if not page.isdigit():
                raise NotMedia("bad_page", "That page does not exist.", source=NAME)
            offset = int(page)
        root, rel, real = self._locate(path)
        with self._lock:
            snap = self._snapshots.get(path) if offset else None
        if snap is None:
            snap = self._snapshot(root, rel, real)
            with self._lock:
                self._snapshots[path] = snap
                self._snapshots.move_to_end(path)
                while len(self._snapshots) > SNAPSHOTS:
                    self._snapshots.popitem(last=False)
        folders, files = snap               # one ordered list, folders first, paged as a whole
        end = offset + PAGE_SIZE
        nxt = str(end) if end < len(folders) + len(files) else None
        # each page's tiles are made now: a film whose failed grab expired since
        # the snapshot gets its new URL on a later page too
        chunk = [self._entry(f) for f in files[max(0, offset - len(folders)):max(0, end - len(folders))]]
        if self.frames is not None and any(e.kind == "video" for e in chunk):
            self.frames.note_film_listed()  # without ffmpeg, Diagnostics says once how to get it
        return Listing(items=chunk, folders=folders[offset:end], next=nxt, crumbs=self._crumbs(root, rel))

    # ------------------------------------------------------------- casting
    def _checked(self, token: str):
        """``(real path, kind, mime, stat)`` of a listed file, checked again now, just before it is read.

        Every read goes through here (a cast and a thumbnail): the file must
        still be a regular file whose real path is the one listed and lies in
        an added folder, so a file swapped for a link out of the folder after
        the listing is refused. A swap between this check and the open is
        not covered; it needs write access to the owner's folder already.
        """
        with self._lock:
            known = self._files.get(token)
            roots = [r["path"] for r in self._roots]
        if known is None or not any(_inside(known[0], r) for r in roots):
            raise NotMedia("not_found", "That file is not in an added folder.", source=NAME, item=token)
        real = known[0]
        gone = NotMedia("not_found", "%s is not there any more." % os.path.basename(real), source=NAME, item=token)
        try:
            st = os.stat(real)
        except OSError:
            raise gone
        if not stat.S_ISREG(st.st_mode) or _norm(real) != os.path.normcase(real):
            raise gone
        return real, known[1], known[2], st

    def resolve(self, source_id: str, quality: str = "auto") -> MediaItem:
        real, kind, mime, st = self._checked(source_id)
        return MediaItem(kind=kind, title=os.path.splitext(os.path.basename(real))[0], mime=mime, source=NAME,
                         source_id=source_id, path=real, size=st.st_size, version=_version(st))

    def thumb(self, source_id: str):
        return None                         # thumbnails come as bytes: thumb_bytes

    @contextlib.contextmanager
    def _film_input(self, source_id: str, real: str, version: str):
        """The film's real path for ffmpeg, checked again now that a grab slot is held.

        Refuses (``NotMedia``) when its folder was removed, the file swapped for a
        link out, or it changed since the frame's version was read.
        """
        now, kind, _, st = self._checked(source_id)
        if kind != "video" or now != real or _version(st) != version:
            raise NotMedia("not_found", "%s changed." % os.path.basename(real), source=NAME, item=source_id)
        yield now

    def thumb_bytes(self, source_id: str) -> tuple[bytes, str] | None:
        """A JPEG of at most ``THUMB_SIZE`` px: a photo's, or a film's frame; ``None`` when there is none.

        A film's frame comes from the frame maker, cached or grabbed from the
        real path: the file is checked here, so a cached frame is served only
        for a file still in an added folder, unswapped and at the version the
        frame was made of, and checked again once a grab slot is held.
        """
        frames = self.frames
        # the maker's generation before this source's own check: Remove all
        # folders after the check moves it on (disconnect() clears the frames
        # last), so a request checked before it neither grabs nor leaves a failure
        frames_gen = frames.generation(NAME) if frames is not None else None
        try:
            real, kind, _, st = self._checked(source_id)
        except NotMedia:
            return None
        if kind == "video":
            if frames is None:
                return None
            version = _version(st)
            data = frames.frame(NAME, _frame_key(real), version, lambda: self._film_input(source_id, real, version),
                                generation=frames_gen)
            return (data, "image/jpeg") if data is not None else None
        if kind != "photo":
            return None
        key = (source_id, _version(st))         # an edited photo at the same path is made again
        with self._lock:
            hit = self._thumbs.get(key)
            if hit is not None:
                self._thumbs.move_to_end(key)
                return hit, "image/jpeg"
        try:
            if st.st_size > THUMB_READ_LIMIT:
                return None
            with photos.Image.open(real) as im:
                im = photos.ImageOps.exif_transpose(im)
                im.thumbnail((THUMB_SIZE, THUMB_SIZE))
                buf = io.BytesIO()
                im.convert("RGB").save(buf, "JPEG", quality=85)
        except Exception:
            return None
        data = buf.getvalue()
        with self._lock:
            self._thumbs[key] = data
            while len(self._thumbs) > THUMB_CACHE:
                self._thumbs.popitem(last=False)
        return data, "image/jpeg"


class _File:
    """A listed file as the folder snapshot keeps it; its tile is made per page (``FoldersSource._entry``)."""
    __slots__ = ("token", "name", "kind", "mime", "size", "mtime", "version", "real")

    def __init__(self, token, name, kind, mime, size, mtime, version, real):
        self.token, self.name, self.kind, self.mime = token, name, kind, mime
        self.size, self.mtime, self.version, self.real = size, mtime, version, real
