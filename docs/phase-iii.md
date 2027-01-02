# Phase III — Generalized Test Foundry

Accepted development baseline: PR #263, 58 focused tests plus 15 subtests passing locally (last full #262, 1552 tests). Published release baseline: v1.4.2 (owner confirmed; GitHub verified five assets); IIIa through IIIa.2 complete.

The milestone sequence below is owner-approved. Detailed acceptance criteria are proposed planning criteria, subject to refinement before implementation.

| Phase | Milestone | Purpose |
| --- | --- | --- |
| IIIa | Learner-first experience | Complete, v1.3.0 |
| IIIa.1 | Interface architecture | Complete, v1.4.0 |
| IIIa.2 | Interface consistency | Complete, v1.4.2 |
| IIIb | Generalized examination architecture | Release candidate preparation; v1.5.0 provisional |
| IIIc | Instructional content and topics | Educational depth |
| IIId | Intelligent guided study | Product differentiation |
| IIIe | Multiple learners and administration | Broader use cases |
| IIIf | Product transition | Test Foundry release |

## IIIa — Learner-first experience (v1.3.0 target)

Simplify learner navigation and terminology without losing existing capabilities.
- #157: distinguish timed expiration from completion and exit; show results and continuation/resume guidance while retaining session identity. Resolve time-budget semantics before implementation.
- #158: show practiced and exam coverage percentages using distinct active questions; retain exact counts in detailed statistics; handle empty pools and avoid premature 100%.
- #159: group review histories under originating examinations, preserving lineage, historical evidence and resumability; resolve multi-generation lineage and review population semantics before implementation.
- Proposed acceptance: regression tests for each change, manual learner workflow verification, no loss of historical records.

- IIIa acceptance refinement: Repertoire Coverage offers scoped weak/due study actions. Keep actionable statistics limited to this screen for now.

- #167 (owner-approved): eliminate focused adaptive starvation through distinct scoped mixers, elective reinforcement after incorrect supplementary answers, and durable decisions. Resume IIIa manual acceptance after the implementation is accepted.

IIIa learner-workflow manual acceptance recorded in PRs #172–174; signed package, clean installation, isolated upgrade and published release accepted in PR #176. See [release checks](release-1.3.0.md).

## IIIa.1 — Interface architecture (v1.4.0 target)

Owner-approved follow-up before IIIb. Keep IIIb scope unchanged; deliver focused incremental PRs.

- #177 (accepted in PR #178): early release-draft and required-assets preflight, actionable CI/access diagnostics, regression tests, no automatic publication.
- #175: separate menu content, navigation, layout and palette; use a shared renderer, with centered framed navigation menus and compact searchable data selectors. Simplify main menu to New, Resume, Review, Repertoire coverage, Manage, Settings and Quit. Move fixed-subset start under New, maintenance under Manage.
- Dynamic menu entries may explicitly open a selector or read-only view with Right/l. Keep confirmation, saves and launches Enter-only. Show a separate continuation row and Back below the Learning qualification checkboxes. Preserve the checked set when returning from examination type selection.
- Restore selection by stable identity and unwind one menu level at a time. Selective search remains in scope: retain explicit filtering for record lists and potentially large reports, omit it on short fixed-choice menus, pool selection and summary/notice screens. Owner deferred first-letter cycling and Q-prefix cycling on 2026-12-09; preserve existing Vim-style keys and Q/Esc back behavior. Owner requires h/Left and l/Right for hierarchy navigation in addition to j/k and Up/Down, with connected line-drawing junctions between adjacent panels. Owner requires Unicode single-line boxes before release, with ASCII fallback for unsupported encodings. Owner requires stationary panels during vertical movement; reserve preview space and show the ancestor chain when width permits, with horizontal shifts on depth changes and predictable narrow-screen fallback. May revisit optional alphabetic navigation later.
- Settings: independent palette (classic blue/yellow, contemporary, midnight, monochrome/terminal-compatible fallback), centered/cascading layout and compact/relaxed spacing. Preview, explicit save/cancel, responsive small-terminal fallback, local persistence without discarding unrelated configuration or comments. Named color palettes must color the menu panel, not the whole terminal; use a black surrounding canvas with neutral guidance. Default palette/layout choices to be confirmed during design if needed.
- Owner-approved global menu quit: Ctrl-Q and :q confirm (default No), :q! bypasses confirmation. Keep text editing literal and active examination exit distinct. Scoped interactive terminal policy disables software flow control and VINTR, ignores SIGINT/USR1/USR2, preserves other signals and restores original state on normal/exceptional exit.
- Defer arbitrary themes, general learning-policy/examination-default editors, graphical UI and broad examination-screen redesign. Preserve all existing actions, CLI compatibility and learner evidence.
- Acceptance: focused renderer/navigation/settings regressions, owner terminal acceptance including small/resized terminals, keyboard behavior, persistence and all existing learner actions; signed v1.4.0 release verification before IIIa.2.

