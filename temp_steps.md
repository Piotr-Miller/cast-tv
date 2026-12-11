# Next steps (2026-12-11, v0.7.0 started on Windows and Fedora; the next roadmap item)

The standing pause note; overwrite it at the next handoff. Claude ticks each step (`- [x]`) as
soon as it is done, with the date and, for a merge or a recorded row, the PR or commit.

## Where it stands

- **S-17 Nextcloud** was merged as PR #117 (rebase, main `747a8fe`) on 2026-12-08 and archived
  as `completed` → `context/archive/2026-11-24-s17-nextcloud/`. All 12 manual rows current;
  row 3.9 n/a (replaced by 5.4). Roadmap S-17 → done.
- **Not reviewed:** the last implementation review (`288fc5b`) predates Phase 5 (a Nextcloud film
  is downloaded before casting) and the 2026-12-08 test fix; the owner archived it as completed
  anyway.
- **CI on Windows:** `test_fresh_sign_in_revokes_the_replaced_password` had failed on
  `windows-latest` since 2026-11-25: Windows resolves `localhost` to `::1` first and waits about
  2 s per refused connect to the IPv4-only fake. Fixed in the test (`747a8fe`); not an app bug.
- **v0.7.0 is released** (2026-12-08, tag on `2234aa3`, release run 48170361774): the Nextcloud
  tab. Files `cast-tv-linux-x64` (155,818,200 B) and `cast-tv-windows-x64.exe` (18,627,584 B,
  SHA-256 `b73c607c…`).
- **Fedora and Windows 11 are a dual boot on one laptop:** every switch is a reboot.
- **The TV** allows DLNA per client (Settings → General → Device Connection Manager → Device List).
- **Measuring on Windows:** check first that `TiWorker` (Windows servicing) is idle.

## Next

- [x] 1. The owner merges the PR of branch `s17-after-merge` (SHAs rewritten from main, the
   archive, roadmap S-17 → done, this file) with **Rebase and merge**. — 2026-12-08, PR #118.
- [x] 2. After 1: Claude fixes `archive_commit` in the archived `change.md` (the rebase gives the
   archive commit a new SHA), as for S-16 in PR #113. — 2026-12-08, aa9af1e → 3c864e4.
- [x] 3. The owner decides whether to release Nextcloud now (`v0.7.0`: Claude opens
   `chore(release): cast-tv 0.7.0`, the owner merges it, then the tag on main), or later.
   — 2026-12-08, PR #120, tag v0.7.0 on 2234aa3, release run 48170361774 green.
- [x] 3a. The first start of the published files: download each from the GitHub release v0.7.0
   and start it once on its system (`--version` prints `0.7.0`; a new cache folder
   `0.7.0-gh48170361774.1`; on Windows the firewall asks once). Windows and Fedora. Windows
   done 2026-12-09: SHA-256 matches, `--version` 0.7.0, cache `0.7.0-gh48170361774.1`, TV ready,
   a photo cast to the TV (owner: "zadziałało"). Fedora done 2026-12-11: `cast-tv-linux-x64`
   155,818,200 B, SHA-256 `db1eacc8…` matches the release, `--version` 0.7.0, cache
   `0.7.0-gh48170361774.1`, TV ready, a HEIC photo from OneDrive cast to the TV
   (`HEIC → JPEG · on screen`; owner: "tak").
- [ ] 4. The owner picks the next roadmap item: S-19 (film thumbnails made by cast-tv, Nextcloud
   first) or S-14 (Google TV / Chromecast), both proposed.

## How to resume with Claude

Write "co dalej" in the cast-tv checkout (on Windows: `C:\Source\cast-tv`) after
`git fetch; git switch main; git pull`.
