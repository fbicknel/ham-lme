# ham-lme 1.4.0 — Phase IIIa.1

Interface architecture improvements since v1.3.0:

- Simplified main menu and nested workflows with stable selection and one-level backtracking.
- Configurable menu palettes, centered or cascading layout, compact or relaxed spacing, preview and explicit Save/Cancel. Named palettes color the panels, not the surrounding terminal.
- Vim and arrow navigation, stable cascading panels with connected Unicode borders and an ASCII fallback.
- Selective search for records and detailed lists, with fixed-choice menus reclaiming the search row.
- Global menu quit: Ctrl-Q or :q with default-No modal confirmation; :q! exits immediately. Scoped terminal software-flow-control and signal policy with restoration on normal exit or exception unwinding.
- Improved release draft and required-asset preflight diagnostics.

No database schema change is intended. Existing learner history, mastery, configuration, examination controls and CLI workflows are retained. Some legacy-style leaf menus and forms remain; their presentation standardization is scheduled for IIIa.2 (v1.5.0 target) before IIIb. First-letter navigation remains deferred.

Owner accepted 709 regression tests on PR #191. Visual confirmation and signed release acceptance are separate requirements.

## Release candidate acceptance

Linux remains the acceptance platform. Close active application instances; back up production database, configuration, appearance preferences and subset library. Use disposable data or isolated copies for any tests that create, rename or delete records.

### 1. Regression and terminal acceptance

Merge the version-bump PR only after Tests and Release packages CI pass. Pull the merged commit and run the local regression suite using the Python 3.13 development environment (expected 709 passing).

The owner previously confirmed improved cascade stability, working global quit, and otherwise satisfactory behavior; do not infer the following unreported manual checks from the test count. Recheck representative workflows rather than repeating the entire v1.3.0 acceptance suite.

| Check | Expected result |
| --- | --- |
| Centered and cascading menus; classic and another palette; compact and relaxed spacing | Continuous borders and lineage, correct panel colors on neutral canvas, readable highlighting |
| Settings Preview, Cancel, Save and restart | Draft preview works, Cancel leaves previous appearance, Save persists; existing config.yaml unchanged |
| Vertical movement, depth changes, h/l and arrow keys, Esc/q | Panels stationary during vertical movement; shift on depth changes; return to launching item; horizontal movement does not activate leaf actions |
| Narrow and restored terminal sizes | Readable compact/fallback layout, no overlaps, retained selection |
| Search and fixed choices | Search finds folded records; fixed choices omit search; folding and multiple selection remain functional |
| Global quit from nested menu | Ctrl-Q and :q show centered overlay preserving backdrop, default No; cancel retains selection or text; :q! exits without confirmation |
| Terminal controls | Ctrl-S does not freeze output; Ctrl-C does not interrupt the TUI; after normal exit original terminal settings are restored |
| Representative learner workflows | New, Resume, Review, Repertoire coverage, Manage and subset workflows remain usable; backtracking preserves inputs and history |

For a terminal restoration comparison, record `stty -g` before starting the application and again after normal exit from the same terminal. Values should match.

### 2. Local signed distribution

From a clean merged checkout in the development environment, run:

```sh
python -m pip install -e '.[dev]'
make release
```

Review tests, dependency audit, source scan, build, signed manifest and bundle verification. Resolve unacceptable findings before proceeding. See [signed distributions](signed-distributions.md). Preserve any earlier release artifacts needed for upgrade testing outside the generated dist directory before running make release.

### 3. Clean installation

In a dedicated Bash terminal from the checkout, use the existing isolation script:

```bash
REPO="$(pwd -P)"
PYTHON313="$(command -v python3.13)"
source scripts/acceptance-setup.sh
pipx install --python "$PYTHON313" "$REPO/dist/ham_lme-1.4.0-py3-none-any.whl"
command -v ham-lme
ham-lme --version
ham-lme init
```

Confirm executable under $TESTROOT/bin, Python 3.13, version 1.4.0 and successful initialization. Acquire or copy official pools, validate them and exercise a representative examination and resume from outside the checkout. Save an appearance preference and restart; repeated init must preserve both the existing learner configuration and appearance file.

### 4. Isolated upgrade from v1.3.0

In a separate isolated environment, install the previous verified v1.3.0 wheel. Use a copy of representative v1.3.0 learner data and configuration, or generate retained data in that environment. Record session IDs, attempt histories, mastery, pool integrity and configuration checksums.

Upgrade using the candidate wheel:

```bash
pipx install --force --python "$PYTHON313" "$REPO/dist/ham_lme-1.4.0-py3-none-any.whl"
ham-lme --version
ham-lme init
ham-lme pool validate
```

Verify retained history, mastery, pool integrity and unchanged existing configuration; no schema migration is expected. Save/reload appearance settings and confirm the original backup remains untouched. Keep the original production environment separate.

### 5. Tag, draft and publication

Record owner regression, terminal, signed packaging, clean-install and isolated-upgrade acceptance before tagging. Follow [signed distributions](signed-distributions.md) and [release acceptance](release-acceptance.md). Sign and push v1.4.0 at the tested commit only after acceptance. After the Release packages workflow succeeds and creates the draft, run `make publish` to verify and upload missing locally signed assets and curated notes. Confirm the draft contains the wheel, source distribution, SHA256SUMS, signed bundle and detached signature. Review the draft and publish explicitly. The locally signed manifest does not authenticate the independent CI-built packages.

Proceed to IIIa.2 only after owner release acceptance.
