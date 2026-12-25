# Next steps (2026-12-25, S-20 merged and archived; v0.8.1 being released)

The standing pause note; overwrite it at the next handoff. Claude ticks each step (`- [x]`) as
soon as it is done, with the date and, for a merge or a recorded row, the PR or commit.

## Where it stands

- **S-20 Select all** was merged as PR #137 (rebase, main `c3ae382`) on 2026-12-25. A row above
  the tiles of the open folder holds **Select all (N)**: it ticks every loaded tile after the
  Video / Photos filter, in on-screen order and each file once; pressed again (**Deselect all
  (N)**) it unticks only those. While Load more is offered, a hint says only the loaded tiles
  count. Both manual rows are current (accepted at `0632734` on main): 1.5, all 8 photos of
  `Nextcloud/Pictures/OM Workspace/2026_02_07` on the TV in order (owner watched); 1.6, the row
  and its hint at 390 px, in a 390 px frame of the same UI (owner accepted the frame).
- **Archived** as `completed` → `context/archive/2026-12-24-s20-select-all/`; roadmap S-20 → done.
  No implementation review was run for S-20 (the archive's one warning).
- **Merged by Claude** at the owner's request ("rób wszystko, wydajemy też 0.8.1"): PR #137 and
  the follow-up PRs of this release, an exception to AGENTS.md's rule, which itself is unchanged.
- **A pre-existing flaky test, not fixed:** `tests/test_folders.py::test_cast_summary_has_no_path_on_lan`
  failed once on main (`status["cast"]` was `None` right after `POST /api/cast`) and passed alone
  and 8 runs in a row. A race older than S-20; worth its own small change.
- **Fedora and Windows 11 are a dual boot on one laptop:** every switch is a reboot.

## Next

- [x] 1. PR #137 merged (rebase). — 2026-12-25, main `c3ae382`.
- [ ] 2. The PR of branch `s20-after-merge` (SHAs rewritten from main, the archive, roadmap S-20 →
   done, this file) merged with **Rebase and merge**.
- [ ] 3. After 2: the release PR (`archive_commit` rewritten from main, version 0.8.1) merged, tag
   `v0.8.1` pushed, the release run green with both files.
- [ ] 4. The first start of the published v0.8.1 files: Fedora (`~/Applications/cast-tv-linux-x64`,
   the menu entry's file) and Windows 11 (`cast-tv-windows-x64.exe`; the firewall may ask once).
- [ ] 5. The owner picks the next roadmap item (S-14 or the flaky test above).

## How to resume with Claude

Write "co dalej" in the cast-tv checkout (on Windows: `C:\Source\cast-tv`) after
`git fetch --prune; git switch main; git pull`.
