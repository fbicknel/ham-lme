# Phase IIIa acceptance — v1.3.0

Automated baseline: 513 passing locally, PR #174 accepted. Owner confirmed mastery progress colors, configured active mastery default, review lineage, unfinished-review resume, nested group folding, retained history, focused spacing and modal timer exclusion. Owner previously verified elective mixer deferral (successful retry), promotion, immediate Y/N shortcuts and correct-guessed mixer behavior, timed examination workflows and repertoire coverage (Technician practiced 38% to 43%, exam coverage remained 100%). Package/install verification remains pending; the release candidate must pass local regression and signed distribution checks. Use a disposable database or a copy of existing learner data; do not delete production records.

| Check | Procedure | Expected result |
| --- | --- | --- |
| Coverage | Open Repertoire coverage before and after answering questions | Practiced and Exam coverage are distinct, percentages never prematurely reach 100%, empty pools show n/a |
| Expiration | Start a short timed examination, answer a question and allow expiry | Dedicated expiration screen, statistics, correct resume instructions, retained attempt |
| Extension | Choose E and enter a positive duration | Same session and answers retained; new time budget |
| Untimed continuation | Allow expiry again and choose U | Same session, no timer |
| Timed restart | Expire another timed examination and choose R | New attempt starting with zero answers, original history and repertoire mastery retained, original question population, correct session ID in resume instructions |
| Exit | Expire and choose Q or Esc; resume from menu and CLI | Retained attempt, correct resume target |
| Review lineage | Complete an examination, create a review and a review of that review | One collapsed family, original and both reviews individually accessible; new reviews use original population |
| Resume review | Leave a review unfinished and select Resume examination | Correct unfinished review accessible, original unchanged |
| Nested groups | Review an examination belonging to a coverage group; fold and expand both levels | No orphaned or duplicate entries; group and family independently navigable |
| History | Inspect original and review records before and after checks | Historical attempts and statistics retained |
| Focused spacing | Start a focused weak-question study with a single target and a sufficiently large selected repertoire; answer the target incorrectly, then qualify on subsequent answers | Progressive spacing of 1, 2, 4, 8 intervening presentations; distinct supplementary questions until repertoire exhaustion; no out-of-scope questions or unnecessary mixers |
| Elective reinforcement | Miss a supplementary question; choose No (default) or Escape, then repeat with Yes; also verify immediate y/Y and n/N | Centered exclusive-focus dialog; deferred failure remains weak in repertoire but is not a target; Yes adds target obligation; suspend/resume preserves decision; study budget excludes dialog time; Y/N does not require Enter |
| Correct nonqualifying mixer | Answer a previously mastered supplementary question correctly with E or G confidence | Correct score credit, mastery reset to level zero, no dialog or new target obligation; weak for future study |
| Mastery progress colors | Enable active mastery and observe unseen, zero-stage, intermediate and mastered bars in both panes | Blue, red, orange, yellow, lime green and green on 256-color terminals; basic-color or monochrome fallback retains textual/numeric status |
| Active mastery default | Enable show_active_mastery in config.yaml; open a new examination and then override the checkbox or use m | Active question mastery displayed by default; explicit choices override the default, m toggles for the sitting |
| Regression | Run pytest locally | At least 513 passing, no failures |

Owner deferred navigation refinements (#175) to a later UI upgrade; they do not block v1.3.0. See [release candidate checks](release-1.3.0.md) for the remaining packaging and installation gate.

Record failures as issues and correct before release. Manual verification is not implied by automated test acceptance. Release v1.3.0 only after owner acceptance of these checks and package/install verification.
