# Film tiles with a frame cast-tv makes itself — Implementation Plan

## Overview

A film tile without a preview from its source shows a frame of the film that cast-tv grabs
with the system's ffmpeg: Nextcloud films (the server makes none, roadmap S-19) and Folders
films (S-18). Without a usable ffmpeg the tile keeps its gradient and Diagnostics says once how
to install it. Frames are kept on disk, so a restart does not fetch the films again.

**Starts after PR #124 (S-18 Folders) is merged.** The branch `s19-film-thumbnails` is rebuilt
from that `main`; until then only this plan and its research exist. File references marked
`s18-local-folder:` are on that branch today and on `main` after the merge.

## Current State Analysis

- A film tile with no `thumb` shows the name-coloured gradient and a VIDEO label
  (`castlib/ui/index.html:211-212`, `castlib/ui/app.js:769-773`). Nextcloud sets `thumb` only
  when `nc:has-preview` is true (`castlib/sources/nextcloud.py:458`); for the owner's films it
  is false (`context/archive/2026-11-24-s17-nextcloud/research.md:87-99`). Folders sets no thumb
  for films (`s18-local-folder:castlib/sources/folders.py:248-253`).
- The thumb route prefers a source's `thumb_bytes` and answers 404 when it gives nothing,
  without trying `thumb()` (`s18-local-folder:castlib/api.py:337-345`). Nextcloud keeps server
  previews for photos through `thumb()` (`castlib/sources/nextcloud.py:604-615`), so it needs
  the fallback.
- ffprobe is the only subprocess today: a bare name on PATH, optional, monkeypatched in tests
  (`castlib/diagnostics.py:4-5`, `:16-23`). The injectable pattern is
  `which=shutil.which, run=subprocess.run` (`castlib/platform.py:84`, `:164`; `AGENTS.md`
  Definition of done).
- A remote film is reachable by ffmpeg without its credential: a registered `MediaItem` with
  `resolve` is relayed with Range at `/m/<token>/<id>` (`castlib/server.py:198-209`, `:280-281`,
  `:384-385`); the supervisor already runs ffprobe this way (`castlib/supervisor.py:343-355`).
  Sources have no reference to `app`; `app.py` wires attributes onto them after construction
  (`castlib/app.py:190-192`, `:242`).
- Version keys exist: Nextcloud's etag, else `modified:size` (`castlib/sources/nextcloud.py:599`);
  Folders' `st_mtime_ns:size` (`s18-local-folder:castlib/sources/folders.py:50-52`).
- Measured on the owner's 4K HEVC OM MOV: ~1.5 s per frame with `-skip_frame nokey -ss 1`; the
  MOV index is at the start of the file (`research.md`, Measurements).
- Neither Fedora Workstation nor Windows 11 installs ffmpeg; Fedora's `ffmpeg-free` cannot decode
  HEVC; the release bundles no binaries (`research.md`, Getting ffmpeg). Owner, 2026-12-12: use the
  system's ffmpeg, no bundling.

### Carried from predecessor

none — no Predecessor line

## Definitions

| Term | Decided meaning | Origin | On degenerate data | Verified by |
| ---- | --------------- | ------ | ------------------ | ----------- |
| film tile | A listing entry of kind `video` | product (FR-014, FR-016) | A photo keeps its own thumbnail path | `test_photo_keeps_server_preview` |
| no preview | Nextcloud: `has-preview` false; Folders: always (it makes none for films) | user (S-19 notes) | Nextcloud film with `has-preview` true keeps the server's preview | `test_film_with_server_preview_keeps_it` |
| the frame | The first keyframe at or after 1 s; when there is none, the film's first keyframe; both sides at most 512 px, aspect kept | user (2026-12-12, plan review F1) | A film shorter than 1 s, or with one keyframe at its start (long GOP), gives its first keyframe; a portrait film is at most 512 px tall; a black opening longer than 1 s gives a black tile (accepted) | `test_real_ffmpeg_frame` (normal, long-GOP, short, portrait fixtures), `test_second_attempt_only_without_output`, row 1.5 |
| ffmpeg missing | No `ffmpeg` found on PATH: films keep the gradient; Diagnostics gets one entry per run with the install command for this system | user (2026-12-12) | Found but cannot decode the film (Fedora `ffmpeg-free` and HEVC): the same placeholder, one Diagnostics entry naming the codec problem | `test_missing_ffmpeg_reported_once`, `test_undecodable_reported_once`, row 2.5 |
| edited film | A new version key gives a new frame; the old one ages out | code (existing keys), confirmed by the owner's choice of a version-keyed disk cache | Same path, same size, new mtime: new frame. A Nextcloud file with no etag and an unchanged `modified:size` keeps its old frame (accepted limitation; WebDAV gives an etag in practice, plan review F8) | `test_new_version_new_frame` |

