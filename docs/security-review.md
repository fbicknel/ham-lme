# Security review

Initial Bandit audit: 9 findings, none high severity. B311 in engine and scheduler is noncryptographic exam randomization. B608 in engine interpolates only generated SQL placeholders; session deletion interpolates fixed table names. Values are bound. B404/B603 in figure_viewer concern intentional external viewer execution with an argument vector and hash-derived filenames, not shell execution. These findings are accepted in the reviewed contexts only; rules remain enabled.

B405/B314 addressed by defusedxml with DTD, entity and external-reference rejection. DOCX archives are limited to 128 MiB declared expanded size and 4096 members, with duplicate names rejected. Official HTTP redirects are checked before following. These limits are conservative implementation choices, not guarantees against all resource exhaustion.

Run `pip-audit` and `bandit -r src/ham_lme` after installing development dependencies. Remaining manual review of other archive handling, YAML and release infrastructure is pending.
