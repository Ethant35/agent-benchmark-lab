# Codex Subagent Bridge adapter

Author: Ethan · Status: offline-tested only

`abl/bridge.py` sends one task to the Bridge command line (`cpb delegate --json`)
and turns the run record into lab cost and failure fields. No `abl` command uses it
yet. No live Bridge task has been run through it.

- Every task has a finite cap above zero. A task is sent once. If the answer is
  lost, the adapter reads the saved record with `cpb inspect`.
- Cost comes from the Bridge's actual-cost check, then from the provider-reported
  cost. If neither is confirmed, the cost is unknown and counts at the full task cap.
- A Bridge `COMPLETED` state is not a PASS. The lab verifier must decide.
- The Bridge edits files in a host workspace. It has no shell tool and does not run
  in the lab container. Give it a disposable copy of a fixture.
- Only the OpenRouter path is supported.

Tests: `tests/test_bridge.py` uses `tests/bridge_stub.py`, which copies the 1.3.2
interface at commit 6c26b4e. To check against a built Bridge with no credential and
no request: `ABL_BRIDGE_CLI=/path/to/dist/cli.js uv run pytest -q tests/test_bridge.py`.

Before a real integration: decide how a Bridge member is described in a batch file,
run the lab verifier on the edited copy, and ask Ethan before the first paid task.
