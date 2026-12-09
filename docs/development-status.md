# Development checkpoint

- Last owner-accepted PR: #178.
- Last owner-reported local test count: 524 passing.
- Release baseline: v1.3.0 (published 2026-12-09).
- Current milestone: IIIa.1, interface architecture (v1.4.0 target); IIIa complete.
- Roadmap: [phase-iii.md](phase-iii.md).
- Workflow: [development-workflow.md](development-workflow.md).

## Pending work

Feature issues #157, #158 and #159 accepted in local regression testing.

Issue #167 accepted at the automated regression level in PR #168 (477 local passes). Owner manually verified elective deferral (successful retry) and promotion. Correct-but-guessed supplementary answers were observed to revoke mastery without prompting for reinforcement; owner confirmed that behavior. PR #170 accepted with 485 passing locally; owner manually confirmed immediate Y/N shortcuts. Owner reports expiration/extension manual test passed and approves retaining mastery and history when restarting a timed examination. PR #171 accepted with 486 passing locally. Owner confirmed expiration, extension, untimed continuation, timed restart and exit/resume. Owner accepted repertoire coverage (Technician practiced 38% to 43%, exam coverage remained 100%). PR #172 accepted with 512 passing locally; owner manually confirmed the mastery progress colors. Owner manually confirmed show_active_mastery: true works in personal configuration. PR #173 accepted with 512 passing locally; documentation adds illustrative reinforcement schedules without changing defaults. PR #174 accepted with 513 local passes; its integration regression covers review families and retained history. Owner manually accepted review lineage, unfinished review resume, nested folding, historical integrity, focused mixer spacing and modal study-timer exclusion. PR #176 accepted with 513 local passes; owner verified signed packaging, clean installation, isolated upgrade (schema 20 to 21 with verified backup and retained history/mastery), draft preparation and manual publication. GitHub confirms published v1.3.0 and all five assets. Owner approved advancing #175 into IIIa.1 before IIIb, adding main-menu simplification and configurable appearance (palette, layout, spacing, preview, save/cancel, responsive fallback). Target v1.4.0; keep IIIb scope unchanged. Issue #169 is deferred to IIIc as a question-editor learner-history requirement, not a separate inspector or IIIa dependency.

PR #178 (#177) accepted: 524 local passes; both CI workflows passed. Owner approved atomic multi-file commits when practical, with sequential commits acceptable if needed.

Current proposed slice: #175 shared navigation-menu layout and renderer, opt-in from the existing main menu; centered ASCII frame, relaxed spacing when it fits, compact scrolling or tiny-terminal fallback, reverse-video selection and contextual description. Existing searchable data selectors and action semantics remain unchanged. No palette persistence, cascading panels, menu hierarchy changes or first-letter changes yet.

Next: owner review, merge and local test acceptance; manually inspect the framed main menu at normal and small terminal sizes. Then implement simplified hierarchy and stable selection/one-level return navigation using the shared renderer, followed by settings/palettes and letter navigation. Continue IIIa.1 through signed v1.4.0 before IIIb.


## Recovery

Resume from this checkpoint, the roadmap, current repository state and outstanding issues. Reconcile newer owner-reported acceptance before proceeding. Never infer local test acceptance from CI alone.
