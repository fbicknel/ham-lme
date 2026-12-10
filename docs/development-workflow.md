# Development workflow

1. Assistant inspects repository state and prepares a focused PR with tests and documentation.
2. Owner reviews, merges, pulls and tests locally.
3. Owner reports passing test count; this constitutes acceptance of the merged and locally tested PR. CI success alone is not acceptance.
4. On acceptance, proceed directly to the next planned slice without redundant approval requests.
5. A report of red tests triggers investigation and corrective work before advancing.

## Commit publication and CI

Prefer atomic commits: assemble related implementation, tests, documentation and checkpoint updates in one tree, create the commit, then advance the development branch once against the expected head. Use sequential commits only when tooling or a meaningful incremental boundary warrants them. Investigate failures at the current PR head; superseded intermediate failures do not invalidate a later green head. Never hide genuine failures or treat green CI as owner acceptance.

## Deterministic regression tests

- Control random seeds, clocks, fixtures and other external variables whenever an assertion depends on them. Use a test-local RNG or scoped monkeypatch, not an unrecorded seed or a suite-wide global seed that conceals order dependencies.
- Test randomized application behavior with explicit cases (e.g. every displayed correct-answer position), fixed seeds where sampling matters, and assertions of invariants when the exact random draw does not matter.
- In answer-submission tests, derive the displayed choice from the actual presented snapshot; never assume the original key is still the displayed key after shuffling. Assert the intended correctness, confidence and mastery preconditions when subsequent behavior depends on them.
- Time-dependent retention tests should establish known evidence timestamps and an explicit evaluation time, rather than rely on today's date or wall clock.
- Randomized stress or simulation testing may explore many seeds, but record each failing seed and inputs for exact reproduction. Turn discovered defects into deterministic regressions. Re-running until green, hiding failures with automatic retries, or weakening assertions is not a fix.
- CI and local regression suites must exercise the same intended behavior; CI success does not prove the absence of flaky tests. Preserve genuine production randomization. These are regression-design rules, not a mandate to change production sampling or eliminate stochastic simulations.

## Persistent checkpoint

Each development PR should update development-status.md with the last owner-confirmed acceptance, the proposed changes and the exact next action. Do not record a proposed PR as accepted. Carry newly reported acceptance into the next PR. Keep the roadmap and issue references synchronized. Distinguish proposed design decisions from owner-approved requirements.

When starting a replacement chat, request: Resume Test Foundry development from the repository checkpoint.

Record substantive approved decisions in GitHub before or alongside implementation; never leave them exclusively in chat. Record unresolved questions and dependencies. On recovery reconcile the checkpoint with merged and outstanding PRs, issues and CI; never infer owner acceptance from CI. Proceed immediately after acceptance unless a substantive decision or blocker requires owner input. Record acceptance independently where practical.
