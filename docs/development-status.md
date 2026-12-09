# Development checkpoint

- Last owner-accepted PR: #182.
- Last owner-reported local test count: 580 passing.
- Release baseline: v1.3.0 (published 2026-12-09).
- Current milestone: IIIa.1, interface architecture (v1.4.0 target); IIIa complete.
- Roadmap: [phase-iii.md](phase-iii.md).
- Workflow: [development-workflow.md](development-workflow.md).

## Pending work

Feature issues #157, #158 and #159 accepted in local regression testing.

Issue #167 accepted at the automated regression level in PR #168 (477 local passes). Owner manually verified elective deferral (successful retry) and promotion. Correct-but-guessed supplementary answers were observed to revoke mastery without prompting for reinforcement; owner confirmed that behavior. PR #170 accepted with 485 passing locally; owner manually confirmed immediate Y/N shortcuts. Owner reports expiration/extension manual test passed and approves retaining mastery and history when restarting a timed examination. PR #171 accepted with 486 passing locally. Owner confirmed expiration, extension, untimed continuation, timed restart and exit/resume. Owner accepted repertoire coverage (Technician practiced 38% to 43%, exam coverage remained 100%). PR #172 accepted with 512 passing locally; owner manually confirmed the mastery progress colors. Owner manually confirmed show_active_mastery: true works in personal configuration. PR #173 accepted with 512 passing locally; documentation adds illustrative reinforcement schedules without changing defaults. PR #174 accepted with 513 local passes; its integration regression covers review families and retained history. Owner manually accepted review lineage, unfinished review resume, nested folding, historical integrity, focused mixer spacing and modal study-timer exclusion. PR #176 accepted with 513 local passes; owner verified signed packaging, clean installation, isolated upgrade (schema 20 to 21 with verified backup and retained history/mastery), draft preparation and manual publication. GitHub confirms published v1.3.0 and all five assets. Owner approved advancing #175 into IIIa.1 before IIIb, adding main-menu simplification and configurable appearance (palette, layout, spacing, preview, save/cancel, responsive fallback). Target v1.4.0; keep IIIb scope unchanged. Issue #169 is deferred to IIIc as a question-editor learner-history requirement, not a separate inspector or IIIa dependency.

PR #178 (#177) accepted: 524 local passes; both CI workflows passed. Owner approved atomic multi-file commits when practical, with sequential commits acceptable if needed.

PR #179 accepted with 540 local passes; shared centered navigation renderer, adaptive spacing and compact fallback landed in one atomic commit. Owner manual terminal appearance/resize confirmation remains outstanding.

PR #180 accepted with 559 local passes; simplified main menu, stable-key navigation stack and selection restoration landed. Settings will appear with working controls. Manual terminal acceptance remains outstanding.

PR #181 accepted with 567 local passes; staged learner workflows retain prior choices on one-level backtracking.

PR #182 accepted with 580 local passes; management, coverage and subset/export nested navigation audit implemented.

PR #183 merged; owner visually tested palette selection and requested that named palette colors be limited to the menu panel, with a black surrounding canvas. Local test count has not yet been reported for #183; retain #182 / 580 as the last confirmed test baseline.

Current corrective slice: separate canvas and panel color roles; use black canvas and neutral footer for named palettes while preserving terminal-default/monochrome behavior and fallback. Use extended dark-blue and pale-yellow indices for Classic on 256-color terminals in response to owner feedback that the ANSI blue appeared sky blue. Retain basic-color fallback, appearance preferences and explicit Save/Cancel. Add regression coverage for colored panel boundaries and insufficient color-pair capacity. Owner also explicitly deferred first-letter navigation and Q cycling (preserve Vim-style keys).

Next: owner review, merge, local test count and visual confirmation of localized palettes. Then implement cascading layout and selective search, followed by manual acceptance and signed v1.4.0 before IIIb.


## Recovery

Resume from this checkpoint, the roadmap, current repository state and outstanding issues. Reconcile newer owner-reported acceptance before proceeding. Never infer local test acceptance from CI alone.
