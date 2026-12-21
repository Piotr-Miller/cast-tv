---
date: 2026-12-12T14:16:46+01:00
researcher: Claude (Opus 5.5)
git_commit: 6e4ab9f
branch: s19-film-thumbnails
repository: cast-tv
topic: "How cast-tv can make a film tile's frame itself, for Nextcloud and Folders films"
tags: [research, codebase, thumbnails, ffmpeg, nextcloud, folders, packaging]
status: complete
last_updated: 2026-12-12
last_updated_by: Claude (Opus 5.5)
---

# Research: a film frame made by cast-tv for Nextcloud and Folders tiles

**Date**: 2026-12-12T14:16:46+01:00
**Researcher**: Claude (Opus 5.5)
**Git Commit**: 6e4ab9f (main; the Folders source is on `s18-local-folder`, PR #124, cited as
`s18-local-folder:<path>:<line>`)
**Branch**: s19-film-thumbnails
**Repository**: cast-tv

## Research Question

Film tiles show a frame of the film that cast-tv makes itself when the source gives no preview:
Nextcloud first (roadmap S-19), and Folders films (S-18) get the same frame. What exists today,
what a frame costs on the owner's films, and what it takes to have ffmpeg on Fedora and Windows.

## Summary

- **Nothing makes a frame today.** A film tile with no `thumb` shows the name-coloured gradient
  with a VIDEO label (`castlib/ui/index.html:211-212`, `castlib/ui/app.js:769-773`). Nextcloud
  sets `thumb` only when `nc:has-preview` is true (`castlib/sources/nextcloud.py:458`), which is
  false for all of the owner's films. Folders sets `thumb=None` for films
  (`s18-local-folder:castlib/sources/folders.py:248-253`).
- **The pieces exist.** cast-tv already runs `ffprobe` on its own media URL for a relayed item, a
  URL that carries only the run's media token (`castlib/supervisor.py:343-355`). Folders already
  has the shape a frame needs: `thumb_bytes` with a `(token, version)` LRU and a `?v=` URL
  (`s18-local-folder:castlib/sources/folders.py:325-354`). Nextcloud records carry an etag, the
  natural version key (`castlib/sources/nextcloud.py:599`).
- **Cost, measured on the owner's 4K HEVC OM MOV** (633 MB, 135 Mbit/s, ffmpeg 9.0.3 on this
  laptop, 8 cores): about **1.5 s** per frame with keyframe-only decoding
  (`-skip_frame nokey -ss 1`), 3.3-5.9 s with full decoding; a 320 px JPEG of 11-13 KB.
- **The OM MOV index is at the start, not the end.** The roadmap's "its index sits at the end"
  (`context/foundation/roadmap.md:276-277`) is wrong for these files: `moov` at byte 24
  (~110 KB), then `free` padding, `mdat` from 7.67 MB, in both files checked.
- **ffmpeg is not there by default.** Neither Fedora Workstation nor Windows 11 installs the
  ffmpeg CLI; Fedora's own `ffmpeg-free` cannot decode HEVC (the owner's films), only the RPM
  Fusion `ffmpeg` can. The release bundles no binaries (`packaging/build_nuitka.py:66-102`).
- **Bundling is a licence question.** cast-tv is "All rights reserved" (`LICENSE.md:3`). Ready
  ffmpeg binaries for Windows (gyan.dev, imageio-ffmpeg) are GPLv3; PyAV wheels (~30 MB) decode
  H.264 and HEVC, but their build metadata contradict each other on GPL vs LGPL.

## Detailed Findings

### Thumbnails today

- `Entry.thumb` is `/api/sources/<name>/thumb/<id>` or `None` (`castlib/sources/base.py:28`);
  each source answers `thumb(source_id) -> Upstream | None` (`castlib/sources/base.py:68`).
- `GET /api/sources/<name>/thumb/<id>` (`castlib/api.py:30`, `:229-233`) opens the upstream URL
  with a 20 s timeout, reads at most 8 MiB, accepts only sniffed raster types and answers with
  `Cache-Control: private, max-age=3600` (`castlib/api.py:287-324`). The server caches nothing.
