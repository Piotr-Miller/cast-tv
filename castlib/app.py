"""Everything the handler threads share: the one playback owner, the TV, the sources.

``App`` owns the registry-backed server, the selected renderer, the current
``Cast`` or ``Show``, the single-worker playback executor that orders
concurrent requests, the error ring buffer and the settings file. The CLI
uses it for a one-shot cast and for a slideshow; the UI drives it over
``/api``.
"""
from __future__ import annotations

import collections
import contextlib
import errno
import ipaddress
import json
import os
import signal
import sys
import threading
import time
import urllib.request
import webbrowser
from concurrent.futures import ThreadPoolExecutor

from castlib import __version__, config, dlna, downloads, frames, photos, shortcut, window
from castlib.discovery import control_urls, discover, lan_interfaces, local_ip, renderer_name, stale_addresses
from castlib.dlna import AVT
from castlib.errors import CastError, ConfigError, NotMedia, TVError
from castlib.platform import FirewallPolicy, StayAwake, firewall_advice, firewall_blocked, firewall_hint
from castlib.server import Server
from castlib.sources.gphotos import GPhotosSource
from castlib.sources.folders import FoldersSource
from castlib.sources.gopro import GoProSource
from castlib.sources.local import LocalSource
from castlib.sources.onedrive import OneDriveSource
from castlib.sources.nextcloud import NextcloudSource
from castlib.supervisor import Cast, Show

APP_NAME = "cast-tv"
EVICT_IDLE = 60.0          # seconds a retired item goes unrequested before it is dropped
EVICT_EVERY = 10.0
TV_WATCH_EVERY = 15.0      # idle liveness check of the selected TV
INTERVAL_DEFAULT = 8
INTERVAL_MIN, INTERVAL_MAX = 2, 600
# a port in use: EADDRINUSE on POSIX; Windows sockets report WSAEADDRINUSE (10048)
ADDR_IN_USE = {errno.EADDRINUSE, getattr(errno, "WSAEADDRINUSE", 10048)}
MAIN_WAIT_STEP = 0.05      # seconds main_wait sleeps between looks at the flag
ENDS_HINT = "Ctrl+C ends it (playback stops on the TV too)"


def _term(signum, frame):
    raise KeyboardInterrupt


def end_on_sigterm(on_end=None) -> None:
    """A plain ``kill`` ends the process the way Ctrl+C does, from the main thread only.

    The TV is stopped and every source closed (Google Photos deletes its picker
    sessions); neither ``close()`` nor ``atexit`` would run on the default
    SIGTERM disposition. Installing it again is harmless. In window mode the
    main thread sits in the GUI loop, where a ``KeyboardInterrupt`` is lost
    (PySide6 swallows it inside a slot): ``on_end`` - the window's
    ``destroy`` - is called instead, and the GUI loop's return stops the TV.
    """
    if threading.current_thread() is not threading.main_thread():
        return
    handler = _term if on_end is None else (lambda signum, frame: on_end())
    try:
        signal.signal(signal.SIGTERM, handler)
    except (ValueError, OSError):
        pass


def main_wait(event: threading.Event, timeout: float, sleep=time.sleep) -> bool:
    """``event.wait(timeout)`` for the main thread, where Ctrl+C and SIGTERM arrive.

    A ``KeyboardInterrupt`` raised inside ``Event.wait`` can leave the Event's
    internal lock held; the ``set()`` in ``close()`` then waits forever (CI saw
    "Stopped." and no exit). This sleeps in short steps and reads the flag,
    which takes no lock.
    """
    deadline = time.monotonic() + timeout
    while not event.is_set():
        left = deadline - time.monotonic()
        if left <= 0:
            return False
        sleep(min(left, MAIN_WAIT_STEP))
    return True


class AlreadyRunning(Exception):
    """Another cast-tv already holds the port; ``url`` is its UI."""

    def __init__(self, url: str):
        super().__init__(url)
        self.url = url


