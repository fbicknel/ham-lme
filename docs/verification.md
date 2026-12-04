# Signed distribution verification

The signed bundle provides an authenticated alternative to the online installer.
The examples below use release 1.1.1. Substitute the actual release version throughout. Obtain both files from the
[release page](https://github.com/fbicknel/ham-lme/releases)
or directly from the publisher:

- `ham-lme-1.1.1-distribution.tar.gz`
- `ham-lme-1.1.1-distribution.tar.gz.asc`

You need GnuPG, Bash, GNU coreutils and tar for verification. Installation also requires curl; the bundled installer provisions uv and managed Python when needed, or retains an existing pipx installation. See [installer prerequisites](installer.md).

### 1. Establish trust in the signing key

The current publisher primary OpenPGP fingerprint (Ed25519) is:

```text
BF3D477CBF25853AC9AB77FFE3776DA97E689D63
```

For historical RSA-signed releases, including 1.0.1, use:

```text
4B8326432606E34973DE3A7744C941EFC3340481
```

Select the expected identity for the release before verifying; do not select it
merely because an archive or signature names it. Confirm the full primary
fingerprint independently with the publisher, for example through an already
authenticated signed message or a known telephone number.

Public certificates in this repository are provided for convenience. Neither
the repository, its published fingerprints, nor a certificate bundled with a
release is an independent trust anchor. Authenticate the primary fingerprint
through an independent trusted channel or the authenticated transition below.

Obtain the [current public certificate](https://github.com/fbicknel/ham-lme/blob/main/docs/signing/public-key-ed25519.asc)
(or the [historical RSA certificate](https://github.com/fbicknel/ham-lme/blob/main/docs/signing/public-key-rsa.asc)).
Save the appropriate certificate as SIGNING-KEY.asc, inspect its fingerprint,
and import it only after authenticating that fingerprint:

```sh
gpg --show-keys --with-fingerprint SIGNING-KEY.asc
gpg --import SIGNING-KEY.asc
```

Alternatively, after independently authenticating the current fingerprint,
retrieve the certificate from the public keyserver:

```sh
gpg --keyserver hkps://keys.openpgp.org --recv-keys BF3D477CBF25853AC9AB77FFE3776DA97E689D63
gpg --fingerprint BF3D477CBF25853AC9AB77FFE3776DA97E689D63
```

Check the full fingerprint against your independently authenticated value.
Keyserver publication and email verification are not proof of the publisher's
identity. For historical releases, use the authenticated historical certificate.

#### Transition from the previously trusted RSA identity

Existing recipients who have independently authenticated the RSA key can
authenticate the new identity using the publisher's dual-signed transition
statement. Download the original files (use GitHub's Raw download):

- [Transition statement](https://github.com/fbicknel/ham-lme/blob/main/docs/signing/key-transition.txt)
- [RSA detached signature](https://github.com/fbicknel/ham-lme/blob/main/docs/signing/key-transition.rsa.asc)
- [Ed25519 detached signature](https://github.com/fbicknel/ham-lme/blob/main/docs/signing/key-transition.ed25519.asc)

Using the previously trusted RSA certificate, run:

```sh
gpg --verify key-transition.rsa.asc key-transition.txt
```

Require a good signature from the already authenticated RSA identity and
confirm both full fingerprints in the signed statement. Inspect and import the
new certificate as described above, then verify the second signature:

```sh
gpg --verify key-transition.ed25519.asc key-transition.txt
```

Require a good signature from the new primary identity or its valid signing
subkey. The second signature alone does not establish trust in an unknown key.
The RSA identity remains available for historical verification; it is not
being revoked by this transition.

### 2. Verify the archive before extraction

From the directory containing the two downloaded files:

```sh
gpg --verify ham-lme-1.1.1-distribution.tar.gz.asc \
    ham-lme-1.1.1-distribution.tar.gz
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
mkdir -m 700 ham-lme-1.1.1 &&
tar -xzf ham-lme-1.1.1-distribution.tar.gz -C ham-lme-1.1.1 &&
cd ham-lme-1.1.1 &&
bash ./vfychksum -k BF3D477CBF25853AC9AB77FFE3776DA97E689D63
```

The verifier uses an isolated temporary GPG keyring, checks the supplied public
key against the pinned fingerprint, authenticates CHECKSUM and verifies the
SHA-256 digest of every listed file. It does not change your normal GPG keyring.

For an older RSA-signed release, substitute the historical primary fingerprint
in the verifier command. The output must report the selected fingerprint.

Expected final output for the current identity:

```text
VERIFICATION SUCCESSFUL
Signing key:    BF3D477CBF25853AC9AB77FFE3776DA97E689D63
Files verified: 8
All listed files match the authenticated checksums.
```

If verification fails, stop. Do not install or run the software. Obtain a fresh
copy or contact the publisher. Keep the extracted directory protected from
modification by other users.

### 4. Install the verified wheel

After successful verification, install using the authenticated bundled installer.
For upgrades, close examinations and back up the database first.

```sh
sh ./install.sh --local-wheel ./dist/ham_lme-1.1.1-py3-none-any.whl --no-setup
```

This installs the verified wheel rather than downloading the latest release.
It retains existing pipx ownership or uses uv for new installations.
Follow the printed PATH instructions if needed, then run:

```sh
ham-lme --version
ham-lme setup
```

The version should be 1.1.1. Setup preserves existing configuration.
See [First run](../README.md#first-run) for starting an examination.

The signed bundle authenticates its included files, not dependencies downloaded
by uv or pipx, the interpreter/bootstrap downloads, or official pools downloaded during setup. The verifier checks listed
files, not arbitrary extra files. The existing online installer uses unsigned
SHA256SUMS and does not perform OpenPGP verification.

