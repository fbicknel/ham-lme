# Development roadmap

Phase I is complete: v1.0.0 is published and acceptance-tested. Phase IIa implementation and functional acceptance are complete; v1.1.0 is published. Later phases are planned scope, not release commitments.

## Scope control

Resolve dependencies, acceptance criteria, migration requirements and scheduling before implementing individual items. Preserve Phase I behavior and learner data unless an explicitly agreed change requires otherwise.

## Phase IIa: Application usability and interaction

### In-app Help and About

Provide contextual Help accessible from the examination interface using `h`. Help temporarily replaces the evaluation pane, respecting the configured active-pane orientation.

Include an About section showing the application name, installed package version, license and project URL. Document available keyboard commands and CREG confidence codes.

Esc dismisses Help and restores the previous display, preserving partial answer entry, scroll positions and examination state. Exclude time spent in Help from response latency.

Resolve key handling during command entry and paused states before implementation.

### Examination pause

Space pauses the examination and response timer immediately. Conceal both panes and display the application name and `Press Esc to resume` together at a new, in-bounds location every five seconds.

Ignore other keys while paused. Esc restores partial answer entry, scroll positions and examination state. Exclude paused duration from response latency.

Consider response latency as a factor in mastery scoring only in Phase IIb or III, after studying question complexity and timing validity.

### Active-question mastery visibility

Provide a temporary toggle for active-question mastery visibility without modifying persistent configuration. Initialize visibility according to the configured preference.

The keyboard assignment remains open. Ctrl-M is not reserved.

Momentary activation, whereby mastery information is displayed only while a key is depressed, is deferred to a future enhancement using capable terminal protocols. Eventually, support both toggle and momentary activation as configurable behaviors, with toggle activation available as a compatibility fallback.

### Figure window management

The minimum implementation requirements are:

- Close all application-owned figure windows upon examination exit, including exit from the completion screen.
- Provide a keyboard command to dismiss figure windows manually (Ctrl-F proposed).

Retain figure windows during an examination by default.

Configurable automatic dismissal when the associated question leaves the evaluation pane is desirable but secondary to reliable exit cleanup.

Application-controlled viewer ownership may be necessary to implement reliable window management.

### CLI output and question history

Default applicable reporting and administrative commands to human-readable output. Offer `--json`, preserving existing structured output, with valid JSON on stdout and diagnostics on stderr.

Display lifetime question history as correct responses over total presentations, accompanied by a rounded correctness percentage, independently of mastery.

Example: `History: 5/6 correct (83%)`.

### Session naming and management

Provide named sessions and interactive management of retained examinations. Finalize operations and acceptance criteria before implementation.

### II-05: Interactive examination selector and study profiles

Provide interactive startup selection of pools and study options without requiring CLI arguments. Support focused mode and named, persistent configurations so learners can resume familiar study arrangements. Retain CLI access for automation and users who prefer it.

Use a common selector for pools, saved profiles and existing sessions, including resume, review and outstanding-question review. Preserve CLI access.

### Implementation sequence

1. Help and About.
2. Examination pause and response timing.
3. Active-question mastery visibility toggle.
4. Session naming and management.
5. Interactive examination selector.
6. Figure window management.
7. CLI output and question history.

## Phase IIb: Learning and mastery enhancements

### Examination reporting and visual history

Report conventional accuracy and adaptive initial population, total answered presentations, additional presentations, mastery efficiency (initial population / answered presentations for fully mastered examinations), entry versus new mastery, deferrals and timing. Avoid efficiency scores for incomplete examinations. Preserve History as global retained correctness for the exact question revision. Show chronological correctness using `|` for correct and `.` for incorrect, up to the most recent 20 responses subject to pane width, with `__` marking omitted earlier history. Numerical counts remain lifetime totals. Explain cycle failures, resets, levels and spacing in Help; retain Cycle and Reinforcing terminology and use Deferred instead of Cycle exhausted.


### IIb-01a: Timing integrity

Space or Esc resumes a paused examination. Configure `timing.idle_timeout_seconds` (default 120, zero disables). Automatic pause excludes paused time and marks the attempt interrupted; historical timings remain unknown. Diagnostic exports include timing quality. Timing does not affect mastery yet. System suspension and other interruption detection remain future work.

### IIb-01b: Retention evidence

