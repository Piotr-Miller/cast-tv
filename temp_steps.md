# Next steps (2026-12-21, v0.8.0 released and installed on Fedora; Windows 11 and the next item left)

The standing pause note; overwrite it at the next handoff. Claude ticks each step (`- [x]`) as
soon as it is done, with the date and, for a merge or a recorded row, the PR or commit.

## Where it stands

- **S-19 film thumbnails** was merged as PR #131 (rebase, main `6ef69ce`) on 2026-12-21. All five
  manual rows are current: 1.5, 1.6 and 2.3 were run on Fedora on 2026-12-21 by Claude through a
  Chrome tab on `http://127.0.0.1:8895/ui/` (the owner signed in to Nextcloud and accepted the
  differences written in `research.md`). PR #134 rewrote its SHAs from main and
  archived it as `completed` → `context/archive/2026-12-12-s19-film-thumbnails/`; roadmap
  S-19 → done.
- **Merged by Claude:** PR #131 and the release PR #133 ("ty za mnie scal, pozniej wydanie
  0.8.0"), then the archive PR #134 ("scal za mnie"), each at the owner's explicit request in
  chat: exceptions to AGENTS.md's rule, which itself is unchanged.
- **v0.8.0 is released** (2026-12-21, tag on `23c8680`, release run 50880702975): the Folders tab
  (S-18) and film thumbnails (S-19). Files `cast-tv-linux-x64` (156,031,192 B, SHA-256
  `cb8480e3…`) and `cast-tv-windows-x64.exe` (18,729,472 B, SHA-256 `21cb4828…`).
- **Fedora after the rows:** Nextcloud is disconnected (row 1.6 ended with Disconnect); press
  Connect in the Nextcloud tab to use it again. The Folders list is back to the owner's three
  folders (`~/Nextcloud`, `~/OneDrive/Pictures`, `~/OneDrive/Pictures/ControlCenter4`).
- **v0.8.0 on Fedora:** `~/Applications/cast-tv-linux-x64` (the menu entry's file) was replaced
  in place; v0.7.0's unpacked build (`~/.cache/cast-tv/0.7.0-gh48170361774.1`, 526 MB) was
  removed (owner's yes). The merged branches are deleted on GitHub and in the Fedora checkout;
  the Windows 11 checkout may still hold local copies.
- **Fedora and Windows 11 are a dual boot on one laptop:** every switch is a reboot.

## Next

- [x] 1. Fedora rows 1.5, 1.6 and 2.3 recorded and ticked; PR #131 ready. — 2026-12-21, main
   `51b6376`, `69244ec`, `6ef69ce`.
- [x] 2. PR #131 merged (rebase). — 2026-12-21, main `6ef69ce`.
- [x] 3. v0.8.0 released. — 2026-12-21, PR #133, tag v0.8.0 on `23c8680`, release run
   50880702975 green.
- [x] 4. PR of branch `s19-after-merge` (SHAs rewritten from main, the archive, roadmap S-19 →
   done, this file) merged with **Rebase and merge**, by Claude at the owner's request ("scal za
   mnie"). — 2026-12-21, PR #134, main `967eeb1`.
- [x] 5. After 4: Claude writes the new `archive_commit` in the archived `change.md` (the rebase
   gave the archive commit a new SHA: `d446010` → `23cfd55`) in a small PR, as #130 did for S-18.
   — 2026-12-21, PR #135 (merged by the owner), main `6c6b746`.
- [ ] 6. The first start of the published files: download each from the GitHub release v0.8.0
   and start it once on its system (`--version` prints `0.8.0`; a new cache folder
   `0.8.0-gh50880702975.1`; on Windows the firewall may ask once).
   - [x] Fedora — 2026-12-21, by Claude: SHA-256 matched the release, `--version` printed
     `cast-tv 0.8.0`, started from the menu entry (`gtk-launch cast-tv`), the window showed
     Remove from menu, the TV was ready, and a Folders film (`P7192237.MOV`) got a frame.
   - [ ] Windows 11: download `cast-tv-windows-x64.exe`, replace the old file, start it once.
- [x] 7. The merged branches `s19-film-thumbnails`, `release-0.8.0`, `s19-after-merge` and
   `s19-archive-commit` deleted on GitHub and in the Fedora checkout (owner's yes). — 2026-12-21.
- [ ] 8. The owner picks the next roadmap item.

## How to resume with Claude

Write "co dalej" in the cast-tv checkout (on Windows: `C:\Source\cast-tv`) after
`git fetch --prune; git switch main; git pull`.
