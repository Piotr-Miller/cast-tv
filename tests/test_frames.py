"""The film frame maker (S-19) with an injected ``which`` and ``run``; one real ffmpeg grab where ffmpeg exists."""
from __future__ import annotations

import collections
import contextlib
import io
import os
import shutil
import subprocess
import sys
import threading
import time

import pytest

from castlib import frames
from castlib.frames import FrameMaker
from tests.conftest import wait_for

FRAME = b"\xff\xd8\xff\xe0frame\xff\xd9"
FF = "/opt/ffmpeg/bin/ffmpeg"
URL = "http://127.0.0.1:8895/m/token/item"


def done(cmd, stdout=b"", stderr=b"", code=0):
    return subprocess.CompletedProcess(cmd, code, stdout, stderr)


class Runner:
    """A stand-in for ``subprocess.run``: records each call and answers with ``answer(cmd)``."""

    def __init__(self, answer=lambda cmd: done(cmd, FRAME)):
        self.answer = answer
        self.calls = []
        self.lock = threading.Lock()

    def __call__(self, cmd, **kwargs):
        with self.lock:
            self.calls.append((list(cmd), kwargs))
        return self.answer(cmd)

    @property
    def cmds(self):
        with self.lock:
            return [c for c, _ in self.calls]


class Slots:
    """The maker's grab slots, noting the name of each thread that reaches them (phase 2 review F3)."""

    def __init__(self, maker):
        self.inner, self.waiting = maker._slots, []
        maker._slots = self

    def __enter__(self):
        self.waiting.append(threading.current_thread().name)
        return self.inner.__enter__()

    def __exit__(self, *exc):
        return self.inner.__exit__(*exc)


def given(src=URL):
    return lambda: contextlib.nullcontext(src)


def maker(tmp_path, run=None, which=lambda name: FF, **kwargs):
    reports = []
    fm = FrameMaker(str(tmp_path), reports.append, which=which, run=run or Runner(), **kwargs)
    fm.reports = reports
    return fm


def cached(tmp_path, source="nextcloud"):
    folder = tmp_path / "frames" / source
    return sorted(os.listdir(folder)) if folder.is_dir() else []


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


# ---------------------------------------------------------------- the command
def test_command_and_timeout(tmp_path):
    looked = []
    run = Runner()
    fm = maker(tmp_path, run, which=lambda name: looked.append(name) or FF)
    assert fm.available() and fm.available()
    assert fm.frame("nextcloud", "server\nlogin\n103", "etag1", given()) == FRAME
    assert looked == ["ffmpeg"]                               # looked up once per run
    cmd, kwargs = run.calls[0]
    i = cmd.index("-i")
    assert cmd[:i] == [FF, "-nostdin", "-v", "error", "-protocol_whitelist", "http,tcp",
                       "-format_whitelist", frames.FORMATS, "-skip_frame", "nokey", "-ss", "1", "-noaccurate_seek"]
    assert cmd[i + 1] == URL
    assert cmd[i + 2:] == ["-vf", "select='gte(t,0)',scale=w='min(512,iw)':h='min(512,ih)'"
                           ":force_original_aspect_ratio=decrease:force_divisible_by=2",
                           "-frames:v", "1", "-q:v", "4", "-f", "mjpeg", "pipe:1"]
    assert kwargs["timeout"] == 30 and kwargs["capture_output"] is True and kwargs["stdin"] == subprocess.DEVNULL
    names = cached(tmp_path)
    assert len(names) == 1 and names[0].endswith(".jpg") and len(names[0]) == 64 + 4   # a hash, never the key
    assert (tmp_path / "frames" / "nextcloud" / names[0]).read_bytes() == FRAME


def test_no_ffmpeg_no_frame(tmp_path):
    run = Runner()
    fm = maker(tmp_path, run, which=lambda name: None)
    assert fm.available() is False
    assert fm.frame("nextcloud", "k", "v", given()) is None
    assert run.calls == [] and fm.reports == []               # reported by note_film_listed, not by a request


def test_missing_ffmpeg_hint_names_the_install_command(tmp_path):
    for platform, words, command in (("win32", "In PowerShell, run this command", "winget install Gyan.FFmpeg"),
                                     ("linux", "rpmfusion.org), then run this command", "sudo dnf install ffmpeg"),
                                     ("darwin", "Install ffmpeg", None)):
        fm = maker(tmp_path, which=lambda name: None, platform=platform)
        fm.note_film_listed()
        fm.note_film_listed()
        assert [e.code for e in fm.reports] == ["ffmpeg_missing"]
        err = fm.reports[0]
        assert err.message.startswith("Film thumbnails need ffmpeg") and words in err.hint
        assert err.command == command and err.as_dict()["command"] == command   # Diagnostics: Copy command
        assert command is None or command not in err.hint     # shown once, in its own box
    fm = maker(tmp_path)
    fm.note_film_listed()
    assert fm.reports == []                                   # found: nothing to say


