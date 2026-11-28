# YAML exchange

Version 1 survey plans support question count, classes and randomization flags. Unsupported adaptive, topic, quota and simulation fields are rejected rather than silently ignored. Use --plan with exam; --synthetic remains explicit for demos.

JSON exports include question snapshots, original and displayed answer mapping, confidence, timing, pool revision and statistics. Partial sessions can be exported explicitly; completed sessions export automatically. Files default to exports/ and remain local. Do not share partial exports during an exam because they contain answer keys. Topics reflect the current catalog classification at export time. Adaptive plans and persisted plan metadata will be added later.
