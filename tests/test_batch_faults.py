"""Fault injection for batch cap, fairness, resume and held-slot rules.

Author: Ethan. The real batch loop, engine accounting and store run here. Only the
container and the HTTP request are replaced, so each fault lands at an exact point.
`Lab.charged` is the hidden amount that the provider really charged, including
charges that the harness never sees. The cap must hold for that amount.
"""
from collections import Counter
import json
from pathlib import Path
import tempfile

from hypothesis import given, settings, strategies as st
import pytest
from typer.testing import CliRunner

import abl.batch as batch
import abl.engine as engine
import abl.isolation as isolation
import abl.models as models
from abl.batch import BatchSpec, batch_summary, cancel_batch, run_batch, spent_bound
from abl.cli import app
from abl.providers import BudgetExceeded, ProviderError, request_body, request_reserve
from abl.store import Store

TASKS = ('bugfix-rounding', 'feature-slugify')
AGENT = dict(runner='agent', provider='openai-compatible', endpoint='http://127.0.0.1:9', api_key_env='ABL_TEST_KEY',
             supports_tools=True, input_price_per_million=1.0, output_price_per_million=2.0,
             max_requests=3, max_output_tokens=100)


class FakeBox:
    """Containers always work. Cancellation still reaches the engine through check()."""
    def __init__(self, runtime, image, trial_id, deadline, cancelled):
        self.name, self.cancelled = 'abl-' + trial_id, cancelled
        self.image_id, self.artifact, self.image = None, None, image

    def check(self):
        if self.cancelled():
            raise isolation.TrialCancelled('Cancellation requested')

    def start(self, fixture):
        self.check()
        self.image_id = 'image-1'

    def raw(self, args, input=None, timeout=30):
        return b'[{"HostConfig":{},"Config":{}}]' if args[0] == 'inspect' else b''

    def command(self, args):
        return {'exit_code': 0, 'stdout': '', 'stderr': ''}

    def tool(self, name, args):
        return {'exit_code': 0, 'stdout': '', 'stderr': '', 'seconds': 0}

    def snapshot(self, path):
        self.artifact = {'status': 'complete', 'bytes_written': 0}

    def verify(self, folder, verifier):
        return {'exit_code': 0, 'stdout': '', 'stderr': ''}

    def cleanup(self):
        return []


class Killed(BaseException):
    """Stands for SIGKILL: no finalization of the open record is kept."""


class Lab:
    """Scripted provider. `faults[(model, slot)]` lists one fault for each request."""
    def __init__(self, root):
        self.root, self.store = root, Store(root)
        self.faults, self.requests, self.charged, self.trials = {}, [], 0.0, []
        self.lost, self.fraction = None, 1.0

    def request(self, provider, messages, allowed, check, remaining, progress=None):
        config = provider.config
        size = len(json.dumps(request_body(config, messages, allowed)).encode())
        reserve = request_reserve(config, size)
        if reserve > remaining:
            raise BudgetExceeded('reserve exceeds remaining budget')
        check()
        trial = [t for r in self.store.runs() for t in self.store.trials(run_id=r['id'])
                 if t['status'] == 'RUNNING' and t['model'] == config.model][-1]
        key, turn = (config.model, trial['slot']), sum(m['role'] == 'assistant' for m in messages)
        script = self.faults.get(key, ['ok'])
        fault = script[turn] if turn < len(script) else 'ok'
        if fault == 'interrupt_before_send':
            raise KeyboardInterrupt()
        progress('request_started', request_reserve_usd=reserve, request_bytes=size)
        assert self.charged + reserve <= self.cap + 1e-12, 'request sent beyond the shared cap'
        self.requests.append(key)
        actual = reserve * (6 if fault == 'overcharge' else self.fraction)
        self.charged += actual
        if fault == 'killed':
            self.lost = next(t for t in self.store.trials(run_id=trial['run_id']) if t['id'] == trial['id'])
            raise Killed()
        if fault == 'interrupt':
            raise KeyboardInterrupt()
        if fault == 'error':
            raise ProviderError('Provider HTTP 500')
        if fault == 'cancel':
            cancel_batch(self.store, self.store.batches()[0]['id'])
            check()
        message = {'role': 'assistant', 'content': 'done'}
        if turn + 1 < len(script):
            message['tool_calls'] = [{'id': 'c', 'type': 'function', 'function': {'name': 'shell', 'arguments': '{"command":"true"}'}}]
        usage = {'prompt_tokens': 1, 'completion_tokens': 1} | ({} if fault == 'no_cost' else {'cost': actual})
        return dict(message=message, usage=usage, response_id='gen', ttft_seconds=None, api_seconds=0.0, raw=[],
                    request_reserve_usd=reserve, request_bytes=size)

    def run(self, spec, resume=None, retry_charged=False):
        """Return (batch id, trials started now as (label, slot), exception or None)."""
        self.cap, started, error = spec.spend_cap_usd, [], None

        def observe(event):
            if event['kind'] == 'trial_started':
                rows = self.store.trials(run_id=event['run_id'])
                started.append((event['label'], rows[-1]['slot']))
        try:
            run_batch(self.root, spec, resume, retry_charged, observer=observe)
        except (KeyboardInterrupt, Killed) as caught:
            error = caught
            if isinstance(caught, Killed):
                # Restore what was on disk at the moment of the kill.
                self.store.save(self.lost)
                for run in self.store.runs():
                    self.store.state(run['id'], 'RUNNING')
                self.store.batch_state(self.store.batches()[0]['id'], 'RUNNING')
        return self.store.batches()[0]['id'], started, error


