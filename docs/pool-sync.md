# Official pool acquisition and synchronization

Official publication pages (baseline verified 2026-11-27):
- T: https://www.ncvec.org/index.php/2026-2030-technician-question-pool (2026-02-19; 2026-07-01 through 2030-06-30)
- G: https://ncvec.org/index.php/2023-2027-general-question-pool-release (2026-02-04 sixth errata; 2023-07-01 through 2027-06-30)
- E: https://www.ncvec.org/index.php/2024-2028-extra-class-question-pool-release (2026-02-04 fourth errata; 2024-07-01 through 2028-06-30)

Discover new revision links from publication pages; never silently select ambiguous candidates. Future four-year cycles require registry updates or separately validated discovery. Preserve original documents and diagrams by SHA-256 with source URL, acquisition time and HTTP validators.

## Commands (target behavior, not yet implemented)

- pool pull: check remote unless a candidate is staged; validate and stage.
- pool pull --dry-run: synonym for default.
- pool pull --force: unconditional download, compare, stage.
- pool pull --commit: remote check and atomic installation without manual review.
- pool pull --force --commit: unconditional download and atomic installation.
- pool review / commit / discard / status / history / validate: local operations.
- --dry-run and --commit are mutually exclusive.

Persistent staging survives restart. Failed acquisition, validation or commitment preserves installed state and existing staged candidate. Commit checks the installed baseline and installs exactly the reviewed candidate without networking.

Hash source bytes, canonical question records, and normalized content independently. Source order is irrelevant. Content equivalence across identifiers or safe answer permutations is a candidate match, not proof of semantic equivalence. Compare fields to report differences, but install complete question groups atomically. Preserve previous versions, exam snapshots, local classifications and withdrawn identifiers. Missing questions require investigation. Future pools must not activate early.

Repeated identical pulls must not mutate installed question records. Audit metadata may change. Validate all source assets and candidate records before activation.

## Delivery stages

Acquisition primitives and provenance first; parsing and validation next; persistent staging, synchronization and CLI afterward. This document is a specification, not a claim that these commands exist.
