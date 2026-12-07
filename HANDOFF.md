# Agent Benchmark Lab handoff
Author: Ethan · Updated 2026-12-07

## Current state

- Last release: v1.3.0 (2026-10-29). No release since. Cut one only when Ethan asks.
- `main` adds batch runs (unreleased): `abl batch start|list|show|cancel` and a
  dashboard batch view. Several configurations share one task schedule and one
  finite local spending cap, with a dry-run preview, consent bound to the plan
  hash, round-robin order, and resume that holds possibly charged attempts.
  See docs/BATCH_RUNS.md and evidence/batch-runs-20261207/.
- Task set: 12 tasks, contract version 2.0 (docs/GRADER_V2.md).
- Runtime: Podman is the qualified runtime. Docker is not yet qualified.
- Paid model runs: none since the October DeepSeek runs. Ask Ethan first, with
  exact models, tasks and cap.

## This Mac

- Workspace: `/Users/ethantarnarider/Dev/Open source/agent-benchmark-lab`.
- Podman 6.2.1 from Homebrew. Machine `abl-benchmark` (2 CPU, 2 GiB, 12 GiB,
  libkrun) was recreated on 2026-12-07; the earlier install was gone. The task
  image `python:3.12-slim` is pulled. Start it with `podman machine start abl-benchmark`.
- Docker: not installed. `/usr/local/bin/docker` is a dangling link to a removed Docker.app.
- Installed app 1.3.0: `~/Applications/AgentBenchmarkLab/1.3.0`. Preserved history:
  `~/Documents/AgentBenchmarkLab/reference-acceptance-1.3.0`. Open copies of old
  stores, not the originals: a newer `abl` adds batch tables when it opens a store.

## Checks

- `uv run pytest -q` (ignore the untracked " 2" iCloud duplicates: `--ignore-glob='* 2.py'`).
- Browser: build with `npm run build --prefix dashboard`, serve a copy of
  `.abl/production-20261027/release-checkout/.abl/terra-fixes/browser-state`
  with `abl dashboard --port N`, then `ABL_BASE_URL=http://127.0.0.1:N npx playwright test` in `dashboard/`.
- Real grader acceptance: `uv run python tests/grader_v2_e2e.py --root NEW_DIR`.

## Next

1. Grow the task set to about 40 in a versioned task set, calibrated with free reference runs.
2. Qualify Docker with the same isolation guarantees and check/start/recovery journey.
3. Then the Bridge integration (codex-subagent-bridge). Not started.

Do not stage the untracked " 2" duplicate files.
