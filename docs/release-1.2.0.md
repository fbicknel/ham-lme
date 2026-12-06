# ham-lme 1.2.0 — Phase IIb

Learning and mastery enhancements:
- Configurable retention review intervals and weighted adaptive selection.
- Coverage-first adaptive study, unseen and focused modes, fixed subsets and timed study.
- Examination groups with frozen targets, collective results, gap verification and repair.
- Segmented mastery feedback, response history, timing integrity and isolated demonstrations.
- Scheduling, retention, difficulty and coverage diagnostics and seeded simulation.
- Local revisioned instructional articles, provider-neutral JSON exchange, article review,
  pre/post-answer access, independent confidence and mastery qualification, and
  official pool association reconciliation with explicit review.

## Upgrade and acceptance

Close active application instances. Back up the database and configuration, including
the separate subset library. Upgrade using the documented signed distribution process,
then run `ham-lme init` to apply migrations. Retain the verified pre-migration backup.
The target database schema is 20. See database and Phase II documentation for recovery.

Before publication:
- Confirm Tests and Release packages CI pass on the release candidate.
- Run the full local suite (expected 445 tests).
- Run `make release` to audit, build, sign and verify the distribution.
- In an isolated acceptance environment, verify installed version, migration of a
  copy of an existing database, retained sessions and mastery, and instructional access.
- Run `make publish` to prepare and verify a draft; publication is manual.

## Boundaries

The local JSON instructional exchange is not the proposed ZIP package standard.
Portable article identity, multi-article exchange, richer local authoring and review
interfaces, and historical review-chain reconstruction remain follow-up work.
Official pool installations with instructional associations must be chronological.
Local reviewer identity is self-reported. No empirical claim of learning efficacy
is made by the simulation harness. Linux remains the supported acceptance platform.

Phase III generalizes examination domains, authoring and learner-oriented workflows.
Phase IV covers distributed collaboration and authenticated governance.
