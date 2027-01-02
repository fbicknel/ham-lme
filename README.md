# ham-lme

A terminal-based amateur radio examination and adaptive mastery practice application.

## Installation (Linux)

The online installer acquires uv and Python 3.13 for new installations; existing pipx installations are preserved. Requires curl and a terminal with curses support. Interactive examinations also require Tkinter and a graphical desktop; Pillow 13.1.0 or later is installed automatically. For an existing editable installation, run `python -m pip install -e ".[dev]"` in the project environment after pulling to refresh dependencies and package metadata.

For publisher-authenticated installation, follow the [signed distribution verification guide](docs/verification.md).

Alternatively, install the latest stable release using the online installer:

```sh
curl --proto '=https' --proto-redir '=https' -fsSL https://raw.githubusercontent.com/fbicknel/ham-lme/main/install.sh | sh
```

See [installation and upgrades](docs/installer.md) for prerequisites, alternative installation methods and limitations.

## Uninstallation

Run `ham-lme uninstall` to remove the application while preserving learner data.
Run `ham-lme uninstall --realclean` to permanently remove application data,
configuration and cache as well. Both preserve shared Python, uv and pipx installations.

See [uninstallation and recovery](docs/installer.md#uninstallation) for confirmation prompts, reinstall instructions and the shell-only fallback if Python is broken.

## First run

If you used the one-command installer, setup has already run; you can proceed directly to the examination command. For manual installations:

```sh
ham-lme --version
ham-lme setup
ham-lme exam --adaptive --questions 10 --instant
```

Answer with A–D followed by C, R, E or G for confidence. Use `q` for the quit menu. Run `ham-lme --help` for commands.

Initialization creates the database and a commented configuration template if absent. Existing configuration is never overwritten. See [data locations](docs/data-locations.md) and [configuration](docs/configuration.md).

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md) for development installation, testing and building distributions.

For release maintainers, see [building and signing distributions](docs/signed-distributions.md).

## Further reading

See the [user guide](docs/user-guide.md) for study modes, controls, mastery, session management and troubleshooting.

## License

[MIT](LICENSE). See [third-party notices](THIRD_PARTY_NOTICES.md) for official question pool and dependency information.