Read retained attempts by exact question revision in insertion order using
`retention.history`. Existing UTC answer timestamps, correctness, confidence,
latency, timing quality and adaptive transition outcomes are sufficient for
this foundation. Conventional attempts have no adaptive transition; a
qualifying answer is not necessarily a mastery confirmation. No redundant
timestamp projection or migration is introduced. Deletion and rollback
automatically remove discarded evidence from subsequent reads. Adaptive
transition outcomes reflect reconciled history, not immutable original events.
The retention anchor and decay policy remain separate decisions.

### II-03: Mastery retention and decay

Mastery is not permanent. Preserve the distinction between mastery acquisition and retention. Record sufficient per-learner, per-question timestamps and history to determine when reinforcement is due; verify the existing schema before adding fields.

Make decay or review intervals configurable. A mastered question should become eligible for review as retention declines (potentially using a configurable half-life). The precise decay model and consequences of a failed review remain open design decisions. Preserve historical mastery rather than silently erasing it.

### II-04: Focused mode and demonstration

Allow learners to focus on one or more complete pools (e.g., Technician before General) or a fixed subset, including randomly selected subsets (e.g., ten questions). Retain subset membership across sessions so progress is meaningful. Exclude mastered questions until reinforcement is due. When all selected questions are mastered, show a completion message.

Provide a demonstration using five questions that illustrates reinforcement back-off, the disappearance of mastered questions, completion, and simulated elapsed time (day, week, month, etc.) causing questions to become eligible again. Simulation should not corrupt real learning history or depend on changing the system clock.

### Historical difficulty selection

Use retained answer history to favor historically difficult questions both in initial population selection and mastered spacing filler selection.

Keep historical difficulty separate from mastery and time-based decay. Weighting, recency and randomness remain open design decisions.

### II-06: Visual mastery indicator and configurable levels

Show a compact visual indicator in the quiz interface, preferably a circular segmented device progressing from empty through red and yellow to green at full mastery. Whether to display it before answering, after answering, or both remains open. Include a readable numeric or textual equivalent for terminal and accessibility constraints.

Derive the number of segments from the pool's configured reinforcement/back-off sequence (e.g., 1, 2, 4, 8). Do not hard-code four levels. Initially all questions in a pool share the same sequence; per-question customization is a possible later extension. Simple topics may need three levels, complex topics five or six; sixteen is a suggested practical upper bound, not a finalized validation rule.

Preserve the agreed learning semantics: a correct, confident first attempt earns immediate mastery. An initial failed examination establishes the starting point of the reinforcement cycle, not the first earned mastery level. Subsequent reinforcement advances mastery according to the applicable rules. Confirm exact transition rules against Phase I before implementation.

The visual indicator must convey the full meaning of textual mastery feedback, including progression, cycle budget, transitions, revocation, deferral, spacing and answer history. Preserve text presentation as a CLI option. Individual active-question feedback remains opt-in to avoid influencing confidence assessment.

### II-02: Instructional material foundation

Implement independently revisioned instructional material, associations, provider-neutral exchange, local review and pre/post-answer access as specified in [instructional material design](instructional-material.md). Preserve official question integrity. Question authoring and custom pool assembly are deferred to early Phase III.

### Response latency investigation

Investigate validity and complexity effects before considering latency as a mastery criterion.

## Phase III: Generalization into Test Foundry

Preserve platform-neutral examination and figure management interfaces. Desktop
rendering, terminal UI and installation are replaceable platform adapters.
Evaluate Windows, macOS, mobile and web frontends separately; current Linux
support does not imply certification on other platforms.

### Learner-first experience and progressive disclosure (early Phase III)

Design around learner objectives rather than implementation algorithms. Test Foundry should be simple to use without being simplistic in its capabilities. Preserve advanced controls and CLI functionality, but reveal complexity only as needed. These commitments do not expand Phase II scope.

- **Learner-oriented main menu (early):** Study; Refresh my memory; Practice difficult questions; Take a practice test; Continue studying; View my progress; Advanced options. Use plain-language descriptions and sensible defaults. Move examination/group management and specialist controls behind advanced options. Preserve access to existing functionality.
- **Learner progress dashboard (early):** Show practiced material, mastered material, mastery not yet due for review, questions due, questions not yet practiced, recent conventional practice scores and a suggested next step. Distinguish actual practice from allocated examination coverage; do not imply guaranteed recall or exam readiness. Scope metrics to the selected current repertoire and learner. Exact presentation and recommendation rules remain to be designed.
- **Documentation architecture (Phase III foundation):** Getting Started (approximately five minutes, ordinary learner, minimal terminology); User Guide (study workflows, groups, targeted practice and customization); Technical Reference (algorithms, configuration, analytics, architecture). Maintain these layers as features evolve. Begin with the learner's goals: learn, remember, pass. Keep instructions aligned with implemented behavior.

