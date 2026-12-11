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

## Learner Practice delivery

The main menu now includes Practice Exams > Take Practice Exam, Resume Practice Exam and Practice Exam results. Take lists administrator-defined examinations for the active program. Only permitted settings are offered, followed by a key-free review and default-Cancel confirmation. Resume and results list retained sittings across programs, independently of Learning history. Learners do not author definitions.

Use displayed numbers for single choice and comma-separated numbers for multiple selection (e.g. 1,3); Enter submits and persists immediately. No CREG, adaptive reinforcement prompts, instant correctness, instruction or previous-question navigation during delivery. Scroll long question text with arrows/Page Up/Page Down. F2 uses the existing figure viewer when a figure is present. Escape retains the sitting and returns to the menu; Ctrl-Q or :q confirms exit and :q! exits immediately. The deadline keeps running while away, in quit confirmation and while viewing figures. The countdown is based on the persisted local system-clock deadline; not an official proctoring mechanism. Expired and completed sittings have a key-free summary of score (correct / total), incorrect and unanswered, plus per-question outcome marks. Unanswered counts in the score denominator but produces no fabricated evidence. Detailed post-completion answer review and sitting management are subsequent work.

For integrity, **either** correct or incorrect responses are temporarily blocked when an overlapping unfinished adaptive Learning session exists, not just incorrect responses; otherwise rejection would reveal correctness. Finish or discard overlapping Learning before continuing Practice. Shared evidence is still recorded immediately on successful submission, so other Learning reports and local DB access are not restricted by this UI. No claim of confidentiality or proctoring. Actual desktop figure integration and visual terminal acceptance remain owner tests.

## Review and manage sittings

Practice Exams > Review Practice answers opens completed or expired sittings only, with incorrect/unanswered, incorrect-only or all-question filters. Review shows the frozen displayed question and choices, your selected positions, the correct positions, and outcome without changing mastery or retention. Archived sittings can be reviewed through Manage Practice sittings. Archive/restore is limited to completed or expired sittings and retains all evidence. Discard requires a warning and explicit default-Cancel confirmation, removes the sitting and its saved evidence, and reconstructs mastery/retention from surviving attempts. Definitions are immutable and retained. Overlapping unfinished adaptive Learning still blocks evidence removal. This remains a local Practice environment, not a proctored security boundary.

## Administrator-recorded source profiles

A source-constrained generated Practice definition is distinct from ordinary local uniform generation. Choose exactly one qualification, one or more of its effective sources, and an exact positive count per source. Record a provider blueprint reference (administrator supplied, not verified). The count is the sum of quotas. Each launch revalidates effective source publications, lifecycle and assignment eligibility, samples uniformly without replacement within each source regardless of learner mastery, and refuses a shortage or overlapping bucket instead of silently substituting. The retained scope contains the actual source and publication IDs/revisions, quota and selected exact question IDs. The built-in NCVEC source mapping is supported, including synthetic test content explicitly labeled as such. No claim that count alone reproduces a particular provider's real exam; subgroup/domain quotas, adaptive provider algorithms, scoring and authentication require explicit future profiles. The reference does not attest endorsement or authenticity.

Use Administration > Practice Exams > Create Practice Exam definition > Source profile, or for example:

```sh
ham-lme admin source list
ham-lme admin practice create demo-math "Blueprint practice" --qualification arithmetic --source-quota 12 2 --profile-reference "Provider blueprint revision 1"
```

Source ID and count above are illustrative. Learners cannot override scope, source quotas or population count. Existing timing and shuffle override permissions still apply; a faithful configuration must lock any provider-mandated settings. Local fixed and generated definitions retain their existing semantics.
