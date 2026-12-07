# Batch runs acceptance — 2026-12-07
Author: Ethan

Free reference controls only. No provider request was made and no key was used.
These records check the batch runner, not model quality.

Runtime: Podman 6.2.1 (client and machine `abl-benchmark`, libkrun),
image `python:3.12-slim` ID in `runtime.txt`.

| Check | Result |
|---|---|
| Unit tests (`uv run pytest -q`) | 140 passed (122 existing, 15 batch, 3 engine guard) |
| Browser tests (24, saved browser-state copy) | 24 passed; batch view axe scan clean in light and dark |
| Free batch, 2 members x 2 tasks (`free-batch-summary.json`) | COMPLETED; round-robin order; $0 |
| SIGTERM after 9 s (`interrupt.log`) | exit 130; batch and runs INTERRUPTED; no owned containers or volumes left |
| Resume (`interrupted-resumed-summary.json`) | Finished slots kept; the free interrupted slot re-ran; COMPLETED |

The interrupted attempt stopped during setup and has no image identity. It is
kept in history and excluded from comparison, and the task stays comparable
through the verified attempt (`unverified_attempts_excluded: 1`).

Not covered here: a paid batch. The cap, unknown-cost bound and held-slot rules
are covered by unit tests with a fake executor and loopback HTTP endpoints.
