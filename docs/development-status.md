# Development checkpoint

- Last owner-accepted development regression baseline: #201.
- Last owner-reported local test count: 769 passing.
- Release baseline: v1.4.2 (owner-confirmed published; GitHub verified all five assets; 769 local passes). Preserve both published v1.4.1 and v1.4.2.
- Current milestone: IIIb, generalized examination architecture (#202); IIIa through IIIa.2 complete.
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

PR #186 and #187 accepted in combined local regression count of 655. Owner visually confirmed improved cascading stability. Horizontal Vim/arrow navigation and stable ancestor panels are implemented; first-letter cycling remains deferred.

PR #188 accepted with 660 local passes. Selective search complete.

PR #189 and #190 accepted at the combined local count of 695. Owner confirmed global quit works; final visual confirmation of modal overlay remains outstanding. Owner requests continuous line-drawing borders before release.

PR #191 accepted with 709 local passes. Continuous Unicode line drawing for framed navigation, cascade junctions and quit/reinforcement dialogs is implemented with encoding-based ASCII fallback. The original ten CI failures were corrected before owner acceptance. Owner observes remaining legacy leaf menu styles and agrees to proceed with v1.4.0 now; remaining interface consistency work is scheduled for IIIa.2 (v1.4.1 target) before IIIb. First-letter navigation remains deferred.

PR #192 merged, both CI workflows passed, owner reports local signed build complete, clean v1.4.0 installation and publication. GitHub confirms published v1.4.0 and all five assets. Isolated upgrade and remaining manual checks were not separately reported; publication confirms owner release approval, not individual test evidence.

Owner changed IIIa.2 target to v1.4.1 (corrective presentation work) before IIIb. Owner specifically identified Settings not cascading during v1.4.0 acceptance; deferred to this patch. PR #193 accepted with 718 local passes. Settings uses the real main-menu ancestry and child previews; manual appearance confirmation remains separate.

PR #194 accepted with 733 local passes; both Tests and Release packages CI passed. Shared framed non-navigation selectors preserve search, folding, record details, multiple selection and keyboard behavior. Manual terminal appearance confirmation remains separate.

PR #195 accepted with 747 local passes; both Tests and Release packages CI passed. Forms and literal text prompts share framed appearance, responsive scrolling and palette-aware quit overlays. Manual terminal verification remains separate.

Current slice: audit menu reports/notices/dialogs. All menu navigation, group membership/results/allocation reports, repertoire coverage, subset/examination lists, confirmation text prompts and Settings already use shared selection or input rendering. Single-Back notices now wrap and scroll their full text with shared palette/box glyphs. Standalone timed-expiration results use the same wrapped message frame, keeping duration input visible when space is constrained; existing E/U/R/Q/Esc behavior and session retention are unchanged. Menu quit already uses palette-aware framed overlay. Active-examination evaluation, help, pause, and reinforcement modal retain existing examination styling and behavior (reinforcement already uses shared box glyphs); no expansion of active examination redesign. CLI text/JSON/CSV reports and desktop figure windows remain separate.

Owner reports all repertoire coverage rows n/a and unselectable after #195 acceptance. Investigation: coverage only counts currently effective non-synthetic questions, and empty rows are deliberately disabled. Root cause of owner's zero eligible population is unverified; request same-database CLI coverage and pool status diagnostics. This slice replaces the all-disabled screen with an actionable notice, and adds end-to-end coverage menu regressions against temporary populated official-mode and empty/expired fixtures. Do not alter pool eligibility or learner evidence.

PR #196 merged; Tests CI on the exact head reported 761 passed, 3 skipped; Release packages CI passed. Owner reported 762 passed, 2 failed, both empty coverage notice assertions. The original test inspected raw draw calls including borders and padding; wrapping depends on the temporary database path. A path that splits the command across rows reproduces the fragile assertion. Corrective PR exercises deterministic split-command paths in regular and narrow terminal sizes, strips decorative borders and normalizes whitespace, and checks scrollable content. No application change. #196 initially not accepted; superseded by combined acceptance below.

PR #197 accepted with 766 local passes, both Tests and Release packages CI green; combined acceptance includes #196. Owner confirmed the empty repertoire originated in the isolated v1.4.0 acceptance shell with no installed pools. Normal pyenv environment reports 409 T, 423 G, 599 E (1431 total), 337 practiced and 921 allocated; totals reconcile. Coverage diagnostic blocker cleared; no application regression demonstrated. Retain improved empty-repertoire notice and regression tests. Owner's CLI result is not manual terminal acceptance.

PR #198 accepted at 766 local passes, both CI workflows green. Owner verified signed candidate distribution (8 files) and manually confirmed empty-repertoire notice. During clean-install review, owner observed all-disabled focused study options on a fresh official pool and existing active-examination quit behavior. No selection or learning regression: unseen questions are not weak/due. Current slice adds an explanatory notice and returns to coverage when no focused options exist; preserves focused choices when available. No learning/schema changes. Expected 769 local tests. Owner subsequently confirmed v1.4.1 was published and agreed to preserve its tag and assets rather than replace a published signed distribution. PR #201 now targets v1.4.2 with version/manifest updates and separate release notes; original v1.4.1 notes restored. Owner reported 766 passes again, consistent with the existing baseline, not acceptance of unmerged #201. After both CI workflows pass on the revised head, merge and verify expected 769 local passes, rebuild/sign v1.4.2 and verify clean installation and retained-data upgrade before publication. Full prior manual acceptance details were not separately reported. #199 results/inspection explicitly deferred to IIIb; #200 active examination exit consistency proposed for IIIb design; neither changes active examination behavior in v1.4.2. No tag/signing/publication by assistant.


PR #201 accepted: 769 local passes explicitly confirmed; both CI workflows passed, signed distribution verified (8 files), isolated v1.4.1 upgrade and focused-scope notice/return and retained history/appearance accepted. Owner published v1.4.2; GitHub confirms all five assets. Earlier clean-install/terminal checklist was not separately reported in full; publication is owner release approval. IIIa.2 complete.

IIIb #202: owner approved variable-count single-choice (including true/false) and multiple-selection operational handlers; architectural provision only for free-text, numeric tolerance, matching and ordering. Confidence separate from answer encoding, legacy CREG preserved. Current slice: additive schema 22 catalog of programs, program-scoped qualifications and arbitrarily nested subjects, read-only legacy pool scope projection, catalog query interface and migration regressions. Existing pool/question/session/attempt tables, snapshots and topic tags are untouched; no new pool ingestion or generic answer handling yet. Proposed structural choice: stable subject keys per program and immutable parent identity for this slice; labels and ordering may change; reparenting and mapping existing tags require later design. No new CLI/menu behavior. Expected 779 local passes. Next: review/merge/local acceptance, then generalized pool storage and selection identity while preserving radio defaults and old evidence. #199/#200 remain IIIb work.

## Recovery

Resume from this checkpoint, the roadmap, current repository state and outstanding issues. Reconcile newer owner-reported acceptance before proceeding. Never infer local test acceptance from CI alone.