### Intelligent guided study (mid-to-late Phase III)

A learner selects Study and indicates available time; Test Foundry recommends or assembles an appropriate session balancing new material, overdue reviews, weak questions and recent reinforcement. Hide algorithmic choices by default while retaining advanced manual controls. Avoid starvation of either new material or overdue reviews, preserve reinforcement spacing and time-budget/resume semantics, and validate the balancing policy before adoption. This is a key product differentiator; exact policy and interaction design remain open.

### II-01: Generalized examination support

Expand beyond amateur radio to other examination and practice pools (e.g., CISSP). YAML configuration should identify question sources and appropriate import adapters. Source-specific parsing may be necessary; avoid assuming a universal format. Distinguish official examination pools from third-party practice questions and respect source licensing and access restrictions.

### Input namespaces

Question-defined answer labels may collide with printable commands (m, h, q). Separate answer input from command dispatch, preserve shortcuts only when unambiguous, and support numeric and free-text responses. Exact key assignments remain open.

### Question authoring, generalized editor and adapters (early Phase III)

Design question CRUD, custom pool assembly, immutable revisions and source namespaces alongside generalized examination support. Keep official pools separate from privately authored questions. Distinguish source provenance from review status (unreviewed, independently reviewed, vetted/approved); approval does not confer official status. Define eligibility, validation, revision semantics and review authority before implementation. Extend instructional exchange to generalized formats.

### Multiple learners

Separate shared question content from learner-specific progress, mastery and study history, including teacher use cases.

### Topic-based study guidance

Use question-topic associations and retained learning history to identify concepts needing study.

### Accessible colors

Allow configurable semantic colors for evaluation borders, answer letters and mastery indicators, accepting named colors and quoted hexadecimal RGB values (`#BB00CC`).

Respect terminal capabilities, approximate unsupported colors, support monochrome and retain non-color correctness cues.

### Rebranding and migration

Transition to Test Foundry when generalized functionality is ready; preserve existing learner data and consider CLI compatibility.

## Phase IV: Collaborative instructional content ecosystem

Consider optional Vim navigation mode with an Obsidian-style competency challenge: ask how to write the current file and exit Vim, accepting legitimate equivalents such as :wq, :x or ZZ. Standard keyboard navigation remains the default; exact challenge and configuration design deferred.

Develop distributed review work packages, volunteer review and correction workflows, public review website, contributor governance, publication and distribution, and error reporting and withdrawal. See [instructional material design](instructional-material.md). Small-scale human review may begin in IIb without public infrastructure.


### IIb-01g–01j: focused study and presentation

Focused adaptive exams select weak (reinforcing/deferred), due (currently
mastered with expired review deadline), or their union. Selection uses weighted draws. No unrelated initial questions
pad a short population. Empty focused populations exit normally. Session
reviews use the original initial population, current evidence, and new source
lineage; original population members may serve as reinforcement fillers.
Menus will show counts and disable empty choices. Resume remains unchanged.

Visual response history (IIb-01i): ASCII vertical bar means correct, dot
means incorrect, and two underscores mean earlier history omitted. Show
oldest to newest, at most the latest 20 retained responses, constrained by
pane width. Numeric correctness statistics cover all retained responses for
the exact revision across sessions, independent of confidence and mastery
qualification. Document in Help. No schema changes. Example:

```
History: .||.|||| 6/8 correct (75%)
History: __||.||||||||.|||||||| 87/100 correct (87%)
```

Time-limited study is deferred until after retention integration.

### IIb-01j: Weighted selection

Replace strict focused priority with weighted draws without replacement. Regular, weak and due defaults are 1, 2 and 3; due weight increases with elapsed/interval, capped at 5 times base due weight. The legacy outstanding_percent quota is retired; old configuration keys are accepted with a deprecation warning and ignored. Reinforcement spacing remains mandatory. Conventional selection is uniform and retains evidence. Draw order is preserved; no post-selection shuffle.

### IIb-01k–01m: Engineering analytics

