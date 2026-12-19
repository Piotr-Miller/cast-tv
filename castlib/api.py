"""The JSON surface the UI polls and drives.

Every route arrives here after the handler's Origin/Host check; the host-only
routes (``HOST_ONLY``) also need a loopback client address. Mutations
are POST; every answer carries an exact ``Content-Length`` (the handler's
``_json``); errors are ``{"error": {code, message, hint}}`` with a status
chosen from the error's class.
"""
from __future__ import annotations

import json
import os
import re
import sys
import traceback
import urllib.error
import urllib.parse
import urllib.request

from castlib import shortcut, window
from castlib.errors import AuthError, CastError, ConfigError, NotMedia, TVError, UpstreamError
from castlib.net import BEARER_SAFE

MAX_BODY = 1 << 20
MAX_SHOW_ITEMS = 500          # checked before the first resolve(), which from Phase 4 is an upstream call
THUMB_LIMIT = 8 * 1024 * 1024
THUMB_TYPES = ("image/jpeg", "image/png", "image/webp", "image/gif")   # raster only: SVG can script
THUMB_LOOSE = ("", "application/octet-stream", "binary/octet-stream")   # CDNs that do not name the type
SHOW_CONTROLS = ("pause", "resume", "next", "prev", "stop")
_SOURCE = re.compile(r"^/api/sources/([A-Za-z0-9_-]+)(?:/(status|connect|disconnect|list|thumb|pick|link|remove|choose))?(?:/(.+))?$")
SOURCE_EXTRAS = ("pick", "link", "remove", "choose")   # POST steps a source may offer beyond the contract (Google Photos, Folders)
HOST_ONLY = ("/api/window", "/api/quit", "/api/shortcut", "/api/ready")   # loopback only: a second launch, Quit, the menu entry, the Ready mark


LAN_ERROR = "A Folders cast failed; the details are in cast-tv on this computer."
LAN_ITEM_DETAIL = ("mime", "converted", "width", "height", "size", "progress")   # of an item summary: not for the LAN


def redact_for_lan(obj, host_only: set):
    """``obj`` as a client that is not this computer may see it: nothing of a host-only source.

    A host-only source's status becomes ``{"state": "host_only"}``; any item
    of it (a cast, a show's current, next and every queued item) keeps its
    source, name and kind, loses its id and the file's details
    (``LAN_ITEM_DETAIL``), and a cast keeps its playback state; any error of it keeps its code but gets a generic
    message and no hint or item, since messages and hints can carry paths
    (an unreadable photo, the DTS ffmpeg command). Everything else passes.
    """
    if isinstance(obj, list):
        return [redact_for_lan(v, host_only) for v in obj]
    if not isinstance(obj, dict):
        return obj
    out = {}
    for key, value in obj.items():
        if key == "sources" and isinstance(value, dict):
            out[key] = {name: ({"state": "host_only"} if name in host_only else redact_for_lan(v, host_only))
                        for name, v in value.items()}
        else:
            out[key] = redact_for_lan(value, host_only)
    if out.get("source") in host_only:
        if "code" in out and "message" in out:          # an error
            out.update(message=LAN_ERROR, hint=None, item=None)
        else:                                           # an item summary or a cast
            out["id"] = None
            for key in LAN_ITEM_DETAIL:
                out.pop(key, None)
    return out


class BadRequest(Exception):
    def __init__(self, message: str, code: str = "bad_request"):
        super().__init__(message)
        self.code = code


def status_for(err: CastError) -> int:
    if isinstance(err, AuthError):
        return 401
    if isinstance(err, NotMedia):
        return 404
    if isinstance(err, UpstreamError):
        return 502
    if isinstance(err, TVError):
        return 503
    if isinstance(err, ConfigError):
        return 400
    return 500


def dispatch(app, handler, path: str, query: str) -> None:
    host_only = app.host_only_sources()
    handler.lan_redact = None if handler.from_loopback() else (lambda obj: redact_for_lan(obj, host_only))
    try:
        _route(app, handler, handler.command, path, urllib.parse.parse_qs(query))
    except BadRequest as e:
        handler._drain()
        handler._json_error(400, e.code, str(e))
    except CastError as e:
        handler._drain()
        handler._json(status_for(e), {"error": e.as_dict()})
    except Exception as e:                       # never a traceback on the wire, never a hung connection
        traceback.print_exc(file=sys.stderr)
        handler._drain()
        handler._json_error(500, "internal", "cast-tv hit an internal error: %s" % e)


def _body(handler) -> dict:
    """The JSON object in a POST body (an empty body is ``{}``); marks the body consumed."""
    length = handler.headers.get("Content-Length", "")
    handler._drained = True
    if not length.isdigit():
        return {}
    n = int(length)
    if n > MAX_BODY:
        handler.close_connection = True
        raise BadRequest("The request body is too large.")
    raw = handler.rfile.read(n) if n else b""
    if not raw.strip():
        return {}
    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise BadRequest("The request body is not JSON.")
    if not isinstance(data, dict):
        raise BadRequest("The request body must be a JSON object.")
    return data


