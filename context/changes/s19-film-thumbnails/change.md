---
change_id: s19-film-thumbnails
title: "Film tiles with a frame cast-tv makes itself (Nextcloud, then Folders)"
status: implementing
created: 2026-12-12
updated: 2026-12-20
archived_at: null
---

## Notes

Film tiles show a frame of the film that cast-tv makes itself when the source gives no preview: Nextcloud first (roadmap S-19), and Folders films from S-18 (s18-local-folder, PR #124, not merged yet) get the same frame. Owner's words 2026-11-25: "miniaturki filmów mov z cast-tv nie mają podglądu"; the owner chose a separate change with cast-tv making the thumbnail itself. Owner 2026-12-12: research only for now, plan later.

Owner 2026-12-12: ffmpeg comes from the system (option a in research.md, Open Question 1): no bundling; without ffmpeg the tile keeps its placeholder.

2026-12-20: phase 1 review (Reviewer, Codex) triaged by the owner on the Lead's recommendations: F1 accepted, F2 fixed in part (the cross-process part accepted), F3–F8 fixed; reviews/impl-review-phase-1-1e72289.md.

2026-12-20: owner decision — Folders page tiles are made per page with `&r=`, as Nextcloud's after review F7; plan.md Phase 2, Folders source Contract.

2026-12-20: phase 1 re-review 2 triaged by the owner on the Lead's recommendations: F9–F15 fixed; plan.md Phase 1 contracts updated (owner decisions), Phase 2 gets the generation handoff (F10).

2026-12-20: phase 1 re-review 3 triaged by the owner: F16–F20 fixed, no further round for phase 1 (the phase 2 review and the full review after phase 3 cover these fixes).
