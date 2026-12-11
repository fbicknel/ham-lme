# Internal answer handling

Learning scope bounds the eligible repertoire; it is not a separate examination category. Answer format determines how a response is represented and evaluated, independently of scope, session policy and presentation.

`answer_formats.ChoiceKey` carries format and stable original correct choice IDs. `ChoiceResponse` supplies a nonempty tuple of one-based positions in the **actual presented order**, not original labels. The evaluator receives that order as a tuple of distinct stable choice IDs. At least two choices are required; there is no four-choice or alphabetic limit at the evaluation boundary.

Supported handlers:
- Single choice: exactly one correct identity and exactly one selected position. True/false is a two-option single-choice item.
- Multiple selection: one or more correct identities and one or more selected positions. Order does not matter. A response is correct only when the selected identities equal the complete correct set. Extra or missing selections score incorrect; duplicate or out-of-range positions are rejected. This initial binary correctness policy does not define partial credit or official examination grading.

`evaluate_choice` returns the format, normalized displayed positions, original selected IDs and correctness. It does not read or invent confidence. `evaluate_learning` separately requires explicit C/R/E/G confidence and composes it with that result. Correctness is independent of confidence. The existing legacy `engine.evaluate` accepts A–D plus CREG as before, delegates to single-choice scoring, and returns the unchanged legacy Attempt fields.

This is an internal Python boundary, not a public interchange schema. Future free-text, numeric tolerance, matching and ordering need their own typed response/key and evaluation handlers; unsupported formats are rejected. Schema 27 adds typed source ingestion and an immutable serializable choice-presentation model (see database.md). Schema 28 integrates typed snapshots and attempts into conventional/adaptive Learning, with the same mastery and retention evidence ledger; terminal answer entry and feedback are subsequent work. Practice evidence policy, partial-credit scoring, official exams and UI entry are not implemented here.

## Terminal entry

Typed questions display numbered choices and explicitly indicate single or multiple selection. Enter `1-C` for a single choice or `1,3-R` for multiple selections: commas separate selected positions and a required hyphen separates confidence. Positions can contain multiple digits. Confidence remains C/R/E/G; lowercase confidence is accepted. No spaces are required (Space retains its existing pause action). Instant mode submits only a complete validated response; otherwise Enter submits. Backspace edits and Escape clears. Legacy A-D plus CREG retains its existing syntax. Feedback shows selected positions, correct positions, missed correct choices and incorrect selections, with color and text markers. Typed and legacy questions may appear in the same Learning examination. Generalized program selection and ordinary Learning creation are available through Settings and the CLI (see program-navigation.md).