## Desired End State

- In the Nextcloud tab and the Folders tab, film tiles show a frame of the film when ffmpeg can
  decode it; photos and films with a server preview are unchanged.
- Frames are JPEG files in `<cache dir>/frames/<source>/`, named by a hash of the account or
  path, the id and the version; at most 100 MB in all, oldest removed first. Nextcloud
  Disconnect and Folders "Remove all folders" delete that source's frames.
- No ffmpeg: gradient tiles, one Diagnostics entry with the install command; nothing else.
- Verify: `pytest` (fake ffmpeg everywhere, a real-ffmpeg test where ffmpeg exists), then the
  manual rows on Fedora (Nextcloud, Folders) and Windows (before and after installing ffmpeg).

### Key Discoveries:

- The media route checks only the token and the item id, so ffmpeg can read through
  `http://127.0.0.1:<port>/m/<token>/<id>` (`castlib/server.py:198-209`).
- `Errors.push` keeps every entry (`castlib/app.py:105-110`): "once per run" is the frame
  maker's own flag, not the store's.
- CI installs no ffmpeg (`.github/workflows/test.yml`): every test uses the injected `run`
  except one that skips when `shutil.which("ffmpeg")` is None.

## What We're NOT Doing

- Bundling ffmpeg or PyAV in the release (owner, 2026-12-12; licence and size in `research.md`).
- Frames for GoPro, OneDrive, Google Photos (they give previews) or CLI local files (no tiles).
- Choosing a "best" frame (`thumbnail` filter) or a frame by duration fraction.
- Capping the bytes ffmpeg reads through the relay; row 1.5 measures it on the real server.
- Grabbing from an already downloaded copy of a Nextcloud film.
- Clearing a single folder's frames on Folders "Remove" (they age out of the 100 MB cache).

## Implementation Approach

One frame maker owned by the app (`castlib/frames.py`): it finds ffmpeg once, runs it with a
timeout under a limit of two at a time, keeps a disk cache and a per-run memory of failures, and
reports a missing or unusable ffmpeg once. Sources only say what to read: Nextcloud a
`MediaItem` the maker registers for the grab and removes afterwards (read through cast-tv's own
loopback media URL), Folders the checked real path. Listings give a film a thumb URL with `?v=`
only when ffmpeg was found, so a machine without it never requests frames.

## Critical Implementation Details

- **Ordering:** the frame maker reads the source only after the cache misses; a Folders film is
  read after `_checked` returns, exactly as photos are. A Nextcloud grab item is removed from the
  registry in a `finally`, so a failed or timed-out grab leaves no reachable media URL.
- **Command (checked with ffmpeg 9.0.3 on 2026-12-12):** first attempt `ffmpeg -v error
  -skip_frame nokey -ss 1 -noaccurate_seek -i <src> -vf "select='gte(t,0)',scale=w='min(512,iw)':h='min(512,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2"
  -frames:v 1 -q:v 4 -f mjpeg pipe:1`: `-ss 1` is measured from the film's own start, the seek
  lands on the keyframe before that point, only keyframes are decoded, and timestamps come out
  relative to the seek point, so `select='gte(t,0)'` keeps the first keyframe at or after 1 s
  into the film whatever its first timestamp (plan review F14: `-copyts` with `gte(t,1)` picked
  the wrong frame for a film starting at 10 s). When it gives no JPEG (whatever the exit code: 8
  and 234 were seen) and it was not a timeout, an unreadable input or a missing decoder, run the
  second attempt: `-skip_frame nokey -i <src>` with the scale only, which gives the first
  keyframe. The plain accurate seek (`-ss 1` without `select`) returned nothing for a film with
  keyframes at 0, 2 and 4 s, so it is not used. Seen: a red/green/blue film with keyframes at 0,
  2, 4 s gives green (mpeg4, x264, and the x264 copy with its timestamps starting at 10 s); the
  owner's OM MOV (keyframes every 0.5 s) gives a frame in 0.85 s; a 3 s single-keyframe film and
  a 0.5 s film give nothing at the first attempt and their first frame at the second; a 128x720
  film comes out 92x512. The output must start with a JPEG signature before it is cached or
  served.
