# ham-lme 1.1.0

Phase IIa: application usability and interaction.

- Interactive examination selector with single-screen configuration, Start,
  Save and Cancel; resume, review and examination management.
- Named examinations, archive/restore/delete, and sitting-level rollback.
- Contextual Help, pause with response timing exclusion, and optional active
  mastery visibility.
- Owned figure windows: F2/F3, Ctrl-F, deduplication and exit cleanup.
- Human-readable pool reports by default, with --json for the existing
  structured formats; examination list JSON output.
- Retained lifetime correctness history independent of mastery.

## Upgrade notes

Back up the database and close examinations before upgrading. Setup applies
database migrations and preserves existing configuration. Interactive exams
now require Tkinter and a graphical desktop; Pillow is installed automatically.
Administrative commands remain usable without a display. Scripts parsing pool
output must append --json to the pool subcommand.

## Distribution

The publisher-authenticated bundle uses the current Ed25519 identity; see
[verification](verification.md) for fingerprint authentication and the
transition from the historical RSA identity. The online installer uses release
checksums rather than OpenPGP authentication.

Phase IIb learning enhancements, including mastery retention and decay,
are outside this release.