Record selection opportunities and effective weights (01k), add read-only text/CSV analytics (01l), and isolated seeded virtual-time simulations (01m). Measure normalized overdue duration, missed eligible opportunities, correctness, confidence, latency and calibration with sample sizes. Starvation prevention is conditional on evidence. Phase III adds product dashboards, topic and multi-learner analytics.

Completion reports split mastered initial questions into review due and not due, evaluated at report creation and retained in the existing final report snapshot. Older snapshots remain readable without the new fields. External fillers are reported separately.

### IIb-01k.0: Migration safety

Before upgrading an existing nonempty database, create a private SQLite online backup beside it, named with its original schema version and a unique suffix. Verify integrity and schema version before migration. Apply all pending migrations in one transaction; abort on backup failure. No backup is created for a new database or a no-op migration. Retain backups until the operator explicitly removes them. Close all application instances before migration or recovery. To downgrade, preserve the upgraded database and its sidecars, then copy the verified pre-upgrade backup to a separate database path and use the matching older application. Never overwrite a live database or mix its WAL/SHM files with a restored snapshot. Changes made after the backup will not be in the restored copy.

### IIb-01k: Selection snapshot

Schema 14 adds nullable versioned JSON selection telemetry to exam_session. Store eligible exact revision IDs and effective weights, selected order, selection mode, timestamp and constraints at session creation; previews do not write. Reviews record their filtered source population. Older sessions have unknown telemetry. Presentation and answer evidence remain in existing tables. Deleting a session removes its snapshot. This first increment does not capture individual reinforcement draws or excluded candidates.

### IIb-01l: Scheduling analyzer

Use `ham-lme analyze scheduling --format text|json|csv` to count eligible, selected, selected-and-answered, and missed initial population opportunities by exact revision. Mean weight describes observed effective weights, not selection probability. Legacy sessions are counted as unknown. The analyzer opens SQLite read-only and uses a consistent read transaction. Counts include archived retained sessions. Required IDs, quotas and focused constraints must be accounted for before interpreting misses as starvation; this initial report does not estimate expected selection probabilities or overdue duration.

Retention analysis: `ham-lme analyze retention --format text|json|csv` reports current mastered review debt using the current configured retention policy, elapsed/interval ratio, mean/median/nearest-rank p95/max overdue days among due revisions, and lifetime correctness, qualifying answers and measured latency by attempted exact revision. Weak revisions and revisions without reconstructed mastery have no scheduled review metrics. Includes retained historical pool revisions; no claim of current pool eligibility or predictive calibration. No schema change.

Selection replay: `ham-lme analyze selection --trials 1000 --seed 42 --format text|json|csv` estimates marginal inclusion probabilities using the production weighted sampler; uniform groups and deterministic selections are exact. Required IDs and class quotas are reconstructed from retained revision identities. Reports sum expected and observed selections, Bernoulli variances and descriptive standardized residuals. Missing/unsupported telemetry is counted as skipped. Residuals are not significance tests: adaptive dependencies, Monte Carlo error and multiple comparisons require further validation. Review ordering and filler draws are not evaluated by inclusion counts. No migration.

Calibration: `ham-lme analyze calibration --format text|json|csv` retrospectively replays prior evidence under the current policy and compares pre-answer predicted retention to qualifying outcomes. Excludes acquisition and open failure/recovery episodes. Ten probability bins show counts, mean predictions, observed qualifying fractions and Brier scores. This is conditional on observed presentations, not a random sample of all questions or prospective validation. Historical policy changes, adaptive sampling and repeated questions limit inference. No schema change.

### IIb-01m: Virtual-time simulation foundation

`ham-lme simulate --days 180 --population 100 --daily 10 --seed 42 --strategy compare` runs isolated in-memory synthetic review experiments with weighted and uniform selection. Uses default production retention policy and weighted sampler, independent synthetic forgetting curve (80% at configurable learner interval, default five days), shared per-day/revision random outcomes, and virtual UTC timestamps. All revisions begin mastered; failures receive idealized immediate recovery. Reports review accuracy, due opportunities, due selections, daily review debt, final overdue duration and review coverage. No learner database or config is read or written. This is an initial review-selection experiment, not a full adaptive scheduler or acquisition simulation; conclusions depend on synthetic assumptions. Output is JSON objects, one per strategy.