@pytest.fixture(scope='module', autouse=True)
def replaced():
    # Each batch parses every task.yaml again. No test here edits the corpus, so parse it once.
    # Task identity stays real: tree_hash() still reads the files for every batch.
    load, parsed = models.load_tasks, models.load_tasks()
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv('ABL_TEST_KEY', 'controlled')
        patch.setattr(models, 'load_tasks', lambda root=None: load(root) if root else dict(parsed))
        patch.setattr(engine, 'Sandbox', FakeBox)
        patch.setattr(engine, 'image_identity', lambda runtime, image: 'image-1')
        patch.setattr(isolation, 'runtime_name', lambda name: 'podman')
        yield


@pytest.fixture
def lab(tmp_path, monkeypatch):
    return connect(Lab(tmp_path / 'data'), monkeypatch)


def connect(lab, patch):
    patch.setattr(engine.CompatibleProvider, 'request', lambda self, *a, **k: lab.request(self, *a, **k))
    return lab


def spec(cap=.2, labels='ab', repeats=1, tasks=TASKS, **changes):
    return BatchSpec.model_validate({'spend_cap_usd': cap, 'tasks': list(tasks), 'repeats': repeats, 'members': [
        {'label': label, 'config': AGENT | {'model': label} | changes.get(label, {})} for label in labels]})


def states(lab, bid):
    return {m['label']: m['slot_states'] for m in batch_summary(lab.store, bid)['members']}


# Cap enforcement

FAULTS = ('ok', 'ok', 'no_cost', 'error', 'interrupt', 'interrupt_before_send', 'killed')


@settings(max_examples=40, deadline=None)
@given(cap=st.floats(.008, .12), fraction=st.sampled_from([0, .3, 1]),
       faults=st.dictionaries(st.tuples(st.sampled_from('abc'), st.integers(0, 3)),
                              st.lists(st.sampled_from(FAULTS), min_size=1, max_size=3), max_size=8),
       resumes=st.lists(st.booleans(), min_size=1, max_size=4))