# ---------------------------------------------------------------- the cache
def test_new_version_new_frame(tmp_path):
    run = Runner()
    fm = maker(tmp_path, run)
    assert fm.frame("folders", "/films/a.mp4", "1:10", given("/films/a.mp4")) == FRAME
    assert fm.frame("folders", "/films/a.mp4", "1:10", given("/films/a.mp4")) == FRAME
    assert len(run.calls) == 1                                # the second came from the disk
    assert fm.frame("folders", "/films/a.mp4", "2:10", given("/films/a.mp4")) == FRAME
    assert len(run.calls) == 2 and len(cached(tmp_path, "folders")) == 2   # an edited film: a new frame
    restarted = maker(tmp_path, Runner(lambda cmd: pytest.fail("a cached frame needs no ffmpeg")))
    assert restarted.frame("folders", "/films/a.mp4", "2:10", given("/films/a.mp4")) == FRAME


def test_cache_stays_under_limit(tmp_path, monkeypatch):
    big = b"\xff\xd8\xff" + b"x" * 997 + b"\xff\xd9"         # 1002 bytes
    monkeypatch.setattr(frames, "CACHE_BYTES", 2500)
    folder = tmp_path / "frames" / "nextcloud"
    fm = maker(tmp_path, Runner(lambda cmd: done(cmd, big)))
    assert fm.frame("nextcloud", "old", "v", given()) == big
    (old,) = folder.iterdir()
    os.utime(old, (100, 100))                                 # certainly the oldest
    both = threading.Barrier(2)

    def answer(cmd):
        both.wait(timeout=5)                                  # two grabs finish at once
        return done(cmd, big)
    fm = maker(tmp_path, Runner(answer))
    out = []
    threads = [threading.Thread(target=lambda k=k: out.append(fm.frame("nextcloud", k, "v", given())))
               for k in ("a", "b")]
    for t in threads:
        t.start()
    for t in threads:
        t.join(5)
    assert out == [big, big]
    left = sorted(folder.iterdir())
    assert sum(p.stat().st_size for p in left) <= 2500 and len(left) == 2   # 3006 bytes went down to 2004
    assert old not in left                                    # the oldest went first


def test_clear_during_grab_writes_nothing(tmp_path):
    go = threading.Event()
    run = Runner(lambda cmd: go.wait(5) and done(cmd, FRAME))
    fm = maker(tmp_path, run)
    out = []
    t = threading.Thread(target=lambda: out.append(fm.frame("nextcloud", "k", "v", given())))
    t.start()
    wait_for(lambda: len(run.calls) == 1)
    fm.clear("nextcloud")                                     # Disconnect while ffmpeg runs
    go.set()
    t.join(5)
    assert out == [None] and cached(tmp_path) == []
    assert fm.frame("nextcloud", "k", "v", given()) == FRAME   # a later grab is not refused
    assert len(cached(tmp_path)) == 1
    fm.clear("nextcloud")
    assert not (tmp_path / "frames" / "nextcloud").exists()


def test_two_at_a_time(tmp_path):
    go = threading.Event()
    lock = threading.Lock()
    running = [0, 0]                                          # now, most at once

    def answer(cmd):
        with lock:
            running[0] += 1
            running[1] = max(running[1], running[0])
        go.wait(5)
        with lock:
            running[0] -= 1
        return done(cmd, FRAME)
    run = Runner(answer)
    fm = maker(tmp_path, run)
    out = []
    threads = [threading.Thread(target=lambda k=k: out.append(fm.frame("nextcloud", str(k), "v", given())))
               for k in range(5)]
    for t in threads:
        t.start()
    wait_for(lambda: len(run.calls) == 2)
    threading.Event().wait(0.2)
    assert len(run.calls) == 2                                # the others wait for a slot
    go.set()
    for t in threads:
        t.join(5)
    assert out == [FRAME] * 5 and running[1] == 2


def test_open_input_runs_inside_a_slot_and_may_refuse(tmp_path):
    run = Runner()
    fm = maker(tmp_path, run)
    opened = []

    @contextlib.contextmanager
    def refuse():
        opened.append(True)
        raise OSError("the file was swapped")
        yield
    assert fm.frame("folders", "k", "v", refuse) is None
    assert opened == [True] and run.calls == []
    assert fm.frame("folders", "k", "v", given("/films/k.mp4")) == FRAME   # a refusal is not remembered


