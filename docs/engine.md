# Examination engine

select_questions selects a survey sample from effective, non-withdrawn questions, excluding synthetic pools by default. Use synthetic=True for fixture testing. Supply an ISO date and seed for reproducibility. Pool precedence currently uses effective start date then database insertion ID; official import must establish revision ordering explicitly before production use.

Question choices are tuples of original letter and wording, in display order. The UI must label these A-D by position, not original letter. evaluate maps the displayed answer back to its original identifier. Do not expose class, official ID or key before answering.

statistics returns fractional scores (None for empty groups), counts, confidence breakdown and demonstrated mastery by class and overall. It accepts evaluated attempts; session logic must prevent duplicate submissions and persist attempts before advancing. Timing, invalidation, session persistence, class quotas, adaptive selection and official simulation remain future work.

## IIIb scoped study selection

`select_scoped_ids` selects question revision IDs for an explicit program and qualifications, from the current provider-defined membership union. It uses the same uniform/weighted, weak/due/unseen and coverage-first policy as legacy selection. Its version-2 telemetry records membership and exact eligible IDs/weights; it is not yet an executable session or persisted selection. Explicit formal quotas and required identifiers remain in the legacy API until profile and identity handling are generalized. `scoped_coverage_report` reports qualification membership, distinct combined totals and existing answered/allocated semantics. These internal APIs do not change radio question serialization or report formats; no new learner-facing commands in this slice.
