# ham-lme

A terminal-based amateur radio examination and adaptive mastery practice application.

## Installation (Linux)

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

For a separately supplied signed distribution archive, verify its detached signature
before extraction, using a previously authenticated publisher key:

```sh
gpg --verify ham-lme-1.0.1-distribution.tar.gz.asc ham-lme-1.0.1-distribution.tar.gz
```

Confirm the signer fingerprint is independently trusted:
`4B8326432606E34973DE3A7744C941EFC3340481`.
Extract into a fresh directory, then run from that directory:

```sh
./vfychksum -k 4B8326432606E34973DE3A7744C941EFC3340481
pipx install --python python3.13 ./dist/ham_lme-1.0.1-py3-none-any.whl
ham-lme setup
```

Proceed only if both verification steps succeed. The supplied public key alone
does not establish trust. The verifier checks listed files, not arbitrary extra
files or dependencies. Keep the directory protected from concurrent modification.
The existing online installer still uses unsigned SHA256SUMS; it does not perform
OpenPGP verification.

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md) for development installation, testing and building distributions.

## Further reading

See the [user guide](docs/user-guide.md) for study modes, controls, mastery, session management and troubleshooting.

## License

[MIT](LICENSE). See [third-party notices](THIRD_PARTY_NOTICES.md) for official question pool and dependency information.