class ErrorRing:
    """The last N errors, oldest first, each with a sequence number."""

    def __init__(self, size: int = 50):
        self._items: collections.deque = collections.deque(maxlen=size)
        self._n = 0
        self._lock = threading.Lock()

    def push(self, err: CastError) -> dict:
        with self._lock:
            self._n += 1
            entry = dict(err.as_dict(), n=self._n)
            self._items.append(entry)
            return entry

    def list(self) -> list[dict]:
        with self._lock:
            return list(self._items)

    def __len__(self) -> int:
        with self._lock:
            return len(self._items)

    @property
    def seq(self) -> int:
        """Sequence number of the newest error; grows past the ring's size, unlike ``len``."""
        with self._lock:
            return self._n


class Settings:
    """``config_dir()/settings.json``: the slideshow interval and the chosen TV."""

    def __init__(self, path: str | None = None):
        self.path = path or os.path.join(config.config_dir(), "settings.json")
        self.data = {"interval": INTERVAL_DEFAULT, "tv": None}
        self._lock = threading.Lock()
        try:
            with open(self.path, encoding="utf-8") as fh:
                stored = json.load(fh)
            if isinstance(stored, dict):
                self.data.update(stored)
        except (OSError, ValueError):
            pass
        if not valid_interval(self.data.get("interval")):
            self.data["interval"] = INTERVAL_DEFAULT

    def get(self, key, default=None):
        with self._lock:
            return self.data.get(key, default)

    def set(self, key, value) -> None:
        with self._lock:
            self.data[key] = value
            snapshot = dict(self.data)
        try:
            config.write_json(self.path, snapshot)
        except OSError:
            pass                                    # a read-only config dir loses nothing but memory

    def as_dict(self) -> dict:
        with self._lock:
            return dict(self.data)


def valid_interval(value) -> bool:
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and INTERVAL_MIN <= value <= INTERVAL_MAX)


