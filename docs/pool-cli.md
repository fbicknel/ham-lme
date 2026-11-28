# Pool commands

Initialize or upgrade explicitly with ham-lme init. Use --db before pool
to select a different database.

- ham-lme pool pull: acquire and stage, or show an existing candidate.
- ham-lme pool pull --dry-run: same as default.
- ham-lme pool pull --force: fresh unconditional acquisition and staging.
- ham-lme pool pull --commit: fresh acquisition and atomic installation.
- ham-lme pool review: inspect pending candidate.
- ham-lme pool commit: install the pending candidate if baseline matches.
- ham-lme pool discard: remove pending candidate.
- ham-lme pool status: installed revisions and pending status.
- ham-lme pool history: list installed revisions.
- ham-lme pool validate: SQLite integrity, foreign keys, image checksums.

Use --classes T,G on pull to limit acquisition. Use --cache or --candidate
after pool and before its subcommand to override paths. Output is JSON.
The default candidate is adjacent to the database.

Current limitations: fixed registered cycles, verified embedded images
only, no field-level change detail, no automatic future-cycle discovery.
Validation does not yet reconstruct every question fingerprint.