Comparative simulation: `ham-lme simulate --runs 5 --alternative-due-weight 6 --alternative-success-multiplier 1.5` compares uniform, default weighted, and optional alternative weighted policy using paired seeds and shared synthetic outcome draws. Multi-run output is a single JSON object with individual runs, mean/min/max/sample standard deviation and paired differences relative to default weighted. Seeds advance by two to separate selection and outcome RNG streams. These are descriptive synthetic results, not confidence intervals or empirical learner validation. Single-run output remains compatible. No configuration or database access.

Simulation diagnostics distinguish actual presentation gaps (including initial and terminal censored gaps), consecutive daily pre-review due observations, qualifying/nonqualifying due attempts and due deadlines discharged after review. Final positive overdue durations report mean and nearest-rank p95 (zero if none). Population retention is the independent synthetic forgetting curve averaged over all revisions after the final day's reviews, including idealized recovery. `ham-lme simulate --runs 10 --format text` provides comparative means; JSON remains the default. Text requires compare strategy. These metrics do not change production scheduling or establish empirical learning efficacy.

Simulation validation suite: `ham-lme simulate --validate --runs 3 --days 90 --population 100 --format text` exercises constrained (4% of population/day), moderate (10%) and ample (100%) budgets, rounded down with minimum one. The daily budget is derived, not taken from --daily. Checks deterministic accounting and coverage invariants; reports comparative metrics without asserting stochastic superiority. Nonzero exit on invariant violation. Default policies only, no database access. Full adaptive acquisition and empirical learner validation remain outside this harness.

Optional `--heterogeneous` assigns deterministic hard/medium/easy cohorts by revision index modulo three, with independent synthetic retention intervals of 0.5x/1x/2x the learner interval. Same cohort membership and random draws across policies; no difficulty labels are exposed to the selection algorithm. Reports cohort coverage, qualifying rate (null without reviews), final debt and retention. Default homogeneous behavior is preserved. Cohort means omit undefined rates. This models fixed forgetting differences, not learning acquisition or persistent weak mastery states.

Historical difficulty foundation: `ham-lme analyze difficulty --format text|json|csv` reports exact attempted revisions, lifetime attempts/incorrect counts and first attempt per session nonqualifying rate with Beta(1,1) smoothing (failures+1)/(sessions+2). Measured first-attempt latency is separate. This is learner-specific descriptive evidence, not intrinsic item difficulty; session selection, review spacing and prior exposure confound it. No scheduling changes or schema migration. Simulation harness retained for future experiments.

Mastered filler selection uses bounded weight 1+D, where D is the smoothed first-attempt-per-session historical nonqualification rate, excluding the current session. No history yields 1.5. Existing local-first and avoid-immediate-repeat filters remain; due reinforcement and unseen initial questions retain precedence. All eligible filler candidates retain positive probability. This modest fixed bonus is provisional, not calibrated; no changes to initial selection or retention policy, no schema migration. Histories are read on each filler draw.

Fixed subset foundation: `ham-lme save-subset SESSION FILE.json` saves original initial membership in order, without incidental fillers; refuses overwrite. `ham-lme exam --subset FILE.json [--adaptive]` resolves exact class/pool revision/official ID, rejects missing, withdrawn or ambiguous members, preserves membership order and randomizes safe answers. Historical revisions may be used intentionally. Adaptive subset examinations restrict wider filler to the subset; spacing may block when no mastered filler exists. Explicit subset overrides ordinary count/class selection; incompatible with plan, focus or synthetic selection flags. No database migration, menu integration or selection telemetry for fixed subsets yet. Files are portable only where matching revision identities exist.

Interactive selector now offers Start fixed subset and Save fixed subset. Enter a JSON path (relative to working directory or absolute, tilde expanded); export any retained examination including archived records. Start/save conventional or adaptive sessions with existing presentation options. No managed subset directory, file browser, rename/delete UI or telemetry yet. Existing no-overwrite and exact revision checks apply.

Managed subset library: selector Manage subset library offers start/save/rename/delete with explicit deletion confirmation. Directory is adjacent to the selected database, named DATABASE_FILENAME.subsets, isolating demo and production databases. Names restricted to safe single components; no overwrite on save or rename. External JSON path actions remain. No database migration. Rename uses same-directory hard link then unlink; interruption can leave both names. Library files must be backed up separately from the database.