- On `s18-local-folder` the route prefers a source's `thumb_bytes` and sends it with
  `_send_image` (`s18-local-folder:castlib/api.py:337-345`, `:381-389`).
- UI: an `<img>` only when `it.thumb` is set, hidden on `@error` (`castlib/ui/index.html:211-212`,
  `:435-436`); behind it the gradient from `hueOf` (`castlib/ui/app.js:769-773`,
  `castlib/ui/style.css:154-155`).

### Nextcloud films

- PROPFIND asks for `nc:has-preview` (`castlib/sources/nextcloud.py:47-48`, parsed at `:445`);
  `thumb` is the server's `/core/preview` only when it is true (`:43`, `:458`).
- A film is cast by downloading it whole first (`MediaItem(download=True)`,
  `castlib/sources/nextcloud.py:597-601`; `castlib/supervisor.py:266-270`;
  `castlib/downloads.py:42-70`: one download at a time, LRU 4 GiB / 16 files).
- Before a cast, a film is relayed with `Range` from WebDAV (`castlib/server.py:280-281`,
  `castlib/relay.py:35-36`); the s17 spike saw WebDAV answer 206
  (`context/archive/2026-11-24-s17-nextcloud/research.md:131-132`).
- The media URL is `/m/<token>/<id>` with a per-process token (`castlib/server.py:374`,
  `:395-396`), served for registered items only (`:198-209`). Items are registered during a cast
  (`castlib/supervisor.py:278-287`); a frame grab for an uncast film would register a temporary
  item, as the roadmap idea says, so ffmpeg never sees the app password.
- The version key exists: etag, else `modified:size` (`castlib/sources/nextcloud.py:599`).

### Folders films (`s18-local-folder`)

- Host-only source; ids are an HMAC of the real path (`folders.py:96-101`, `:218-220`).
- `_checked` re-checks the file before every read (`folders.py:293-315`); `thumb_bytes` returns
  `None` for films (`:331-332`), otherwise builds a 512 px JPEG cached by `(id, version)` in an
  LRU of 200 (`:41`, `:333`, `:350-353`); the version is `st_mtime_ns:size` (`:50-52`).
- A Folders film is a local file: ffmpeg can read the checked real path directly, with no media
  URL. The read happens after `_checked`, as for photos.

### ffmpeg in cast-tv today

- Only `castlib/diagnostics.py` runs a subprocess: `ffprobe` for `explain_failure`
  (`:16-23`, 90 s timeout) and `check_codecs` (`:46-59`, 20 s). It is optional: missing ffprobe
  gives no answer (`:4-5`). It is a bare `"ffprobe"` on PATH, no `shutil.which`, and not behind
  an injectable; tests monkeypatch module names (`tests/conftest.py:256`,
  `tests/test_supervisor.py:62`).
- The injectable pattern used elsewhere: `run=subprocess.run` (`castlib/platform.py:84`),
  `which=shutil.which, popen=subprocess.Popen` (`castlib/platform.py:164`). AGENTS.md wants
  OS-specific calls behind one (`AGENTS.md:36-38`).

### Concurrency

- `ThreadingTCPServer`, one daemon thread per connection, no pool (`castlib/server.py:358-359`);
  no lock around API dispatch (`castlib/app.py:700-702`). A slow frame blocks only its own
  connection, but a folder of lazy `<img>` tiles opens many at once; browsers keep ~6 per host,
  so 1.5 s grabs could queue the UI's own polling behind them (inference, not measured). A
  bounded worker (one or two ffmpeg processes at a time) is the obvious guard.

### Measurements (2026-12-12, this laptop, ffmpeg 9.0.3 from RPM Fusion)

Material: `~/Nextcloud/Pictures/OM Workspace/2026_07_22/video/P7222519.MOV` (633,106,944 B,
HEVC 4096x2160, 37.5 s, 135 Mbit/s); served by a scratch Range server on loopback that logs
bytes sent; output `-vf scale=320:-2 -q:v 4 -f mjpeg`.

