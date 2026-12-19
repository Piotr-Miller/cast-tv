# Next steps (2026-12-19, S-18 Folders merged and archived; S-19 Phase 1 next)

The standing pause note; overwrite it at the next handoff. Claude ticks each step (`- [x]`) as
soon as it is done, with the date and, for a merge or a recorded row, the PR or commit.

## Where it stands

- **S-18 Folders** is merged (PR #124, rebase, main `6075aee`, 2026-12-19) and archived as
  completed (PR #129, main `8dee878`; `context/archive/2026-12-11-s18-local-folder/`, archive
  commit `b839e62`): its SHAs are rewritten from `main`, the roadmap shows S-18 done. Every
  manual row is confirmed (2.7 on Windows 11 on 2026-12-19). The one impl review covered Phase 1
  only; Phases 2-3 were not reviewed (archive warning, owner chose Completed).
- **S-19 film thumbnails** (`context/changes/s19-film-thumbnails/`, branch
  `s19-film-thumbnails`, pushed, no PR, `9ef1f23`): research, plan and brief; Codex plan review
  in four rounds, F1-F15 fixed, verdict SOUND. Owner's decisions: the system's ffmpeg (no
  bundling), the first keyframe at or after 1 s, frames cached on disk, one Diagnostics hint
  when ffmpeg is missing, building starts after PR #124 is merged (done).
- **Merged on main today:** #125 (a Windows path compared as JSON text in `tests/test_api.py`),
  #126 (lesson "Look for a path in JSON text in its JSON form"), #127 (README paragraphs
  re-wrapped), #128 (the Millrune lessons header); main `6e4ab9f`.
- **Branches:** `main`, `s18-local-folder`, `s19-film-thumbnails`, locally on Fedora and on
  GitHub; the merged ones were deleted (owner's yes). On Windows, `git fetch --prune` drops the
  stale remote names; old local branches there can go the same way.
- **Fedora and Windows 11 are a dual boot on one laptop:** every switch is a reboot.

## Next

- [x] 1. On Windows 11, in `C:\Source\cast-tv`: `git fetch --prune; git switch s18-local-folder;
   git pull`, then `.venv\Scripts\pip install -e ".[test,window]"`. **Done 2026-12-19** (by Claude).
- [x] 2. Close the installed cast-tv 0.7.0 if it runs, then start the branch window:
   `.venv\Scripts\python -m castlib`. **Done 2026-12-19** (0.7.0 was not running; Claude started
   the window, which found the TV `83" OLED (192.168.50.142)`).
- [x] 3. Row 2.7: in the window's Folders tab, press **Choose folder…**; the Windows folder
   dialog opens; pick a folder with a film; its tile appears; open it, tick the film, press
   **Cast**; the film plays on the TV. Tell Claude what was seen; Claude records it in
   `research.md`, ticks 2.7 and pushes to PR #124.
   **Done 2026-12-19** (the owner: "1 do 4 ok"; recorded in `research.md`, row 2.7 ticked in
   `plan.md`, pushed to PR #124).
- [x] 4. For S-19 (S-19 research, Open Question 6): in a PowerShell window run `where.exe ffmpeg`;
   it should print that it finds no files. Tell Claude what it printed; nothing is installed yet.
   **Done 2026-12-19** (run by Claude on the Windows 11 laptop: `INFO: Could not find files for
   the given pattern(s).`; to go into the S-19 research at step 7).
- [x] 5. The owner merges PR #124 with **Rebase and merge**. **Done 2026-12-19** (main `6075aee`).
- [x] 6. After 5: Claude writes the S-18 plan's SHAs again from `main` and archives the change.
   **Done 2026-12-19** (PR #129: `2d75ad3` SHAs, `b839e62` archive, `ed949d8` sync record).
- [x] 7. The owner merges the `s18-after-merge` PR with **Rebase and merge** and writes "gotowe".
   **Done 2026-12-19** (PR #129, main `8dee878`).
- [x] 8. After 7: the merge gives `chore(archive): close s18-local-folder` a new SHA; Claude writes
   it into `archive_commit` of the archived `change.md` in a small PR (as #119 did for S-17).
   **Done 2026-12-19** (`2bef35b` -> `b839e62`, branch `s18-archive-commit`, with its PR).
- [ ] 9. After 7: Claude rebases `s19-film-thumbnails` onto the new `main`, writes step 4's
   `where.exe ffmpeg` answer into the S-19 research (Open Question 6) and starts
   `/rune-implement s19-film-thumbnails phase 1`.

## How to resume with Claude

Write "co dalej" in the cast-tv checkout (on Windows: `C:\Source\cast-tv`) after
`git fetch --prune; git switch s18-local-folder; git pull`.
