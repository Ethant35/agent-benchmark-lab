# Versioned task sets
Author: Ethan

A task set is a named, versioned, ordered list of task bundles in
`corpus/tasksets/ID.yaml`. Runs and batches use the default set, `abl-core-4`,
unless a batch names another with `task_set:`. `abl tasks sets` lists the sets and
their identities; `abl tasks list --task-set ID` lists one set's tasks.

| Set | Tasks | Notes |
|---|---|---|
| `abl-core-2` | 12 | The v1.3.0 corpus, frozen byte for byte (checked against the grader v2 evidence hashes). |
| `abl-core-3` | 40 | `abl-core-2` plus 28 new tasks: bug fixing 7, feature 7, navigation 6, refactoring 7, extraction 7, multistep 6. Frozen. Some graders are wrong; see below. |
| `abl-core-4` | 40 | `abl-core-3` with 15 corrected tasks (`-v3` in the task ID, contract version 3.0). The other 25 keep their bytes. Default. |

## Why abl-core-4 exists

Some 2.0 graders accepted wrong solutions, and some rejected correct ones. The old
tasks and sets stay frozen, so do not use `abl-core-3` for new paid runs. The new
versions correct these faults:

| Tasks | Fault in 2.0 | Version 3.0 |
|---|---|---|
| 7 refactor | A CLI that never called the helpers passed if it ended with `sys.exit()` | Each helper call is reported when it happens, so an early exit cannot hide a missing call |
| 6 multistep | A step could ignore the previous step's file and read the raw input again | The grader replaces an intermediate file and checks that the next step uses it. The contract says so |
| multistep-budget, multistep-word-freq | The saved outputs were compared with input files that the agent could change | The grader uses fixed copies of the inputs |
| feature-template | A tab and newline case rejected a solution that allowed only spaces, as the contract says | That case is removed |
| Tasks that return an object | `defaultdict` and `Counter` results were rejected | Any `dict` subclass is accepted |

`multistep-document-index-v3` now also states that `index` reads the file names from
`docs.json`; the 2.0 contract only called the steps dependent.

`tests/calibration_v4.json` declares the cases for the 15 tasks. A program that
deliberately writes false helper reports could still pass: the check runs inside the
candidate's process.

## Identity and comparisons

A set's identity is its ID, version and a SHA-256 over every member task's ID,
contract version and bundle bytes, in order. Each new run manifest records it.
A resumed run keeps the set it started with. Runs saved before task sets existed
have no label and are treated as `legacy`.

Matched comparisons and batch comparisons add the task-set identity to the task
identity key. Two attempts on byte-identical tasks therefore compare only when
they also ran in the same task set. Legacy runs compare only with legacy runs.
This is deliberately strict: it prevents a summary from mixing results over
different task populations, at the cost of not pooling old and new attempts on the
twelve unchanged tasks. Per-attempt history, evidence and exports are unchanged.

Changing any task in a set changes the set's identity. Change task bytes only with
a new task version and a new set version; keep the old set file for history.

## New tasks and calibration

The 28 new tasks follow the grader v2 contract (docs/GRADER_V2.md): exact types
and unique JSON keys; direct function calls plus CLI checks on generated cases;
helpers profiled during the CLI and import without side effects for refactors;
structured claims with unchanged source bytes for navigation; saved artifacts
checked before alternate-input reruns for pipelines; fixed-document scope for
extraction. Candidate code runs only as UID/GID 65534 inside the verifier
container. New verifiers share one `support.py` that adds batched calls,
exception checks and source-hash checks to the v2 helpers.

`tests/calibration_v3.json` declares, for every new task, targeted mutants (each
expected to FAIL) and some valid alternate outputs (expected to PASS).
`tests/grader_v2_e2e.py` runs, in real isolated containers with the free reference
runner, the reference (PASS) and unsolved fixture (FAIL) of every task, the earlier
v2 mutants and these declared cases. Results: evidence/task-set-3-20261207/.

Calibration found three weak verifiers before release, where a mutant passed:
banker's rounding and unsorted ties in multistep-gradebook, and an inclusive
threshold in multistep-inventory-sync. Their alternate inputs now include a
half-tenth tie, an equal-average pair out of name order, and a quantity of
exactly 5.

Finite cases cannot prove general correctness or defeat every grader-aware
program. The reference runner checks tasks and verifiers; it is not a model score.
New tasks have no model results yet.
