<!-- PLAN-REVIEW-REPORT -->
# Plan Review: Film tiles with a frame cast-tv makes itself

- **Plan**: context/changes/s19-film-thumbnails/plan.md
- **Mode**: Deep
- **Date**: 2026-12-12
- **Plan sha256**: 753d1c620c4fb0009c6df83400ecdc598117a4bef8c538b8e53f7070799cdf61
- **Verdict**: REVISE
- **Findings**: 1 critical, 6 warnings, 1 observation

## Verdicts

| Dimension | Verdict |
|-----------|---------|
| Requirement Definition | PASS |
| End-State Alignment | FAIL |
| Lean Execution | PASS |
| Architectural Fitness | PASS |
| Blind Spots | WARNING |
| Plan Completeness | WARNING |

## Grounding

The plan and brief were read in full. The Folders implementation and thumbnail route were checked on `origin/s18-local-folder`, because PR #124 remains open; other cited implementation paths and symbols were checked in the current checkout. The new `frames.py` and its test are intentionally absent. Brief and plan agree on scope. The ledger contains 7 entries; 0 explicitly name plan-review or all under the skill's selection rule; project-mandated manual-evidence and owner-step rules were applied separately.

Recorded planning commands: pyflakes exit 0 matched; full pytest exit 0 matched (763 passed, 6 skipped). Phase 1's new test command is correctly marked not run. These checks cover current main, not the unmerged Folders branch. A real ffmpeg 9.0.3 experiment yielded a 128×720 JPEG from a 128×720 portrait input, and a three-second test film with only its initial keyframe produced zero bytes and exit 234 with the planned command.

Degenerate walkthrough, independently constructed: two films with the same nominal 1-second target but different GOPs select different subsequent keyframes, and the long-GOP film above produces no frame; the plan promises the nearest keyframe but its command does not ensure it. A duplicate request for the same identity can overlap another request and a clear (F2); an empty or very short input is not reliably distinguished from a failed long-GOP seek (F1); portrait input violates the size bound (F3). Legacy Nextcloud records with neither etag nor useful modified/size metadata use the existing fallback (`castlib/sources/nextcloud.py:599-601`), so changes can share a cache key; the plan does not establish a stronger version guarantee (F8).

## Findings

### F1 — The seek and retry do not guarantee a frame

- **Severity**: ❌ CRITICAL
- **Impact**: 🔎 MEDIUM — real tradeoff; pause to reason through it
- **Dimension**: End-State Alignment
- **Location**: Definitions; Critical Implementation Details; Phase 1 tests
- **Detail**: The plan promises the keyframe nearest 1 second and a first-frame fallback for short films, but `-skip_frame nokey -ss 1` can discard the only keyframe before the seek point. With ffmpeg 9.0.3, a valid 3-second MPEG-4 test film with one keyframe returned exit 234 and no output; the specified retry requires exit 0, so no frame is produced. The same condition can affect short films. A later keyframe can also be selected even when an earlier keyframe is nearer. The proposed real test does not specify a GOP or assert the chosen frame, so it can miss this.
- **Fix**: Define a seek and fallback algorithm that actually implements the agreed frame selection, including nonzero no-output results, without treating arbitrary decoder or network failures as short films; exercise real short and long-GOP fixtures and assert their selected frame.
  - Strength: Tests the user-visible result across the cases that break the proposed command.
  - Tradeoff: Accurate nearest-keyframe selection may require extra probing or a different performance/selection compromise.
  - Confidence: HIGH — the specified command failed on the local real-ffmpeg fixture.
  - Blind spot: Network traffic and timing of a corrected approach remain unmeasured.
- **Decision**: FIXED — owner chose (2026-12-12) "the first keyframe at or after 1 s; else the film's first keyframe". The plan's Definitions and Critical Implementation Details give the two-attempt command, checked with ffmpeg 9.0.3 on normal, long-GOP, 2 s, 0.5 s and portrait fixtures; the second attempt runs on any no-JPEG result except a timeout, an unreadable input or a missing decoder; `test_real_ffmpeg_frame` and `test_second_attempt_only_without_output`.

