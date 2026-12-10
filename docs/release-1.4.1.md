# ham-lme 1.4.1 — Phase IIIa.2

Corrective interface consistency update following v1.4.0:

- Settings participates in the actual cascading main-menu ancestry, with live picker previews and draft Save/Cancel retained.
- Fixed-choice menus and record selectors share framed presentation, palette roles and continuous borders, preserving search, folding, multi-selection, highlighting and compact fallback.
- Forms and literal text prompts use the same appearance, focused-field scrolling, validation and quit confirmation without changing stored input.
- Notices and standalone timed-expiration results wrap and scroll. Empty official repertoire displays an explanatory notice with database and pool-status guidance rather than an all-disabled selector. A populated repertoire without weak or due questions explains the empty focused scope and directs learners to standard adaptive study.
- Regression coverage includes populated and empty official-mode repertoire workflows and path-independent wrapped notice assertions.

No database schema change, learning policy change or active examination redesign. First-letter navigation remains deferred. CLI formats, learner evidence, history and configuration remain compatible.

Owner accepted 766 local regression tests through PR #197. Both CI workflows passed on that PR. The earlier empty-repertoire report was traced to an isolated acceptance environment with no official pools; normal CLI coverage was confirmed. Manual terminal and release acceptance remain separate.

## Release candidate acceptance

Linux remains the acceptance platform. Back up production database, configuration, appearance preferences and subset library. Use disposable data or isolated copies for any test that changes records. Do not reset production data.

### 1. Regression and terminal acceptance

After the candidate PR passes both CI workflows and is merged, use a fresh development terminal:

```bash
cd ~/project/ham-lme
# Activate your Python 3.13 development environment first.
command -v ham-lme
python -m pip install -e '.[dev]'
ham-lme --version
ham-lme pool status
ham-lme analyze coverage
make test
```

Expect v1.4.1, the intended development executable and database, and 769 local passes (expected after the focused-study notice correction). A pyenv shim is normal; `pyenv which ham-lme` identifies the executable behind it. The executable must not come from an earlier isolated acceptance directory. Check XDG paths if results are unexpected.

Representative manual checks:

| Check | Expected result |
| --- | --- |
| Settings in cascading mode; preview, Cancel, Save and restart | Real ancestry, stable connected panels, draft preview and persistence |
| Fixed choices and searchable/foldable/multi-select records | Shared borders and palette; retained selection, search and folding; no unwanted search row |
| Centered and cascading layouts, two palettes, compact and relaxed spacing | Consistent highlighting and spacing, readable panel and canvas |
| Form and text prompt: long input, validation, backtracking, resize, quit declined | Focus and entered values retained; no clipping of active control; literal colon input |
| Coverage with official pools | Percentages reconcile with CLI (rounded); selectable Total and available classes; correct scoped study actions |
| Empty repertoire in disposable environment | Readable explanatory notice; long path and command accessible by scrolling; Enter/Esc back |
| Fresh official pools, no weak/due evidence | Coverage selectable; focused scope explains unavailable options and returns to coverage; standard adaptive study remains available |
| Reports, saved confirmations and errors | Readable details, appropriate search/scrolling, correct return to prior screen |
| Timed expiration and duration entry | Results scroll, duration/error visible when space permits, E/U/R/Q/Esc semantics unchanged |
| Representative learner workflows | New, Resume, Review, Manage, subsets and existing history remain usable; active exam behavior unchanged |

Address any defects before signing/tagging. A regression count does not establish these manual results.

### 2. Local signed distribution

From a clean merged development checkout, preserve the verified v1.4.0 wheel outside dist for upgrade testing, then run:

```bash
make release
```

Review tests, dependency audit, source scan, build, signed manifest and bundle verification. Resolve unacceptable findings. See [signed distributions](signed-distributions.md).

### 3. Clean installation

Open a dedicated fresh Bash terminal from the checkout. Do not use this terminal for normal development afterward.

```bash
REPO="$(pwd -P)"
PYTHON313="$(command -v python3.13)"
source scripts/acceptance-setup.sh
pipx install --python "$PYTHON313" "$REPO/dist/ham_lme-1.4.1-py3-none-any.whl"
command -v ham-lme
ham-lme --version
ham-lme init
ham-lme pool status
```

Verify executable under $TESTROOT/bin and version 1.4.1. A new database has no pools until acquired or copied; verify the empty notice before acquiring official pools, then validate them and exercise representative coverage and examination/resume workflows. Save appearance preferences and verify repeated init/restart retains them. Close the dedicated terminal when finished; opening a new desktop terminal restores the normal environment. Do not rely on cd or virtual-environment activation to undo isolation.

### 4. Isolated upgrade from v1.4.0

In another dedicated fresh terminal use the isolation script and install the verified v1.4.0 wheel. Use representative retained learner data in that isolated directory, not the live production database. Record pool status, coverage, examination identities, attempt history, mastery and configuration/appearance checksums.

```bash
pipx install --force --python "$PYTHON313" "$REPO/dist/ham_lme-1.4.1-py3-none-any.whl"
command -v ham-lme
ham-lme --version
ham-lme init
ham-lme pool validate
ham-lme analyze coverage
```

Set REPO and PYTHON313 before sourcing the isolation script in this terminal as in step 3. Confirm retained history, mastery, coverage, configuration and appearance; no schema migration expected. Close the isolated terminal after verification.

### 5. Tag, draft and publication

Only after owner regression, manual terminal, signed packaging, clean installation and isolated upgrade acceptance, sign and push v1.4.1 at the tested commit. After Release packages creates the draft, run `make publish` to verify and upload the required signed local assets and curated notes. Confirm wheel, source distribution, SHA256SUMS, signed bundle and detached signature. Review the draft and publish explicitly. The locally signed manifest does not authenticate the independent CI-built packages. See [release acceptance](release-acceptance.md).

Proceed to IIIb only after owner release acceptance.
