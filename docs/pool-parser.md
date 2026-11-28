# Pool parser

The parser reads official DOCX XML without writing to SQLite. Withdrawn
records retain their identifiers and have no invented answers.

Figure identity is established by a reviewed SHA-256 registry, not by
ZIP member order. Unknown media fails closed. New image revisions require
review and a registry update. E73 and E92 are normalized only for lookup;
the source question wording is unchanged. Question fingerprints include
the exact referenced image bytes.

All questions currently retain official answer order. Semantic shuffle
classification is deferred rather than risking incorrect answer semantics.

Run pytest -q with the three official DOCX files in data/pool-sources
to exercise the full-pool acceptance tests. Without those files, the
three acceptance cases are explicitly skipped. The unit tests use
synthetic fixtures and require no network access.
