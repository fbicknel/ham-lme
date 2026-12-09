# Development checkpoint

- Last owner-accepted PR: #185.
- Last owner-reported local test count: 629 passing.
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

PR #183 merged; owner requested localized palette panels and correction of the basic ANSI blue. PR #184 accepted with 611 local passes, covering the combined appearance and palette work. Owner confirms terminal advertises 256 colors; corrected visual appearance still needs explicit manual confirmation. First-letter navigation and Q cycling deferred; preserve Vim-style keys.

PR #185 accepted with 629 local passes; owner says cascading menus look OK, requests ASCII lineage and full Vim/arrow horizontal movement.

PR #186 merged (expected 645 local tests, owner count not yet reported). Owner reports disruptive recentering during vertical navigation in cascading layout and requests stationary active panels, adjacent previews and visible deeper lineage with horizontal shifts on depth changes.

Current corrective slice: reserve a child slot sized from all available children independently of the highlighted row; keep the active panel stationary on vertical movement. Render the full ancestor chain when room permits, dropping oldest ancestors on narrow terminals and suppressing previews consistently if an active panel plus reserve cannot fit. Preserve current keyboard behavior and centered layout.

Next: owner review, merge, local test count and visual verification of stable cascading layout; then selective search and IIIa.1 acceptance/release. Last confirmed owner baseline remains #185 / 629 until newer local count is reported.


## Recovery

Resume from this checkpoint, the roadmap, current repository state and outstanding issues. Reconcile newer owner-reported acceptance before proceeding. Never infer local test acceptance from CI alone.
