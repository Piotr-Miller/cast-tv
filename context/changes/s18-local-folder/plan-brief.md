# Films and photos from folders on disk — Plan Brief

> Full plan: `context/changes/s18-local-folder/plan.md`
> Research: `context/changes/s18-local-folder/research.md`

## What & Why

A **Folders** tab: the owner adds folders on this computer, then browses them and casts their
films and photos to the TV. The owner asked for it on 2026-12-11 ("oprócz Nextcloud chcę mieć
możliwość wskazać folder na dysku - czyli kolejne źródło filmów"). On 2026-11-24 they set its
limits: only folders they add, only from this computer, never from the phone.

## Starting Point

Today local files reach the TV only from the command line. The UI cannot browse the disk:
`/api/sources/local/*` answers 404, and PRD, roadmap and README all forbid folder browsing.
The server can already serve a file from disk with seeking, convert HEIC, and tell a loopback
client from the LAN (`from_loopback()`). That check guards only four routes today.

## Desired End State

The window has a fifth tab. Add a folder with **Choose folder…** (the system dialog) or a typed
path, open it and its subfolders, and cast a film (from disk, with seeking) or a photo. Folders
survive a restart. On a phone the tab does not exist, and every Folders request from the LAN is
refused with 403.

## Key Decisions Made

| Decision | Choice | Why | Source |
| -------- | ------ | --- | ------ |
| Who may browse | This computer only (loopback client address); a phone, the LAN address and Tailscale peers are refused | The owner's rule; the disk must not reach the LAN | Research (owner 2026-11-24) |
| What is shown | Films and photos | Photos come almost free (HEIC→JPEG exists) | Plan (owner) |
| How a folder is added | System dialog in the window + a typed path | Easy in the window; still works in a browser on this computer | Plan (owner) |
| Subfolders | The whole tree, with breadcrumbs | Add "Videos" once, reach every trip | Plan (owner) |
| Film thumbnails | Placeholder; photos get Pillow thumbnails | One ffmpeg design for Nextcloud and folders in S-19 | Plan (owner) |
| Source name | `folders`; the CLI's `local` and its 404 stay | Keeps CLI files unbrowsable as before | Research |
| Ids | Folder ids are `<root id>/<relative path>` (only this computer sees them); file ids are HMAC tokens of the real path, stable for the run | Selection survives Refresh; the same file under two roots is one selection | Plan review F4 (owner) |
| Gate placement | Source routes, `/api/cast` and `/api/show` (checked before resolve), `/api/status` redaction | Hiding the tab alone would leave casting by id open | Research |
| What the phone sees | Names and kinds of a Folders cast or show only (ids null); Folders errors in a generic form without the path | Paths reach shared diagnostics (unreadable photo, DTS hint) | Plan review F1/F2 (owner) |
| Symlinks out of a folder | Hidden and refused | No path may escape an added folder | Plan (assumed) |
| Hidden and unknown files | Hidden | As the Nextcloud tab does | Plan (assumed) |
| A folder that disappeared | Listed as "not found", never dropped silently | An unplugged drive comes back | Plan (assumed) |
| Disconnect | Forgets all folders; Remove forgets one | FR-015: Disconnect on every tab | Plan (assumed) |

## Scope

**In scope:**
- the `folders` source;
- the host-only gate;
- the folder dialog;
- the UI tab;
- tests;
- PRD FR-016, roadmap S-18, README and the test-plan risk.

**Out of scope:**
- film thumbnails and ffprobe facts (S-19);
- any Folders view on a phone;
- defending against a forwarder on this machine that rewrites `Host` to `localhost`;
- watching folders for changes;
- OneDrive placeholders and network shares;
- gating other sources.

## Architecture / Approach

`FoldersSource` declares `host_only`. The server checks it in the source dispatcher, in cast
and show (before resolving), and when building the status. Roots live in `folders.json` by real
path. Every lookup re-joins a relative path and checks that its real path is still under the
root. The dialog is pywebview's `create_file_dialog(FOLDER_DIALOG)`, reached through a
loopback-only `choose` step.

## Phases at a Glance

| Phase | What it delivers | Key risk |
| ----- | ---------------- | -------- |
| 1. Source and gate | Engine, persistence, thumbnails, 403 for the LAN, tests | A missed entry point lets a phone in |
| 2. Tab and dialog | UI tab, Choose folder…, Remove; Fedora, phone and Windows rows | The dialog on WebView2 (Windows) |
| 3. Documents | FR-016, S-18, README, test-plan risk | Wording that contradicts the code |

**Prerequisites:** none; branch `s18-local-folder` from `main` `8f30a91`.
**Estimated effort:** ~2-3 sessions; the Windows row waits for a Windows visit.

## Open Risks & Assumptions

- A forwarder on this machine that rewrites `Host` would look local. This is documented, not
  defended.
- The pywebview folder dialog is untested here on WebView2; row 2.7 proves it.

## Success Criteria (Summary)

- In the window, a chosen folder lists its films and photos; a film plays with seeking and a
  HEIC photo shows.
- A phone sees no Folders tab, and every Folders request from the LAN gets 403.
- The documents describe exactly that.
