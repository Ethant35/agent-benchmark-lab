# Changelog

## Unreleased

- Add task set `abl-core-4`, now the default, with corrected graders for 15 tasks.
  Refactor graders passed a CLI that skipped the required helpers if it ended with
  `sys.exit()`. Multistep graders did not check that a step used the previous step's
  file. Some correct solutions were rejected. `abl-core-2` and `abl-core-3` are
  unchanged, and results never pool across sets. See docs/TASK_SETS.md.
- `abl check` and `abl doctor` now report unexpected, changed or missing files in
  task bundles, including numbered copies such as `contract 2.py`; Docker credential
  helpers that are configured but unavailable; and Podman machines whose disk image
  is missing. `abl check` exits 2 when a task bundle is not clean. `abl start` and
  `abl batch start` show the same bundle warning for the chosen tasks before consent.
  Detection only: nothing is changed or deleted.
- Fix batch faults found by new fault-injection tests: a batch whose creation
  stopped early can now resume with every member (before, it could read attempts
  from other runs); a failed start or resume no longer leaves a batch or run marked
  as running; the held-slot count now includes slots of a member that the cap stopped.
- Fix the cost estimate used when a provider omits a cost: requests with a reported
  cost count at that cost, and only the others count at their reserve. Before, a
  reported cost above its reserve could be lowered to the reserve.
- Add an offline-tested adapter for the Codex Subagent Bridge (`abl/bridge.py`).
  No command uses it yet. See docs/BRIDGE_ADAPTER.md.
- Add `abl batch report`: offline Markdown, CSV and self-contained HTML
  comparison reports. Tasks that fail the task, fixture, image or runner check get
  no comparison result. An attempt that contradicts its saved run now excludes the
  whole task; before, only that attempt was dropped. The cost of a run with an
  unfinished model attempt is now unknown; before, it was the finished subtotal.
- Qualify Docker with user-namespace remapping (Colima). Fix a Docker-only
  workspace mode that blocked creating files. The runtime check refuses Docker
  engines without remapping; `abl check` gives Docker recovery steps. Add
  `abl run --runtime` and `--runtime` for the real-container test scripts.
- Add versioned task sets. `abl-core-3` (default, 40 tasks) adds 28 calibrated
  tasks to the twelve v1.3.0 tasks, which stay frozen as `abl-core-2`. Manifests
  record the set; matched and batch comparisons never pool across sets or with
  legacy runs. Add `abl tasks sets` and `abl tasks list --task-set`.
- Add batch runs: `abl batch start|list|show|cancel` and a dashboard batch view.
  Several configurations share one task schedule and one finite local spending
  cap, with a dry-run cost preview, explicit consent bound to the plan hash,
  round-robin order, and resume that never re-runs possibly charged attempts
  without `--retry-charged`. Unknown costs stay unknown; comparisons use only
  identity-verified shared tasks. Add a dark-theme contrast fix for table text.


## 1.3.0 — 2026-10-29

- Fix inherited text contrast in the dark dashboard. Label validation counts for
  available tasks, selected tasks and scheduled trials; retain the legacy total.
- Verify free interruption/recovery and a real matched comparison with evidence
  navigation, JSON download and light/dark contrast checks.

- Version all twelve task contracts as 2.0. Check helper behavior and CLI use,
  structured navigation claims, pipeline artifacts/types, general input variants,
  unique JSON keys and sorted refactor output. Archive the previous corpus.
- Add matched comparisons from saved equivalent tasks, attempt evidence and cost
  uncertainty; shorten repeated dashboard copy. Historical results remain unchanged.
- Ship the current source as an installable wheel and source archive. Qualify free
  execution, recovery, comparison/export and restored history outside the checkout.
- No new paid model calls. Unfamiliar-developer usability remains pending.

Author: Ethan

## 1.2.1 — 2026-10-27

- Show scheduled task completion separately from every retained attempt. A recovered
  task can pass while the historical attempt pass rate remains 50% (one of two).
- Put the task, expected output, verifier result and cost first. Show historical
  task text only when its saved identity matches the installed contract.
- Keep charts and technical details available through keyboard-accessible disclosures.
  Show actual benchmark settings and label active-run totals as unavailable.
- Read overview metrics and run outcomes from one database snapshot. Preserve
  legacy percentages, exports, CLI exit codes, costs and historical records.
- Add an explicit local installed-package verification procedure and clean source
  packaging. No model requests or provider charges in this release qualification.

## 1.2.0 — 2026-10-22

- Make the prebuilt wheel the first installation route, with no frontend build.
- Add free-first guided execution, prerequisite checks, explicit model configuration
  and paid-run consent, status progress, and safe interruption/recovery instructions.
- Restore dashboard filters/details per workspace, distinguish empty and filtered
  views, refresh live runs, and label configuration/contract differences and tiny costs.
- Preserve task deadlines, historical benchmark records, provider accounting and
  legacy JSON commands. This phase makes no provider requests.

## 1.1.0 — 2026-10-22

- Add compact history pages, complete summary denominators, explicit chart sampling,
  URL filters, keyboard access, mobile layout and evidence-specific retry.
- Add immutable resume manifests, private result roots, verified offline backup/restore,
  safe diagnostics and corpus-aware comparison groups.
- Bound provider responses, preserve interrupted generation IDs and known cost subtotals,
  limit workspace bytes/inodes, and clean descendant processes after parent exit.
- Clarify four versioned corpus contracts. Original benchmark outcomes remain unchanged.
- Qualification: local, container, browser and package checks pass. Real streaming/nonstreaming integration
  passed on a separately versioned 120-second contract. Earlier 30-second timeouts remain
  unchanged. See READINESS.md for exact evidence and limits.