| Input | Options | Requests | Bytes sent (upper bound) | Time |
| --- | --- | --- | --- | --- |
| HTTP | `-ss 1` | 2 (`bytes=0-`, `bytes=7667704-`) | 33.7 MB | 3.50 s |
| HTTP | `-ss 4` | 2 | 31.1 MB | 5.87 s |
| HTTP | `-skip_frame nokey -ss 1` | 1-2 | 52-53 MB | 1.57-2.02 s |
| file | `-ss 1` | - | - | 3.33 s |
| file | `-skip_frame nokey -ss 1` | - | - | 1.50 s |

- Every frame was 320x168, 11-13 KB.
- Requests are open-ended (`bytes=N-`) and ffmpeg closes early; on loopback the server pushes
  far ahead, so "bytes sent" is an upper bound, not what ffmpeg needed. Over a real link to
  Nextcloud the read-ahead is bounded by the link, but nothing caps it.
- Atom layout of two OM MOVs: `ftyp@0 moov@24 (~110 KB) free (~7.5 MB) mdat@7667704`: the
  index is at the start.
- The external agent measured a 113 MB 1080p H.264 file with `moov` at the end: input `-ss 30`
  jumps to the end for `moov`, then reads near the seek point, ~7.5 MB in 0.27 s; output seeking
  read 64.6 MB sequentially in 3.88 s.

### Getting ffmpeg (checked 2026-12-12)

