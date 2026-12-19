---
date: 2026-12-11T21:51:46+01:00
researcher: Claude (Opus 5.5)
git_commit: 8f30a91f7de3a2713c11fc7a4b9ef31fe61aa1e4
branch: s18-local-folder
repository: cast-tv
topic: "A local-folder source: folders on disk the owner adds, browsed and cast from the window or localhost only"
tags: [research, codebase, sources, local, server, api, ui, window, exposure]
status: complete
last_updated: 2026-12-11
last_updated_by: Claude (Opus 5.5)
---

# Research: a local-folder source

**Date**: 2026-12-11T21:51:46+01:00
**Researcher**: Claude (Opus 5.5)
**Git Commit**: 8f30a91
**Branch**: s18-local-folder
**Repository**: cast-tv

## Research Question

How would a tab that lists folders on disk the owner adds, and casts their films (and photos),
fit into cast-tv, given the owner's rules of 2026-11-24: only folders the owner adds, browsable
only from the window or localhost, never from the phone? What exists, what blocks it, and which
documents change.

## Summary

- **The source contract fits.** A folder tab is one more `Source`. It has `status`, `connect`,
  `disconnect`, `list` (a path and a page, giving a `Listing` of folders, items and crumbs),
  `resolve` and `thumb`. It is registered by name in `App.__init__`. Nextcloud is the closest
  model: folder ids are paths, file ids are opaque, and listings are cached snapshots.
- **Serving needs nothing new.** A `MediaItem` with `path=` set is served from disk by
  `_serve_file`, with Range support. Photos go through `photos.prepare`, which already converts
  HEIC to JPEG. Films need no download step.
- **The name `local` is taken and barred.** `/api/sources/local/*` is a hard 404, and
  `App.resolve` routes `local` to the CLI token source. The new source needs another name, such
  as `folders`.
- **"Never from the phone" needs gates that do not exist yet.**
  - The server already has a client-address check, `from_loopback()`. Today it guards only the
    window, Quit, menu-entry and Ready routes.
  - Every source route is open to the LAN, and so are `/api/cast` and `/api/show`. That includes
    list, thumb, connect and disconnect.
  - So the new source's routes must be loopback-only. It must also be refused in `/api/cast` and
    `/api/show` for a non-loopback caller, or a phone could cast a file it names.
  - Its entries must also stay out of what `/api/status` shows a phone.
- **The UI can already tell host from phone.** `status.host` is true for a loopback client. The
  window and a browser on the computer both count as host, which matches "window or localhost".
- **There is no folder picker.**
  - The pywebview window has no JS-to-Python bridge.
  - A native dialog would be new code, through pywebview's `create_file_dialog(FOLDER_DIALOG)`,
    called from a loopback-only POST.
  - The alternative is a typed or pasted path in a field, which also works in a browser on
    localhost.
- **No thumbnails for local files yet.**
  - Photo thumbnails can reuse Pillow and pillow_heif.
  - Film thumbnails would need an ffmpeg frame grab. Today ffmpeg is never called; ffprobe is
    optional and used only in diagnostics. That overlaps S-19.
  - `api._thumb` only fetches URLs, so a source that has bytes or a path needs a new branch.
- **The documents still forbid the feature.**
  - `prd.md` has FR-013 ("command line only") and the Non-Goal "No browsing local folders from
    the UI".
  - `roadmap.md` lists the feature under Parked.
  - The README's Limitations section says the same.
  - The 2026-11-24 decision is the owner's override; this change must rewrite those lines.

## Detailed Findings

### The source contract and registration

- `Source` Protocol: `status`, `connect(params)`, `disconnect`, `list(path, page)`,
  `resolve(source_id, quality)`, `thumb(source_id)` (`castlib/sources/base.py:60-68`). Optional
  `close()` at shutdown (`castlib/app.py:450`); optional `pick`/`link` POST steps
  (`castlib/api.py:31`, `260-269`).
- `Entry` (one tile: `source, id, name, kind, date, width, height, duration, size, thumb, warn,
  variants, mime`), `Folder(id, name, count)`, `Listing(items, folders, next, crumbs)`
  (`castlib/sources/base.py:16-57`).
