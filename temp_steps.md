# Next steps (2026-12-26, v0.8.1 on Fedora; flaky test fixed in PR #141; Windows 11 and the next item left)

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
- **Archived** as `completed` by PR #138 → `context/archive/2026-12-24-s20-select-all/` (archive
  commit `9e7c798`, written into `archive_commit` by #139); roadmap S-20 → done. No implementation
  review was run for S-20 (the archive's one warning).
- **v0.8.1 is released** (2026-12-25, PR #139, annotated tag on `889f752`, release run
  51859942072): Select all. Files `cast-tv-linux-x64` (156,039,384 B, SHA-256 `83765b2c…`) and
  `cast-tv-windows-x64.exe` (18,729,984 B, SHA-256 `a31839d2…`).
- **v0.8.1 on Fedora:** `~/Applications/cast-tv-linux-x64` (the menu entry's file) was replaced in
  place; v0.8.0's unpacked build (`~/.cache/cast-tv/0.8.0-gh50880702975.1`, 526 MB) was removed
  (owner's yes).
- **Merged by Claude** at the owner's request ("rób wszystko, wydajemy też 0.8.1"): PRs #137,
  #138, #139 and this file's PR, an exception to AGENTS.md's rule, which itself is unchanged. The
  merged branches are deleted on GitHub and in the Fedora checkout.
- **The flaky test is fixed in PR #141** (owner chose it as the next item, 2026-12-26):
  `tests/test_folders.py::test_cast_summary_has_no_path_on_lan` read `/api/status` before the cast
  reached the TV (`App._promote`), when `cast` is still `null`, and subscripted it. The test now
  waits through `null`; with `_promote` held back 0.3 s the old test failed every time, the new one
  passes. Test-only change.
- **Fedora and Windows 11 are a dual boot on one laptop:** every switch is a reboot.

## Next

- [x] 1. PR #137 merged (rebase). — 2026-12-25, main `c3ae382`.
- [x] 2. The PR of branch `s20-after-merge` (SHAs rewritten from main, the archive, roadmap S-20 →
   done, this file) merged. — 2026-12-25, PR #138, main `201a56f`.
- [x] 3. The release PR (`archive_commit` rewritten from main, version 0.8.1) merged, tag `v0.8.1`
   pushed, the release run green with both files. — 2026-12-25, PR #139, main `889f752`, run
   51859942072.
- [ ] 4. The first start of the published v0.8.1 files.
   - [x] Fedora — 2026-12-26, by Claude: SHA-256 matched the release, `--version` printed
     `cast-tv 0.8.1` (new cache folder `0.8.1-gh51859942072.1`), started from the menu entry
     (`gtk-launch cast-tv`); `/api/status` showed 0.8.1 with the TV `83" OLED` ready, and the
     served UI holds the Select all row.
   - [ ] Windows 11: download `cast-tv-windows-x64.exe` from the release v0.8.1, replace the old
     file and start it once (`--version` prints `0.8.1`; the firewall may ask once). The Windows
     checkout may still hold local copies of deleted branches (`git fetch --prune`).
- [ ] 5. PR #141 (the flaky test) merged with **Rebase and merge**.
- [ ] 6. The owner picks the next roadmap item (S-14 recommended).

## How to resume with Claude

Write "co dalej" in the cast-tv checkout (on Windows: `C:\Source\cast-tv`) after
`git fetch --prune; git switch main; git pull`.