def test_hidden_charges_never_pass_the_cap_through_any_fault_and_resume(cap, fraction, faults, resumes):
    with tempfile.TemporaryDirectory() as directory, pytest.MonkeyPatch.context() as patch:
        lab = connect(Lab(Path(directory)), patch)
        lab.faults, lab.fraction = dict(faults), fraction
        value, bid = spec(cap, 'abc', repeats=2), None
        for retry_charged in [False, *resumes]:
            before = {} if bid is None else {(m['label'], s): t for m in lab.store.batch(bid)['members']
                                             for s, t in latest(lab, m['run_id']).items()}
            bid, started, error = lab.run(value, bid, retry_charged)
            # The cap holds for real charges, and the saved bound never understates them.
            bound = spent_bound(lab.store, bid)
            assert lab.charged <= bound + 1e-12 and bound <= cap + 1e-12
            # Slot order: no member starts slot n+1 before every slot-n start of this invocation.
            assert [s for _, s in started] == sorted(s for _, s in started)
            assert len(set(started)) == len(started)
            for key in started:
                old = before.get(key)
                if old:
                    assert old['status'] in ('INTERRUPTED', 'CANCELLED', 'RUNNING'), 'a finished slot ran again'
                    assert retry_charged or not charged(old), 'a held slot ran without --retry-charged'
            summary = batch_summary(lab.store, bid)
            if summary['cost_usd'] is not None:
                assert summary['cost_usd'] >= lab.charged - 1e-12, 'a total was shown below the real charge'
            held = sum(m['slot_states'].get('held_may_be_charged', 0) for m in summary['members'])
            if error is None:
                assert summary['notes']['held_slots'] == held
                assert summary['status'] in ('COMPLETED', 'STOPPED')
            # A fault fires once; the next invocation of that slot uses the default.
            for key in started:
                lab.faults.pop(key, None)


def latest(lab, rid):
    return {t['slot']: t for t in lab.store.trials(run_id=rid)}


def charged(trial):
    return trial['cost_usd'] != 0 or trial['request_pending'] or bool(trial['generation_ids'])


def test_reported_cost_above_reserve_is_never_lowered_by_a_later_missing_cost(lab):
    lab.faults[('a', 0)] = ['overcharge', 'no_cost']
    bid, _, _ = lab.run(spec(cap=1, labels='a', tasks=TASKS[:1]))
    assert spent_bound(lab.store, bid) >= lab.charged


def test_missing_cost_uses_a_reserve_only_for_its_own_request(lab):
    lab.faults[('a', 0)], lab.fraction = ['ok', 'no_cost'], 0
    bid, _, _ = lab.run(spec(cap=.01, labels='a', tasks=TASKS[:1]))
    trial = lab.store.trials(run_id=lab.store.batch(bid)['members'][0]['run_id'])[0]
    assert 0 < trial['cost_usd'] <= .01 and trial['cost_source'].startswith('estimated')


def test_overcharge_stops_every_later_request(lab):
    lab.faults[('a', 0)] = ['overcharge']
    bid, started, _ = lab.run(spec(cap=.03))
    assert started == [('a', 0)] and lab.charged > .03
    assert set(batch_summary(lab.store, bid)['notes']['stopped_members']) == {'a', 'b'}


def test_expensive_member_stops_and_cheaper_member_continues(lab):
    dear = {'input_price_per_million': 5.0}
    bid, started, _ = lab.run(spec(cap=.06, repeats=2, a=dear))
    assert started == [('a', 0), ('b', 0), ('b', 1), ('b', 2), ('b', 3)]
    assert states(lab, bid) == {'a': {'passed': 1, 'not_started': 3}, 'b': {'passed': 4}}
    assert list(batch_summary(lab.store, bid)['notes']['stopped_members']) == ['a']


def test_member_limit_below_the_shared_cap_still_holds(lab):
    bid, _, _ = lab.run(spec(cap=.2, repeats=2, a={'spend_limit_usd': .008}))
    s = batch_summary(lab.store, bid)
    assert s['members'][0]['cost_usd'] <= .008 and s['members'][0]['passes'] >= 1
    assert s['members'][1]['passes'] == 4


# Fairness

def test_every_member_gets_each_slot_before_any_member_gets_the_next(lab):
    _, started, _ = lab.run(spec(cap=1, labels='abc', repeats=3))
    assert started == [(label, slot) for slot in range(6) for label in 'abc']


def test_a_failing_member_does_not_change_the_turns_of_others(lab):
    for slot in range(4):
        lab.faults[('a', slot)] = ['error']
    _, started, _ = lab.run(spec(cap=1, labels='abc', repeats=2))
    assert started == [(label, slot) for slot in range(4) for label in 'abc']