- Command: input seeking (`-ss` before `-i`, "seeks in this input file to position… to the
  closest seek point before position", https://ffmpeg.org/ffmpeg.html), `-frames:v 1`,
  `-f mjpeg pipe:1` (tested). The `thumbnail` filter decodes ~100 frames by default
  (https://ffmpeg.org/ffmpeg-filters.html): too slow here.
- Fedora: `dnf repoquery` shows `ffmpeg-free` in Fedora `updates` and `ffmpeg` in
  `rpmfusion-free-updates`. Fedora's decoder list
  (https://src.fedoraproject.org/rpms/ffmpeg/raw/rawhide/f/enable_decoders, raw file) has
  `libopenh264` and no `hevc`: **`ffmpeg-free` cannot decode the owner's HEVC films.** The
  Workstation `multimedia` group installs GStreamer plugins, not the ffmpeg CLI (local dnf
  metadata).
- Windows: winget `Gyan.FFmpeg` ("License: GPL-3.0", full build) and `Gyan.FFmpeg.Essentials`
  (https://github.com/microsoft/winget-pkgs/tree/master/manifests/g/Gyan/FFmpeg/9.1, gh API).
  That Windows 11 ships no ffmpeg is prior knowledge, unverified.
- Bundling (PyPI JSON API, gh API):

  | Option | Windows x64 | Linux x86_64 | Licence |
  | --- | --- | --- | --- |
  | PyAV `av` 19.1.0 wheel | 30.1 MB | 29.6 MB | BSD-3 wrapper; libavcodec reports "LGPL version 3 or later" but its configure line has libx264/libx265 without `--enable-gpl` (contradiction, unresolved) |
  | imageio-ffmpeg 0.8.2 wheel | 38.9 MB | 68.0 MB | binary is gyan.dev essentials / BtbN gpl: GPL |
  | BtbN static | gpl 206 / lgpl 179 MB zip | gpl 64 / lgpl 59 MB tar.xz | GPL or LGPL builds |
  | gyan.dev 9.1 | essentials 36 MB 7z | - | GPLv3 |

  PyAV's wheel loads `av.Codec('h264','r')` and `av.Codec('hevc','r')`. Pillow only identifies
  MPEG (https://pillow.readthedocs.io/en/stable/handbook/image-file-formats.html): a frame needs
  ffmpeg, as a CLI or through PyAV.
- cast-tv's licence is "All rights reserved" (`LICENSE.md:3`). Shipping a GPL ffmpeg inside the
  release, or an LGPL one, carries obligations the owner has to weigh; this research does not
  give legal advice.

## Code References

- `castlib/sources/base.py:28`, `:68` - `Entry.thumb`, `Source.thumb`
- `castlib/api.py:26-30`, `:229-233`, `:287-324` - the thumb route and its limits
- `s18-local-folder:castlib/api.py:337-345`, `:381-389` - `thumb_bytes` preferred, `_send_image`
- `castlib/sources/nextcloud.py:43`, `:47-48`, `:445`, `:458`, `:597-601` - preview, has-preview, resolve
- `s18-local-folder:castlib/sources/folders.py:41-52`, `:248-253`, `:293-354` - thumb cache, version, `_checked`, `thumb_bytes`
- `castlib/server.py:198-209`, `:280-281`, `:358-359`, `:374`, `:395-396` - media URL, relay, threads, token
- `castlib/supervisor.py:278-287`, `:343-355` - item registration; ffprobe through the media URL
- `castlib/diagnostics.py:4-5`, `:16-23`, `:46-59` - the only subprocess (ffprobe)
- `castlib/platform.py:84`, `:164` - the injectable pattern for subprocess and `which`
- `castlib/ui/index.html:211-212`, `:435-436`; `castlib/ui/app.js:769-773` - tile image and placeholder
- `packaging/build_nuitka.py:1-21`, `:66-102` - the Nuitka onefile build; no bundled binaries
- Tests: `tests/test_api.py:365`, `:399`; `tests/test_nextcloud.py:986` (FakeNextcloud `:202-246`, film blob `:231`); `s18-local-folder:tests/test_folders.py:311`, `:323`

## Architecture Insights

- A frame is a source-level `thumb_bytes`, like Folders photos: the route already prefers it, the
  cache key is `(id, version)`, and the URL's `?v=` busts the browser cache.
- Two read paths: Folders reads the checked local file; Nextcloud reads through cast-tv's own
  media URL (a temporary registered item, Range, the run's token only), never with the app
  password on a command line. The existing ffprobe-through-media-URL code is the precedent.
- ffmpeg stays optional, like ffprobe: found with an injectable `which`, run with an injectable
  `run`, with a timeout; missing or failing means the placeholder, never an error banner.
- A bounded worker keeps grabs from starving the UI's own requests.

## Historical Context (from prior changes)

- `context/foundation/roadmap.md:261-277` - S-19: owner's words 2026-11-25, the media-URL idea,
  "keep the placeholder when ffmpeg is missing (the release does not carry it)".
- `context/archive/2026-11-24-s17-nextcloud/research.md:87-99` - `has-preview` false for all 13
  films; film preview 404.
- `context/archive/2026-11-24-s17-nextcloud/research.md:317-342` - Storage Share has the Movie
  provider but no `preview_ffmpeg_path`, and Hetzner's occ cannot set it: server-side film
  previews are closed.
- `context/archive/2026-11-18-s16-faster-start/plan.md:34`, `:42` - Linux release 154.8 MB,
  Nuitka reads its whole cache on start: a bundled ffmpeg adds to start-up cost too.

## Related Research

- `context/archive/2026-11-24-s17-nextcloud/research.md` - Nextcloud previews and the film relay.
- `context/archive/2026-12-11-s18-local-folder/research.md` - the Folders source and its
  thumbnails.

## Open Questions

1. **Where ffmpeg comes from** (owner): require a system ffmpeg and keep the placeholder when it
   is missing; bundle PyAV (~30 MB per platform); or bundle a static ffmpeg. Decides the
   install story, the release size and the licence question.
2. **Licence** (owner): PyAV's build metadata contradict each other (LGPL label, GPL encoders);
   the Windows CLI builds are GPLv3; cast-tv is "All rights reserved".
3. **Bytes over a real link**: the loopback numbers are upper bounds. What ffmpeg pulls from the
   owner's Nextcloud per frame, and whether a byte cap in cast-tv's relay is needed, is measured
   only through the real server.
4. **Which frame**: 1 s in (keyframe) vs a fraction of the duration; a black opening frame is
   possible on camera films.
5. **When to make them**: on demand per visible tile (lazy `<img>`), with one or two ffmpeg
   processes at a time, or in the background after a listing.
6. **Windows**: confirm on the next Windows visit that `where ffmpeg` finds nothing on a clean
   profile, and that the winget Gyan build decodes the OM HEVC MOV.
   - 2026-12-19, the owner's Windows 11 Pro laptop (the owner's own profile, not a clean one):
     `where.exe ffmpeg` printed `INFO: Could not find files for the given pattern(s).`, so no
     ffmpeg is on the path. The winget build's decode of the OM HEVC MOV is still open; plan row
     2.4 covers it.
7. **Roadmap fix**: the S-19 block says the OM MOV index is at the end; it is at the start.

## Acceptance notes

### Row 2.4 — 2026-12-20, the owner's Windows 11 Pro laptop (the owner's own profile), commit 261fcef

- **Before:** `where.exe ffmpeg` printed `INFO: Could not find files for the given pattern(s).`
  (Claude, the same day); no cast-tv was running.
- **Without ffmpeg:** the owner started this branch's cast-tv from PowerShell
  (`.venv\Scripts\python -m castlib`) and, in the cast-tv window's Folders tab, opened a folder of
  their own films (MP4/MOV). The film tiles kept the gradient; the Diagnostics panel held exactly
  one "Film thumbnails need ffmpeg" entry naming `winget install Gyan.FFmpeg`.
- **Install:** the owner closed cast-tv with its close button and ran `winget install Gyan.FFmpeg` in
  PowerShell. It installed FFmpeg 9.1 (`9.1-full_build-www.gyan.dev`) under
  `%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg_…\ffmpeg-9.1-full_build\bin`, which it added
  to the user's `Path`.
- **With ffmpeg:** started again from a new PowerShell window, the same folder's film tiles showed
  frames. The owner: "all ok".
- **Asked for:** the command should be easy to copy. Owner decision: the entry shows the command in
  its own box with a Copy command button. This changes the row's surface (`castlib/frames.py`,
  `castlib/ui/index.html`, `castlib/errors.py`), so the row is confirmed again at the new revision
  before it is ticked.
- **Real ffmpeg test:** with that `bin` folder first on `PATH`, `tests/test_frames.py::
  test_real_ffmpeg_frame` passed (every container in it, `.m4v` and `.flv` included), and the full
  suite gave 870 passed, 14 skipped.

### Row 2.4 re-check — 2026-12-20, the same laptop, commit 7ed15e7

- **Setup:** in a new PowerShell window, ffmpeg's folder was taken off that window's `Path` only;
  `where.exe ffmpeg` printed `INFO: Could not find files for the given pattern(s).` and this
  branch's cast-tv was started from that window.
- **Without ffmpeg:** in the Folders tab, the same folder's film tiles kept the gradient. The
  Diagnostics panel held one "Film thumbnails need ffmpeg" entry with `winget install Gyan.FFmpeg`
  in its own box and a Copy command button. Copy command showed "Copied.", and the text pasted
  into Notepad was the command.
- **With ffmpeg:** cast-tv closed with its close button and started from a new PowerShell window
  with the usual `Path`; the same folder's film tiles showed frames. The owner: "ok".

### Row 3.2 — 2026-12-20, read on GitHub (PR #131) from the Windows 11 laptop, commit 39d050b

- **Material:** as Claude pointed to them: the README's *Film thumbnails* section (install on
  Fedora and Windows, the Diagnostics entry with its Copy command button, what is read, retries,
  the film types that get a frame, the frames cache) and `context/foundation/prd.md`'s lines on
  film frames (FR-014 Nextcloud films, FR-016 Folders films, the dependencies line). The README's
  other film-thumbnail lines (the install section, "Where files live", Limitations) are in the
  same PR diff but were not pointed to separately.
- **Seen:** the owner read them and answered "ok"; nothing to change.

### Row 2.3 — 2026-12-21, the owner's laptop on Fedora 45, commit e1e28ad

- **Run by Claude, at the owner's request** ("rob to za mnie, nie mam czasu"): this branch's
  cast-tv started with `.venv/bin/python -m castlib -d`, its UI driven through a Chrome tab on
  `http://127.0.0.1:8895/ui/` (the same server as the cast-tv window). ffmpeg 9.0.3 from RPM
  Fusion; `~/.cache/cast-tv/frames` did not exist before the run.
- **Differences from the row's text:** the two folders were added by path, with the same
  `POST /api/sources/folders/connect` the Folders tab's path field sends, because the
  Choose folder… dialog is a desktop dialog the agent cannot click. `~/OneDrive/Dokumenty/Videos`
  is empty on this Fedora, so `~/OneDrive/Videos` (the one MP4 film there) stood in for it.
- **Films:** in the Folders tab, `OM Workspace` → `2026_07_25` → `video` (P7252701.MOV 2.1 GB,
  P7252725.MOV 1.2 GB, P7252727.MOV 424.7 MB, the OM camera's MOV): all three tiles turned from
  the gradient into a frame (512×288, read from the page) within 1.2 s of opening the folder; the
  frames (18.8-24.4 kB) appeared under `~/.cache/cast-tv/frames/folders`. Then `Videos`
  (`Przejazd - SuperCars.mp4`, 395.4 MB): its tile showed a frame (512×288) within 1 s.
- **Remove all folders:** the first click turned the button into "Remove all folders?", the
  second removed them; two seconds later `~/.cache/cast-tv/frames/folders` was gone, the tab said
  disconnected and `folders.json` held no roots.
- **After:** the owner's three earlier folders (`~/Nextcloud`, `~/OneDrive/Pictures`,
  `~/OneDrive/Pictures/ControlCenter4`) were added back by path; same ids, names and order.

### Row 1.5 — 2026-12-21, the owner's laptop on Fedora 45, commit 15aad45

- **Run by Claude, at the owner's request:** this branch's cast-tv started with
  `.venv/bin/python -m castlib -d`, its UI driven through a Chrome tab on
  `http://127.0.0.1:8895/ui/` (the same server as the cast-tv window); ffmpeg 9.0.3 from RPM
  Fusion; `~/.cache/cast-tv/frames/nextcloud` did not exist. Nextcloud was not connected on this
  Fedora: Claude pressed Connect with the owner's Storage Share address, and the owner signed in
  and granted access in the browser. (At 19:36 the server answered 502 "Site under maintenance";
  it was back at 20:04.)
- **Films:** Nextcloud tab, `Pictures` → `OM Workspace` → `2026_07_25` → `video`, opened at
  20:12:27.0. All three tiles turned from the gradient into a frame (512×288, read from the
  page). Frames written at 20:12:29.6, 20:12:29.8 and 20:12:31.5: the last tile about 4.5 s after
  the folder opened. Two grabs ran at once; the third started when one finished (20:12:29.8).
- **Bytes through the relay** (the debug log's `-> wrote N bytes`; each film: a 2 MiB read from the
  start, then one read from offset 7667704):

  | Film | Size | Read for the frame |
  |---|---|---|
  | P7252701.MOV | 2,293,180,416 B | 2,097,152 + 36,438,016 = 38,535,168 B |
  | P7252725.MOV | 1,242,746,368 B | 2,097,152 + 50,069,504 = 52,166,656 B |
  | P7252727.MOV | 445,296,640 B | 2,097,152 + 34,340,864 = 36,438,016 B |

  127.1 MB in all for three films, within the plan's loopback estimate of 31-53 MB per frame.
- **Photos:** in `2026_07_25` itself, all 56 photo tiles loaded the server's preview (1024×768);
  no frame was written and the log showed no relay transfer for them.

### Row 1.6 — 2026-12-21, the same laptop and session, commit 15aad45

- **Restart:** cast-tv was stopped with SIGINT, which is what Ctrl+C sends; it printed `Stopped.`.
  Claude cannot click the window's close button. It was started again the same way, with
  a new log.
- **From the cache:** the Chrome tab reloaded, Nextcloud tab, the same folder opened at 20:13:40:
  all three tiles showed their frames (512×288) at once. The new debug log held no `[tv]` relay
  line, and the three cached frames kept their 20:12 times.
- **Disconnect:** Claude pressed Disconnect (Forget this sign-in on this computer) in the Nextcloud
  tab; three seconds later `~/.cache/cast-tv/frames/nextcloud` was gone and the source reported
  disconnected with nothing stored. A Folders frame written at 20:12:50 (not from the Chrome
  tab) stayed in `frames/folders`: Disconnect cleared only Nextcloud's frames. Nextcloud needs
  Connect again on this Fedora.