# ---------------------------------------------------------------- failures
def test_second_attempt_only_without_output(tmp_path):
    # no JPEG from the first attempt (a 0.5 s film, one keyframe at the start): the first keyframe
    run = Runner(lambda cmd: done(cmd, b"", b"", 234) if "-ss" in cmd else done(cmd, FRAME))
    fm = maker(tmp_path, run)
    assert fm.frame("nextcloud", "short", "v", given()) == FRAME
    second = run.cmds[1]
    assert "-ss" not in second and "-noaccurate_seek" not in second
    assert second[second.index("-vf") + 1] == frames.SCALE
    # no second attempt after a timeout, a missing decoder or an unreadable input
    answers = {"slow": lambda cmd: (_ for _ in ()).throw(subprocess.TimeoutExpired(cmd, 30)),
               "hevc": lambda cmd: done(cmd, b"", b"[in#0] Decoder (codec hevc) not found for input stream #0:0", 8),
               "gone": lambda cmd: done(cmd, b"", b"Server returned 502 Bad Gateway", 8),
               "cut": lambda cmd: done(cmd, b"", b"[http @ 0x1] Stream ends prematurely at 65536, should be 9000000", 8)}
    for key, answer in answers.items():
        run = Runner(answer)
        fm = maker(tmp_path, run)
        assert fm.frame("nextcloud", key, "v", given()) is None
        assert len(run.calls) == 1, key
    # both attempts without a frame: remembered for the run
    run = Runner(lambda cmd: done(cmd, b"", b"Invalid data found when processing input", 1))
    fm = maker(tmp_path, run)
    assert fm.frame("nextcloud", "broken", "v", given()) is None
    assert fm.frame("nextcloud", "broken", "v", given()) is None
    assert len(run.calls) == 2


def test_non_jpeg_output_refused(tmp_path):
    for out in (b"<html>not a frame</html>", b"\xff\xd8\xff\xe0cut short", b"\x89PNG\r\n\x1a\nxx"):
        run = Runner(lambda cmd: done(cmd, out))
        fm = maker(tmp_path, run)
        assert fm.frame("nextcloud", "k", "v", given()) is None
        assert cached(tmp_path) == [] and len(run.calls) == 2


def test_undecodable_reported_once(tmp_path):
    run = Runner(lambda cmd: done(cmd, b"", b"[in#0 @ 0x1] Decoder (codec hevc) not found for input stream #0:0\n"
                                        b"Error opening input file %s.\n" % URL.encode(), 8))
    fm = maker(tmp_path, run, platform="linux")
    for key in ("a", "b", "a"):
        assert fm.frame("nextcloud", key, "v", given()) is None
    assert len(run.calls) == 2                                # "a" was not tried again in this run
    assert [e.code for e in fm.reports] == ["ffmpeg_cannot_decode"]
    err = fm.reports[0]
    assert "(hevc)" in err.message and URL not in err.message and "rpmfusion" in err.hint
    assert err.command == "sudo dnf swap ffmpeg-free ffmpeg --allowerasing" and err.command not in err.hint
    assert err.source is None and err.item is None            # nothing of a film or a path in it


def test_decoder_hint_names_the_command_for_each_system():
    assert frames.decoder_hint("win32") == (
        "In PowerShell, run this command to install the full build of ffmpeg. Then close cast-tv and start "
        "it again.", "winget install Gyan.FFmpeg")
    assert frames.decoder_hint("linux")[1] == "sudo dnf swap ffmpeg-free ffmpeg --allowerasing"
    assert frames.decoder_hint("darwin")[1] is None


def test_transient_failure_retried_after_expiry(tmp_path):
    clock = Clock()
    answers = [lambda cmd: (_ for _ in ()).throw(subprocess.TimeoutExpired(cmd, 30)),
               lambda cmd: done(cmd, FRAME)]
    run = Runner(lambda cmd: answers.pop(0)(cmd))
    fm = maker(tmp_path, run, clock=clock)
    assert fm.frame("nextcloud", "k", "v", given()) is None
    assert fm.retry_round("nextcloud", "k", "v") == 0
    clock.now += frames.RETRY_AFTER - 1
    assert fm.frame("nextcloud", "k", "v", given()) is None and len(run.calls) == 1   # still remembered
    clock.now += 2
    assert fm.retry_round("nextcloud", "k", "v") == 1         # the listing's URL gets &r=1
    assert fm.retry_round("nextcloud", "k", "v") == 1
    assert fm.frame("nextcloud", "k", "v", given()) == FRAME and len(run.calls) == 2
    assert fm.retry_round("nextcloud", "other", "v") == 0


