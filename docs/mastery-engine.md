# Adaptive mastery engine

## Scope

Preserve the existing survey/examination history and immutable presentation snapshots. Add adaptive learning with a fixed initial working population and dynamically scheduled presentations. Time-based decay, multiple learners, generalized pools and dedicated figure viewer remain future work.

## Qualification and transitions

A qualifying response is correct with C (Certain) or R (Reasoned) confidence. All other responses are nonqualifying.

* First-ever qualifying response: immediate mastery.
* First-ever nonqualifying response: establish reinforcement level zero, cycle one; the initial response does not consume a cycle.
* Reinforcement: qualifying responses advance one level. Completion of all configured stages establishes mastery.
* Nonqualifying reinforcement response: reset level to zero and consume the current cycle. Start another cycle if permitted; otherwise defer the question for this examination.
* Previously mastered question: qualifying response preserves mastery; nonqualifying response revokes mastery and initiates reinforcement, subject to the examination's remaining cycle budget.
* Previously encountered unmastered question is not eligible for first-exposure immediate mastery. Preserve its progression across retained sessions; a new examination renews its cycle budget.
* Deferred questions remain unmastered and are not selected again in the same examination.

## Scheduling

Default backoff is [1, 2, 4, 8], measured in intervening answered presentations, not elapsed time. If the initial failure occurs at presentation 1, uninterrupted qualifying reinforcement occurs at presentations 3, 6, 11 and 20. A reset starts again at the first interval. Never collapse intervals.

Select in order:
1. Due reinforcement questions (earliest due first; stable tie break).
2. Unpresented questions in the initial population, prioritizing unmastered questions.
3. Random mastered filler from the initial population.
4. Random mastered filler from the wider eligible pool.

Other due unmastered questions count toward intervening presentations. Do not introduce new unmastered questions from outside the initial population solely as filler. Avoid immediate repetition of filler where alternatives exist. Filler answers are evaluated normally; a failed filler enters reinforcement and is tracked separately if outside the initial population.

Complete when all required initial questions have been presented and all active reinforcement obligations are mastered or deferred. If pending obligations exist but no eligible presentation can satisfy spacing, finish gracefully with a spacing-blocked outcome. Never spin or shorten intervals, even in unlimited mode. Zero mastery is a valid outcome.

### Focused adaptive examinations (Issue #167)

New weak, due, unseen and outstanding-focused adaptive sessions draw supplementary mixers prospectively from the selected repertoire when spacing is needed. Initial selected questions remain targets. Prefer distinct unpresented eligible candidates, including unmastered and unseen questions; after exhaustion, reuse eligible candidates with the fewest presentations, avoiding immediate repetition when possible. A target awaiting its due position is never borrowed as a mixer. Other modes and historical sessions retain their original scheduling semantics.

An incorrect supplementary presentation records normal repertoire weakness immediately and pauses scheduling until the learner selects Yes — Reinforce or No — Defer (default). Left/right select, Enter confirms, and Escape defers. Press Y or N (either case) to reinforce or defer immediately, without Enter. The centered modal exclusively captures input and excludes its duration from study time. Promotion creates a target obligation; deferral leaves the repertoire evidence intact without extending the current session. A correct E (Educated guess) or G (Guess) supplementary answer counts as correct for scoring but resets mastery to reinforcement level zero, even if the question was previously mastered. The dialog does not appear for these correct nonqualifying answers: the question remains weak for future study without acquiring a reinforcement obligation in this examination. This exception applies to mixers, not original or promoted targets. Repeated early supplementary answers cannot earn premature reinforcement credit. The session ends as soon as target obligations are satisfied or cycle-limited, without consuming unnecessary mixers.

Mixer role and decisions are stored by presentation, independently of mastery evidence. An unanswered decision survives suspension; retain/discard and rollback preserve their respective boundaries. Diagnostic exports identify supplementary presentations and their decisions. Schema migration adds the focused-session flag and mixer table without rewriting historical attempts or snapshots.

## Configuration

Proposed CLI: --max-mastery-cycles N (default 2, positive integer), --until-mastered (unlimited cycles). Reject conflicting explicit options. Proposed YAML mastery keys: backoff, max_cycles, until_mastered. Backoff must be a nonempty sequence of positive integers. Persist effective configuration with the session. Focused mode and pool-level configuration are future extensions.

## Persistence and integrity

Store question mastery by revision-specific question identity, not displayed answer letter. Preserve historical attempts and snapshots. Migrate exam_question to permit repeated question IDs at distinct positions while retaining the position primary key and attempt foreign key. Record progression, cycle budget, pending due positions, initial population and filler provenance. Answer submission and scheduling updates must be atomic. Retain/resume must preserve exact state; discard must remove session contributions to mastery without losing contributions from retained sessions. An event-derived projection or transactional replay is preferred; choose implementation after testing migration and discard semantics. Existing survey history must not silently be interpreted as completed reinforcement cycles.

## Reporting

Separate conventional correctness, qualifying response count, distinct initial population, total presentations, mastered at entry, newly mastered, revoked mastery, final population mastery, cycle-exhausted and spacing-blocked counts. External filler must not inflate initial-population mastery. Update the existing certain-only metric terminology and qualification logic. Diagnostic exports must distinguish repeated presentations and preserve historical exports.

## Acceptance scenarios

* First correct C and first correct R each establish immediate mastery; correct E/G and incorrect C/R do not.
* Initial failure followed by four qualifying responses at exact backoff intervals establishes mastery.
* Failure during reinforcement resets level; two failed cycles defer by default.
* Unlimited mode continues after two failed cycles but terminates on spacing deadlock.
* Multiple pending questions interleave without early presentation; mastered filler maintains spacing.
* Failed mastered filler revokes mastery and creates an obligation.
* Zero mastered questions and no eligible filler terminate with explicit outstanding obligations.
* Resume mid-cycle preserves next eligibility and cycle budget; discard reverses only discarded session contributions.
* Existing database migration preserves all attempts and snapshots; repeated presentations export correctly.
* Conventional survey behavior remains available; adaptive mode selection and historical mastery initialization require explicit implementation decisions.

## Implementation sequence

1. Pure transition model and unit tests.
2. Persistence/migration and historical initialization policy.
3. Dynamic scheduler and termination tests.
4. CLI/YAML integration and reporting.
5. End-to-end acceptance.

Include the pending quit prompt change (D for discard, Y retain, Esc cancel) in the next code PR. Sad trombone is not a Phase I dependency.


## Phase I release gate: packaging and distribution

After integration and acceptance testing, prepare an installable release with a README covering prerequisites, installation (prefer pipx), first-run database setup, official pool acquisition, quick start, controls, mastery modes, upgrades and pool maintenance. Validate a clean installation independently of the development environment. Decide supported platforms, licensing, release version and repository visibility before publication; public visibility requires owner approval.

Discard reconciliation replays retained adaptive evidence in attempt insertion order. A qualifying answer that becomes ineligible after deletion earns no reinforcement credit. Historical answer snapshots and existing exported files remain unchanged.
