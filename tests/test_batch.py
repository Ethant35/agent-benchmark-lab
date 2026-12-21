"""Batch scheduling, consent, cap and resume rules. No containers, no provider.
Author: Ethan. A fake executor writes controlled records; they are not results.
"""
import uuid

import pytest
import yaml
from fastapi.testclient import TestClient
from typer.testing import CliRunner

import abl.batch as batch
import abl.engine as engine
from abl.api import create_app
from abl.batch import BatchSpec, batch_summary, member_configs, plan, run_batch
from abl.cli import app
from abl.engine import manifest_hash
from abl.store import Store

runner = CliRunner()
AGENT = dict(runner='agent', provider='openrouter', supports_tools=True,
             input_price_per_million=1.0, output_price_per_million=2.0, max_requests=2, max_output_tokens=100)


def spec(cap=0.05, members=None, tasks=('bugfix-rounding', 'feature-slugify'), repeats=1):
    members = members or [{'label': 'a', 'config': AGENT | {'model': 'x/a'}},
                          {'label': 'b', 'config': AGENT | {'model': 'x/b'}}]
    return BatchSpec.model_validate({'spend_cap_usd': cap, 'tasks': list(tasks), 'repeats': repeats, 'members': members})


@pytest.fixture
def fake(monkeypatch):
    """Replace runtime, image and execution with a controlled recorder."""
    calls, plans = [], {}
    monkeypatch.setattr(engine, 'image_identity', lambda runtime, image: 'image-1')
    import abl.isolation as isolation
    monkeypatch.setattr(isolation, 'runtime_name', lambda name: 'podman')

    def execute(self, slot):
        tid = self.schedule[slot][1]
        outcome = plans.get((self.config.model, slot), {})
        cost = outcome.get('cost', 0.001 if self.config.runner == 'agent' else 0)
        status = outcome.get('status', 'PASS')
        t = engine.trial_record(self.rid, slot, self.tasks[tid][0], self.tasks[tid][1], self.config, self.store.root)
        t.update(status=status, failure_category=None if status == 'PASS' else 'verification_failed',
                 corpus_hash=manifest_hash(self.manifest), image_id='image-1', wall_seconds=1.0, completed_at='now')
        if self.config.runner == 'agent':
            t.update(cost_usd=cost, cost_source='provider.usage.cost' if cost is not None else 'unavailable: interrupted request',
                     generation_ids=['gen'], known_cost_subtotal_usd=0.0 if cost is None else None,
                     unsettled_reserve_usd=outcome.get('reserve'))
        self.store.save(t)
        calls.append((self.config.model, slot))
        if outcome.get('interrupt'):
            raise KeyboardInterrupt()
        return t
    monkeypatch.setattr(engine.RunSession, 'execute', execute)
    return calls, plans


def test_members_inherit_batch_schedule_and_reject_owned_fields():
    configs = member_configs(spec())
    assert all(c.tasks == ['bugfix-rounding', 'feature-slugify'] and c.spend_limit_usd == .05 for c in configs)
    bad = spec(members=[{'label': 'a', 'config': AGENT | {'model': 'x/a', 'tasks': ['bugfix-rounding']}}])
    with pytest.raises(ValueError, match='batch level'):
        member_configs(bad)
    with pytest.raises(ValueError, match='identical'):
        member_configs(spec(members=[{'label': 'a', 'config': AGENT | {'model': 'x'}},
                                     {'label': 'b', 'config': AGENT | {'model': 'x'}}]))
    with pytest.raises(ValueError, match='input_price'):
        member_configs(spec(members=[{'label': 'a', 'config': {'runner': 'agent', 'provider': 'openrouter', 'model': 'x', 'supports_tools': True}}]))
    with pytest.raises(ValueError, match='exceed'):
        member_configs(spec(members=[{'label': 'a', 'config': AGENT | {'model': 'x', 'spend_limit_usd': 1}}]))


def test_plan_is_deterministic_and_bounds_with_token_budget():
    first, second = plan(spec()), plan(spec())
    assert first['plan_sha256'] == second['plan_sha256'] and first['paid']
    assert all(m['worst_case_basis'].startswith('estimate') for m in first['members'])
    bounded = plan(spec(members=[{'label': 'a', 'config': AGENT | {'model': 'x', 'token_budget': 10000}}]))
    assert bounded['members'][0]['worst_case_basis'].startswith('bound')
    assert plan(spec(cap=.06))['plan_sha256'] != first['plan_sha256']


