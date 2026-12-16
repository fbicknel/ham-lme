# Question authoring and grading decisions

Recorded 2026-12-15. The examples describe future authoring. For files accepted today use the [current CSV specification](source-acquisition.md).

## Proposed sequence

| When | Work |
| --- | --- |
| IIIb now | Finish terminal and upgrade acceptance. Keep single-choice (including true/false) and multiple-selection with exact-set grading. |
| IIIc first | Add grouped CSV records alongside the existing importer. Verify equivalent imports of the same choice questions. |
| IIIc next | Prioritize numeric tolerance and text responses. Follow with quantities and unit conversion, matching and ordering. |
| Later authoring candidates | Classification, multiple blanks, dates and times. Revisit mathematical equivalence separately. No release commitment. |
| IIId | Keep evidence per question when using new answer kinds for guided study. |
| IIIe planning | Resolve composite question counting with examination blueprints. Consider instructor grading and permissions. |
| Beyond Phase III | Revisit hotspots, diagram labeling, essays, observed demonstrations and file submissions as delivery and grading capabilities permit. |

Keep response format, scoring policy and confidence independent. Partial credit, penalties, numeric precision and allowed units are policy choices. Existing grading remains unchanged.

## Grouped CSV

Declare the question once with ID, revision, wording and answer kind. Each following choice supplies the question ID, choice ID, text and correctness. No record-type column is required.

```csv
CLK-001,1,How many minutes are in an hour?,single-choice
CLK-001,a,30,false
,b,60,true

CLK-002,1,Select the even numbers.,multiple-selection
,a,2,true
,b,3,false
,c,4,true
```

- Blank question IDs on answer rows inherit the current question. Always supply the choice ID. Allow blank lines between blocks. Repeat question IDs where possible. Sorting a sheet with inherited IDs can silently attach answers to the wrong question.
- Keep the first block for each question ID within a file. If an ID resurfaces after a different question, warn once with both line numbers. Ignore the entire repeated block, including inherited answers, even if the revision differs. Resume with the next distinct block. Count skipped blocks in review.
- Reject orphan choices and mismatched IDs with line diagnostics. Never infer a missing parent from answer text. Preserve choice validation and staged review. Decide format detection and placement of optional question metadata before implementation.

## Text grading

```csv
GEO-001,1,List at least two major cities in Germany.,text,2,+
,/(?i)berlin/
,/(?i)hann?over/
,/(?i)m(unich|ünchen|uenchen)/
,!Paris
```

- Each answer row earns at most one credit. Repeated matches and spelling variants on the same row count once. Munich and München together earn one credit.
- Require at least the specified number of distinct matches (default one). Strict grading rejects unmatched content apart from ordinary separators. Match whole answers so Berliner cannot satisfy Berlin.
- Optional `+` permits unmatched prose. It also lets an unlisted wrong city pass. An explicit `!` prohibition overrides permissive grading. With the example above, Berlin and Hanover pass in a sentence. Adding Paris fails.
- Allow literals and slash-prefixed regular expressions. The closing slash is optional at end of field and required before trailing literal text. Validate imported patterns and bound pattern size, response size and execution cost. Include adversarial tests before enabling regex grading.
- Explore pool defaults such as `@ignore` for filler words and `@case` for capitalization, with question overrides. Finalize escaping, overlapping matches and directive syntax when implementing text responses.

## Composite questions

A shared passage, scenario or figure can support several independently graded questions. Keep the group together during selection and randomization. Decide how groups consume exam length and distribution quotas and how subquestions contribute to coverage and mastery before enabling them.
