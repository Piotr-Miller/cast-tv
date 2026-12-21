# Film tiles with a frame cast-tv makes itself — Plan Brief

> Full plan: `context/changes/s19-film-thumbnails/plan.md`
> Research: `context/changes/s19-film-thumbnails/research.md`

## What & Why

The owner's Nextcloud films show a coloured placeholder instead of a picture ("miniaturki filmów
mov z cast-tv nie mają podglądu", 2026-11-25): the hosted server cannot make film previews. The
same holds for Folders films (S-18). cast-tv will grab one frame itself with the computer's
ffmpeg.

## Starting Point

Tiles already show any thumbnail URL a listing gives. Folders makes photo thumbnails itself
(`thumb_bytes`, an in-memory cache keyed by file version); cast-tv already runs ffprobe through
its own media URL, which carries no provider password. No ffmpeg ships with cast-tv or with
Fedora Workstation and Windows 11 by default.

## Desired End State

In the Nextcloud and Folders tabs, film tiles show a frame about 1 s into the film. Frames are
kept on disk, so a restart does not fetch the films again. A computer without a usable ffmpeg
keeps the placeholder and gets one Diagnostics entry with the install command.

## Key Decisions Made

| Decision | Choice | Why (1 sentence) | Source |
| --- | --- | --- | --- |
| Where ffmpeg comes from | The system's, not bundled | No release size or licence change; the placeholder covers its absence. | Research → owner |
| Which frame | First keyframe at or after 1 s; else the film's first keyframe; ≤ 512 px both sides | Cheapest over the network (under 1 s per 4K HEVC frame), and always a frame for a decodable film (plan review F1). | Plan (owner) |
| Where frames live | Disk cache `<cache>/frames/<source>/`, ≤ 100 MB, version-keyed | Nextcloud films are not read again after a restart. | Plan (owner) |
| No ffmpeg | Placeholder + one Diagnostics entry per run with the install command | People who want frames learn how; nothing else changes. | Plan (owner) |
| When to build | After PR #124 (Folders) is merged | Both touch the thumbnail route; no rebase conflict. | Plan (owner) |
| How Nextcloud films are read | Through cast-tv's loopback media URL, a temporary registered item | ffmpeg never sees the app password; Range works through the relay. | Research |
| Concurrency | At most 2 ffmpeg processes, 30 s timeout | Keeps the UI's own requests flowing. | Plan (assumed) |

## Scope

**In scope:** a frame maker module; Nextcloud films without a server preview; Folders films; the
thumb route's fallback to `thumb()`; Disconnect / Remove all folders clear their frames; README,
PRD and roadmap.

**Out of scope:** bundling ffmpeg or PyAV; GoPro, OneDrive, Google Photos and CLI files; a "best"
frame; capping bytes read through the relay; grabbing from a downloaded copy.

## Architecture / Approach

`castlib/frames.py` (owned by the app) finds ffmpeg once, runs it behind injectable `which` and
`run`, keeps the disk cache and failure memory, and reports once. Sources say what to read: a
Nextcloud `MediaItem` the maker registers for the grab, or a Folders path after `_checked`.
Listings give films a `?v=<version>` thumb URL only when ffmpeg was found.

## Phases at a Glance

| Phase | What it delivers | Key risk |
| --- | --- | --- |
| 1. Frame maker + Nextcloud films | Frames on Nextcloud film tiles, disk cache, Diagnostics hint | Bytes per frame over the real link (measured in row 1.5) |
| 2. Folders films | Frames on Folders film tiles; Windows check before/after winget | Windows PATH after `winget install` |
| 3. Documents | README, PRD, roadmap (incl. the MOV-index correction) | — |

**Prerequisites:** PR #124 merged; ffmpeg from RPM Fusion on Fedora (installed); a Windows visit.
**Estimated effort:** ~2 sessions across 3 phases.

## Open Risks & Assumptions

- Over the real Nextcloud link ffmpeg may read tens of MB per film; the cache makes it once per
  film version.
- A film with a black opening longer than 1 s gets a black tile (accepted).
- A Nextcloud file without an etag and with unchanged date and size can keep an old frame (accepted).
- Plan review (Codex, three rounds, 2026-12-12): F1–F15 addressed in the plan (`reviews/plan-review.md`).
- CI has no ffmpeg: one real-ffmpeg test runs only where ffmpeg exists.

## Success Criteria (Summary)

- Nextcloud and Folders film tiles show a frame on Fedora and, after `winget install
  Gyan.FFmpeg`, on Windows.
- Without ffmpeg nothing breaks: placeholders and one Diagnostics hint.
- A restart shows the same frames without reading the films again.