- Sources are hard-coded in `App.__init__` (`castlib/app.py:188-189`). `self.local =
  LocalSource()` is kept separately (`castlib/app.py:187`). `App.source(name)` raises
  `unknown_source` → 404 (`castlib/app.py:641-645`). `App.resolve` special-cases `"local"`
  (`castlib/app.py:647-650`). `/api/status` carries every source's `status()`
  (`castlib/app.py:678-683`).
- `MediaItem` carries `path` for a local file, `version` (an etag or `mtime:size`, see
  `castlib/photos.py:193-201`), `size`, `width`, `height`, `duration` and `download`
  (`castlib/items.py:21-46`). The registry gives each item an opaque id,
  `secrets.token_urlsafe(12)` (`castlib/items.py:71-83`).

### Local files today (CLI only)

- `item_for_path` makes the path absolute and requires `isfile`. It takes the kind from the
  extension and refuses photos outside `PHOTO_MIMES`. It sets no `version`, `width` or
  `height` (`castlib/sources/local.py:22-36`).
- `LocalSource` swaps the path for a random token (`local.py:46-57`) and lists CLI files as
  `session` in `/api/status` (`local.py:59-64`, `castlib/app.py:690`). `list()` raises
  `not_listable` (`local.py:76-78`). `thumb()` returns None (`local.py:94-95`). The docstring
  states the exposure rule (`local.py:3-9`).
- `/api/sources/local/*` → 404 (`castlib/api.py:224-227`). `/api/cast` with `source: "local"`
  accepts only a remembered token, never a path (`tests/test_api.py:228-269`). The test at
  `tests/test_api.py:243` asserts that `/api/sources/local/list` is refused.
- Path handling is `abspath` + `isfile` only: no root confinement, no symlink or `..` checks.
  Only CLI paths ever reach it. The only path sanitiser in the code is `nextcloud.check_path`
  (`castlib/sources/nextcloud.py:56-64`).

### Serving a file to the TV

- `/m/<media_token>/<item_id>`: an exact registry lookup with no path in the URL
  (`castlib/server.py:187-197`, `384-385`). The media token is made once per process
  (`server.py:363`).
- `_media` serves a photo's prepared file, relays an item without `path`, and otherwise calls
  `_serve_file` (`castlib/server.py:256-279`). `_serve_file` handles Range (`bytes=a-b`, `a-`,
  `-N`; 416 when unsatisfiable), sends the DLNA headers and streams in 256 KB chunks
  (`server.py:281-336`, `47-71`; `castlib/media.py:83-90`).
- MIME comes from the extension only (`castlib/media.py:18-26`, `50-61`). `.heic`/`.heif`
  are allowed and `.gif` is refused (`media.py:32`).
- Photos: `photos.prepare` reads `item.path` directly, up to 200 MB. It passes JPEG/PNG through
  unchanged and re-encodes everything else (HEIC included) as JPEG 92 ≤ 4096 px, into a
  per-process temp dir with an LRU keyed by `(source, source_id, version)`
  (`castlib/photos.py:204-211`, `278-316`, `374-402`; called at
  `castlib/supervisor.py:262-264`).
- Films with a `path`: `check_codecs` (ffprobe) warns about DTS/TrueHD audio when ffprobe is
  present (`castlib/supervisor.py:271-276`). `download=False`, so nothing is copied first.

### The folder-tab pattern (Nextcloud, OneDrive)

- Nextcloud:
  - A folder id is the path relative to the root, validated by `check_path`. A file id is the
    numeric `oc:fileid`, so tiles never carry paths (`castlib/sources/nextcloud.py:45`,
    `56-64`).
  - `_snapshot` takes one Depth-1 listing, splits folders from files and hides unknown kinds.
    It sorts both by `casefold` and stores `(folders, files, {id: rec})` in an LRU
    (`nextcloud.py:466-504`).
  - `list` pages by a numeric offset, 200 per page; page 0 takes a fresh snapshot and folders
    come only on the first page. `_crumbs` builds the breadcrumbs (`nextcloud.py:506-534`).
  - `resolve` checks the id, finds the record and sets `version` and `download`
    (`nextcloud.py:576-602`).