class App:
    def __init__(self, server: Server, debug: bool = False):
        self.server = server
        server.app = self
        self.registry = server.registry
        photos.attach(self.registry)
        downloads.attach(self.registry)
        config.sweep_stale_video_dirs()    # what a killed run left under /var/tmp
        self.debug = debug
        self.codec_check = True            # ffprobe local videos for DTS before casting
        self.tv: dict | None = None        # {ip, name, avt, state}
        self.tvs: list[dict] = []
        self.interfaces: list[dict] = []   # where the last discovery looked: [{name, ip, responses}]
        self.discovering = False
        self.lock = threading.RLock()
        self.generation = 0
        self.owner = None                  # the current Cast or Show
        self.current: Cast | None = None   # the cast most recently put on the TV
        self.errors = ErrorRing(50)
        self.settings = Settings()
        self.local = LocalSource()
        self.sources: dict = {"gopro": GoProSource(), "onedrive": OneDriveSource(),
                              "gphotos": GPhotosSource(), "nextcloud": NextcloudSource(),
                              "folders": FoldersSource()}   # name -> Source
        for src in self.sources.values():
            if hasattr(src, "report"):          # a source's own refusal lands in Diagnostics (GoPro's first 401)
                src.report = self.errors.push
        self.frames = frames.FrameMaker(config.cache_dir(), self.errors.push)   # film tiles' frames (S-19)
        for name in ("nextcloud", "folders"):
            self.sources[name].frames = self.frames
        self.sources["nextcloud"].media_url_for = self.frame_url
        self.stay_awake = StayAwake()
        self.addresses: list[str] = []
        self.started_at = time.time()
        self.ui_ready_at: float | None = None   # the page's first Ready mark (s16 startup_time.py), wall clock
        self.shown_at: float | None = None      # when the cast-tv window came on screen, wall clock
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="playback")
        self._closed = threading.Event()
        self._threads: list[threading.Thread] = []
        self._shutdown_lock = threading.Lock()
        self._shutdown: threading.Thread | None = None   # the one stop-and-close, whoever asked first
        self._shut_down = threading.Event()
        self._shutdown_deadline: float | None = None
        self._close_started = False
        self._close_done = threading.Event()

    # ------------------------------------------------------------ lifecycle
    @classmethod
    def start(cls, port: int, tv: str | None = None, debug: bool = False,
              browser: bool = True, out=None, *, open_ui: bool | None = None,
              ends: str | None = ENDS_HINT) -> "App":
        """Bind first, then discover in the background, print the addresses, open the browser.

        ``browser`` lets the Google consent open a tab on this machine (off with
        ``--no-browser``); ``open_ui`` opens the UI itself in a tab, and follows
        ``browser`` when not given - the cast-tv window turns it off and keeps
        the consent. ``ends`` is the line that says how to end it; ``None``
        leaves it to the caller (the window says it once it shows).

        Raises ``AlreadyRunning`` when another cast-tv answers on the port, and
        ``OSError`` when the port is held by something else. A Ctrl+C (or SIGTERM)
        once ``serve()`` has returned stops and closes the app; between the bind and
        that point only the socket is closed. Ordinary startup failures use the same
        cleanup before propagating to the CLI's error reporter.
        """
        if open_ui is None:
            open_ui = browser
        out = out or sys.stdout
        try:
            server = Server(("0.0.0.0", port))
        except OSError as e:
            if e.errno in ADDR_IN_USE:
                url = "http://127.0.0.1:%d/ui/" % port
                if _is_cast_tv("http://127.0.0.1:%d/api/status" % port):
                    raise AlreadyRunning(url)
            raise
        running = None                   # the app, once its HTTP loop runs: close() waits for that loop
        try:
            end_on_sigterm()             # before the first line: whoever reads it may send a kill
            app = cls(server, debug=debug)
            app.sources["gphotos"].open_browser = browser   # the Google consent opens a tab on this machine, unless --no-browser
            app.serve()
            running = app
            stale = stale_addresses()            # Windows: a disconnected adapter's address, kept as Deprecated
            try:
                lan = local_ip("192.0.2.1")
            except OSError:
                lan = None
            app.addresses = ["http://localhost:%d/ui/" % port]
            if lan and lan != "127.0.0.1" and lan not in stale:
                app.addresses.append("http://%s:%d/ui/" % (lan, port))
                server.set_host(lan)
            try:
                others = [ip for _name, ip in lan_interfaces(stale) if ip != lan]
            except Exception:
                others = []
            app.addresses += ["http://%s:%d/ui/" % (ip, port) for ip in dict.fromkeys(others)]
            for address in app.addresses:
                print("  %s" % address, file=out, flush=True)
            print("  If the TV never fetches a byte: %s" % firewall_advice(port), file=out, flush=True)
            firewall_blocked()                   # starts the background question

            def warn_if_blocked():
                # a managed laptop's policy can block every inbound connection; say so before a cast fails
                if firewall_blocked(wait=FirewallPolicy.TIMEOUT + 5):
                    print("\n  ! %s" % firewall_advice(port), file=out, flush=True)

            threading.Thread(target=warn_if_blocked, name="firewall-warning", daemon=True).start()
            if ends:
                print("  %s" % ends, file=out, flush=True)
            if tv:
                try:
                    app.select_tv(tv)
                    print("  TV: %s (%s)" % (app.tv["name"], app.tv["ip"]), file=out, flush=True)
                except TVError as e:
                    print("  %s" % e.message, file=out, flush=True)
                    app.errors.push(e)
            else:
                def find():
                    app.discover()
                    if app.tv and app.tv.get("avt"):
                        print("  TV: %s (%s)" % (app.tv["name"], app.tv["ip"]), file=out, flush=True)
                    else:
                        print("  No DLNA renderer answered. Switch the TV on and retry from the UI,\n"
                              "  or name it directly: cast-tv -t 192.168.1.50", file=out, flush=True)
                app._thread(find, "discover")
            if open_ui:
                app.open_tab()
        except (Exception, KeyboardInterrupt):
            # Unwind before the CLI reports the failure (a blocking dialog on Windows).
            if running is None:          # not serving yet: shutdown() would wait for a loop that never ran
                server.server_close()
            else:
                try:
                    running.interrupted()
                finally:
                    running.close()
            raise
        return app

    def open_tab(self) -> None:
        """The UI in this machine's browser, at the first address printed (localhost)."""
        try:
            webbrowser.open(self.addresses[0])
        except Exception:
            pass

    def serve(self) -> None:
        """Run the HTTP server, the eviction ticker and the TV watch in daemon threads."""
        self._thread(lambda: self.server.serve_forever(poll_interval=0.25), "http")
        self._thread(self._evict_loop, "evict")
        self._thread(self._tv_watch, "tv-watch")

    def _thread(self, target, name) -> threading.Thread:
        t = threading.Thread(target=target, name=name, daemon=True)
        t.start()
        self._threads.append(t)
        return t

    def _evict_loop(self) -> None:
        while not self._closed.wait(EVICT_EVERY):
            try:
                self.registry.evict(EVICT_IDLE)
            except Exception:
                pass

    def _tv_watch(self) -> None:
        """While nothing plays, ask the TV for its state now and then, so the header stays honest."""
        while not self._closed.wait(TV_WATCH_EVERY):
            tv = self.tv
            if not tv or not tv.get("avt"):
                continue
            cast = self.current
            if cast is not None and not cast.terminal:
                continue                    # the cast's own poll reports on the TV
            try:
                dlna.soap(tv["avt"], AVT, "GetTransportInfo")
                self._set_tv_state("ready")
            except Exception:
                self._set_tv_state("unreachable")

    def run_forever(self) -> int:
        """Block until Ctrl+C (or SIGTERM); stops the TV and releases everything. Returns an exit code."""
        try:
            # inside the try: a Ctrl+C that lands while the handler is being installed
            # still takes the path below (found by CI: SIGINT arrived in signal.signal).
            # Installed here too: a CLI cast taken over from the UI comes here without start()
            end_on_sigterm()
            while not main_wait(self._closed, 1.0):
                pass
        except KeyboardInterrupt:
            self.shutdown()
        finally:
            if self._shutdown is not None:   # Quit from the UI: its worker stops and closes; the process waits for it
                self.shutdown()
            else:
                self.close()
        return 0

    def interrupted(self) -> None:
        """What Ctrl+C does: stop the TV and say so."""
        print()
        self.stop()
        print("   Stopped.", flush=True)

    def shutdown(self, timeout: float | None = None, *, deadline: float | None = None) -> bool:
        """``interrupted()`` and ``close()``, exactly once, whoever asks first; True once that is done.

        Closing the window, the UI's Quit and a Windows sign-out can each ask,
        and they race the GUI loop's own return. The first caller starts the
        work on a thread of its own; every caller then waits ``timeout``
        seconds for it. A session-end ``deadline`` is absolute monotonic time,
        shared by every Stop/cleanup wait; a later caller may shorten it even
        while ordinary shutdown is in progress. Blocking calls run once on
        daemon workers so a stalled call cannot prevent the remaining attempts.
        """
        with self._shutdown_lock:
            if deadline is not None:
                self._shutdown_deadline = (deadline if self._shutdown_deadline is None
                                           else min(deadline, self._shutdown_deadline))
            first = self._shutdown is None
            if first:
                self._shutdown = threading.Thread(target=self._shut, name="shutdown", daemon=True)
        if first:
            self._shutdown.start()
        return self._wait_cleanup(self._shut_down, timeout=timeout)

    def _wait_cleanup(self, done: threading.Event, remaining: int = 1,
                      timeout: float | None = None) -> bool:
        """Wait for one action's share of the budget, re-reading a deadline set by another caller."""
        started = time.monotonic()
        until = None if timeout is None else started + timeout
        allocated_deadline = None
        while not done.is_set():
            now = time.monotonic()
            deadline = self._shutdown_deadline
            if deadline is not None and deadline != allocated_deadline:
                share = now + max(0, deadline - now) / remaining
                until = share if until is None else min(until, share)
                allocated_deadline = deadline
            if until is not None and now >= until:
                return False
            time.sleep(MAIN_WAIT_STEP if until is None else min(MAIN_WAIT_STEP, max(0, until - now)))
        return True

    def _cleanup_step(self, action, remaining: int = 1) -> None:
        done = threading.Event()

        def run():
            try:
                action()
            except Exception:
                pass
            finally:
                done.set()

        threading.Thread(target=run, name="shutdown-action", daemon=True).start()
        self._wait_cleanup(done, remaining)

    def _shut(self) -> None:
        try:
            self._cleanup_step(self.interrupted, remaining=2)  # reserve half the remaining budget for close
        finally:
            try:
                self.close()
            finally:
                self._shut_down.set()

    def quit(self) -> None:
        """The UI's Quit: stop the TV, close the window if there is one, and end; idempotent, any thread.

        It returns at once: ``run_forever()`` (the browser tab) or the GUI
        loop's return (the window) waits for the stop and close to finish.
        """
        window.destroy()
        self.shutdown(timeout=0)

    def close(self) -> None:
        with self._shutdown_lock:
            first = not self._close_started
            self._close_started = True
        if not first:
            self._wait_cleanup(self._close_done)
            return
        self._closed.set()
        steps = [self._cancel_tasks,
                 lambda: self.frames.close(),            # film frames: no new ffmpeg, the running ones stopped
                 lambda: self._executor.shutdown(wait=False, cancel_futures=True),
                 self.stay_awake.close]
        steps.extend(close for src in self.sources.values() if (close := getattr(src, "close", None)) is not None)
        steps.extend([self.server.shutdown, self.server.server_close,
                      config.remove_photo_tmp_dir, config.remove_video_tmp_dir])
        try:
            for index, action in enumerate(steps):
                self._cleanup_step(action, remaining=len(steps) - index)
        finally:
            self._close_done.set()

    def _cancel_tasks(self) -> None:
        """Invalidate preparing work and cancel playback before releasing sources and the server."""
        with self.lock:
            self.generation += 1            # any task still preparing is stale now
            owner, self.owner = self.owner, None
        if isinstance(owner, Show):
            owner.cancel()
        cast = self.current
        if cast is not None:
            cast.cancel()
        for item in self.registry.items():
            self.registry.retire(item.id)

    # ------------------------------------------------------------------ TV
    def discover(self) -> list[dict]:
        """Re-run SSDP; keep the preferred TV when it answers, else take the first."""
        self.discovering = True
        report: list[dict] = []
        try:
            found = discover(report=report)
        except OSError:
            found = []
        finally:
            self.discovering = False
        self.interfaces = report
        tvs = [{"ip": ip, "name": name, "avt": avt} for ip, avt, name in found]
        self.tvs = tvs
        if not tvs:
            if self.tv is None or not self.tv.get("avt"):
                self.tv = {"ip": None, "name": None, "avt": None, "state": "none"}
            return self.public_tvs()
        saved = self.settings.get("tv")
        preferred = (self.tv or {}).get("ip") or saved
        pick = next((t for t in tvs if t["ip"] == preferred), tvs[0])
        # "first discovered" is a default, never a replacement for a saved choice:
        # a fallback pick while the saved TV is off leaves settings.json alone
        self._use_tv(pick["ip"], pick["name"], pick["avt"],
                     persist=(saved is None or pick["ip"] == saved))
        return self.public_tvs()

    def select_tv(self, ip: str) -> dict:
        """Resolve the control URL of ``ip``, make it the TV, remember it."""
        ip = (ip or "").strip()
        if not ip:
            raise ConfigError("bad_ip", "Give the TV's address.")
        try:                                  # validated before any request goes out:
            version = ipaddress.ip_address(ip).version   # a host or path here would be fetched and saved
        except ValueError:
            raise ConfigError("bad_ip", "Give the TV's IPv4 address, like 192.168.1.20.")
        if version != 4:
            raise ConfigError("bad_ip", "Only IPv4 addresses are supported (SSDP discovery is IPv4).")
        avt, _rc = control_urls(ip)
        if not avt:
            raise TVError("tv_no_avtransport",
                          "%s does not expose AVTransport (switched off?)." % ip)
        name = next((t["name"] for t in self.tvs if t["ip"] == ip), None)
        if name is None:
            name = renderer_name(ip) or ip
        self._use_tv(ip, name, avt)
        return self.public_tv()

    def _use_tv(self, ip, name, avt, persist: bool = True) -> None:
        self.tv = {"ip": ip, "name": name or ip, "avt": avt, "state": "ready"}
        try:
            self.server.set_host(local_ip(ip))
        except OSError:
            pass
        if persist and self.settings.get("tv") != ip:
            self.settings.set("tv", ip)

    def use_tv(self, ip: str, avt: str, name: str | None = None) -> None:
        """A TV the CLI already resolved; not remembered as the UI's choice."""
        self._use_tv(ip, name, avt, persist=False)

    def _set_tv_state(self, state: str) -> None:
        tv = self.tv
        if tv and tv.get("state") != state:
            self.tv = dict(tv, state=state)

    def tv_unreachable(self) -> None:
        self._set_tv_state("unreachable")

    def tv_control(self) -> str | None:
        tv = self.tv
        return tv.get("avt") if tv else None

    def public_tv(self) -> dict | None:
        tv = self.tv
        if not tv:
            return None
        return {"ip": tv.get("ip"), "name": tv.get("name"), "state": tv.get("state")}

    def public_tvs(self) -> list[dict]:
        return [{"ip": t["ip"], "name": t["name"]} for t in self.tvs]

    # ------------------------------------------------------------ playback
    def is_current(self, generation: int) -> bool:
        return generation == self.generation

    def _submit(self, cast: Cast) -> None:
        self._executor.submit(cast.run)

    def cast(self, item, subtitle=None) -> Cast:
        """Replace whatever plays with ``item``; cancels a running show."""
        with self.lock:
            self.generation += 1
            previous, self.owner = self.owner, None
            cast = Cast(self, item, self.generation, subtitle=subtitle)
            self.owner = cast
        if isinstance(previous, Show):
            previous.cancel()
        self._submit(cast)
        return cast

    def show(self, items, interval=None) -> Show:
        items = list(items)
        if not items:
            raise ConfigError("empty_show", "Select something first.")
        if interval is None:
            interval = self.settings.get("interval", INTERVAL_DEFAULT)
        if not valid_interval(interval):
            raise ConfigError("bad_interval", "The interval must be between %d and %d seconds."
                              % (INTERVAL_MIN, INTERVAL_MAX))
        with self.lock:
            self.generation += 1
            previous, self.owner = self.owner, None
            show = Show(self, items, interval, self.generation)
            self.owner = show
        if isinstance(previous, Show):
            previous.cancel()
        show.start()
        return show

    def _promote(self, cast: Cast) -> str:
        """Make ``cast`` the one on the TV, atomically with the generation check.

        Returns ``"promoted"``; or, when the generation moved on while the task
        was talking to the TV, ``"stopped"`` (a stop landed and nothing owns
        playback now, so the TV needs another Stop after the Play that went
        out) or ``"superseded"`` (a newer cast or show owns playback, or the app
        is closing; it will address the TV itself). The one before a promoted
        cast is replaced, its item left registered.
        """
        with self.lock:
            if not self.is_current(cast.generation):
                if self.owner is None and not self._closed.is_set():
                    return "stopped"
                return "superseded"
            previous, self.current = self.current, cast
            cast.promoted = True
        if previous is not None and previous is not cast:
            previous.replace()
        self.stay_awake.start()
        return "promoted"

    def _cast_ended(self, cast: Cast) -> None:
        if cast.promoted:
            self.stay_awake.stop()

    def stop(self) -> None:
        """Stop the show or cast and tell the TV; a task still preparing is cancelled."""
        with self.lock:
            self.generation += 1
            owner, self.owner = self.owner, None
            cast = self.current
        if isinstance(owner, Show):
            owner.stop()
        sent = cast.stop() if cast is not None and not cast.terminal else False
        if not sent:
            avt = self.tv_control()
            if avt is not None:
                try:
                    dlna.soap(avt, AVT, "Stop")
                except Exception:
                    pass

    @property
    def show_now(self) -> Show | None:
        owner = self.owner
        return owner if isinstance(owner, Show) else None

    # ------------------------------------------------------------- sources
    def source(self, name: str):
        src = self.sources.get(name)
        if src is None:
            raise NotMedia("unknown_source", "No such source: %s" % name, source=name)
        return src

    @contextlib.contextmanager
    def frame_url(self, item):
        """Register ``item`` for one frame grab; yield its media URL on loopback; remove it afterwards.

        ffmpeg reads a remote film the way the TV would, through the relay, with
        this run's media token only; the item is gone once the grab ends, even
        when it failed or timed out. When the relay's upstream broke off during
        the grab, ``frames.InputBroke`` says so: a grab without a frame is then
        tried again later, whatever ffmpeg made of its cut-off input.
        """
        item.debug = self.debug
        self.registry.add(item)
        try:
            yield "http://127.0.0.1:%d/m/%s/%s" % (self.server.port, self.server.media_token, item.id)
        finally:
            self.registry.remove(item.id)
        if item.upstream_broke:
            raise frames.InputBroke(item.source)

    def host_only_sources(self) -> set:
        """Sources only this computer may browse or cast (``host_only``): the Folders tab."""
        return {name for name, src in self.sources.items() if getattr(src, "host_only", False)}

    def resolve(self, source: str, source_id: str, quality: str = "auto"):
        if source == "local":
            return self.local.resolve(source_id, quality)
        return self.source(source).resolve(source_id, quality)

    def set_interval(self, value) -> None:
        if not valid_interval(value):
            raise ConfigError("bad_interval", "The interval must be between %d and %d seconds."
                              % (INTERVAL_MIN, INTERVAL_MAX))
        self.settings.set("interval", value)
        show = self.show_now
        if show is not None:
            show.interval = float(value)

    # --------------------------------------------------------- start marks
    def mark_ui_ready(self) -> None:
        """The page on this computer rendered its first status; only the first mark counts."""
        with self.lock:
            if self.ui_ready_at is None:
                self.ui_ready_at = time.time()

    def mark_shown(self) -> None:
        """The cast-tv window is on screen; only the first time counts."""
        with self.lock:
            if self.shown_at is None:
                self.shown_at = time.time()

    # -------------------------------------------------------------- status
    def status(self) -> dict:
        cast = self.current
        show = self.show_now
        sources = {}
        for name, src in self.sources.items():
            try:
                sources[name] = src.status()
            except CastError as e:
                sources[name] = {"state": "error", "detail": {"error": e.as_dict()}}
        return {"app": APP_NAME, "version": __version__, "tv": self.public_tv(),
                "tvs": self.public_tvs(), "discovering": self.discovering,
                "interfaces": list(self.interfaces),
                "cast": cast.as_dict() if cast else None,
                "show": show.as_dict() if show else None,
                "sources": sources, "addresses": list(self.addresses),
                "session": [e.as_dict() for e in self.local.entries()],
                "errors": len(self.errors), "errors_seq": self.errors.seq,
                "settings": self.settings.as_dict(),
                "firewall_hint": firewall_hint(self.server.port),
                "firewall_blocked": firewall_blocked(),
                "firewall_advice": firewall_advice(self.server.port),
                "window": window.exists(),
                "shortcut": shortcut.cached(),   # the menu entry, or None until known / where there is none
                "uptime": round(time.time() - self.started_at)}

    def api(self, handler, path: str, query: str) -> None:
        from castlib import api
        api.dispatch(self, handler, path, query)


def _is_cast_tv(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=3) as r:
            return json.loads(r.read(4096).decode("utf-8", "replace")).get("app") == APP_NAME
    except Exception:
        return False
