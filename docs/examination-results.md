# Completed examination results (#199)

The Learning main menu distinguishes Review examination (creates a new adaptive sitting) from Inspect completed examinations (read-only). Normal Learning completion clears the active examination and opens the same framed dashboard used by later inspection. Practice completion/expiry and results history use the shared dashboard; Practice retains its review filters. Archived Learning sittings are included in inspection, with direct review-parent references. 

The dashboard separates distinct question revisions from presentations and answers, initial from supplementary populations, correctness from confidence, and recorded adaptive mastery from correctness. A mixed marker means the same question has both correct and incorrect presentations. M/R/D marks reflect the last retained adaptive event, not current global mastery. The aggregate adaptive completion report is displayed when stored. Historical reconciliation after evidence deletion can update retained events; do not represent them as immutable original completion snapshots. Conventional and Practice per-question completion mastery is not persisted and is not invented. Unpresented adaptive initial candidates retain their snapshot. Practice expiry is materialized by its lifecycle layer before the read-only dashboard; Learning timed interruption remains resumable and is not treated as completed.

Enter opens inspection; select a question and, for repeated presentations, its exact presentation. The frozen displayed choice permutation, selected and correct answers, confidence and assistance where applicable are shown. Correct answers are text-marked independently of color. Associated current instructional revisions can be read without writing instructional access evidence; historical article revisions are not silently claimed to have been viewed during the examination. Figures use the retained question revision. No inspection creates a sitting, modifies mastery/retention, or writes attempts. The data layer uses a query-only transaction and refuses unfinished sessions. Local database ownership remains trusted.

The inspection list is global and includes archived sessions and review-parent references, not a new grouped history model. The existing review-family picker is unchanged. Full graphical terminal acceptance, historical reconciliation edge cases and #200 exit semantics remain review items.


### Practice source history

Scroll past the question map on a completed or expired source-profile sitting to see the administrator's reference, eligibility date and each source's namespace, revision, publication ID and question count. The counts describe the selected population, including any unanswered questions. A later source update does not change these details. The dashboard uses the stored sitting snapshot and does not consult current assignments.

Fixed and uniform sittings have no source-profile section. The reference records the administrator's intent. It does not certify provider endorsement or compliance with an official exam blueprint.