## IIIa.2 — Interface consistency (v1.4.1 and v1.4.2)

Scheduled after v1.4.0 and before IIIb following owner feedback on remaining legacy leaf menus (#175). Standardize fixed-choice menus, searchable/foldable/multi-select data selectors, forms, prompts, reports and notices on the shared presentation components. Preserve specialized controls and data density where appropriate; apply the selected palette, continuous borders, appropriate spacing, highlighting and responsive geometry consistently. Preserve backtracking, global quit, record identity and learner evidence. Settings must participate in actual main-menu ancestry and cascading picker previews, with draft appearance and Save/Cancel retained. Do not turn this into a broad redesign of the active examination screen or implement deferred first-letter cycling.

Settings integration accepted in #193 (718 local passes). Framed selectors accepted in #194 (733 local passes). Framed forms and literal text prompts accepted in #195 (747 local passes). Remaining reports/notices/dialogs audit and wrapped notices/standalone expiration results accepted in #196–197 (766 local passes). Empty-repertoire report traced to isolated shell without official pools, and normal CLI coverage confirmed. PR #198 accepted at 766 tests and initial signed build verified. Owner confirmed v1.4.1 publication. Current slice (#201): explanatory notice for empty focused study options found during clean-install acceptance. Release as v1.4.2, retaining the existing published v1.4.1 tag and assets. #201 accepted with 769 local passes, signed distribution and focused-scope/upgrade verification accepted, v1.4.2 published. IIIa.2 complete.

Acceptance: inventory and migrate remaining legacy menu surfaces, regression coverage for selection/editing/folding/search/resize/cancellation, owner terminal verification and signed v1.4.2 follow-up release acceptance. Keep IIIb scope unchanged.

## Learner interface work

[Focus, learning segments and Practice](learner-focus.md) records approved behavior and a proposed delivery sequence across guided study and examination architecture. Learn-o-Meter counts accepted in #262. Stored evidence accepted in #263. Learning display merged in #264. Red visibility, adjusted accuracy and rating transitions merged in #265–266. Dynamic Recommended selection is the next priority before Focus navigation. Owner approved an initial interval of eight, configurable through Settings. The opt-in Recommended Learning entry uses the live adaptive scheduler after #267. Verify the introduction interval and resume behavior before changing Focus navigation.

## IIIb — Generalized examination architecture

Proposed scope: decouple amateur-radio-specific assumptions from the examination engine; support generalized pools, import adapters, answer inputs and command namespaces.
Proposed acceptance: demonstrate a non-radio pool alongside existing pools without regressions or data loss.

#202 governs IIIb. Owner-approved answer scope: variable-count single-choice (including true/false) and multiple-selection; architectural extension points for free-text, numeric tolerance, matching and ordering, with confidence separate from answer representation and legacy CREG retained. Schema 22 catalog accepted (#203, 779 passes). Schema 23 pool scope, provider identity and shared membership accepted (#204, 794 passes). Scoped study selection and coverage APIs accepted in #205/#206 (804 passes). Deterministic regression policy accepted in #207 (807 passes). Source-owned ingestion, schema 24 independent qualification assignments and lifecycle/reconciliation accepted in #208 (832 passes). Persistent private staged acquisition and local adapter entry point accepted in #210 (843 passes). Known source registry and remote adapter transport accepted in #211 (871 passes). Schema 25 program scope configuration accepted in #212 (891 passes). Schema 26 scoped Learning sessions and immutable scope inheritance accepted in #213 (904 passes). Typed scoring and separate CREG composition accepted in #214 (953 passes). Schema 27 typed source content and presentation model accepted in #215 (973 passes). Schema 28 mixed-format Learning sessions and typed attempts accepted in #216 (987 passes). Typed terminal entry and evaluation accepted in #217 (1014 passes). Program-aware Settings and Learning navigation accepted in #218 (1033 passes). Administration catalog and source assignment workflows accepted in #219 (1051 passes). Administrative staged acquisition (#220), structured report presentation (#221), and CSV import help/optional desktop file chooser (#222) included in #222 owner acceptance (1110 passes). Non-radio demo (#223), CSV diagnostics (#224) and secure development policy/qualification UX (#225) accepted cumulatively at 1169 local passes. Schema 29 Practice definitions accepted #226 (1206 local tests). Schema 30 Practice evidence accepted #227 (1230 local tests). Practice launch and local time limits accepted #228 (1254 local passes). Administrative Practice authoring accepted #229 (1280 local passes). Learner Practice delivery accepted #230 (1309 local passes). Practice review/lifecycle accepted #231 (1327); import, candidate, terminal and resource hardening accepted #232–235 (1426 local passes). Source-constrained Practice profiles accepted #236 (1448 local passes). Shared completed results and read-only inspection accepted #237 (1462 local passes). Learning exit commands accepted #239 (1488 local passes). Direct schema upgrade accepted #240 (1491 local passes). Investigate QTI before public exchange design. Deferred #209: include applicable 1EdTech IPR and Distribution Notice when adopting LTI Assessment Tools; do not modify LICENSE prematurely. Subject classifications are separate from qualifications and support arbitrary depth. Existing flat topic tags are not silently converted into a hierarchy.

Owner-approved scope decisions (#202): acquire programs with single-qualification study by default, optionally enable multi-qualification study; subsequent configuration edits suffice, no special compatibility menu. Preserve existing radio T/G/E multi-select. Settings persists active program; multiple programs coexist in one learner DB with historical access across programs. Source assignments alone determine qualification membership; explicitly shared exact question revisions share mastery, retention and attempt evidence, count toward each qualification's coverage, and appear once in the combined eligible population without inflated weight. Materially revised questions retain distinct revision identities; formal simulations obey provider profiles independently of mastery. Do not infer identity from similar wording or topics.

- #199 (owner-approved): shared examination results dashboard at completion and later read-only inspection of retained exams, with question drill-down and access to associated instructional material as available; coordinate IIIc integration. No retake or mutation on inspection.
- #200 uses explicit Learning checkpoints, synonymous quit spellings and separate JSON export. See the user guide. Destination safety checks apply now. Named terminal exports and general overwrite controls remain Phase V (#238).

### IIIb acceptance status — 2026-12-21

| Area | Evidence | Remaining work |
| --- | --- | --- |
| Practice population | Fixed, uniform and administrator-defined source quotas (#236) | Source history accepted in #245; manual Practice checks accepted 2026-12-21. Within-source blueprints move to [IIIe](#iiie--multiple-learners-and-administration) under [#246](https://github.com/fbicknel/ham-lme/issues/246). |
| Learning results and exit | #237, #239 and Linux terminal regression #242 | Owner confirmed remaining Practice checks and previously confirmed Learning checkpoint/resume/resize. Confirm any outstanding precise visual exit-dialog check during candidate acceptance. |
| Database and packaging | Direct migration #240, installed upgrade #241 and artifact comparison #244 | Repeat on the eventual release candidate. |
| Security | [Review record](security-review.md), including export protections #243 | Pre-release scoped review recorded at #257; repeat on candidate before signing. |

**Scope decision.** Keep IIIb selection unchanged. Source quotas constrain where questions come from. They cannot guarantee the mix of concepts within a source. Provider-specific subgroup distributions are outside IIIb acceptance. The target version remains provisional pending owner review.

### Direct upgrade acceptance

Run `pytest -q tests/test_iiib_upgrade.py` for the schema 21 upgrade scenarios. The fixtures use the first 21 migrations and current legacy-compatible writers with synthetic radio data. Both default and WAL journal cases compare retained evidence against the pre-upgrade database and its backup. A separate case injects a final SQL failure and retries. This checks schema compatibility. Package CI additionally runs tests/wheel_upgrade.py in a fresh virtual environment. It installs the pinned v1.4.2 source, records synthetic completed and unfinished sittings, force-installs the candidate wheel even when package versions coincide, then runs the installed init command twice. The probe checks a single schema 21 backup, retained results and continued answering. This uses a build from the tagged commit, not a downloaded release binary. Installed upgrade accepted #241 (1491 local passes).

### Terminal acceptance

Run `pytest -q tests/test_iiib_terminal.py` on Linux. The suite also exercises both immediate discard spellings during timed adaptive Review, including a programmatic resize and resumption with the same presentation. A child process renders real curses windows on a private pseudo-terminal with synthetic data. Input comes from the curses queue. This checks window contents and terminal restoration, leaving actual keyboard delivery, appearance and resizing for owner review.

From the repository root in the Python 3.13 development environment, run `python scripts/iiib_acceptance.py`. The launcher runs the checkout with private temporary data, configuration, cache and working directory. It does not install anything. Use an ordinary desktop terminal so that the figure viewer preflight can run. Use only the supplied synthetic exercises. The launcher does not sandbox files you explicitly select.

Every invocation creates a fresh database. **Review examination** lists completed exams only. Choose either starting point.

- For Review alone, run `python scripts/iiib_acceptance.py --review`. Learning check starts completed with a score of 4/5.
- With the default command, Review starts empty. Choose **Resume examination → Learning check**. Leave study minutes blank. Four of five questions are answered, including one deliberate miss. Submit the last answer with confidence C. Expect 4/5 if correct or 3/5 otherwise. This ends the original exam. Press Esc from Results to return to the menu.

- The save and discard checks start in a **new Review sitting**. Choose the entire population so there are multiple questions. Leave the menu with Ctrl-Q and Y when testing application exit. At the launcher's separate prompt, type **y** to reopen the same test data. Enter or **n** removes the temporary directory. Record any observations before leaving.
- Under **Practice Exams → Take Practice Exam**, choose **Practice check**. The results should show the reference **IIIb synthetic check**, source **ncvec:T** and three questions. The synthetic source has a single publication. The publication-change check requires a separate disposable source, and automated coverage is in tests/test_practice_profile.py.

Run these checks against the disposable data.

- Finish a Learning exam with a wrong answer. Check dashboard centering and readability. In answer review, verify the side margins and confirm that the missed selection and correct answer are distinct in Terminal default and Monochrome. For conventional Learning expect a short mastery explanation and no adaptive marker row. Then inspect the missed question and compare the selection and correct answer. Reopen the same sitting through Inspect completed examinations. Confirm no new sitting appears.
- Select **Review examination → Learning check → Entire original population** and enter **5** for study minutes. Answer the first question of this new Review. At the second question’s answer prompt, type `:w` and press Enter. Note the question and choice order, then answer it. Cancel `:quit` with N and Ctrl-Q with Enter. Confirm the question and timer are intact. Resize below 64 by 12 and restore. Type `:q!` and resume. Only the first answer should remain. Confirm the question and choice order match what you noted. The new time budget applies to this invocation.
- Resume that sitting, submit an answer and use `:wq`. Verify both answers on the next resume. Press Ctrl-Q. Only [N] Cancel should be highlighted. Shrink the terminal to 30 columns by 8 rows, restore it and check the highlight again. Enter cancels. Repeat Ctrl-Q and confirm Y exits the application. At the launcher prompt choose y to keep the same data.
- Complete a Practice sitting. Check results history, question filters and answer labels in both palettes. Before answering, try `:w` and `:wq` with Enter. Both should leave the same Practice question unanswered. After completion, switch from Incorrect only to All questions via Esc and inspect a missed answer.

Record terminal dimensions, palette and any unexpected behavior. Owner confirmed all remaining Practice checks after #257 (1546 local passes). See the development checkpoint for prior Learning manual results; exact outstanding visual confirmation, if any, remains separate. The candidate checklist is [release-1.5.0.md](release-1.5.0.md). No release clearance until signed packaging, clean installation and isolated upgrade are accepted.

### Consolidated owner-approved source and examination design (#202)

Sources are independently acquired and optionally assigned to qualifications; multiple sources, including across domains, may contribute to a local qualification. Source divisibility is fixed at import (default false). Whole-source assignments follow the eligible publication; divisible subsets follow confirmed successor identities, exclude retired/archived questions, retain deprecated questions, and require separate include/leave-out decisions for newly introduced identities. Unexplained disappearance requires reconciliation. Preserve exact revision evidence, provenance and historical instructional links; no inferred identity by wording or invented provider endorsement. Keep NCVEC compatibility. Built-in source discovery, local and configured remote imports and staged review/commit use adapters; no centralized distribution service. Investigate QTI 3.x before defining a public exchange profile; no conformance claim.

Examination categories: Learning (CREG, conventional/adaptive study), Practice Exams (separate persisted history and learner menu, no CREG; administrator-defined fixed or generated populations, configurable overrides and shuffling; incorrect answers contribute weak evidence), and future Official Exams (controlled, possibly timed and proctored, no learning assistance). Owner-approved evidence policy: incorrect practice answers revoke/reset mastery and penalize retention; correct preserve existing mastery, may strengthen retention for mastered questions under spacing rules, but do not establish mastery, advance reinforcement or close a failure episode. No manufactured confidence. Administrator functions separate from learner navigation; source, qualification, exam and security/role administration boundaries should be extensible. RBAC/authentication enforcement and official delivery remain Phase IV/V, including scoring, result release and certification policies. Do not conflate practice with official certification.

Practice source profiles use one qualification and exact quotas from disjoint eligible source sets. Results show the publications sampled at launch. To check manually, finish a source-profile sitting, update a source publication and reopen the prior sitting. Its revision and question counts must remain unchanged. An administrator reference alone cannot establish fidelity to a provider's domain or subgroup distribution.

## IIIc — Instructional content and topics

Start authoring work with the [CSV and answer design decisions](answer-authoring.md). Preserve the existing importer. Prioritize grouped choice records before adding numeric and text responses. The proposed sequence leaves IIIb acceptance unchanged.

For [#246](https://github.com/fbicknel/ham-lme/issues/246), support explicit subject, topic and concept classifications. Distinct questions can test the same concept without sharing question identity or mastery.

Owner-approved deferred feature: full-text question search. Issue #169: show learner history, mastery and retention within the question editor; no standalone inspector or special read-only mode required. Viewing must not mutate evidence; question edits require explicit save. Revisit access permissions in IIIe.

Proposed scope: question authoring, instructional associations, topic navigation and reconciliation across pool revisions.
Proposed acceptance: demonstrate authoring/import, topic-based learning and preservation or explicit reconciliation of associations on revision.

## IIId — Intelligent guided study

Use concept coverage alongside question coverage for guided study. For example, seeing one of ten questions in each of five concepts can give 5/5 concepts encountered and 5/50 questions encountered. Neither count establishes mastery.

Proposed scope: use learner evidence, retention and topic weaknesses to guide study.
Proposed acceptance: explainable recommendations and reproducible tests of selection behavior, with existing study modes retained.

## IIIe — Multiple learners and administration

Consider [composite questions](answer-authoring.md) when defining how blueprint quotas count related items. Composite delivery remains deferred.

**Mandatory examination blueprints** ([#246](https://github.com/fbicknel/ham-lme/issues/246)). Educators and exam administrators define examination length, exact or minimum and maximum group counts, and mutually exclusive questions. Validate feasibility before generation and check each generated exam against the blueprint. Report unmet constraints explicitly. Leave ordinary Learning free to repeat related questions.

Proposed acceptance example — draw exactly one resistor question and one question from each of four other required topics. Verify the distribution across controlled draws. Removing every eligible question in one required topic must prevent generation even if the overall pool is large enough. Decide how a question assigned to several groups earns quota credit before implementation. A shared question still appears only once.

Proposed scope: separate learner histories and support teacher/administrator workflows and examination policies.
Proposed acceptance: verify learner isolation, authorization and policy enforcement.

## IIIf — Product transition

Proposed scope: branding, packaging, migration and documentation for Test Foundry (v2.0.0 target).
Proposed acceptance: tested upgrade from ham-lme, preserved learner data, release and installation verification.

## Later Phase III UI usability recap

Selective search and #175 navigation improvements are now in IIIa.1. Other opportunities for actionable statistics remain deferred; do not make every statistic an action.

## Cross-cutting requirements

Preserve existing functionality and data; maintain accessible presentation, including color choices. Deliver incremental, tested PRs. See development-workflow.md and development-status.md.


Deferred future design and research (not IIIb scope): [#258](https://github.com/fbicknel/ham-lme/issues/258) records the owner’s priorities for persistent study collections, content sharing, graphical UI, evidence-driven retention and finite-budget study scheduling, plus nonblocking Practice and dialog presentation refinements. Resolve learner-facing organizational model before a substantial graphical frontend redesign.