def _method(handler, method: str, allowed: tuple) -> bool:
    """False (after answering 405) when ``method`` is not one of ``allowed``; HEAD rides with GET."""
    if method == "HEAD":
        method = "GET"
    if method in allowed:
        return True
    handler._drain()
    handler._json(405, {"error": {"code": "method_not_allowed",
                                  "message": "Use %s here." % " or ".join(allowed),
                                  "hint": None}},
                  headers=[("Allow", ", ".join(allowed))])
    return False


def _route(app, handler, method: str, path: str, params: dict) -> None:
    path = path.rstrip("/") or "/api"
    if path == "/api/status":
        if _method(handler, method, ("GET",)):
            handler._drain()
            status = dict(app.status(), host=handler.from_loopback())
            if status["host"]:                   # local smoke tooling; no process metadata on the LAN
                status["instance"] = {"id": app.server.instance_id, "pid": os.getpid(), "parent_pid": os.getppid(),
                                      "ui_ready_at": app.ui_ready_at, "shown_at": app.shown_at}
            handler._json(200, status)
        return
    if path in HOST_ONLY:
        if _method(handler, method, ("POST",)) and handler._check_host_only():
            body = _body(handler)
            if path == "/api/shortcut":
                action = body.get("action")
                if action not in ("install", "remove"):
                    raise BadRequest('Give "action": "install" or "remove".')
                handler._json(200, shortcut.install() if action == "install" else shortcut.remove())
            elif path == "/api/window":
                handler._json(200, {"window": window.show()})
            elif path == "/api/ready":
                app.mark_ui_ready()
                handler._json(200, {"ok": True})
            else:
                if "instance" in body and body["instance"] != app.server.instance_id:
                    handler._json_error(409, "instance_changed", "This is a different cast-tv instance.")
                    return
                handler._json(200, {"ok": True})
                app.quit()                       # after the answer is written: the server goes down with it
        return
    if path == "/api/tv/discover":
        if _method(handler, method, ("POST",)):
            _body(handler)
            handler._json(200, {"tvs": app.discover(), "tv": app.public_tv(),
                                "interfaces": list(app.interfaces)})
        return
    if path == "/api/tv/select":
        if _method(handler, method, ("POST",)):
            body = _body(handler)
            handler._json(200, {"tv": app.select_tv(str(body.get("ip") or ""))})
        return
    if path == "/api/cast":
        if _method(handler, method, ("POST",)):
            body = _body(handler)
            if not _host_may_use(app, handler, [body.get("source")]):
                return
            item = app.resolve(_field(body, "source"), _field(body, "id"),
                               str(body.get("quality") or "auto"))
            cast = app.cast(item)
            handler._json(202, {"cast": cast.as_dict()})
        return
    if path == "/api/show":
        if _method(handler, method, ("POST",)):
            body = _body(handler)
            wanted = body.get("items")
            if not isinstance(wanted, list) or not wanted:
                raise BadRequest("Give a non-empty list of items.")
            if len(wanted) > MAX_SHOW_ITEMS:
                raise BadRequest("A show holds at most %d items." % MAX_SHOW_ITEMS, "show_too_large")
            if not _host_may_use(app, handler, [e.get("source") for e in wanted if isinstance(e, dict)]):
                return
            items = [app.resolve(_field(entry, "source"), _field(entry, "id"),
                                 str(entry.get("quality") or "auto"))
                     for entry in wanted if isinstance(entry, dict)]
            interval = body.get("interval")
            show = app.show(items, interval)
            handler._json(202, {"show": show.as_dict()})
        return
    if path.startswith("/api/show/"):
        control = path[len("/api/show/"):]
        if control not in SHOW_CONTROLS:
            handler._drain()
            handler._json_error(404, "not_found", "Not found.")
            return
        if _method(handler, method, ("POST",)):
            _body(handler)
            show = app.show_now
            if show is None:
                raise ConfigError("no_show", "No slideshow is running.")
            getattr(show, control)()
            handler._json(200, {"show": show.as_dict()})
        return
    if path == "/api/stop":
        if _method(handler, method, ("POST",)):
            _body(handler)
            app.stop()
            handler._json(200, {"cast": app.current.as_dict() if app.current else None,
                                "show": None})
        return
    if path == "/api/errors":
        if _method(handler, method, ("GET",)):
            handler._drain()
            handler._json(200, {"errors": app.errors.list(), "seq": app.errors.seq})
        return
    if path == "/api/settings":
        if not _method(handler, method, ("GET", "POST")):
            return
        if method == "POST":
            body = _body(handler)
            if "interval" in body:
                app.set_interval(body["interval"])
        else:
            handler._drain()
        handler._json(200, {"settings": app.settings.as_dict()})
        return
    m = _SOURCE.match(path)
    if m:
        _source_route(app, handler, method, m.group(1), m.group(2), m.group(3), params)
        return
    handler._drain()
    handler._json_error(404, "not_found", "Not found.")


