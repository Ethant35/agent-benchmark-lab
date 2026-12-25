"""Versioned task sets: frozen membership, calibration coverage and no cross-set pooling.
Author: Ethan. Controlled records only; these are not model results."""
from collections import Counter
import json
from pathlib import Path
import uuid

import pytest

from abl.engine import manifest_hash
from abl.models import (DEFAULT_TASK_SET, Config, load_task_sets, load_tasks, select_task_set,
                        tasks_for_manifest, tree_hash)
from abl.store import Store

ROOT = Path(__file__).resolve().parents[1]
CALIBRATION = json.loads((ROOT / 'tests/calibration_v3.json').read_text())
CALIBRATION_4 = json.loads((ROOT / 'tests/calibration_v4.json').read_text())
# Recorded from the unchanged main branch before abl-core-4 was added.
CORE_3_SHA256 = 'fb0242c2e927a785b88a3334fd0aff6b54fa4fc6f74b5998f111d02e90721fbb'


def test_core_2_is_the_frozen_v130_corpus_byte_for_byte():
    identity, tasks = select_task_set('abl-core-2')
    recorded = json.loads((ROOT / 'evidence/grader-v2-20261028/installed-reference-results.json').read_text())
    hashes = {t['task_id']: t['task_artifact_id'] for t in recorded['trials']}
    assert identity['tasks'] == 12 and set(tasks) == set(hashes)
    assert {tid: tree_hash(folder) for tid, (task, folder) in tasks.items()} == hashes


def test_core_3_is_core_2_plus_28_balanced_new_tasks():
    sets = load_task_sets()
    identity, tasks = select_task_set('abl-core-3')
    assert identity['sha256'] == CORE_3_SHA256 and identity['tasks'] == 40 == len(tasks)
    assert set(sets['abl-core-2'].tasks) < set(tasks)
    counts = Counter(task.category for task, folder in tasks.values())
    assert len(counts) == 6 and min(counts.values()) >= 6


def test_core_4_replaces_only_the_corrected_tasks():
    sets = load_task_sets()
    assert DEFAULT_TASK_SET == 'abl-core-4' and set(sets) == {'abl-core-2', 'abl-core-3', 'abl-core-4'}
    identity, tasks = select_task_set()
    assert identity['id'] == 'abl-core-4' and identity['tasks'] == 40 == len(tasks)
    corrected = {t for t in tasks if t.endswith('-v3')}
    assert [t.removesuffix('-v3') for t in tasks] == sets['abl-core-3'].tasks
    assert len(corrected) == 15 and set(CALIBRATION_4) == corrected
    assert set(load_tasks()) == set(tasks) | set(sets['abl-core-3'].tasks)
    assert len({(tasks[t][1] / 'verifier/support.py').read_bytes() for t in corrected}) == 1
    for tid in corrected:
        task, folder = tasks[tid]
        old, old_folder = load_tasks()[tid.removesuffix('-v3')]
        assert (task.version, old.version, task.category) == ('3.0', '2.0', old.category)
        assert tree_hash(folder / 'fixture') == tree_hash(old_folder / 'fixture')
        assert any(m['expected'] == 'FAIL' for m in CALIBRATION_4[tid]), tid


def test_every_new_task_is_complete_and_calibrated():
    _, old = select_task_set('abl-core-2')
    _, tasks = select_task_set('abl-core-3')
    new = sorted(set(tasks) - set(old))
    assert len(new) == 28 and set(CALIBRATION) == set(new)
    support = {(tasks[t][1] / 'verifier/support.py').read_bytes() for t in new}
    assert len(support) == 1, 'new tasks share one verifier helper file'
    for tid in new:
        task, folder = tasks[tid]
        assert task.version == '2.0' and task.verifier == ['python', '/verifier/check.py']
        assert 'JSON object keys must be unique' in task.description
        actions = json.loads((folder / 'reference.json').read_text())
        assert actions and all(a['tool'] in task.allowed_tools for a in actions)
        assert any(m['expected'] == 'FAIL' for m in CALIBRATION[tid]), tid
        # Verifier files never enter the agent's fixture.
        assert not (folder / 'fixture/check.py').exists()


def test_task_set_identity_changes_with_task_bytes(tmp_path):
    import shutil
    corpus = tmp_path / 'corpus'
    shutil.copytree(ROOT / 'corpus', corpus)
    before, _ = select_task_set('abl-core-2', corpus)
    (corpus / 'bugfix-rounding/fixture/cases.txt').write_text('changed\n')
    after, _ = select_task_set('abl-core-2', corpus)
    assert before['sha256'] != after['sha256'] and before['version'] == after['version']


def test_unknown_set_and_legacy_manifest_resolution():
    with pytest.raises(ValueError, match='Unknown task set'):
        select_task_set('nope')
    identity, tasks = tasks_for_manifest(None)
    assert identity is None and tasks == load_tasks()
    identity, tasks = tasks_for_manifest({'id': 'abl-core-2'})
    assert identity['id'] == 'abl-core-2' and len(tasks) == 12


def seed(store, task_set, streaming):
    config = Config(runner='agent', provider='openrouter', model='m', supports_tools=True, streaming=streaming)
    rid = uuid.uuid4().hex
    manifest = {'schema_version': 1, 'image_id': 'img', 'tasks': [{'id': 'bugfix-rounding', 'version': '2.0', 'sha256': 'a' * 64}]}
    if task_set is not None:
        manifest['task_set'] = task_set
    store.create_run(rid, config.model_dump(), manifest)
    store.state(rid, 'COMPLETED')
    row = dict(id=uuid.uuid4().hex, run_id=rid, slot=0, task_id='bugfix-rounding', task_version='2.0', category='bug_fix',
               runner='agent', provider='openrouter', model='m', config_hash=config.fingerprint(),
               corpus_hash=manifest_hash(manifest), task_artifact_id='a' * 64, fixture_hash='c' * 64, image_id='img',
               status='PASS', failure_category=None, cost_usd=.01, cost_source='provider.usage.cost', wall_seconds=1, tool_calls=1)
    store.save(row)
    return row


@pytest.mark.parametrize('left,right,matched', [
    (None, None, 1),
    ({'id': 'abl-core-3', 'version': '3', 'tasks': 40, 'sha256': 'x' * 64}, {'id': 'abl-core-3', 'version': '3', 'tasks': 40, 'sha256': 'x' * 64}, 1),
    (None, {'id': 'abl-core-3', 'version': '3', 'tasks': 40, 'sha256': 'x' * 64}, 0),
    ({'id': 'abl-core-2', 'version': '2', 'tasks': 12, 'sha256': 'y' * 64}, {'id': 'abl-core-3', 'version': '3', 'tasks': 40, 'sha256': 'x' * 64}, 0),
])
def test_same_task_bytes_only_compare_within_one_task_set(tmp_path, left, right, matched):
    store = Store(tmp_path)
    a, b = seed(store, left, True), seed(store, right, False)
    result = store.compare(a['config_hash'], b['config_hash'])
    assert result['matched_tasks'] == matched
    if not matched:
        assert result['excluded']['left'] == {'no_equivalent_task': 1}