### F2 — Clearing and concurrent cache writes can defeat deletion and the size cap

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — real tradeoff; pause to reason through it
- **Dimension**: Blind Spots
- **Location**: Phase 1 frame maker; Phase 1 and 2 disconnect contracts
- **Detail**: Requests run concurrently (`castlib/server.py:348-349`) and the plan permits two grabs while `clear(source)` removes cached files. An in-flight grab can write its JPEG after Disconnect or Remove all returns, restoring a frame that was supposed to be deleted. Independently computed eviction and publication by two workers can also exceed the promised 100 MB cap. Atomic file replacement alone does not coordinate these operations.
- **Fix**: Specify synchronization or source generations covering clear, cache publication and eviction; ensure results begun before clear cannot repopulate the source, and test deterministic clear-versus-grab and simultaneous-eviction races.
  - Strength: Makes both deletion and the global cache limit observable under concurrency.
  - Tradeoff: Adds coordination around cache bookkeeping and requires careful lock ordering.
  - Confidence: HIGH — both source disconnect and the threaded server can operate during a grab.
  - Blind spot: Exact handling of reads already served at disconnect needs a stated policy.
- **Decision**: FIXED — per-source generation bumped by `clear`; a grab writes only if its generation is unchanged; write, eviction and clear under one cache lock; `test_clear_during_grab_writes_nothing`, `test_cache_stays_under_limit` with two grabs finishing at once.

### F3 — The scale expression does not limit portrait height

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: End-State Alignment
- **Location**: Definitions and Critical Implementation Details
- **Detail**: `scale='min(512,iw)':-2` limits only width. A real 128×720 portrait fixture produced 128×720, despite the promised maximum of 512 pixels. This also makes cache entries larger than intended.
- **Fix**: Preserve aspect ratio while bounding both dimensions to 512, and assert actual dimensions for portrait and landscape films in the real-ffmpeg test.
- **Decision**: FIXED — `scale=w='min(512,iw)':h='min(512,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2` (a 128x720 film gives 92x512); the real-ffmpeg test asserts both sides.

### F4 — Missing-ffmpeg diagnostics have no required trigger

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: End-State Alignment
- **Location**: Implementation Approach; Phase 1 frame maker and source listing contracts
- **Detail**: Listings suppress the thumbnail URL when `available()` is false, so `frame()` is never called for normal missing-ffmpeg use. The contract says only that `report` is called at most once; it does not require `available()` or any other reachable operation to emit the promised Diagnostics entry. All thumbnail requests can therefore be suppressed while no hint is shown.
- **Fix**: Specify when a missing binary is reported, including the first relevant listing, and test the full listing-to-Diagnostics path with repeated listings and both sources.
- **Decision**: FIXED — sources call `frames.note_film_listed()` for a listing holding a film; the first call with ffmpeg missing reports `ffmpeg_missing`; tests cover repeated listings of both sources.

### F5 — Temporary failures become permanent until restart

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — real tradeoff; pause to reason through it
- **Dimension**: Blind Spots
- **Location**: Phase 1 frame maker failure memory
- **Detail**: Every `(source, key, version)` failure is remembered for the run, but failures include the 30-second timeout, temporary Nextcloud or relay errors and temporary filesystem errors. Once connectivity recovers, reopening the folder cannot generate that film's frame until cast-tv restarts or the version changes, although ffmpeg can decode it.
- **Fix**: Distinguish durable decode failures from transient I/O and timeout failures, and define a bounded retry or expiry policy with tests for failure followed by recovery.
  - Strength: Recovers without repeated expensive retries for permanently undecodable files.
  - Tradeoff: Requires a retry policy and failure classification.
  - Confidence: HIGH — the current contract unconditionally remembers each failure.
  - Blind spot: Exact transient error classification depends on the eventual subprocess and relay integration.
- **Decision**: FIXED — decode failures are remembered for the run; timeouts, unreadable input and relay/network errors for 5 minutes; `test_transient_failure_retried_after_expiry`.

