# ham-lme

A terminal-based amateur radio examination and adaptive mastery practice application.

## Installation (Linux)

Requires Python 3.13 or newer, pipx, a terminal with curses support, and internet access for official pool downloads. Figure viewing additionally requires a desktop image viewer and xdg-open.

Install the public evaluation release from GitHub:

```sh
pipx install --python python3.13 'git+https://github.com/fbicknel/ham-lme.git@v0.2.0'
pipx ensurepath
```

Open a new terminal if needed. If Python is managed by pyenv, use the absolute path returned by `pyenv which python` while Python 3.13 is selected instead of `python3.13`. Alternatively, from a local checkout, run `pipx install --python python3.13 .`.

## First run

```sh
ham-lme --version
ham-lme setup
ham-lme exam --adaptive --questions 10 --instant
```

Answer with A–D followed by C, R, E or G for confidence. Use `q` for the quit menu. Run `ham-lme --help` for commands.

Initialization creates the database and a commented configuration template if absent. Existing configuration is never overwritten. See [data locations](docs/data-locations.md) and [configuration](docs/configuration.md).

## Upgrading

Close active examinations and back up your SQLite database before upgrading.

```sh
pipx upgrade ham-lme
ham-lme init
```

For an installation from a local checkout, update the checkout and reinstall from it instead. Existing data and configuration remain outside the installed package. For a nondefault database, specify its path with `--db PATH` before `init` and other commands.

For a tag-pinned installation, install the desired newer tag explicitly with `pipx install --force --python python3.13 'git+https://github.com/fbicknel/ham-lme.git@NEW_TAG'`, replacing `NEW_TAG` with the release tag.

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md) for development installation, testing and building distributions.

## Further reading

See the [user guide](docs/user-guide.md) for study modes, controls, mastery, session management and troubleshooting.

## License

[MIT](LICENSE). See [third-party notices](THIRD_PARTY_NOTICES.md) for official question pool and dependency information.
