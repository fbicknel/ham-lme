# Signed distribution verification

The signed bundle provides an authenticated alternative to the online installer.
The examples below use the planned release 1.1.0. Substitute the actual release version throughout. Obtain both files from the
[release page](https://github.com/fbicknel/ham-lme/releases)
or directly from the publisher:

- `ham-lme-1.1.0-distribution.tar.gz`
- `ham-lme-1.1.0-distribution.tar.gz.asc`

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
gpg --verify ham-lme-1.1.0-distribution.tar.gz.asc \
    ham-lme-1.1.0-distribution.tar.gz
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
mkdir -m 700 ham-lme-1.1.0 &&
tar -xzf ham-lme-1.1.0-distribution.tar.gz -C ham-lme-1.1.0 &&
cd ham-lme-1.1.0 &&
bash ./vfychksum -k 4B8326432606E34973DE3A7744C941EFC3340481
```

The verifier uses an isolated temporary GPG keyring, checks the supplied public
key against the pinned fingerprint, authenticates CHECKSUM and verifies the
SHA-256 digest of every listed file. It does not change your normal GPG keyring.

Expected final output:

```text
VERIFICATION SUCCESSFUL
Signing key:    4B8326432606E34973DE3A7744C941EFC3340481
Files verified: 8
All listed files match the authenticated checksums.
```

If verification fails, stop. Do not install or run the software. Obtain a fresh
copy or contact the publisher. Keep the extracted directory protected from
modification by other users.

### 4. Install the verified wheel

For a new installation:

```sh
pipx install --python python3.13 ./dist/ham_lme-1.1.0-py3-none-any.whl &&
pipx ensurepath
```

For an upgrade, first close examinations and back up your database, then use
the same install command with `--force`. Open a new terminal if necessary:

```sh
ham-lme --version
ham-lme setup
```

The version should be 1.1.0. Setup preserves existing configuration.
See [First run](../README.md#first-run) for starting an examination.

The signed bundle authenticates its included files, not dependencies downloaded
by pipx or official pools downloaded during setup. The verifier checks listed
files, not arbitrary extra files. The existing online installer uses unsigned
SHA256SUMS and does not perform OpenPGP verification.