- OneDrive:
  - Graph ids and `@odata.nextLink` paging (`castlib/sources/onedrive.py:448-494`).
  - `entry_for` fills width, height and duration and warns above 60 Mbit/s
    (`onedrive.py:47`, `174-197`).
- Thumbnails: `api._thumb` fetches `Upstream.url` with urllib (`BEARER_SAFE`). It reads at most
  8 MB, checks that the bytes are a raster image, and answers with `nosniff` and a one-hour
  private cache (`castlib/api.py:274-327`).
  - `BEARER_SAFE` keeps urllib's default `file://` handler (`castlib/net.py:51`). A `file://`
    upstream would therefore be fetched, but that route is accidental and unvetted; a local
    source should get its own branch that returns bytes.

### Who is asking: host versus phone

- The server listens on `0.0.0.0` (`castlib/app.py:231`).
- Every `/api` and `/ui` request passes `_check_origin` (`castlib/server.py:132-152`,
  `198-212`):
  - `Host` must be one of this machine's names or addresses (`castlib/discovery.py:305-325`).
  - `Origin`, when present, must equal `http://<Host>`.
  - `Sec-Fetch-Site: cross-site` is refused.

  This defends against CSRF and DNS rebinding.
- `from_loopback()` compares the client address with `127.0.0.1`/`::1` and deliberately ignores
  `Host`; this machine's own LAN address does not count (`castlib/server.py:154-163`).
  `HOST_ONLY = ("/api/window", "/api/quit", "/api/shortcut", "/api/ready")`
  (`castlib/api.py:32`, enforced at `api.py:117-136`, 403 `forbidden_host_only` at
  `server.py:165-171`; tests at `tests/test_api.py:56-133`).
- Not gated, so any LAN client can call them:
  - every `/api/sources/<name>/*` route, including GoPro connect, which starts a browser on the
    computer (`castlib/sources/gopro.py:663-675`), and Disconnect;
  - `/api/cast`, `/api/show`, `/api/settings`, `/api/errors` and `/api/tv/*`.
- `/api/status` sets `host = from_loopback()` (`castlib/api.py:108-116`). The UI's only signal
  is `status.host` (`castlib/ui/app.js:83`), used by `canQuit`, `menuVisible`, `phoneVisible`
  and `markReady` (`app.js:171`, `679`, `694`, `721`). The window
  (`http://127.0.0.1:<port>/ui/`, `castlib/cli.py:343`) and a browser on `localhost` both count
  as host. Nothing tells the window apart from a local browser.
- Proxy caveat: no `X-Forwarded-For` handling. A process on this machine that forwards traffic
  (`tailscale serve`, an SSH `-L` tunnel, a reverse proxy) makes a remote client look like
  loopback. `_check_origin` still refuses it unless the proxy rewrites `Host` to `localhost` or
  `127.0.0.1`. A Tailscale peer reaching `100.x:port` directly is not loopback, and is treated
  like a phone.

### Media URL protection

- `media_token` is per process. `item_id` is random and never reused. There is no client check
  on `/m/`, because the TV sends none. A URL works until the item is evicted: 60 s idle after
  it is retired (`castlib/app.py:38`, `castlib/items.py:126-136`).
- Neither the token nor the URL appears in any `/api` answer. `item_summary` exposes
  `source_id` to every UI client (`castlib/supervisor.py:84`), so a folder source's
  `source_id` must not be a filesystem path, or the path reaches the phone through
  `/api/status`.
- `/api/cast` and `/api/show` resolve any `(source, id)` without a loopback check
  (`castlib/api.py:148-170`). Gating the browse routes alone would leave casting by a known id
  open to the phone.

### The window and a folder picker

- The window is pywebview: Qt WebEngine on Linux, WebView2 on Windows
  (`castlib/window.py:1-23`). `create_window(TITLE, url, width, height, min_size)` passes no
  `js_api` (`window.py:241`). No `create_file_dialog`, `QFileDialog`, `QWebChannel` or
  `expose` exists anywhere. Python reaches the window through module state `_current`
  (`window.py:142`, `282-308`).
