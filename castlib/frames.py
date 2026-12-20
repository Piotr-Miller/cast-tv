"""Film frames cast-tv makes itself with the system's ffmpeg (S-19).

A film tile whose source gives no preview (a Nextcloud film without
``has-preview``, every Folders film) shows one frame of the film: the first
keyframe at or after 1 s into it, else its first keyframe, at most
``FRAME_SIZE`` px on each side. The system's ``ffmpeg`` makes it; cast-tv
carries none (owner, 2026-12-12). Without one the tiles keep their gradient and
Diagnostics says once how to install it.

Sources say only what to read: ``open_input()`` yields a path or a URL once a
grab slot is held (Nextcloud registers a media item and yields cast-tv's own
loopback media URL, so ffmpeg never sees the app password; Folders checks the
file again and yields its real path). Frames are JPEG files under
``<cache dir>/frames/<source>/``, named by a hash of the source, the film's
identity there and its version: the identity never appears in clear, and an
edited film gets a new frame while the old one ages out. The folder holds at
most ``CACHE_BYTES``; the least recently used frames go first.
"""
from __future__ import annotations

import collections
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

from castlib.errors import CastError

FRAME_SIZE = 512
SLOTS = 2                       # ffmpeg processes at once: the UI's own requests keep flowing
TIMEOUT = 30                    # seconds one ffmpeg run may take
CACHE_BYTES = 100 * 1024 * 1024
RETRY_AFTER = 300.0             # seconds a timeout or an unreadable input is remembered
MEMORY = 10000                  # failures and retry rounds remembered, oldest forgotten first
OUTPUT_LIMIT = 8 * 1024 * 1024  # a frame larger than this is not a frame
STALE_TMP = 3600.0              # a half-written frame older than this is left over from a crash
REAP = 2.0                      # seconds Quit waits for the ffmpeg processes it stopped
SCALE = ("scale=w='min({0},iw)':h='min({0},ih)':force_original_aspect_ratio=decrease"
         ":force_divisible_by=2").format(FRAME_SIZE)
# the demuxers ffmpeg may pick: the film types Folders lists (mp4/m4v/mov, mkv/webm, avi, ts/m2ts, mpg,
# wmv; a raw MPEG-4 .m4v) and Nextcloud's video types (also 3gp, vob, flv, ogv); never one that opens
# further inputs (ffconcat, HLS, DASH, image sequences)
FORMATS = "mov,matroska,avi,mpegts,mpeg,mpegvideo,asf,m4v,flv,ogg"
SOURCE_NAME = re.compile(r"[a-z0-9_-]{1,32}")
DECODER_MISSING = re.compile(r"Decoder \(codec ([A-Za-z0-9_-]+)\) not found|[Nn]o decoder for codec ([A-Za-z0-9_-]+)")
UNREADABLE = ("No such file or directory", "Permission denied", "Server returned", "Connection refused",
              "Connection reset", "Connection timed out", "Input/output error", "HTTP error",
              "Network is unreachable", "Operation timed out",
              "Stream ends prematurely", "Chunked encoding ended")   # the relay's upstream broke off
TRANSIENT, FOR_RUN, RETRY = "transient", "run", "retry"


class InputBroke(Exception):
    """Raised by ``open_input()``'s context on exit: the transfer to ffmpeg failed on the source's side.

    A grab that gave no frame then counts as a transient failure, tried again
    after ``RETRY_AFTER``, whatever ffmpeg printed about its cut-off input.
    """


def shown(path: str) -> str:
    """``path`` without the account's name: ``%LOCALAPPDATA%\\…`` or ``~/…`` (a hint also reaches LAN clients)."""
    for base, name in ((os.environ.get("LOCALAPPDATA"), "%LOCALAPPDATA%"),
                       (os.environ.get("XDG_CACHE_HOME"), "$XDG_CACHE_HOME"), (os.path.expanduser("~"), "~")):
        if base and base != "~":
            base = base.rstrip("\\/")
            if os.path.normcase(path).startswith(os.path.normcase(base) + os.sep):
                return name + path[len(base):]
    return os.path.join("\u2026", *os.path.normpath(path).split(os.sep)[-3:])   # a root of its own: its end only


