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

## Re-review 2 (2026-12-20)

- **Scope**: Phase 1 (phases 1–3)
- **Session**: fresh
- **Base**: 1e7228955bd50182cdf3b6895a5d76d7e25ac2d8 (previous round)
- **Head**: 086c22d70d08c7d19c21dd74e6fcf47750b048c3
- **Worktree**: excluded (clean at review start)
- **Checks ran at**: 086c22d70d08c7d19c21dd74e6fcf47750b048c3
- **Manual acceptance**: 0 of 2 confirmed — pending: 1.5, 1.6
- **Verdict**: NEEDS ATTENTION
- **Findings**: 0 critical, 5 warnings, 2 observations
- **Closes**: F7, F8
- **Notes**: Bookkeeping in diff includes `change.md`, `plan.md`, `follow-ups/review-fixes.md` and this report under the change folder. The owner decisions on F1 and multi-process F2 stand. F7 is covered by the returned continuation page receiving a new retry URL after expiry while preserving list order. F8 seeds an older frame and checks eviction right after the two concurrent writes. Four of seven lessons directly applied to review and preflight. Mutation testing was skipped because the repository configures no runner.

### F9 — A failed tile image stays visible despite its hidden flag

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — quick decision with a narrow fix
- **Dimension**: Safety & Quality
- **Location**: castlib/ui/style.css:155
- **Detail**: F4 removed the page-wide failure map and correctly resets the element on a URL change. The replacement uses the native `hidden` property, but the tile stylesheet applies `display: block` to the image. With the actual template, JavaScript and stylesheet in headless Chrome, an error set `hidden=true` while the computed display stayed `block`. A new URL correctly cleared the flag. The unit test only sees the flag, so the broken image can still cover the intended placeholder.
- **Fix**: Add a tile-scoped rule that hides images with the `hidden` attribute and verify computed display through a failed image and URL retry in both tile templates.
- **Decision**: FIXED — Fix, owner 2026-12-20: `castlib/ui/style.css` hides `.tile .thumb img[hidden]` (its specificity beats the tile's `display: block`). Test: `test_failed_tile_shows_again_with_a_new_url` checks the rule; the computed display in the desktop window is seen at manual row 1.5. Siblings: both tile templates (session strip, folder list) sit in `.tile .thumb`, so one rule covers both; reopened: none

### F10 — Shared grabs publish an inconsistent result

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — real tradeoff that merits review
- **Dimension**: Safety & Quality
- **Location**: castlib/frames.py:318
- **Detail**: F5 now coalesces duplicate requests and prevents a grab started before `clear()` from remembering a late failure. Waiters, however, wake and reread the cache. With a synthetic cache write denial, one grab served the JPEG to the leader and no image to its waiter. The reread can also pick up a newer generation's cache entry. At the source boundary, an old Nextcloud request paused after its source-generation check can enter the maker after Disconnect, join the new maker generation with its old resolver, and suppress fresh work with a failure. The source check is at `castlib/sources/nextcloud.py:640`, before the maker captures its own generation.
- **Fix**: Publish the grab result in the pending entry, validate generation for each waiter, and bind the Nextcloud source generation to the grab before joining pending work. Cover both write denial and a Disconnect that happens between the source's check and entry to the maker.
  - Strength: Shares the actual output even with an unwritable cache and keeps stale work out of a new connection.
  - Tradeoff: Carries a JPEG in memory until its pending callers finish, and requires a defined source-to-maker generation handoff.
  - Confidence: HIGH — the write-denial case was reproduced. The generation cases follow from separate checks and the unguarded waiter reread.
  - Blind spot: The generation interleavings were reviewed statically.
- **Decision**: FIXED — Fix, owner 2026-12-20: a shared grab keeps its result (the frame itself) in the pending entry, and each waiter gets it only while the generation is unchanged; `frame(..., generation=)` refuses a generation a `clear()` moved on, and Nextcloud's `thumb_bytes` reads `frames.generation()` before its own source check. Tests `test_shared_grab_gives_the_frame_without_a_cache`, `test_stale_generation_refused`, `test_disconnect_between_check_and_grab` (failed on 086c22d); siblings: castlib/sources/folders.py n/a now (no frames before Phase 2) — queued in follow-ups/review-fixes.md and plan.md Phase 2; reopened: none

### F11 — A grab can launch FFmpeg after shutdown

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — real tradeoff that merits review
- **Dimension**: Safety & Quality
- **Location**: castlib/frames.py:388
- **Detail**: F6 stops registered children and wires the maker into App shutdown. Process creation still precedes the closed check and registration. An input context paused past `close()` reached one `Popen` call in a controlled test with a fake process. For a registered child, shutdown signals the kill and leaves reaping to the daemon request thread. A non-timeout exception in `communicate()` can also untrack the child before it is stopped.
- **Fix**: Synchronize process launch and registration with shutdown, reject launches after closure, and keep ownership through termination and bounded reaping on normal, timeout, and error paths.
  - Strength: Addresses both the late spawn and incomplete child cleanup.
  - Tradeoff: Must preserve the existing quit deadline on Windows and Linux when a child or the OS is slow to exit.
  - Confidence: HIGH for the late create call. The native child test covers a process already registered when Quit starts.
  - Blind spot: An orphan after native app exit was not reproduced.
- **Decision**: FIXED — Fix, owner 2026-12-20: `_run_tracked` starts and registers ffmpeg under one lock and refuses after `close()`; any error while waiting kills the process and reaps it (2 s) before it leaves the set; `close()` waits at most 2 s for the processes it killed. Tests `test_no_ffmpeg_starts_after_close`, `test_failed_wait_still_stops_the_process`, `test_own_ffmpeg_runs_and_close_stops_it` (reaped before `close()` returns, nothing starts after); siblings: none (`castlib/frames.py` runs the only ffmpeg); reopened: none

### F12 — A denied directory lookup can still suppress the purge warning

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — quick decision with a narrow fix
- **Dimension**: Safety & Quality
- **Location**: castlib/frames.py:270
- **Detail**: The local part of F2 now reports files left in a directory that can still be inspected. `rmtree(ignore_errors=True)` discards the original cause, then `os.path.exists()` also returns false when lookup is denied. A permission failure can therefore still leave JPEGs while Disconnect reports no cleanup problem. A mocked denied lookup confirmed the false result.
- **Fix**: Treat only confirmed absence as a successful purge, report other filesystem failures while completing Disconnect, and cover a denied directory lookup.
- **Decision**: FIXED — Fix, owner 2026-12-20: only `FileNotFoundError` from `os.lstat` counts as purged; any other error reports `frames_not_cleared`. Test: the denied-lookup case in `test_frames_left_behind_are_reported`; siblings: none (one purge path); reopened: none

### F13 — Transport failures without a length still rely on FFmpeg error text

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — real tradeoff that merits review
- **Dimension**: Plan Adherence
- **Location**: castlib/relay.py:121
- **Detail**: F3 now closes short responses with a promised length. All three framing regressions passed, and the frame test verifies transient handling of the supplied truncation message. An upstream chunked stream can instead raise on read after the relay sent a response framed by connection close. The upstream framing is lost and FFmpeg can see ordinary EOF or a generic demux error. If neither attempt emits a recognized transport message, the five-minute retry can still become a run-long failure.
- **Fix**: Communicate a known upstream read failure to the active grab, and cover a lengthless interrupted response through to retry after expiry.
  - Strength: Keeps the transport decision at the boundary that observed the failure.
  - Tradeoff: Requires request-scoped state without changing the existing behavior for TV playback.
  - Confidence: MED — the missing transport signal is visible in the reviewed path.
  - Blind spot: An FFmpeg demux result for an interrupted chunked stream was not measured.
- **Decision**: FIXED — Fix, owner 2026-12-20: the relay marks `item.upstream_broke` when an upstream read fails (a cut chunked answer, now with its partial bytes passed on; a reset; a timeout) or ends short of the promised length, the client still being there; `app.frame_url` raises `frames.InputBroke`, and a grab without a frame is then transient whatever ffmpeg printed. Tests `test_cut_chunked_upstream_is_marked`, the flag in `test_upstream_that_breaks_off_ends_the_response`, `test_broken_input_is_transient`, `test_broken_transfer_is_retried_later` (failed on 086c22d); siblings: castlib/sources/folders.py n/a (ffmpeg reads the local file itself, no relay); TV playback only gains the flag; reopened: none

### F14 — The purge warning sends the host cache path to connected clients

- **Severity**: 👁️ OBSERVATION
- **Impact**: 🏃 LOW — quick decision with a narrow fix
- **Dimension**: Safety & Quality
- **Location**: castlib/frames.py:274
- **Detail**: The new F2 warning puts the absolute host cache path in a hint. The Diagnostics response passes this hint to LAN clients because the error carries no host-only source and LAN redaction branches on source at `castlib/api.py:60`. The path may include the desktop account name. Phase 2 will reuse the same cleanup warning for the host-only Folders source.
- **Fix**: Keep the absolute path in desktop Diagnostics and send a path-free cleanup message to remote clients.
- **Decision**: FIXED — Fix, owner 2026-12-20: the hint names the folder without the account's path (`%LOCALAPPDATA%\…` or `~/…`, `frames.shown`), the same for the desktop and LAN clients. Test `test_hint_path_hides_the_account`; siblings: none (no other frames hint carries a path; Folders errors are host-only and redacted anyway); reopened: none

### F15 — The Phase 1 plan still describes the replaced UI and runner contracts

- **Severity**: 👁️ OBSERVATION
- **Impact**: 🏃 LOW — quick decision with a narrow fix
- **Dimension**: Plan Adherence
- **Location**: context/changes/s19-film-thumbnails/plan.md:169
- **Detail**: The owner approved image-local failure state and an app-owned FFmpeg runner. Phase 1 still calls for the page-wide failed-URL map, tests for `thumbHidden`, and the default `subprocess.run` injection. These descriptions now conflict with the approved changes and can mislead readers of the next phase.
- **Fix**: Record the approved behavior in the Phase 1 contracts and test description when resolving the related code findings. Preserve the Progress row titles.
- **Decision**: FIXED — Fix, owner 2026-12-20: plan.md Phase 1 contracts (the maker, the UI failure state, the relay, the UI test) describe the approved behaviour, marked as owner decisions; Progress titles unchanged. Siblings: none; reopened: none

### Re-review verification

| Row | Command | Result |
|-----|---------|--------|
| 1.1 | `.venv/Scripts/python.exe -m pyflakes castlib tests` | Exit 0, no output |
| 1.2 | `.venv/Scripts/python.exe -m pytest -rs` | Exit 0, 840 passed and 11 skipped in 199.03 s |
| 1.3 | `.venv/Scripts/python.exe -m pytest tests/test_frames.py -rs` | Exit 0, 19 passed and 1 skipped on the standard PATH. The same check with temporary FFmpeg 9.0.2 exited 0 with 20 passed in 6.57 s |
| 1.4 | `node --check castlib/ui/app.js` | Exit 0, no output |

The acceptance script exited 0. Fedora rows 1.5 and 1.6 are pending. A focused relay, Nextcloud and UI run exited 0 with six selected cases passing. The headless Chrome probe exercised the actual tile markup, bundled Alpine, and stylesheet, and did not verify the native desktop WebView.

## Re-review 3 (2026-12-20)

- **Scope**: Phase 1 (phases 1–3)
- **Session**: fresh
- **Base**: 086c22d70d08c7d19c21dd74e6fcf47750b048c3 (previous round)
- **Head**: ac41e2825a23173f0dda44cb74871169b6a01bf1
- **Worktree**: excluded (clean at review start)
- **Checks ran at**: ac41e2825a23173f0dda44cb74871169b6a01bf1
- **Manual acceptance**: 0 of 2 confirmed — pending: 1.5, 1.6
- **Verdict**: NEEDS ATTENTION
- **Findings**: 0 critical, 2 warnings, 3 observations
- **Closes**: F9, F12, F15
- **Notes**: Bookkeeping in diff includes `change.md`, `plan.md`, `follow-ups/review-fixes.md`, and this report. Both tile templates computed `display: none` after an image error and `display: block` after a URL change in headless Chrome with the bundled Alpine and stylesheet. The denied directory lookup raises the purge warning, and the Phase 1 contract now describes the approved implementation. The targeted checks also verified shared grabs with unwritable caches, refusal to launch after shutdown, known-length and chunked upstream failure reporting, and expiry-based retry. The residual cases are below. Four of seven lessons directly applied to review and preflight. Mutation testing was skipped because the repository configures no runner.

### F16 — Cached frames bypass generation checks

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — real tradeoff that merits review
- **Dimension**: Plan Adherence
- **Location**: castlib/frames.py:346
- **Detail**: The fix for F10 shares the JPEG and guards stale cache misses. Both the initial cache hit and the hit after waiting for a slot at `castlib/frames.py:377` still return before generation and shutdown checks. A controlled check captured a generation, cleared the cache, repopulated it with a current request, and then received the new cached JPEG from a call with the old generation. The existing stale-generation test checks an empty cache. Phase 2 relies on the same rejection after its source checks.
- **Fix**: Validate generation and shutdown state for both cache-hit paths under the existing lock order. Exercise a stale request against a populated cache and a cache hit after waiting for a slot.
  - Strength: Makes cached results respect the same invalidation as shared and newly generated results.
  - Tradeoff: Cache reads need a well-defined ordering with `clear()`, which already takes the cache lock before the state lock.
  - Confidence: HIGH — the initial cache-hit case reproduced with one injected FFmpeg call.
  - Blind spot: The second cache-hit path was checked by inspection.
- **Decision**: FIXED — Fix, owner 2026-12-20: `_read` takes the source and its generation and, under the cache lock then the state lock (the order `clear()` uses), returns nothing once the generation moved on or the maker closed; `frame()` reads the generation first, and both cache-hit paths use it. Tests `test_cached_frame_refused_for_a_stale_generation` (a populated cache; after Quit), `test_queued_request_refuses_a_frame_cached_after_clear` (the hit after waiting for a slot); both failed on ac41e28. Siblings: none (the only cache reads); reopened: none

### F17 — A second pipe error can drop an FFmpeg child from tracking before it is reaped

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — real tradeoff that merits review
- **Dimension**: Safety & Quality
- **Location**: castlib/frames.py:447
- **Detail**: The fix for F11 prevents late launches and reaps children on ordinary shutdown. If the first `communicate()` fails and the cleanup `communicate()` also fails, the code suppresses that second error and discards the child anyway. A stub that failed both pipe calls confirmed that the kill was requested, `wait()` was never called, and the child was removed from tracking. This can leave Quit unable to account for a child whose termination has yet to complete.
- **Fix**: Reap independently of pipe cleanup with a bounded wait. Keep a child tracked if its exit cannot be confirmed, and cover a second pipe failure.
  - Strength: Retains an owner when FFmpeg output handling itself fails.
  - Tradeoff: Cleanup must still respect the existing quit deadline.
  - Confidence: HIGH for the loss of tracking after two errors.
  - Blind spot: No native child was orphaned in this check. The double error was injected.
- **Decision**: FIXED — Fix, owner 2026-12-20: after a failed wait the process is killed, its pipes drained (2 s) and its end awaited apart from them (2 s); it leaves the tracked set only once `poll()` confirms the end, else `close()` still owns it. Test `test_failed_wait_still_stops_the_process` (one and both pipe calls failing; an end never confirmed); siblings: none; reopened: none

### F18 — A downstream abort can be marked as a Nextcloud failure

- **Severity**: 👁️ OBSERVATION
- **Impact**: 🏃 LOW — quick decision with a narrow fix
- **Dimension**: Safety & Quality
- **Location**: castlib/relay.py:150
- **Detail**: The fix for F13 distinguishes upstream reads from client writes, but the client-disconnect handler omits `ConnectionAbortedError`. A controlled relay check supplied a complete upstream response and made the client write raise that exception. The relay let the exception escape and marked `upstream_broke` even though the source was healthy.
- **Fix**: Handle connection-abort errors at the downstream write boundary and test that a client disconnect leaves the upstream failure flag clear.
- **Decision**: FIXED — Fix, owner 2026-12-20: the client-write boundary catches `ConnectionError` (broken pipe, reset, aborted) and `TimeoutError` as the client gone, so the upstream flag stays clear; this also keeps an aborted TV connection from escaping as an error. Test `test_client_gone_is_not_an_upstream_failure` (the aborted case failed on ac41e28); siblings: castlib/server.py n/a (local files already catch any OSError there); reopened: none

### F19 — The purge warning can still include a custom absolute cache path

- **Severity**: 👁️ OBSERVATION
- **Impact**: 🏃 LOW — quick decision with a narrow fix
- **Dimension**: Safety & Quality
- **Location**: castlib/frames.py:63
- **Detail**: The fix for F14 abbreviates home and `LOCALAPPDATA` paths. Other paths are returned verbatim. With a fabricated `XDG_CACHE_HOME` outside the home directory, the configured cache path survived formatting unchanged. This hint can be visible in LAN Diagnostics.
- **Fix**: Abbreviate paths rooted at `XDG_CACHE_HOME` and use a path-free fallback for an unrecognized cache root. Cover a custom cache directory in the formatter test.
- **Decision**: FIXED — Fix, owner 2026-12-20: `shown()` also abbreviates `$XDG_CACHE_HOME`, and a root it does not know is reduced to its last three parts (`…/cast-tv/frames/nextcloud`). Test `test_hint_path_hides_the_account`; siblings: none; reopened: none

### F20 — Fedora thumbnail acceptance does not track the stylesheet

- **Severity**: 👁️ OBSERVATION
- **Impact**: 🏃 LOW — quick decision with a narrow fix
- **Dimension**: Success Criteria
- **Location**: context/changes/s19-film-thumbnails/plan.md:174
- **Detail**: The F9 fix depends on the rule in `castlib/ui/style.css`, and its recorded decision puts visual verification under row 1.5. The stylesheet appears in contract prose but is missing from the Phase 1 file declaration. The shared acceptance script lists the checked paths for 1.5 without it. A future CSS regression could leave a recorded manual confirmation current.
- **Fix**: Include the stylesheet in row 1.5's checked surface, either through the Phase 1 file list or an explicit surface declaration.
- **Decision**: FIXED — Fix, owner 2026-12-20: Phase 1's file declarations now list `castlib/items.py` and `castlib/ui/style.css` (section 2) and `tests/test_relay.py` (section 4), so row 1.5's checked surface includes the stylesheet. Siblings: none; reopened: none (1.5 and 1.6 are pending)

### Re-review verification

| Row | Command | Result |
|-----|---------|--------|
| 1.1 | `.venv/Scripts/python.exe -m pyflakes castlib tests` | Exit 0, no output |
| 1.2 | `.venv/Scripts/python.exe -m pytest -rs` | Exit 0, 849 passed and 11 skipped in 199.16 s |
| 1.3 | `.venv/Scripts/python.exe -m pytest tests/test_frames.py -rs` | Exit 0, 25 passed and 1 skipped on the standard PATH. With temporary FFmpeg 9.0.2, exit 0 and 26 passed in 11.24 s |
| 1.4 | `node --check castlib/ui/app.js` | Exit 0, no output |

The acceptance script exited 0. Fedora rows 1.5 and 1.6 are pending. A focused relay, Nextcloud, and UI test run passed all seven selected cases. The temporary FFmpeg copy was removed. The headless Chrome result covers the tile rendering in Chromium. The native Fedora window remains part of manual acceptance. No GitHub Actions run was listed for this branch.