### F6 — Folders validation can occur before a long wait

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Blind Spots
- **Location**: Phase 2 Folders source; Phase 1 semaphore and `open_input` contract
- **Detail**: The existing Folders `_checked` describes validation immediately before reading and explicitly acknowledges the remaining check-to-open race (`origin/s18-local-folder:castlib/sources/folders.py:293-315`). The plan does not require validation after waiting for a semaphore slot. With many queued thumbnails, a folder can be removed or a file replaced during that wait and the later ffmpeg open can read a path that is no longer allowed. The proposed link-swap test covers a swap before the check, not while queued.
- **Fix**: Acquire the grab slot before revalidating the Folders path and opening input; define how removal invalidates queued work, and test a queued request whose root is removed or file replaced before its turn.
- **Decision**: FIXED — `open_input` is called only once a grab slot is held, and Folders runs `_checked` inside it; `test_queued_grab_rechecks_the_file`.

### F7 — The manual traffic measurement lacks a way to observe it

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Plan Completeness
- **Location**: Phase 1 manual verification, row 1.4
- **Detail**: The row requires bytes the relay sent per film, but the plan supplies neither instrumentation nor a procedure. The existing relay logs upstream Content-Length, not bytes actually written before ffmpeg closes (`castlib/relay.py:58-69`); research's measurement used a separate scratch Range server. The row also does not name a window or control for capturing the count, as project instructions require for owner steps.
- **Fix**: Provide a concrete, reproducible measurement method and owner steps naming the relevant windows, controls and expected observations; separately ensure all other manual rows meet the same project instruction.
- **Decision**: FIXED — the relay's debug log gives the bytes written per transfer (`test_relay_logs_bytes_written`); rows 1.4, 1.5, 2.3 and 2.4 now name the window, the control and what is seen, and who reads the log.

### F8 — A missing version can leave a stale frame

- **Severity**: ℹ️ OBSERVATION
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Blind Spots
- **Location**: Definitions: edited film; Phase 1 Nextcloud cache key
- **Detail**: Nextcloud's existing fallback is `modified:size`, and either value can be missing (`castlib/sources/nextcloud.py:444-449,599-601`). Two versions without an etag and with identical or missing metadata get the same key, so an edited film can retain a stale frame across restarts. The claimed new-version guarantee is therefore conditional on the provider returning a changing key.
- **Fix**: State this limitation or define and test a fallback cache policy for absent or unchanged version metadata.
- **Decision**: FIXED — stated as an accepted limitation in the Definitions row "edited film".

## Re-review 2 (2026-12-12)

- **Mode**: Deep
- **Scope**: Whole plan — the previous round has no `Plan sha256 after triage` or traceable `edited:` entries; the current plan differs from the original reviewed hash.
- **Plan sha256**: b9ba691a5e55fdf7c5d45418939afe329f707299c3f3b65a77457164953f5316
- **Verdict**: REVISE
- **Findings**: 0 critical, 5 warnings, 0 observations
- **Closes**: F2, F3, F4, F6, F8. F1, F5 and F7 are only partly resolved; remaining gaps are F12, F10 and F11 respectively.

### Verdicts and grounding

| Dimension | Verdict |
|-----------|---------|
| Requirement Definition | PASS |
| End-State Alignment | WARNING |
| Lean Execution | PASS |
| Architectural Fitness | PASS |
| Blind Spots | WARNING |
| Plan Completeness | WARNING |

The full plan and brief were read; their key decisions agree. Folders and its route were checked on `origin/s18-local-folder`, as PR #124 remains open. The 7-entry lessons ledger has 0 entries explicitly naming plan-review or all under the selection rule; project-mandated owner-step and manual-evidence rules were applied separately. The relevant existing paths and symbols were checked; the planned new module and test are absent as expected. The recorded pyflakes and full pytest commands both matched exit 0 (763 passed, 6 skipped); the not-yet-created frame test is properly marked not run.

An independent real-ffmpeg 9.0.3 fixture with five seconds of video and keyframes at 0, 2 and 4 seconds returned the frame at 2 seconds when seeking to 1 second; a no-seek attempt returned the frame at 0. This supports the revised command for that case, but does not prove all formats. Walkthrough: two different GOP layouts can have the same target but different selected keyframes; the contract specifies first at or after 1 second, otherwise first. A duplicate request can race clear and eviction, now covered by generations and a lock. A short film falls back to the first keyframe; portrait dimensions are bounded. Missing Nextcloud version metadata is an explicitly accepted limitation. A cached Folders film after root removal exposes the still-undecided validation path in F9.

