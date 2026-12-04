# Installer

The POSIX shell installer requires curl and standard Linux shell utilities. For new installations it uses uv, installing uv from its official HTTPS installer if absent, and acquires managed Python 3.13 automatically. Existing ham-lme pipx environments are upgraded with pipx. Set PYTHON to select an explicit interpreter. No sudo is used. The interpreter must support Tkinter and curses; the installer checks imports before installing the application. The uv bootstrap and dependencies rely on their upstream HTTPS distribution channels, not the ham-lme signing key.

Once a stable release with packaged assets is published, run:

```sh
curl --proto '=https' --proto-redir '=https' -fsSL https://raw.githubusercontent.com/fbicknel/ham-lme/main/install.sh | sh
```

Alternatively download and inspect the script before executing it. Use `sh install.sh --no-setup` to install without application initialization. The installer delegates all examination configuration to the application setup command and reads interactive input from the controlling terminal. Existing learner data is not removed. Checksums from the same release detect corruption, not independent publisher authentication.

The current release must contain the wheel and SHA256SUMS assets. The installer fails before installation if these are absent.

## System prerequisites and PATH

On Ubuntu 24.04 Desktop, curl may be absent. Install it first with
`sudo apt install curl`. On other distributions use the native package
manager if curl is missing. This is a system prerequisite, not a privileged
ham-lme installation.

The installer prints the actual executable directory and a POSIX shell PATH
command. A child installer cannot update its parent shell. Open a new login
session or run the printed command; the usual directory is `$HOME/.local/bin`.
Then check `ham-lme --version`.

## Graphical prerequisites

Interactive examinations require Tkinter, Pillow and a graphical desktop.
Pillow is installed automatically. Install Tk support for the actual Python
interpreter used by uv or pipx (custom Python builds may need to be rebuilt with
Tcl/Tk development libraries). Administrative commands remain headless.

After installation, check the viewer using the installed environment's Python,
or start an examination to invoke the graphical prerequisite check.

## Alternative installation and upgrades

Alternatively, install a specific stable release from GitHub:

```sh
pipx install --python python3.13 'git+https://github.com/fbicknel/ham-lme.git@v1.0.1'
pipx ensurepath
```

Open a new terminal if needed. If Python is managed by pyenv, use the absolute path returned by `pyenv which python` while Python 3.13 is selected instead of `python3.13`. Alternatively, from a local checkout, run `pipx install --python python3.13 .`.

## Upgrading

Close active examinations and back up your SQLite database before upgrading.

Run the same one-command installer again to install the latest stable release. For release-wheel installations, use the installer rather than `pipx upgrade`, which may refer to the original wheel location. The installer runs setup without replacing existing configuration.

For an installation from a local checkout, update the checkout and reinstall from it instead. Existing data and configuration remain outside the installed package. For a nondefault database, specify its path with `--db PATH` before `init` and other commands.

For a tag-pinned installation, install the desired newer tag explicitly with `pipx install --force --python python3.13 'git+https://github.com/fbicknel/ham-lme.git@NEW_TAG'`, replacing `NEW_TAG` with the release tag.


## Uninstallation

Close active examinations before uninstalling. Both modes support standard uv and pipx installations and preserve shared Python, uv and pipx tools.

### Ordinary removal

```sh
ham-lme uninstall
```

Removes the application while preserving learner history, configuration and cache. Two affirmative confirmations are required at the controlling terminal; the default answer is No.

### Complete application cleanup

```sh
ham-lme uninstall --realclean
```

In addition to uninstalling the application, this permanently removes the following directories (using the XDG overrides when set):

- Data: `$XDG_DATA_HOME/ham-lme` (default `~/.local/share/ham-lme`)
- Configuration: `$XDG_CONFIG_HOME/ham-lme` (default `~/.config/ham-lme`)
- Cache: `$XDG_CACHE_HOME/ham-lme` (default `~/.cache/ham-lme`)

After the two confirmations, the script lists the actual directories and requires typing DELETE. Back up any data you want to keep. Custom databases outside these directories and source checkouts are not removed.

### Recovery when Python or the installed command is broken

From a trusted repository checkout containing the uninstaller, run:

```sh
sh uninstall.sh
# Or, for permanent application data removal:
sh uninstall.sh --realclean
```

The root script delegates to `src/ham_lme/uninstall.sh`, the same shell implementation packaged in the wheel. Keep both files together in their original relative locations. Neither script requires the application's Python interpreter or database. The installation backend itself must still function; if uv or pipx is broken, repair it before attempting removal. Unmanaged installations require manual removal.

### Reinstalling

After successful removal, the uninstaller prints the online installer command:

```sh
curl --proto '=https' --proto-redir '=https' -fsSL https://raw.githubusercontent.com/fbicknel/ham-lme/main/install.sh | sh
```

For independently authenticated installation, follow the [signed distribution verification guide](verification.md). Ordinary removal preserves learner history for reinstallation; reinstalling cannot recover data deleted by --realclean.

## Pool acquisition

Pool acquisition reports discovery, download, validation and staging on stderr. Transient connection failures and selected temporary HTTP errors receive at most three attempts per request, with one- and two-second delays. Each request retains the existing 60-second socket timeout; this is not a total download deadline. Invalid content, certificate failures and permanent HTTP errors are not retried. Rerun setup after resolving a persistent network problem.


### Prepublication acceptance using a local wheel

After authenticating the signed distribution and verifying its internal checksums as described in [verification.md](verification.md), run its installer from the extracted directory:

```sh
sh ./install.sh --local-wheel ./dist/ham_lme-1.1.1-py3-none-any.whl --no-setup
```

This explicitly selects a trusted local wheel instead of fetching the latest release. It uses the same interpreter checks and installation backend as the online installer. The local option does not authenticate the wheel; verify the signed distribution before invoking it. Dependencies and uv/Python bootstrap may still require network access. Existing application data is retained. Omit `--no-setup` to run setup. The ordinary online installation path is unchanged.
