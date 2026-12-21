---
change_id: s19-film-thumbnails
title: "Film tiles with a frame cast-tv makes itself (Nextcloud, then Folders)"
status: archived
outcome: completed
created: 2026-12-12
updated: 2026-12-21
archived_at: 2026-12-21T19:30:15Z
archive_commit: 23cfd55
sync: none
---

## Notes

Film tiles show a frame of the film that cast-tv makes itself when the source gives no preview: Nextcloud first (roadmap S-19), and Folders films from S-18 (s18-local-folder, PR #124, not merged yet) get the same frame. Owner's words 2026-11-25: "miniaturki filmów mov z cast-tv nie mają podglądu"; the owner chose a separate change with cast-tv making the thumbnail itself. Owner 2026-12-12: research only for now, plan later.

Owner 2026-12-12: ffmpeg comes from the system (option a in research.md, Open Question 1): no bundling; without ffmpeg the tile keeps its placeholder.

2026-12-20: phase 1 review (Reviewer, Codex) triaged by the owner on the Lead's recommendations: F1 accepted, F2 fixed in part (the cross-process part accepted), F3–F8 fixed; reviews/impl-review-phase-1-1e72289.md.

2026-12-20: owner decision — Folders page tiles are made per page with `&r=`, as Nextcloud's after review F7; plan.md Phase 2, Folders source Contract.

2026-12-20: phase 1 re-review 2 triaged by the owner on the Lead's recommendations: F9–F15 fixed; plan.md Phase 1 contracts updated (owner decisions), Phase 2 gets the generation handoff (F10).

2026-12-20: phase 1 re-review 3 triaged by the owner: F16–F20 fixed, no further round for phase 1 (the phase 2 review and the full review after phase 3 cover these fixes).

2026-12-20: phase 2 review (reviews/impl-review-phase-2-5e2bf0e.md) triaged by the owner: F1–F4 fixed; a re-review follows.
2026-12-20: owner decision — each ffmpeg attempt opens its input again, so the second attempt reads a file the source has just checked; plan.md Phase 1 Contract, Phase 2 Folders Contract (phase 2 review F1).
2026-12-20: owner decision — ffmpeg reads only the given input: protocol whitelist (file, or http,tcp for the loopback URL) and a format whitelist of the listed film demuxers; plan.md Phase 1 Contract (phase 2 review F2).
2026-12-20: owner decision — Manual rows 2.3 and 2.4 declare their surface (Folders, frame maker, app, API, UI files); plan.md Phase 2 Manual Verification (phase 2 review F4).
2026-12-20: phase 2 re-review 2 triaged by the owner: F5 fixed, no further round for phase 2 (the full review after phase 3 covers it).
2026-12-20: owner decision — the ffmpeg format list also allows m4v, flv and ogg (a raw .m4v; Nextcloud's .flv and .ogv); plan.md Phase 1 Contract (phase 2 review F5).
2026-12-20: full review (reviews/impl-review-a9b695d.md) APPROVED; its one observation F1 fixed by the owner's decision (the README names 3GP and VOB).
2026-12-20: owner decision — the ffmpeg install command is easy to copy: a Diagnostics entry with a command (`CastError.command`) shows it in its own box with a Copy command button; plan.md Phase 1 Frame maker, Phase 2 Manual Verification row 2.4.
2026-12-20: row 2.4 seen by the owner at 261fcef, all as expected (research.md Acceptance notes); the Copy command button changes its surface, so 2.4 is confirmed again at the new revision before it is ticked.
