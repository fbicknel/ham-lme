# Building and signing distributions

Manual publisher workflow on GNU/Linux. Use a clean release checkout and an authenticated signing key with its secret key available locally. Never commit the secret key or generated CHECKSUM.

Before releasing, set the package version in pyproject.toml and update the two version-specific artifact paths in MANIFEST to match. The current manifest anticipates 1.1.0; this is not a release or version bump.

Run the full regression suite, build clean artifacts, and check that the manifest names match the output:

```sh
pytest -q
rm -rf dist/ build/
python -m build
```

From the repository root, with Bash:

```bash
version=1.1.0
key=BF3D477CBF25853AC9AB77FFE3776DA97E689D63
gpg --armor --export "$key" > SIGNING-KEY.asc
bash ./mkchksum -k "$key" &&
bash ./vfychksum -k "$key"
```

Stop on failure. Confirm the exported public key is the intended key and review any changes before release. Package only the literal manifest entries and CHECKSUM:

```bash
bundle="dist/ham-lme-${version}-distribution.tar.gz"
{ grep -Ev '^[[:space:]]*(#|$)' MANIFEST; echo CHECKSUM; } |
    tar -czf "$bundle" --verbatim-files-from -T -
gpg --armor --local-user "$key" --detach-sign "$bundle"
gpg --verify "$bundle.asc" "$bundle"
tar -tzf "$bundle"
```

Verify the expected signer and archive contents. Test extraction, internal verification and installation in an isolated environment using the [recipient guide](verification.md). Stop on any failure.

After acceptance, sign and push the release tag at the tested commit. The release workflow creates a draft with independently built artifacts and unsigned SHA256SUMS. Upload the locally signed bundle and detached signature as additional assets, link to the recipient guide in release notes, and publish the draft. Do not imply that the signed manifest covers independently built CI artifacts.

MANIFEST uses literal relative paths, not glob patterns. Only recipient-facing verification documentation is included; this maintainer guide stays in the repository. Do not modify a signed archive in place.