def test_source_names_only():
    fm = FrameMaker("/nowhere", lambda e: None, which=lambda name: None)
    for bad in ("../x", "", "Next Cloud", "a/b"):
        with pytest.raises(ValueError):
            fm.clear(bad)


# ---------------------------------------------------------------- one grab per film, Disconnect, Quit
def test_one_grab_for_requests_at_once(tmp_path):
    for out_bytes, expect, calls in ((FRAME, FRAME, 1), (b"", None, 2)):
        go = threading.Event()
        run = Runner(lambda cmd: go.wait(5) and done(cmd, out_bytes, b"Invalid data found when processing input"))
        fm = maker(tmp_path / str(calls), run)
        out = []
        first = threading.Thread(target=lambda: out.append(fm.frame("nextcloud", "k", "v", given())))
        first.start()
        wait_for(lambda: len(run.calls) == 1)
        second = threading.Thread(target=lambda: out.append(fm.frame("nextcloud", "k", "v", given())))
        second.start()
        second.join(0.3)
        assert second.is_alive() and len(run.calls) == 1      # it waits for that grab, not for a slot of its own
        go.set()
        first.join(5)
        second.join(5)
        assert out == [expect, expect] and len(run.calls) == calls   # a failure is shared, too: two attempts, once


def test_failure_after_clear_not_remembered(tmp_path):
    go = threading.Event()
    answers = [lambda cmd: go.wait(5) and (_ for _ in ()).throw(subprocess.TimeoutExpired(cmd, 30))]
    run = Runner(lambda cmd: answers.pop(0)(cmd) if answers else done(cmd, FRAME))
    fm = maker(tmp_path, run)
    out = []
    t = threading.Thread(target=lambda: out.append(fm.frame("nextcloud", "k", "v", given())))
    t.start()
    wait_for(lambda: len(run.calls) == 1)
    fm.clear("nextcloud")                                     # Disconnect while ffmpeg runs, then it times out
    go.set()
    t.join(5)
    assert out == [None]
    assert fm.frame("nextcloud", "k", "v", given()) == FRAME   # signed in again: tried at once
    assert len(run.calls) == 2


def test_clear_forgets_failures(tmp_path):
    run = Runner(lambda cmd: (_ for _ in ()).throw(subprocess.TimeoutExpired(cmd, 30)))
    fm = maker(tmp_path, run)
    assert fm.frame("nextcloud", "k", "v", given()) is None
    assert fm.frame("nextcloud", "k", "v", given()) is None and len(run.calls) == 1
    fm.clear("folders")                                       # another source's frames
    assert fm.frame("nextcloud", "k", "v", given()) is None and len(run.calls) == 1
    fm.clear("nextcloud")
    assert fm.frame("nextcloud", "k", "v", given()) is None and len(run.calls) == 2


def test_frames_left_behind_are_reported(tmp_path, monkeypatch):
    fm = maker(tmp_path)
    assert fm.frame("nextcloud", "k", "v", given()) == FRAME
    fm.clear("nextcloud")
    assert fm.reports == [] and cached(tmp_path) == []
    assert fm.frame("nextcloud", "k", "v", given()) == FRAME
    monkeypatch.setattr(frames.shutil, "rmtree", lambda path, ignore_errors=False: None)   # a file held open
    fm.clear("nextcloud")
    (err,) = fm.reports
    assert err.code == "frames_not_cleared" and frames.shown(str(tmp_path / "frames" / "nextcloud")) in err.hint
    assert err.source is None and err.item is None
    folder = str(tmp_path / "frames" / "nextcloud")
    real_lstat = os.lstat

    def denied(path, *a, **k):                                # review F12: the folder cannot even be looked at
        if str(path) == folder:
            raise PermissionError(13, "Permission denied", path)
        return real_lstat(path, *a, **k)
    monkeypatch.setattr(frames.os, "lstat", denied)
    fm.clear("nextcloud")
    assert [e.code for e in fm.reports] == ["frames_not_cleared"] * 2


