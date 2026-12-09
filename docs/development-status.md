# Development checkpoint

- Last owner-accepted PR: #173.
- Last owner-reported local test count: 512 passing.
- Release baseline: v1.2.0.
- Current milestone: IIIa, learner-first experience.
- Roadmap: [phase-iii.md](phase-iii.md).
- Workflow: [development-workflow.md](development-workflow.md).

## Pending work

Feature issues #157, #158 and #159 accepted in local regression testing.

Issue #167 accepted at the automated regression level in PR #168 (477 local passes). Owner manually verified elective deferral (successful retry) and promotion. Correct-but-guessed supplementary answers were observed to revoke mastery without prompting for reinforcement; owner confirmed that behavior. PR #170 accepted with 485 passing locally; owner manually confirmed immediate Y/N shortcuts. Owner reports expiration/extension manual test passed and approves retaining mastery and history when restarting a timed examination. PR #171 accepted with 486 passing locally. Owner confirmed expiration, extension, untimed continuation, timed restart and exit/resume. Owner accepted repertoire coverage (Technician practiced 38% to 43%, exam coverage remained 100%). PR #172 accepted with 512 passing locally; owner manually confirmed the mastery progress colors. Owner manually confirmed show_active_mastery: true works in personal configuration. PR #173 accepted with 512 passing locally; documentation adds illustrative reinforcement schedules without changing defaults. Current follow-up adds an integrated regression exercising real review-family records, original population restoration after a narrow review, nested folding, unfinished review resumption and retained attempts. Issue #169 is deferred to IIIc as a question-editor learner-history requirement, not a separate inspector or IIIa dependency.

Next after integrated regression acceptance: owner manually verifies review lineage, resume review, nested groups and history checks in the [IIIa acceptance checklist](phase-iiia-acceptance.md), confirm remaining focused-spacing and modal timing checks, correct any deficiencies, verify packaging and installation, then release v1.3.0 before IIIb.

## Recovery

Resume from this checkpoint, the roadmap, current repository state and outstanding issues. Reconcile newer owner-reported acceptance before proceeding. Never infer local test acceptance from CI alone.