def test_resume_serves_the_member_that_is_behind_first(lab):
    lab.faults[('b', 1)] = ['interrupt_before_send']
    value = spec(cap=1, repeats=2)
    bid, started, error = lab.run(value)
    assert isinstance(error, KeyboardInterrupt) and started == [('a', 0), ('b', 0), ('a', 1), ('b', 1)]
    lab.faults.clear()
    _, started, _ = lab.run(value, bid)
    assert started == [('b', 1), ('a', 2), ('b', 2), ('a', 3), ('b', 3)]


# Interrupted-slot resume

@pytest.mark.parametrize('stop', ['a', 'b'])
def test_failed_batch_creation_can_resume_with_every_member(lab, monkeypatch, stop):
    original, calls = Store.add_batch_member, []

    def add(self, bid, member, label, rid):
        calls.append(label)
        if label == stop:
            raise KeyboardInterrupt()
        original(self, bid, member, label, rid)
    monkeypatch.setattr(Store, 'add_batch_member', add)
    bid, started, _ = lab.run(spec(labels='abc'))
    assert started == [] and calls[-1] == stop
    assert lab.store.batch(bid)['status'] == 'INTERRUPTED'
    monkeypatch.setattr(Store, 'add_batch_member', original)
    _, started, _ = lab.run(spec(labels='abc'), bid)
    assert started == [(label, slot) for slot in range(2) for label in 'abc']
    assert [(m['member'], m['label']) for m in lab.store.batch(bid)['members']] == [(0, 'a'), (1, 'b'), (2, 'c')]
    assert batch_summary(lab.store, bid)['status'] == 'COMPLETED'


def test_cancel_during_batch_creation_is_kept(lab, monkeypatch):
    original = Store.add_batch_member

    def add(self, bid, member, label, rid):
        original(self, bid, member, label, rid)
        if label == 'b':
            cancel_batch(self, bid)
    monkeypatch.setattr(Store, 'add_batch_member', add)
    bid, started, _ = lab.run(spec())
    assert started == [] and lab.store.batch(bid)['status'] == 'CANCELLED'


@pytest.mark.parametrize('fault,saved', [('interrupt_before_send', 'INTERRUPTED'), ('ok', 'COMPLETED'), ('killed', 'INTERRUPTED')])
def test_failed_resume_keeps_the_saved_state_and_never_running(lab, monkeypatch, fault, saved):
    lab.faults[('a', 1)] = [fault]
    bid, _, _ = lab.run(spec())
    original = engine.RunSession.open

    def opened(self, resume=None):
        if self.config.model == 'b':
            raise ValueError('This run is already active')
        return original(self, resume)
    monkeypatch.setattr(engine.RunSession, 'open', opened)
    with pytest.raises(ValueError, match='already active'):
        lab.run(spec(), bid)
    assert lab.store.batch(bid)['status'] == saved
    assert lab.store.run(lab.store.batch(bid)['members'][0]['run_id'])['status'] == saved


def test_killed_process_is_recovered_as_held_with_its_full_reserve(lab):
    lab.faults[('b', 0)] = ['ok', 'killed']
    bid, _, error = lab.run(spec())
    assert isinstance(error, Killed) and states(lab, bid)['b'] == {'running': 1, 'not_started': 1}
    lab.faults.clear()
    _, started, _ = lab.run(spec(), bid)
    assert started == [('a', 1), ('b', 1)]
    s = batch_summary(lab.store, bid)
    assert s['members'][1]['slot_states'] == {'held_may_be_charged': 1, 'passed': 1}
    assert s['cost_usd'] is None and s['known_cost_subtotal_usd'] > 0
    assert s['spend_bound_usd'] >= lab.charged and s['status'] == 'STOPPED'


