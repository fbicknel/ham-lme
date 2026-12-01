# Contributing

Use Python 3.13 or newer in a dedicated virtual environment. From a checkout:

```sh
python -m pip install -e '.[dev]'
make test
make build
```

Create a feature branch and submit changes through a pull request. Do not commit learner databases, exports, downloaded pools, personal configuration or credentials. Store local study plans under `plans/local/`. Keep generated diagnostic files outside the repository or in ignored locations.

Before publication, inspect tracked paths and Git history for unintended data. If Gitleaks 8.16 is installed, run `gitleaks detect --source . --log-opts='--all' --redact`. Review findings before classifying them as false positives.

For local release preparation, see [building and signing distributions](docs/signed-distributions.md). Use `make help` for available targets.
