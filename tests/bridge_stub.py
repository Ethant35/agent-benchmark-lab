"""Offline stand-in for `cpb`. It never opens a socket. Author: Ethan.

It copies the Bridge 1.3.2 interface (src/schema.ts, src/cli.ts, src/store.ts at
6c26b4e): strict envelope checks, JSON shapes, exit codes and saved run records.
The model name selects the scenario, for example `stub/completed`.
"""
import json
import os
from pathlib import Path
import re
import signal
import sys
import time

FIELDS = {'version', 'taskId', 'correlationId', 'provider', 'backend', 'model', 'instructions', 'workspaceRoot',
          'allowedOperations', 'readablePaths', 'writablePaths', 'maxRuntimeMs', 'maxToolSteps', 'maxSpendUsd',
          'expectedOutput', 'resultFormat', 'networkPolicy'}


def finish(value, code=0):
    print(json.dumps(value, indent=2))
    raise SystemExit(code)


def fail(code):
    finish({'error': {'code': code, 'message': 'stub'}}, 1)


def relative(path):
    return (isinstance(path, str) and path and not path.startswith('/') and '\\' not in path
            and all(p and p not in ('.', '..', '.claude', '.codex') and not p.startswith('.git') for p in path.split('/')))


def valid(t):
    whole = lambda v, high: type(v) is int and 1 <= v <= high
    return (set(t) == FIELDS and t['version'] == 1 and re.fullmatch(r'[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}', t['taskId'])
            and 1 <= len(t['correlationId']) <= 256 and (t['provider'], t['backend']) == ('openrouter', 'api')
            and t['instructions'].strip() and os.path.isabs(t['workspaceRoot'])
            and set(t['allowedOperations']) <= {'read_file', 'write_file', 'list_files'}
            and len(set(t['allowedOperations'])) == len(t['allowedOperations'])
            and all(map(relative, t['readablePaths'] + t['writablePaths']))
            and (not t['writablePaths'] or 'write_file' in t['allowedOperations'])
            and whole(t['maxRuntimeMs'], 3_600_000) and whole(t['maxToolSteps'], 1000)
            and (t['maxSpendUsd'] is None or 0 <= t['maxSpendUsd'] <= 1000) and t['expectedOutput'].strip()
            and t['resultFormat'] in ('text', 'json') and t['networkPolicy'] == 'provider-only')


def check(*rows):
    total = lambda key: None if any(r[key] is None for r in rows) else sum(r[key] for r in rows)
    reported, actual = total('reportedUsd'), total('actualUsd')
    status = 'unknown' if None in (reported, actual) else 'matched' if reported == actual else 'differs'
    return {'source': 'openrouter-generation', 'reportedUsd': reported, 'actualUsd': actual, 'status': status,
            'generations': list(rows), 'checkedAt': '2026-12-21T00:00:00.000Z'}


def charge(reported, actual):
    return {'id': 'gen-1', 'reportedUsd': reported, 'actualUsd': actual, 'lookup': 'failed' if actual is None else 'ok'}


def main():
    command, home = sys.argv[1], Path(os.environ['CPB_HOME'])
    if command == 'inspect':
        saved = home / 'runs' / sys.argv[2] / 'run.json'
        if not saved.is_file():
            fail('NOT_FOUND')
        record = json.loads(saved.read_text())
        if record['state'] in ('QUEUED', 'RUNNING'):
            record.update(state='FAILED', error={'code': 'OWNER_LOST', 'message': 'stub'})
        finish(record)
    assert command == 'delegate' and '--json' in sys.argv
    option = lambda name: sys.argv[sys.argv.index(name) + 1]
    task = json.loads(Path(option('--task-file')).read_text())
    if not valid(task) or task['model'] == 'stub/refused':
        fail('INVALID_TASK')
    if (task['provider'], task['model']) != (option('--provider'), option('--model')):
        fail('ENVELOPE_MISMATCH')
    folder = home / 'runs' / task['taskId']
    if folder.exists():
        fail('DUPLICATE_TASK')
    folder.mkdir(parents=True)
    with (home / 'sent.log').open('a') as log:
        log.write(json.dumps({'taskId': task['taskId'], 'env': sorted(os.environ)}) + '\n')
    run = {'id': task['taskId'], 'correlationId': task['correlationId'], 'state': 'RUNNING', 'task': task, 'pid': os.getpid()}

    def save(**changes):
        run.update(changes)
        (folder / 'run.json').write_text(json.dumps(run))

    def end(state, code=None, exit_code=1, **changes):
        save(state=state, **({'error': {'code': code, 'message': 'stub'}} if code else {}), **changes)
        finish(run, exit_code)
    save()
    scenario = task['model'].removeprefix('stub/')
    result = lambda cost: {'output': 'done', 'usage': {'inputTokens': 10, 'outputTokens': 5, 'costUsd': cost}, 'sources': []}
    if scenario in ('completed', 'differs', 'lookup-failed', 'awaiting-review'):
        for path in task['writablePaths']:
            (Path(task['workspaceRoot']) / path).write_text('changed\n')
        actual = {'completed': .002, 'differs': .003, 'lookup-failed': None, 'awaiting-review': .002}[scenario]
        state = 'AWAITING_REVIEW' if scenario == 'awaiting-review' else 'COMPLETED'
        end(state, exit_code=0, result=result(.002), changedPaths=task['writablePaths'], costCheck=check(charge(.002, actual)))
    if scenario == 'missing-credentials':
        end('BLOCKED', 'MISSING_CREDENTIALS')
    if scenario == 'network-error':
        end('FAILED', 'NETWORK_ERROR', costCheck=check(charge(.001, .001), {'id': None, 'reportedUsd': None, 'actualUsd': None, 'lookup': 'no-id'}))
    if scenario == 'no-cost-record':
        end('FAILED', 'NETWORK_ERROR')
    if scenario == 'timed-out':
        end('TIMED_OUT', 'TIMEOUT', costCheck=check(charge(None, None)))
    if scenario == 'bad-numbers':
        end('COMPLETED', exit_code=0, result=result(-1), costCheck=check() | {'reportedUsd': 'free', 'actualUsd': True})
    if scenario == 'wrong-record':
        finish(run | {'id': 'other', 'state': 'COMPLETED', 'costCheck': check(charge(0, 0))})
    if scenario == 'finalize-failed':
        fail('STORE_FINALIZE_FAILED')
    if scenario == 'garbage-after-save':
        save(state='COMPLETED', result=result(.002), costCheck=check(charge(.002, .002)))
        print('{"state": "COMPL')
        raise SystemExit(1)
    if scenario == 'killed':
        os.kill(os.getpid(), signal.SIGKILL)
    if scenario == 'hangs':
        signal.signal(signal.SIGTERM, lambda *_: end('CANCELLED', 'CANCELLED'))
        time.sleep(60)
    if scenario == 'ignores-sigterm':
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        time.sleep(60)
    raise AssertionError('Unknown scenario ' + scenario)


main()