def test_round_robin_order_and_per_member_results(tmp_path, fake):
    calls, plans = fake
    plans[('x/b', 1)] = {'status': 'FAIL'}
    bid = run_batch(tmp_path, spec())
    assert calls == [('x/a', 0), ('x/b', 0), ('x/a', 1), ('x/b', 1)]
    s = batch_summary(Store(tmp_path), bid)
    assert s['status'] == 'COMPLETED'
    a, b = s['members']
    assert (a['passes'], a['attempts'], b['passes'], b['attempts']) == (2, 2, 1, 2)
    assert b['cells']['feature-slugify']['slot_states'] == {'failed': 1}
    group = s['comparison_groups'][0]
    assert group['comparable_tasks'] == ['bugfix-rounding', 'feature-slugify']
    assert [r['pass_rate'] for r in group['results']] == [1.0, .5]
    assert group['costs_comparable'] and s['cost_usd'] == pytest.approx(.004)


def test_shared_cap_stops_members_before_overspending(tmp_path, fake):
    calls, plans = fake
    for slot in range(2):
        plans[('x/a', slot)] = {'cost': .0225}
    bid = run_batch(tmp_path, spec(cap=.05))
    # a spends .0225, b .001, a .0225: remaining .004 cannot cover b's ~.007 first reserve.
    assert calls == [('x/a', 0), ('x/b', 0), ('x/a', 1)]
    s = batch_summary(Store(tmp_path), bid)
    assert s['status'] == 'STOPPED'
    assert 'cap' in s['notes']['stopped_members']['b']
    assert s['members'][1]['slot_states'] == {'passed': 1, 'not_started': 1}
    assert s['spend_bound_usd'] <= .05
    # Only the task both members finished is comparable.
    assert s['comparison_groups'][0]['comparable_tasks'] == ['bugfix-rounding']


def test_unknown_cost_stays_unknown_and_counts_at_reserve(tmp_path, fake):
    calls, plans = fake
    plans[('x/a', 0)] = {'cost': None, 'reserve': .03}
    bid = run_batch(tmp_path, spec(cap=.05))
    s = batch_summary(Store(tmp_path), bid)
    assert s['cost_usd'] is None and s['members'][0]['cost_usd'] is None
    assert s['members'][0]['unknown_cost_attempts'] == 1
    assert s['spend_bound_usd'] >= .03
    assert not s['comparison_groups'][0]['costs_comparable']


def test_unbounded_unknown_cost_stops_paid_members(tmp_path, fake):
    calls, plans = fake
    plans[('x/a', 0)] = {'cost': None, 'reserve': None}
    bid = run_batch(tmp_path, spec())
    assert calls == [('x/a', 0)]
    notes = batch_summary(Store(tmp_path), bid)['notes']['stopped_members']
    assert set(notes) == {'a', 'b'} and 'unknown' in notes['a']


def test_resume_holds_possibly_charged_attempts(tmp_path, fake):
    calls, plans = fake
    plans[('x/b', 0)] = {'status': 'INTERRUPTED', 'interrupt': True}
    with pytest.raises(KeyboardInterrupt):
        run_batch(tmp_path, spec())
    store = Store(tmp_path)
    bid = store.batches()[0]['id']
    assert store.batch(bid)['status'] == 'INTERRUPTED'
    calls.clear(); plans.clear()
    run_batch(tmp_path, spec(), resume=bid)
    assert ('x/b', 0) not in calls and ('x/a', 0) not in calls
    assert calls == [('x/a', 1), ('x/b', 1)]
    s = batch_summary(store, bid)
    assert s['status'] == 'STOPPED' and s['notes']['held_slots'] == 1
    assert s['members'][1]['slot_states']['held_may_be_charged'] == 1
    calls.clear()
    run_batch(tmp_path, spec(), resume=bid, retry_charged=True)
    assert calls == [('x/b', 0)]
    assert batch_summary(store, bid)['status'] == 'COMPLETED'


def test_free_interrupted_reference_slot_is_retried(tmp_path, fake):
    calls, plans = fake
    members = [{'label': 'ok', 'config': {'runner': 'reference'}},
               {'label': 'fail', 'config': {'runner': 'reference', 'reference_mode': 'fail'}}]
    plans[('deterministic-reference', 0)] = {'status': 'INTERRUPTED', 'interrupt': True}
    with pytest.raises(KeyboardInterrupt):
        run_batch(tmp_path, spec(members=members))
    bid = Store(tmp_path).batches()[0]['id']
    plans.clear(); calls.clear()
    run_batch(tmp_path, spec(members=members), resume=bid)
    assert calls[0] == ('deterministic-reference', 0)
    s = batch_summary(Store(tmp_path), bid)
    assert s['status'] == 'COMPLETED' and not s['paid'] and s['spend_cap_usd'] == 0


def test_resume_requires_saved_spec(tmp_path, fake):
    bid = run_batch(tmp_path, spec())
    with pytest.raises(ValueError, match='saved batch'):
        run_batch(tmp_path, spec(cap=.06), resume=bid)