- A native picker would be `_current.window.create_file_dialog(FOLDER_DIALOG)`. It would be
  triggered by a loopback-only POST, and only when a window exists (`status.window`,
  `castlib/app.py:696`). In a browser on localhost there is no window, so that case needs a
  typed path.
- GoPro's "a gopro.com window opens on the computer" is `POST /api/sources/gopro/connect`
  `{fresh:true}` → `subprocess.Popen` of a Chromium with a private profile
  (`castlib/ui/app.js:300`, `374-377`; `castlib/auth/browser.py:1-55`). It is not
  loopback-gated today.

### Persistence

- Config dir is `~/.config/cast-tv` (`%APPDATA%\cast-tv`), and helpers write files atomically:
  `write_json`, plus `write_private` with mode 0600 (`castlib/config.py:26-128`).
- `settings.json` holds `interval` and `tv`, and `Settings.set` persists any key
  (`castlib/app.py:127-159`). The added folders could live there or in their own
  `folders.json`.

### Film thumbnails and media facts

- No `ffmpeg` call exists. The word appears only in a suggested fix command
  (`castlib/diagnostics.py:58`). `ffprobe` is optional and used for diagnostics only
  (`diagnostics.py:16-59`; README notes it is optional, `README.md:70`).
- Local items carry no width, height or duration. ffprobe could fill them, and the
  OneDrive-style "too heavy" warning, when present.

### UI

- Tabs are `SOURCES` and gate texts are `GATES` (`castlib/ui/app.js:8-51`). The list shows only
  when `state === 'connected'` (`app.js:397-414`). `loadList` calls
  `/api/sources/<name>/list?path=&page=` (`app.js:417-450`). The tab and gate markup is at
  `castlib/ui/index.html:190-191` and `233-312`. CLI files appear in the "session" section
  (`index.html:205-212`).

## Code References

- `castlib/sources/base.py:60-68` - the `Source` Protocol a folder tab implements
- `castlib/app.py:187-189` - source registration; `local` kept apart
- `castlib/app.py:647-650` - `resolve` special-cases `local`
- `castlib/api.py:32`, `117-136` - `HOST_ONLY` loopback gate, to extend to the new source
- `castlib/api.py:148-170` - `/api/cast` and `/api/show`, ungated today
- `castlib/api.py:224-227` - `/api/sources/local/*` hard 404
- `castlib/api.py:274-327` - `_thumb`, URL-fetch only
- `castlib/server.py:132-171` - `_check_origin`, `from_loopback`, `_check_host_only`
- `castlib/server.py:256-336` - `_media` and `_serve_file` (Range from disk)
- `castlib/sources/local.py:22-95` - CLI files, opaque tokens, exposure docstring
- `castlib/sources/nextcloud.py:56-64`, `466-534`, `576-602` - path checks, snapshot, list, resolve
- `castlib/photos.py:204-211`, `374-402` - photo prepare from a path
- `castlib/supervisor.py:84` - `source_id` reaches every UI client
- `castlib/window.py:241` - window created without `js_api`
- `castlib/ui/app.js:8-51`, `83`, `397-450` - tabs, `status.host`, list loading
- `tests/test_api.py:56-133`, `228-269` - loopback gate and CLI-token tests

## Architecture Insights

- **Two layers already separate "this machine" from "the LAN".** The Host/Origin check applies
  to everyone, and `from_loopback()` limits the host-only routes. The safe way to meet "never
  from the phone" is a source-level flag: the server refuses the new source on every route
  (list, thumb, connect, disconnect, cast, show) for a non-loopback client. That beats hiding
  the tab in the UI. The UI hides the tab when `!status.host`, as it already hides the phone
  panel.
- **Paths never leave the process.** This rule has held since cloud-source-ui. Every id the
  UI sees is opaque or relative to an added root. The server joins it with the root, resolves
  it with `realpath`, and checks that the result is still inside that root, which also covers
  symlinks and `..`.