Timed study foundation: exam/review/resume accept --minutes (positive finite, fractional allowed). Monotonic invocation-local deadline, status countdown, explicit/automatic pause duration excluded, help and other active UI time included. Expiration retains unfinished session and discards unsubmitted input, not a completed mastery outcome. Natural completion takes precedence once no current question remains. Resume can specify a fresh budget. No persistent time budget, menu field or schema migration. Existing question-count and cycle limits still apply. Timer is cooperative, not a hard real-time interrupt.

Timed study selector integration: optional minutes field in new and fixed subset forms, and prompt for review/resume. Blank is unlimited, positive fractional minutes accepted. Budget passed only to immediate invocation, never stored as presentation options; save-for-later does not preserve budget. Resume asks for a fresh budget. No migration.

II-04 demonstration foundation: `ham-lme demo` runs a scripted five-question synthetic adaptive session in a temporary database, deliberately misses the first answer, then answers correctly, printing actual mastery transitions and backoff. Shows due eligibility at simulated +0/1/2/7/30 days using read-only future timestamps, no system clock changes. Uses default demonstration policies, not learner configuration. No production database access, no migration, no interactive demo controls yet.

`ham-lme demo --interactive` extends the scripted acquisition with virtual day advances and conventional due retention probes. Each probe uses confident answers, unknown latency, and updates only the temporary database's attempt timestamp to virtual time. Displays reconstructed intervals and modeled retention. Incorrect probes penalize retention but do not run adaptive recovery; acquisition remains scripted. Virtual timestamps do not apply to session metadata. No production data access or migration.

Interactive demonstration now uses adaptive review sessions with the five-question population as the only wider filler pool. R selects due and weak questions; incorrect answers display reinforcement state and spacing, and review completion reports actual scheduler outcome. Virtual attempt timestamps remain isolated; cached completion reports may reflect real clock rather than virtual clock, so the demo displays only the outcome and reconstructs virtual retention separately. Initial acquisition remains scripted.

II-06 visual foundation: per-question ASCII segmented progress line derived from session backoff length, with exact numeric count and width-aware compression. Existing textual transitions, cycles, spacing, history and active opt-in retained. Color/circular rendering and user-facing text-only switch remain follow-up work. No migration.

### IIb-C: Repertoire coverage
Coverage is a submitted answer against an exact question revision, independent of correctness or confidence. C1: read-only coverage diagnostics for latest effective nonwithdrawn pools, by class and combined; text/JSON/CSV. C2: explicit unseen selection. C3: default coverage-first adaptive selection with weighted fallback. C4: menu and dashboard. C5: collection coverage. C6: gap-targeted examinations. Unfinished allocations are not coverage; reservation semantics remain to be designed. Conventional random selection remains unchanged.
Segmented mastery progress uses red for zero, yellow for partial, green for full; existing numeric and textual status distinguishes unseen and deferred. Monochrome uses existing terminal attributes. CLI exam/review/resume accept --text-mastery for invocation-local text-only feedback. Menu defaults to graphical feedback.

C2: `ham-lme exam --adaptive --unseen --classes T,G,E --questions 50 --instant` selects exclusively unallocated and unanswered current revisions, caps the final population at the remaining count, and exits cleanly when exhausted. Initial allocations in retained examinations (including archived examinations) exclude questions from subsequent unseen selection even before answers are submitted. Incidental answered fillers also exclude questions; wider candidate membership alone does not. Deleting an examination releases its allocations if no other retained allocation or answer exists. Practiced coverage remains answer-based. Explicit unseen mode cannot combine with weak/due or required IDs/quotas; mixed policy follows C3. No schema change.

#### Revised coverage roadmap (agreed)
- C3: default adaptive coverage-first selection, weighted fallback; conventional random unchanged. Distinguish allocated from practiced coverage.
- C4: allocated and practiced coverage diagnostics and menu.
- C5: persistent single-level examination groups with stable identities and exact target revision membership.
- C6: atomic full-repertoire or unallocated-only group generation, shuffle once and partition into disjoint initial populations bounded by user-specified maximum; name group and members, no immediate quiz launch.
- C7: group management, next unfinished resume, rename/archive, collective results. Collapsible tree, initially folded, persistent fold state, aggregate progress on header, standalone exams, search inside folded groups. Vi and arrow navigation, h/left fold, l/right unfold, zM/zR fold/unfold all. No nested groups.
- C8: verify completeness and uniqueness against frozen target revisions; identify gaps and repair. Distinguish initial allocation from actual answers and incidental fillers. Group creation all-or-nothing. Preserve historical revisions and report current repertoire separately.

