# Examination engine

select_questions selects a survey sample from effective, non-withdrawn questions, excluding synthetic pools by default. Use synthetic=True for fixture testing. Supply an ISO date and seed for reproducibility. Pool precedence currently uses effective start date then database insertion ID; official import must establish revision ordering explicitly before production use.

Question choices are tuples of original letter and wording, in display order. The UI must label these A-D by position, not original letter. evaluate maps the displayed answer back to its original identifier. Do not expose class, official ID or key before answering.

statistics returns fractional scores (None for empty groups), counts, confidence breakdown and demonstrated mastery by class and overall. It accepts evaluated attempts; session logic must prevent duplicate submissions and persist attempts before advancing. Timing, invalidation, session persistence, class quotas, adaptive selection and official simulation remain future work.
