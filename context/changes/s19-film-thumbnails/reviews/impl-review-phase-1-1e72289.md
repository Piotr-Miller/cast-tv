<!-- IMPL-REVIEW-REPORT -->
# Implementation Review: Film tiles with a frame cast-tv makes itself

- **Plan**: context/changes/s19-film-thumbnails/plan.md
- **Scope**: Phase 1 (phases 1–3)
- **Session**: fresh
- **Base**: 8dee878a183fc15b61394c2797ab54d5ed6fe00b (merge-base)
- **Head**: 1e7228955bd50182cdf3b6895a5d76d7e25ac2d8
- **Worktree**: included(context/changes/s19-film-thumbnails/plan.md)
- **Checks ran at**: 1e7228955bd50182cdf3b6895a5d76d7e25ac2d8
- **Manual acceptance**: 0 of 2 confirmed — pending: 1.5, 1.6
- **Date**: 2026-12-20
- **Verdict**: NEEDS ATTENTION
- **Findings**: 0 critical, 6 warnings, 2 observations

## Verdicts

| Dimension | Verdict |
|-----------|---------|
| Plan Adherence | WARNING |
| Scope Discipline | PASS |
| Safety & Quality | WARNING |
| Architecture | PASS |
| Pattern Consistency | PASS |
| Success Criteria | WARNING |

## Findings

### F1 — Nextcloud frame URLs omit account identity

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — real tradeoff that merits review
- **Dimension**: Plan Adherence
- **Location**: castlib/sources/nextcloud.py:469
- **Detail**: The disk key includes the server and login. The image URL includes only the file ID, version, and retry round. If two accounts use the same combination in one UI session, the browser can reuse a previous account's frame for up to an hour under the cache policy in `castlib/api.py:386`. The current page also reuses failure state keyed by that URL. This bypasses the intended separation of accounts at the browser layer.
- **Fix**: Scope generated thumbnail URLs to an opaque account or connection identifier, verify that it matches the current connection before serving a generated frame, and test account switching with overlapping IDs and versions.
  - Strength: The browser cache and UI failure state follow the same account boundary as the disk cache.
  - Tradeoff: Requires a URL and route change plus an account-switch test. A connection identifier would also discard the browser's entry when repeatedly connecting to the same account.
  - Confidence: HIGH — the generated URL and the one-hour cache policy are explicit.
  - Blind spot: The frequency of identical versions across the owner's servers was not measured.