### Minor display improvements
- Format review interval feedback to one decimal place in days (e.g. `Review interval: 2.0 -> 5.8 days`), preserving full internal precision and scheduling behavior.

- Accept q/Q as aliases for Escape in navigation menus: return to parent or initiate existing main-menu quit action. Update keyboard hints; preserve text entry and existing confirmation safeguards.
- Explain unchanged review intervals when review is not yet due, including remaining time rounded to tenths of days.

C3 implementation: ordinary adaptive CLI and menu selection prioritizes unallocated/unanswered revisions uniformly, then fills remaining slots by retention weight. Explicit focus and fixed subsets retain their existing semantics. Required IDs and class quotas are honored before coverage priority. CLI `--weighted` bypasses coverage priority. Selection telemetry records the priority stratum for replay.

C4: coverage diagnostics retain answered/unseen and coverage fields (practice-based), add allocated/unallocated, allocated_coverage and unexammed (neither initially allocated nor answered). CSV adds allocated per revision. Initial adaptive candidates and conventional membership count as allocated; answered incidental fillers count as practiced but not necessarily allocated. Archived retained sessions count. Selector offers a compact read-only repertoire coverage summary for current official pools. Full learner dashboard remains Phase III. No migration.

C5: schema 15 adds exam_group, exam_group_target and exam_group_member. Stable group IDs, normalized unique names, ordered single-group membership, frozen exact revision targets, persistent folded state (default folded) and archive metadata. Existing sessions remain standalone. Deleting a member session removes its membership but retains target revisions for later gap detection. Group archive does not archive members. Internal transactional creation/member helpers support C6 atomic generation. No CLI or menu management yet; target coverage/uniqueness validation of members follows C6/C8. Existing migration backup safeguards apply.

C6: `ham-lme group create --name NAME --questions 50 --classes T,G,E --coverage full --adaptive` generates saved examinations atomically, shuffling the current target once and partitioning into disjoint initial populations. `--coverage unallocated` excludes initial allocations and answered incidental fillers; `--conventional` opts out of adaptive mode. Adaptive is default. Member names use NAME [index/count]; collisions roll back all writes. Wider adaptive filler candidates are the group target, not restricted to each member. No immediate launch, no schema change. Group partition selection telemetry is not recorded as independent draws. Menu generation and group management follow C7.

C7a: interactive coverage group creation, management (rename/archive/restore), member list and resume-next in ordinal order. Learner-facing Unexamined replaces Unexammed; machine-readable unexammed key unchanged. Group archive remains independent of member archive. C7b will integrate folded groups into the ordinary selectors, search and navigation; collective results follow. No migration.

C7b: resume/review selectors show single-level groups, initially folded, with persisted h/l or arrow fold/unfold and zM/zR all. Search exposes matching children even when folded. Enter on group selects first eligible member in ordinal order. Archived groups are excluded from these selectors without archiving individual sessions. q/Q also returns from selection menus outside search. Management and export lists remain flat; collective results follow.

C7c: group headers display completed member and distinct target practice counts. Collective results distinguish frozen target allocation, distinct target answers within retained members, global mastery projection (not necessarily current retention), and attempt-level accuracy including fillers. Archived members remain in historical results. Deleted members no longer contribute. C8 verifies and repairs allocation gaps and duplicates.

C8a: read-only verification compares retained initial allocations against frozen target revisions, reporting missing, unexpected and duplicate allocations with member IDs for duplicates. Archived members count; incidental fillers do not. Repair follows in C8b.

C8b: append repair examinations for missing frozen target revisions atomically, preserving retained members and target. Refuse archived groups, withdrawn revisions, duplicates and unexpected allocations. Repair mode and maximum chosen explicitly; adaptive wider candidates are missing revisions only. Tree presentation uses > and v, four-space child indentation, reverse-video cursor, za toggle and compact completion counts.

Public-facing selector controls prioritize arrows, Space on group headers, + expand all and - collapse all; Vim aliases remain available. Review interval display rounds to tenths without changing scheduling precision; unchanged state with a future deadline shows remaining time at display time.

### Phase IIb release candidate

The implemented local Phase IIb scope is summarized in [release 1.2.0](release-1.2.0.md). The owner reported 445 passing local tests following instructional reconciliation acceptance. Release acceptance, signed packaging and publication remain pending. Deferred capabilities and limitations are recorded in the release notes; Phase III development does not begin as part of this release.
