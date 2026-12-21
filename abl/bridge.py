"""Adapter for the Codex Subagent Bridge command line (`cpb`). Author: Ethan.

Status: offline-tested only. No abl command uses this module yet, and no live
Bridge task has been run through it. It follows the Bridge 1.3 interface: a strict
version 1 task envelope, `cpb delegate --json`, and `cpb inspect ID --json`.

Rules that match the rest of the lab:
* every task has a finite, positive spending cap;
* a task is sent once. A lost answer is read back with `inspect`, never sent again;
* an unconfirmed charge stays unknown and counts at the full task cap;
* a Bridge COMPLETED state is not a PASS. The lab verifier decides.

The Bridge edits files in a host workspace with its own file tools. Give it a
disposable copy, never a corpus or project folder. Only its OpenRouter path is
supported here.
"""
from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile
import uuid

STATES = {'QUEUED', 'RUNNING', 'AWAITING_REVIEW', 'DISCARDED', 'COMPLETED', 'FAILED', 'TIMED_OUT', 'CANCELLED', 'BLOCKED'}
FINAL = STATES - {'QUEUED', 'RUNNING'}
# The Bridge raises these before its first inference request, so they cost nothing
# when the run also has no cost record.
FREE_ERRORS = {'MISSING_CREDENTIALS', 'INVALID_MODEL', 'UNKNOWN_PRICING', 'NO_HEALTHY_ROUTE'}
# The Bridge refuses these before it creates a run.
REFUSED = {'INVALID_TASK', 'ENVELOPE_MISMATCH', 'MISSING_ARGUMENT', 'INVALID_PROVIDER', 'TASK_LIMIT'}
CREDENTIAL = 'OPENROUTER_API_KEY'
STOP_GRACE_SECONDS = 15


@dataclass(frozen=True)
class BridgeResult:
    task_id: str
    state: str                      # a Bridge state, REFUSED, or UNKNOWN
    error_code: str | None
    output: str | None
    changed_paths: tuple
    input_tokens: int | None
    output_tokens: int | None
    cost_usd: float | None          # None means unknown, never zero
    cost_source: str
    known_cost_subtotal_usd: float | None
    charge_bound_usd: float         # largest charge this task may have caused

    @property
    def failure(self):
        """(lab status, category), or None when the verifier must decide."""
        if self.state == 'COMPLETED':
            return None
        if self.state == 'TIMED_OUT':
            return 'TIMEOUT', 'runtime_limit'
        if self.state == 'CANCELLED':
            return 'CANCELLED', 'cancelled'
        if self.error_code == 'MISSING_CREDENTIALS':
            return 'BLOCKED_EXTERNAL', 'credentials_missing'
        if self.error_code in ('BUDGET_EXHAUSTED', 'UNKNOWN_COST'):
            return 'FAIL', 'budget_limit'
        if self.state == 'UNKNOWN' or self.error_code == 'OWNER_LOST':
            return 'INTERRUPTED', 'process_lost'
        return 'ERROR', 'provider_error'

    def trial_fields(self):
        """Cost fields for a trial record, read by the engine's own spending guards."""
        unknown = self.cost_usd is None
        return {'cost_usd': self.cost_usd, 'cost_source': self.cost_source, 'request_pending': unknown,
                'input_tokens': self.input_tokens, 'output_tokens': self.output_tokens,
                'known_cost_subtotal_usd': self.known_cost_subtotal_usd if unknown else None,
                'unsettled_reserve_usd': self.charge_bound_usd - (self.known_cost_subtotal_usd or 0) if unknown else None}


def envelope(*, model, instructions, workspace, readable, writable, max_spend_usd, max_runtime_seconds,
             max_tool_steps, expected_output='The requested file changes, then a short summary'):
    """Build a version 1 task envelope. The Bridge validates it again."""
    if isinstance(max_spend_usd, bool) or not math.isfinite(max_spend_usd) or not 0 < max_spend_usd <= 100:
        raise ValueError('A Bridge task needs a finite spending cap above 0 and at most 100 USD')
    operations = (['read_file', 'list_files'] if readable else []) + (['write_file'] if writable else [])
    if not operations:
        raise ValueError('A Bridge task needs at least one readable or writable file')
    task_id = str(uuid.uuid4())
    return {'version': 1, 'taskId': task_id, 'correlationId': 'abl-' + task_id, 'provider': 'openrouter', 'backend': 'api',
            'model': model, 'instructions': instructions, 'workspaceRoot': str(Path(workspace).resolve(strict=True)),
            'allowedOperations': operations, 'readablePaths': list(readable), 'writablePaths': list(writable),
            'maxRuntimeMs': max(1, int(max_runtime_seconds * 1000)), 'maxToolSteps': max_tool_steps,
            'maxSpendUsd': max_spend_usd, 'expectedOutput': expected_output, 'resultFormat': 'text',
            'networkPolicy': 'provider-only'}


