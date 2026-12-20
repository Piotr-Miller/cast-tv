<!-- IMPL-REVIEW-REPORT -->
# Implementation Review: Film tiles with a frame cast-tv makes itself

- **Plan**: context/changes/s19-film-thumbnails/plan.md
- **Scope**: full
- **Session**: fresh
- **Base**: 8dee878a183fc15b61394c2797ab54d5ed6fe00b (merge-base)
- **Head**: a9b695dfb26744733f4644e081f87cc2d75059a1
- **Worktree**: excluded (clean)
- **Checks ran at**: a9b695dfb26744733f4644e081f87cc2d75059a1 (HEAD)
- **Manual acceptance**: 0 of 5 confirmed — pending: 1.5, 1.6, 2.3, 2.4, 3.2
- **Date**: 2026-12-20
- **Verdict**: APPROVED
- **Findings**: 0 critical, 0 warnings, 1 observation

## Verdicts

| Dimension | Verdict |
|-----------|---------|
| Plan Adherence | PASS |
| Scope Discipline | PASS |
| Safety & Quality | PASS |
| Architecture | PASS |
| Pattern Consistency | PASS |
| Success Criteria | PASS |

## Findings

### F1 — README's list of film types that get a frame leaves out 3GP and VOB

- **Severity**: 💡 OBSERVATION
- **Impact**: 🏃 LOW — quick decision; fix is obvious and narrowly scoped
- **Dimension**: Plan Adherence
- **Location**: README.md:271-272 (*Film thumbnails*)
- **Detail**: The README says "MOV, MP4, M4V, MKV, WebM, AVI, MPEG-TS, MPEG, WMV, FLV and OGV films get a frame; a film of another kind may keep the placeholder." `frames.FORMATS` also covers Nextcloud's `.3gp` (through the `mov` demuxer) and `.vob` (through `mpeg`). The comment above `FORMATS` (castlib/frames.py:46-48) and phase 2 review F5 both name them. A reader with 3GP phone films would expect a placeholder that does not appear. Row 3.2 is the owner reading these lines against what the window does.
- **Fix**: Add 3GP and VOB to the README sentence.
- **Decision**: FIXED — Fix, owner 2026-12-20 (Lead applies it): the README sentence now names 3GP and VOB, as `frames.FORMATS` covers them through `mov` and `mpeg`. Siblings: the plan and PRD name no list; reopened: none (3.2 is pending)

## Review Notes

- **Bookkeeping in diff**: context/changes/s19-film-thumbnails/change.md, context/changes/s19-film-thumbnails/plan.md, context/changes/s19-film-thumbnails/plan-brief.md, context/changes/s19-film-thumbnails/research.md, context/changes/s19-film-thumbnails/follow-ups/review-fixes.md, context/changes/s19-film-thumbnails/reviews/impl-review-phase-1-1e72289.md, context/changes/s19-film-thumbnails/reviews/impl-review-phase-2-5e2bf0e.md, context/changes/s19-film-thumbnails/reviews/plan-review.md, context/foundation/roadmap.md
- Lessons: 2 of 7 entries applied ("A ticked manual row needs a written observation", "Look for a path in JSON text in its JSON form"). No Manual row is ticked, so none is rubber-stamped.
- Phases 1 and 2 already had their own reviews (phase 1: three rounds, F1–F20; phase 2: two rounds, F1–F5). This full review re-read the shared code (`castlib/frames.py`, `api.py`, `app.py`, `relay.py`, both sources, UI) for interactions between phases. It also covered phase 2's F5 fix (59a6d51), which was triaged without a round of its own, and the Phase 3 documents. F5 holds: `FORMATS` gains `m4v,flv,ogg`, and `test_real_ffmpeg_frame` builds a raw `.m4v` and an `.flv`.
- Checks at a9b695d: `python -m pyflakes castlib tests` exit 0. `node --check castlib/ui/app.js` exit 0. `python -m pytest` exit 0: 867 passed, 15 skipped in 221 s. This machine has no ffmpeg, so `test_real_ffmpeg_frame` was among the skips; it passed with FFmpeg 9.0.2 at 07d8e28 (phase 2 review). CI `test` run 50640600349 on a9b695d passed on Ubuntu and Windows.
- Mutation check skipped: the project configures no mutation tool (`context/foundation/test-plan.md`, `pyproject.toml`).
- Minor, not a finding: a thumb request for a Nextcloud id that is in neither the LRU nor a kept snapshot now runs `_search` twice, once in `thumb_bytes` and once in `thumb()`. The UI only requests thumbnails for listed tiles, which are always in memory.