def install_hint(platform: str | None = None) -> tuple[str, str | None]:
    """How to get an ffmpeg that cast-tv finds, on this system: the hint and the command it refers to."""
    platform = platform or sys.platform
    if platform == "win32":
        return ("In PowerShell, run this command to install ffmpeg. Then close cast-tv and start it again.",
                "winget install Gyan.FFmpeg")
    if platform.startswith("linux"):
        return ("On Fedora, enable RPM Fusion (rpmfusion.org), then run this command. Elsewhere, install "
                "ffmpeg from the system's packages. Then close cast-tv and start it again.",
                "sudo dnf install ffmpeg")
    return "Install ffmpeg, then close cast-tv and start it again.", None


def decoder_hint(platform: str | None = None) -> tuple[str, str | None]:
    """How to get an ffmpeg with the decoders camera films need: the hint and the command it refers to."""
    platform = platform or sys.platform
    if platform == "win32":
        return ("In PowerShell, run this command to install the full build of ffmpeg. Then close cast-tv "
                "and start it again.", "winget install Gyan.FFmpeg")
    if platform.startswith("linux"):
        return ("Fedora's ffmpeg-free cannot decode HEVC films: enable RPM Fusion (rpmfusion.org), then run "
                "this command. Then close cast-tv and start it again.",
                "sudo dnf swap ffmpeg-free ffmpeg --allowerasing")
    return "Install an ffmpeg build with this decoder, then close cast-tv and start it again.", None


def is_jpeg(data: bytes) -> bool:
    """A whole JPEG: its start and end markers, and a sane size."""
    return (isinstance(data, bytes) and 4 <= len(data) <= OUTPUT_LIMIT
            and data.startswith(b"\xff\xd8\xff") and data.rstrip(b"\0\r\n").endswith(b"\xff\xd9"))


def command(ffmpeg: str, src: str, seek: bool = True) -> list[str]:
    """The ffmpeg arguments for one attempt.

    The first attempt seeks to 1 s from the film's own start (the keyframe
    before it, keyframes only decoded), so ``select='gte(t,0)'`` keeps the first
    keyframe at or after 1 s whatever the film's first timestamp. The second
    (``seek=False``) takes the first keyframe: a film shorter than 1 s, or one
    keyframe at its start. ffmpeg reads only the one input it is given: a local
    file, or cast-tv's own loopback media URL (``http,tcp``), through one of
    ``FORMATS``; a file that names further inputs gives no frame.
    """
    protocols = "http,tcp" if src.startswith("http://") else "file"
    cmd = [ffmpeg, "-nostdin", "-v", "error", "-protocol_whitelist", protocols, "-format_whitelist", FORMATS,
           "-skip_frame", "nokey"]
    if seek:
        cmd += ["-ss", "1", "-noaccurate_seek"]
    cmd += ["-i", src, "-vf", ("select='gte(t,0)'," + SCALE) if seek else SCALE,
            "-frames:v", "1", "-q:v", "4", "-f", "mjpeg", "pipe:1"]
    return cmd