- **The CLI token source and the new folder source are different things.** Keep `local` as
  it is. Add a new name, so the 404 and its test keep protecting CLI files.

## Historical Context (from prior changes)

- `context/archive/2026-09-07-cloud-source-ui/plan.md:131` - "No browsing a local folder from
  the UI (exposure); local files stay CLI-only." Out of scope also in `plan-brief.md:60-61`.
- `context/archive/2026-09-07-cloud-source-ui/plan.md:1261-1268` - the Phase 3 review addendum
  (F4, Fix A; `reviews/impl-review-phase-3.md:70-82`): CLI files appear in the UI under opaque
  tokens. "This is not folder browsing", `GET /api/sources/local/*` stays 404, and ids are
  never paths.
- `context/archive/2026-09-07-cloud-source-ui/change.md:265-277`,
  `research.md:152-160`:
  - the reason: no accounts, a LAN-open `/api`, CSRF and DNS rebinding;
  - the fix: Host/Origin checks and media tokens.
- `context/foundation/roadmap.md:248-250` (also
  `context/archive/2026-11-24-s17-nextcloud/change.md:15`, `frame.md:22-23`) - **the owner's
  decision of 2026-11-24**: a separate change after Nextcloud (s18). It allows only folders the
  owner adds, browsable only from the window or localhost, never from the phone.
- `context/archive/2026-09-07-cloud-source-ui/change.md:104-107` - an earlier idea of serving
  from disk when a file happens to be local, kept as a later optimisation.

## Documents this change must update

- `context/foundation/prd.md`:
  - rewrite FR-013 (`:139`), or add FR-016;
  - narrow the Non-Goal at `:189` to "not from the phone";
  - add the loopback exception to Access Control (around `:180-182`).
- `context/foundation/roadmap.md`:
  - add an S-18 row and block, and add it to the Sources stream;
  - remove "browsing local folders from the UI (exposure)" from Parked (`:287`).
- `README.md`:
  - replace the Limitations paragraph (`:393-394`);
  - change "Four tabs" (`:96-99`);
  - add a Sources section for local folders;
  - add the loopback rule to Exposure (`:113-116`).
- `context/foundation/test-plan.md:22` - a new risk: a phone or LAN client reaching the folder
  routes, or a path outside the added folders.
- `tests/test_api.py:243` stays: `local` remains barred; the new source gets its own tests.

## Related Research

- `context/archive/2026-11-24-s17-nextcloud/research.md` - the Nextcloud folder pattern, the
  relay measurements behind download-first, and the film-preview spike that led to S-19.
- `context/archive/2026-09-07-cloud-source-ui/research.md` - the exposure analysis behind the
  original ban.

## Open Questions

For the owner, at planning:

1. **Films only, or photos too?** The request names films. Photos come almost free, through
   `photos.prepare` and HEIC conversion.
2. **How is a folder added?** Choices:
   - a native folder dialog in the window, which needs new pywebview wiring and does not work
     in a browser on localhost;
   - a typed or pasted path, which works in both;
   - both.
3. **Subfolders:** browse the whole tree under an added folder, or only its top level?
4. **Thumbnails:**
   - photos from Pillow at first;
   - films stay a placeholder until S-19;
   - or do S-19's ffmpeg frame grab here for local films, because a local file is cheap to
     read.
5. **Hidden files and unknown types:** skip dotfiles, and hide unknown extensions as Nextcloud
   does?

For the plan:

- The name of the new source, and whether its add/remove goes through `connect`/`disconnect` or
  a new loopback-only step.
- Whether Windows paths (drive letters, UNC shares, OneDrive placeholders that download on
  open) need special handling. Only a Windows manual row can show how a OneDrive
  "files on demand" folder behaves.

## Acceptance notes

### Row 1.3 — 2026-12-11 23:30, Fedora laptop (Wi-Fi `wlo1` 192.168.50.198), commit 5858a59