### F9 — A cache hit bypasses Folders access revalidation

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — real tradeoff; pause to reason through it
- **Dimension**: Blind Spots
- **Location**: Critical Implementation Details; Phase 1 `frame` contract; Phase 2 Folders source
- **Detail**: The maker returns cache hits before calling `open_input`, while the plan puts Folders `_checked` inside `open_input` only after a grab slot is held. A previously cached JPEG can therefore be returned without the existing validation that the file remains in an added root and is not swapped out (`origin/s18-local-folder:castlib/sources/folders.py:293-315,325-335`). Individual folder removal deliberately leaves its disk cache in place; a stale request for that film could still receive its cached frame. The revised queued-grab test only covers misses, so F6's fix does not address this separate cache-hit path.
- **Fix**: Validate source membership, file identity and current version before serving any cached Folders frame, and revalidate after acquiring the slot on a miss; test removal, a swapped file and an edited file with an already-populated cache.
  - Strength: Preserves existing thumbnail access checks and version correctness on both cache hits and misses.
  - Tradeoff: Adds a lightweight validation before cache lookup and a second check when a grab is queued.
  - Confidence: HIGH — the plan calls `open_input` only after a miss, while `_checked` currently runs before a photo cache hit.
  - Blind spot: The exact source-to-maker API for passing the validated version remains to be designed.
- **Decision**: FIXED — Folders `thumb_bytes` runs `_checked` before the cache lookup and again inside the grab slot; `test_cached_frame_rechecked` covers a removed root, a swapped file and an edited file with a frame already cached.

### F10 — Expiring a transient failure does not retry the visible tile

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — real tradeoff; pause to reason through it
- **Dimension**: End-State Alignment
- **Location**: Phase 1 failure expiry and tests; UI thumbnail behavior; previous finding F5
- **Detail**: The five-minute expiry permits a later server request, but it does not create one. The existing UI hides a failed image (`castlib/ui/index.html:431-436`); the keyed tile and unchanged thumbnail URL can be reused when the listing refreshes (`castlib/ui/app.js:417-435`). A transient network failure can therefore leave the tile hidden after recovery even though the maker would now accept a retry. The maker-only expiry test does not verify recovery as the user sees it.
- **Fix**: Define a reachable retry and unhide behavior after transient failure, and add an integration or UI behavior test that advances past expiry, recovers the source and observes the frame without restarting the app.
  - Strength: Verifies the F5 recovery goal at the visible tile.
  - Tradeoff: May require a small UI change or an explicit user-triggered refresh policy.
  - Confidence: HIGH — the existing image error handler hides the element and no expiry-driven retry is planned.
  - Blind spot: The preferred user interaction and retry cadence are not specified.
- **Decision**: FIXED — a transient failure's expiry raises `retry_round`, which listings put in the thumb URL (`&r=<n>`); tile images gain `@load` to unhide; reopening the folder after the expiry shows the frame; `test_expired_failure_changes_the_url`.

### F11 — Temporary frame items do not inherit debug logging

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Plan Completeness
- **Location**: Phase 1 app wiring and relay byte count; manual row 1.4; previous finding F7
- **Detail**: The plan says `-d` exposes each frame transfer's byte count, but `Handler.dbg` logs only if `item.debug` is true (`castlib/server.py:83-86`), which defaults to false (`castlib/items.py:44`). Normal playback sets it from `app.debug` in `Cast._prepare` (`castlib/supervisor.py:259-262`); temporary thumbnail items bypass that path. No new wiring enables it. A relay unit test with an already-debugged item can pass while the real manual measurement logs nothing.
- **Fix**: Propagate app debug state to temporary thumbnail items or explicitly define another debug gate, and test the complete app `-d` → temporary item → transfer-byte log path, including a non-debug case.
- **Decision**: FIXED — temporary frame items take `debug` from `app.debug`; `test_relay_logs_bytes_written` covers an app with and without debug.

