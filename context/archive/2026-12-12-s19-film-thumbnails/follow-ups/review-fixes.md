# Review follow-ups: s19-film-thumbnails

From `reviews/impl-review-phase-1-1e72289.md`, triaged 2026-12-20.

- **Phase 2, from F7.** Folders film tiles get a frame URL in Phase 2. Make them the way Nextcloud
  now does: build each page's tiles when the page is returned (not once in the folder snapshot),
  and add `&r=<n>` from `frames.retry_round("folders", key, version)` when it is above 0, so a
  film whose failed grab expired gets a new URL on any page. Test it on a continuation page.

From the re-review round of the same report (Re-review 2), triaged 2026-12-20:

- **Phase 2, from F10.** Folders' `thumb_bytes` reads `frames.generation("folders")` before its
  own checks and passes it as `frame(..., generation=)`, so a request that passed its checks just
  before "Remove all folders" neither grabs nor leaves a failure. Test it the way
  `test_disconnect_between_check_and_grab` does for Nextcloud.
