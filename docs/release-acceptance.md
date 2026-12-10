# Release acceptance checklist

Before tagging v1.0.0:

- Confirm CI passes.
- Build a wheel and source distribution; install the wheel in a clean pipx environment using Python 3.13.
- Use isolated XDG data, config and cache directories, outside the checkout.
- Verify version, init, commented template, repeated init preserving user settings, and official pool acquisition and validation.
- Start an official adaptive examination; verify answer entry, feedback, retain/resume, completion and export.
- Verify conventional practice and review.
- Upgrade/reinstall without losing configuration, sessions or mastery.
- Confirm documentation commands match the installed application.
- Decide license and authorized distribution method before sharing; do not change repository visibility without owner approval.

Linux is the initial acceptance platform. Other operating systems are not yet certified. The target is first official question within five minutes after prerequisites are installed, subject to network performance.

## Isolated acceptance environment

In a dedicated Bash terminal, from the checkout, run:

```bash
source scripts/acceptance-setup.sh
```

This creates a fresh temporary directory, sets isolated XDG and pipx paths, and changes into that directory. Install the wheel using its absolute path and the desired Python interpreter. To restore an existing environment, source the script using its absolute path and supply the previous test directory as its argument. Verify `command -v ham-lme` points inside `$TESTROOT/bin` before running acceptance commands. The script does not install packages or delete data.

**Leave the acceptance environment by closing its dedicated terminal.** Open a new terminal from the desktop (not a child shell of the isolated terminal) for normal development. `cd` and virtual-environment activation alone do not restore the exported XDG, pipx and PATH values. Verify `command -v ham-lme` and `pyenv which ham-lme` if using pyenv, plus `ham-lme pool status` before interpreting coverage or running manual development checks. Do not remove or overwrite production data to correct an environment mix-up.

For same-version reinstall acceptance, customize the configuration, record SHA-256 checksums of the database and configuration, run `pipx reinstall ham-lme`, then `ham-lme init`. Verify both checksums, retained sessions, and `ham-lme pool validate`. Record the Python version selected by pipx. A version upgrade that applies migrations may legitimately change the database checksum; verify retained logical data instead.
