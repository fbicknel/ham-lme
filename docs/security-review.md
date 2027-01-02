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

## Phase IIIb review — 2026-12-11

Baseline: main f2c030659aec0a4a1f37c17d73033ed04051ee23 (#231 accepted, 1327 local tests). Reviewed the exact #231 head 149c7f7598dda2325e63cfea35c43b1b2625b93d Tests workflow (48870835430, job 150286552373): 1324 passed, 3 skipped; 27 Bandit findings, 0 high/7 medium/20 low. Release packages 48870835488 passed dependency audit and packaging. This is a manual source review and CI-log review, not an independent penetration test or a complete vulnerability scan.

### Static finding dispositions (all 27, original scan locations)

| Rule / severity | Locations and count | Disposition and rationale |
|---|---|---|
| B608 medium | coverage.py:72; engine.py:175 (2) | False-positive injection indicators: generated comma-separated question marks only, values bound separately. |
| B608 medium | groups.py:64,80; session.py:119 (3) | Fixed literal SQL alternatives selected by Boolean conditions; IDs bound. |
| B608 medium | session.py:335; source_stage.py:39 (2) | Fixed internal table-name tuple, no external identifier interpolation; IDs bound. |
| B105 low | csv_adapter.py:45 (1) | False positive: lowercase Boolean token, not a credential. |
| B311 low | engine.py:136,171,172; question_presentation.py:57; scoped_learning.py:59 (two) (6) | Reproducible Learning/choice randomization, no secrets or proctored guarantees; Practice launch uses SystemRandom. |
| B311 low | selection_analysis.py:61; simulation.py:27,28; subsets.py:42; tui.py:331 (two) (6) | Analysis/simulation/subset sampling and screensaver position; not cryptographic operations. |
| B404/B603 low | desktop_viewer.py:4,14,27 (3) | Intentional subprocess via current interpreter and fixed module, argument vector, temporary directory, figure name from hash and verified stored image. Environment and renderer/image decoder trusted; not sandboxed. |
| B404/B603 low | file_chooser.py:5,37 (2) | Fixed chooser executable names resolved by PATH, fixed argument vector, no shell. Local PATH and account trusted. |
| B606/B607 low | uninstall.py:10 (2) | Intentional exec of sh via PATH with packaged script and separately supplied positional arguments. No external script concatenation. Local PATH and package integrity trusted; script refuses root and uses explicit confirmation. |

All sites reviewed in context; no rule suppressed or severity threshold weakened. Dispositions are limited to these versions and assumptions, not blanket waivers. Re-review on change. No observed SQL injection from these sites.

### Boundary findings and remediation in this slice

- Availability (medium): the local CSV facade previously opened arbitrary selected paths (including FIFOs) and the internal local adapter read without a byte cap. Both now use bounded regular-file descriptor checks, reject database/candidate inode aliases and handle nonblocking open. Regression coverage includes FIFO, directory and hardlink aliases.
- Availability (medium): a 64 MiB file may still have pathological row/choice counts and long text. Added explicit CSV record/physical-line/field/population bounds and normalized population/field checks; reject before installed mutation. Caps are conservative, not benchmarked memory/CPU limits.
- Terminal integrity (medium): generalized records could retain escape/bidi control characters in identifiers and prose. New normalized validation and CSV field checks reject these without altering legitimate punctuation, multiline content or Unicode text. Existing database content is not retroactively changed; other terminal producers (including metadata outside generalized ingestion) still need review.

### Remaining IIIb review work — not release clearance

1. Candidate-file review/commit races: facade digest checks and backend loads are separate reads, and the candidate is not authenticated. Review candidate byte bounds, exact verified-byte reuse, no-clobber staging and safe cleanup. Until corrected, private single-user directory and no concurrent editors are required. Do not expose staging to untrusted writers.
2. Review terminal rendering for already-installed content, external filenames and errors, including imported metadata and legacy formats. Verify rendering and resource behavior with long lines and unusual Unicode.
3. Remote fetch is local admin-configured HTTPS with same-origin redirects and transport byte cap; not an SSRF defense or hard overall deadline. Before any remote service/untrusted URL input, enforce network policy, redirect/DNS/egress validation and resource ceilings.
4. Provider-faithful Practice profiles are still not implemented; local uniform generated or fixed definitions do not establish official fidelity. Verify against #202 before release; no provider-fidelity or QTI conformance claim. Review privacy of exports and trusted-local storage/clock assumptions; RBAC and official proctoring remain future milestones.
5. CI checkout/setup actions use pinned revisions but runner logs warn about Node 20 deprecation. Review compatible action upgrades and signed release workflow before release. Manual visual/desktop acceptance and upgrade from v1.4.2 remain required.

Next: focused candidate integrity and bounds remediation, then remaining acceptance-gap and release review. A clean Bandit high-severity count and passing regressions are not sufficient release clearance.

### Candidate integrity follow-up (#232 accepted at 1364)

Reviewed both generalized and NCVEC staging, the administrative facade and legacy pull/discard. Previously, report/digest checks and installation payload were separate reads, NCVEC staging could overwrite a pending file, and JSON candidate reads were unbounded. This slice uses exact verified-byte reuse, bounded descriptor reads, no-clobber atomic publication, cooperating-writer locks and change detection before commit and cleanup. Legacy force/install cannot remove an unrelated pending review. Regressions exercise both backends, replacement, lock contention, size bounds and unsafe aliases. This closes the cooperative local workflow gap, not authenticity or arbitrary hostile filesystem races. Persistent locks rely on a trusted local directory and POSIX flock semantics; network filesystems are not qualified. Post-commit cleanup is not atomic with SQLite and a remaining file must be reviewed before removal. Remaining terminal and resource review, network trust constraints, provider fidelity and release acceptance remain open.

### Terminal presentation follow-up (#233 accepted at 1385)

The generalized input checks are insufficient for historical data, file paths, local names, diagnostics and legacy imports. Introduce a presentation-only text boundary for shared framed selectors, reports/forms, Learning wrapping and dynamic curses writes, command echo, human CLI output and argument errors, pool reports and acquisition retry errors. Replace control/format/surrogate/line-separator characters with spaces; explicitly preserve LF in prose and normalize CRLF only for rendering. Stored text, identity keys and machine-readable JSON remain unchanged. Conservative East Asian wide/fullwidth and combining-mark cell accounting reduces overflow in framed rows; not a complete grapheme/emoji or terminal-specific wcwidth implementation. Test hostile strings, historic labels, CLI errors, width bounds and original data preservation. This is output hardening, not a comprehensive terminal emulator, renderer or subprocess sandbox audit. No measured global rendering-memory bound yet.

### Resource consumption follow-up (#234 accepted at 1418)

CSV decoding now uses incremental UTF-8 with bounded physical readline instead of whole-document Unicode/StringIO copies. Bound malformed header/field excerpts and missing-identity diagnostics. The normalized adapter and installer enforce 256 KiB per-question and 64 MiB per-source aggregate UTF-8 text budgets (includes IDs, choices, keys and metadata per question). These constrain normalized amplification even when an internal adapter emits a small raw document with a large expanded population. The Linux CI probe separately exercises the configured population and near-byte limits through stage, review and commit, reporting elapsed time and process cumulative peak RSS. Probe-only 1.5 GiB address-space cap and 5-minute CI step timeout prevent unbounded benchmark execution. These are fixture-specific measurements, not a universal upper bound on memory, disk or CPU. Existing catalog size, review report expansion, candidate JSON structure, rendering, concurrent processes, remote acquisition and legacy document parsing can affect resource consumption. Preserve the existing local trust assumptions. No release clearance implied.


## IIIb diagnostic export review — 2026-12-12

Reviewed #242 at dc4a4ad88ef67c0959b6cdb2209423fb245600b3. Inspected the Learning snapshot serializer, completion and explicit export paths, SQLite file handling and the #242 CI reports. Package audit reported no known vulnerabilities in scanned dependencies. The editable application is excluded. Bandit reported 20 low, seven medium and zero high. The seven SQL indicators still use generated placeholders, fixed clauses or fixed internal table names with bound values. The low findings match the earlier Boolean token, non-secret randomization and local process-launch categories. No scanner settings changed.

**Medium, local file integrity.** Resolving the complete destination before replacement could redirect a write to an unrelated file. The database guard also omitted SQLite sidecar names. This change resolves the parent only, checks the leaf without following links, rejects nonregular destinations and database aliases, reserves the three conventional sidecar names and retains same-directory atomic replacement. New destination directories request mode 0700. Temporary files remain private. Regression coverage in tests/test_exchange.py includes generated and explicit paths, existing and dangling links, a database hard link, reserved names, file modes and regular replacement.

**Residual privacy risk.** Diagnostic JSON includes answer keys and learner history and may outlive rollback. Existing regular files can be replaced. The local user must control the parent directory and its ancestors. This does not protect against concurrent directory substitution, unrelated databases, identical generated names across working-directory exports or disclosure after the user copies a file. Phase V #238 covers general collision policy. No change to Practice access, learner authorization or automatic export policy. This focused review does not clear a release.


## IIIb release workflow review — 2026-12-12

Baseline #243 at 80de6b5763f9ca8d95a83ac5a0b0d94365df966e. Reviewed both workflow definitions, action release tags and the action.yml runtime declarations at the pinned commits. The earlier Node 20 deprecation warning is a workflow maintenance risk. Both workflows now use Node 24 actions pinned by full commit ID. Checkout v7.0.1 retains disabled credential persistence for both source trees. Python setup v7.1.0 retains Python 3.13. Upload v7.0.2 and download v8.0.2 retain a single named archive.

The previous build did not verify its downloaded output before a tag run. The read-only build now downloads the artifact, fails on digest mismatch, compares all files with the original dist directory and checks the SHA-256 manifest. The tag-only job checks the manifest again before the release command. Pull requests have no publishing step or write grant. Only the existing tag publication job receives contents write permission.

These checks address transfer integrity. They do not authenticate the builder, independently verify source signatures or replace owner signing and release review. The action sources and hosted runner were not independently audited. The pull request exercises the read-only path. Tag publication remains untested here.


### #252 package verification follow-up

At PR #252 the immediate download inside the upload job failed twice despite successful uploads. Verification now runs after the build in a separate read-only job. The build passes the upload ID and an independent SHA-256 digest of the sorted file hashes and filenames, including SHA256SUMS, as job outputs. Verification checks this inventory, artifact digest and package manifest. Only a successful build and verification allow the existing tag-only publication job to download the same ID and recheck the manifest. No write permission added. A failed verification can be rerun without rebuilding the packages. This change does not establish independent authenticity of the builder.


## IIIb pre-release review — 2026-12-21

Reviewed merged main `c885e3eb5b81d797f40c9153d2ad15823b18fc4c` (#257), with owner-confirmed 1546 local tests in 38.11s. Owner reported local pip-audit found no known vulnerabilities (unpublished local ham-lme 1.4.2 not auditable on PyPI); Bandit scanned 12,329 lines, zero excluded and 20 low / 7 medium / 0 high, confidence 9 medium / 18 high. The merged-head Tests workflow [50832233515](https://github.com/fbicknel/ham-lme/actions/runs/50832233515), job 156882165339, reported 1543 passed / 3 skipped and the identical scan, including individual finding locations. All 27 findings reconcile to the previous dispositions above: seven B608 fixed/generated SQL fragments with bound values; one B105 Boolean token; twelve B311 noncryptographic randomization sites; five B404/B603 viewer/chooser sites; two B606/B607 intentional uninstall process sites. Some line numbers have shifted. No new flagged sites, rule suppression or ignored files; previous dispositions remain context-specific.

PR #257 head `f244bdd0342e96bb86632818caed652fb5a0627f` Release packages [49702763298](https://github.com/fbicknel/ham-lme/actions/runs/49702763298) passed installed dependency audit, 1543 tests / 3 skipped, wheel/sdist, isolated installed upgrade 21 to 31, and separate downloaded package inventory/checksum verification. Publish step skipped by design. These are not signed local release artifact or tag acceptance.

Reviewed net source/workflow changes since `80de6b5763f9ca8d95a83ac5a0b0d94365df966e` (#243): answer color attributes, stored Practice profile metadata in read-only results, framed report roles/layout, completed-result filters/inspection, Practice answer review, Learning exit dialogs and the pinned workflow/artifact verification changes. New profile labels use safe_text and shared display boundary, query scope is the stored launch snapshot; result styling metadata is internally chosen rather than inferred from imported prose. Existing read-only completion gates and answer evidence remain; explicit Cancel is the default for destructive exit and compact mode resets it. Manual Practice acceptance confirmed; no new application trust boundary identified. No new confirmed release-blocking finding in this scoped local-use review. This is not a penetration test or a guarantee of absence of vulnerabilities.

**Reconciliation of earlier review backlog:** cooperative candidate integrity, terminal text hardening, bounded imports/resource probes, diagnostic export destination protection and pinned CI artifact transfer verification were addressed in the recorded slices. Residual risks remain: trusted local account/directory/PATH, no authenticity guarantee for untrusted candidate content or independent builder, no global resource bound or renderer sandbox, and private learner information/answer keys in exports. Remote acquisition is trusted local admin-configured HTTPS only; never expose it as an untrusted URL service without network/egress, DNS, redirect and deadline controls. Practice source quotas are administrator-defined, not official provider subgroup fidelity (#246 deferred to IIIe); local Administration is not authentication/RBAC or proctoring. Export collision policy #238 and public content exchange/licensing #209/#258 remain deferred. None of these limitations is silently lifted by v1.5.0. No new security claim for other platforms.

Version/package metadata and release notes only in the proposed next candidate; repeat CI, local test/dependency/static review and signed/clean-install/upgrade checks on the exact candidate commit before signing/tagging/publishing. Investigate any changed static/dependency finding; preserve security gates.

## 2027-01-02 — Pillow dependency review (#260)

Reviewed base `3e605cf792368aa0bbe84aadd0efe6ee1afb39fc`. The [upstream advisory](https://github.com/python-pillow/Pillow/security/advisories/GHSA-rr9w-vmjp-9cg9) identifies 13.1.0 as the first patched release for CVE-2026-137940 (moderate, availability). The previous lower bound permitted affected installations. Require Pillow >=13.1.0 for the desktop figure viewer. Keep the existing dependency audit and release gates intact.

The owner upgraded 13.0.0 to 13.1.0 and explicitly selected the active interpreter for pip-audit. It reported no known vulnerabilities with the editable project skipped. The full owner regression passed on #269. That verification covers the installed dependency. The new tests check the declared requirement, installed version and in-memory PNG, JPEG and GIF thumbnails. They do not exercise a graphical desktop or prove safety of arbitrary input. See the linked PR checks for the exact patch revision, full regression, static analysis, dependency audit and package upgrade. Repeat signed release verification on the release candidate before distribution.
