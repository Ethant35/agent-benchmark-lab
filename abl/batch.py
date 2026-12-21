"""Batch runs: several configurations, one task schedule, one shared spending cap.

Author: Ethan.

A batch is a list of ordinary runs that share tasks, repeats, runtime and image.
Each member keeps its own run record, manifest and evidence, so every existing
view, export and matched comparison still works. The batch adds three things:

* one finite local spending cap across every member, checked before each request;
* round-robin slot order, so an early member cannot use the whole cap first;
* resume that never re-runs an attempt that may have been charged, unless the
  operator asks for it explicitly with --retry-charged.
"""
from collections import Counter
import hashlib
import json
import math
import signal
import uuid

from pydantic import Field

from .comparison import _identity, outcome_kind
from .engine import RunSession, charge_bound, may_have_been_charged
from .models import DEFAULT_TASK_SET, Config, Strict, select_task_set, tasks_for_manifest, tree_hash, validate_run_id
from .presentation import _cost
from .providers import first_request_reserve, request_reserve
from .store import TERMINAL, Store

# Fields the batch owns so every member runs the same schedule.
BATCH_OWNED = ('tasks', 'repeats', 'runtime', 'image')
# Preview-only assumption when no token budget bounds the request size.
ASSUMED_REQUEST_BYTES = 65_536
DEFAULT_IMAGE = Config().image


class BatchMember(Strict):
    label: str = Field(pattern=r'^[A-Za-z0-9][A-Za-z0-9 ._:/-]{0,63}$')
    config: dict


class BatchSpec(Strict):
    schema_version: int = Field(default=1, ge=1, le=1)
    spend_cap_usd: float = Field(gt=0, le=100)
    task_set: str = DEFAULT_TASK_SET
    tasks: list[str] = []
    repeats: int = Field(default=1, ge=1, le=20)
    runtime: str = Field(default='podman', pattern=r'^(auto|docker|podman)$')
    image: str = DEFAULT_IMAGE
    members: list[BatchMember] = Field(min_length=1, max_length=12)


def member_configs(spec):
    """Validate members into ordinary run configurations with batch-owned fields."""
    from .guided import validate_model_config
    configs, labels = [], set()
    for index, member in enumerate(spec.members, 1):
        if member.label in labels:
            raise ValueError(f'Member {index}: labels must be unique')
        labels.add(member.label)
        data = dict(member.config)
        owned = [key for key in BATCH_OWNED if key in data]
        if owned:
            raise ValueError(f'Member {member.label}: set {", ".join(owned)} at batch level, not per member')
        data.update(tasks=list(spec.tasks), repeats=spec.repeats, runtime=spec.runtime, image=spec.image)
        if data.get('runner') == 'agent':
            missing = [k for k in ('provider', 'model', 'input_price_per_million', 'output_price_per_million') if data.get(k) is None]
            if missing:
                raise ValueError(f'Member {member.label}: model run needs explicit {", ".join(missing)}')
            data.setdefault('spend_limit_usd', spec.spend_cap_usd)
            if data['spend_limit_usd'] > spec.spend_cap_usd:
                raise ValueError(f'Member {member.label}: spend_limit_usd cannot exceed the shared cap')
        try:
            config = Config.model_validate(data)
        except ValueError:
            # Validation errors may echo raw input; keep the message generic.
            raise ValueError(f'Member {member.label}: invalid configuration fields or values') from None
        if config.runner == 'agent':
            validate_model_config(config)
        configs.append(config)
    if len({c.fingerprint() for c in configs}) != len(configs):
        raise ValueError('Two members have identical configurations; each member must differ')
    return configs


def read_spec(path):
    import yaml
    try:
        data = yaml.safe_load(path.read_text())
        if not isinstance(data, dict):
            raise ValueError('expected a YAML mapping')
        return BatchSpec.model_validate(data)
    except (OSError, ValueError, yaml.YAMLError):
        raise ValueError('Cannot read batch file. Use a YAML mapping with spend_cap_usd and members; see examples/batch.yaml.') from None