- **Ordering under concurrency (plan review F2, F6):** the maker takes a grab slot first, then
  calls the source's `open_input` (which for Folders runs `_checked` at that moment), then runs
  ffmpeg. Each source has a generation number, bumped by `clear(source)`; a grab records the
  generation when it starts and does not write its result if the generation changed. Writing a
  file, evicting to the 100 MB cap and `clear` all happen under one cache lock.
- **Folders checks twice (plan review F9):** `thumb_bytes` runs `_checked` before asking the
  maker, so a cache hit is served only for a file still inside an added root, unswapped, and with
  the version the key carries; `open_input` runs `_checked` again once the slot is held.

## Phase 1: The frame maker and Nextcloud films

### Overview

Build `castlib/frames.py`, wire it into the app and the thumb route, and give Nextcloud films
without a server preview a frame.

### Changes Required:

#### 1. Frame maker

**Files**: `castlib/frames.py`, `castlib/errors.py` (errors.py added by owner decision 2026-12-20, manual row 2.4)

**Intent**: Grab one frame with the system ffmpeg, keep it on disk, and report once when ffmpeg
is missing or cannot decode.

**Contract**: `FrameMaker(cache_root, report, which=shutil.which, run=None)`: without `run` the
maker starts ffmpeg itself (`Popen`, known from its start until it has ended) so that `close()`
can stop it; tests pass a `subprocess.run` stand-in (owner decision 2026-12-20, phase 1 review F6,
F11);
`available() -> bool` (ffmpeg found, looked up once); `frame(source, key, version, open_input)
-> bytes | None` where `open_input()` returns a context manager yielding the input (a path or a
URL), is called only once a grab slot is held, and may raise to refuse; it is called again for
each ffmpeg attempt, so the second attempt reads an input the source has just checked again, and
a refusal then ends the grab without remembering a failure (owner decision 2026-12-20, phase 2
review F1). ffmpeg reads only the input it is given: `-protocol_whitelist file` for a path,
`http,tcp` for the loopback URL, and `-format_whitelist` naming the demuxers of the film types
cast-tv lists (`mov,matroska,avi,mpegts,mpeg,mpegvideo,asf`), so a file that names further inputs
(a playlist, a concat list) gives no frame (owner decision 2026-12-20, phase 2 review F2); the list
also holds `m4v` (a raw MPEG-4 `.m4v`), `flv` and `ogg` (Nextcloud's `.flv` and `.ogv`), and any
other type keeps the gradient (owner decision 2026-12-20, phase 2 review F5); `key` is the stable
identity inside the source (never written in clear: the filename is
`sha256(source, key, version)`); `clear(source)` bumps the source's generation, forgets its
remembered failures and deletes its folder under the cache lock, and reports `frames_not_cleared`
(the folder named without the account's path) unless the folder is confirmed gone.
`generation(source)` and `frame(..., generation=)`: a caller that read the generation before its
own source check gets `None`, and leaves nothing, once a `clear()` moved it on. Requests for one
film share one grab and its result, the frame itself even when the cache cannot keep it.
`open_input`'s context may raise `InputBroke` on exit: a grab without a frame is then transient,
and no second attempt runs on that input.
`close()` (Quit, before the server stops) refuses new grabs and new ffmpeg starts, wakes waiting
requests, kills the running ffmpeg and waits at most 2 s for it (owner decision 2026-12-20, phase 1
review F2, F5, F10–F14). At most 2 ffmpeg processes at once, 30 s timeout. Failures are
classified: a film ffmpeg read but could not turn into a frame (both attempts, or a missing
decoder) is remembered for the run; a timeout, an unreadable input or a relay/network error is
remembered for 5 minutes, then tried again (plan review F5). `retry_round(source, key, version)`
gives a number that grows each time such a failure expires; listings put it in the thumb URL
(`&r=<n>`), so a folder opened again after the expiry asks for the frame anew (plan review F10). Cache: `<cache_root>/frames/
<source>/<hash>.jpg`, written atomically, total ≤ 100 MB, oldest (mtime) removed at write.
`note_film_listed()`: a source calls it whenever a listing it returns holds a film that needs a
generated frame (a Nextcloud film with a server preview does not); when ffmpeg is missing, the
first call reports `ffmpeg_missing` (plan review F4, F13).
`report(CastError)` is called at most once per run per problem: `ffmpeg_missing` (hint: the
install command for this system — Fedora `sudo dnf install ffmpeg` with RPM Fusion enabled,
Windows `winget install Gyan.FFmpeg`) and `ffmpeg_cannot_decode` (stderr names a missing
decoder). The command is the error's own `command` field (`CastError.command`, in `as_dict()`):
Diagnostics shows it in a box with a Copy command button, and the hint refers to it instead of
repeating it; a system with no single command (neither Windows nor Linux) gets none (owner
decision 2026-12-20, manual row 2.4).

#### 2. App wiring, the thumb route and the relay's byte count

**Files**: `castlib/app.py`, `castlib/api.py`, `castlib/relay.py`, `castlib/items.py`, `castlib/ui/app.js`, `castlib/ui/index.html`, `castlib/ui/style.css` (items.py and style.css added by owner decision 2026-12-20, phase 1 review F13, F20)

**Intent**: Create one frame maker per app with `config.cache_dir()` and `errors.push`, hand it
to the sources that make frames, and let the thumb route fall back to `thumb()` when
`thumb_bytes` gives nothing.

**Contract**: `app.frames`; `src.frames = app.frames` for Nextcloud and Folders, plus
`src.media_url_for` (a callable that registers a `MediaItem` with `debug` set from `app.debug`,
yields `http://127.0.0.1:<port>/m/<token>/<id>`, and removes it on exit) for Nextcloud (plan
review F11). A failed tile image hides that element only, as before S-19: both tile `<img>`
elements in `castlib/ui/index.html` use `@error="thumbFailed($el, it.thumb)"` and
`x-effect="thumbRetry($el, it.thumb)"`, which shows the element again when its URL changes (`&r=`
after the expiry; F10, F15); `castlib/ui/style.css` hides `.tile .thumb img[hidden]`, which its
`display: block` otherwise undid (owner decision 2026-12-20, phase 1 review F4, F9, replacing the
page-wide failed-URL map). `_thumb`:
`thumb_bytes` first; if it returns `None`, `thumb()`; if that is `None`, 404. The relay, in
debug mode (`-d`), ends each transfer's log line with the bytes actually written to the client,
so row 1.5 can read what one frame cost (plan review F7). When its upstream ends before the length
promised to the client, or fails mid-way, the relay closes the connection and sets
`item.upstream_broke`; `app.frame_url` then raises `frames.InputBroke` (owner decision 2026-12-20,
phase 1 review F3, F13).

#### 3. Nextcloud films

**File**: `castlib/sources/nextcloud.py`

**Intent**: A film with `has-preview` false gets
`/api/sources/nextcloud/thumb/<id>?v=<etag>` in its listing entry when `frames.available()`,
and `thumb_bytes` returns its frame.

**Contract**: `thumb_bytes(source_id) -> tuple[bytes, str] | None`: `None` for photos and for
films with a server preview (the route then uses `thumb()`). `list()` calls
`frames.note_film_listed()` when its page holds a film without a server preview. The frame key is the account
(server URL and login) plus the file id, so two accounts never share a frame. `disconnect()`
calls `frames.clear("nextcloud")`.

#### 4. Tests

**Files**: `tests/test_frames.py`, `tests/test_nextcloud.py`, `tests/test_api.py`, `tests/test_ui.py`, `tests/test_relay.py`

**Intent**: Cover the maker with an injected `run` (command, timeout, limit of two, cache
hit/miss, version change, eviction past 100 MB, failure memory, once-only reports, short-film
retry, non-JPEG output refused), one real-ffmpeg grab skipped without ffmpeg (a 2 s `lavfi`
test film made by ffmpeg in `tmp_path`), the Nextcloud film path through the fake server and the
media URL (the item is gone from the registry afterwards; the app password never appears in the
ffmpeg arguments), and the route fallback.

**Contract**: named tests include `test_missing_ffmpeg_reported_once` (repeated Nextcloud
listings with a film give one Diagnostics entry; a listing without films gives none),
`test_undecodable_reported_once`, `test_second_attempt_only_without_output` (no retry after a
timeout or a missing decoder), `test_transient_failure_retried_after_expiry`,
`test_new_version_new_frame`, `test_cache_stays_under_limit` (two grabs finishing at once),
`test_clear_during_grab_writes_nothing`, `test_grab_item_removed_after`,
`test_password_not_in_ffmpeg_args`, `test_photo_keeps_server_preview`,
`test_film_with_server_preview_keeps_it`, `test_disconnect_clears_frames`,
`test_relay_logs_bytes_written` (an app started with debug logs the byte count of a frame
grab; without debug it logs nothing), `test_server_preview_films_give_no_hint` (a listing of
server-preview films only, and a mixed one), `test_expired_failure_changes_the_url`,
`test_failed_tile_shows_again_with_a_new_url` (UI driver with probe elements: a failed image
hides; the same element given a new `&r=` URL shows again; the unchanged URL stays hidden; plus
checks that both tile templates in `index.html` use `thumbFailed($el, …)` and
`thumbRetry($el, …)` and that `style.css` hides `img[hidden]`; plan review F15, phase 1 review
F4, F9), and
`test_real_ffmpeg_frame`: fixtures made by ffmpeg in `tmp_path` whose keyframes differ in colour
(red from 0 s, green from 2 s, blue from 4 s, keyframes forced at 0, 2 and 4 s; the same film
with its timestamps starting at 10 s; a 3 s red film
with one keyframe; a 0.5 s film; a 128x720 portrait film); asserts the first two fixtures give
the green frame (first keyframe at or after 1 s into the film), the single-keyframe film the red one, a JPEG for
each, both sides at most 512 and the portrait one 512 tall; skipped where ffmpeg is absent
(plan review F12).

### Success Criteria:

#### Automated Verification:

- pyflakes is clean: `.venv/bin/python -m pyflakes castlib tests` — at planning: exit 0
- The full test suite passes: `.venv/bin/python -m pytest` — at planning: exit 0 (the new tests do not exist yet)
- The frame tests pass: `.venv/bin/python -m pytest tests/test_frames.py` — not run: needs Phase 1 output
- app.js parses: `node --check castlib/ui/app.js` — at planning: exit 0

#### Manual Verification:

- Fedora (ffmpeg from RPM Fusion): Claude empties `~/.cache/cast-tv/frames` and starts the branch window with `-d`; in the cast-tv window the owner opens the Nextcloud tab, then `Pictures` → `OM Workspace` → a day → `video`; every film tile turns from the gradient into a frame, photos keep the server preview. Claude reads the per-transfer byte counts from the debug log and times the last tile, and writes both down
- Fedora: the owner closes the window with its close button; Claude starts it again; the same folder shows its frames at once and the debug log shows no new relay transfers; then the owner presses Disconnect in the Nextcloud tab and Claude checks `~/.cache/cast-tv/frames/nextcloud` is gone

**Implementation Note**: Manual checks are acceptance. `/rune-implement` commits a phase once its
automated verification passes, then asks the human about these.

---

## Phase 2: Folders films

### Overview

Give Folders films the same frame, read from the checked file.

### Changes Required:

#### 1. Folders source

**File**: `castlib/sources/folders.py`

**Intent**: A film gets a thumb URL with `?v=<mtime_ns-size>` when `frames.available()`;
`thumb_bytes` grabs it from the real path, with `_checked` run inside `open_input`, after the
grab slot is held; "Remove all folders" clears the Folders frames.

**Contract**: the frame key is the normalised real path (hashed into the filename, never stored
in clear); `open_input` raises when `_checked` refuses (removed root, swapped file), and runs
before each ffmpeg attempt, the second one included (owner decision 2026-12-20, phase 2 review F1);
`list()` calls `frames.note_film_listed()` when its page holds a film; `disconnect()` calls
`frames.clear("folders")`; photos are unchanged. Each page's film tiles are made when the page is
returned, not once in the folder snapshot, with `&r=<n>` from
`frames.retry_round("folders", key, version)` when it is above 0, as Nextcloud does (owner
decision 2026-12-20, phase 1 review F7; `follow-ups/review-fixes.md`). `thumb_bytes` reads
`frames.generation("folders")` before its own checks and passes it to `frame(..., generation=)`
(owner decision 2026-12-20, phase 1 review F10).

#### 2. Tests

**File**: `tests/test_folders.py`

**Intent**: Film tiles get a thumb only when ffmpeg is available; the grab reads the checked
path; a film swapped for a link outside the root gets no frame; a LAN client still gets 403;
Remove all folders clears the frames. Path checks in JSON text compare the JSON form
(`lessons.md`, "Look for a path in JSON text in its JSON form").

**Contract**: named tests include `test_film_frame_from_checked_path`,
`test_film_without_ffmpeg_keeps_placeholder` (and one Diagnostics entry across repeated
listings), `test_film_link_out_gets_no_frame`, `test_queued_grab_rechecks_the_file` (the file
is swapped for a link out, or its root removed, while the grab waits for a slot: no frame, ffmpeg
never runs), `test_cached_frame_rechecked` (with a frame already cached: the root removed, the
file swapped for a link out, the file edited — no stale frame is served, plan review F9),
`test_remove_all_clears_frames`.

### Success Criteria:

#### Automated Verification:

- pyflakes is clean: `.venv/bin/python -m pyflakes castlib tests` — at planning: exit 0
- The full test suite passes: `.venv/bin/python -m pytest` — at planning: exit 0

#### Manual Verification:

- Fedora: in the cast-tv window's Folders tab, the owner adds `~/Nextcloud/Pictures/OM Workspace` and `~/OneDrive/Dokumenty/Videos` and opens a folder with films in each; every film tile turns into a frame; then the owner presses Remove all folders twice and Claude checks `~/.cache/cast-tv/frames/folders` is gone (surface by owner decision 2026-12-20, phase 2 review F4) — surface: castlib/sources/folders.py, castlib/frames.py, castlib/app.py, castlib/api.py, castlib/ui/app.js, castlib/ui/index.html, castlib/ui/style.css
- Windows 11: in PowerShell `where.exe ffmpeg` prints that it finds nothing; in the cast-tv window the owner opens a Folders folder with films: the tiles keep the gradient and the Diagnostics panel shows one "Film thumbnails need ffmpeg" entry with `winget install Gyan.FFmpeg` in its own box and a Copy command button that copies it (owner decision 2026-12-20); the owner runs that in PowerShell, closes cast-tv with its close button and starts it again from a new PowerShell window; the same folder's film tiles show frames (surface by owner decision 2026-12-20, phase 2 review F4; errors.py added by owner decision 2026-12-20, row 2.4) — surface: castlib/sources/folders.py, castlib/frames.py, castlib/errors.py, castlib/app.py, castlib/api.py, castlib/ui/app.js, castlib/ui/index.html, castlib/ui/style.css

---

## Phase 3: Documents

### Overview

Record the feature and its ffmpeg requirement.

### Changes Required:

#### 1. README, PRD, roadmap

**Files**: `README.md`, `context/foundation/prd.md`, `context/foundation/roadmap.md`

**Intent**: Tell users that film tiles need ffmpeg and how to install it; record the behaviour
in the requirements; close the roadmap's S-19 questions.

**Contract**: README: Nextcloud and Folders sections say film tiles show a frame when ffmpeg is
installed (Fedora from RPM Fusion; Windows `winget install Gyan.FFmpeg`), the "Where files live"
table gains `frames/` under the cache dir, Limitations drops "Folders films have no thumbnail
yet". PRD: FR-014 and FR-016 gain the frame sentence; the Non-Functional dependencies line names
ffmpeg as optional and external. Roadmap: S-19 row and block get Change ID
`s19-film-thumbnails` and status `in-progress`, and the "index at the end" line is corrected
(the OM MOV index is at the start).

### Success Criteria:

#### Automated Verification:

- The full test suite still passes: `.venv/bin/python -m pytest` — at planning: exit 0

#### Manual Verification:

- The owner reads the README film-thumbnail lines and the PRD sentence in the pull request and confirms they match what the window does — surface: README.md, context/foundation/prd.md

---

## Testing Strategy

### Unit Tests:

- `castlib/frames.py` with an injected `which` and `run`: command shape, timeout, two at a
  time, cache key and eviction, failure memory, once-only reports, short-film retry, JPEG check.

### Integration Tests:

- Nextcloud: fake server plus the app's media route; the grab reads through
  `127.0.0.1/m/<token>/<id>` with Range, the item is removed afterwards, the password never
  reaches ffmpeg's arguments.
- Folders: grab from the checked path; host-only refusal unchanged.
- One real ffmpeg grab of a generated 2 s film, skipped where ffmpeg is absent (CI installs none).

### E2E Tests:

- None. The one changed image behaviour (hide on failure, show again for a new URL) lives in
  `app.js` state that the UI driver tests (`test_failed_tile_shows_again_with_a_new_url`); the
  templates only call it, which `test_ui.py` checks statically. The UI change also runs
  `node --check castlib/ui/app.js` (AGENTS.md).

### Manual Testing Steps:

1. Fedora, Nextcloud tab, `OM Workspace` video folder: frames on every film; note time and bytes.
2. Restart: frames come from the cache; Disconnect empties the Nextcloud frames folder.
3. Folders tab: frames on films of two folders; Remove all folders empties its frames folder.
4. Windows 11 without ffmpeg: one Diagnostics entry; with `winget install Gyan.FFmpeg`: frames.

## Performance Considerations

- ~1.5 s per 4K HEVC frame on this laptop; two at a time keeps the UI's own requests flowing.
- Nextcloud bytes per frame over the real link are unknown (loopback upper bound 31-53 MB);
  row 1.5 measures them. The disk cache makes it a one-time cost per film version.

## Migration Notes

None: a new cache folder, created on first use.

## References

- Research: `context/changes/s19-film-thumbnails/research.md`
- Folders photo thumbnails: `s18-local-folder:castlib/sources/folders.py:325-354`
- ffprobe through the media URL: `castlib/supervisor.py:343-355`

## Progress

> Convention: `- [ ]` pending, `- [x]` done, `- [-]` not applicable (` — n/a: <reason>` required). Append ` — <commit sha>` when a step lands. A Manual row takes ` — accepted at <full sha>` when a human confirms it. Do not rename step titles. See `references/progress-format.md`.

### Phase 1: The frame maker and Nextcloud films

#### Automated

- [x] 1.1 pyflakes is clean — d62b005
- [x] 1.2 The full test suite passes — d62b005
- [x] 1.3 The frame tests pass — d62b005
- [x] 1.4 app.js parses — d62b005

#### Manual

- [x] 1.5 Fedora: Nextcloud film tiles show frames; time and bytes written down — accepted at 51b63760076a0c3324028cbbfe9489ebeb1c556e
- [x] 1.6 Fedora: frames come from the cache after a restart; Disconnect empties them — accepted at 51b63760076a0c3324028cbbfe9489ebeb1c556e

### Phase 2: Folders films

#### Automated

- [x] 2.1 pyflakes is clean — 51de232
- [x] 2.2 The full test suite passes — 51de232

#### Manual

- [x] 2.3 Fedora: Folders film tiles show frames; Remove all folders empties them — accepted at 69244ec4c76c5015864b3035f57985f2e385b416
- [x] 2.4 Windows 11: Diagnostics entry without ffmpeg; frames after winget install — accepted at 7ed15e73db07fb83c163af96ef7adacf4f8c0e6a

### Phase 3: Documents

#### Automated

- [x] 3.1 The full test suite still passes — ceb29a7

#### Manual

- [x] 3.2 The owner reads the README film-thumbnail lines and the PRD sentence — accepted at 39d050bce2bb1edc7c9576ddcbaee2f816530be4