def test_reference_and_model_members_never_pool(tmp_path, fake):
    members = [{'label': 'ref', 'config': {'runner': 'reference'}}, {'label': 'a', 'config': AGENT | {'model': 'x/a'}}]
    s = batch_summary(Store(tmp_path), run_batch(tmp_path, spec(members=members)))
    assert [g['runner'] for g in s['comparison_groups']] == ['agent', 'reference']
    assert all(len(g['members']) == 1 for g in s['comparison_groups'])


def test_changed_identity_is_not_comparable(tmp_path, fake):
    store = Store(tmp_path)
    bid = run_batch(tmp_path, spec())
    rid = store.batch(bid)['members'][1]['run_id']
    trial = store.trials(run_id=rid)[0]
    trial['fixture_hash'] = None
    store.save(trial)
    group = batch_summary(store, bid)['comparison_groups'][0]
    assert group['comparable_tasks'] == ['feature-slugify']
    assert 'verified' in group['excluded_tasks']['bugfix-rounding']
    # A second, verified attempt restores comparability; the unverified one stays excluded.
    good = dict(trial, id=uuid.uuid4().hex, status='FAIL', fixture_hash=trial_fixture(store, bid))
    store.save(good)
    group = batch_summary(store, bid)['comparison_groups'][0]
    assert group['comparable_tasks'] == ['bugfix-rounding', 'feature-slugify']
    assert (group['results'][1]['passes'], group['results'][1]['attempts'],
            group['results'][1]['unverified_attempts_excluded']) == (1, 2, 1)
    # A complete identity that disagrees with the saved manifest fails parity for the task.
    store.save(dict(good, id=uuid.uuid4().hex, status='PASS', image_id='image-2'))
    group = batch_summary(store, bid)['comparison_groups'][0]
    assert group['comparable_tasks'] == ['feature-slugify']
    assert 'contradicts' in group['excluded_tasks']['bugfix-rounding']


def trial_fixture(store, bid):
    rid = store.batch(bid)['members'][0]['run_id']
    return next(t['fixture_hash'] for t in store.trials(run_id=rid) if t['task_id'] == 'bugfix-rounding')


def write(tmp_path, data):
    path = tmp_path / 'batch.yaml'
    path.write_text(yaml.safe_dump(data))
    return path


def test_cli_plan_writes_nothing_and_consent_needs_cap_and_hash(tmp_path):
    data = {'spend_cap_usd': .05, 'tasks': ['bugfix-rounding'],
            'members': [{'label': 'a', 'config': AGENT | {'model': 'x/a'}}]}
    path, root = write(tmp_path, data), tmp_path / 'data'
    result = runner.invoke(app, ['batch', 'start', str(path), '--root', str(root), '--plan'])
    assert result.exit_code == 0, result.output
    assert 'Shared spending cap: $0.05' in result.output and 'Plan SHA256' in result.output
    assert not root.exists()
    digest = result.output.split('Plan SHA256: ')[1].split()[0]
    for args in (['--accept-cost', '0.05'], ['--accept-cost', '0.04', '--plan-hash', digest], ['--plan-hash', digest]):
        bad = runner.invoke(app, ['batch', 'start', str(path), '--root', str(root), *args])
        assert bad.exit_code == 2 and 'must equal' in bad.output
    declined = runner.invoke(app, ['batch', 'start', str(path), '--root', str(root)], input='n\n')
    assert declined.exit_code == 0 and 'No batch started' in declined.output
    assert not (root / 'results.sqlite3').exists()


def test_cli_reference_batch_rejects_cost_flags(tmp_path):
    data = {'spend_cap_usd': .01, 'members': [{'label': 'r', 'config': {'runner': 'reference'}}]}
    result = runner.invoke(app, ['batch', 'start', str(write(tmp_path, data)), '--root', str(tmp_path / 'd'), '--accept-cost', '0.01'])
    assert result.exit_code == 2 and 'only to batches with model members' in result.output


def test_cli_bad_file_is_readable(tmp_path):
    path = tmp_path / 'b.yaml'
    path.write_text('spend_cap_usd: [')
    result = runner.invoke(app, ['batch', 'start', str(path), '--plan'])
    assert result.exit_code == 2 and 'Cannot read batch file' in result.output and 'Traceback' not in result.output


def test_api_lists_and_summarizes_batches(tmp_path, fake):
    bid = run_batch(tmp_path, spec())
    client = TestClient(create_app(tmp_path), base_url='http://localhost')
    listed = client.get('/api/batches').json()
    assert listed[0]['id'] == bid and listed[0]['members'] == ['a', 'b']
    detail = client.get(f'/api/batches/{bid}').json()
    assert detail['comparison_groups'][0]['comparable_tasks'] == ['bugfix-rounding', 'feature-slugify']
    assert client.get('/api/batches/' + uuid.uuid4().hex).status_code == 404
    assert client.get('/api/batches/not-an-id').status_code == 400
