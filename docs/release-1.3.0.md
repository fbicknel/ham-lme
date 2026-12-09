# ham-lme 1.3.0 — Phase IIIa

Learner-first improvements since v1.2.0:

- Timed expiration results and explicit continuation, extension, restart and resume actions.
- Distinct practiced and examination-coverage percentages with scoped weak/due study.
- Collapsible review families nested under coverage groups; reviews retain independent attempts and use the originating question population.
- Focused adaptive reinforcement with distinct scoped supplementary questions, elective reinforcement of missed mixers, durable decisions and dialog time excluded from study budgets.
- Mastery progress colors, configurable active mastery visibility and documented alternative reinforcement schedules.

The owner accepted 513 regression tests on PR #174 and manually verified the IIIa learner workflows. Menu context restoration and first-letter navigation (#175) are deferred, as are the question-editor learner-history requirements (#169).

## Release candidate acceptance

Do not tag or publish until the candidate passes these checks. Linux remains the acceptance platform. Close active application instances and back up the production database, configuration and subset library. Use copies, not live learner data, for isolated upgrade verification.

1. Merge the version-bump PR after Tests and Release packages CI pass. Pull the merged commit and run the local regression suite (expected 513 passing). Use the existing Python 3.13 development environment.
2. From a clean checkout, run `make release`. This runs tests, dependency audit, source scan, build, manifest signing and signed bundle verification. Review audit results; resolve any unacceptable findings before release. Follow [signed distributions](signed-distributions.md) for the authorized signing key and verification procedure.
3. In a dedicated Bash terminal from the checkout, prepare an isolated installation:

   ```bash
   REPO="$(pwd -P)"
   PYTHON313="$(command -v python3.13)"
   source scripts/acceptance-setup.sh
   pipx install --python "$PYTHON313" "$REPO/dist/ham_lme-1.3.0-py3-none-any.whl"
   command -v ham-lme
   ham-lme --version
   ham-lme init
   ```

   Confirm the executable is under `$TESTROOT/bin`, Python is 3.13, and the version is 1.3.0. Inspect the generated commented configuration, including the alternative schedules. Enable `show_active_mastery: true`, run init again and confirm the customized file is preserved. Acquire or copy official pools into the isolated database, validate them, and exercise adaptive study, review/resume and export from outside the checkout.

4. In a separate isolated environment, install the previous signed v1.2.0 wheel and use a copy of the existing v1.2.0 learner database and configuration (or create representative retained data under that version). Record session IDs, histories and mastery state. Upgrade to the candidate with `pipx install --force --python "$PYTHON313" "$REPO/dist/ham_lme-1.3.0-py3-none-any.whl"`, run init, and verify retained data, configured preferences, review lineage and pool integrity. The original backup must remain untouched.
5. Record local regression, signed packaging, clean installation and upgrade results before tagging or publication. Follow [release acceptance](release-acceptance.md) and [signed distributions](signed-distributions.md) for the remaining checks.
6. The owner prepares the draft and uses `make publish` to upload and verify the locally signed assets, following the documented release process. Publication is explicit and manual; CI-built packages are not covered by the local signed manifest.

Proceed to Phase IIIb only after owner release acceptance.
