<!-- IMPL-REVIEW-REPORT -->
# Implementation Review: Films and photos from folders on disk

- **Plan**: `context/changes/s18-local-folder/plan.md`
- **Scope**: full
- **Session**: fresh
- **Base**: 8f30a91f7de3a2713c11fc7a4b9ef31fe61aa1e4 (merge-base with origin/main)
- **Head**: ead4e89d96fd38504fdba73983263b3215342a9b
- **Worktree**: excluded (clean at review start)
- **Checks ran at**: ead4e89d96fd38504fdba73983263b3215342a9b
- **Manual acceptance**: 1 of 1 in scope confirmed (1.3). Out of scope and pending: 2.4–2.7 and 3.2.
- **Date**: 2026-12-12
- **Verdict**: REJECTED
- **Findings**: 1 critical, 5 warnings, 1 observation

## Verdicts

| Dimension | Verdict |
|-----------|---------|
| Plan Adherence | WARNING |
| Scope Discipline | PASS |
| Safety & Quality | FAIL |
| Architecture | PASS |
| Pattern Consistency | PASS |
| Success Criteria | PASS |

## Findings

### F1 — Thumbnail reads can escape an added root

- **Severity**: ❌ CRITICAL
- **Impact**: 🔎 MEDIUM — real tradeoff; pause to reason through it
- **Dimension**: Safety & Quality
- **Location**: `castlib/sources/folders.py:263`, `castlib/sources/folders.py:287`
- **Detail**: The thumbnail route trusts the previously indexed path after checking its string against the stored root. File and directory links can change between listing and reading. The cast resolver checks the canonical path again, while the thumbnail reader opens the stored path without that check. The host gate restricts callers to loopback, but it does not enforce the added-folder boundary. Casts also open media later through `castlib/photos.py:204` and `castlib/server.py:284`.
- **Fix**: Share a file validation rule across thumbnail and cast reads that enforces containment at the point of I/O. Verify that a file whose target no longer belongs to an added root is refused.
  - Strength: Enforces the same boundary for both consumers.
  - Tradeoff: File opening and link handling differ on Windows and POSIX, especially if the path changes concurrently.
  - Confidence: HIGH — the thumbnail read bypasses the existing canonical-path check.
  - Blind spot: Windows junction behavior and changes during the open were not exercised.
- **Decision**: FIXED — owner chose the shared check (2026-12-12). `FoldersSource._checked` re-checks a regular file, its real path and its root just before every read; `resolve` and `thumb_bytes` both use it. The race between that check and the open is accepted: it needs write access to the owner's folder. Test: `test_file_swapped_for_link_out_refused`.

### F2 — Failed writes leave the active root list inconsistent with disk

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Safety & Quality
- **Location**: `castlib/sources/folders.py:155`, `castlib/sources/folders.py:163`, `castlib/sources/folders.py:172`
- **Detail**: Add, Remove and Disconnect mutate the live list before persisting it. The atomic writer propagates failures and leaves the old file in place (`castlib/config.py:70`). An unsuccessful Add can appear in the UI and disappear after restart. Roots from an unsuccessful Remove or Disconnect can reappear when the app restarts.
- **Fix**: Write the proposed roots under the existing lock before publishing them in memory. Assert that an injected write failure preserves both the live list and the saved list.
- **Decision**: FIXED — the new root list is written first and published in memory only after the write returns. Test: `test_failed_write_changes_nothing` (connect, remove, disconnect).

### F3 — Malformed source names return 500

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Safety & Quality
- **Location**: `castlib/api.py:184`, `castlib/api.py:199`, `castlib/api.py:253`
- **Detail**: The Folders guard now tests raw JSON against a set before the field validator runs. An object or array in `source` raises a type error in both Cast and Show, changing the existing validation response from 400 to 500.
- **Fix**: Validate source names before set membership while preserving the gate before resolution. Cover malformed Cast and Show requests.
- **Decision**: FIXED — `_host_may_use` tests only string names; anything else reaches `_field` and gets 400. Test: `test_malformed_source_is_400`.

