# Development workflow

1. Assistant inspects repository state and prepares a focused PR with tests and documentation.
2. Owner reviews, merges, pulls and tests locally.
3. Owner reports passing test count; this constitutes acceptance of the merged and locally tested PR. CI success alone is not acceptance.
4. On acceptance, proceed directly to the next planned slice without redundant approval requests.
5. A report of red tests triggers investigation and corrective work before advancing.

## Local regression cadence

For each focused PR, review the explicit test file list in Makefile's testquick target. Include changed behavior and adjacent regression coverage. State the local command in the PR. For a single routine pull with passing full Tests CI, a passing owner report from `make testquick` constitutes local acceptance. Record focused counts separately from full baselines. Investigate any other red check independently. See #260 and the development checkpoint for the Pillow dependency audit and release preflight status.

Run `make test` locally weekly during active development, when catching up across multiple changes, when full Tests CI is unavailable, and for broad or high-risk changes (schema, installation, security boundaries, release or shared grading behavior). Always investigate failures. Full CI, audits and release testing are unchanged.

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


## Secure development (mandatory)

Treat all external input as untrusted, including locally selected documents, remote responses, configuration, CLI/menu fields, cached/staged candidates, and imported source metadata. Administrative navigation is not an authorization boundary. Preserve confidentiality, integrity and availability; apply least privilege, separation of duties, secure defaults, defense in depth, and fail-closed validation.

For every PR, identify affected assets and trust boundaries, inspect the changed code and downstream consumers for security implications, add deterministic negative/adversarial regression tests for new or modified input and privilege boundaries, and document residual risk or explicit non-applicability in the PR. Test invariants and actual side effects, not just error messages. Never interpolate external input into executable SQL, shell commands, code, paths used as authority, or terminal control sequences; bind SQL values and use internally controlled identifiers. Validate structure, type, semantic constraints and resource limits before use; preserve legitimate text. Keep sensitive content out of diagnostics and logs.

Run the full test suite, static analysis and dependency audit appropriate to the change. Tests CI now runs Bandit on every PR and fails on high-severity findings; lower-severity findings remain visible and must be reviewed, not automatically accepted or suppressed. Release packages CI continues dependency auditing. Weekly scheduled Tests CI repeats tests, Bandit and dependency audit on the default branch. Review the results, not just the green status. The scan is a minimum gate, not proof of safety. Do not weaken the gate or suppress a finding without a documented, narrowly scoped justification and owner approval.

Perform a recorded security review at least monthly, before each release, and whenever a material trust boundary is introduced or changed (e.g. remote acquisition, general import, authentication/authorization, examination integrity, exports, deployment). Record commit SHA, date, scope, methods, findings with severity and disposition, limitations and remediation/verification in the security-review record or linked issues. Stop advancement for unresolved critical/high risks or other material integrity/authorization failures until corrected or explicitly dispositioned by the owner; no silent acceptance. Existing historical exceptions are not blanket waivers. Security-sensitive reports should avoid publishing exploit details or secrets; coordinate disclosure privately.

See [security review](security-review.md) for the initial baseline, current threat model and review backlog. Periodic reviews are a continuing engineering obligation, including once RBAC and official examinations are introduced.