def test_hint_path_hides_the_account(tmp_path, monkeypatch):
    """Review F14: Diagnostics also reaches LAN clients; the folder is named without the account's own path."""
    local, home = tmp_path / "Local", tmp_path / "home"
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    win = os.path.join(str(local), "cast-tv", "cache", "frames", "nextcloud")
    nix = os.path.join(str(home), ".cache", "cast-tv", "frames", "nextcloud")
    assert frames.shown(win) == "%LOCALAPPDATA%" + win[len(str(local)):]
    assert frames.shown(nix) == "~" + nix[len(str(home)):]
    monkeypatch.delenv("XDG_CACHE_HOME", raising=False)
    odd = os.path.join(str(tmp_path), "custom", "cast-tv", "frames", "nextcloud")
    assert frames.shown(odd) == os.path.join("\u2026", "cast-tv", "frames", "nextcloud")   # review F19: its end only
    monkeypatch.setenv("XDG_CACHE_HOME", os.path.join(str(tmp_path), "custom"))
    assert frames.shown(odd) == "$XDG_CACHE_HOME" + odd[len(os.path.join(str(tmp_path), "custom")):]
    fm = maker(tmp_path / "home" / ".cache" / "cast-tv")
    monkeypatch.setattr(frames.shutil, "rmtree", lambda path, ignore_errors=False: None)
    os.makedirs(os.path.join(fm.root, "nextcloud"))
    fm.clear("nextcloud")
    (err,) = fm.reports
    assert str(tmp_path) not in err.hint and "~" in err.hint


def test_close_refuses_and_wakes(tmp_path):
    go = threading.Event()
    run = Runner(lambda cmd: go.wait(5) and done(cmd, FRAME))
    fm = maker(tmp_path, run)
    out = collections.defaultdict(list)

    def ask(k):
        out[k].append(fm.frame("nextcloud", k, "v", given()))
    slots = Slots(fm)
    busy = [threading.Thread(target=ask, args=(k,)) for k in ("a", "b")]
    for t in busy:
        t.start()
    wait_for(lambda: len(run.calls) == 2)                     # both slots taken
    queued = threading.Thread(target=ask, args=("c",), name="queued")   # waits for a slot
    same = threading.Thread(target=ask, args=("a",))          # waits for a's grab
    queued.start()
    same.start()
    wait_for(lambda: "queued" in slots.waiting)
    same.join(0.2)
    fm.close()                                                # Quit
    same.join(5)
    assert not same.is_alive()                                # woken at once, before a's ffmpeg ends
    go.set()
    for t in busy + [queued]:
        t.join(5)
    assert len(run.calls) == 2                                # c never ran
    assert out == {"a": [None, None], "b": [None], "c": [None]} and cached(tmp_path) == []
    assert fm.frame("nextcloud", "d", "v", given()) is None and len(run.calls) == 2


def test_own_ffmpeg_runs_and_close_stops_it(tmp_path):
    fm = FrameMaker(str(tmp_path), lambda e: None, which=lambda name: FF)   # no run given: it starts its own
    kw = {"stdin": subprocess.DEVNULL, "capture_output": True}
    got = fm._run_tracked([sys.executable, "-c", "import sys; sys.stdout.write('out'); sys.stderr.write('err')"],
                          timeout=30, **kw)
    assert (got.returncode, got.stdout, got.stderr) == (0, b"out", b"err")
    sleeper = [sys.executable, "-c", "import time; time.sleep(60)"]
    with pytest.raises(subprocess.TimeoutExpired):
        fm._run_tracked(sleeper, timeout=0.5, **kw)
    assert not fm._procs
    ended = []
    t = threading.Thread(target=lambda: ended.append(fm._run_tracked(sleeper, timeout=30, **kw)))
    t.start()
    wait_for(lambda: fm._procs)
    (proc,) = fm._procs
    started = time.monotonic()
    fm.close()                                                # Quit while ffmpeg runs
    assert proc.poll() is not None                            # stopped and reaped before close() returned
    t.join(10)
    assert not t.is_alive() and time.monotonic() - started < 10
    assert ended[0].returncode != 0 and not fm._procs
    with pytest.raises(OSError):
        fm._run_tracked(sleeper, timeout=30, **kw)            # nothing starts after Quit


def test_no_ffmpeg_starts_after_close(tmp_path, monkeypatch):
    """Review F11: an input still being opened when Quit comes starts no process."""
    started = []
    monkeypatch.setattr(frames.subprocess, "Popen", lambda *a, **k: started.append(a))
    fm = FrameMaker(str(tmp_path), lambda e: None, which=lambda name: FF)
    entered, go = threading.Event(), threading.Event()

    @contextlib.contextmanager
    def slow_input():
        entered.set()
        go.wait(5)
        yield "/films/a.mp4"
    out = []
    t = threading.Thread(target=lambda: out.append(fm.frame("folders", "k", "v", slow_input)))
    t.start()
    assert entered.wait(5)
    fm.close()
    go.set()
    t.join(5)
    assert out == [None] and started == [] and not fm._procs


