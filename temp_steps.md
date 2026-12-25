# Next steps (2026-12-25, S-20 Select all ready to merge as PR #137)

The standing pause note; overwrite it at the next handoff. Claude ticks each step (`- [x]`) as
soon as it is done, with the date and, for a merge or a recorded row, the PR or commit.

## Where it stands

- **S-20 Select all** (`context/changes/s20-select-all/`): asked for by the owner on 2026-12-24
  after a photo show ("przydało by się zaznacz wszystkie pliki"; scope "teraz, tylko wczytane
  kafelki"; placement "Wiersz nad kafelkami"). A row above the tiles of the open folder holds
  **Select all (N)**: it ticks every loaded tile after the Video / Photos filter, in on-screen
  order and each file once; pressed again (**Deselect all (N)**) it unticks only those. While
  Load more is offered, a hint says only the loaded tiles count.
- **PR #137** (branch `s20-select-all`, from main `f489f15`): code `cf16df9`, plan close-out
  `dedb92a`, observations `7c45e70`, acceptance `bb9c84e`. CI green on ubuntu-latest and
  windows-latest for `dedb92a`; local suite 883 passed, 6 skipped.
- **Both manual rows are current** (accepted at `7c45e70`), run on Fedora on 2026-12-25 by Claude
  through a Chrome tab on `http://127.0.0.1:8895/ui/`: 1.5, Select all (8) in
  `Nextcloud/Pictures/OM Workspace/2026_02_07`, then Start show, all 8 photos on the TV in order
  (owner watched); 1.6, the row and its hint at 390 px, checked in a 390 px frame of the same UI
  because the maximized Chrome window would not narrow (owner accepted).
- **A pre-existing flaky test, not fixed:** `tests/test_folders.py::test_cast_summary_has_no_path_on_lan`
  failed once on main (`status["cast"]` was `None` right after `POST /api/cast`) and passed alone
  and 8 runs in a row. A race older than S-20; worth its own small change.
- **Still open from v0.8.0:** the first start of `cast-tv-windows-x64.exe` on Windows 11.
- **Fedora and Windows 11 are a dual boot on one laptop:** every switch is a reboot.

## Next

- [ ] 1. The owner merges PR #137 with **Rebase and merge** (or asks Claude to, in so many words).
- [ ] 2. After 1: Claude rewrites the S-20 SHAs in `plan.md` from main, archives the change as
   `completed` (roadmap S-20 → done) and opens that PR for the owner.
- [ ] 3. The owner decides whether S-20 ships as v0.8.1 now or waits for the next item.
- [ ] 4. Windows 11: download the latest release's `cast-tv-windows-x64.exe`, replace the old
   file and start it once (`--version` prints the release; the firewall may ask once).
- [ ] 5. The owner picks the next roadmap item (S-14 or the flaky test above).

## How to resume with Claude

Write "co dalej" in the cast-tv checkout (on Windows: `C:\Source\cast-tv`) after
`git fetch --prune; git switch main; git pull`.
