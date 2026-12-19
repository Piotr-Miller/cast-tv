# Review follow-ups: s19-film-thumbnails

From `reviews/impl-review-phase-1-1e72289.md`, triaged 2026-12-20.

- **Phase 2, from F7.** Folders film tiles get a frame URL in Phase 2. Make them the way Nextcloud
  now does: build each page's tiles when the page is returned (not once in the folder snapshot),
  and add `&r=<n>` from `frames.retry_round("folders", key, version)` when it is above 0, so a
  film whose failed grab expired gets a new URL on any page. Test it on a continuation page.