def test_cancel_during_a_request_holds_the_slot(lab):
    lab.faults[('a', 0)] = ['cancel']
    bid, started, _ = lab.run(spec())
    assert started == [('a', 0)] and lab.store.batch(bid)['status'] == 'CANCELLED'
    lab.faults.clear()
    _, started, _ = lab.run(spec(), bid)
    assert started == [('b', 0), ('a', 1), ('b', 1)]
    assert states(lab, bid)['a'] == {'held_may_be_charged': 1, 'passed': 1}


# --retry-charged

def test_interruption_before_any_request_needs_no_flag(lab):
    lab.faults[('a', 0)] = ['interrupt_before_send']
    bid, _, _ = lab.run(spec())
    assert states(lab, bid)['a']['interrupted_retryable'] == 1
    lab.faults.clear()
    _, started, _ = lab.run(spec(), bid)
    assert started[0] == ('a', 0) and batch_summary(lab.store, bid)['status'] == 'COMPLETED'


def test_retry_keeps_the_first_attempt_and_its_charge(lab):
    lab.faults[('a', 0)] = ['interrupt']
    bid, _, _ = lab.run(spec())
    first = spent_bound(lab.store, bid)
    lab.faults.clear()
    _, started, _ = lab.run(spec(), bid, retry_charged=True)
    assert started == [('a', 0), ('b', 0), ('a', 1), ('b', 1)]
    rows = lab.store.trials(run_id=lab.store.batch(bid)['members'][0]['run_id'])
    assert Counter(t['slot'] for t in rows) == {0: 2, 1: 1} and rows[0]['cost_usd'] is None
    s = batch_summary(lab.store, bid)
    assert s['status'] == 'COMPLETED' and s['cost_usd'] is None and s['spend_bound_usd'] > first > 0


def test_consent_to_retry_does_not_carry_to_the_next_resume(lab):
    lab.faults[('a', 0)] = ['interrupt']
    bid, _, _ = lab.run(spec())
    lab.run(spec(), bid, retry_charged=True)
    lab.faults.clear()
    _, started, _ = lab.run(spec(), bid)
    assert ('a', 0) not in started and states(lab, bid)['a']['held_may_be_charged'] == 1


def test_retry_cannot_pass_the_cap(lab):
    lab.faults[('a', 0)] = ['interrupt']
    value = spec(cap=.011, tasks=TASKS[:1])
    bid, _, _ = lab.run(value)
    lab.faults.clear()
    _, started, _ = lab.run(value, bid, retry_charged=True)
    notes = batch_summary(lab.store, bid)['notes']
    # The slot is still held, so the summary must say so even though the cap stopped its member.
    assert started == [] and set(notes['stopped_members']) == {'a', 'b'} and notes['held_slots'] == 1


def test_attempt_without_a_finite_bound_blocks_paid_resume_even_with_the_flag(lab):
    lab.faults[('a', 0)] = ['interrupt']
    bid, _, _ = lab.run(spec())
    trial = lab.store.trials(run_id=lab.store.batch(bid)['members'][0]['run_id'])[0]
    lab.store.save(trial | {'unsettled_reserve_usd': None})
    lab.faults.clear()
    _, started, _ = lab.run(spec(), bid, retry_charged=True)
    assert started == [] and all('finite bound' in r for r in batch_summary(lab.store, bid)['notes']['stopped_members'].values())
    sent = len(lab.requests)
    preview = batch.plan(spec())
    result = CliRunner().invoke(app, ['batch', 'start', '--root', str(lab.root), '--resume', bid, '--retry-charged',
                                      '--accept-cost', '0.2', '--plan-hash', preview['plan_sha256']])
    assert result.exit_code == 2 and 'no finite charge bound' in result.output and len(lab.requests) == sent


def test_reference_members_continue_when_paid_members_stop(lab):
    lab.faults[('a', 0)] = ['overcharge']
    value = BatchSpec.model_validate({'spend_cap_usd': .02, 'tasks': list(TASKS), 'members': [
        {'label': 'a', 'config': AGENT | {'model': 'a'}}, {'label': 'ref', 'config': {'runner': 'reference'}}]})
    bid, started, _ = lab.run(value)
    assert started == [('a', 0), ('ref', 0), ('ref', 1)]
    assert states(lab, bid)['ref'] == {'passed': 2}
