# ham-lme 1.5.0 — Phase IIIb generalized examination architecture

Proposed release candidate; not yet accepted, signed, tagged or published.

## Highlights

- Program and qualification catalogs; independent sourced question assignments, publication lifecycle and exact revision identity, shared-question mastery and scoped learning while preserving amateur radio workflows.
- Generalized source adapters and staged acquisition; bounded CSV import and diagnostics, example non-radio material; variable-count single-choice and exact-set multiple-selection Learning with explicit CREG.
- Local Administration for programs, qualifications, sources and Practice definitions; this is a navigation separation, not multi-user RBAC.
- Distinct Practice Exams (fixed, uniform-generated, or administrator-defined source quotas), persisted timing/options and answer evidence, separate from Learning and future Official Exams. No CREG in Practice and no correctness during an active Practice exam.
- Shared completed examination dashboard, read-only answer inspection, retained launch provenance and improved responsive terminal presentation; consistent Learning checkpoint/save/discard commands.
- Direct migration from v1.4.2 schema 21 to schema 31, verified pre-migration backup and retained question/attempt/mastery history. Security and resource hardening for generalized imports, staging, terminal output, exports and CI artifact transfer.

No claim of official provider blueprint fidelity, QTI conformance, official/proctored delivery, multi-user authorization, or non-Linux platform acceptance. Instructional/question authoring, numeric/free-text and other answer formats, concept coverage, provider-specific blueprint rules (#246), named export control (#238), and #258 research/UI remain deferred.

Owner confirmed 1546 passing tests at merged #257 and all remaining manual Practice checks. The pre-release security record is scoped to the prior tested commit; repeat checks for the final candidate. See [development checkpoint](development-status.md), [Phase III roadmap](phase-iii.md), and [security review](security-review.md).

## Release candidate acceptance

Linux / Python 3.13. Close active application instances, back up production database, config and subset library. Never use live learner data for destructive or isolated migration testing.

1. Review and merge the version-bump PR only after Tests and Release packages CI pass. Pull the merged commit, activate the normal development environment, verify `ham-lme --version` and run `pytest -q` (expected baseline 1546). Review dependency audit and Bandit including all low/medium findings; no new unreviewed finding or failed audit is acceptable. Recheck exact candidate diff and outstanding Learning visual dialog/resize checks if not already confirmed. Use `python scripts/iiib_acceptance.py --review` for disposable terminal data, not production.
2. Preserve verified v1.4.2 wheel/bundle outside generated `dist/`. In the clean tested checkout, run `make release`. Inspect all test, dependency, static, build and signing results. Verify checksum manifest, signer and detached-signed bundle under [signed distributions](signed-distributions.md) and [recipient verification](verification.md).
3. Clean installation: Open a fresh dedicated Bash terminal in the accepted repository. Run:

   ```bash
   REPO="$(pwd -P)"
   PYTHON313="$(command -v python3.13)"
   source scripts/acceptance-setup.sh
   pipx install --python "$PYTHON313" "$REPO/dist/ham_lme-1.5.0-py3-none-any.whl"
   command -v ham-lme
   ham-lme --version
   ham-lme init
   ham-lme pool status
   ```

   Verify executable is inside `$TESTROOT/bin`, version 1.5.0 and fresh configuration; acquire/validate official pools and exercise representative radio Learning, resume, read-only results and generalized synthetic import/Practice workflows as available. Verify repeated init preserves settings. Close the dedicated terminal to leave isolation; do not use its child shell for normal development.

4. Isolated upgrade: In another fresh terminal, set REPO and PYTHON313 before sourcing the isolation setup as above. Install the separately preserved, verified v1.4.2 wheel (use its absolute path) then initialize/populate disposable data with a completed and unfinished Learning exam. Record coverage, history, mastery, configuration and logical DB evidence. Install the new wheel into that same isolated environment:

   ```bash
   pipx install --force --python "$PYTHON313" "$REPO/dist/ham_lme-1.5.0-py3-none-any.whl"
   command -v ham-lme
   ham-lme --version
   ham-lme init
   ham-lme pool validate
   ham-lme analyze coverage
   ```

   Confirm schema 21 → 31, verified private original backup, retained question snapshots, attempts, mastery, configuration and resume; repeated init does not create another migration backup. For automated representative migration fixtures see `tests/test_iiib_upgrade.py` and the isolated installed upgrade probe `tests/wheel_upgrade.py` in CI. Close the isolated terminal after verification. Compare logical history across schema changes rather than requiring identical upgraded file hashes.
5. Only after owner accepts all above, sign and push v1.5.0 at the tested commit. Wait for Release packages build, read-only artifact verification and tag-only draft creation. Run `make publish` to verify and upload signed assets and curated notes. Check wheel, sdist, SHA256SUMS, signed bundle and detached signature; the local signed manifest does not authenticate the independent CI packages. Review draft and publish explicitly. Preserve v1.4.1 and v1.4.2 releases; record release acceptance before closing completed issues and starting IIIc.
