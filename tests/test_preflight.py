"""Read-only preflight diagnostics on temporary copies. Author: Ethan."""
import base64
import hashlib
import importlib.metadata
import json
from pathlib import Path
import shutil
import subprocess

import pytest
from typer.testing import CliRunner

import abl.guided as guided
import abl.preflight as preflight
from abl.cli import app
from abl.models import corpus_root, select_task_set
from abl.preflight import bundle_lines, bundle_problems, credential_helpers, credential_lines, machines_without_disk

runner = CliRunner()
TASK = 'navigation-config'
COPY = TASK + '/verifier/contract 2.py'


def snapshot(root):
    return {p.relative_to(root).as_posix(): (p.lstat().st_mtime_ns, p.read_bytes()) for p in sorted(Path(root).rglob('*')) if p.is_file()}


def git(repo, *args):
    subprocess.run(['git', '-C', str(repo), '-c', 'user.name=Ethan', '-c', 'user.email=test@example.invalid',
                    '-c', 'commit.gpgsign=false', *args], check=True, capture_output=True)


@pytest.fixture
def corpus(tmp_path):
    root = tmp_path/'repo'/'corpus'
    root.mkdir(parents=True)
    for name in (TASK, 'bugfix-rounding'):
        shutil.copytree(corpus_root()/name, root/name, ignore=shutil.ignore_patterns('__pycache__', '* [0-9]*', '.DS_Store'))
    shutil.copytree(corpus_root()/'tasksets', root/'tasksets')
    return root


@pytest.fixture
def tracked(corpus):
    (corpus.parent/'.gitignore').write_text('*.log\n__pycache__/\n')
    git(corpus.parent, 'init', '-q')
    git(corpus.parent, 'add', '-A')
    git(corpus.parent, 'commit', '-qm', 'x')
    return corpus


def problems(root):
    return {p['path']: p['problem'] for p in bundle_problems(root)['problems']}


# Task bundles

def test_committed_corpus_is_clean_and_python_caches_are_ignored(tracked):
    cache = tracked/TASK/'verifier/__pycache__'
    cache.mkdir()
    (cache/'check 2.pyc').write_bytes(b'x')
    assert bundle_problems(tracked) == {'basis': 'git', 'corpus': str(tracked), 'problems': []}
    assert bundle_lines(bundle_problems(tracked)) == []


def test_git_finds_copies_changes_deletions_and_ignored_files(tracked):
    (tracked/COPY).write_text('x')
    (tracked/TASK/'fixture/debug.log').write_text('x')
    (tracked/TASK/'fixture/new.txt').write_text('x')
    (tracked/TASK/'verifier/check.py').open('a').write('#')
    (tracked/'bugfix-rounding/reference.json').unlink()
    (tracked/'tasksets/abl-core-3 2.yaml').write_text('x')
    assert problems(tracked) == {
        COPY: 'numbered copy', TASK + '/fixture/debug.log': 'untracked', TASK + '/fixture/new.txt': 'untracked',
        TASK + '/verifier/check.py': 'modified', 'bugfix-rounding/reference.json': 'deleted',
        'tasksets/abl-core-3 2.yaml': 'numbered copy'}


def test_staged_change_is_still_not_clean(tracked):
    (tracked/TASK/'fixture/new.txt').write_text('x')
    git(tracked.parent, 'add', '-A')
    assert problems(tracked) == {TASK + '/fixture/new.txt': 'modified'}


def test_a_committed_numbered_name_is_not_reported(tracked):
    (tracked/TASK/'fixture/page 2.txt').write_text('x')
    git(tracked.parent, 'add', '-A')
    git(tracked.parent, 'commit', '-qm', 'y')
    assert problems(tracked) == {}


def test_detection_changes_nothing_on_disk(tracked):
    (tracked/COPY).write_text('x')
    before = snapshot(tracked.parent)
    bundle_problems(tracked)
    assert snapshot(tracked.parent) == before


def test_installed_package_is_checked_against_its_hash_list(corpus, monkeypatch):
    class Hash:
        mode = 'sha256'

        def __init__(self, path):
            self.value = base64.urlsafe_b64encode(hashlib.sha256(path.read_bytes()).digest()).rstrip(b'=').decode()

    class File:
        def __init__(self, path):
            self.path, self.hash = path, Hash(path)

        def locate(self):
            return self.path
    files = [File(p) for p in corpus.rglob('*') if p.is_file()]
    monkeypatch.setattr(importlib.metadata, 'distribution', lambda name: type('D', (), {'files': files}))
    assert bundle_problems(corpus) == {'basis': 'installed package', 'corpus': str(corpus), 'problems': []}
    (corpus/COPY).write_text('x')
    (corpus/TASK/'verifier/check.py').open('a').write('#')
    (corpus/'bugfix-rounding/reference.json').unlink()
    assert problems(corpus) == {COPY: 'numbered copy', TASK + '/verifier/check.py': 'modified', 'bugfix-rounding/reference.json': 'deleted'}


