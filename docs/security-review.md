# Security review

Initial Bandit audit: 9 findings, none high severity. B311 in engine and scheduler is noncryptographic exam randomization. B608 in engine interpolates only generated SQL placeholders; session deletion interpolates fixed table names. Values are bound. B404/B603 in figure_viewer concern intentional external viewer execution with an argument vector and hash-derived filenames, not shell execution. These findings are accepted in the reviewed contexts only; rules remain enabled.

B405/B314 addressed by defusedxml with DTD, entity and external-reference rejection. DOCX archives are limited to 128 MiB declared expanded size and 4096 members, with duplicate names rejected. Official HTTP redirects are checked before following. These limits are conservative implementation choices, not guarantees against all resource exhaustion.

Run `pip-audit` and `bandit -r src/ham_lme` after installing development dependencies. 

## Acceptance results (2026-11-29)

User-run pip-audit after hardening reported no known vulnerabilities; the unpublished ham-lme package was not auditable through PyPI. Bandit reported seven remaining reviewed findings (five low, two medium, zero high), with no suppressions. Fresh acquisition of all three official pools succeeded; database integrity and figure checksums passed. Configuration and plan loaders use safe YAML loading and schema validation. Figure resolution requires known image hashes. These are scoped reviews, not a guarantee of security.

Release infrastructure: action references pinned to resolved immutable commits, checkout credentials not persisted, build permissions read-only and publication write permissions isolated. Release build audits installed dependencies, excluding the editable local project. Installer downloads and redirects require HTTPS. The wheel checksum is not an independent publisher signature. The initial curl-to-shell bootstrap remains a trust decision; download and inspect the script first when appropriate. The new workflow and installer controls require CI and live acceptance. Future work: independently signed releases, broader resource-exhaustion testing, and periodic dependency/action updates.


## Security development policy — 2026-12-11

Owner directed that security testing and periodic security reviews be integral to Test Foundry development. The mandatory process is in development-workflow.md. Earlier code already accepted names, responses, configuration and radio documents; arbitrary generalized sources expand rather than create the untrusted-input boundary.

### Scoped review of generalized CSV acquisition (PR #224 head 271b6d256a5919896f4b099b6db1513da1291ef0)

Manual source inspection covered csv_adapter, pool_ingest, source_stage, admin_acquisition, catalog, catalog_admin, program_scope, engine, scoped_learning, session, question_presentation and export. CSV headings are mapped to an allowlist; source/question/revision identifiers, text, serialized choices and assignments are bound SQL values. The stage preview and commit use the same transaction-bound installer. Reviewed dynamic SQL uses generated placeholders or fixed internal table names. No SQL injection defect identified in this scoped path; this was not a full application audit. The new deterministic regression exercises staging, commit, assignment, question retrieval and preservation of existing database schema and learner evidence using SQL-like literal values. Tests operate on disposable fixtures.

### Initial expanded threat-review backlog

| Area | Review target / current limitation |
|---|---|
| SQL and persistent integrity | Bind values; allowlist any dynamic SQL identifiers; test malicious content through revisions, assignment, and downstream consumers. |
| Availability | Existing CSV byte cap is not a full bound on row count, choices, aggregate allocations, pathological text and report rendering; measure and establish limits. |
| Terminal output | Review untrusted control characters, escape sequences, misleading Unicode and long text in report/exam/error rendering. |
| Files and staging | Review symlinks, hardlinks, race conditions, permissions, temporary files and candidate authenticity; digest is not a signature. |
| Remote acquisition | Same-origin HTTPS redirects and size bounds do not constitute an SSRF defense; review network trust and deployment assumptions before exposing service endpoints. |
| Exports | Review formula injection if CSV export is added, sensitive learner evidence and safe output paths. |
| Roles and examinations | Current local Administration is not RBAC. Define trust model, identity, authorization and audit requirements before multi-user/official exam delivery. |
| Supply chain | Review dependencies, pinned actions, signed release verification, provenance and install bootstrap. |

These are review targets, not confirmed exploitable vulnerabilities or completed fixes. Prioritize import/terminal/resource/staging/remote boundaries before declaring Phase IIIb security complete. Weekly CI checks support, but do not replace, monthly human-assisted review and pre-release review. Record findings and remediation against exact commits; never infer a completed review from a scheduled job alone.

Initial #225 static scan (head 1c8d617c2a6b8df15e092ab2ed63e406bed9fc1a): 27 findings (20 low, 7 medium, 0 high); lower-severity findings are not blanket accepted. Review includes SQL construction, noncryptographic randomization, external viewer/chooser process invocation and literal Boolean false positives. Full disposition is a follow-up review obligation; no suppressions added.
