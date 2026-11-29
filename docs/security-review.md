# Security review

Initial Bandit audit: 9 findings, none high severity. B311 in engine and scheduler is noncryptographic exam randomization. B608 in engine interpolates only generated SQL placeholders; session deletion interpolates fixed table names. Values are bound. B404/B603 in figure_viewer concern intentional external viewer execution with an argument vector and hash-derived filenames, not shell execution. These findings are accepted in the reviewed contexts only; rules remain enabled.

B405/B314 addressed by defusedxml with DTD, entity and external-reference rejection. DOCX archives are limited to 128 MiB declared expanded size and 4096 members, with duplicate names rejected. Official HTTP redirects are checked before following. These limits are conservative implementation choices, not guarantees against all resource exhaustion.

Run `pip-audit` and `bandit -r src/ham_lme` after installing development dependencies. 

## Acceptance results (2026-11-29)

User-run pip-audit after hardening reported no known vulnerabilities; the unpublished ham-lme package was not auditable through PyPI. Bandit reported seven remaining reviewed findings (five low, two medium, zero high), with no suppressions. Fresh acquisition of all three official pools succeeded; database integrity and figure checksums passed. Configuration and plan loaders use safe YAML loading and schema validation. Figure resolution requires known image hashes. These are scoped reviews, not a guarantee of security.

Release infrastructure: action references pinned to resolved immutable commits, checkout credentials not persisted, build permissions read-only and publication write permissions isolated. Release build audits installed dependencies, excluding the editable local project. Installer downloads and redirects require HTTPS. The wheel checksum is not an independent publisher signature. The initial curl-to-shell bootstrap remains a trust decision; download and inspect the script first when appropriate. The new workflow and installer controls require CI and live acceptance. Future work: independently signed releases, broader resource-exhaustion testing, and periodic dependency/action updates.