def test_plain_copy_without_git_still_finds_known_bad_names(corpus, monkeypatch):
    monkeypatch.setattr(preflight, '_from_package', lambda root: None)
    assert bundle_problems(corpus)['basis'] == 'file names only' and problems(corpus) == {}
    (corpus/COPY).write_text('x')
    (corpus/TASK/'.DS_Store').write_text('x')
    (corpus/TASK/'link').symlink_to('task.yaml')
    shutil.copytree(corpus/'bugfix-rounding', corpus/'bugfix-rounding 2')
    found = problems(corpus)
    assert found[COPY] == 'numbered copy' and found[TASK + '/.DS_Store'] == found[TASK + '/link'] == 'unexpected'
    assert found['bugfix-rounding 2/task.yaml'] == 'numbered copy'


def test_long_lists_are_shortened_and_limited_to_chosen_tasks(tracked):
    for n in range(2, 14):
        (tracked/TASK/f'fixture/a {n}.txt').write_text('x')
    lines = bundle_lines(bundle_problems(tracked))
    assert '12 file(s)' in lines[0] and any('4 more' in line for line in lines)
    assert bundle_lines(bundle_problems(tracked), ['bugfix-rounding']) == []


def test_a_numbered_copy_really_changes_the_task_identity(tracked):
    from abl.models import load_tasks, tree_hash
    before = tree_hash(load_tasks(tracked)[TASK][1])
    (tracked/COPY).write_text('x')
    assert tree_hash(load_tasks(tracked)[TASK][1]) != before


# Docker credential helpers

@pytest.fixture
def docker(tmp_path, monkeypatch):
    folder, programs = tmp_path/'docker', tmp_path/'bin'
    folder.mkdir(), programs.mkdir()
    monkeypatch.setenv('DOCKER_CONFIG', str(folder))
    monkeypatch.setenv('PATH', str(programs))

    def write(data):
        (folder/'config.json').write_text(data if isinstance(data, str) else json.dumps(data))
        return credential_helpers()
    return write, programs


def test_stale_desktop_helper_is_named_without_secrets(docker):
    write, _ = docker
    report = write({'credsStore': 'desktop', 'auths': {'https://index.docker.io/v1/': {'auth': 'secret-sentinel'}}})
    assert report['stale'] == [{'helper': 'docker-credential-desktop', 'settings': ['credsStore'], 'reason': 'not found on PATH'}]
    text = '\n'.join(credential_lines(report, 'image'))
    assert 'Docker Desktop' in text and 'DOCKER_CONFIG="$(mktemp -d)"' in text and 'secret-sentinel' not in json.dumps(report) + text


def test_dangling_link_from_a_removed_app_is_explained(docker):
    write, programs = docker
    (programs/'docker-credential-desktop').symlink_to('/Applications/Absent.app/docker-credential-desktop')
    assert write({'credsStore': 'desktop'})['stale'][0]['reason'] == 'broken link'


def test_working_helper_is_not_reported(docker):
    write, programs = docker
    program = programs/'docker-credential-osxkeychain'
    program.write_text('#!/bin/sh\n')
    program.chmod(0o755)
    assert write({'credsStore': 'osxkeychain', 'credHelpers': {'a.example': 'osxkeychain'}})['stale'] == []


def test_registry_helpers_and_odd_values_are_checked(docker):
    write, _ = docker
    report = write({'credsStore': 'desktop', 'credHelpers': {'private.example': 'desktop', 'b.example': '../secret-sentinel', 'c': 5}})
    assert [(s['helper'], s['settings'], s['reason']) for s in report['stale']] == [
        ('docker-credential-[invalid name]', ['credHelpers'], 'invalid name'),
        ('docker-credential-desktop', ['credHelpers', 'credsStore'], 'not found on PATH')]
    assert 'secret-sentinel' not in json.dumps(report) and 'private.example' not in json.dumps(report)


@pytest.mark.parametrize('data,state', [('{', 'unreadable'), ('[]', 'unreadable'), ('{}', 'ok'), ('{"credsStore": ""}', 'ok')])
def test_odd_config_files(docker, data, state):
    write, _ = docker
    report = write(data)
    assert (report['state'], report['stale']) == (state, [])
    assert bool(credential_lines(report, 'image')) == (state == 'unreadable')


