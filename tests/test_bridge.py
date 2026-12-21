"""Bridge adapter against an offline stub of `cpb`. No provider call. Author: Ethan.

Set ABL_BRIDGE_CLI to a built Bridge `dist/cli.js` to also check the adapter against
the real program. That check has no credential, so the Bridge stops before any request.
"""
import json
import os
from pathlib import Path
import sys

import pytest

from abl.bridge import delegate, envelope, parse
from abl.engine import charge_bound, may_have_been_charged

STUB = [sys.executable, str(Path(__file__).with_name('bridge_stub.py'))]
CAP = .05


@pytest.fixture
def send(tmp_path, monkeypatch):
    monkeypatch.setenv('OPENROUTER_API_KEY', 'controlled')
    monkeypatch.setenv('UNRELATED_API_KEY', 'must-not-pass')
    workspace, home = tmp_path / 'work', tmp_path / 'home'
    workspace.mkdir(), home.mkdir(mode=0o700)
    (workspace / 'a.txt').write_text('before\n')

    def run(scenario, runtime=30, grace=5):
        task = envelope(model='stub/' + scenario, instructions='Change a.txt', workspace=workspace, readable=['a.txt'],
                        writable=['a.txt'], max_spend_usd=CAP, max_runtime_seconds=runtime, max_tool_steps=4)
        result = delegate(STUB, task, home, grace=grace)
        log = home / 'sent.log'
        sent = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
        return result, sent, workspace
    return run


def test_completed_task_returns_edits_and_actual_cost(send):
    result, sent, workspace = send('completed')
    assert (result.state, result.failure, result.output, result.changed_paths) == ('COMPLETED', None, 'done', ('a.txt',))
    assert (result.cost_usd, result.charge_bound_usd, result.input_tokens, result.output_tokens) == (.002, .002, 10, 5)
    assert result.cost_source.endswith('total_cost') and (workspace / 'a.txt').read_text() == 'changed\n'
    assert len(sent) == 1 and 'OPENROUTER_API_KEY' in sent[0]['env'] and 'UNRELATED_API_KEY' not in sent[0]['env']


def test_actual_cost_wins_over_reported_cost(send):
    assert send('differs')[0].cost_usd == .003
    result = send('lookup-failed')[0]
    assert result.cost_usd == .002 and result.cost_source == 'bridge.provider.usage.cost'


@pytest.mark.parametrize('scenario,state,status,subtotal', [
    ('network-error', 'FAILED', 'ERROR', .001), ('no-cost-record', 'FAILED', 'ERROR', None),
    ('timed-out', 'TIMED_OUT', 'TIMEOUT', None), ('bad-numbers', 'COMPLETED', None, None),
    ('wrong-record', 'UNKNOWN', 'INTERRUPTED', None), ('finalize-failed', 'FAILED', 'INTERRUPTED', None),
    ('killed', 'FAILED', 'INTERRUPTED', None)])
def test_unconfirmed_charge_is_unknown_and_bounded_by_the_cap(send, scenario, state, status, subtotal):
    result, sent, _ = send(scenario)
    assert result.state == state and (result.failure or (None,))[0] == status
    assert result.cost_usd is None and result.known_cost_subtotal_usd == subtotal and result.charge_bound_usd == CAP
    assert len(sent) == 1, 'a task must be sent only once'
    # The engine's own guards must reach the same conclusion from the trial fields.
    trial = {'runner': 'agent'} | result.trial_fields()
    assert charge_bound(trial) == pytest.approx(CAP) and may_have_been_charged(trial)


@pytest.mark.parametrize('scenario,state,status', [
    ('missing-credentials', 'BLOCKED', 'BLOCKED_EXTERNAL'), ('refused', 'REFUSED', 'ERROR')])
def test_stop_before_any_request_is_a_known_zero(send, scenario, state, status):
    result = send(scenario)[0]
    assert (result.state, result.failure[0], result.cost_usd, result.charge_bound_usd) == (state, status, 0, 0)
    trial = {'runner': 'agent'} | result.trial_fields()
    assert charge_bound(trial) == 0 and not may_have_been_charged(trial)


def test_lost_answer_is_read_back_and_not_sent_again(send):
    result, sent, _ = send('garbage-after-save')
    assert (result.state, result.cost_usd) == ('COMPLETED', .002) and len(sent) == 1


def test_unapplied_proposal_is_not_a_success(send):
    assert send('awaiting-review')[0].failure == ('ERROR', 'provider_error')


@pytest.mark.parametrize('scenario,status', [('hangs', 'CANCELLED'), ('ignores-sigterm', 'INTERRUPTED')])
def test_hung_bridge_is_stopped_with_unknown_cost(send, scenario, status):
    result, sent, _ = send(scenario, runtime=.5, grace=1.5)
    assert result.failure[0] == status and result.cost_usd is None and result.charge_bound_usd == CAP and len(sent) == 1


def test_missing_bridge_program_is_an_error_not_a_result(tmp_path):
    task = envelope(model='x/y', instructions='x', workspace=tmp_path, readable=['a'], writable=[], max_spend_usd=CAP,
                    max_runtime_seconds=1, max_tool_steps=1)
    with pytest.raises(FileNotFoundError):
        delegate([str(tmp_path / 'absent')], task, tmp_path)


@pytest.mark.parametrize('cap', [0, -1, float('inf'), float('nan'), 101, True])
def test_envelope_needs_a_finite_positive_cap(tmp_path, cap):
    with pytest.raises(ValueError, match='cap'):
        envelope(model='x/y', instructions='x', workspace=tmp_path, readable=['a'], writable=[], max_spend_usd=cap,
                 max_runtime_seconds=1, max_tool_steps=1)


@pytest.mark.parametrize('record', [None, [], {}, {'id': 5}, {'state': 'COMPLETED'}])
def test_malformed_records_are_unknown(tmp_path, record):
    task = envelope(model='x/y', instructions='x', workspace=tmp_path, readable=['a'], writable=[], max_spend_usd=CAP,
                    max_runtime_seconds=1, max_tool_steps=1)
    result = parse(task, record)
    assert (result.state, result.cost_usd, result.charge_bound_usd) == ('UNKNOWN', None, CAP)


@pytest.mark.skipif(not os.environ.get('ABL_BRIDGE_CLI'), reason='set ABL_BRIDGE_CLI to a built Bridge dist/cli.js')
def test_real_bridge_accepts_the_envelope_and_stops_without_a_credential(tmp_path, monkeypatch):
    monkeypatch.delenv('OPENROUTER_API_KEY', raising=False)
    workspace, home = tmp_path / 'work', tmp_path / 'home'
    workspace.mkdir(), home.mkdir(mode=0o700)
    (workspace / 'a.txt').write_text('before\n')
    command = ['node', os.environ['ABL_BRIDGE_CLI']]
    task = envelope(model='x/y', instructions='Change a.txt', workspace=workspace, readable=['a.txt'], writable=['a.txt'],
                    max_spend_usd=CAP, max_runtime_seconds=20, max_tool_steps=4)
    result = delegate(command, task, home)
    assert (result.state, result.error_code, result.cost_usd) == ('BLOCKED', 'MISSING_CREDENTIALS', 0)
    # The same task ID is refused; the saved record is read back instead.
    assert delegate(command, task, home) == result
    refused = delegate(command, task | {'unexpected': 1}, home)
    assert (refused.state, refused.error_code, refused.cost_usd) == ('REFUSED', 'INVALID_TASK', 0)
    assert (workspace / 'a.txt').read_text() == 'before\n'
