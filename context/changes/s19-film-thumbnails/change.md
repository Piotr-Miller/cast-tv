---
change_id: s19-film-thumbnails
title: "Film tiles with a frame cast-tv makes itself (Nextcloud, then Folders)"
status: implementing
created: 2026-12-12
updated: 2026-12-19
archived_at: null
---

## Notes

Film tiles show a frame of the film that cast-tv makes itself when the source gives no preview: Nextcloud first (roadmap S-19), and Folders films from S-18 (s18-local-folder, PR #124, not merged yet) get the same frame. Owner's words 2026-11-25: "miniaturki filmów mov z cast-tv nie mają podglądu"; the owner chose a separate change with cast-tv making the thumbnail itself. Owner 2026-12-12: research only for now, plan later.

Owner 2026-12-12: ffmpeg comes from the system (option a in research.md, Open Question 1): no bundling; without ffmpeg the tile keeps its placeholder.
