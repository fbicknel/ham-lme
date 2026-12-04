# ham-lme 1.1.1

Maintenance release: installation and distribution improvements.

- The online installer bootstraps uv and managed Python 3.13 for new installations.
- Existing ham-lme pipx installations retain their installation backend.
- The installed application includes ham-lme uninstall, with optional confirmed data removal.
- Invalid answer and confidence keystrokes are rejected immediately with a nonmodal warning.
- The installer checks Tkinter and curses before installing the application.
- Official pool acquisition reports discovery, download, validation and staging.
- Transient network failures receive up to three attempts per request.
- Maintainers can prepare and verify release drafts with make publish;
  publication remains a manual approval step.

## Upgrading

Close active examinations and back up the database. Run the online installer
again or follow the signed distribution verification guide. Existing learner
data and configuration remain in place. No database schema or examination
engine changes are introduced.

See [installation and upgrades](installer.md) for requirements and removal
instructions. The online installer uses HTTPS and release checksums, not
independent OpenPGP authentication. For publisher authentication follow
[verification](verification.md).

Phase IIb learning enhancements remain deferred.
