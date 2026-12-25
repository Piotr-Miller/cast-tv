---
date: 2026-12-25T23:36:00+01:00
researcher: Claude (Opus 5.5)
git_commit: b3ebf7a
branch: s20-select-all
repository: cast-tv
topic: "Manual observations for Select all (rows 1.5 and 1.6)"
tags: [manual-verification, ui, slideshow]
status: complete
last_updated: 2026-12-25
last_updated_by: Claude (Opus 5.5)
---

# Manual observations: Select all

The plan needed no codebase research beyond what `plan.md` records; this file holds the
observations its Manual rows require (AGENTS.md, Definition of done).

### Row 1.5 — 2026-12-25, the owner's laptop on Fedora 45, commit b3ebf7a

- **Run by Claude, at the owner's request:** this branch's cast-tv started with
  `.venv/bin/python -m castlib -d --no-window --no-browser` (version 0.8.0 plus this branch), its UI
  driven through a Chrome tab on `http://127.0.0.1:8895/ui/`; TV `83" OLED` (192.168.50.142),
  state ready. The owner watched the TV.
- **Material:** Folders tab → `Nextcloud` → `Pictures` → `OM Workspace` → `2026_02_07`, a local
  folder of 8 JPG photos (10.4-11.5 MB each), no subfolders, nothing ticked before.
- **Select all:** the row above the tiles showed `Select all (8)`. Pressed with a mouse click: all
  8 tiles turned ticked, the button read `Deselect all (8)`, the bottom bar `8 items selected`.
  The selection, read from the page, was P2071445, P2071446, P2071447, P2071450, P2071451,
  P2071452, P2071453, P2071454: the on-screen order.
- **Start show** (8 s per photo), at about 23:32: the UI showed `SLIDESHOW 1 / 8` with P2071445
  and a Queue of 8 items in the same order. About 17 s later the cast was on P2071447 with the
  TV reporting `PLAYING`. By 23:33:45 the panel read `SLIDESHOW 8 / 8`, `Show finished`, "The TV
  is back on its own input."
- **On the TV, as the owner reported:** all 8 photos, starting with P2071445, one after another,
  and the TV went back to its own input at the end. The debug log shows the TV fetched 8
  distinct media paths, each with 3 GET requests (24 in all).

### Row 1.6 — 2026-12-25, the same laptop and session, commit b3ebf7a

- **Method:** `resize_window` to 390×844 did not narrow the page: the Chrome window is maximized
  and its page stayed 1920 px wide. Claude instead put a 390×740 frame showing the same
  `/ui/` (same origin, same server) on top of the tab; inside it `innerWidth` was 390, the
  `(max-width: 720px)` query matched and the tab bar's `.filters` were hidden (`display: none`),
  as on a phone. The owner accepted the frame in place of the window.
- **Material:** in the frame, Folders → `Nextcloud` → `Pictures` → `OM Workspace` → `2026_11_12`.
  Its first page held 199 photos and the `video` subfolder, with Load more at the bottom.
- **Seen:** under the breadcrumbs and the `video` folder, the row showed `Select all (199)` with
  the hint next to it: "Only the tiles loaded so far; Load more at the bottom brings the rest."
  The label sat on one line (one text line box, no overflow: `scrollWidth` 112 = `clientWidth`
  112) and the row ended 12 px above the first tiles (row bottom 33.9 px, grid top 45.9 px, measured
  in the frame with the row scrolled to its top). The 199 tiles were all visible as photos, and the count matched them.
