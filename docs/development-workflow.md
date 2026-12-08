# Development workflow

1. Assistant inspects repository state and prepares a focused PR with tests and documentation.
2. Owner reviews, merges, pulls and tests locally.
3. Owner reports passing test count; this constitutes acceptance of the merged and locally tested PR. CI success alone is not acceptance.
4. On acceptance, proceed directly to the next planned slice without redundant approval requests.
5. A report of red tests triggers investigation and corrective work before advancing.

## Persistent checkpoint

Each development PR should update development-status.md with the last owner-confirmed acceptance, the proposed changes and the exact next action. Do not record a proposed PR as accepted. Carry newly reported acceptance into the next PR. Keep the roadmap and issue references synchronized. Distinguish proposed design decisions from owner-approved requirements.

When starting a replacement chat, request: Resume Test Foundry development from the repository checkpoint.
