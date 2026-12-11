# Practice Exams — definition foundation

Practice Exams are distinct from Learning and future Official Exams. An administrator defines an explicitly scoped local examination. No learner delivery is enabled yet: definitions are not Learning sessions and cannot be resumed as such.

- Generated: specify an exact positive question count drawn from the distinct eligible union of explicitly selected qualifications. The definition records the configuration; actual generation at launch (future work) must revalidate current eligibility and sample independently of mastery. No provider-faithful claim.
- Fixed: specify ordered exact eligible question revision IDs. The definition retains the question presentations (including answer identities and frozen shuffle safety for both legacy and typed content) and fixed memberships. Later source updates or changes to active program do not rewrite them. Eligibility/retirement handling at launch remains to be designed; a stored snapshot is not authorization to deliver.
- Defaults: untimed, no question/answer shuffling, no learner overrides. Administrator may explicitly allow overrides of timing and question/answer shuffling. Population and count are locked. Future delivery must honor frozen source shuffle safety as well as definition settings for fixed populations, and current source shuffle safety for generated populations.
- Local admin selects the qualification(s) explicitly, independently of the program's Learning multi-qualification policy. Synthetic content requires explicit selection. The definition is immutable; create a new definition to change it. Retirement/availability administration follows before delivery.

```sh
ham-lme admin practice create demo-math "Arithmetic practice" --qualification arithmetic --count 3 --seconds 120 --shuffle-answers
ham-lme admin practice create demo-math "Fixed practice" --qualification arithmetic --question-id 12 --question-id 13
ham-lme admin practice list --program demo-math
ham-lme admin practice inspect 1
```

The IDs above are illustrative; use actual eligible revision IDs in your database. Inspect/list do not emit fixed answer keys. Definition creation validates the current catalog transactionally and rejects invalid scopes, duplicate IDs, out-of-scope/withdrawn questions, oversized snapshots, unknown override settings and invalid options. Limits: 10,000 questions, 16 MiB definition snapshot, 160 printable characters per program/qualification code and label, timing up to 24 hours. These are initial defensive implementation bounds, not official exam specifications.

## Owner-approved learner evidence policy

Practice records correctness and timing, never CREG. Incorrect practice answers invalidate mastery or reset reinforcement and apply retention failure. Correct practice answers preserve existing mastery and may positively adjust retention of already-mastered questions under existing spacing rules, but never establish mastery or progress reinforcement, and cannot close an adaptive failure episode. Correct unmastered answers are recorded as observed correctness, neutral for mastery/retention. Do not invent CREG values. Persist and replay actual practice evidence in a later slice, with deletion and recovery regressions.

The current local admin namespace is a workflow boundary, not authorization or proctoring. Fixed keys reside in the local DB; no promise of confidentiality against a user with DB access. Before multi-user/official delivery, design authentication, authorization, audit and exam integrity explicitly.

## Internal persistence and evidence replay

Schema 30 stores Practice sessions separately by category and definition, with shared ordered attempt rows and actual SQL NULL confidence. Fixed untimed internal persistence is available for regression testing; no public learner launch, generated/timed delivery or overrides yet. Fixed population creation fails closed if any retained membership is no longer eligible; never silently replace a revision. Incorrect Practice responses reset mastery and apply retention failure; correct responses preserve mastery and only extend an existing retention anchor when spacing permits and no failure episode is open. Practice discard replays surviving evidence. Until simultaneous adaptive/Practice scheduling is designed, incorrect Practice responses and discarding Practice evidence are rejected if overlapping unfinished adaptive Learning exists (even if archived); finish or discard that Learning session. This temporary guard avoids stale session-local reinforcement. Learning history/resume/review/retake/instruction/export/group membership cannot consume a Practice session. Local database ownership is not an authorization boundary.

## Internal launch and time limits (schema 31)

Launch resolves generated populations against current eligible revisions and samples uniformly without replacement, independent of mastery. Without question shuffling the selected generated IDs are sorted; fixed order is retained unless shuffling is enabled. Fixed membership and revision eligibility must still hold. Answer shuffling honors source safety (for fixed content both frozen and current restrictions). Store effective settings and exact displayed population atomically. Only explicitly permitted timing/shuffle overrides are accepted, never population or count changes. The persisted deadline is start UTC epoch time plus the effective limit, including time spent away from the application. Expiry is materialized on next question, status or submission; responses at or after the deadline are refused. Unanswered questions are not fabricated as incorrect evidence. A clock value before start fails closed; local wall-clock adjustments within a sitting remain a limitation. This is local Practice, not a proctored or tamper-resistant timing authority. No public launch UI yet.

## Terminal administration

Administration > Practice Exams > Create Practice Exam definition opens an explanatory authoring workflow. Select a parent program, one or more qualifications (independent of Learning mixing policy), genuine or synthetic content, and generated or fixed population. Generated count is bounded by the distinct eligible union; fixed revision selection is searchable and follows catalog ID order. Select default shuffling, optional time limit in seconds, and individual settings learners may override. The read-only review precedes explicit confirmation, defaulting to Cancel. Cancel at any stage writes no definition. Inspect Practice Exam definitions lists retained definitions across programs and displays their settings and fixed IDs without answer keys. A definition cannot be changed in place. Learner delivery remains subsequent work.