- **Setup:** this branch's cast-tv was run headless on port 8896 (`python -m castlib --no-browser -p
  8896`). `XDG_CONFIG_HOME` and `XDG_CACHE_HOME` pointed at a scratch folder, so the owner's
  `folders.json` was never touched. The scratch folder `Media/` held `Beach.jpg`, `clip.mp4` and
  `locked.jpg` (mode 000). No TV answered discovery.
- **From loopback (`127.0.0.1:8896`):**
  - adding `Media` answered `connected`, with the root path in the status;
  - casting `locked.jpg` failed in preparation;
  - `/api/errors` held `photo_unreadable` with the full path ("Could not read …/Media/locked.jpg:
    [Errno 13] Permission denied").
- **From the LAN address (`192.168.50.198:8896`, `Host: 192.168.50.198:8896`):**
  - `GET …/folders/list?path=<root id>`, `GET …/folders/status`, `POST …/folders/connect
    {"path": "/etc"}` and `POST /api/cast {"source": "folders", "id": <locked.jpg id>}` each
    answered 403 `forbidden_host_only`;
  - `/api/status` read `sources.folders = {"state": "host_only"}` with `host: false`;
  - `/api/errors` showed the same error as `photo_unreadable | A Folders cast failed; the details
    are in cast-tv on this computer. | hint None | item None`.
- **Leak scan:** `grep` found the scratch path, the root id and the file id 0 times in the saved
  LAN answers (`lan_status.json`, `lan_errors.json`).
- **Not exercised here:** a playing Folders cast seen from the LAN, because no TV answered. The
  automated tests `test_cast_summary_has_no_path_on_lan` and `test_lan_show_redacted_mixed` cover
  it, and row 2.6 sees it on the phone.

### Row 1.3, re-check after the impl-review fixes (2026-12-12 10:50, Fedora laptop, commit cfc8962)

- Material: the branch run with `-p 8896 --no-browser` and config and cache in a scratch folder
  (the owner's `folders.json` untouched); a scratch `Media/` with `photo.jpg`, `Sub/film.mp4` and
  `broken.jpg` made unreadable (mode 000). No TV answered discovery.
- From this computer: Media added, its listing shows `Sub` and both photos; a cast of
  `broken.jpg` answered 202 and failed with `photo_unreadable`.
- From `192.168.50.198:8896`: status, list, thumb, connect (`/etc`), remove, disconnect, `/api/cast`
  and `/api/show` naming Folders each answered 403 `forbidden_host_only`; the root was still there
  afterwards. A cast with an object as its source answered 400 (impl review F3).
- `/api/status` from the LAN reads `folders: {"state": "host_only"}`, `host: false`. Its
  `/api/errors` holds the Folders error with the generic message, no hint and no item. In both
  answers the folder's path, the root id and the file id occur 0 times. From this computer the
  error keeps the path.
- Not seen: a playing cast or a show watched from the LAN (no TV); the tests cover the field
  allowlist (`test_cast_summary_has_no_path_on_lan`, `test_lan_show_redacted_mixed`), and row 2.6
  covers the phone.

### Row 1.3, re-check after Phase 2 (2026-12-12, Fedora laptop, commit 4140ff7)

- Same material and setup as the re-check above (port 8896, scratch config, scratch `Media/` with
  an unreadable `broken.jpg`; no TV answered).
- From `192.168.50.198:8896`, all nine requests answered 403 `forbidden_host_only`: status,
  list, thumb, connect, remove, the new `choose`, disconnect, and `/api/cast` and `/api/show`
  naming Folders. The root was still there afterwards.
- From this computer, a cast of `broken.jpg` answered 202 and failed with `photo_unreadable`.
  From the LAN, `/api/status` reads `folders: {"state": "host_only"}` and `host: false`.
  `/api/errors` shows that error with the generic message, no hint and no item. In both answers
  the folder's path, the root id and the file id occur 0 times.

### Row 2.4 — 2026-12-12, Fedora laptop (Wi-Fi `wlo1` 192.168.50.198), TV 83" OLED (192.168.50.142), commit 2e57ccc

- Material: the branch window (`python -m castlib`, port 8895, the owner's own config) with two
  of the owner's folders added from the Folders tab, `~/Nextcloud` and `~/OneDrive/Pictures`;
  a film and a HEIC photo from them.
- The owner reported that everything in the row worked: Choose folder… opened the system folder
  dialog and the chosen folder appeared as a tile; a subfolder opened and listed its files; a film
  played on the TV and jumped to the position set on the seek bar; the HEIC photo showed on the
  TV.
- Read from `/api/status` on this computer afterwards: `cast.source = "folders"`,
  `name = "shelf-christmas-decoration"`, `kind = "photo"`, `mime = "image/heic"`,
  `converted = true`, `state = "playing"`, `tv_state = "PLAYING"`; the TV fetched 6 requests.

### Row 2.5 — 2026-12-12, Fedora laptop, commit 2e57ccc

- Material: the same branch window and the owner's config as row 2.4.
- The owner typed `/home/piotrmiller/Videos` into the Folders path field and pressed Add; a third
  tile appeared. After the window was closed with its close button and started again,
  `/api/sources/folders/status` listed all three roots (`Nextcloud`, `Pictures`, `Videos`), so the
  saved list survives a restart.
- The owner reported that Remove on the Videos tile asked once in place and removed the tile on
  the second click, and that Remove all folders asked once ("Remove all folders?") and then showed
  the Add a folder form; the owner then added the two folders back.

### Row 2.6 — 2026-12-12, Fedora laptop and the owner's phone on the same Wi-Fi, TV 83" OLED, commit 2e57ccc

- Material: the same branch window (port 8895); the phone's browser on
  `http://192.168.50.198:8895/ui/`; a slideshow of 3–4 photos from the owner's
  `~/OneDrive/Pictures` started in the window's Folders tab.
