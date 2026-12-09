# Phase III — Generalized Test Foundry

Accepted development baseline: PR #174, 513 tests passing locally (owner report). Published release baseline: v1.2.0; v1.3.0 candidate pending release verification.

The milestone sequence below is owner-approved. Detailed acceptance criteria are proposed planning criteria, subject to refinement before implementation.

| Phase | Milestone | Purpose |
| --- | --- | --- |
| IIIa | Learner-first experience | Immediate priority |
| IIIb | Generalized examination architecture | Core architectural expansion |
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

IIIa learner-workflow manual acceptance recorded in PRs #172–174; package/install verification remains. See [release candidate checks](release-1.3.0.md).

## IIIb — Generalized examination architecture

Proposed scope: decouple amateur-radio-specific assumptions from the examination engine; support generalized pools, import adapters, answer inputs and command namespaces.
Proposed acceptance: demonstrate a non-radio pool alongside existing pools without regressions or data loss.

## IIIc — Instructional content and topics

Owner-approved deferred feature: full-text question search. Issue #169: show learner history, mastery and retention within the question editor; no standalone inspector or special read-only mode required. Viewing must not mutate evidence; question edits require explicit save. Revisit access permissions in IIIe.

Proposed scope: question authoring, instructional associations, topic navigation and reconciliation across pool revisions.
Proposed acceptance: demonstrate authoring/import, topic-based learning and preservation or explicit reconciliation of associations on revision.

## IIId — Intelligent guided study

Proposed scope: use learner evidence, retention and topic weaknesses to guide study.
Proposed acceptance: explainable recommendations and reproducible tests of selection behavior, with existing study modes retained.

## IIIe — Multiple learners and administration

Proposed scope: separate learner histories and support teacher/administrator workflows and examination policies.
Proposed acceptance: verify learner isolation, authorization and policy enforcement.

## IIIf — Product transition

Proposed scope: branding, packaging, migration and documentation for Test Foundry (v2.0.0 target).
Proposed acceptance: tested upgrade from ham-lme, preserved learner data, release and installation verification.

## Later Phase III UI usability recap

Owner-approved deferred work: review where selector search is useful and hide it where unnecessary; assess other opportunities for actionable statistics selectively, without making every statistic an action. Issue #175 adds selection restoration, hierarchical back navigation and first-letter cycling (including Q behavior). Do not implement these in IIIa.

## Cross-cutting requirements

Preserve existing functionality and data; maintain accessible presentation, including color choices. Deliver incremental, tested PRs. See development-workflow.md and development-status.md.