class FrameMaker:
    """One per app: finds ffmpeg once, runs at most ``SLOTS`` of it, keeps the frames on disk.

    ``report(CastError)`` receives at most one entry per run for each problem
    (``ffmpeg_missing``, ``ffmpeg_cannot_decode``), and one each time ``clear``
    leaves frames behind. A film ffmpeg read but could not turn into a frame is
    not tried again in this run; a timeout or an unreadable input is tried again
    after ``RETRY_AFTER`` seconds, and ``retry_round`` then grows, so a listing
    can give the tile a new URL. Requests for one film at once share one grab.
    ``close()`` (Quit) refuses new grabs and stops the ffmpeg processes it runs.

    ``run`` stands in for ``subprocess.run`` in tests; left out, the maker runs
    ffmpeg itself and can stop it on ``close()``.
    """

    def __init__(self, cache_root: str, report, which=shutil.which, run=None,
                 platform: str | None = None, clock=time.monotonic):
        self.root = os.path.join(cache_root, "frames")
        self._report = report
        self._which = which
        self._run = run or self._run_tracked
        self._platform = platform or sys.platform
        self._clock = clock
        self._lock = threading.Lock()          # the lookup, generations, failures, rounds, reports
        self._cache_lock = threading.Lock()    # the files: read, write, evict, clear (taken before _lock)
        self._slots = threading.BoundedSemaphore(SLOTS)
        self._looked = False
        self._ffmpeg: str | None = None
        self._gens: dict[str, int] = {}
        self._failed: collections.OrderedDict[tuple, float] = collections.OrderedDict()   # key -> retry at
        self._rounds: collections.OrderedDict[tuple, int] = collections.OrderedDict()
        self._reported: set[str] = set()
        self._pending: dict[tuple, _Shared] = {}   # (key, generation) -> the grab requests share
        self._proc_lock = threading.Lock()         # starting an ffmpeg and close(): one at a time
        self._procs: set[subprocess.Popen] = set()
        self._closed = False

    # ---------------------------------------------------------- ffmpeg
    def _find(self) -> str | None:
        with self._lock:
            if not self._looked:
                self._looked = True
                try:
                    self._ffmpeg = self._which("ffmpeg") or None
                except Exception:
                    self._ffmpeg = None
            return self._ffmpeg

    def available(self) -> bool:
        """ffmpeg was found on PATH (looked up once per run)."""
        return self._find() is not None

    def note_film_listed(self) -> None:
        """A listing holds a film that needs a frame: without ffmpeg, Diagnostics hears of it once."""
        if self._find() is None:
            hint, command = install_hint(self._platform)
            self._report_once(CastError(
                "ffmpeg_missing", "Film thumbnails need ffmpeg; it was not found on this computer, "
                "so films keep their placeholder.", hint=hint, command=command))

    def _report_once(self, err: CastError) -> None:
        with self._lock:
            if err.code in self._reported:
                return
            self._reported.add(err.code)
        try:
            self._report(err)
        except Exception:
            pass

    # ---------------------------------------------------------- failures
    def _expire(self, k: tuple) -> None:
        """Forget an expired retryable failure and count the round; caller holds _lock."""
        until = self._failed.get(k)
        if until is not None and self._clock() >= until:
            del self._failed[k]
            self._rounds[k] = self._rounds.get(k, 0) + 1
            self._rounds.move_to_end(k)
            while len(self._rounds) > MEMORY:
                self._rounds.popitem(last=False)

    def _remember(self, k: tuple, kind: str) -> None:
        """Caller holds _lock."""
        self._failed[k] = self._clock() + RETRY_AFTER if kind == TRANSIENT else float("inf")
        self._failed.move_to_end(k)
        while len(self._failed) > MEMORY:
            self._failed.popitem(last=False)

    def generation(self, source: str) -> int:
        """The source's generation: ``frame(..., generation=)`` refuses once ``clear(source)`` moved it on."""
        with self._lock:
            return self._gens.get(source, 0)

    def retry_round(self, source: str, key: str, version: str) -> int:
        """0 at first; one more each time a retryable failure of this film expires (``&r=`` in a thumb URL)."""
        k = (source, key, version)
        with self._lock:
            self._expire(k)
            return self._rounds.get(k, 0)

    # ---------------------------------------------------------- the cache
    def _folder(self, source: str) -> str:
        if not SOURCE_NAME.fullmatch(source or ""):
            raise ValueError("not a source name: %r" % (source,))
        return os.path.join(self.root, source)

    def _path(self, source: str, key: str, version: str) -> str:
        name = json.dumps([source, key, version])     # ensure_ascii: any path, surrogates included, hashes
        return os.path.join(self._folder(source), hashlib.sha256(name.encode("ascii")).hexdigest() + ".jpg")

    def _read(self, path: str, source: str, gen: int) -> bytes | None:
        """The cached frame, only while ``source`` is still at ``gen`` and the maker open (``clear`` cannot interleave)."""
        with self._cache_lock:
            with self._lock:
                if self._closed or self._gens.get(source, 0) != gen:
                    return None
            try:
                with open(path, "rb") as fh:
                    data = fh.read(OUTPUT_LIMIT + 1)
            except OSError:
                return None
            try:
                os.utime(path)                        # recently used: evicted last
            except OSError:
                pass
        return data if is_jpeg(data) else None

    def _write(self, path: str, data: bytes) -> None:
        """Atomically, then evict past ``CACHE_BYTES``; caller holds _cache_lock."""
        folder = os.path.dirname(path)
        try:
            os.makedirs(folder, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=folder, suffix=".tmp")
            try:
                with os.fdopen(fd, "wb") as fh:
                    fh.write(data)
                os.replace(tmp, path)
            except BaseException:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
                raise
        except OSError:
            return                                    # a read-only cache: the frame is served, not kept
        self._evict()

    def _evict(self) -> None:
        files, total, now = [], 0, time.time()
        for dirpath, _dirs, names in os.walk(self.root):
            for name in names:
                path = os.path.join(dirpath, name)
                try:
                    st = os.stat(path)
                except OSError:
                    continue
                if name.endswith(".tmp"):
                    if now - st.st_mtime > STALE_TMP:
                        _unlink(path)
                    continue
                if name.endswith(".jpg"):
                    files.append((st.st_mtime, path, st.st_size))
                    total += st.st_size
        files.sort()
        for _mtime, path, size in files:
            if total <= CACHE_BYTES:
                break
            if _unlink(path):
                total -= size

    def clear(self, source: str) -> None:
        """Forget a source's frames (Nextcloud Disconnect, Remove all folders); a grab under way writes nothing.

        A frame the system will not let go of (a file another program holds open)
        stays, and Diagnostics names the folder; the sign-out itself goes on.
        """
        folder = self._folder(source)
        with self._cache_lock:
            with self._lock:
                self._gens[source] = self._gens.get(source, 0) + 1
                for k in [k for k in self._failed if k[0] == source]:
                    del self._failed[k]               # what was forgotten failed for the account that went
            shutil.rmtree(folder, ignore_errors=True)
            try:
                os.lstat(folder)
                left = True
            except FileNotFoundError:
                left = False                          # gone: the only proof of a purge
            except OSError:
                left = True                           # cannot even look: count it as left behind
        if left:
            try:
                self._report(CastError(
                    "frames_not_cleared", "Some film thumbnails cast-tv kept could not be deleted.",
                    hint="Close cast-tv, then delete the folder %s. cast-tv makes them again when they are needed."
                    % shown(folder)))
            except Exception:
                pass

    def close(self) -> None:
        """Quit: refuse new grabs, wake requests waiting for one, stop the ffmpeg processes and wait ``REAP`` s for them."""
        with self._lock:
            self._closed = True
            waiting = list(self._pending.values())
        for shared in waiting:
            shared.event.set()                        # their result stays None
        with self._proc_lock:                         # a start under way ends first; later ones are refused
            procs = list(self._procs)
        for proc in procs:
            _kill(proc)
        deadline = time.monotonic() + REAP
        for proc in procs:
            try:
                proc.wait(timeout=max(0.0, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                pass

    # ---------------------------------------------------------- the frame
    def frame(self, source: str, key: str, version: str, open_input, generation: int | None = None) -> bytes | None:
        """The film's frame as JPEG bytes, from the disk cache or made now; ``None`` when there is none.

        ``open_input()`` is called only once a grab slot is held and returns a
        context manager yielding the input (a path or a URL); it may raise to
        refuse, which gives ``None`` and is not remembered, or raise
        ``InputBroke`` on exit, which makes a grab without a frame transient.
        ``generation`` is ``generation(source)`` as the caller saw it before its
        own checks: a ``clear(source)`` since then gives ``None``, nothing kept.
        """
        ffmpeg = self._find()
        if ffmpeg is None:
            return None
        k = (source, key, version)
        path = self._path(source, key, version)
        with self._lock:
            gen = self._gens.get(source, 0)
            if self._closed or (generation is not None and generation != gen):
                return None
        hit = self._read(path, source, gen)
        if hit is not None:
            return hit
        with self._lock:
            self._expire(k)
            if self._closed or k in self._failed or self._gens.get(source, 0) != gen:
                return None
            pending = (k, gen)
            shared = self._pending.get(pending)
            leader = shared is None
            if leader:
                shared = self._pending[pending] = _Shared()
        if not leader:
            shared.event.wait()                       # another request makes this frame: its result is ours
            with self._lock:
                current = self._gens.get(source, 0) == gen and not self._closed
            return shared.data if current else None
        data = None
        try:
            data = self._make(k, gen, path, ffmpeg, open_input)
            return data
        finally:
            with self._lock:
                self._pending.pop(pending, None)
                shared.data = data                    # the frame itself, kept on disk or not
            shared.event.set()

    def _make(self, k: tuple, gen: int, path: str, ffmpeg: str, open_input) -> bytes | None:
        source = k[0]
        with self._slots:
            hit = self._read(path, source, gen)       # made for another request while this one waited
            if hit is not None:
                return hit
            with self._lock:
                if self._closed or k in self._failed or self._gens.get(source, 0) != gen:
                    return None
            data, failure = self._grab(ffmpeg, open_input)
        with self._cache_lock:
            with self._lock:
                current = self._gens.get(source, 0) == gen and not self._closed
                if data is None:
                    if current and failure is not None:
                        self._remember(k, failure)
                    return None
            if not current:
                return None                           # cleared meanwhile: the frame belongs to what was forgotten
            self._write(path, data)
        return data

    def _grab(self, ffmpeg: str, open_input) -> tuple[bytes | None, str | None]:
        """Both attempts, each with an input of its own: the source checks it again before the second.

        ``(jpeg, None)``, ``(None, TRANSIENT | FOR_RUN)``, or ``(None, None)``
        when there is nothing to remember (the source refused, or Quit).
        """
        data, kind = self._try(ffmpeg, open_input, seek=True)
        if data is not None or kind != RETRY:
            return data, kind
        with self._lock:
            if self._closed:
                return None, None                     # Quit stopped the first attempt: nothing to remember
        data, kind = self._try(ffmpeg, open_input, seek=False)
        if data is not None:
            return data, None
        return None, kind if kind in (TRANSIENT, None) else FOR_RUN

    def _try(self, ffmpeg: str, open_input, seek: bool) -> tuple[bytes | None, str | None]:
        """One attempt with its own ``open_input()``; ``(None, None)`` when the source refused it."""
        data = kind = None
        try:
            with open_input() as src:
                data, kind = self._attempt(command(ffmpeg, src, seek=seek))
        except InputBroke:
            if data is None:
                kind = TRANSIENT                      # the transfer broke: whatever ffmpeg made of it
        except Exception:
            return None, None                         # refused (a removed folder, a swapped file): not remembered
        return data, kind

    def _attempt(self, cmd: list[str]) -> tuple[bytes | None, str | None]:
        """One ffmpeg run: ``(jpeg, None)``, or ``(None, TRANSIENT | FOR_RUN | RETRY)``."""
        try:
            done = self._run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=TIMEOUT,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (subprocess.TimeoutExpired, OSError):
            return None, TRANSIENT
        out = done.stdout or b""
        if is_jpeg(out):
            return out, None
        err = (done.stderr or b"").decode("utf-8", "replace") if isinstance(done.stderr, bytes) else str(done.stderr or "")
        missing = DECODER_MISSING.search(err)
        if missing:
            codec = missing.group(1) or missing.group(2)
            hint, command = decoder_hint(self._platform)
            self._report_once(CastError(
                "ffmpeg_cannot_decode", "This computer's ffmpeg cannot decode some films (%s), "
                "so their tiles keep the placeholder." % codec, hint=hint, command=command))
            return None, FOR_RUN
        if any(s in err for s in UNREADABLE):
            return None, TRANSIENT
        return None, RETRY

    def _run_tracked(self, cmd: list[str], *, stdin, capture_output: bool, timeout: float,
                     creationflags: int = 0) -> subprocess.CompletedProcess:
        """``subprocess.run`` that ``close()`` can stop: known from its start until it has ended."""
        with self._proc_lock:
            if self._closed:
                raise OSError("cast-tv is closing")    # no ffmpeg starts after Quit
            proc = subprocess.Popen(cmd, stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    creationflags=creationflags)
            self._procs.add(proc)
        try:
            out, err = proc.communicate(timeout=timeout)
        except BaseException:
            _kill(proc)                               # a timeout, or anything else: it does not outlive the call
            try:
                proc.communicate(timeout=REAP)        # drain the pipes
            except Exception:
                pass
            try:
                proc.wait(timeout=REAP)               # its end, apart from the pipes
            except Exception:
                pass
            raise
        finally:
            if proc.poll() is not None:               # ended: otherwise close() still owns it
                with self._proc_lock:
                    self._procs.discard(proc)
        return subprocess.CompletedProcess(cmd, proc.returncode, out, err)


class _Shared:
    """One grab the requests for a film share: set once the frame (or ``None``) is known."""

    def __init__(self):
        self.event = threading.Event()
        self.data: bytes | None = None


def _kill(proc: subprocess.Popen) -> None:
    try:
        proc.kill()
    except OSError:
        pass                                          # it ended meanwhile


def _unlink(path: str) -> bool:
    try:
        os.unlink(path)
        return True
    except OSError:
        return False
