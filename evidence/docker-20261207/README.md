# Docker qualification — 2026-12-07
Author: Ethan

Free reference runner only; no provider request, no key, $0. Source: a clean
`git archive` export of the docker-runtime branch (iCloud " 2" duplicates excluded).
Versions and image IDs: `runtimes.txt`. Docker ran in Colima profile `abl-docker`
with `userns-remap: default`; Podman in the rootless machine `abl-benchmark`.

| Check | Docker (userns-remap) | Podman (rootless), after the setup change |
|---|---|---|
| CLI acceptance BL-01..15, 18 (40-task suite, timeout, cancel, isolation probe, resume, export, cleanup) | pass | pass |
| Workspace quota: 128 MiB, 16,384 inodes, ENOSPC on overflow | pass | pass |
| Output and artifact limits; timeout, cancel, SIGTERM, SIGKILL-resume during artifact capture; resources removed | pass, same outcomes | pass |
| Grader calibration, 179 isolated cases | 179/179, identical outcomes to Podman (evidence/task-set-3-20261207) | — |

Found and fixed: before the fix, Docker failed every task that creates a new file
(the workspace root became 755 root-owned; see docs/DOCKER.md). Without remapping,
Docker's daemon refused to start until the containerd snapshotter was disabled.

Remaining difference, documented in docs/DOCKER.md: `dockerd` and `containerd` run
as root in the Colima VM, while Podman's `conmon` runs as the unprivileged `core`
user (UID 501). Container root maps to UID 100000+ under Docker remapping.
Not tested: Docker Desktop, rootless Docker, dashboard browser checks on Docker results.
