# Agent Benchmark Lab handoff
Author: Ethan · Updated 2026-12-07

## Current state

- Last release: v1.3.0 (2026-10-29). No release since. Cut one only when Ethan asks.
- `main` adds batch runs (unreleased): `abl batch start|list|show|cancel` and a
  dashboard batch view. Several configurations share one task schedule and one
  finite local spending cap, with a dry-run preview, consent bound to the plan
  hash, round-robin order, and resume that holds possibly charged attempts.
  See docs/BATCH_RUNS.md and evidence/batch-runs-20261207/.
- Task sets (unreleased): default `abl-core-3` has 40 tasks (7/7/6/7/7/6 by
  category); `abl-core-2` freezes the twelve v1.3.0 tasks. Results never pool across
  sets. All 179 free calibration cases matched (evidence/task-set-3-20261207/).
  New tasks have no model results yet. See docs/TASK_SETS.md.
- Runtimes (unreleased): rootless Podman, and Docker Engine with userns-remap
  (Colima). Same flags, check/start/recovery and cleanup; Docker's daemon runs as
  root in its VM (the one documented difference). See docs/DOCKER.md and
  evidence/docker-20261207/.
- Paid model runs: none since the October DeepSeek runs. Ask Ethan first, with
  exact models, tasks and cap.

## This Mac

- Workspace: `/Users/ethantarnarider/Dev/Open source/agent-benchmark-lab`.
- Podman 6.2.1 from Homebrew. Machine `abl-benchmark` (2 CPU, 2 GiB, 12 GiB,
  libkrun) was recreated on 2026-12-07; the earlier install was gone. The task
  image `python:3.12-slim` is pulled. Start it with `podman machine start abl-benchmark`.
- Docker: Homebrew Docker CLI 29.10.1 and Colima 0.10.3; profile `abl-docker`
  (2 CPU, 2 GiB, 12 GiB, userns-remap, snapshotter off; backup of the original
  profile file in the session scratchpad only). `colima start` set the global
  Docker context to `colima-abl-docker`. `~/.docker/config.json` still names the
  removed Docker Desktop credential helper (`credsStore: desktop`), so plain
  `docker pull` fails; `abl check` prints a workaround. Not changed: Ethan's call.
  `/usr/local/bin/docker` still links to the removed Docker.app; Homebrew's comes first on PATH.
- Hazard: the untracked iCloud file `corpus/navigation-config/verifier/contract 2.py`
  is inside a task bundle. Runs from this working tree hash and ship it, and
  `test_core_2_is_the_frozen_v130_corpus_byte_for_byte` fails here. Calibrate and
  test from a clean `git archive` export, or remove the duplicate (Ethan's call).
- Installed app 1.3.0: `~/Applications/AgentBenchmarkLab/1.3.0`. Preserved history:
  `~/Documents/AgentBenchmarkLab/reference-acceptance-1.3.0`. Open copies of old
  stores, not the originals: a newer `abl` adds batch tables when it opens a store.

## Checks

- `uv run pytest -q` (ignore the untracked " 2" iCloud duplicates: `--ignore-glob='* 2.py'`).
- Browser: build with `npm run build --prefix dashboard`, serve a copy of
  `.abl/production-20261027/release-checkout/.abl/terra-fixes/browser-state`
  with `abl dashboard --port N`, then `ABL_BASE_URL=http://127.0.0.1:N npx playwright test` in `dashboard/`.
- Real grader calibration (all tasks plus declared mutants, ~55 min):
  `PYTHONPATH=EXPORT .venv/bin/python EXPORT/tests/grader_v2_e2e.py --root NEW_DIR`.

## Next

1. Bridge integration (codex-subagent-bridge). Not started.
2. Optional: test rootless Docker and Docker Desktop; first paid batch on abl-core-3
   (ask Ethan first with exact models, tasks and cap).

Do not stage the untracked " 2" duplicate files.