def plan(spec):
    """Dry-run cost preview. No store, runtime or provider access."""
    task_set, tasks = select_task_set(spec.task_set)
    configs = member_configs(spec)
    chosen = spec.tasks or list(tasks)
    unknown = [t for t in chosen if t not in tasks]
    if unknown:
        raise ValueError(f'Task not in task set {spec.task_set}: ' + ', '.join(unknown))
    schedule = chosen * spec.repeats
    members = []
    for member, config in zip(spec.members, configs):
        row = {'label': member.label, 'runner': config.runner, 'provider': config.provider,
               'model': config.model, 'config_hash': config.fingerprint(), 'trials': len(schedule)}
        if config.runner == 'reference':
            row.update(first_request_reserve_usd=0.0, trial_worst_case_usd=0.0,
                       schedule_worst_case_usd=0.0, worst_case_basis='reference control; no provider requests')
        else:
            first = max(first_request_reserve(config, tasks[t][0]) for t in chosen)
            per_trial, basis = [], set()
            for tid in schedule:
                task = tasks[tid][0]
                limit = config.token_budget or task.token_budget
                if limit:
                    # The engine refuses any request whose bytes plus reserve exceed the budget.
                    per_trial.append(config.max_requests * request_reserve(config, limit))
                    basis.add('bound: token budget limits request size')
                else:
                    per_trial.append(config.max_requests * request_reserve(config, ASSUMED_REQUEST_BYTES))
                    basis.add(f'estimate: assumes requests of at most {ASSUMED_REQUEST_BYTES:,} bytes')
            row.update(first_request_reserve_usd=first, trial_worst_case_usd=max(per_trial),
                       schedule_worst_case_usd=sum(per_trial), worst_case_basis='; '.join(sorted(basis)),
                       max_requests=config.max_requests, max_output_tokens=config.max_output_tokens,
                       input_price_per_million=config.input_price_per_million,
                       output_price_per_million=config.output_price_per_million,
                       endpoint=config.endpoint)
        members.append(row)
    identity = [{'id': t, 'version': tasks[t][0].version, 'sha256': tree_hash(tasks[t][1])} for t in chosen]
    paid = any(c.runner == 'agent' for c in configs)
    digest = hashlib.sha256(json.dumps({'spec': spec.model_dump(), 'tasks': identity, 'task_set': task_set}, sort_keys=True).encode()).hexdigest()
    return {'plan_sha256': digest, 'task_set': task_set, 'spend_cap_usd': spec.spend_cap_usd if paid else 0.0,
            'paid': paid, 'tasks': chosen, 'repeats': spec.repeats, 'scheduled_trials': len(schedule) * len(configs),
            'members': members, 'schedule_worst_case_usd': sum(m['schedule_worst_case_usd'] for m in members),
            'order': 'round-robin: each slot runs for every member before the next slot'}


def spent_bound(store, bid):
    """Upper bound of spending across all member runs, or None when unprovable."""
    total = 0.0
    for member in store.batch(bid)['members']:
        for trial in store.trials(run_id=member['run_id']):
            if trial.get('runner') == 'reference':
                continue
            bound = charge_bound(trial)
            if bound is None:
                return None
            total += bound
    return total


def run_batch(root, spec, resume=None, retry_charged=False, observer=None):
    """Execute a batch. Consent is the caller's job and must precede this call."""
    from .isolation import runtime_name
    from .recovery import store_lock
    if resume is not None:
        validate_run_id(resume)
    store = Store(root)
    with store_lock(store.root):
        return _run_batch_locked(store, spec, resume, retry_charged, observer, runtime_name)


