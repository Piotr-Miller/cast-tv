---
change_id: s18-local-folder
title: "Films and photos from folders on disk the owner adds"
status: archived
outcome: completed
created: 2026-12-11
updated: 2026-12-19
archived_at: 2026-12-19T22:22:06Z
archive_commit: 2bef35b
sync: none
---

## Notes

A local-folder source in cast-tv: the owner adds folders on disk and casts their films (and photos) from a tab. Owner's decisions 2026-11-24 (roadmap S-17 block): separate change after Nextcloud; only folders the owner adds; browsable only from the window or localhost, never from the phone. Owner's request 2026-12-11: "oprócz Nextcloud chcę mieć możliwość wskazać folder na dysku - czyli kolejne źródło filmów".

2026-12-12: reopened 1.3 — was accepted at 5ac65554bbc2a1508dceac033da155b992febbb8; changed: castlib/api.py (impl review F3, F4)
2026-12-12: re-confirmed 1.3 — was accepted at 5ac65554bbc2a1508dceac033da155b992febbb8; accepted at 6dc2842546fc9b5fcbf53acf8abfd31f159f6959
2026-12-12: reopened 1.3 — was accepted at 6dc2842546fc9b5fcbf53acf8abfd31f159f6959; changed: castlib/api.py (Phase 2: the choose step)
2026-12-12: re-confirmed 1.3 — was accepted at 6dc2842546fc9b5fcbf53acf8abfd31f159f6959; accepted at 84f3d9cc1af22adef8411b8777912eef14ff645e
2026-12-12: reopened 3.2 — was accepted at c2e4a08c7c972c8ad5e75a23111dc447291bf85d; changed: README.md (the Five tabs bullet re-wrapped, b2fcceb; whitespace only)
2026-12-12: re-confirmed 3.2 — was accepted at c2e4a08c7c972c8ad5e75a23111dc447291bf85d; accepted at 0aeea038e62e1ed021cfde7b24a361d766cc4a56
2026-12-19: PR #124 was merged by rebase (main 6075aee): its 19 commits have new SHAs with identical patches and subjects; plan.md Progress, research.md, change.md, the review and the lesson "Look for a path in JSON text in its JSON form" rewritten; the review file keeps its old name (5858a59 -> cfa9cf5, f8bcc07 -> 5ac6555, ead4e89 -> 7148e60, cfc8962 -> 6dc2842, 8f97241 -> 727b388, 4140ff7 -> 84f3d9c, 2e57ccc -> b5d5540, b4ddd47 -> 84ac83e, dca2473 -> bfcbabd, 1f9ab2a -> c2e4a08, b4e7c98 -> bfc3264, 39d563d -> ecd72ca, 0c42883 -> 5568f69, ec9b2bd -> 2b1e569, b8d7ef6 -> b2fcceb, 688076e -> 0aeea03, a4a2d1d -> 4453444, 3f42c86 -> 89ef4da, cd3a4fb -> 6075aee)
