# Database foundation

Call migrate(path) explicitly to create or upgrade a database. connect(path) enables foreign keys but does not migrate. Migration version is stored in SQLite user_version.

Synthetic seed(path) creates 30 current active questions, three withdrawn questions and three historical revisions. It refuses a database with existing pools. Fixtures are fictional and not study material. Figure references are placeholders until figure support is implemented.

Pool revision identity is distinct from official question identity. Correct answer references are deferred foreign keys. Import validation must additionally enforce exactly four choices and required topic coverage. Attempt/session tables and production import validation are deferred to subsequent milestones.

Run pytest -q after editable installation.


### Focused adaptive mixer decisions

The additive Issue #167 migration adds `adaptive_exam.focused` (default false for existing sessions) and `adaptive_mixer(session_id, position, decision)`. A row identifies a supplementary presentation by its immutable examination position; a null decision means no incorrect-answer decision was requested, and pending, reinforce and defer encode the durable decision state. The foreign key cascades on presentation deletion. No historical attempts, snapshots or mastery events are rewritten by this migration.

## IIIb catalog foundation (schema 22)

Programs have stable codes; qualifications and subjects have stable codes scoped to a program. Subjects form a parent/child forest independent of qualification, with same-program parent integrity, no fixed nesting depth, and stable ordering. Parent and identity are immutable in this initial slice; taxonomy editing/reparenting requires a later explicit design. Labels may repeat across programs and subjects. Existing amateur radio qualifications T/G/E are seeded. The read-only `legacy_pool_scope` view projects every existing pool revision, including synthetic and historical, into the amateur-radio namespace without duplicating pool identity or rewriting data. `catalog.py` exposes read queries. Legacy `topic`/`question_topic` tags remain intact; do not infer subject hierarchy or merge tags by label. Generic pool storage, subject assignments, selection and answer-format migrations follow separately. A schema-21 upgrade uses the existing verified backup and atomic migration mechanism; old table rows and snapshots are unchanged. Older binaries reject newer schema versions; preserve the backup for rollback.
