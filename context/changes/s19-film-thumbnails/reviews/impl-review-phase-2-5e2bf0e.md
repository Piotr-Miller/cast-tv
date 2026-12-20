<!-- IMPL-REVIEW-REPORT -->
# Implementation Review: Film tiles with a frame cast-tv makes itself

- **Plan**: context/changes/s19-film-thumbnails/plan.md
- **Scope**: Phase 2 (phases 1–3)
- **Session**: fresh
- **Base**: 5882466286fb11ec6f0aff2507d444fbe586fc5e (preceding Phase 1 fix commit)
- **Head**: 5e2bf0e590935d40ff81417a13962e187102bfae
- **Worktree**: included(context/changes/s19-film-thumbnails/plan.md)
- **Checks ran at**: 5e2bf0e590935d40ff81417a13962e187102bfae
- **Manual acceptance**: 0 of 2 confirmed — pending: 2.3, 2.4
- **Date**: 2026-12-20
- **Verdict**: NEEDS ATTENTION
- **Findings**: 0 critical, 2 warnings, 2 observations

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

### F1 — The fallback decoder can reopen a film after its folder was removed

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — real tradeoff that merits review
- **Dimension**: Plan Adherence
- **Location**: castlib/frames.py:419
- **Detail**: Folders checks the file at request entry and again when the decoder slot is acquired. The input context is then held across both FFmpeg attempts. The fallback launches a second process with the same path after the first exits, with no second check of root membership or file version. In a controlled check using a stub runner, removing only the listed root during the first attempt still led to two decoder calls and a returned JPEG. Single-folder removal is allowed to leave existing cache files to age out. The second decoder launch is new work after that removal.
- **Fix**: Revalidate the Folders path and version before each separate decoder attempt, including the fallback. Cover removal and version change between attempts, and preserve the existing cache policy for single-folder removal.
  - Strength: Extends the Phase 2 checked-file guarantee to each new read.
  - Tradeoff: Adds one file check for a fallback. The shared maker must preserve Nextcloud's temporary relay item lifecycle.
  - Confidence: HIGH — the second request to the stub runner and the returned JPEG were both observed.
  - Blind spot: The invalidation probe used an ordinary folder removal and a stub decoder.
- **Decision**: FIXED — Fix, owner 2026-12-20: the maker calls `open_input` once per ffmpeg attempt (`FrameMaker._try`), so Folders runs `_checked` and its version check again before the second attempt; a refusal ends the grab with nothing remembered, and an input that broke stops after its attempt (transient), with no second run on it. Removing one folder still leaves its cached frames to age out. Tests `test_each_attempt_opens_its_input_again`, `test_second_attempt_rechecks_the_file` (root removed, edited, swapped; swapped runs where links exist), both failing on 5e2bf0e; `test_broken_input_is_transient` and `test_broken_transfer_is_retried_later` now expect one run. Siblings: castlib/sources/nextcloud.py — `frame_url` registers the grab item anew (a new media id) for each attempt and removes it after each; reopened: none

