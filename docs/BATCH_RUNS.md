# Batch runs
Author: Ethan

A batch runs several configurations on one task schedule under one shared,
finite spending cap. It adds no new execution path: each member is an ordinary
run with its own record, manifest, evidence and locks.

## Batch file

| Field | Meaning |
|---|---|
| `spend_cap_usd` | Required. One local cap across every member, 0 < cap ≤ 100. |
| `tasks`, `repeats`, `runtime`, `image` | Owned by the batch so every member runs the same schedule. Members may not set them. |
| `members` | 1–12 entries, each a unique `label` and a normal run `config`. Configurations must differ. |

Model members need an explicit provider, model, `supports_tools: true`, and
input and output price bounds. A member's `spend_limit_usd` defaults to the cap
and may not exceed it. Examples: `examples/batch-reference.yaml` (free) and
`examples/batch-models.yaml` (template).

## Preview and consent

`abl batch start FILE --plan` validates the file and prints the plan. It does not
touch the results folder, the container engine or any provider. For each model
member it shows prices, request limits, the first-request reserve, the worst
case per trial and for all its trials. With a token budget the worst case is a
bound, because the engine refuses any request that would exceed the budget.
Without one it is an estimate that assumes requests of at most 64 KiB; the
preview labels which applies. The cap, not the estimate, limits spending.

Every start prints the same preview first. A model batch then needs an
interactive yes, or both `--accept-cost` equal to the cap and `--plan-hash`
equal to the printed Plan SHA256. The hash covers the batch file and the task
bytes, so consent cannot carry over to a changed plan. Reference-only batches
cost $0 and reject both flags.

## Spending rules

- Before each model request, the remaining cap is the cap minus the spend bound
  of every attempt in the batch. A known cost counts exactly. An attempt with an
  unsettled request counts at its known subtotal plus that request's full local
  reserve. The bound is used only for the guard; reported costs stay unknown.
- An attempt with an unknown cost and no saved reserve has no finite bound. All
  model members stop, and paid members cannot resume.
- Before each slot, a model member stops when the remaining cap cannot cover its
  first-request reserve. Its remaining slots are reported as not started.
- The cap is a local reserve computed from your price bounds. It is not a
  provider billing cap; use a provider-side limit for a hard external cap.

## Order, interruption and resume

Slots run round-robin: slot 1 for every member, then slot 2, and so on. Ctrl+C
or SIGTERM stops the batch, cleans up containers and marks the batch and member
runs INTERRUPTED. `abl batch cancel ID` requests a clean stop; `abl cancel RUN`
stops one member.

`abl batch start --resume ID --root DIR` uses the saved specification and
manifests, so changed tasks or images block resume. It keeps finished slots and
re-runs interrupted slots only when the saved attempt provably sent no provider
request (reference controls, or zero cost with no generation ID and no pending
request). Any other interrupted attempt may have been charged, so it is held and
counted. `--retry-charged` re-runs held slots after review; the earlier attempt
still counts against the cap. Requests are never retried automatically.

## Results and comparability

`abl batch show ID` and the dashboard batch view list, for each member and each
task, attempts, passes, slot states (passed, failed, held, interrupted, not
started) and cost. Unknown costs display as unknown with their known subtotal.

Pass rates are compared only within a runner type; reference controls never
pool with model runs. A task is comparable when every member in the group has at
least one terminal attempt whose saved run, configuration and manifest verify
its identity, and all members share one task, fixture, image and runner identity.
An attempt with an incomplete saved identity is excluded and counted. An attempt
whose complete identity contradicts its saved run excludes the whole task. Costs are marked comparable only
when every member's cost is known, no cost is an estimate, and the cost sources match. All attempts on a
comparable task count, including interrupted ones; latest-only selection is not
used.

## Comparison report

    abl batch report BATCH_ID report.md
    abl batch report BATCH_ID report.csv
    abl batch report BATCH_ID report.html --require-parity

The report reads only the saved store. It needs no container runtime, provider or
network. The HTML file has no scripts and loads nothing. Files are owner-only, and
an existing file is replaced only with `--force`. The same store gives the same bytes.

- A task that fails the task, fixture, image or runner check has no comparison
  result. The report lists it with the reason.
- An unknown cost prints as `unknown`, never as zero or blank. This includes a model
  attempt that is not finished. A slot with no attempt prints as `no_attempts`. A total
  that uses request reserves, because the provider sent no cost, is marked as an estimate.
- CSV has one row for each member and task, with full identity values and a
  `comparison` column: `compared`, `excluded` or `no_peer`.
- `--require-parity` still writes the report, then exits 3 if a task was excluded,
  if the batch is not finished, or if no two members share a runner type.

These are observational attempts. Small samples do not establish a causal
difference, and provider routing and harness version are not matched.
