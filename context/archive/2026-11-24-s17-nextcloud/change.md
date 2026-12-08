---
change_id: s17-nextcloud
title: "Cast photos and videos from a Nextcloud server"
status: archived
outcome: completed
created: 2026-11-24
updated: 2026-12-08
archived_at: 2026-12-08T21:42:31Z
archive_commit: 3c864e4
sync: none
---

## Notes

cast photos and videos from a Nextcloud server: sign in with Login Flow v2 (no copied secrets), browse folders over WebDAV, cast like OneDrive. Owner decisions 2026-11-24: Nextcloud and the local-folder source are two separate changes, Nextcloud first; the local-folder change (later, s18) will allow only folders the owner adds, browsable only from the window or localhost, never from the phone.

2026-11-24: owner decision — fix every finding of reviews/impl-review-2253d5d.md (F1 Fix A); the Disconnect order is forget, then revoke; plan.md Definitions, Disconnect row.
2026-11-25: owner decision — Nextcloud films are downloaded before casting (OM films stall through the relay on Wi-Fi); plan.md Phase 5, row 3.9 n/a.
2026-11-25: reopened 4.2 — was accepted at b683e0584ea614a88c6ba361bd785fa59344f85c; changed: README.md, context/foundation/prd.md
2026-12-08: PR #117 was merged by rebase (main 747a8fe): its 25 commits have new SHAs with identical trees and subjects; plan.md Progress, research.md, change.md, the reviews and temp_steps.md rewritten; the review files keep their old names (e931d9e -> 66ca9be, d57ddf6 -> 99549dc, 92b1fc3 -> aa9083d, 4b5e5db -> 12742a0, ec4a751 -> 13d63b1, b0eb20a -> 6b10848, cbd7233 -> 609779b, 2253d5d -> 4cb6da7, 12823bd -> 288fc5b, 907f31c -> b683e05, c91adba -> 5502433, 9f962ab -> 38cd658, 569da31 -> 26b48d1, 79f6f11 -> 96ee207, 4b772e1 -> 5f3b5b9, 9e318a6 -> 95c52e4, b6dd366 -> 790a6c8, be336cb -> 1677f38, 05db278 -> 1fc2b6e, 1a886fa -> 413b16b, 3bc8882 -> 883015d, 2f81ea0 -> 61e65cf, afaecb8 -> ce418b2, 2233ef7 -> d070e70, 8f77374 -> 747a8fe)
