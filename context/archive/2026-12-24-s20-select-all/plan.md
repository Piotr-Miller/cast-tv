# Select all loaded tiles Implementation Plan

## Overview

Add one button that ticks every tile the open folder shows, so a slideshow of a whole folder no
longer takes a tick on each photo. The owner asked for it after a photo-show session on
2026-12-24: "przydało by się zaznacz wszystkie pliki" ("a select-all-files would be useful"). They
chose to build it now and to cover only the tiles already loaded ("teraz, tylko wczytane kafelki").

## Current State Analysis

- The selection is page state only: `selection: []` in `castlib/ui/app.js:110`, in tick order
  (`app.js:3`). `toggle(it)` (`app.js:595`) adds or removes one `{source, id, name, kind}`.
  `key(it)` (`app.js:593`) is `source + ':' + id`. `clearSelection()` (`app.js:601`) empties it.
- A tile is ticked one at a time, with the tick button or a click on the thumbnail
  (`castlib/ui/index.html:464-467`). The bottom bar shows "N items selected", **Clear selection**
  and **Start show** (`index.html:508-530`). `startShow()` (`app.js:621`) posts the selection in
  its order to `/api/show`.
- The tiles of the open folder are `visible(items(tab))` (`index.html:460-461`). `visible()`
  (`app.js:587`) applies the All / Video / Photos filter. `items()` (`app.js:461`) is everything
  loaded so far.
- Lists come in pages: 200 a page for Folders, Nextcloud and OneDrive, 100 for GoPro and Google
  Photos (`PAGE_SIZE` in `castlib/sources/*.py`). **Load more** shows while `listOf(tab).next` is
  set and the tab is not expired (`index.html:492-494`).
- **The filters are hidden on the phone**: `@media (max-width: 720px) { .filters { display: none; } }`
  (`castlib/ui/style.css:280`). A button among the filters would vanish with them. That is why the
  owner chose a row above the tiles (decision 2026-12-24, below).
- The list header (`index.html:392-398`) is a flex row that does not wrap (`style.css:147`). It has
  no room for a second button and a hint on a phone.
- Lesson "A message from a user action is not owned by the status poll" (`lessons.md`) does not
  bite here. The hint comes from list state (`next`), not from a user action, and the poll never
  rewrites `lists`.

### Carried from predecessor

none — no Predecessor line

## Definitions

| Term | Decided meaning | Origin | On degenerate data (tie, duplicate, empty, boundary, legacy) | Verified by |
| ---- | --------------- | ------ | ------------------------------------------------------------- | ----------- |
| all (the tiles Select all covers) | The tiles the open folder of the active tab shows now: `visible(items(tab))`, everything loaded so far after the All / Video / Photos filter | user (2026-12-24: "tylko wczytane kafelki"; the filter in the accepted proposal) | No tile shown: the row is hidden. One tile: "Select all (1)". Filter Photos: videos are left as they are. More pages on the server: only the loaded ones, with the hint. | `test_select_all_honours_the_filter`, `test_select_all_hint_follows_load_more`, `test_select_all_row_sits_above_the_tiles` |
| already selected | A tile whose `key()` (source and id) is in the selection | user (accepted proposal: "bez duplikatów") | The same key twice in a list, or a tile ticked before: added once | `test_select_all_appends_the_visible_tiles_once` |
| order | The selection keeps its tick order. Select all appends the tiles that are not yet selected, in on-screen order. | user (accepted proposal: "w kolejności z ekranu, za tymi, które już były zaznaczone") | A tile ticked earlier keeps its place. The show plays in that order. | `test_select_all_appends_the_visible_tiles_once` (the `/api/show` body) |
| Deselect all | The same button, labelled "Deselect all (N)" while every shown tile is selected. It removes just those tiles. | user (accepted proposal) | Picks from another tab, another folder, or hidden by the filter stay selected | `test_deselect_all_removes_only_the_visible_tiles` |
| more in the folder | `listOf(tab).next` is set and the tab is not expired: exactly when **Load more** shows | user (accepted proposal: "Jeśli widać „Load more”, przycisk podpowie") | An expired list with `next`: no hint, as no Load more. The last page loaded: the hint goes. | `test_select_all_hint_follows_load_more` |

## Desired End State

Above the tiles of any open folder, on the computer and on the phone, a row holds a
**Select all (N)** button, where N is the number of tiles shown. Pressing it ticks every shown
tile that is not yet ticked, in on-screen order, after what was ticked before. The bottom bar then
counts them, and **Start show** plays them in that order. While every shown tile is ticked, the
button reads **Deselect all (N)** and unticks just those. While more of the folder can still be
loaded, the row says so next to the button: "Only the tiles loaded so far; Load more at the
bottom brings the rest."