def test_absent_config_is_quiet(docker):
    report = credential_helpers()
    assert report['state'] == 'absent' and credential_lines(report, 'image') == []


# Podman machines

def test_machine_without_its_disk_is_reported(tmp_path):
    folder = tmp_path/'machine/libkrun'
    folder.mkdir(parents=True)
    disk = tmp_path/'good.raw'
    disk.write_text('x')
    (folder/'good.json').write_text(json.dumps({'Name': 'good', 'ImagePath': {'Path': str(disk)}}))
    (folder/'gone.json').write_text(json.dumps({'Name': 'gone', 'ImagePath': {'Path': str(tmp_path/'gone.raw')}}))
    for name, text in (('a', '{'), ('b', '[]'), ('c', '{"ImagePath": null}'), ('d', '{"ImagePath": {"Path": 5}}')):
        (folder/(name + '.json')).write_text(text)
    assert machines_without_disk(tmp_path/'machine') == [{'machine': 'gone', 'disk': str(tmp_path/'gone.raw')}]
    assert machines_without_disk(tmp_path/'absent') == []


# Commands

@pytest.fixture
def ready(monkeypatch, tmp_path):
    """A ready engine and a clean host, so each test adds one problem."""
    monkeypatch.setattr(guided, 'setup_check', lambda *a, **k: True)
    monkeypatch.setenv('DOCKER_CONFIG', str(tmp_path/'no-docker'))
    monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path/'no-config'))
    report = {'basis': 'git', 'corpus': '/corpus', 'problems': []}
    monkeypatch.setattr(guided, 'bundle_problems', lambda: report)
    import abl.batch_cli as batch_cli
    monkeypatch.setattr(batch_cli, 'bundle_problems', lambda: report)
    return report


def test_check_fails_on_a_dirty_bundle_even_with_a_ready_engine(ready):
    clean = runner.invoke(app, ['check'])
    assert clean.exit_code == 0 and 'no unexpected files' in clean.output
    ready['problems'].append({'path': COPY, 'task': TASK, 'problem': 'numbered copy'})
    dirty = runner.invoke(app, ['check'])
    assert dirty.exit_code == 2 and 'contract 2.py' in dirty.output and 'Nothing was changed' in dirty.output


def test_check_reports_a_stale_helper_but_does_not_fail(ready, docker):
    docker[0]({'credsStore': 'desktop'})
    result = runner.invoke(app, ['check'])
    assert result.exit_code == 0 and 'Stale Docker credential helper' in result.output


@pytest.mark.parametrize('runtime', ['podman', 'docker'])
def test_bundle_result_is_shown_when_the_engine_is_down(ready, monkeypatch, runtime):
    monkeypatch.undo()
    from abl.isolation import BoundaryError

    def down(name):
        raise BoundaryError('No working Docker or Podman engine.')
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(guided, 'runtime_name', down)
        result = runner.invoke(app, ['check', '--runtime', runtime])
    assert result.exit_code == 2 and 'Task bundles' in result.output and 'engine is not ready' in result.output


def test_previews_warn_before_consent_only_for_chosen_tasks(ready, tmp_path):
    ready['problems'].append({'path': COPY, 'task': TASK, 'problem': 'numbered copy'})
    for tasks, warned in (([TASK], True), (['bugfix-rounding'], False)):
        config, spec = tmp_path/'c.yaml', tmp_path/'b.yaml'
        config.write_text(json.dumps({'tasks': tasks}))
        spec.write_text(json.dumps({'spend_cap_usd': .01, 'tasks': tasks, 'members': [{'label': 'r', 'config': {'runner': 'reference'}}]}))
        for args in (['start', '--config', str(config), '--plan'], ['batch', 'start', str(spec), '--plan']):
            result = runner.invoke(app, args)
            assert result.exit_code == 0 and ('not clean' in result.output) == warned, result.output


def test_doctor_includes_the_host_findings():
    data = json.loads(runner.invoke(app, ['doctor']).output)
    assert {'task_bundles', 'docker_credential_helpers', 'podman_machines_without_disk'} <= set(data)


def test_default_task_set_of_this_checkout_is_listed_by_basis():
    # The basis must be a real reference in a source checkout or an installed wheel.
    assert bundle_problems()['basis'] in ('git', 'installed package', 'file names only') and select_task_set()[0]['tasks'] == 40
