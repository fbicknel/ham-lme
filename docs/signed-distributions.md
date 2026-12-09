# Building and signing distributions

Use GNU Make, Bash, GNU coreutils, GnuPG, Git and Python 3.13 or newer on GNU/Linux.
Activate the development virtual environment and install the development extras.
The private signing subkey must be available locally; never commit it or CHECKSUM.

## Local release

Set the version in pyproject.toml and update the two literal artifact paths in
MANIFEST in a PR. The committed SIGNING-KEY.asc must contain the authenticated
public certificate matching the intended primary fingerprint.

From a clean, merged checkout:

```sh
python -m pip install -e '.[dev]'
make release
```

This checks the clean tree and public certificate, removes generated artifacts,
runs tests and security checks, builds the wheel and sdist, signs and verifies
CHECKSUM, and creates a detached-signed archive. It verifies the archive
signature in an isolated keyring and verifies the extracted files before
placing the bundle and signature in dist/. Failures stop the sequence.
The default primary fingerprint is BF3D477CBF25853AC9AB77FFE3776DA97E689D63.
Override with SIGNING_KEY=<full-primary-fingerprint> only when the committed
certificate matches. PYTHON selects the interpreter (default python).
GPG may prompt for the signing subkey passphrase.

```sh
make help
make test
make audit
make clean
make build
make checksum
make verify
make bundle
```

Individual targets are explicit steps, not automatic dependency chains.
Run them in the order shown for a fresh build. make clean removes build/,
dist/ and CHECKSUM, including previous local release bundles; preserve any
needed artifacts elsewhere first. make bundle refuses to overwrite an existing
bundle or signature. MANIFEST is intentionally literal, not glob-based.
Do not modify a signed archive in place. Dependency audit failures block the release. Bandit is report-only because
existing reviewed findings remain in the source; inspect its report before
acceptance or tagging. A new finding must be investigated before publication.
Do not bypass a dependency audit failure without review.

## Acceptance and publication

Test installation in an isolated environment using the [recipient guide](verification.md).
Confirm the expected signer, archive contents, version and application behavior.
The Makefile does not perform this interactive acceptance or create a tag.

After acceptance, sign and push the release tag at the tested commit.
The release workflow creates a draft with independently built artifacts and
unsigned SHA256SUMS. Wait for CI to finish, authenticate GitHub CLI (`gh auth login`), then run
`make publish`. This requires an existing stable draft and a clean checkout
at the signed, pushed tag. Before local artifact verification, it checks that the stable draft and required CI assets are accessible. If missing, it reports the observed Release packages workflow status and exits nonzero; inspect CI failures or access problems rather than assuming the draft is merely pending. Retry `make publish` once the workflow succeeds and the draft is ready. Other GitHub CLI lookup errors retain their diagnostics. It uploads only missing signed assets, downloads
and compares them, verifies the pinned tag and archive signatures, checks CI package checksums,
and adds or updates a marked curated notes section while preserving generated PR history.
Existing signed assets are checked before any upload. It refuses
published releases and mismatched existing assets. Review the draft and
publish manually; do not publish concurrently with this command.
Do not imply that the signed manifest covers independently built CI artifacts.