### Key Discoveries:

- `visible(items(tab))` is already the exact set the grid renders (`index.html:460-461`). Select
  all reuses it, so it can never disagree with the screen.
- `.filters` is hidden at ≤720 px (`style.css:280`). The new row must not sit inside
  `nav.tabs .filters`, and no phone rule may hide it.
- The selection entry shape is fixed by `toggle()` (`app.js:599`). `startShow()` reads only
  `source` and `id`.
- UI behaviour is tested by running `app.js` in node through `drive_ui` (`tests/test_ui.py:138`)
  with scripted answers. Markup is tested by slicing `index.html` text.

## What We're NOT Doing

- Fetching further pages (owner decision 2026-12-24: only the loaded tiles). Load more stays a
  separate press.
- Selecting inside subfolders: a folder tile is not a file, and the button covers only the files
  shown.
- The "From the command line" section (`index.html:205-231`): it has its own grid, and the button
  acts on the active tab's list. This is an assumption the plan states, see the brief.
- Changes to the server, `/api/show` or any source: this is UI only.
- A Windows manual row: the change is plain `app.js` / HTML / CSS with no OS-specific call, and
  CI runs the UI tests on `windows-latest`.
- Releasing: a release (v0.8.1) is a separate step after the merge, if the owner wants one.

## Implementation Approach

Three small methods in the selection block of `app.js`, one row in the list section of
`index.html` between the folder chips and the grid, one CSS rule, the tests and one README
sentence. The selection is replaced in one assignment, not pushed tile by tile, so Alpine renders
once and 200 tiles cost one update.

## Phase 1: Select all above the tiles

### Overview

Build the button, its label, its hint and its tests, and document it in the README.

### Changes Required:

#### 1. The selection logic

**File**: `castlib/ui/app.js`

**Intent**: Add Select all / Deselect all for the shown tiles of a tab, and the two derived values
the row needs. Put them next to `toggle()` and `clearSelection()`.

**Contract**:
- `shownAllSelected(name)`: true when `visible(items(name))` is not empty and every tile in it
  `isSelected`.
- `selectAll(name)`: when `shownAllSelected(name)`, remove from `selection` every entry whose key
  is among the shown tiles. Otherwise append the shown tiles whose key is not yet in `selection`,
  once per key, in on-screen order, as `{source, id, name, kind}` like `toggle()`. Assign
  `this.selection` once; do not push in a loop. Use a `Set` of keys, not `isSelected` per tile.
- `selectAllLabel(name)`: `'Select all (' + n + ')'` or `'Deselect all (' + n + ')'`, where `n` is
  the number of shown tiles.
- `moreToLoad(name)`: `!!listOf(name).next && !expired(name)`, the condition of the Load more row.

#### 2. The row above the tiles

**File**: `castlib/ui/index.html`

**Intent**: A row inside the list section (`<template x-if="listVisible(tab)">`), after
`<div class="folders">` and before `<div class="grid">`, shown only when tiles are shown. It holds
the button and the hint. It is outside `nav.tabs` so the phone keeps it.

**Contract**: `<div class="selectbar" x-show="visible(items(tab)).length" x-cloak>` with
`<button @click="selectAll(tab)" x-text="selectAllLabel(tab)" :title="…">` and
`<span class="small muted" x-show="moreToLoad(tab)">Only the tiles loaded so far; Load more at the bottom brings the rest.</span>`.

#### 3. Its style

**File**: `castlib/ui/style.css`

**Intent**: Lay the row out as a wrapping flex line with a small gap above the grid. It needs no
phone override, and no `display: none` rule may reach it.

**Contract**: one `.selectbar { … }` rule in a new `/* ---- S-20 … */` block at the end of the file.

#### 4. The tests

**File**: `tests/test_ui.py`

**Intent**: Prove the decided definitions on degenerate data through `drive_ui`, and prove the
markup's placement. Add a `# ---- S-20: Select all` block at the end.

**Contract**: the tests named under Testing Strategy.

#### 5. The README

**File**: `README.md`

**Intent**: One sentence in the "Five tabs" / "Casting" bullets (`README.md:97-104`): **Select
all** above the tiles ticks every tile the folder shows (loaded so far, after the filter), and
again unticks them.

**Contract**: the bullet text only.

### Success Criteria:

#### Automated Verification:

- pyflakes is clean: `.venv/bin/python -m pyflakes castlib tests` — at planning: exit 0
- app.js parses: `node --check castlib/ui/app.js` — at planning: exit 0
- The Select all tests pass: `.venv/bin/python -m pytest -q tests/test_ui.py -k "select_all"` — at planning: exit 5 — expected until Phase 1 (no Select all test exists yet: nothing collected)
- The full test suite passes: `.venv/bin/python -m pytest -q` — at planning: exit 1 — unrelated to this change: `tests/test_folders.py::test_cast_summary_has_no_path_on_lan` failed once (`status["cast"]` was `None` right after `POST /api/cast`) and passed alone; see Open Risks in the brief