- The owner reported: the phone shows no Folders tab; while the Folders slideshow ran, the phone
  showed the current and next photo names, no folder path and no From the start button; Stop on
  the phone stopped the show on the TV.
- Read from `/api/status` on this computer afterwards: the last cast was `source = "folders"`,
  `kind = "photo"`, `state = "stopped"`, `show = null`.

### Row 3.2 — 2026-12-12, the owner on GitHub (PR #124 → Files changed), commit 1f9ab2a

- Material: the `### Folders` section of `README.md` and FR-016 in `context/foundation/prd.md`
  as shown in PR #124.
- The owner read both and confirmed they match what the window does ("1 ok").

### Row 3.2, re-check after the README re-wrap (2026-12-12, the owner, commit 688076e)

- `b8d7ef6` re-wrapped the Five tabs bullet in `README.md`; the text with whitespace collapsed
  is identical to the one accepted at `1f9ab2a`. The owner confirmed the README Folders section
  and FR-016 again ("potwierdzam 3.2").

### Row 2.7 — 2026-12-19, Windows 11 Pro (10.0.26300) laptop (Wi-Fi 192.168.50.213), TV 83" OLED (192.168.50.142), commit 3f42c86

- Material: the branch window (`.venv\Scripts\python -m castlib`, port 8895, started by Claude;
  the installed 0.7.0 was not running), the owner's own config; two folders added from the
  Folders tab, `Downloads` and a `video` folder in the owner's Nextcloud; the 30-second sample
  film `file_example_MP4_1280_10MG.mp4`.
- The owner reported all four steps worked ("1 do 4 ok", i.e. steps 1 to 4 OK): Choose folder…
  opened the Windows folder dialog; the chosen folder appeared as a tile; it opened and the film
  could be ticked; Cast played the film on the TV.
- Read from `/api/status` on this computer afterwards: `cast.source = "folders"`,
  `name = "file_example_MP4_1280_10MG"`, `kind = "video"`, `mime = "video/mp4"`,
  `converted = false`, `size = 9840497`, `position = "0:00:28.137"` of `duration = "0:00:30"`,
  `state = "stopped"`, `tv_state = "STOPPED"`; the TV fetched 6 requests. The TV's own
  `GetPositionInfo` named a `/m/…` media URL on `192.168.50.213:8895` and `TrackDuration 0:00:30`,
  so the film ran to its end on the TV.