- **Decision**: ACCEPTED — owner 2026-12-20 (Lead's recommendation): the photo previews' URL (`/api/sources/nextcloud/thumb/<id>`, the same one-hour browser cache) has carried no account since S-17; a frame URL is reused across accounts only for the same file id and the same etag, which on one server is the same shared film and so the same frame. Not fixed.

### F2 — Disconnect can leave cached film frames on disk

- **Severity**: ⚠️ WARNING
- **Impact**: 🔬 HIGH — shared cache behavior needs a design decision
- **Dimension**: Safety & Quality
- **Location**: castlib/frames.py:249
- **Detail**: `clear()` suppresses filesystem errors, so a failed removal can leave JPEGs while Disconnect reports success. Cache locking and generation numbers are also per app, whereas instances listening on different ports use the same cache directory. An in-progress write in the other instance can repopulate the directory after removal. The same lock boundary weakens the shared cache size guarantee.
- **Fix**: Coordinate invalidation, writes, and eviction for the shared cache across instances. Report a failed purge through Diagnostics while completing sign-out, and test a purge failure and a writer finishing after invalidation.
  - Strength: Aligns the deletion guarantee with the directory's lifetime and keeps a filesystem problem visible to the owner.
  - Tradeoff: Requires cross-process coordination, including recovery when a process stops during a write.
  - Confidence: HIGH — deletion errors are suppressed and neither lock spans processes.
  - Blind spot: A native deletion failure and a second cast-tv process were not exercised in this review.
- **Decision**: FIXED — in part, owner 2026-12-20: `clear()` checks the folder is gone and otherwise reports `frames_not_cleared` to Diagnostics, naming the folder to delete, while Disconnect completes; `clear()` also forgets the source's remembered failures (with F5). The cross-process part is ACCEPTED: a second cast-tv needs another `--port`, and both then share one cache folder; not coordinated. Test `test_frames_left_behind_are_reported`; siblings: castlib/sources/folders.py n/a now (Remove all folders calls the same `clear()` in Phase 2); reopened: none

### F3 — A short relay response can leave the tile blank until restart

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — real tradeoff that merits review
- **Dimension**: Plan Adherence
- **Location**: castlib/relay.py:121
- **Detail**: The relay can end an upstream response early after sending its headers. The frame maker classifies the result solely by FFmpeg's output and a short list of stderr messages. If FFmpeg sees an incomplete stream as a generic input or decode failure on both attempts, `castlib/frames.py:301` remembers it for the run, defeating the planned five-minute retry after a network interruption.
- **Fix**: Detect upstream read errors and premature EOF against a known length, following `castlib/downloads.py:194`. Close the incomplete response and let the grab classify a known transport failure as transient.
  - Strength: Recognizes the failure at the boundary that observed it and preserves the retry policy across FFmpeg builds.
  - Tradeoff: Needs a way to communicate relay outcomes to the corresponding grab while preserving regular playback behavior.
  - Confidence: MED — the missing transport signal and fallback are clear. A specific FFmpeg response to a truncated transfer was not verified here.
  - Blind spot: The real Nextcloud relay and Fedora FFmpeg have yet to be exercised for row 1.5.
- **Decision**: FIXED — fix differently, owner 2026-12-20: the relay closes the connection when its upstream ends before the length promised to the client (`castlib/relay.py`), so ffmpeg prints `Stream ends prematurely` (libavformat/http.c) instead of waiting, and that message (with `Chunked encoding ended`) counts as a transient failure in `castlib/frames.py`. Tests `test_upstream_that_breaks_off_ends_the_response` (3 cases; each failed after 5 s without the fix) and the `cut` case of `test_second_attempt_only_without_output`; siblings: castlib/server.py n/a (a local file that shrinks already closes the connection), castlib/downloads.py n/a (writes to disk, serves no client); reopened: none

### F4 — A temporary image failure can hide an ordinary preview for the life of the page

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — real tradeoff that merits review
- **Dimension**: Plan Adherence
- **Location**: castlib/ui/app.js:854
- **Detail**: Both tile templates now consult a page-wide failed-URL map. Ordinary previews use stable URLs and have no retry-round parameter. After an image error, navigating away and reopening its folder can create a new image element that remains hidden even if the image is available again. The old element-local flag was discarded when the tile was removed.
- **Fix**: Scope ordinary preview failures to each image attempt and allow unchanged URLs to retry when a listing reopens. Keep retry-round behavior for generated frames in both templates and test recovery for an unchanged preview URL.
  - Strength: Restores recovery for existing photo and film previews and preserves generated-frame fallback.
  - Tradeoff: Both tile templates need consistent state and tests for each type of image.
  - Confidence: HIGH — the map is written on error and has no removal path.
  - Blind spot: The review used the UI driver and source inspection. The desktop WebView was not used for this check.
- **Decision**: FIXED — fix differently, owner 2026-12-20: no page-wide map; a failed image hides that element only (`thumbFailed($el, it.thumb)`), as before S-19, so a tile made again tries its picture again; `x-effect="thumbRetry($el, it.thumb)"` shows the same element again when its URL changes (`&r=`). Test `test_failed_tile_shows_again_with_a_new_url` (the UI driver resolves `{"$": name}` arguments to probe elements); siblings: castlib/ui/index.html both tile templates (session strip and folder list) fixed; reopened: none

### F5 — Concurrent requests duplicate grabs and publish failures after Disconnect

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — real tradeoff that merits review
- **Dimension**: Safety & Quality
- **Location**: castlib/frames.py:268
- **Detail**: Both requests can miss the cache and start work for the same film. The slot is released before publishing the frame or recording a failure, and the failure path does not check the generation. With an injected runner, two requests for the same key made two calls. A timeout completed after `clear()` and suppressed a fresh call for that key. The first case can use both slots for one film and duplicate Nextcloud transfers. The second can leave a tile blank after Disconnect and reconnect to the same account.
- **Fix**: Share a pending result per source, key, version, and generation, following the photo preparation pattern at `castlib/photos.py:349`. Publish success or failure before waking duplicate callers, and reject results from a cleared generation.
  - Strength: Deduplicates transfer work and makes both result paths respect invalidation.
  - Tradeoff: Must handle a refused input and wake all waiters when a grab ends.
  - Confidence: HIGH — both behaviors were confirmed with an injected runner and temporary caches.
  - Blind spot: Transfer savings depend on how often different windows request the same tile together.
- **Decision**: FIXED — Fix, owner 2026-12-20: requests for one film and generation share one grab (`_pending`, set after the frame or the failure is kept); a failure is remembered only when the generation is unchanged, and `clear()` forgets the source's failures. Tests `test_one_grab_for_requests_at_once`, `test_failure_after_clear_not_remembered`, `test_clear_forgets_failures`; siblings: none (`FrameMaker.frame` is the only grab path; Folders uses it in Phase 2); reopened: none

### F6 — Quit does not stop queued or active frame grabs

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — real tradeoff that merits review
- **Dimension**: Safety & Quality
- **Location**: castlib/app.py:446
- **Detail**: The shutdown steps cancel playback and close the HTTP server but do not close the frame maker. A waiting thumbnail handler can acquire a slot during shutdown and start FFmpeg. Active children are managed by `subprocess.run` on daemon request threads and can outlive the app that enforces the timeout.
- **Fix**: Give the app-owned frame maker a shutdown step before closing the relay. Reject new work, wake queued callers, and stop and reap tracked children within the existing quit budget.
  - Strength: Avoids frame work after closing cast-tv and follows the app's existing orderly shutdown.
  - Tradeoff: Requires explicit child lifecycle management and verification on both supported platforms.
  - Confidence: HIGH for the missing lifecycle guard. Child lifetime after app exit was not measured.
  - Blind spot: The Windows and Fedora bundled binaries were not used for this shutdown check.
- **Decision**: FIXED — Fix, owner 2026-12-20: `FrameMaker.close()` refuses new grabs, wakes requests waiting for one and kills the ffmpeg processes it runs (`_run_tracked`, the default runner, keeps each `Popen`); `App.close()` calls it right after cancelling tasks, before the server stops. Tests `test_close_refuses_and_wakes`, `test_own_ffmpeg_runs_and_close_stops_it` (a real child process, killed), `test_quit_stops_frames`; siblings: none (`castlib/frames.py` runs the only ffmpeg); reopened: none

### F7 — Later listing pages can carry an expired retry URL

- **Severity**: 👁️ OBSERVATION
- **Impact**: 🏃 LOW — quick decision with a narrow fix
- **Dimension**: Plan Adherence
- **Location**: castlib/sources/nextcloud.py:536
- **Detail**: The folder snapshot builds image URLs for every page before splitting it into chunks. If the owner reopens a folder before a later-page film's failure expires and clicks Load more after expiry, the cached page still returns the URL the UI already hid.
- **Fix**: Compute retry rounds when returning each page and extend the expiry test to cover a continuation page.
- **Decision**: FIXED — Fix, owner 2026-12-20: `NextcloudSource.list()` makes each page's tiles when the page is returned. Test `test_later_page_gets_the_new_url`; siblings: castlib/sources/folders.py n/a now (its films get no frame URL before Phase 2) — queued in follow-ups/review-fixes.md for Phase 2; reopened: none

### F8 — The cache test checks eviction only after a serial write

- **Severity**: 👁️ OBSERVATION
- **Impact**: 🏃 LOW — quick decision with a narrow fix
- **Dimension**: Success Criteria
- **Location**: tests/test_frames.py:124
- **Detail**: The two concurrent writes total 2,004 bytes under the 2,500-byte cap. A later serial write crosses the cap. The test can pass without checking eviction when concurrent completions cross the limit.
- **Fix**: Seed an older frame before releasing both grabs, then assert the cap and surviving frames immediately after both threads finish.
- **Decision**: FIXED — Fix, owner 2026-12-20: an older frame is seeded, then two grabs finishing at once cross the cap; the cap and the survivors are checked right after both. Siblings: none (test only); reopened: none

## Review Notes

- **Bookkeeping in diff**: context/changes/s19-film-thumbnails/change.md, context/changes/s19-film-thumbnails/plan-brief.md, context/changes/s19-film-thumbnails/plan.md, context/changes/s19-film-thumbnails/research.md, context/changes/s19-film-thumbnails/reviews/plan-review.md
- The existing worktree edit adds the Phase 1 SHA suffixes to Progress. All four point to the recorded head.
- The core paths match the design. The app owns the maker, generated frames use system FFmpeg and temporary loopback items, and `thumb()` remains the fallback for source previews. Both extra files are supporting changes. `castlib/config.py` corrects its cache docstring. `tests/conftest.py` keeps the suite independent of the host's FFmpeg installation.
- Four of seven lessons directly applied to review and preflight, covering written manual evidence, branch and PR checks, reachable manual instructions, and JSON path assertions. The applicable plan and test changes follow them.
- Acceptance script exit 0. Both Fedora observations are pending. The relay's debug `wrote` counter is downstream payload bytes. If an upstream server ignores Range, bytes read and discarded by the relay are additional to the logged count.
- Scoped mutation testing was skipped because this repository configures no mutation runner.
- The full suite used the standard Windows environment. A temporary FFmpeg 9.0.2 Gyan Essentials executable was added to PATH for the focused rerun only and removed afterward. No Fedora run or GitHub Actions run for this head was available.

## Automated Verification

| Row | Command | Result |
|-----|---------|--------|
| 1.1 | `.venv/Scripts/python.exe -m pyflakes castlib tests` | Exit 0, no output |
| 1.2 | `.venv/Scripts/python.exe -m pytest -rs` | Exit 0, 829 passed, 11 skipped in 270.29 s |
| 1.3 | `.venv/Scripts/python.exe -m pytest tests/test_frames.py -rs` | Exit 0, 13 passed and 1 skipped on the standard PATH. Rerun with temporary FFmpeg 9.0.2, exit 0 and 14 passed in 4.88 s |
| 1.4 | `node --check castlib/ui/app.js` | Exit 0, no output |
