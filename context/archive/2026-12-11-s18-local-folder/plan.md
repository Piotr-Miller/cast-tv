# Films and photos from folders on disk — Implementation Plan

## Overview

A **Folders** tab: the owner adds folders on this computer, by the system folder dialog in the
cast-tv window or by a typed path, then browses them, including subfolders, and casts their films and
photos to the TV. The tab and every route behind it work only for this computer (the window or
a browser on localhost); a phone, a tablet or a Tailscale peer gets neither the tab nor the
data. The owner asked on 2026-12-11 ("oprócz Nextcloud chcę mieć możliwość wskazać folder na
dysku - czyli kolejne źródło filmów"), within the limits they set on 2026-11-24.

## Current State Analysis

From `research.md` (2026-12-11, `8f30a91`):

- **Contract fits.** A `Source` has `status`, `connect`, `disconnect`, `list`, `resolve` and
  `thumb` (`castlib/sources/base.py:60-68`). Sources are registered in `App.__init__`
  (`castlib/app.py:188-189`). Nextcloud's snapshot and paging are the pattern
  (`castlib/sources/nextcloud.py:466-534`).
- **Serving from disk exists.** `_serve_file` serves a file with Range support
  (`castlib/server.py:281-336`). `photos.prepare` reads `item.path` and converts HEIC to JPEG
  (`castlib/photos.py:204-211`, `374-402`).
- **The name `local` is barred**: `/api/sources/local/*` returns 404 (`castlib/api.py:224-227`),
  and `App.resolve` routes `local` to the CLI tokens (`castlib/app.py:647-650`). Both stay.
- **Loopback gate exists but is narrow.** `from_loopback()` checks the client address, not
  `Host` (`castlib/server.py:154-163`). `HOST_ONLY` covers only window, quit, shortcut and ready
  (`castlib/api.py:32`). Every source route is open to the LAN, and so are `/api/cast` and
  `/api/show` (`castlib/api.py:148-170`, `223-271`). `/api/status` carries every source's
  `status()` to every client (`castlib/app.py:678-683`).
- **What a phone sees of a cast.** `item_summary` sends `source_id` and the title to every UI
  client (`castlib/supervisor.py:84-90`).
- **The window has no bridge.** pywebview 6.2.1 (`pyproject.toml:24`) creates the window
  without `js_api` (`castlib/window.py:241`). `Window.create_file_dialog(dialog_type=FOLDER_DIALOG,
  directory='', …) -> Sequence[str] | None` exists (checked in `.venv` 2026-12-11).
  `window.exists()` and `_current` give the open window (`castlib/window.py:142`, `276-279`).
- **The documents forbid the feature.** `prd.md` FR-013 (`:139`) and the Non-Goal (`:189`),
  `roadmap.md` Parked (`:287`) and `README.md` Limitations (`:393-394`) all still say so. The
  owner's decision of 2026-11-24 (`roadmap.md:248-250`) overrides them; Phase 3 rewrites them.

Guarantees the plan relies on, with their origin:

- "Never from the phone" means the client address is not loopback. Origin `user` (2026-11-24),
  mapped to `from_loopback()`, whose origin is `code`. A forwarder on this machine (`tailscale
  serve`, `ssh -L`) that also rewrites `Host` to `localhost` would pass. That is accepted and
  documented, not defended (see What We're NOT Doing).
- File ids are opaque. Origin `product`: cloud-source-ui F4
  (`context/archive/2026-09-07-cloud-source-ui/plan.md:1261-1268`).
- **Which path data goes where (plan review F6, owner 2026-12-11).** A loopback client (the
  window, a browser on this computer) may receive the absolute paths of added roots (in the
  status, so the owner sees which folder is which) and folder ids made of a root id and a
  relative path. A non-loopback client receives no path, no folder id and no file id from
  Folders: its sources, errors, casts and shows are redacted (Phase 1, item 2).
- **Shared diagnostics carry paths today.** `photos._fetch` puts `item.path` into
  `photo_unreadable` (`castlib/photos.py:204-211`). `check_codecs` puts it into the DTS hint's
  ffmpeg command (`castlib/diagnostics.py:46-59`, pushed at `castlib/supervisor.py:271-276`).
  Both reach `/api/errors`, which is open to the LAN (`castlib/api.py:192-196`).
  `Cast.as_dict` and `Show.as_dict` carry `item_summary` (id, name) for the current and next
  items (`castlib/supervisor.py:419-427`, `608-615`).

### Carried from predecessor

none — no Predecessor line

## Definitions

| Term | Decided meaning | Origin | On degenerate data | Verified by |
| ---- | --------------- | ------ | ------------------ | ----------- |
| Added folder (root) | A directory the owner added by the dialog or a typed path, stored by its real path (symlinks resolved) in `folders.json` | user (2026-11-24, 2026-12-11) | The same folder added twice (or by a symlink to it) is refused with `already_added`. Nested roots (`Videos` and `Videos/2024`) are both allowed. A file, a missing path or a relative path is refused | `test_add_twice_refused`, `test_add_refuses_file_and_missing`, `test_nested_roots_allowed` |
| Shown in the tab | Every film and photo the casting code accepts, by extension (`media.kind_of_extension`, `PHOTO_MIMES`); folders as tiles | user (2026-12-11: films and photos) | Dotfiles, Windows hidden files and unknown extensions are hidden. An empty folder shows "Nothing castable here." | `test_list_hides_dotfiles_and_unknown`, `test_empty_folder` |
| Subfolders | The whole tree under a root, browsed one level at a time with breadcrumbs | user (2026-12-11: whole tree) | A symlinked folder or file whose real path leaves the root is hidden from the listing and refused by `resolve` | `test_symlink_out_of_root_hidden_and_refused` |
| Inside a root | `realpath(root/rel)` equals the root or lies under it (`commonpath`, `normcase` on Windows) | product (cloud-source-ui: no traversal) | `..`, an absolute path, a NUL or control character, or a root id that is not stored: refused with `bad_path` / `not_found` | `test_traversal_refused` |
| This computer | A request whose client address is `127.0.0.1` or `::1` (`from_loopback`) | user → code | The LAN address of this same machine counts as a phone, and so does a Tailscale peer | `test_folders_refused_from_lan_address`, Manual 2.6 |
| Never from the phone | A non-loopback client gets 403 `forbidden_host_only` on every Folders route, on `/api/cast` and `/api/show` naming `folders`, and sees `{"state": "host_only"}` instead of the Folders status | user (2026-11-24) | A phone that learned an id still cannot cast it | `test_folders_cast_refused_from_lan`, `test_status_redacted_for_lan` |
| What the phone sees of a Folders cast | For every Folders item (a cast, a show's current, next and every queued item): only `source`, `name` and `kind`, with `id: null`; no size, type, dimensions or progress. A cast keeps its playback state. An error from Folders reads "A Folders cast failed; the details are in cast-tv on this computer." with no hint | user (2026-12-11, plan review F1/F2; 2026-12-12, impl review F4: names and kinds of the whole queue) | An unreadable photo, a DTS warning, a mixed show (Folders + OneDrive: only the Folders entries are redacted, including one beyond next), and the answers of `/api/stop` and the show controls all follow the same rule. The phone cannot restart a show that holds a Folders item | `test_lan_errors_redacted_unreadable_photo`, `test_lan_errors_redacted_dts_hint`, `test_lan_show_redacted_mixed`, `test_lan_control_answers_redacted`, `test_cast_summary_has_no_path_on_lan` |
| File identity | A file's token is an HMAC (a per-run random key) of the `normcase` of its real path: the same file has the same token for the whole run, whatever root or listing it came from | user (2026-12-11, plan review F4) | Selection survives Refresh and snapshot eviction. The same file reached through two overlapping roots is one selection. After its root is removed, the token answers `not_found`. After a restart, tokens are new, which is fine because the selection lives in memory only | `test_token_stable_across_refresh`, `test_overlapping_roots_same_token`, `test_removed_root_token_not_found` |
| Film thumbnail | The placeholder (as today for CLI files); photos get a 512 px JPEG made by Pillow | user (2026-12-11: placeholder now, S-19 later) | A photo that fails to decode, or is larger than the photo limit, keeps the placeholder | `test_photo_thumb`, `test_bad_photo_thumb_is_404` |
| Folder gone | A stored root that is not a directory any more (a drive unplugged, the folder renamed) | plan (routine) | It stays in the list with "not found", is never removed silently, and can be removed by the owner | `test_missing_root_listed_not_found` |
| Disconnect | Forgets every added folder (FR-015: Disconnect on every tab); one folder at a time goes with its Remove control | plan (routine) | Disconnect with no folders is a no-op | `test_disconnect_forgets_all`, `test_remove_one` |

## Desired End State

- The window has a fifth tab, **Folders**. With no folder added, its gate shows a **Choose
  folder…** button (in the window) and a path field with **Add** (in the window and in a browser
  on this computer).
- Choosing or typing a folder adds it; it appears as a folder tile at the tab's top level with a
  **Remove** control. **Choose folder…** and the path field stay above the folder tiles, so a
  second folder is added the same way. Opening it lists subfolders and castable films and photos, 200 per page,
  with breadcrumbs. Photos have thumbnails; films have the placeholder.
- A film plays from disk with seeking (no download); a HEIC photo shows as JPEG; a slideshow
  works over a folder's photos.
- On a phone, the Folders tab does not exist. A request from the LAN to any Folders route gets
  403, and its status reads `host_only`. A Folders cast shows on the phone by name only, and its
  errors in a generic form.
- The added folders survive a restart (`folders.json` in the config folder). Disconnect forgets
  them all.
- `prd.md`, `roadmap.md` (S-18), `README.md` and `test-plan.md` describe this behaviour.

### Key Discoveries

- `castlib/api.py:117-136`: the `HOST_ONLY` pattern (`_check_host_only` answers 403). Extend it
  per source, not per path.
- `castlib/api.py:148-170`: cast and show resolve before any check, so the gate must look at the
  source name before `app.resolve`.
- `castlib/api.py:287-327`: `_thumb` only fetches URLs. Folders needs a bytes branch, not a
  `file://` upstream: `BEARER_SAFE` would fetch one, but that route is unvetted
  (`castlib/net.py:51`).
- `castlib/ui/app.js:83`, `671-723`: `status.host` already drives what only this computer sees.

## What We're NOT Doing

- Film thumbnails, ffprobe facts (resolution, duration) and the "too heavy" warning for local
  films: S-19.
- Folders on the phone in any form, including read-only. That is the owner's rule.
- Defending against a forwarder on this machine that rewrites `Host` to `localhost`. It would
  pass both checks. Documented in README Exposure; the owner runs no such forwarder.
- Watching folders for changes: a listing is fresh on page 0 and on Refresh.
- OneDrive "files on demand" placeholders and network shares: not tested. A cast reads the file
  as any program would.
- Changing the CLI `local` source or its 404. Its test (`tests/test_api.py:243`) stays.
- Gating the other sources' routes for the LAN. That is out of scope; only Folders is host-only.

## Implementation Approach

The new source `folders` (`castlib/sources/folders.py`) declares `host_only = True`. The server
enforces it in one place per entry point:

- the `/api/sources/<name>/*` dispatcher;
- `/api/cast` and `/api/show`, by the source names in the body, before resolving;
- `/api/status`, by redacting the source's status for a non-loopback client.

The UI shows the tab only when `status.host`. Roots are stored by real path under a short
stable id. Folder ids in listings are `<root id>/<relative path>`. File ids are run-stable HMAC
tokens of the file's real path, kept in a map from token to real path. `resolve` re-checks that
the real path is still inside a stored root. Every listing re-joins the path and checks that its
real path is still inside the root.

For non-loopback clients, one function, `redact_for_lan(payload)`, rewrites every response
that can carry Folders data: status, cast, show, stop, the show controls and errors. It nulls
the ids of Folders items and replaces the message and hint of Folders errors. Each route's
answer passes through it when `from_loopback()` is false.

The window gets a folder dialog through a new `window.choose_folder()`. The source calls it from
a loopback-only POST step `choose`, which returns the added root, or nothing when the dialog was
cancelled or no window exists.

## Critical Implementation Details

- **Gate before resolve.** `/api/cast` and `/api/show` must refuse a `folders` entry from a
  non-loopback client before `app.resolve` runs. Otherwise the error that comes back (not found
  vs. found) tells a phone whether an id exists.
- **The dialog blocks its caller.** `create_file_dialog` blocks until the dialog closes. It runs
  on the request's own thread (`Server` is a `ThreadingTCPServer`, `castlib/server.py:348`), so
  the status poll keeps answering. A second `choose` while one dialog is open answers
  `dialog_open` instead of opening another.

## Phase 1: The Folders source and the host-only gate

### Overview

The engine and its server gate, proven by tests against a temporary directory tree. No UI yet.

### Changes Required

#### 1. The source

**File**: `castlib/sources/folders.py`

**Intent**: A browsable source over the added roots, with every path check in one function.

**Contract**:

- `FoldersSource` with `name = "folders"` and `host_only = True`.
- `status()`:
  - `{state: "connected", detail: {roots: [{id, name, path, missing}]}}` with at least one root;
  - `{state: "disconnected"}` without.
- `connect({"path": str})` adds a root and returns its status. Errors: `bad_path`,
  `not_a_folder`, `already_added`.
- `remove({"root": id})`, a new POST step, forgets one root. Its files' tokens stop resolving.
- (The `choose` step comes in Phase 2, together with the window helper it calls; plan review F5.)
- `disconnect()` forgets all roots.
- `list(path, page)`:
  - With `path` `None` or `""`, it lists the roots as `Folder`s.
  - Otherwise `path` is `<root id>/<rel>`, listed with one `os.scandir`: folders first, then
    files, each sorted by `casefold`, 200 per page with a numeric offset, crumbs from the root
    name down.
  - Snapshots are kept in an LRU, as in Nextcloud.
- File ids are `hmac_sha256(run_key, normcase(realpath))`, the first 24 hex digits, kept in
  a token → real path map for the run.
- `resolve(token)` returns a `MediaItem` with `path=<real path>`, `version="mtime:size"`,
  `size` and `download=False`. An unknown token, or a file no longer under a stored root,
  gives `NotMedia("not_found")`.
- `thumb_bytes(token)` returns `(jpeg bytes, "image/jpeg")` for a photo, at most 512 px, made
  with Pillow + pillow_heif and EXIF-transposed. A film or a failure returns `None`.
- `folders.json` lives in `config_dir()` and is written with `write_json`:
  `{"version": 1, "roots": [{"id", "path", "name"}]}`. The `id` is the first 12 hex digits of
  the SHA-256 of `normcase(realpath)`.

#### 2. Registration and the gate

**Files**: `castlib/app.py`, `castlib/api.py`, `castlib/server.py`

**Intent**: Register the source, and refuse it to every non-loopback client in each entry point.

**Contract**:

- `App.sources["folders"] = FoldersSource()`.
- `SOURCE_EXTRAS` gains `remove`, and the `_SOURCE` regex accepts it.
- `_source_route` calls `handler._check_host_only()` when `getattr(src, "host_only", False)`.
- `/api/cast` and `/api/show` raise 403 `forbidden_host_only` when any named source is host-only
  and the caller is not loopback, before `app.resolve`.
- `/api/status` for a non-loopback client replaces each host-only source's status with
  `{"state": "host_only"}`.
- `redact_for_lan(payload)` in `castlib/api.py` (plan review F1/F2) runs on every answer to a
  non-loopback client from `/api/status`, `/api/cast`, `/api/show`, `/api/show/<control>`,
  `/api/stop` and `/api/errors`. It works on items and errors whose `source` is host-only:
  - every `item_summary` (`cast`, `show.current`, `show.next`) gets `id: null`;
  - `cast.id` becomes null;
  - every error, in `/api/errors` and in `cast.error`, gets the message "A Folders cast failed;
    the details are in cast-tv on this computer." and `hint: null`.
- Entries from other sources pass unchanged.
- `_thumb` serves `src.thumb_bytes(id)` when the source has it, with the same `nosniff` and
  cache headers.

#### 3. Tests

**File**: `tests/test_folders.py`

**Intent**: Prove the Definitions table on a temporary tree.

**Contract**: The tree holds nested folders, a dotfile, an unknown extension, a symlink out of
the root (skipped where symlinks are unavailable on Windows), a HEIC and a JPEG fixture, an
MP4, and an unreadable photo (chmod 000 on POSIX; elsewhere `photos._fetch` is monkeypatched to
raise). The DTS case injects a fake `check_codecs` result. API tests reach the server twice: through `127.0.0.1`, and through this machine's LAN
address taken from `discovery.local_addresses()` (skipped when there is none), which is not
loopback. Every test named in Definitions lives here.

### Success Criteria

#### Automated Verification:

- pyflakes is clean: `.venv/bin/python -m pyflakes castlib tests` — at planning: exit 0
- The full test suite passes, including the new `tests/test_folders.py`:
  `.venv/bin/python -m pytest` — at planning: exit 0 (763 passed, 6 skipped; the new tests
  land in this phase)

#### Manual Verification:

- From this laptop's LAN address (`curl http://<lan ip>:8895/api/sources/folders/list` with a
  matching `Host`), the agent gets 403 `forbidden_host_only`. `/api/status` shows
  `folders: {"state": "host_only"}`, and after a Folders cast neither `/api/status` nor
  `/api/errors` holds a path or a Folders id. Recorded in `research.md`.
  — surface: castlib/api.py, castlib/server.py

**Implementation Note**: Manual checks are acceptance. `/rune-implement` commits the phase once
automated verification passes, then asks about them.

---

## Phase 2: The Folders tab and the folder dialog

### Overview

The tab in the UI, and the system folder dialog in the window.

### Changes Required

#### 1. The window dialog

**File**: `castlib/window.py`

**Intent**: Open the system folder dialog over the cast-tv window when one exists.

**Contract**: The source gains the POST step `choose({})`, which opens the dialog and adds the
chosen folder. It returns `{added: root | None}`, or the error `no_window`. `SOURCE_EXTRAS` and
the `_SOURCE` regex gain `choose`, which stays host-only through the gate from Phase 1.
`tests/test_folders.py` gains `choose` tests with a fake helper: added, cancelled,
`no_window`, and 403 from the LAN address.

`choose_folder() -> str | None` calls
`_current.window.create_file_dialog(webview.FOLDER_DIALOG)` and returns the first path, or
`None` on cancel. With no window it raises `ConfigError("no_window")`. A second call while a
dialog is open raises `ConfigError("dialog_open")`. A fake window in `tests/test_window.py`
proves all three cases.

#### 2. The tab

**Files**: `castlib/ui/app.js`, `castlib/ui/index.html`, `castlib/ui/style.css`

**Intent**: A Folders tab that exists only on this computer, built like the Nextcloud tab.

**Contract**:

- `SOURCES` gains `{name: 'folders', label: 'Folders', hostOnly: true}`. A host-only tab is
  hidden while `!status.host`.
- `GATES.folders` holds the gate: the title "Add a folder", the **Choose folder…** button (shown
  only when `status.window`), and a path field with **Add**.
- At the top level, roots list as folder tiles. Each has a **Remove** control (confirm in place,
  no browser dialog), and a missing root reads "not found". **Choose folder…** and the path
  field with **Add** stay above the tiles once folders exist (plan review F3).
- Add and choose errors go to their own state, `folderNote`, which only the next attempt
  clears (lessons: "A message from a user action is not owned by the status poll").
- **Disconnect** is shown as "Remove all folders".
- The show's **Restart** control is hidden when a queued item has `id: null` (a Folders show seen
  from the phone, impl review F4); the window still restarts it.
- The list consumer takes folders and files from every page: a folder of more than 200
  subfolders continues on the next page (impl review F5).
- `tests/test_ui.py` covers:
  - the tab hidden for `host: false`;
  - Choose hidden without `status.window`;
  - the add error kept across polls;
  - Add and Choose present above the root tiles;
  - Remove calling `/remove`;
  - a selected Folders photo still selected after Refresh (same id);
  - Restart hidden for a show with a null id;
  - folder tiles appended from a second page.

### Success Criteria

#### Automated Verification:

- The UI script parses: `node --check castlib/ui/app.js` — at planning: exit 0
- pyflakes is clean: `.venv/bin/python -m pyflakes castlib tests` — at planning: exit 0
- The full test suite passes, including the UI tests in node:
  `.venv/bin/python -m pytest` — at planning: exit 0 (the new UI tests land in this phase)

#### Manual Verification:

- Fedora, in the cast-tv window started from this branch:
  1. On the **Folders** tab, click **Choose folder…**. The system dialog opens.
  2. Choose a folder with films. It appears as a tile.
  3. Open it and a subfolder; the breadcrumbs show the way back.
  4. Cast a film. The TV plays it; seek works.
  5. Cast a HEIC photo. The TV shows it.
- Fedora: with one folder already in the tab, type a second folder's path into the field above
  the tiles and click **Add**. A second tile appears. Then close and restart the window: both
  folders are still there. Click **Remove** on one: it goes. Click
  **Remove all folders**: the gate is back.
- Fedora, on the phone: the cast-tv page on the phone has no Folders tab. Start a slideshow of
  three photos from a folder in the window. The phone's now-playing bar shows the current and
  next photo names. The agent reads `/api/status` and `/api/errors` from the LAN address and
  finds no path and no Folders id.
- Windows 11, in the cast-tv window started from this branch: **Choose folder…** opens the
  Windows dialog. Choose a folder (for example `C:\Users\<you>\Videos`), open it, and cast one
  film. The TV plays it.

**Implementation Note**: Manual rows are acceptance. The Windows row waits for the next Windows
visit (dual boot).

---

## Phase 3: Documents

### Overview

Bring the foundation documents and the README in line with the owner's decisions.

### Changes Required

#### 1. Product and roadmap

**Files**: `context/foundation/prd.md`, `context/foundation/roadmap.md`, `context/foundation/test-plan.md`

**Intent**: Record the feature and lift the old ban precisely.

**Contract**:

- `prd.md`:
  - FR-013 keeps the CLI wording for single files.
  - New FR-016 for the Folders tab: only added folders, only this computer, films and photos,
    the whole tree.
  - The Non-Goal at `:189` becomes "No browsing local folders from a phone or another device".
  - Access Control names the loopback exception.
- `roadmap.md`:
  - an S-18 row in At a glance, and an `### S-18` block with Change ID `s18-local-folder`,
    status `in-progress`;
  - S-18 added to the Sources stream;
  - Parked loses "browsing local folders from the UI (exposure)".
- `test-plan.md`: a new risk row, "a LAN client reaches a host-only source / a path outside an
  added folder", pointing at `tests/test_folders.py`.

#### 2. README

**File**: `README.md`

**Intent**: Tell users what the tab does and its limits.

**Contract**:

- "Four tabs" becomes "Five tabs".
- A new `### Folders` section under Sources: Choose or typed path, this computer only,
  `folders.json`, film placeholders until S-19.
- Exposure: Folders is refused to anything but this computer. A forwarder on this machine
  (`tailscale serve`, `ssh -L`) makes a remote client look local.
- Limitations: the "Local folders" paragraph is replaced.

### Success Criteria

#### Automated Verification:

- The full test suite still passes: `.venv/bin/python -m pytest` — at planning: exit 0

#### Manual Verification:

- The owner reads the README Folders section and FR-016 on GitHub (PR → Files changed) and
  confirms they match what the window does. — surface: README.md, context/foundation/prd.md

---

## Testing Strategy

### Unit Tests

- Path containment: `..`, absolute paths, NUL, a symlink out of the root, an unknown root id,
  case on Windows via `normcase`.
- Listing: sorting, paging at 200, dotfiles, unknown extensions, an empty folder, a missing root.
- Roots: add twice, nested, file instead of a folder, persistence across a new `FoldersSource`,
  Disconnect, Remove.
- Photo thumbnails for JPEG and HEIC; a bad file returns `None`.

### Integration Tests

- A real `Server` on an ephemeral port, reached through `127.0.0.1` and through the LAN address:
  list, thumb, connect, choose, remove, disconnect, cast and show for `folders`, and the
  `/api/status` redaction.
- Cast through a fake TV, as `tests/test_supervisor.py` does: the item is served from disk with
  Range, and `item_summary` carries the token, not the path.

### Manual Testing Steps

The steps are in the Manual rows above: Fedora window, phone, Windows window, docs read.

## Performance Considerations

One `scandir` per folder open. A folder of 5,000 files lists in milliseconds, and the page size
caps the payload. Thumbnails are made on request, one photo at a time, and are cached in memory
(an LRU of 200).

## Migration Notes

None. `folders.json` is new, and a missing file means no folders.

## References

- Research: `context/changes/s18-local-folder/research.md`
- Pattern: `castlib/sources/nextcloud.py:466-602`; gate: `castlib/api.py:117-136`
- Owner's decision: `context/foundation/roadmap.md:248-250`

## Progress

> Convention: `- [ ]` pending, `- [x]` done, `- [-]` not applicable (` — n/a: <reason>` required). Append ` — <commit sha>` when a step lands. A Manual row takes ` — accepted at <full sha>` when a human confirms it. Do not rename step titles. See `references/progress-format.md`.

### Phase 1: The Folders source and the host-only gate

#### Automated

- [x] 1.1 pyflakes is clean — cfa9cf5
- [x] 1.2 The full test suite passes, including tests/test_folders.py — cfa9cf5

#### Manual

- [x] 1.3 From this laptop's LAN address the Folders routes answer 403, the status reads host_only, and no path or Folders id leaks — accepted at 84f3d9cc1af22adef8411b8777912eef14ff645e

### Phase 2: The Folders tab and the folder dialog

#### Automated

- [x] 2.1 The UI script parses — 84f3d9c
- [x] 2.2 pyflakes is clean — 84f3d9c
- [x] 2.3 The full test suite passes, including the UI tests — 84f3d9c

#### Manual

- [x] 2.4 Fedora: Choose folder, subfolders, cast a film with seek and a HEIC photo — accepted at b5d5540c6e975d0b03cb78ac322a2f4bd147be58
- [x] 2.5 Fedora: second folder by typed path, restart keeps folders, Remove and Remove all folders — accepted at b5d5540c6e975d0b03cb78ac322a2f4bd147be58
- [x] 2.6 Fedora: the phone has no Folders tab and sees only names of a Folders slideshow — accepted at b5d5540c6e975d0b03cb78ac322a2f4bd147be58
- [x] 2.7 Windows 11: Choose folder opens the Windows dialog and a film plays — accepted at 89ef4da3c71c433874b6d436d4a9ab4c436ad1f1

### Phase 3: Documents

#### Automated

- [x] 3.1 The full test suite still passes — bfcbabd

#### Manual

- [x] 3.2 The owner reads the README Folders section and FR-016 — accepted at 0aeea038e62e1ed021cfde7b24a361d766cc4a56
