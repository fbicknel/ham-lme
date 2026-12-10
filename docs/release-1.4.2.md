# ham-lme 1.4.2 — Focused-study notice correction

A small follow-up to the published v1.4.1 interface consistency release. When an installed official repertoire has no weak questions or due retention reviews in the selected scope, Repertoire coverage now explains why focused study is unavailable, directs the learner to standard adaptive study, and returns to the coverage selector. Previously all three focus choices were disabled without explanation.

No selection-policy, learner-evidence, database-schema or active examination command changes. Existing focused modes remain selectable when eligible. #199 and #200 remain future IIIb work. The published v1.4.1 tag and signed artifacts must remain unchanged.

## Acceptance

Linux, Python 3.13. Both CI workflows must pass before merge. From the normal development checkout after merge:

```bash
git pull
python -m pip install -e '.[dev]'
ham-lme --version
make test
make release
```

Expect v1.4.2 and 769 local regression passes (766 prior accepted plus three new integration cases). Review audit output and confirm the signed distribution verifies all eight manifest files. Preserve earlier release artifacts outside dist. Use dedicated disposable acceptance terminals; close them when done rather than reusing them for development.

### Clean installation and focused-study checks

Use a new isolated environment as described in [release acceptance](release-acceptance.md), installing dist/ham_lme-1.4.2-py3-none-any.whl. Verify version, init, empty official repertoire notice, then acquire and validate official pools. Before answering questions, select Total and a populated class in Repertoire coverage; the focused-scope notice must explain that unseen questions are not weak/due and guide the learner to New examination > Configure examination > Standard adaptive examination. Back returns to coverage; no examination is created. Then generate weak evidence with a standard adaptive examination and verify focused options are selectable and retain/resume works. Recheck appearance preference persistence and representative terminal workflows from the [v1.4.1 checklist](release-1.4.1.md).

### Upgrade with retained data

Reuse an existing dedicated isolated v1.4.1 acceptance environment with retained learner records and preferences, or create one from the verified published wheel. Before upgrade, capture `ham-lme pool status`, `ham-lme analyze coverage`, `ham-lme list --all`, representative session exports and configuration/appearance checksums. Close the application. In that terminal:

```bash
pipx install --force --python "$PYTHON313" "$REPO/dist/ham_lme-1.4.2-py3-none-any.whl"
command -v ham-lme
ham-lme --version
ham-lme init
ham-lme pool validate
ham-lme analyze coverage
ham-lme list --all
```

Ensure REPO is the absolute checkout path and PYTHON313 points to the desired interpreter. Verify isolated executable, identical retained evidence, unchanged configuration and appearance; no migration expected. If the earlier v1.4.0 upgrade has not been verified, repeat in the retained isolated v1.4.0 environment. Do not copy or modify live data for testing.

### Publish

After owner regression, manual, signed build, installation and upgrade acceptance, sign and push **v1.4.2** at the tested commit. After Release packages creates its draft, run `make publish`; verify all five assets, review the draft and publish explicitly. See [signed distributions](signed-distributions.md). Never move or delete the published v1.4.1 tag. Proceed to IIIb after release acceptance.