### F4 — LAN responses retain more Folders metadata than the plan permits

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — real tradeoff; pause to reason through it
- **Dimension**: Plan Adherence
- **Location**: `castlib/api.py:39`, `castlib/supervisor.py:82`, `tests/test_folders.py:431`
- **Detail**: The Definitions table limits Folders playback disclosure on the LAN to the current and next names and kinds, with null IDs. The shared response formatter nulls IDs but retains media size, MIME, dimensions and progress, and the mixed-show test requires names across the whole queue. Applying redaction to every queue entry was approved. The plan does not grant those extra fields to the LAN. The phone's existing Restart action also depends on queue IDs (`castlib/ui/app.js:559`), so Phase 2 needs to account for shows it cannot restart.
- **Fix**: Define and enforce the LAN field allowlist for Folders playback items and cover a mixed show with an upcoming Folders item beyond next. Account for the phone's Restart control in Phase 2.
  - Strength: Makes the disclosure contract explicit and preserves ordinary entries from other sources.
  - Tradeoff: The phone UI needs enough playback state to remain usable when some queue details are withheld.
  - Confidence: HIGH — the response and assertions retain fields beyond the plan's stated limit.
  - Blind spot: Phone behavior remains part of manual row 2.6.
- **Decision**: FIXED — owner chose names and kinds of the whole queue (2026-12-12). `redact_for_lan` drops `LAN_ITEM_DETAIL` (mime, converted, width, height, size, progress) from every Folders item; the plan's Definitions row now says so. Phase 2 hides Restart for a show with a null id. Tests: `test_lan_show_redacted_mixed` (a Folders item beyond next), `test_cast_summary_has_no_path_on_lan`.

### F5 — Folder tiles are outside the 200-item page limit

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Plan Adherence
- **Location**: `castlib/sources/folders.py:256`
- **Detail**: The plan says folders first, then files, at 200 per page. The implementation returns every subfolder on page zero, plus up to 200 files. A folder containing hundreds of subfolders can return all of them at once without a next page. The existing paging test covers files only.
- **Fix**: Page the combined ordered listing and cover the folder-to-file page boundary in tests and in the Phase 2 list consumer.
- **Decision**: FIXED — folders and files are paged as one ordered list, 200 per page. Phase 2's list consumer appends folder tiles from later pages. Test: `test_paging_counts_folders`.

### F6 — Refresh can keep the previous image after a photo changes

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Safety & Quality
- **Location**: `castlib/sources/folders.py:280`, `castlib/sources/folders.py:295`
- **Detail**: A photo at the same path keeps its selection token, as required. The server thumbnail cache uses that token alone, so a refreshed list can continue to show the old photo. The conversion cache version also uses whole-second mtime and size, so edits with the same size within one second can leave the old conversion in use.
- **Fix**: Key image caches by file version while keeping the selection token stable. Include the version in the thumbnail URL so the browser can refresh its cached image.
- **Decision**: FIXED — the version is nanosecond mtime and size; the thumbnail cache is keyed by token and version, and the thumb URL carries `?v=<version>`. Test: `test_edited_photo_gets_a_new_thumb`.

### F7 — The Folders integration test does not verify Range delivery

- **Severity**: OBSERVATION
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Plan Adherence
- **Location**: `tests/test_folders.py:353`
- **Detail**: The test asserts that the fake TV received a media URI but never requests a byte range from that URI. Shared server tests cover the Range handler independently. The planned integration test would also verify that a registered Folders item reaches that handler with its media bytes.
- **Fix**: Request a byte range from the recorded media URI and assert the partial response and bytes.
- **Decision**: FIXED — the integration test requests `bytes=10-19` from the URI the fake TV received and checks the 206 and the bytes.

## Review Notes

- **Bookkeeping in diff**: `context/changes/s18-local-folder/change.md`, `plan-brief.md`, `plan.md`, `research.md`, `reviews/plan-review.md` within the same change folder.
- **Automated 1.1**: `.venv/bin/python -m pyflakes castlib tests` exited 0 with no diagnostics.
- **Automated 1.2**: `.venv/bin/python -m pytest` exited 0. Output: `790 passed, 6 skipped in 60.21s`.
- **Manual 1.3**: The acceptance script reports `current` at `f8bcc0715c78d20dd026ef44b663af8eee7e19dc`. The Fedora observation in `research.md:340` covers the intended LAN refusals and redaction during a failed photo cast. A playing cast from the phone remains for row 2.6.
- **Lessons**: Two of six entries directly informed this phase's review: check the repository and PR state up front, and require an observation for a checked manual row.
- **Authorized implementation choices**: Mocked client classification and photo read error, central JSON redaction, `folder_unreadable`, Windows hidden attributes and JPEG quality 85. The existing API shape test was updated to include the new source.
- **Mutation check**: Skipped. The changed API and path behavior touch LAN and Windows path risks in the test plan. The project has no configured mutation tool.
- **Status**: `implementing`, dated 2026-12-12. Phase 2 and Phase 3 have no implementation evidence in this range.
