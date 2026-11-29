# Installer

The POSIX shell installer downloads the latest stable GitHub release wheel, checks its SHA-256 digest against the release checksum manifest, and installs with pipx as the current user. It requires curl, pipx, sha256sum and Python 3.13 or newer. Set PYTHON to select a different interpreter. Missing prerequisites are reported rather than installed automatically. No sudo is used.

Once a stable release with packaged assets is published, run:

```sh
curl -fsSL https://raw.githubusercontent.com/fbicknel/ham-lme/main/install.sh | sh
```

Alternatively download and inspect the script before executing it. Use `sh install.sh --no-setup` to install without application initialization. The installer delegates all examination configuration to the application setup command and reads interactive input from the controlling terminal. Existing learner data is not removed. Checksums from the same release detect corruption, not independent publisher authentication.

The current release must contain the wheel and SHA256SUMS assets. The installer fails before installation if these are absent. It is not yet advertised in the README pending live release acceptance.