### F2 — FFmpeg can parse more than the checked Folders file

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — real tradeoff that merits review
- **Dimension**: Safety & Quality
- **Location**: castlib/sources/folders.py:384
- **Detail**: Folders validates the real path and uses the filename suffix to select film tiles. The maker then supplies that path to FFmpeg without limiting which input formats or protocols it can use. FFmpeg normally detects the input format, and its documented demuxers include formats that open additional resources. The Folders path check therefore covers the primary path supplied by cast-tv, while subsequent reads initiated by the decoder are outside that check. [FFmpeg input format selection](https://ffmpeg.org/ffmpeg.html#Main-options) · [FFmpeg demuxer options](https://ffmpeg.org/ffmpeg-formats.html#Format-Options) · [FFmpeg protocol options](https://ffmpeg.org/ffmpeg-protocols.html#Protocol-Options)
- **Fix**: Limit Folders decoding to the local file input protocol and the supported self-contained film formats. Verify the supported containers still yield thumbnails and that the restriction applies to both attempts.
  - Strength: Extends the host-only Folders read policy into the decoder configuration.
  - Tradeoff: The allowed formats must cover the existing film extensions and be checked on the supported FFmpeg builds. Nextcloud's loopback transport has different input requirements.
  - Confidence: HIGH for the missing restriction. The scope of additional reads depends on the system FFmpeg build.
  - Blind spot: This finding is based on the call path and FFmpeg documentation. The real decoder smoke test used a normal self-contained MP4.
- **Decision**: FIXED — Fix, owner 2026-12-20: every ffmpeg run gets `-protocol_whitelist` (`file` for a path, `http,tcp` for the loopback URL) and `-format_whitelist mov,matroska,avi,mpegts,mpeg,mpegvideo,asf`, the demuxers of the film types cast-tv lists (names read from FFmpeg's libavformat sources: `mov,mp4,…`, `matroska,webm`, `avi`, `mpegts`, `mpeg`, `mpegvideo`, `asf`). Tests `test_command_and_timeout`, `test_decoder_reads_only_the_given_input` (both attempts, both sources; every listed film extension maps to an allowed demuxer) and `test_real_ffmpeg_frame` (mkv, avi, mov, ts, mpg and wmv give frames; an ffconcat list named .mp4 gives none). The real-ffmpeg cases are not run yet: this laptop and CI have no ffmpeg. Siblings: Nextcloud films use the same command; reopened: none

### F3 — The queued-grab test can pass before the request reaches the queue

- **Severity**: 👁️ OBSERVATION
- **Impact**: 🏃 LOW — quick decision with a narrow fix
- **Dimension**: Success Criteria
- **Location**: tests/test_folders.py:724
- **Detail**: The test waits 200 ms after starting the target thread and then changes the root or file. On a slow or contended runner, the initial path check can run after that change and return `None` with the same assertions. That can leave the post-slot check untested even though the case passes.
- **Fix**: Wait for an explicit signal that the target request passed its first check and reached the occupied grab slots before making the change.
- **Decision**: FIXED — Fix, owner 2026-12-20: a `Slots` probe (tests/test_frames.py) wraps the maker's grab slots and names each thread that reaches them; the test waits for the target request there before changing the file. Siblings: the same 200 ms wait in `test_queued_request_refuses_a_frame_cached_after_clear` and for the queued request in `test_close_refuses_and_wakes` now use the probe; the request waiting on a shared grab in that test has no such point and keeps its short join; reopened: none

### F4 — Phase 2 acceptance omits shared thumbnail code

- **Severity**: 👁️ OBSERVATION
- **Impact**: 🏃 LOW — quick decision with a narrow fix
- **Dimension**: Success Criteria
- **Location**: context/changes/s19-film-thumbnails/plan.md:315
- **Detail**: Rows 2.3 and 2.4 verify visible thumbnails and also exercise shared cache cleanup or missing-FFmpeg Diagnostics. The acceptance script lists only `castlib/sources/folders.py` and `tests/test_folders.py` as their checked surface. Changes to the shared frame maker or tile rendering could therefore leave an eventual confirmation marked current.
- **Fix**: Declare the shared production paths those two manual checks exercise, including `castlib/frames.py` and the relevant UI files, in their acceptance surfaces.
- **Decision**: FIXED — Fix, owner 2026-12-20: Manual rows 2.3 and 2.4 declare their surface: castlib/sources/folders.py, castlib/frames.py, castlib/app.py, castlib/api.py, castlib/ui/app.js, castlib/ui/index.html, castlib/ui/style.css. Siblings: 1.5 and 1.6 already cover the shared files through Phase 1's File lines; reopened: none (all pending)

## Review Notes

- **Bookkeeping in diff**: context/changes/s19-film-thumbnails/plan.md
- The worktree plan edit adds the Phase 2 commit suffixes to rows 2.1 and 2.2. The review uses the Phase 2 commit and its direct parent for product code.
- Phase 2 implements photo continuity, versioned film tiles, page-local retry URLs, the generation handoff after Remove all folders, cache purge, and the host-only thumbnail route. The continuation-page and generation-handoff tests cover both follow-ups carried from Phase 1.
- Four of seven lessons directly applied to review and preflight, including the Windows JSON path rule. No new path assertion compares an unescaped Windows path with serialized JSON.
- The acceptance script exited 0. Fedora row 2.3 and Windows row 2.4 are pending. The real FFmpeg smoke used a temporary 9.0.2 executable on Windows and a generated MP4 whose filename contained spaces and Unicode. It decoded a 320×240 JPEG through Folders, reused the disk cache, and cleared it after disconnect. The temporary executable was removed. This supplement does not substitute for the two manual acceptance rows.
- Scoped mutation testing was skipped because the repository configures no runner.

## Automated Verification

| Row | Command | Result |
|-----|---------|--------|
| 2.1 | `.venv/Scripts/python.exe -m pyflakes castlib tests` | Exit 0, no output |
| 2.2 | `.venv/Scripts/python.exe -m pytest -rs` | Exit 0, 863 passed and 14 skipped in 217.93 s |

The [test workflow for 5e2bf0e](https://github.com/Piotr-Miller/cast-tv/actions/runs/50634335904) passed on Ubuntu and Windows with 870 passed and 7 skipped on each. All 48 Folders tests ran on Ubuntu, including the link-out refusal and queued/cached path checks.

## Re-review 2 (2026-12-20)

- **Scope**: Phase 2 (phases 1–3)
- **Session**: fresh
- **Base**: 5e2bf0e590935d40ff81417a13962e187102bfae (previous round)
- **Head**: 07d8e28a3fccddb472d3a81ea19c26a18b907dd9
- **Worktree**: excluded (clean at review start)
- **Checks ran at**: 07d8e28a3fccddb472d3a81ea19c26a18b907dd9
- **Manual acceptance**: 0 of 2 confirmed — pending: 2.3, 2.4
- **Verdict**: NEEDS ATTENTION
- **Findings**: 0 critical, 1 warning, 0 observations
- **Closes**: F1, F3, F4
- **Notes**: Bookkeeping in diff includes `change.md`, `plan.md`, and this report. For F1, each attempt opens its own input inside the held grab slot, source refusals leave no cached failure, and a broken upstream is transient without a second attempt. Nextcloud's per-attempt context releases its relay item. For F3, the slot probe gives the test a synchronization point after the initial file check. For F4, the shared acceptance script lists the declared production paths for both pending rows, including the frame maker and UI. F2's input restrictions apply to both attempts and passed the requested real-FFmpeg test, with a compatibility regression recorded below. Four of seven lessons directly applied to review and preflight. There is no configured mutation runner.

### F5 — The format allowlist excludes valid films the app lists

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — real tradeoff that merits review
- **Dimension**: Plan Adherence
- **Location**: castlib/frames.py:48
- **Detail**: F2's allowlist treats Folders' `.m4v` as a MOV-family container. A valid raw MPEG-4 `.m4v` uses a different demuxer. Nextcloud classifies any `video/*` MIME type as a film, so the same shared list also excludes ordinary self-contained videos such as FLV. With temporary FFmpeg 9.0.2, a generated raw `.m4v` decoded normally while the app's command rejected its format. A generated FLV had the same result over ordinary loopback HTTP. The requested real-FFmpeg test passes because its fixtures do not cover those two cases. [Folders extension table](../../../../castlib/media.py#L18) · [Nextcloud video classification](../../../../castlib/media.py#L118)
- **Fix**: Reconcile the allowed self-contained demuxers with the actual Folders and Nextcloud listing rules. Keep the existing input restrictions and add a real-decoder regression for raw `.m4v` and the Nextcloud compatibility decision.
  - Strength: Makes thumbnail support consistent with the formats each source presents.
  - Tradeoff: Any broadened support needs to be limited to intentionally supported self-contained formats. An explicit narrower thumbnail policy would change which existing tiles offer previews.
  - Confidence: HIGH — both exclusions were confirmed by the FFmpeg error and successful ordinary decoding of the same fixtures.
  - Blind spot: The FLV check used a local HTTP fixture. The owner's actual Nextcloud library was not inspected.
- **Decision**: FIXED — Fix, owner 2026-12-20 ("Rozszerz, bez rundy": no further round for phase 2; the full review after phase 3 covers it): `FORMATS` also allows `m4v` (a raw MPEG-4 `.m4v`), `flv` and `ogg` (Nextcloud's `.flv` and `.ogv`; its `.3gp` and `.vob` were already covered by `mov` and `mpeg`); all three are self-contained, so F2's restriction stands; any other type keeps the gradient. Demuxer names read from FFmpeg's sources (m4vdec.c, flvdec.c, ogg/demuxer.c). Tests `test_decoder_reads_only_the_given_input` (the five demuxers allowed) and `test_real_ffmpeg_frame` (a raw MPEG-4 `.m4v` and an FLV1 `.flv` give frames; not run here or in CI, which have no ffmpeg; an `.ogv` needs libtheora, which not every build has, so it is not generated). Siblings: castlib/media.py n/a (listing rules unchanged); reopened: none

### Re-review verification

| Row | Command | Result |
|-----|---------|--------|
| 2.1 | `.venv/Scripts/python.exe -m pyflakes castlib tests` | Exit 0, no output |
| 2.2 | `.venv/Scripts/python.exe -m pytest -rs` | Exit 0, 867 passed and 15 skipped in 271.34 s on the standard PATH |
| Requested check | `.venv/Scripts/python.exe -m pytest tests/test_frames.py::test_real_ffmpeg_frame -rs` | Exit 0, 1 passed in 4.70 s with temporary FFmpeg 9.0.2 Gyan Essentials |

The [test workflow for 07d8e28](https://github.com/Piotr-Miller/cast-tv/actions/runs/50637700224) passed on Ubuntu and Windows with 875 passed and 7 skipped on each. The 50 Folders cases all ran on Ubuntu. The acceptance script exited 0 with rows 2.3 and 2.4 pending. Supplemental fixtures confirmed that MP4 over loopback HTTP and local WebM and M2TS still yield JPEGs, along with the two compatibility failures above. The temporary FFmpeg copy was removed after verification.
