# Next steps (2026-12-12, S-18 Folders: PR #124 waits for the Windows row 2.7)

The standing pause note; overwrite it at the next handoff. Claude ticks each step (`- [x]`) as
soon as it is done, with the date and, for a merge or a recorded row, the PR or commit.

## Where it stands

- **S-18 Folders** (`context/changes/s18-local-folder/`) is built in three phases on branch
  `s18-local-folder`, PR #124, CI green on Ubuntu and Windows. The impl review's F1-F7 are fixed.
- **Manual rows done** (Fedora, TV and phone, `research.md`): 1.3, 2.4, 2.5, 2.6, 3.2.
  **Open:** 2.7 on Windows 11.
- **PR #125** (test-only: a Windows path compared as JSON text in `tests/test_api.py`) was merged
  on 2026-12-12 (main `b7f4cbc`).
- **Branches cleaned up** (2026-12-12, owner's yes): only `main` and `s18-local-folder` remain,
  locally on Fedora and on GitHub. Deleted: `fix-api-test-json-paths` (#125), `s17-nextcloud`,
  `s12-desktop-window`, `s12-phase3`, `s12-phase4`, `s12-review-fixes`, `s16-faster-start` and
  the remote `docs/v070-fedora-first-start` (#123), all merged. On Windows, `git fetch --prune`
  drops the stale remote names; old local branches there can go the same way.
- **Fedora and Windows 11 are a dual boot on one laptop:** every switch is a reboot.

## Next

- [ ] 1. On Windows 11, in `C:\Source\cast-tv`: `git fetch --prune; git switch s18-local-folder;
   git pull`, then `.venv\Scripts\pip install -e ".[test,window]"`.
- [ ] 2. Close the installed cast-tv 0.7.0 if it runs, then start the branch window:
   `.venv\Scripts\python -m castlib`.
- [ ] 3. Row 2.7: in the window's Folders tab, press **Choose folder…**; the Windows folder
   dialog opens; pick a folder with a film; its tile appears; open it, tick the film, press
   **Cast**; the film plays on the TV. Tell Claude what was seen; Claude records it in
   `research.md`, ticks 2.7 and pushes to PR #124.
- [ ] 4. The owner merges PR #124 with **Rebase and merge**.
- [ ] 5. After 4: Claude writes the plan's SHAs again from `main` and archives the change.

## How to resume with Claude

Write "co dalej" in the cast-tv checkout (on Windows: `C:\Source\cast-tv`) after
`git fetch; git switch s18-local-folder; git pull`.
