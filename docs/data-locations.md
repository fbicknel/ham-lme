# Persistent data locations

On Linux the default database is `$XDG_DATA_HOME/ham-lme/ham-lme.db` (normally `~/.local/share/ham-lme/ham-lme.db`). Run `ham-lme init` to create it or apply schema upgrades. Run `ham-lme pool pull --classes T,G,E --commit` to install official pools.

Configuration remains under `$XDG_CONFIG_HOME/ham-lme/config.yaml` (normally `~/.config/ham-lme/config.yaml`). Downloads use `$XDG_CACHE_HOME/ham-lme/pool-cache` (normally `~/.cache/ham-lme/pool-cache`). Default database exports go to its data directory's `exports/` subdirectory.

Existing databases are never moved automatically. Continue using `--db data/official-test.db` or an absolute path to your existing database. Explicit nondefault databases retain the previous working-directory-relative export location; `export --output` overrides it. The pool cache can be overridden with `pool --cache PATH`.

Before migrating an existing database, close all running examinations and back up the database using SQLite's backup facility. Initialization does not acquire pools automatically; network acquisition is a separate explicit operation.
