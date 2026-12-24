# Select all loaded tiles — Plan Brief

> Full plan: `context/changes/s20-select-all/plan.md`

## What & Why

One button ticks every tile the open folder shows, so a slideshow of a whole folder no longer
takes one tick per photo. The owner asked for it after a photo-show session on 2026-12-24
("przydało by się zaznacz wszystkie pliki").

## Starting Point

Tiles are ticked one by one (`toggle()`, `castlib/ui/app.js:595`). The bottom bar offers only
**Clear selection** and **Start show**. Folders come in pages of 100-200 with **Load more**. The
All / Video / Photos filters are hidden on the phone (`castlib/ui/style.css:280`).

## Desired End State

A row above the tiles, on the computer and the phone, holds **Select all (N)**. It ticks every
shown tile that is not yet ticked, in on-screen order, after earlier picks. While all are ticked
it reads **Deselect all (N)** and unticks just them. While Load more is offered, the row says
that only the loaded tiles count.

## Key Decisions Made

| Decision | Choice | Why (1 sentence) | Source |
| --- | --- | --- | --- |
| When | Build now, development resumed for this | The owner wants it after a real show session | Owner, chat 2026-12-24 |
| Scope | Only the tiles already loaded; no fetching of further pages | Small, predictable; Load more stays a separate press | Owner, chat 2026-12-24 |
| Filter | Select all covers the tiles the filter shows | What is on screen is what gets ticked | Owner (accepted proposal) |
| Order | Appended in on-screen order, after earlier picks, once per item | A show plays in tick order (FR-022) | Owner (accepted proposal) |
| Deselect | The same button unticks only the shown tiles | Picks from other tabs or folders survive | Owner (accepted proposal) |
| Place | A row above the tiles, not among the filters | The filters are hidden on the phone | Owner, chat 2026-12-24 |
| Label | The count in the label: "Select all (56)" | The owner sees how many a press adds | Plan (assumed) |
| Command-line section | Not covered; the button acts on the active tab's list | That section has its own grid and is rare | Plan (assumed) |
| Expired list | The button works there, as the single tick does | Same rule as `toggle()` | Plan (assumed) |

## Scope

**In scope:**
- `selectAll`, `shownAllSelected`, `selectAllLabel` and `moreToLoad` in `app.js`
- the row in `index.html`, one CSS rule, five UI tests, one README sentence

**Out of scope:**
- fetching more pages, subfolders, the server, `/api/show`, a Windows row, the release

## Architecture / Approach

The UI only. The new methods read `visible(items(tab))`, the same set the grid renders, and
replace `selection` in one assignment. The row sits between the folder chips and the grid inside
the list section, outside `nav.tabs`.

## Phases at a Glance

| Phase | What it delivers | Key risk |
| --- | --- | --- |
| 1. Select all above the tiles | The button, its hint, the tests and the README line | The row crowds the phone layout (row 1.6 checks it) |

**Prerequisites:** none; main at f489f15 (v0.8.0).
**Estimated effort:** one short session, plus the two manual rows with the TV.

## Open Risks & Assumptions

- The three "Plan (assumed)" rows above are easy to reverse if the owner wants otherwise.
- The full suite failed once at planning in `tests/test_folders.py::test_cast_summary_has_no_path_on_lan`
  (`status["cast"]` was `None` right after `POST /api/cast`). It passed alone, and
  `tests/test_folders.py` passed 8 runs in a row. This is an older race outside this change. It is
  reported to the owner, not fixed here.

## Success Criteria (Summary)

- On the TV, a show started after one press of Select all plays the whole loaded folder in order.
- The button and its hint are on screen and fit at phone width.
