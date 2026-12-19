<!-- PLAN-REVIEW-REPORT -->
# Plan Review: Films and photos from folders on disk

- **Plan**: `context/changes/s18-local-folder/plan.md`
- **Mode**: Deep
- **Date**: 2026-12-11
- **Plan sha256**: 57618658b5f39fb6f7b23725fd5d1c58d792331f14eb990794e2998120fd8740
- **Verdict**: REVISE
- **Findings**: 1 critical, 4 warnings, 1 observation

## Verdicts

| Dimension | Verdict |
|-----------|---------|
| Requirement Definition | WARNING |
| End-State Alignment | WARNING |
| Lean Execution | PASS |
| Architectural Fitness | WARNING |
| Blind Spots | FAIL |
| Plan Completeness | WARNING |

## Grounding

The declared implementation and acceptance paths were checked, including the two new files and their parent directories. The brief and plan agree on scope and phase order. Progress has one block with three matching phases and six automated and six manual rows. Two of six lessons directly informed the review: name the window and control for each manual step, and keep user action messages separate from status polling.

All three distinct commands matched the six recorded exit statuses. Pyflakes and the Node syntax check exited 0. Pytest reported 763 passed and 6 skipped.

The recorded owner decision establishes which folders may be browsed and from where (`context/foundation/roadmap.md:248`). Loopback checks, file tokens, and sorting are mechanisms chosen by the plan. The walkthrough confirmed the key ambiguity using a selected photo that reappears after a refresh. The existing UI keys selection by source and ID, so a new token yields a second selection for the same photo. A dedicated Folders implementation is still pending.

## Findings

### F1 — Local paths can reach the phone through diagnostics

- **Severity**: ❌ CRITICAL
- **Impact**: 🔎 MEDIUM — real tradeoff; pause to reason through it
- **Dimension**: Blind Spots
- **Location**: Phase 1, host-only gate
- **Detail**: An unreadable photo includes its absolute path in the preparation error (`castlib/photos.py:204`, `castlib/supervisor.py:120`). The DTS warning can include full paths in its ffmpeg suggestion (`castlib/supervisor.py:271`, `castlib/diagnostics.py:46`). Both can surface through shared diagnostics, including LAN-readable `/api/errors` (`castlib/api.py:192`). Redacting the Folders source status leaves these paths exposed.
- **Fix**: Specify how to redact Folders diagnostics in all LAN responses and test unreadable photos and DTS warnings.
  - Strength: Covers two concrete paths to shared diagnostics.
  - Tradeoff: Requires checking both error history and playback responses.
  - Confidence: HIGH — the existing code passes these details to shared diagnostics.
  - Blind spot: Other preparation and playback errors still need a review for path-bearing text.
- **Decision**: FIXED — owner 2026-12-11: redact_for_lan gives Folders errors a generic message and no hint for non-loopback clients (/api/errors and cast.error); tests for an unreadable photo and the DTS hint (plan Definitions, Phase 1 item 2).

### F2 — Playback status exposes IDs and slideshow entries

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — real tradeoff; pause to reason through it
- **Dimension**: End-State Alignment
- **Location**: Definitions and Phase 1
- **Detail**: The phone is supposed to see the current title without its ID. Redacting only `sources` leaves the cast item ID and the slideshow queue's names and IDs in playback responses (`castlib/supervisor.py:82`, `castlib/supervisor.py:419`, `castlib/supervisor.py:608`, `castlib/api.py:171`).
- **Fix**: Define a LAN representation for Folders playback responses and verify it with a slideshow containing several photos.
  - Strength: Preserves the agreed current title while keeping identifiers and upcoming Folders entries private.
  - Tradeoff: The phone still needs playback state and control fields.
  - Confidence: HIGH — the existing serializers expose the fields directly.
  - Blind spot: The plan must account for mixed-source shows and responses to playback controls.
- **Decision**: FIXED — owner 2026-12-11: the phone sees names and kinds only; ids are null in cast, show.current/next and the control answers; mixed show tested (plan Definitions, Phase 1 item 2, row 2.6).

### F3 — The UI has no way to add a second folder

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: End-State Alignment
- **Location**: Phase 2, Folders tab
- **Detail**: Add and Choose appear only on the gate. The first root makes the source connected, switching the UI to the list (`castlib/ui/app.js:398`, `castlib/ui/index.html:234`, `castlib/ui/index.html:354`). The plan supports multiple roots but supplies no way to add them from the list.
- **Fix**: Keep Add and Choose available at the root list and verify that the user can add a second folder.
- **Decision**: FIXED — Choose folder… and the path field stay above the root tiles; a UI test and row 2.5 add a second folder.

### F4 — File identity across refreshes is undefined

- **Severity**: ⚠️ WARNING
- **Impact**: 🔎 MEDIUM — real tradeoff; pause to reason through it
- **Dimension**: Requirement Definition
- **Location**: Implementation Approach and Phase 1, file tokens
- **Detail**: A per-run token does not establish whether the same file gets the same token after a refresh or snapshot eviction. The UI keys selection by source and ID (`castlib/ui/app.js:515`). A new token makes a selected photo look unselected and lets the user add it twice.
- **Fix**: Define token stability for an identity across refreshes, the behavior on removal and re-add, and how overlapping roots are treated. Verify that selection survives a refresh.
  - Strength: Preserves selection under the existing UI contract.
  - Tradeoff: The token map needs a lifetime rule independent of the listing cache.
  - Confidence: HIGH — the selection behavior follows directly from the UI key.
  - Blind spot: The owner has not settled whether the same file under overlapping roots counts as one selection.
- **Decision**: FIXED — owner 2026-12-11: run-stable HMAC tokens of the real path; one selection for a file under overlapping roots; not_found after its root is removed (plan Definitions: File identity).

### F5 — Phase 1 depends on the dialog helper from Phase 2

- **Severity**: ⚠️ WARNING
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Plan Completeness
- **Location**: Phases 1 and 2, `choose`
- **Detail**: Phase 1 lists and tests the `choose` endpoint, but its `window.choose_folder()` dependency is only implemented in Phase 2.
- **Fix**: Move the endpoint and its tests to Phase 2 to land with the helper, or put the helper in Phase 1.
- **Decision**: FIXED — the choose step and its tests moved to Phase 2 with window.choose_folder().

### F6 — The path guarantee conflicts with the localhost contract

- **Severity**: OBSERVATION
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Requirement Definition
- **Location**: Current State Analysis and Phase 1
- **Detail**: The plan says paths never leave the process, while the localhost status includes the absolute root path and folder IDs include relative paths. The review found no recorded requirement that the local browser must be denied those paths.
- **Fix**: State which path data the local browser may receive and which data must stay off LAN responses.
- **Decision**: FIXED — the path rule is written in Current State Analysis: a loopback client may see root paths and folder ids; the LAN gets no path or Folders id.
