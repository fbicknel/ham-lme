# ham-lme 1.0.0

First stable Phase I release.

## Features
- Official Technician, General and Amateur Extra pool acquisition and revision validation.
- Conventional practice and adaptive mastery with configurable reinforcement intervals and cycle budgets.
- Confidence-aware responses, randomized safe answer choices, retained sessions, targeted review and diagnostic JSON exports.
- Terminal interface with immediate evaluation and official figure viewing.
- User configuration and data stored independently of the installation.
- Linux installation and upgrade through pipx and GitHub release packages.

## Security
Official DOCX parsing rejects DTDs, entities and external references, with archive limits. Source redirects are validated. Installer downloads require HTTPS and wheel checksums are verified. Release actions are pinned and dependency auditing gates packaging. See [security review](security-review.md).

## Acceptance
Phase I interactive, packaging, clean installation, upgrade, dependency and static analysis, and hardened pool acquisition acceptance completed during development. The owner confirmed the final installer test. Final 1.0.0 build CI and published-wheel smoke/upgrade acceptance remain release-specific checks.

## Compatibility and limitations
Python 3.13 or newer; Linux is the tested platform. No new database migration in this release preparation. Back up existing data before upgrading. Official pool cycle registry requires updates for future cycles. Independent release signing and generalized examination support are future work. Conventional practice is not guaranteed to reproduce official examination composition.

MIT license; third-party materials retain their applicable terms.