### F12 — The real-ffmpeg test never checks which frame was selected

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Plan Completeness
- **Location**: Phase 1 `test_real_ffmpeg_frame`; previous finding F1
- **Detail**: The revised contract promises the first keyframe at or after one second, or the first keyframe when none follows. Its real fixtures only assert that a JPEG exists and has bounded dimensions. An implementation returning the opening frame for every film would pass even though it violates the selected behavior. The local GOP experiment supports the proposed command for one case, not the planned test's ability to detect a regression.
- **Fix**: Give keyframes distinguishable visual content or inspect their timestamps and assert the selected frame for both a later-keyframe fixture and a fallback fixture.
- **Decision**: FIXED — colour-coded fixtures (red 0 s, green 2 s, blue 4 s, keyframes forced at 0, 2, 4; a single-keyframe red film); the test asserts green for the first attempt and red for the fallback. Checking this fixture on 2026-12-12 (ffmpeg 9.0.3) showed the round-1 command (`-ss 1` accurate seek, keyframes only) returned nothing for it, so the plan's command changed to `-ss 1 -noaccurate_seek -copyts` with `select='gte(t,1)'`: green for this film (mpeg4 and x264), the owner's OM MOV in 0.81 s, nothing then the first frame for the single-keyframe and 0.5 s films.

### F13 — Server-preview films trigger an unnecessary install hint

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: End-State Alignment
- **Location**: Phase 1 `note_film_listed` and Nextcloud listing; previous finding F4
- **Detail**: The new trigger runs for every listed film, including Nextcloud films with a working server preview. With ffmpeg absent, a folder containing only such films emits a hint that film thumbnails need ffmpeg even though their thumbnails already work. This changes the experience for films whose server previews are meant to stay unchanged.
- **Fix**: Trigger the missing-ffmpeg hint only when a listed film actually requires a generated frame, and test a server-preview-only listing alongside a mixed listing.
- **Decision**: FIXED — `note_film_listed` only for films needing a generated frame; `test_server_preview_films_give_no_hint`.

## Re-review 3 (2026-12-12)

- **Mode**: Deep
- **Scope**: Whole plan — the previous round has no `Plan sha256 after triage` or traceable `edited:` entries; the plan hash differs from the previous reviewed version.
- **Plan sha256**: a325d439d3b987607d51af1e731a318ae1611c14d1f0684a947cf58e1b34adb0
- **Verdict**: REVISE
- **Findings**: 0 critical, 2 warnings, 0 observations
- **Closes**: F9, F11, F13. F10 and F12 are partly addressed; remaining gaps are F15 and F14 respectively.

### Verdicts and grounding

| Dimension | Verdict |
|-----------|---------|
| Requirement Definition | PASS |
| End-State Alignment | WARNING |
| Lean Execution | PASS |
| Architectural Fitness | PASS |
| Blind Spots | PASS |
| Plan Completeness | WARNING |

The plan and brief were read in full, and the previous round's fixes were checked against the plan and the current code. PR #124 remains open, so Folders behavior was checked on `origin/s18-local-folder`. The 7-entry lessons ledger has 0 entries explicitly naming plan-review or all under the selection rule; project-mandated manual-step and evidence rules also apply. The planned new frame module and test are absent as expected. Pyflakes and the full pytest suite matched their recorded exit 0; the new frame test is marked not run.

Independent walkthrough: two equal-length films with keyframes at elapsed 0, 2 and 4 seconds should select elapsed 2 seconds whether their first timestamps are 0 or 10; the proposed command instead selects elapsed 0 in the latter case (F14). Duplicate requests retain the planned generation and cache-lock protection. A short or single-keyframe film uses the fallback; a portrait fixture checks dimensions. Absent Nextcloud version metadata is an acknowledged limitation. A film's cached Folders frame is rechecked before a hit; a failed tile's later retry still lacks an end-to-end verification (F15).