def test_failed_wait_still_stops_the_process(tmp_path, monkeypatch):
    """Review F11: an error while waiting for ffmpeg kills it and keeps it tracked until then."""
    class Proc:
        def __init__(self, pipes_fail=1, ends=True):
            self.killed = False
            self.calls = 0
            self.waited = False
            self.pipes_fail, self.ends = pipes_fail, ends

        def communicate(self, timeout=None):
            self.calls += 1
            assert fm._procs == {self}                       # tracked while it may still run
            if self.calls <= self.pipes_fail:
                raise RuntimeError("interrupted")
            return b"", b""

        def kill(self):
            self.killed = True

        def wait(self, timeout=None):
            self.waited = True
            if not self.ends:
                raise subprocess.TimeoutExpired("ffmpeg", timeout)

        def poll(self):
            return -9 if self.killed and self.ends else None
    for pipes_fail, ends in ((1, True), (2, True), (2, False)):     # review F17: both pipe calls failing
        made = []
        monkeypatch.setattr(frames.subprocess, "Popen",
                            lambda *a, **k: made.append(Proc(pipes_fail, ends)) or made[-1])
        fm = FrameMaker(str(tmp_path), lambda e: None, which=lambda name: FF)
        with pytest.raises(RuntimeError):
            fm._run_tracked(["ffmpeg"], stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
        (proc,) = made
        assert proc.killed and proc.calls == 2 and proc.waited
        assert fm._procs == (set() if ends else {proc})       # an end not confirmed: close() still owns it


def test_shared_grab_gives_the_frame_without_a_cache(tmp_path):
    """Review F10: a request that waited for another's grab gets its frame, though the cache cannot keep it."""
    (tmp_path / "ro").write_bytes(b"not a folder")              # the cache folder cannot be made
    go = threading.Event()
    run = Runner(lambda cmd: go.wait(5) and done(cmd, FRAME))
    fm = maker(tmp_path / "ro", run)
    out = []
    first = threading.Thread(target=lambda: out.append(fm.frame("nextcloud", "k", "v", given())))
    first.start()
    wait_for(lambda: len(run.calls) == 1)
    second = threading.Thread(target=lambda: out.append(fm.frame("nextcloud", "k", "v", given())))
    second.start()
    second.join(0.3)
    go.set()
    first.join(5)
    second.join(5)
    assert out == [FRAME, FRAME] and len(run.calls) == 1


def test_stale_generation_refused(tmp_path):
    """Review F10: a caller that checked its source before a clear() gets nothing and leaves nothing."""
    run = Runner(lambda cmd: (_ for _ in ()).throw(subprocess.TimeoutExpired(cmd, 30)))
    fm = maker(tmp_path, run)
    seen = fm.generation("nextcloud")
    fm.clear("nextcloud")                                     # Disconnect after the source's own check
    assert fm.generation("nextcloud") == seen + 1
    assert fm.frame("nextcloud", "k", "v", given(), generation=seen) is None and run.calls == []
    run.answer = lambda cmd: done(cmd, FRAME)
    assert fm.frame("nextcloud", "k", "v", given(), generation=seen + 1) == FRAME


def test_cached_frame_refused_for_a_stale_generation(tmp_path):
    """Review F16: a caller from before a clear() gets nothing, even once the cache holds the frame again."""
    run = Runner()
    fm = maker(tmp_path, run)
    seen = fm.generation("nextcloud")
    fm.clear("nextcloud")
    assert fm.frame("nextcloud", "k", "v", given()) == FRAME   # signed in again: the frame is cached anew
    assert fm.frame("nextcloud", "k", "v", given(), generation=seen) is None
    assert fm.frame("nextcloud", "k", "v", given(), generation=seen + 1) == FRAME and len(run.calls) == 1
    fm.close()
    assert fm.frame("nextcloud", "k", "v", given()) is None    # nothing served after Quit


def test_queued_request_refuses_a_frame_cached_after_clear(tmp_path):
    """Review F16: a request queued for a slot before a clear() does not take the frame cached after it."""
    go = threading.Event()
    run = Runner(lambda cmd: go.wait(5) and done(cmd, FRAME))
    fm = maker(tmp_path, run)
    slots = Slots(fm)
    out = {}
    busy = [threading.Thread(target=lambda k=k: fm.frame("nextcloud", k, "v", given())) for k in ("a", "b")]
    for t in busy:
        t.start()
    wait_for(lambda: len(run.calls) == 2)                     # both slots taken
    queued = threading.Thread(target=lambda: out.setdefault("c", fm.frame("nextcloud", "c", "v", given())),
                              name="queued")
    queued.start()
    wait_for(lambda: "queued" in slots.waiting)               # past its cache check, waiting for a slot
    fm.clear("nextcloud")
    path = fm._path("nextcloud", "c", "v")                    # the new sign-in's frame, cached meanwhile
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(FRAME)
    go.set()
    for t in busy + [queued]:
        t.join(5)
    assert out == {"c": None} and len(run.calls) == 2


def test_decoder_reads_only_the_given_input(tmp_path):
    """Phase 2 review F2: ffmpeg opens a local file or the loopback URL only, through a film demuxer, both attempts."""
    from castlib import media
    run = Runner(lambda cmd: done(cmd, b"", b"", 1))          # no frame: both attempts run
    fm = maker(tmp_path, run)
    local = os.path.join(str(tmp_path), "Films", "a b.mp4")
    assert fm.frame("folders", "k", "v", given(local)) is None and len(run.calls) == 2
    assert fm.frame("nextcloud", "k", "v", given(URL)) is None and len(run.calls) == 4
    for (cmd, _), protocols in zip(run.calls, ("file", "file", "http,tcp", "http,tcp")):
        i = cmd.index("-i")
        assert cmd[cmd.index("-protocol_whitelist") + 1] == protocols and cmd.index("-protocol_whitelist") < i
        assert cmd[cmd.index("-format_whitelist") + 1] == frames.FORMATS and cmd.index("-format_whitelist") < i
    demuxer = {".mp4": "mov", ".m4v": "mov", ".mov": "mov", ".mkv": "matroska", ".webm": "matroska",
               ".avi": "avi", ".ts": "mpegts", ".m2ts": "mpegts", ".mpg": "mpeg", ".mpeg": "mpeg", ".wmv": "asf"}
    films = {ext for ext, mime in media.MIME.items() if mime.startswith("video/")}
    assert films == set(demuxer)                              # a new film type needs its demuxer here
    allowed = set(frames.FORMATS.split(","))
    assert set(demuxer.values()) <= allowed
    # phase 2 review F5: a raw MPEG-4 .m4v, and Nextcloud's other video types (3gp, vob, flv, ogv)
    assert {"m4v", "mov", "mpeg", "flv", "ogg"} <= allowed


def test_each_attempt_opens_its_input_again(tmp_path):
    """Phase 2 review F1: the second attempt asks the source again; a refusal then ends the grab, unremembered."""
    opened = []

    def checked(refuse_second):
        @contextlib.contextmanager
        def opened_input():
            opened.append(1)
            if refuse_second and len(opened) == 2:
                raise RuntimeError("the folder was removed")
            yield URL
        return opened_input
    run = Runner(lambda cmd: done(cmd, b"", b"", 1))          # the first attempt gives nothing: a second one
    fm = maker(tmp_path, run)
    assert fm.frame("nextcloud", "k", "v", checked(refuse_second=False)) is None
    assert len(opened) == 2 and len(run.calls) == 2           # one check per ffmpeg run
    opened.clear()
    assert fm.frame("nextcloud", "k2", "v", checked(refuse_second=True)) is None
    assert len(opened) == 2 and len(run.calls) == 3           # refused before the second run
    run.answer = lambda cmd: done(cmd, FRAME)
    assert fm.frame("nextcloud", "k2", "v", given()) == FRAME   # a refusal is not remembered as a failure


def test_broken_input_is_transient(tmp_path):
    """Review F13: when the source says the transfer broke, a grab without a frame is tried again later."""
    clock = Clock()

    def broken(src="http://127.0.0.1:8895/m/t/i"):
        @contextlib.contextmanager
        def opened():
            yield src
            raise frames.InputBroke("nextcloud")
        return opened
    run = Runner(lambda cmd: done(cmd, b"", b"[mov,mp4] moov atom not found", 1))   # no transport words at all
    fm = maker(tmp_path, run, clock=clock)
    assert fm.frame("nextcloud", "k", "v", broken()) is None
    assert len(run.calls) == 1                                # phase 2 review F1: no second attempt on a broken input
    clock.now += frames.RETRY_AFTER + 1
    assert fm.retry_round("nextcloud", "k", "v") == 1         # transient: the listing gives a new URL
    run.answer = lambda cmd: done(cmd, FRAME)
    assert fm.frame("nextcloud", "k2", "v", broken()) == FRAME   # a frame made before the break is kept
    assert len(cached(tmp_path)) == 1


# ---------------------------------------------------------------- real ffmpeg
def _make(ffmpeg, out, *args):
    subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-y", *args, str(out)], check=True, timeout=60,
                   capture_output=True)