def _number(value):
    ok = type(value) in (int, float) and math.isfinite(value) and value >= 0
    return value if ok else None


def _tokens(value):
    return value if type(value) is int and value >= 0 else None


def _object(value):
    return value if isinstance(value, dict) else {}


def _unknown(task, state='UNKNOWN', code=None):
    return parse(task, {'id': task['taskId'], 'task': task, 'state': state, 'error': {'code': code}})


def parse(task, record):
    """Read one Bridge run record. Anything unconfirmed becomes unknown, not zero."""
    cap = task['maxSpendUsd']
    if (not isinstance(record, dict) or record.get('id') != task['taskId']
            or _object(record.get('task')).get('model') != task['model']):
        return _unknown(task, code='RECORD_MISMATCH')
    state = record.get('state')
    code = _object(record.get('error')).get('code')
    code = code if isinstance(code, str) else None
    if state not in FINAL and state != 'UNKNOWN':
        state, code = 'UNKNOWN', code or 'NOT_FINAL'
    result, check = _object(record.get('result')), record.get('costCheck')
    usage, cost, source, subtotal = _object(result.get('usage')), None, 'unavailable: Bridge cost not confirmed', None
    if isinstance(check, dict):
        actual, reported = _number(check.get('actualUsd')), _number(check.get('reportedUsd'))
        if actual is not None:
            cost, source = actual, 'bridge.openrouter.generation.total_cost'
        elif reported is not None:
            cost, source = reported, 'bridge.provider.usage.cost'
        else:
            rows = check.get('generations') if isinstance(check.get('generations'), list) else []
            known = [n for row in rows if (n := _number(_object(row).get('actualUsd'))) is not None
                     or (n := _number(_object(row).get('reportedUsd'))) is not None]
            subtotal = sum(known) if known else None
    elif _number(usage.get('costUsd')) is not None:
        cost, source = _number(usage['costUsd']), 'bridge.provider.usage.cost'
    elif code in FREE_ERRORS and state in ('BLOCKED', 'FAILED'):
        cost, source = 0, 'no_provider_requests'
    paths = record.get('changedPaths')
    output = result.get('output')
    return BridgeResult(
        task_id=task['taskId'], state=state, error_code=code, output=output if isinstance(output, str) else None,
        changed_paths=tuple(p for p in paths if isinstance(p, str)) if isinstance(paths, list) else (),
        input_tokens=_tokens(usage.get('inputTokens')), output_tokens=_tokens(usage.get('outputTokens')),
        cost_usd=cost, cost_source=source, known_cost_subtotal_usd=subtotal,
        charge_bound_usd=cost if cost is not None else max(cap, subtotal or 0))


def _json(text):
    try:
        value = json.loads(text)
    except (ValueError, RecursionError):
        return None
    return value if isinstance(value, dict) else None


def delegate(command, task, home, grace=STOP_GRACE_SECONDS):
    """Send one task through `cpb` and return its BridgeResult. Never sends it twice.

    `command` is the argument list for the Bridge, for example ['cpb'].
    `home` is a private CPB_HOME for the Bridge's own run records.
    """
    # The Bridge needs only these. Other host variables, and other keys, stay out.
    env = {k: os.environ[k] for k in ('PATH', 'HOME', 'TMPDIR', CREDENTIAL) if k in os.environ} | {'CPB_HOME': str(home)}

    def inspect():
        try:
            found = subprocess.run([*command, 'inspect', task['taskId'], '--json'], env=env, capture_output=True,
                                   stdin=subprocess.DEVNULL, timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            return None
        return _json(found.stdout)
    with tempfile.TemporaryDirectory(prefix='abl-bridge-') as directory:
        path = Path(directory).resolve() / 'task.json'
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w') as handle:
            json.dump(task, handle)
        arguments = ['delegate', '--provider', task['provider'], '--model', task['model'], '--task-file', str(path), '--json']
        # OSError here means that the Bridge did not start; the caller sees it, and nothing was sent.
        process = subprocess.Popen([*command, *arguments], env=env, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        try:
            try:
                output, _ = process.communicate(timeout=task['maxRuntimeMs'] / 1000 + grace)
            except subprocess.TimeoutExpired:
                process.terminate()  # The Bridge saves a CANCELLED record on SIGTERM.
                output, _ = process.communicate(timeout=grace)
        except BaseException as error:
            process.kill()
            output, _ = process.communicate()
            if not isinstance(error, subprocess.TimeoutExpired):
                raise
    record = _json(output)
    if record and 'state' in record:
        return parse(task, record)
    code = _object((record or {}).get('error')).get('code')
    if code in REFUSED:
        return BridgeResult(task['taskId'], 'REFUSED', code, None, (), None, None, 0, 'no_provider_requests', None, 0)
    saved = inspect()
    if saved and 'state' in saved:
        return parse(task, saved)
    return _unknown(task, code=code if isinstance(code, str) else 'NO_RECORD')
