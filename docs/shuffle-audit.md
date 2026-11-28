# Answer-order maintenance

Official imports enable answer shuffling unless the wording appears to depend on answer positions. The heuristic is not a substitute for human semantic review.

Run `ham-lme --db data/official-test.db pool shuffle-audit` to preview proposed changes and protected questions. Review the JSON before running the same command with `--commit`. Repeat the preview to confirm zero changes. The audit recalculates all active official flags, including any manual overrides; synthetic pools are excluded. Existing presentation snapshots and mastery history are unchanged.

Source fingerprints retain the legacy false value for the local shuffle flag, so classification changes do not change official provenance.