def _colour(data):
    from PIL import Image
    with Image.open(io.BytesIO(data)) as im:
        rgb = im.convert("RGB")
        return rgb.size, rgb.getpixel((rgb.width // 2, rgb.height // 2))


def test_real_ffmpeg_frame(tmp_path):
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        pytest.skip("ffmpeg is not installed")
    films = tmp_path / "films"
    films.mkdir()
    enc = ["-c:v", "mpeg4", "-q:v", "3", "-g", "1000", "-sc_threshold", "1000000000", "-pix_fmt", "yuv420p"]
    rgb = films / "rgb.mp4"
    _make(ffmpeg, rgb, "-f", "lavfi", "-i", "color=c=0xFF0000:s=320x240:r=25:d=2",
          "-f", "lavfi", "-i", "color=c=0x00FF00:s=320x240:r=25:d=2",
          "-f", "lavfi", "-i", "color=c=0x0000FF:s=320x240:r=25:d=2",
          "-filter_complex", "[0][1][2]concat=n=3:v=1:a=0", "-force_key_frames", "0,2,4", *enc)
    late = films / "rgb-at-10s.mp4"                           # the same film, its timestamps from 10 s
    _make(ffmpeg, late, "-i", str(rgb), "-c", "copy", "-output_ts_offset", "10")
    one = films / "red-one-keyframe.mp4"
    _make(ffmpeg, one, "-f", "lavfi", "-i", "color=c=0xFF0000:s=320x240:r=25:d=3", *enc)
    short = films / "half-second.mp4"
    _make(ffmpeg, short, "-f", "lavfi", "-i", "color=c=0x0000FF:s=320x240:r=25:d=0.5", *enc)
    portrait = films / "portrait.mp4"
    _make(ffmpeg, portrait, "-f", "lavfi", "-i", "color=c=0x00FF00:s=128x720:r=25:d=2", *enc)
    others = {}                                               # phase 2 review F2: each listed container
    for ext, args in ((".mkv", ["-c:v", "mpeg4"]), (".avi", ["-c:v", "mpeg4"]), (".mov", ["-c:v", "mpeg4"]),
                      (".ts", ["-c:v", "mpeg2video"]), (".mpg", ["-c:v", "mpeg2video"]), (".wmv", ["-c:v", "wmv2"]),
                      (".m4v", ["-c:v", "mpeg4", "-f", "m4v"]),           # review F5: a raw MPEG-4 stream
                      (".flv", ["-c:v", "flv1"])):                        # review F5: a Nextcloud video type
        others[ext] = films / ("red" + ext)
        _make(ffmpeg, others[ext], "-f", "lavfi", "-i", "color=c=0xFF0000:s=320x240:r=25:d=2", *args)
    chain = films / "list.mp4"                                # a playlist named as a film: it names another file
    chain.write_text("ffconcat version 1.0\nfile rgb.mp4\n", encoding="utf-8")
    fm = FrameMaker(str(tmp_path / "cache"), lambda e: None)
    for ext, film in others.items():
        data = fm.frame("folders", str(film), "1", given(str(film)))
        assert data is not None and frames.is_jpeg(data), ext
    assert fm.frame("folders", str(chain), "1", given(str(chain))) is None   # never followed
    got = {}
    for film in (rgb, late, one, short, portrait):
        data = fm.frame("folders", str(film), "1", given(str(film)))
        assert data is not None and frames.is_jpeg(data), film.name
        got[film.name] = _colour(data)

    def is_(colour, pixel):
        r, g, b = pixel
        main = {"red": r, "green": g, "blue": b}[colour]
        return main > 150 and all(v < 100 for name, v in (("red", r), ("green", g), ("blue", b)) if name != colour)
    assert is_("green", got["rgb.mp4"][1]), got                     # the first keyframe at or after 1 s
    assert is_("green", got["rgb-at-10s.mp4"][1]), got              # measured from the film's own start
    assert is_("red", got["red-one-keyframe.mp4"][1]), got          # no keyframe after 1 s: the first one
    assert is_("blue", got["half-second.mp4"][1]), got              # shorter than 1 s: the first one
    for name, (size, _pixel) in got.items():
        assert max(size) <= 512, name
    assert got["portrait.mp4"][0][1] == 512 and got["portrait.mp4"][0][0] < 128     # 128x720 -> 92x512
