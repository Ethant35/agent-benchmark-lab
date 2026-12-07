# Task set abl-core-3 calibration — 2026-12-07
Author: Ethan

Free reference runner only. No provider request, no key, $0. These records check
tasks and verifiers; they are not model results.

Source: a clean `git archive` of commit dcf1c05 (the iCloud " 2" duplicates in the
working tree were excluded; one of them changes the navigation-config bundle hash).
Runtime: Podman 6.2.1, rootless machine `abl-benchmark`, image
`python:3.12-slim` ID f5ebb705d755…. Command: `tests/grader_v2_e2e.py`.

| Result | Count |
|---|---|
| Isolated container cases | 179, all matched expectations |
| Expected PASS observed PASS | 46 (40 references, 6 valid alternate outputs) |
| Expected FAIL observed FAIL | 133 (40 unsolved fixtures, 93 mutants: 59 for new tasks and 34 earlier v2 mutants) |
| Cleanup errors / cost | 0 / $0 |
| Slowest reference | 5.7 s wall (limit 30 s); new tasks at most 3.9 s |

Identities: abl-core-2 `4c0cbbec7908…` (its twelve bundle hashes match the v1.3.0 bundle hashes recorded in
evidence/grader-v2-20261028), abl-core-3 `fb0242c2e927…` from the clean tree.

CLI acceptance (`tests/e2e.py`, `cli-acceptance.json`): BL-01 to BL-15 and BL-18 pass,
including all 40 tasks through the public CLI, timeout, cancel, isolation probe,
resume, export and cleanup. BL-16/17 (dashboard) and BL-19 to 22 (live model) not run.

Before this run, the host pre-check found three weak verifiers (mutants that
passed) in multistep-gradebook and multistep-inventory-sync; their alternate
inputs were strengthened. See docs/TASK_SETS.md.
