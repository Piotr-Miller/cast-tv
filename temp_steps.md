# Next steps (2026-12-20, S-19 film thumbnails: only the Fedora rows are left)

The standing pause note; overwrite it at the next handoff. Claude ticks each step (`- [x]`) as
soon as it is done, with the date and, for a merge or a recorded row, the PR or commit.

## Where it stands

- **S-18 Folders** is merged and archived (PRs #124, #129); its `archive_commit` was fixed to
  `b839e62` by PR #130 (main `7232860`, 2026-12-20). The merged branches `s18-local-folder`,
  `s18-after-merge` and `s18-archive-commit` were deleted on GitHub and on Windows (owner's yes,
  2026-12-20); the Fedora checkout may still hold a local `s18-local-folder`.
- **S-19 film thumbnails** (`context/changes/s19-film-thumbnails/`, branch
  `s19-film-thumbnails`, draft PR #131, `0cc7d8d`): all three phases are implemented. Reviews:
  phase 1 in three rounds, phase 2 in two, then the full review **APPROVED** (a fresh Claude
  session; `reviews/impl-review-a9b695d.md`). After it, by the owner's decision during row 2.4,
  Diagnostics shows the ffmpeg install command in its own box with a **Copy command** button
  (`376de7f`, `CastError.command`). CI is green on Ubuntu and Windows.
- **Manual rows:** 2.4 (Windows 11, without ffmpeg then after `winget install Gyan.FFmpeg`)
  accepted at `376de7f`; 3.2 (the owner read the README and PRD lines) accepted at `13487ba`.
  Open: **1.5, 1.6, 2.3**, all on Fedora. Observations go into the change's `research.md`
  (section *Acceptance notes*) before a row is ticked.
- **Windows 11 laptop:** ffmpeg 9.1 (winget `Gyan.FFmpeg`, full build) is now installed and on
  the user's `Path`. To see the no-ffmpeg path again, remove its folder from `$env:Path` in one
  PowerShell window only (see the row 2.4 re-check in `research.md`).
- **Not released yet:** S-18 Folders and S-19 came after v0.7.0 (2026-12-08).
- **Fedora and Windows 11 are a dual boot on one laptop:** every switch is a reboot.

## Next

- [ ] 1. On Fedora, in the cast-tv checkout (Claude): `git fetch --prune`. The local
   `s19-film-thumbnails` predates the rebase onto main: if `git cherry origin/s19-film-thumbnails
   s19-film-thumbnails` prints no `+` line, `git switch -C s19-film-thumbnails
   origin/s19-film-thumbnails`. If `git cherry origin/main s18-local-folder` prints no `+` line,
   `git branch -D s18-local-folder` (owner's yes, 2026-12-20). Then
   `.venv/bin/pip install -e ".[test,window]"`, check that `ffmpeg -version` is the RPM Fusion
   build (not `ffmpeg-free`), and run `python -m pyflakes castlib tests` and `python -m pytest`
   (`tests/test_frames.py::test_real_ffmpeg_frame` must run, not skip).
- [ ] 2. Row 1.5: Claude empties `~/.cache/cast-tv/frames` and starts the branch window with
   `-d` (`.venv/bin/python -m castlib -d`). In the cast-tv window the owner opens the **Nextcloud**
   tab, then `Pictures` → `OM Workspace` → a day → `video`: every film tile turns from the
   gradient into a frame, and photos keep the server's preview. Claude reads the bytes of each
   relay transfer from the debug log, times the last tile, and writes both down.
- [ ] 3. Row 1.6: the owner closes the cast-tv window with its close button; Claude starts it
   again; the same folder shows its frames at once, and the debug log shows no new relay
   transfers. Then the owner presses **Disconnect** in the Nextcloud tab, and Claude checks that
   `~/.cache/cast-tv/frames/nextcloud` is gone. Nextcloud needs **Connect** again afterwards.
- [ ] 4. Row 2.3: in the cast-tv window's **Folders** tab the owner presses **Choose folder…**
   and adds `~/Nextcloud/Pictures/OM Workspace`, then `~/OneDrive/Dokumenty/Videos`, and opens
   a folder with films in each: every film tile turns into a frame. Then the owner presses
   **Remove all folders**, then the same button, now **Remove all folders?**, and Claude checks that
   `~/.cache/cast-tv/frames/folders` is gone.
- [ ] 5. Claude records rows 1.5, 1.6 and 2.3 in `research.md`, ticks them with
   `/rune-implement s19-film-thumbnails` (acceptance mode), pushes to PR #131 and marks it ready
   for review (`gh pr ready 131`).
- [ ] 6. The owner merges PR #131 with **Rebase and merge**.
- [ ] 7. After 6: Claude writes the S-19 plan's SHAs again from `main` and archives the change
   (`/rune-archive s19-film-thumbnails`; roadmap S-19 done) in a PR; after the owner merges it,
   a small PR writes the new `archive_commit` (as #130 did for S-18).
- [ ] 8. The owner decides: release v0.8.0 (Folders and film thumbnails) or the next roadmap item.

## How to resume with Claude

On Fedora, write "co dalej" in the cast-tv checkout after `git fetch --prune; git switch main;
git pull`, so this file is the current one.