def _run_batch_locked(store, spec, resume, retry_charged, observer, runtime_name):
    import fcntl, os
    configs = member_configs(spec)
    if resume:
        saved = store.batch(resume)
        if saved and 'task_set' not in saved['spec']:
            raise ValueError('This batch predates task sets and cannot resume; start a new batch')
        first = store.manifest(saved['members'][0]['run_id']) if saved and saved['members'] else None
        # No member run means that creation stopped early and nothing ran yet.
        task_set, tasks = (tasks_for_manifest(first.get('task_set')) if first else select_task_set(spec.task_set))
    else:
        task_set, tasks = select_task_set(spec.task_set)
    runtime = runtime_name(spec.runtime)
    bid = resume or uuid.uuid4().hex
    lock = os.fdopen(os.open(store.root / ('batch-' + bid + '.lock'), os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600), 'a+')
    sessions = []
    try:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError('This batch is already active') from None

        def guard():
            bound = spent_bound(store, bid)
            return -math.inf if bound is None else spec.spend_cap_usd - bound

        def labelled(label):
            return (lambda event: observer(event | {'label': label})) if observer else None
        sessions = [RunSession(store, c, runtime, tasks, labelled(m.label), budget_guard=guard, task_set=task_set)
                    for c, m in zip(configs, spec.members)]
        notes = {'stopped_members': {}, 'held_slots': 0}
        if resume:
            saved = store.batch(bid)
            if not saved:
                raise ValueError('Batch not found')
            if BatchSpec.model_validate(saved['spec']).model_dump() != spec.model_dump():
                raise ValueError('Resume must use the saved batch specification')
            store.batch_state(bid, cancel=False)
        else:
            store.create_batch(bid, spec.model_dump())
            saved = store.batch(bid)
        registered = {m['member']: m['run_id'] for m in saved['members']}
        earlier = {rid: store.run(rid)['status'] for rid in registered.values()}
        try:
            for index, (session, member) in enumerate(zip(sessions, spec.members)):
                if index in registered:
                    session.open(registered[index])
                else:
                    # New batch, or creation stopped before this member had a run.
                    store.add_batch_member(bid, index, member.label, session.open())
        except BaseException:
            # Nothing ran. Put back each saved state; a dead process's RUNNING is not one.
            _interrupt(store, bid, sessions)
            for rid, state in earlier.items():
                if state != 'RUNNING' and any(s.rid == rid for s in sessions):
                    store.state(rid, state)
            if resume and saved['status'] != 'RUNNING':
                store.batch_state(bid, saved['status'])
            raise
        store.batch_state(bid, 'RUNNING')
        if observer:
            observer({'kind': 'batch_started', 'batch_id': bid})
        old_handler = signal.getsignal(signal.SIGTERM)

        def terminate(signum, frame):
            raise KeyboardInterrupt()
        signal.signal(signal.SIGTERM, terminate)
        try:
            slots = len(sessions[0].schedule)
            for slot in range(slots):
                if store.batch_cancelled(bid):
                    break
                for index, (session, member) in enumerate(zip(sessions, spec.members)):
                    if store.batch_cancelled(bid):
                        break
                    if member.label in notes['stopped_members'] or store.cancelled(session.rid):
                        continue
                    latest = session.latest().get(slot)
                    if latest and latest['status'] not in ('INTERRUPTED', 'CANCELLED'):
                        continue
                    if latest and may_have_been_charged(latest) and not retry_charged:
                        continue
                    if session.config.runner == 'agent':
                        task = tasks[session.schedule[slot][1]][0]
                        remaining = guard()
                        if remaining < first_request_reserve(session.config, task):
                            notes['stopped_members'][member.label] = (
                                'unknown charge without a finite bound' if remaining == -math.inf
                                else 'shared spending cap cannot cover the next request reserve')
                            continue
                    session.execute(slot)
            cancelled = store.batch_cancelled(bid)
            incomplete = False
            for session in sessions:
                latest = session.latest()
                done = all(s in latest and latest[s]['status'] in TERMINAL - {'INTERRUPTED', 'CANCELLED'}
                           for s, _ in session.schedule)
                incomplete |= not done
                status = 'CANCELLED' if cancelled or store.cancelled(session.rid) else 'COMPLETED' if done else 'STOPPED'
                store.state(session.rid, status)
            status = 'CANCELLED' if cancelled else 'STOPPED' if incomplete else 'COMPLETED'
            notes['held_slots'] = _held_slots(sessions)
            store.batch_state(bid, status, notes=notes)
        except BaseException:
            notes['held_slots'] = _held_slots(sessions)
            _interrupt(store, bid, sessions, notes)
            raise
        finally:
            signal.signal(signal.SIGTERM, old_handler)
    finally:
        for session in sessions:
            session.close()
        lock.close()
    return bid


def _held_slots(sessions):
    """Slots whose latest attempt stopped early and may have been charged."""
    return sum(t['status'] in ('INTERRUPTED', 'CANCELLED') and may_have_been_charged(t)
               for session in sessions for t in session.latest().values())


def _interrupt(store, bid, sessions, notes=None):
    """Mark an unfinished batch and its open runs as resumable, never as running."""
    for session in sessions:
        if session.rid:
            store.state(session.rid, 'INTERRUPTED')
    store.batch_state(bid, 'INTERRUPTED', notes=notes)


