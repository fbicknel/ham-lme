# Development checkpoint

- Last owner-accepted PR: #170.
- Last owner-reported local test count: 485 passing.
- Release baseline: v1.2.0.
- Current milestone: IIIa, learner-first experience.
- Roadmap: [phase-iii.md](phase-iii.md).
- Workflow: [development-workflow.md](development-workflow.md).

## Pending work

Feature issues #157, #158 and #159 accepted in local regression testing.

Issue #167 accepted at the automated regression level in PR #168 (477 local passes). Owner manually verified elective deferral (successful retry) and promotion. Correct-but-guessed supplementary answers were observed to revoke mastery without prompting for reinforcement; owner confirmed that behavior. PR #170 accepted with 485 passing locally; owner manually confirmed immediate Y/N shortcuts. Owner reports expiration/extension manual test passed and approves retaining mastery and history when restarting a timed examination. Current follow-up changes the visible 'timed retake' label to 'restart timed exam', without changing behavior, and documents the distinction. Issue #169 is deferred to IIIc as a question-editor learner-history requirement, not a separate inspector or IIIa dependency.

Next after wording follow-up acceptance: continue untimed continuation, timed restart and exit/resume checks, then remaining [IIIa acceptance checklist](phase-iiia-acceptance.md), correct any deficiencies, verify packaging and installation, then release v1.3.0 before IIIb.

## Recovery

Resume from this checkpoint, the roadmap, current repository state and outstanding issues. Reconcile newer owner-reported acceptance before proceeding. Never infer local test acceptance from CI alone.
