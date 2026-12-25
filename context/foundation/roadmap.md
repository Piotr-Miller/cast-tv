---
project: cast-tv
version: 1
status: active
created: 2026-09-19
updated: 2026-12-25
prd_version: 1
main_goal: personal-use-then-share
top_blocker: time
---

# Roadmap: cast-tv

> Derived from `context/foundation/prd.md` (v1) and the change folders, 2026-09-19.
> Edit-in-place; archive when superseded. The "At a glance" table is the index.
> **Phase tag:** every slice carries `phase:mvp` (the UI change, `cloud-source-ui`) or
> `phase:post-mvp` (what came after it). New slices must set it.

## Vision recap

Put anything from GoPro's cloud, OneDrive, Google Photos or a local disk on the Samsung TV,
chosen from a phone, with no app on the TV and no transcoding. See `prd.md`.

## North star

**S-02: from the phone, a selection ticked across tabs plays on the TV as one slideshow.** It is
the smallest flow that needs every part at once - the long-lived server, the sources, photo
conversion and the cast supervisor. Delivered with `cloud-source-ui` (PR #1, 2026-09-18).

## At a glance

| ID | Change ID | Outcome (user can …) | Prerequisites | PRD refs | Status |
| --- | --- | --- | --- | --- | --- |
| B-00 | (baseline) | cast a local file, a stream, a GoPro item or a Google Photos share link from the command line | — | US-05 | done (2026-09-07) |
| F-01 | cloud-source-ui, phase 1 | (foundation) castlib package, item registry, Host/Origin check, media-URL token | B-00 | Guardrails | done |
| S-01 | cloud-source-ui, phase 2 | cast a photo; HEIC and rotated photos converted | F-01 | FR-021; US-02 | done |
| S-02 | cloud-source-ui, phase 3 | open the UI on the phone, cast, run a slideshow (NORTH STAR) | F-01, S-01 | US-02, US-03; FR-022, FR-023 | done |
| S-03 | cloud-source-ui, phase 4 | browse GoPro after a token paste | S-02 | FR-010 | done |
| S-04 | cloud-source-ui, phase 5 | browse OneDrive by folder after a device-code sign-in | S-02 | FR-011 | done |
| S-05 | cloud-source-ui, phase 6 | pick in Google Photos and cast the pick; share links | S-02 | FR-012 | done |
| S-06 | cloud-source-ui, phase 7 | install with pipx on Fedora and Windows 11 | S-02 | NFR platforms | done |
| S-07 | (follow-ups, PRs #10-#17) | close the window to stop the TV; see why a managed laptop cannot cast; paste a share link before any sign-in | S-06 | Guardrails; FR-012 | done |
| S-08 | standalone-install | download one file on a new PC and use every tab | S-06 | US-04; FR-030 | done (`v0.3.0`, 2026-10-13) |
| S-09 | s09-share-link-photos | cast a photo or a motion photo's clip from a share link | S-05 | FR-012 | done |
| S-10 | (not opened) | connect Google Photos with any Google account, without weekly re-consent | S-08 | US-04 | parked |
| S-11 | s11-screensaver | watch a slideshow or a long film without the TV's screen saver cutting in | S-02 | US-03 | done |
| S-12 | s12-desktop-window | run cast-tv as a desktop window on Windows and Linux, not only a browser tab | S-08 | — | done |
| S-13 | s13-gopro-auth | connect GoPro without copying a token by hand | S-03 | FR-010 | done |
| S-14 | (proposed) | cast to Google TV and Chromecast devices, not only DLNA TVs | S-02 | — | proposed |
| S-15 | s15-share-link-album | cast an album from a share link | S-09 | FR-012 | parked (2026-10-15): the picker covers the owner's own albums |
| S-16 | s16-faster-start | start the release file faster (and smaller, if it can be), especially on Linux | S-12 | NFR platforms | done |
| S-17 | s17-nextcloud | browse a Nextcloud server and cast its photos and videos; disconnect any tab | S-04 | FR-014, FR-015 | done |
| S-18 | s18-local-folder | cast films and photos from folders on disk the owner added, from this computer only | S-17 | FR-016 | done |
| S-19 | s19-film-thumbnails | see a film's tile with a frame of the film when its cloud gives none (Nextcloud first) | S-17 | FR-014 | done |
| S-20 | s20-select-all | tick every loaded tile of a folder in one press, and untick them again | S-02 | FR-022 | done |

## Streams

- **Casting core** (B-00, F-01, S-01, S-02, S-11, S-14): discovery, the server, the relay, photos, the supervisor.
- **Sources** (S-03, S-04, S-05, S-09, S-10, S-13, S-15, S-17, S-18, S-19): one tab each, each behind its own connection.
- **Platforms & install** (S-06, S-07, S-08, S-12): Fedora, Windows 11, the standalone release.

## Baseline

Before the UI (commits `cf2a839`..`36cf4c8`, 2026-09-07): four standard-library scripts, about
1000 lines - `cast-tv` (local files and streams), `cast-gopro`, `cast-photos` (share links) and a
shared `castcloud` - built for one item per process. Research found two live bugs in that model
and a LAN-exposure problem (`cloud-source-ui/research.md`).

## Slices

### S-08: A new PC works after one download

- **Phase:** phase:post-mvp
- **Change:** `context/archive/2026-09-19-standalone-install/` (archived 2026-10-13)
- **Outcome:** a Windows or Linux PC with no Python downloads one file from GitHub Releases and
  every tab connects; Google Photos through a client built into the release.
- **Status:** Phase 1 (built-in client, `--version`) merged as #20; Phase 2 (PyInstaller spec,
  release workflow, smoke test) merged as #22; repository secrets set 2026-09-19. Both
  pre-releases are out: `v0.3.0-rc1` (2026-09-19) and `v0.3.0-rc2` (the same evening, after
  #27). Phase 2's rows are ticked from the rc2 run - three green jobs, both smoke tests, and a
  log where the secret appears only masked. Phase 3: **3.1 (clean Windows account), 3.2 (Fedora)
  and 3.3 (a non-tester Google account) passed**, and **3.4 on 2026-10-13**: the token from
  2026-09-19 still refreshed after 24 days with the app in Testing, so the row ran on a consent
  revoked at myaccount.google.com - the banner, Connect again, a pick on the TV. Every plan row
  is ticked. **Released as `v0.3.0` on 2026-10-13** from `main` at `dc2ead3`, so it also
  carries S-13's GoPro sign-in.
- **What row 3.2 caught:** the Linux binary could verify no certificate at all. Built on
  `ubuntu-latest`, it carries that runner's OpenSSL, which looks for CAs under `/usr/lib/ssl`;
  Fedora has no such directory, so Google, OneDrive and GoPro were all unreachable from the
  release on any Fedora machine. Fixed in #27 (`platform.use_system_ca_bundle`) and shipped in
  rc2, where the same laptop signed in, picked and cast. A row done on the real artefact, not
  from source, is what found it.

### S-09: Photos through share links

- **Phase:** phase:post-mvp
- **Change:** `context/archive/2026-10-13-s09-share-link-photos/` (archived 2026-10-14); recorded in
  `context/archive/2026-09-07-cloud-source-ui/follow-ups/review-fixes.md`.
- **Outcome:** a share link to a photo lists a photo tile; a motion photo's clip offers `=m37`
  (H.264 1080p), since the Samsung refused its `=dv` HEVC 120 fps original.
- **Open (answered 2026-10-13):** an album link is recognised by the several items its page
  links to and refused with its own message (`album_link`); a one-item album is handled as its
  item. Casting an album is S-15.

### S-10: Google Photos for any account

- **Phase:** phase:post-mvp
- **Outcome:** Google verification of the `cast-tv` app lifts the test-user list and the 7-day
  refresh-token expiry.
- **Parked because:** verification needs an owned domain with a home page and privacy policy, a
  demo video and Google's review; the owner declined to buy a domain for now (2026-09-19).

## Proposed

Raised by the owner on 2026-09-19 (in Polish, quoted with an English gloss). Unless its entry
says otherwise, nothing here is planned or researched yet; each needs a `research.md` before a
plan. The ideas under each are starting points, not findings.

### S-11: No screen saver during a slideshow or a long film

- **Phase:** phase:post-mvp
- **Owner's words:** "Na TV pokazuje się wygaszacz w trakcie trwania slideshow, czy długiego
  filmu - jak to obejść?" ("The TV shows its screen saver during a slideshow or a long film -
  how do we get around it?")
- **Seen live, 2026-09-19 23:0x** (`standalone-install/research.md`, the rc1 run): a still HEIC
  photo was on screen, the TV's screen saver came on and did not go away, while AVTransport
  still answered PLAYING and cast-tv showed no error. So from our side a covered screen and a
  playing one look identical - the gap is not only cosmetic.
- **To find out:** when exactly the Samsung starts it (idle time, photos only or video too,
  paused vs playing) and whether a TV setting alone avoids it.
- **Ideas:** a periodic harmless key over Samsung's remote-control WebSocket API (ports
  8001/8002, needs a one-time pairing on the TV); a slideshow sent as one video stream instead of
  single photos, so the TV sees playback.
- **Closed 2026-09-20, documented rather than built** (`context/archive/2026-09-20-s11-screensaver/`). Measured
  on the TV: a still photo goes dark 124 s after a remote key press, a slideshow at 8 s goes dark
  inside the same window, a moving film survives six minutes - so the trigger is a motionless
  picture, counted from the last remote key. No TV setting is left to change, and no DLNA call
  suppresses it: on this set a fresh `SetAVTransportURI` + `Play` every 8 s did not. The owner
  declined the remote-key workaround (a visible key press every ~100 s) and the encode-as-video one
  (it breaks the no-transcoding boundary, and the evidence that had ruled it out is gone). The
  behaviour is now a paragraph in README's Limitations.

### S-12: A desktop UI on Windows and Linux

- **Phase:** phase:post-mvp
- **Change:** `context/changes/s12-desktop-window/`
- **Change ID:** s12-desktop-window
- **Status:** done
- **Owner's words:** "Desktop UI (Win/Linux) zamiast WebUI" ("a desktop UI (Win/Linux) instead
  of the web UI")
- **To decide:** replace the web UI or wrap it. The phone flow (S-02, the north star) needs the
  web UI, so a wrapper keeps one UI for both.
- **Ideas:** the existing UI in a native window (e.g. pywebview) with the server inside the same
  process; closing the window stops the TV, as the console window does now (#11); a tray icon.

### S-13: GoPro without a hand-pasted token

- **Phase:** phase:post-mvp
- **Change:** `context/changes/s13-gopro-auth/`
- **Owner's words:** "Rozkminka jak uprościć dodawanie tokenu dla GoPro - ręczne wklejanie jest
  jakieś nieprofesjonalne" ("figure out how to simplify adding the GoPro token - pasting it by
  hand looks unprofessional")
- **Found (2026-09-20, `s13-gopro-auth/research.md`):** no publicly documented, self-serve
  sign-in for third-party applications; the "Cloud API (BETA)" sits behind a business intake form
  and its terms are not published, Open GoPro covers the camera only, and the Terms of Use §9
  permit access only through GoPro's own software or a general web browser. The frame (`frame.md`, 2026-09-20/21) split the slice into a *hand-off*
  problem cast-tv can solve and a *standing* problem it cannot.
- **Planned 2026-09-21** (`s13-gopro-auth/plan.md`): the hand-off only. Pressing **Open gopro.com**
  launches a Chromium-family browser already on the host (Chrome, Chromium, Edge, Brave; not
  Firefox) in a window and profile cast-tv owns, reads the `gp_access_token` cookie over the Chrome
  DevTools Protocol once the person has signed in, verifies it against `api.gopro.com`, stores it
  as a paste was stored and closes the window. The profile persists under the config directory
  and goes with a disconnect; the paste stays as the fallback when no window can be opened; the
  standing is unchanged and recorded as a dated README limitation. The bookmarklet is out (page
  script cannot read the cookie); the extension and an embedded webview were weighed and
  declined. Phases 1-3 (the engine, the source and API, the UI gate) landed on PR #40 by
  2026-09-23; Phase 4 is the docs; Phase 5 exercised both systems by hand: Fedora with Chrome
  on 2026-09-24, the Windows 11 artifact in Chrome and Edge windows on 2026-10-12. Rows 5.11-5.12
  (what GoPro does when it first refuses a captured session) were recorded on 2026-10-26: the Edge
  capture was first refused 5 days 16 h after capture, a day before its cookie's expiry.
- The token stays inside cast-tv and is never shown or logged.

### S-14: Google TV and Chromecast as targets

- **Phase:** phase:post-mvp
- **Owner's words:** "Wyszukiwanie oprócz telewizorów, też Google TV, Chromecast, itd."
  ("discovery of Google TV, Chromecast etc. as well as TVs")
- **To find out:** which formats a Chromecast / Google TV plays straight from a URL (no
  transcoding stays a rule) and how photos show there.
- **Ideas:** mDNS discovery (`_googlecast._tcp`) next to SSDP; the Cast protocol with the
  Default Media Receiver (e.g. `pychromecast`); a target list in the UI that mixes both kinds.

### S-15: An album from a share link

- **Phase:** phase:post-mvp
- **Prerequisites:** S-09; **PRD:** FR-012.
- **Owner's words:** "wiele zdjęć/filmów za jednym linkiem" ("many photos/videos behind one
  link"), 2026-10-13, when S-09 was planned; S-09 refuses such a link (`album_link`) and leaves
  casting it to this slice.
- **Starting point** (measured 2026-10-13, `s09-share-link-photos/research.md`, "An album"): an
  album link redirects to the same `photos.google.com/share/<id>?key=…` page as a single item;
  its Open Graph tags describe only the cover (`og:image`, no `og:video`); it links each item as
  `/share/<share id>/photo/<item id>` (5 distinct on a five-item album, 1 on every single-item
  page) and its `og:description` reads "Shared album · Tap to view!" (English text, may follow
  the page's language). The cover's base answers `=d`, `=dv` and `=m37` like any item.
- **To find out:** whether each item's page (`/share/<id>/photo/<item>?key=…`) answers as a
  single shared item does, how a large album pages its items, and what an album whose cover is a
  video or that holds one item looks like (none measured).
- **Ideas:** list the album's items as tiles in the Google Photos tab, each resolved like a pasted
  single-item link; a slideshow of the whole album.
- **Parked 2026-10-15** (`context/archive/2026-10-14-s15-share-link-album/`, `frame.md` and
  `research.md`). The albums the owner meant are his own and hold a few dozen items at most. In the picker, a
  title search and one date checkbox selected a whole album (5 of 5 items, 2026-10-15), so
  nothing needs building for him. The spikes stay valid for other people's albums. An item link
  does not resolve as a single link (no Open Graph tags on item pages). The album page's data
  entries hold every item's base, and its kind sits in undocumented keys (`"76647426"` video,
  `"146008172"` motion photo). Reopen if albums from other people's libraries are wanted; large
  albums (paging) were never measured.

### S-16: A faster-starting release file

- **Phase:** phase:post-mvp
- **Change:** `context/archive/2026-11-18-s16-faster-start/`
- **Change ID:** s16-faster-start
- **Status:** done
- **Owner's words:** (2026-11-05, after reading about `scriptc`, which compiles TypeScript to
  native executables) "maybe is similar tool for python scripts for desktop win and linux apps"
- **Starting point:** the S-12 release is a PyInstaller onefile that unpacks itself on every
  start: Linux 260.6 MB, Windows 26.1 MB (PR #97's run 42072787694). Most of the Linux size is Qt
  WebEngine (Chromium), which no Python compiler shrinks; Windows uses the system's WebView2.
- **To find out:** whether Nuitka (Python compiled to C; standalone and onefile on Windows and
  Linux, a PySide6 plugin) builds cast-tv with pywebview, PySide6 and pillow-heif; whether its
  onefile can unpack once into a fixed cache directory (`--onefile-tempdir-spec`) and reuse it on
  later starts; the start time and size against PyInstaller on the Fedora desktop and the Windows
  laptop; whether `--window-check` still passes on the expected engine. The other way out, a
  Linux onedir archive, is the fallback S-12's plan already names.
- **Not candidates:** Codon (a subset of Python, no arbitrary pip packages), mypyc (still needs
  CPython, no single file), Briefcase (installers, a PRD Non-Goal).
- **Ideas:** a spike build in CI next to the PyInstaller one, measured by `packaging/smoke.py`;
  switch only if the start is clearly faster and the smoke test passes on both systems.

### S-17: Photos and videos from a Nextcloud server

- **Phase:** phase:post-mvp
- **Change:** `context/changes/s17-nextcloud/`
- **Change ID:** s17-nextcloud
- **Status:** done
- **Prerequisites:** S-04 (the OneDrive tab is the pattern); **PRD:** FR-014, FR-015.
- **Owner's decisions (2026-11-24):** Nextcloud and a local-folder source are two separate
  changes, Nextcloud first; the local-folder change (later, s18) allows only folders the owner
  adds, browsable only from the window or localhost, never from the phone. Only HTTPS servers;
  tiles show the last-modified date (Nextcloud only); Disconnect revokes best effort.
- **Found (2026-11-24, `research.md`):** Login Flow v2 hands over an app password after the
  person grants access in the browser; `PROPFIND` lists a folder with type, size, date and
  file id; `/core/preview` answers for JPEG and HEIC, not for films; a film plays through
  cast-tv's relay with `Range`, while a direct link handed to the TV did not play.
- **Built (Phases 1-4, PR #117):** the engine and its tests against a scripted Nextcloud, the
  refusal probe through cast-tv's own media address, the tab with a Disconnect control on every
  signed-in tab, and these documents. The Fedora and Windows rows of Phase 3 (the real server,
  the TV, the phone) are still to run.

### S-18: Films and photos from folders on disk

- **Phase:** phase:post-mvp
- **Change:** `context/changes/s18-local-folder/`
- **Change ID:** s18-local-folder
- **Status:** done
- **Prerequisites:** S-17 (the Nextcloud tab is the pattern); **PRD:** FR-016.
- **Owner's decisions:** only folders the owner adds, browsable only from the window or
  `localhost`, never from the phone (2026-11-24); films and photos, added by the system dialog or
  a typed path, the whole subfolder tree, a film placeholder until S-19, the phone sees names
  only (2026-12-11).
- **Built (Phases 1-3):** the Folders source and its loopback-only gate, the tab with the folder
  dialog, Remove and Remove all folders, and these documents. Fedora rows with the TV and the
  phone passed on 2026-12-12; the Windows row is still to run.

### S-19: Film thumbnails made by cast-tv

- **Phase:** phase:post-mvp
- **Change:** `context/changes/s19-film-thumbnails/`
- **Change ID:** s19-film-thumbnails
- **Status:** done
- **Prerequisites:** S-17; **PRD:** FR-014. Folders films (S-18) get the same frame.
- **Owner's words (2026-11-25):** "miniaturki filmów mov z cast-tv nie mają podglądu" ("the MOV
  films' thumbnails in cast-tv have no preview"); the owner chose a separate change, with cast-tv
  making the thumbnail itself.
- **Starting point** (`s17-nextcloud/research.md`, "can the owner's server make film previews
  itself?"): the owner's Storage Share has `OC\Preview\Movie` enabled but no ffmpeg, and
  `preview_ffmpeg_path` is not among the occ commands Hetzner allows; all 13 MOV files answer
  `has-preview` false.
- **Ideas:** grab one frame with a local `ffmpeg` reading the film through cast-tv's own media
  address (the media token on the command line, never the app password), cache it with the
  listing, keep the placeholder when ffmpeg is missing (the release does not carry it).
- **To find out:** how many bytes a frame costs for an OM MOV (its index sits at the start of
  the file, not the end: `s19-film-thumbnails/research.md`, Measurements; the bytes over the real
  server are plan row 1.5), the time per tile (about 1.5 s for a 4K HEVC frame on the laptop),
  and whether to make them only for visible tiles (not done: two at a time, kept on disk).

### S-20: Select all the loaded tiles of a folder

- **Phase:** phase:post-mvp
- **Change:** `context/changes/s20-select-all/`
- **Change ID:** s20-select-all
- **Status:** done
- **Prerequisites:** S-02; **PRD:** FR-022 (a slideshow in selection order).
- **Owner's words (2026-12-24):** "teraz mialem sesje z pokazywaniem zdjec. przydalo by sie
  zaznacz wszystkie pliki" ("I just had a photo-show session; a select-all-files would be
  useful"); then "teraz, tylko wczytane kafelki" ("now, only the loaded tiles").
- **Decided (2026-12-24):** a row above the tiles (the filters are hidden on the phone), covering
  the tiles the folder shows after the filter, appended in on-screen order; the same button
  unticks them; a hint while Load more is offered. No fetching of further pages.

## Open Roadmap Questions

None open. (Archiving `cloud-source-ui` was answered on 2026-09-20, #32.)

## Parked

- Google verification (S-10), code signing for the `.exe`, installers (MSI, rpm, AppImage),
  auto-update, macOS.
- Audio casting from the UI; a background service.
- Albums from share links (S-15), 2026-10-15: the picker already selects the owner's own albums;
  other people's albums would rest on undocumented page data.

## Done

- **cloud-source-ui** (F-01, S-01..S-06): merged as PR #1 on 2026-09-18, every plan row ticked,
  row 7.3 (Windows) last. PRs #2-#8 were a second implementation of the same UI built on `main`
  in another session; PR #9 reverted it in favour of PR #1. Archived 2026-09-20 (#32) →
  `context/archive/2026-09-07-cloud-source-ui/`, where its plan, research and reviews stay
  readable.
- **Follow-ups** (S-07): #10 sleep control recorded, #11 console close stops the TV, #13 managed
  firewall policy detected, #14 photo share links say so, #16 share link before sign-in.
- **S-11: watch a slideshow without the TV's screen saver cutting in** - Archived 2026-09-20 →
  `context/archive/2026-09-20-s11-screensaver/`. Closed as documented, not built: on this S85F the
  saver starts after 2 minutes on a motionless picture and the manual says it cannot be switched
  off; a moving film is unaffected. Lesson: measure the device before planning a workaround - the
  measurement killed two of the three candidate fixes and rewrote the third's rationale.
- **S-08: a new PC works after one download** - released as `v0.3.0` (2026-10-13), archived →
  `context/archive/2026-09-19-standalone-install/`. Windows .exe and Linux binary on GitHub
  Releases with the Google client built in from repository secrets. Row 3.4 found Google's
  documented 7-day Testing expiry did not happen (a token refreshed after 24 days); it ran on a
  revoked consent instead.
- **S-09: a share link to a photo lists a photo tile; a motion photo's clip offers `=m37`
  (H.264 1080p), since the Samsung refused its `=dv` HEVC 120 fps original** - Archived
  2026-10-14 → `context/archive/2026-10-13-s09-share-link-photos/`. Lesson: -.
- **S-13: connect GoPro without copying a token by hand** — Archived 2026-10-26 → `context/archive/2026-09-20-s13-gopro-auth/`. Lesson: —.
- **S-12: run cast-tv as a desktop window on Windows and Linux, not only a browser tab** — Archived 2026-11-18 → `context/archive/2026-10-15-s12-desktop-window/`. Lesson: —.
- **S-16: start the release file faster (and smaller, if it can be), especially on Linux** — Archived 2026-11-22 → `context/archive/2026-11-18-s16-faster-start/`. The release is a Nuitka onefile cached per build: warm start 0.706 (Fedora) and 0.734 (Windows) of PyInstaller's. Lesson: —.
- **S-17: browse a Nextcloud server and cast its photos and videos; disconnect any tab** — Archived 2026-12-08 → `context/archive/2026-11-24-s17-nextcloud/`. Lesson: —.
- **S-18: cast films and photos from folders on disk the owner added, from this computer only** — Archived 2026-12-19 → `context/archive/2026-12-11-s18-local-folder/`. Lesson: —.
- **S-19: see a film's tile with a frame of the film when its cloud gives none (Nextcloud first)** — Archived 2026-12-21 → `context/archive/2026-12-12-s19-film-thumbnails/`. Lesson: —.
- **S-20: tick every loaded tile of a folder in one press, and untick them again** — Archived 2026-12-25 → `context/archive/2026-12-24-s20-select-all/`. Lesson: —.