def cancel_batch(store, bid):
    batch = store.batch(bid)
    if not batch:
        raise ValueError('Batch not found')
    if batch['status'] != 'RUNNING':
        raise ValueError('Batch is not active')
    store.batch_state(bid, cancel=True)
    for member in batch['members']:
        run = store.run(member['run_id'])
        if run and run['status'] == 'RUNNING':
            store.state(member['run_id'], 'CANCELLING', True)
    return {'batch_id': bid, 'cancellation_requested': True}


def _slot_state(attempts):
    if not attempts:
        return 'not_started'
    latest = attempts[-1]
    if latest['status'] == 'RUNNING':
        return 'running'
    if latest['status'] in ('INTERRUPTED', 'CANCELLED'):
        return 'held_may_be_charged' if may_have_been_charged(latest) else 'interrupted_retryable'
    return 'passed' if latest['status'] == 'PASS' else 'failed'


IDENTITY_FIELDS = ('task_id', 'task_version', 'task_artifact_id', 'fixture_hash', 'image_id', 'runner')


def _contradicts(trial, identity):
    """A complete identity that disagrees with its own saved run, not merely a missing one."""
    return identity is None and all(isinstance(trial.get(f), str) and trial[f] for f in IDENTITY_FIELDS)


def _cost_view(rows, unfinished=()):
    """Total is unknown while any attempt is unfinished: its charge is not settled."""
    total, known = _cost(rows)
    if any(r.get('runner') != 'reference' for r in unfinished):
        total = None
    return {'cost_usd': total, 'known_cost_subtotal_usd': known,
            'unknown_cost_attempts': sum(r.get('cost_usd') is None for r in rows),
            'cost_sources': dict(Counter(r.get('cost_source') or 'unavailable' for r in rows))}