def _host_may_use(app, handler, names) -> bool:
    """Before anything resolves: a host-only source named by a client that is not this computer gets 403."""
    if any(isinstance(n, str) and n in app.host_only_sources() for n in names):   # others: 400 from _field
        return handler._check_host_only()
    return True


def _field(body: dict, name: str) -> str:
    value = body.get(name)
    if not isinstance(value, str) or not value:
        raise BadRequest("Missing %r." % name)
    return value


def _source_route(app, handler, method, name, action, rest, params) -> None:
    if name == "local":
        handler._drain()
        handler._json_error(404, "not_found", "Not found.")   # CLI files are not browsable
        return
    src = app.source(name)
    if getattr(src, "host_only", False) and not handler._check_host_only():
        return                                # Folders: this computer only, every route
    if action == "thumb" and rest:
        if _method(handler, method, ("GET",)):
            handler._drain()
            _thumb(handler, src, rest)        # the dispatcher already unquoted the path once
        return
    if rest is not None:
        handler._drain()
        handler._json_error(404, "not_found", "Not found.")
        return
    if action in (None, "status"):
        if _method(handler, method, ("GET",)):
            handler._drain()
            handler._json(200, src.status())
        return
    if action == "connect":
        if _method(handler, method, ("POST",)):
            body = _body(handler)
            handler._json(200, src.connect(body))   # one dict: every key is data, none a parameter name
        return
    if action == "disconnect":
        if _method(handler, method, ("POST",)):
            _body(handler)
            src.disconnect()
            handler._json(200, src.status())
        return
    if action == "list":
        if _method(handler, method, ("GET",)):
            handler._drain()
            listing = src.list((params.get("path") or [None])[0], (params.get("page") or [None])[0])
            handler._json(200, listing.as_dict())
        return
    if action in SOURCE_EXTRAS:
        step = getattr(src, action, None)
        if not callable(step):
            handler._drain()
            handler._json_error(404, "not_found", "Not found.")   # this source has no such step
            return
        if _method(handler, method, ("POST",)):
            body = _body(handler)
            handler._json(200, step(body))
        return
    handler._drain()
    handler._json_error(404, "not_found", "Not found.")


def raster_type(data: bytes) -> str | None:
    """The MIME of a JPEG, PNG, WebP or GIF from its first bytes; ``None`` for anything else."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    return None


def _thumb(handler, src, source_id: str) -> None:
    """The image a source makes itself (``thumb_bytes``), else the one its fresh ``Upstream`` gives."""
    made = src.thumb_bytes(source_id) if hasattr(src, "thumb_bytes") else None   # Folders, film frames
    if made is not None:
        sniffed = raster_type(made[0])
        if sniffed is None:
            handler._json_error(404, "not_found", "No thumbnail.")
            return
        _send_image(handler, made[0], sniffed)
        return
    up = src.thumb(source_id)                # a Nextcloud photo keeps the server's preview
    if up is None:
        handler._json_error(404, "not_found", "No thumbnail.")
        return
    req = urllib.request.Request(up.url, headers={"User-Agent": "Mozilla/5.0", "Accept": "image/*,*/*"})
    for k, v in up.headers.items():
        req.add_header(k, v)
    try:
        with (up.opener or BEARER_SAFE).open(req, timeout=20) as resp:   # the bearer never leaves its host
            ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            data = resp.read(THUMB_LIMIT + 1) if ctype in THUMB_TYPES or ctype in THUMB_LOOSE else b""
    except urllib.error.HTTPError as e:
        handler._json_error(502, "thumb_refused", "The source answered %d for the thumbnail." % e.code)
        return
    except Exception as e:
        handler._json_error(502, "thumb_failed", "Could not fetch the thumbnail: %s" % e)
        return
    # Whatever it is, it must not become a same-origin document: HTML or SVG
    # served from /api would run in the UI's origin and pass the Origin check.
    # The declared type must be raster (or absent / octet-stream, as GoPro's
    # CDN labels its JPEGs), and the bytes must carry a raster signature; the
    # answer is typed from the signature, never from the upstream's word.
    sniffed = raster_type(data)
    if (ctype not in THUMB_TYPES and ctype not in THUMB_LOOSE) or sniffed is None:
        handler._json_error(502, "thumb_not_image",
                            "The source did not answer with a raster image (%s)." % (ctype or "no type"))
        return
    ctype = sniffed
    if len(data) > THUMB_LIMIT:
        handler._json_error(502, "thumb_too_large", "The thumbnail is unreasonably large.")
        return
    _send_image(handler, data, ctype)


def _send_image(handler, data: bytes, ctype: str) -> None:
    handler.send_response(200)
    handler.send_header("Content-Type", ctype)
    handler.send_header("Content-Length", str(len(data)))
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.send_header("Cache-Control", "private, max-age=3600")
    handler.end_headers()
    if handler.command != "HEAD":
        handler.wfile.write(data)
