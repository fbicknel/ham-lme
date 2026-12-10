# Generalized source staging

Internal Python interface; not a public interchange format or command-line contract.

- `source_stage.stage(db, candidate, source, original_bytes, assignments=())` validates the normalized source and optional qualification assignments using the same transactional installer as direct acquisition. All database writes are rolled back; only the private local candidate is saved.
- `stage_local(db, candidate, document, adapter, assignments=())` reads original bytes once and passes them and the resolved file URI to an internal adapter. The adapter asserts identity, provenance and kind; the file name is not an identity. No public JSON/YAML/CSV profile or QTI conformance is defined.
- `review(candidate)` returns publication identity, effective dates, checksum, per-status populations, added/missing/revised/status/reference changes, assignments, pending subset decisions and instructional reconciliation records without opening the database.
- `commit(db, candidate)` checks the saved baseline and repeats installation and report generation in one write transaction. A changed baseline or review fails closed and retains the candidate. An unchanged reviewed candidate installs and is removed after commit.
- `discard(candidate)` removes a validated candidate, without changing the database.

Candidate data contains original document bytes and normalized records. Treat it as private local data; its checksum is not a signature. The conservative baseline covers source/catalog/instructional state across the database, but not learner evidence. Learner answers between stage and commit do not invalidate the candidate. Missing effective start defaults are resolved by the installer; if the date changes before commit, restage. No implied retirement of missing identities, provider authority, or automatic subset inclusion.

The existing NCVEC acquisition and staging implementation remains unchanged. Registry/discovery, configured remote adapters, administrative UI and public exchange-format investigation follow in separate slices.
