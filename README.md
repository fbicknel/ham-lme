# ham-lme

A terminal-based amateur radio examination and adaptive mastery practice application.

## Installation (Linux)

For an OpenPGP-authenticated release, follow [Signed distribution bundles](#signed-distribution-bundles) below. The online installer is a separate installation method.

Requires Python 3.13 or newer, pipx, a terminal with curses support, and internet access for official pool downloads. Figure viewing additionally requires a desktop image viewer and xdg-open.

Install the latest stable release and run interactive setup:

```sh
curl --proto '=https' --proto-redir '=https' -fsSL https://raw.githubusercontent.com/fbicknel/ham-lme/main/install.sh | sh
```

The installer requires curl, pipx, sha256sum and Python 3.13 or newer. It verifies the wheel checksum and installs without sudo. To select a specific interpreter, set `PYTHON` on the `sh` side of the pipeline. See [installer documentation](docs/installer.md) for details and the inspect-before-execution alternative.

Alternatively, install a specific stable release from GitHub:

```sh
pipx install --python python3.13 'git+https://github.com/fbicknel/ham-lme.git@v1.0.0'
pipx ensurepath
```

Open a new terminal if needed. If Python is managed by pyenv, use the absolute path returned by `pyenv which python` while Python 3.13 is selected instead of `python3.13`. Alternatively, from a local checkout, run `pipx install --python python3.13 .`.

## First run

If you used the one-command installer, setup has already run; you can proceed directly to the examination command. For manual installations:

```sh
ham-lme --version
ham-lme setup
ham-lme exam --adaptive --questions 10 --instant
```

Answer with A–D followed by C, R, E or G for confidence. Use `q` for the quit menu. Run `ham-lme --help` for commands.

Initialization creates the database and a commented configuration template if absent. Existing configuration is never overwritten. See [data locations](docs/data-locations.md) and [configuration](docs/configuration.md).

## Upgrading

Close active examinations and back up your SQLite database before upgrading.

Run the same one-command installer again to install the latest stable release. For release-wheel installations, use the installer rather than `pipx upgrade`, which may refer to the original wheel location. The installer runs setup without replacing existing configuration.

For an installation from a local checkout, update the checkout and reinstall from it instead. Existing data and configuration remain outside the installed package. For a nondefault database, specify its path with `--db PATH` before `init` and other commands.

For a tag-pinned installation, install the desired newer tag explicitly with `pipx install --force --python python3.13 'git+https://github.com/fbicknel/ham-lme.git@NEW_TAG'`, replacing `NEW_TAG` with the release tag.

## Signed distribution bundles

The signed bundle provides an authenticated alternative to the online installer.
The examples below use release 1.0.1. Obtain both files from the
[release page](https://github.com/fbicknel/ham-lme/releases/tag/v1.0.1)
or directly from the publisher:

- `ham-lme-1.0.1-distribution.tar.gz`
- `ham-lme-1.0.1-distribution.tar.gz.asc`

You need GnuPG, Bash, GNU coreutils, tar, Python 3.13 or newer and pipx.

### 1. Establish trust in the signing key

The publisher's primary OpenPGP fingerprint is:

```text
4B83 2643 2606 E349 73DE  3A77 44C9 41EF C334 0481
```

Confirm this fingerprint independently with the publisher, for example through
an already authenticated signed message or a known telephone number. Do not
establish trust solely from this README or a key supplied with the archive.

If you already have the authenticated public key in your GPG keyring, use it.
Otherwise obtain the publisher's public key separately, inspect it and import
it only after confirming its full fingerprint:

```sh
gpg --show-keys --with-fingerprint SIGNING-KEY.asc
gpg --import SIGNING-KEY.asc
```

### 2. Verify the archive before extraction

From the directory containing the two downloaded files:

```sh
gpg --verify ham-lme-1.0.1-distribution.tar.gz.asc \
    ham-lme-1.0.1-distribution.tar.gz
```

Require a successful exit status, a good signature and the independently
authenticated signer (or its valid signing subkey). GPG may warn that a key
is not certified in your local trust database; this is distinct from a bad
signature and does not replace independent fingerprint authentication.
Stop on a bad, missing, expired or revoked signature or unexpected signer.
Do not execute any bundled scripts before authenticating the archive.

### 3. Extract and verify the individual files

Only after step 2 succeeds, extract into a new, private directory:

```sh
mkdir -m 700 ham-lme-1.0.1 &&
tar -xzf ham-lme-1.0.1-distribution.tar.gz -C ham-lme-1.0.1 &&
cd ham-lme-1.0.1 &&
bash ./vfychksum -k 4B8326432606E34973DE3A7744C941EFC3340481
```

The verifier uses an isolated temporary GPG keyring, checks the supplied public
key against the pinned fingerprint, authenticates CHECKSUM and verifies the
SHA-256 digest of every listed file. It does not change your normal GPG keyring.

Expected final output:

```text
VERIFICATION SUCCESSFUL
Signing key:    4B8326432606E34973DE3A7744C941EFC3340481
Files verified: 7
All listed files match the authenticated checksums.
```

If verification fails, stop. Do not install or run the software. Obtain a fresh
copy or contact the publisher. Keep the extracted directory protected from
modification by other users.

### 4. Install the verified wheel

For a new installation:

```sh
pipx install --python python3.13 ./dist/ham_lme-1.0.1-py3-none-any.whl &&
pipx ensurepath
```

For an upgrade, first close examinations and back up your database, then use
the same install command with `--force`. Open a new terminal if necessary:

```sh
ham-lme --version
ham-lme setup
```

The version should be 1.0.1. Setup preserves existing configuration.
See [First run](#first-run) for starting an examination.

The signed bundle authenticates its included files, not dependencies downloaded
by pipx or official pools downloaded during setup. The verifier checks listed
files, not arbitrary extra files. The existing online installer uses unsigned
SHA256SUMS and does not perform OpenPGP verification.

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md) for development installation, testing and building distributions.

## Further reading

See the [user guide](docs/user-guide.md) for study modes, controls, mastery, session management and troubleshooting.

## License

[MIT](LICENSE). See [third-party notices](THIRD_PARTY_NOTICES.md) for official question pool and dependency information.
