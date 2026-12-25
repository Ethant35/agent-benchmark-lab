# Agent Benchmark Lab handoff
Author: Ethan · Updated 2026-12-21

## Current state

- Last release: v1.3.0 (2026-10-29). Everything below is on `main`, unreleased.
  Cut a release only when Ethan asks.
- Batch runs: `abl batch start|list|show|report|cancel` and a dashboard batch view.
  One task schedule, one finite local cap, preview and consent, round-robin order,
  held slots for possibly charged attempts. `report` writes offline Markdown, CSV or
  HTML; tasks that fail identity checks get no comparison. See docs/BATCH_RUNS.md.
- Task sets: default `abl-core-4` (40 tasks, 15 with corrected graders); `abl-core-3`
  is frozen and has known grader faults; `abl-core-2` freezes the twelve v1.3.0
  tasks. Results never pool across sets. See docs/TASK_SETS.md.
- Runtimes: rootless Podman, and Docker with userns-remap. See docs/DOCKER.md.
- `abl check` reports unclean task bundles, stale Docker credential helpers and
  Podman machines without a disk. It changes nothing.
- Bridge: `abl/bridge.py` is an offline-tested adapter. No command uses it. See
  docs/BRIDGE_ADAPTER.md.

## This Mac

- Main tree: `/Users/ethantarnarider/Dev/Open source/agent-benchmark-lab`. It holds
  edits of unknown origin in `dashboard/package.json` and `package-lock.json` (vite
  8.3.5 to 8.3.8). Do not commit, revert or stash them. Use a git worktree.
- Hazard: the untracked iCloud file `corpus/navigation-config/verifier/contract 2.py`
  changes a task identity, so `abl check` exits 2 there and
  `test_core_2_is_the_frozen_v130_corpus_byte_for_byte` fails. Test from a worktree or
  a `git archive` export. Removing the file is Ethan's call. Never stage " 2" files.
- The disks of the old VMs (Podman `abl-benchmark`, Colima `abl-docker`) are gone;
  the cause is unknown. Their small config files remain. Use the new VMs, both stopped:
  - `podman machine start abl-accept`, then `export CONTAINER_CONNECTION=abl-accept`
    (the default connection still points to `abl-benchmark`).
  - `colima start -p abl-accept --activate=false`, then
    `export DOCKER_HOST=unix://$HOME/.colima/abl-accept/docker.sock`.
- `~/.docker/config.json` still names the removed Docker Desktop helper, so a plain
  `docker pull` fails. `abl check` prints a workaround. Not changed: Ethan's call.
- Installed app 1.3.0: `~/Applications/AgentBenchmarkLab/1.3.0`. Open copies of old
  stores, not the originals: a newer `abl` adds batch tables when it opens a store.

## Checks (last full run 2026-12-21, clean export and its wheel, all passed)

- `uv run pytest -q tests`: 253, one of them only with `ABL_BRIDGE_CLI` set.
- Headless browser: 24, against a copy of
  `.abl/production-20261027/release-checkout/.abl/terra-fixes/browser-state`:
  `ABL_BASE_URL=http://127.0.0.1:N npx playwright test` in `dashboard/`.
- Both engines, with `--runtime podman|docker`: `tests/e2e.py`, `batch_e2e.py`,
  `workspace_e2e.py`, `resource_e2e.py`, and `grader_v2_e2e.py` (179 cases).
  Podman only: `usability_e2e.py`. Run the grader with `python -P` and `PYTHONPATH=EXPORT`.

## Deferred: ask Ethan first

- Paid: first batch on `abl-core-4`, and the first live Bridge task. Give exact models,
  tasks and cap. No paid run since October.
- Foreground: a manual look at the dashboard and at an HTML report.
- Optional: Docker Desktop and rootless Docker are not tested.

## Next

Connect the Bridge adapter to batch members, with the lab verifier on the edited copy.