#### Manual Verification:

- Fedora, the real TV: in a Chrome tab at http://127.0.0.1:8895/ui/ the agent opens a folder of photos, presses **Select all (N)** above the tiles, then **Start show**; the owner sees the folder's first photo on the TV, and the UI's Queue lists all N in on-screen order — surface: castlib/ui/app.js, castlib/ui/index.html
- Phone width: with the Chrome window at 390 px wide, the **Select all (N)** row shows above the tiles with its label on one line, and in a folder that offers Load more the hint shows next to it — surface: castlib/ui/index.html, castlib/ui/style.css

**Implementation Note**: Manual checks are acceptance. `/rune-implement` commits the phase once its
automated verification passes, then asks the owner about these; the agent drives the UI through
Chrome and the owner only watches the TV.

---

## Testing Strategy

### Unit Tests:

All in `tests/test_ui.py`, through `drive_ui` (skipped without node):

- `test_select_all_appends_the_visible_tiles_once`: a Nextcloud list of four tiles plus a
  duplicate key, with a GoPro tile and the third Nextcloud tile ticked first. Select all gives the
  order GoPro 9, NC 3, NC 1, NC 2, NC 4, each once. The label goes from "Select all (4)" to
  "Deselect all (4)". **Start show** posts the items in that order.
- `test_select_all_honours_the_filter`: with filter `photo`, only the photos are added and the
  label counts only them. Back on `all`, the label reads "Select all (N)" again, because the videos
  are not selected.
- `test_deselect_all_removes_only_the_visible_tiles`: after Select all, Deselect all leaves only
  the other tab's pick. Then, with all ticked and filter `photo`, Deselect all leaves the videos
  ticked.
- `test_select_all_hint_follows_load_more`: `moreToLoad` is true with `next`, false after the last
  page, and false on an expired tab that still has `next`. Select all after Load more adds only
  the new tiles.
- `test_select_all_row_sits_above_the_tiles`: in the list section the `selectbar` row comes after
  `class="folders"` and before `class="grid"`. It is not inside `<nav class="tabs">`. It carries
  `x-show="visible(items(tab)).length"`, `selectAll(tab)`, `selectAllLabel(tab)` and
  `moreToLoad(tab)`. No `@media` rule in `style.css` hides `.selectbar`. An empty list makes
  `selectAll` change nothing and `shownAllSelected` false.

### Integration Tests:

- None: no server code changes.

### E2E Tests:

- None: the project has no browser runner. The rendered row is covered by the two manual rows.

### Manual Testing Steps:

1. Start cast-tv on Fedora with `-d`, open http://127.0.0.1:8895/ui/ in a Chrome tab, and open a
   photo folder on the Folders or Nextcloud tab.
2. Press **Select all (N)**, check that the bottom bar says "N items selected", and press
   **Start show**. The owner watches the TV for the first photo; the Queue lists N in order.
3. Narrow the Chrome window to 390 px, open a folder with more than one page, and check the row
   and its hint.

## Performance Considerations

200 tiles a page: Select all builds one `Set` and assigns the selection once. `isSelected` per
tile is already O(selection) per render today; this change adds nothing per render.

## Migration Notes

None: the selection lives only in the page.

## References

- Owner's request and decisions: chat, 2026-12-24 (`change.md` Notes)
- Similar implementation: `toggle()` / `clearSelection()` at `castlib/ui/app.js:595-601`; the Load
  more row at `castlib/ui/index.html:492-494`

## Progress

> Convention: `- [ ]` pending, `- [x]` done, `- [-]` not applicable (` — n/a: <reason>` required). Append ` — <commit sha>` when a step lands. A Manual row takes ` — accepted at <full sha>` when a human confirms it. Do not rename step titles. See `references/progress-format.md`.

### Phase 1: Select all above the tiles

#### Automated

- [x] 1.1 pyflakes is clean — 719eb4f
- [x] 1.2 app.js parses — 719eb4f
- [x] 1.3 The Select all tests pass — 719eb4f
- [x] 1.4 The full test suite passes — 719eb4f

#### Manual

- [x] 1.5 Fedora, the real TV: Select all in a photo folder, then Start show plays all N in order — accepted at 0632734e7a5b96ac2083238d90f83ff2e2a30fc8
- [x] 1.6 Phone width: the Select all row and its hint show above the tiles — accepted at 0632734e7a5b96ac2083238d90f83ff2e2a30fc8