### F14 — Nonzero starting timestamps select the wrong keyframe

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — real tradeoff; pause to reason through it
- **Dimension**: End-State Alignment
- **Location**: Critical Implementation Details; Phase 1 `test_real_ffmpeg_frame`; previous finding F12
- **Detail**: The revised command keeps original timestamps with `-copyts` and filters on `gte(t,1)`, but the requirement is one second into the film, not an absolute timestamp of one second. A local ffmpeg 9.0.3 fixture with start time 10 seconds, red at elapsed 0 and green at elapsed 2, produced the red frame at PTS 10 instead of the green keyframe. The planned colour fixtures do not specify a nonzero stream start, so they can all pass. This is a new issue introduced by F12's command revision.
- **Fix**: Select against elapsed time relative to the actual input start, while preserving the agreed first-keyframe fallback; add a real-ffmpeg fixture with a nonzero start and assert the resulting colour.
  - Strength: Checks the agreed selection for a real class of container timestamps.
  - Tradeoff: Correct normalization may require probing or a different seek/filter approach.
  - Confidence: HIGH — the exact planned seek and selection returned the wrong frame on a local MP4 fixture.
  - Blind spot: The correct normalization method and its performance on the owner's remote media remain unverified.
- **Decision**: FIXED — the command drops `-copyts` and selects `gte(t,0)`, relative to the seek point, so `-ss 1` is measured from the film's own start. Checked with ffmpeg 9.0.3 on 2026-12-12: green for the colour film in mpeg4, x264 and an x264 copy whose timestamps start at 10 s; the OM MOV in 0.85 s; fallbacks unchanged. The real-ffmpeg test gains the 10 s-start fixture.

### F15 — The retry fix is not verified at the visible tile

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Plan Completeness
- **Location**: Phase 1 retry behavior and tests; previous finding F10
- **Detail**: The proposed `retry_round` and `@load` changes address the two missing mechanisms, but the only named new check, `test_expired_failure_changes_the_url`, asserts the URL rather than the original acceptance goal: a failed tile actually reloads and becomes visible. The current UI hides failures on a keyed image (`castlib/ui/index.html:431-436`), so both the changed URL reaching the rendered element and the load handler clearing `hidden` matter. The plan also still says no browser-level risk is new despite changing the image lifecycle.
- **Fix**: Add a meaningful UI behavior test for a failed image, expiry, reopening the folder, a new URL and a successful load that unhides the tile; cover both thumbnail templates as appropriate and include the UI checks required by project instructions.
- **Decision**: FIXED — the failed-image state moves into `app.js` (`thumbFailed`, `thumbHidden`, a set of failed URLs); both tile templates call it; `test_failed_tile_shows_again_with_a_new_url` drives failure, expiry, reopening and the new URL through the UI driver and checks both templates; Phase 1 adds `node --check castlib/ui/app.js` (row 1.4); manual rows renumbered 1.5 and 1.6.

## Re-review 4 (2026-12-12)

- **Mode**: Deep
- **Scope**: Whole plan — the previous round has no `Plan sha256 after triage` or traceable `edited:` entries; the current hash differs from the previous reviewed version.
- **Plan sha256**: a20f5cc2663f43fee8c19ef84bd970a4f532114122048eb63b1474aaa8a39f14
- **Verdict**: SOUND — the previous findings are addressed and no new substantive finding was identified.
- **Findings**: 0 critical, 0 warnings, 0 observations
- **Closes**: F14, F15

### Verdicts and grounding

| Dimension | Verdict |
|-----------|---------|
| Requirement Definition | PASS |
| End-State Alignment | PASS |
| Lean Execution | PASS |
| Architectural Fitness | PASS |
| Blind Spots | PASS |
| Plan Completeness | PASS |

The plan and brief were read in full; their scope and revised decisions agree. Previous fixes were checked against the plan, existing UI and the Folders branch; PR #124 remains open, and the planned new frame module and test are absent as expected. The 7-entry lessons ledger has 0 entries explicitly naming plan-review or all under the selection rule; project-mandated manual-step and observation rules also apply. The plan's recorded pyflakes, pytest and `node --check` commands match exit 0; the new frame test is properly marked not run.

Independent check with ffmpeg 9.0.3: an MP4 beginning at timestamp 10 seconds, with red and green keyframes at elapsed 0 and 2 seconds, produced the green keyframe with the revised seek and filter. The proposed real test includes a nonzero-start fixture, short and single-keyframe films and portrait dimensions. Duplicate requests and cache clearing are addressed by the generation and cache-lock contracts. Missing Nextcloud version metadata is an acknowledged limitation. The retry plan now specifies URL-based failure state, a changed retry URL, both template bindings and a UI-driver check; the driver does not itself render Alpine in a browser, so real rendering remains a practical limit of that automated check.