def batch_summary(store, bid):
    """Per-member and per-task results. Pass rates compare only verified, equal tasks."""
    batch = store.batch(bid)
    if not batch:
        return None
    members, task_order = [], []
    for member in batch['members']:
        run = store.run(member['run_id'])
        manifest = store.manifest(member['run_id'])
        trials = store.trials(run_id=member['run_id'])
        schedule = [e['id'] for e in (manifest or {}).get('tasks', [])] * int((run or {}).get('config', {}).get('repeats', 1))
        for tid in schedule:
            if tid not in task_order:
                task_order.append(tid)
        by_slot = {}
        for t in trials:
            by_slot.setdefault(t.get('slot'), []).append(t)
        cells = {}
        open_trials = [t for t in trials if t['status'] not in TERMINAL]
        for tid in dict.fromkeys(schedule):
            slots = [s for s, x in enumerate(schedule) if x == tid]
            attempts = [t for s in slots for t in by_slot.get(s, [])]
            terminal = [t for t in attempts if t['status'] in TERMINAL]
            unfinished = [t for t in attempts if t['status'] not in TERMINAL]
            identities = [_identity(t, run, manifest) for t in terminal]
            verified = [t for t, i in zip(terminal, identities) if i is not None]
            states = Counter(_slot_state(by_slot.get(s, [])) for s in slots)
            cells[tid] = {'slots': len(slots), 'slot_states': dict(states),
                          'attempts': len(terminal), 'passes': sum(t['status'] == 'PASS' for t in terminal),
                          'outcomes': dict(Counter(outcome_kind(t) for t in terminal)),
                          'verified_attempts': len(verified),
                          'verified_passes': sum(t['status'] == 'PASS' for t in verified),
                          'verified_cost_usd': _cost_view(verified, unfinished)['cost_usd'],
                          'verified_cost_sources': dict(Counter(t.get('cost_source') or 'unavailable' for t in verified)),
                          'unverified_attempts': len(terminal) - len(verified),
                          'contradicted_attempts': sum(_contradicts(t, i) for t, i in zip(terminal, identities)),
                          'unfinished_attempts': len(unfinished),
                          'identity': sorted({i for i in identities if i is not None}),
                          'attempt_ids': [t['id'] for t in attempts][:20],
                          **_cost_view(terminal, unfinished)}
        terminal = [t for t in trials if t['status'] in TERMINAL]
        states = Counter(_slot_state(by_slot.get(s, [])) for s in range(len(schedule)))
        config = (run or {}).get('config', {})
        members.append({'member': member['member'], 'label': member['label'], 'run_id': member['run_id'],
                        'run_status': (run or {}).get('status'), 'runner': config.get('runner'),
                        'provider': config.get('provider'), 'model': config.get('model'),
                        'config_hash': hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest(),
                        'scheduled_slots': len(schedule), 'slot_states': dict(states),
                        'attempts': len(terminal), 'passes': sum(t['status'] == 'PASS' for t in terminal),
                        'unfinished_attempts': len(open_trials), 'cells': cells, **_cost_view(terminal, open_trials)})
    groups = []
    for runner in sorted({m['runner'] for m in members if m['runner']}):
        group = [m for m in members if m['runner'] == runner]
        comparable, excluded = [], {}
        for tid in task_order:
            keys = [tuple(map(tuple, m['cells'].get(tid, {}).get('identity', []))) for m in group]
            cells = [m['cells'].get(tid) for m in group]
            # An attempt without a complete identity (stopped during setup) is excluded
            # and counted. An attempt whose complete identity contradicts its own saved
            # run fails parity for the whole task. Otherwise every member needs verified
            # attempts with one shared task, fixture, image and runner identity.
            ok = (all(c and c['verified_attempts'] and not c['contradicted_attempts'] for c in cells)
                  and all(len(k) == 1 for k in keys) and len(set(keys)) == 1)
            if ok:
                comparable.append(tid)
            else:
                excluded[tid] = ('a member has no terminal attempt' if not all(c and c['attempts'] for c in cells)
                                 else "an attempt contradicts its saved task, fixture, image or configuration"
                                 if any(c['contradicted_attempts'] for c in cells)
                                 else 'a member has no verified attempt' if not all(c['verified_attempts'] for c in cells)
                                 else 'saved identity differs between members')
        rows = []
        for m in group:
            cells = [m['cells'][t] for t in comparable]
            attempts = sum(c['verified_attempts'] for c in cells)
            passes = sum(c['verified_passes'] for c in cells)
            costs = [c['verified_cost_usd'] for c in cells]
            rows.append({'label': m['label'], 'attempts': attempts, 'passes': passes,
                         'pass_rate': passes / attempts if attempts else None,
                         'unverified_attempts_excluded': sum(m['cells'][t]['unverified_attempts'] for t in comparable),
                         'cost_usd': sum(costs) if costs and all(c is not None for c in costs) else None,
                         'cost_sources': dict(sum((Counter(c['verified_cost_sources']) for c in cells), Counter()))})
        costs_comparable = (len(rows) > 1 and all(r['cost_usd'] is not None for r in rows)
                            and not any(s.startswith('estimated') for r in rows for s in r['cost_sources'])
                            and len({json.dumps(sorted(r['cost_sources'])) for r in rows}) == 1)
        groups.append({'runner': runner, 'members': [m['label'] for m in group],
                       'comparable_tasks': comparable, 'excluded_tasks': excluded,
                       'results': rows, 'costs_comparable': costs_comparable})
    all_rows = [t for m in batch['members'] for t in store.trials(run_id=m['run_id'])]
    cost = _cost_view([t for t in all_rows if t['status'] in TERMINAL],
                      [t for t in all_rows if t['status'] not in TERMINAL])
    bound = spent_bound(store, bid)
    paid = any(m['runner'] == 'agent' for m in members)
    first = store.manifest(batch['members'][0]['run_id']) if batch['members'] else None
    return {'id': bid, 'status': batch['status'], 'created_at': batch['created_at'],
            'task_set': (first or {}).get('task_set'),
            'spend_cap_usd': batch['spec']['spend_cap_usd'] if paid else 0.0, 'paid': paid,
            'spend_bound_usd': bound, 'notes': batch['notes'], 'tasks': task_order,
            'members': members, 'comparison_groups': groups, **cost,
            'basis': 'Pass rates compare members only on tasks where every member has terminal attempts with the same verified task, fixture, image and runner identity. Attempts with an incomplete saved identity are excluded and counted; an attempt that contradicts its saved run excludes the whole task. Reference controls and model runs never pool.',
            'uncertainty': 'Observational attempts. Small samples do not establish a causal difference. Unknown costs stay unknown; the spend bound counts each unsettled request at its full local reserve.'}
