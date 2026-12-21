"""Read-only host diagnostics for `abl check`, `abl doctor` and run previews.

Author: Ethan. Detection only: nothing here writes, deletes, pulls, or changes a
Docker configuration, a Docker context, a machine or a task bundle.
"""
import base64
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess

from .models import corpus_root

# iCloud, Finder and similar tools name a copy of check.py "check 2.py".
COPY_NAME = re.compile(r'.+ \d+(\..*)?')
HELPER_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}')
SHOWN = 8


# Task bundles

def _hashed(relative):
    """Same exclusions as models.tree_hash: these files never reach a task identity."""
    return '__pycache__' not in relative.parts and relative.suffix != '.pyc'


def _is_copy(relative):
    """True for a numbered copy, even when its original was later renamed or removed."""
    return any(COPY_NAME.fullmatch(part) for part in relative.parts)


def _git(root, *args):
    # No optional locks: a status check must not rewrite the repository index.
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')} | {'GIT_OPTIONAL_LOCKS': '0'}
    try:
        result = subprocess.run(['git', '-c', 'core.fsmonitor=false', '-C', str(root), *args],
                                capture_output=True, timeout=30, env=env)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return os.fsdecode(result.stdout) if result.returncode == 0 else None


def _from_git(root):
    """{relative path: problem} against the committed corpus, or None when git does not track it."""
    tracked, prefix = _git(root, 'ls-files', '-z', '--', '.'), _git(root, 'rev-parse', '--show-prefix')
    if not tracked or prefix is None:
        return None
    # Ignored files count too: git hides them, but the task identity includes them.
    status = _git(root, 'status', '--porcelain=v1', '-z', '--no-renames', '--untracked-files=all', '--ignored=matching', '--', '.')
    if status is None:
        return None
    found, prefix = {}, prefix.rstrip('\n')
    for entry in filter(None, status.split('\0')):
        code, path = entry[:2], entry[3:].removeprefix(prefix)
        found[Path(path)] = 'untracked' if code in ('??', '!!') else 'deleted' if 'D' in code else 'modified'
    return found


def _from_package(root):
    """{relative path: problem} against the installed wheel's hash list, or None."""
    try:
        files = importlib.metadata.distribution('agent-benchmark-lab').files or []
    except importlib.metadata.PackageNotFoundError:
        return None
    root, expected = Path(root).resolve(), {}
    for file in files:
        path = Path(file.locate()).resolve()
        if path.is_relative_to(root) and file.hash and file.hash.mode == 'sha256':
            expected[path.relative_to(root)] = file.hash.value
    if not expected:
        return None
    present = {p.relative_to(root) for p in root.rglob('*') if p.is_file() or p.is_symlink()}
    found = {p: 'untracked' for p in present - set(expected)} | {p: 'deleted' for p in set(expected) - present}
    for relative in present & set(expected):
        digest = base64.urlsafe_b64encode(hashlib.sha256((root/relative).read_bytes()).digest()).rstrip(b'=').decode()
        if digest != expected[relative]:
            found[relative] = 'modified'
    return found


def _from_names(root):
    """Without a reference, only numbered copies, Finder files and links can be recognized."""
    found = {}
    for path in Path(root).rglob('*'):
        relative = path.relative_to(root)
        if path.is_symlink() or path.name == '.DS_Store' or path.name.startswith('._') or (path.is_file() and _is_copy(relative)):
            found[relative] = 'unexpected'
    return found


def bundle_problems(root=None):
    """Files that change a task identity but are not part of the released task bytes."""
    root = Path(root or corpus_root())
    for basis, read in (('git', _from_git), ('installed package', _from_package), ('file names only', _from_names)):
        found = read(root)
        if found is not None:
            break
    problems = [{'path': p.as_posix(), 'task': p.parts[0],
                 'problem': 'numbered copy' if kind in ('untracked', 'unexpected') and _is_copy(p) else kind}
                for p, kind in sorted(found.items())
                # Loose files next to the bundles, such as README.md, reach no task identity.
                if _hashed(p) and (len(p.parts) > 1 or _is_copy(p))]
    return {'basis': basis, 'corpus': str(root), 'problems': problems}


def bundle_lines(report, tasks=None):
    """Readable warning, limited to the chosen tasks when they are given."""
    problems = [p for p in report['problems'] if tasks is None or p['task'] in tasks]
    if not problems:
        return []
    lines = [f'Task bundles are not clean: {len(problems)} file(s) differ from the expected task files (checked with {report["basis"]}).']
    lines += [f'  {p["problem"]}: {p["path"]!r}' for p in problems[:SHOWN]]
    if len(problems) > SHOWN:
        lines.append(f'  and {len(problems) - SHOWN} more; abl doctor lists every file.')
    lines += ['These files change task identities, and verifier or fixture copies are sent into the container. '
              'Results will not compare with clean runs.',
              'Nothing was changed. Run from a clean checkout or an installed wheel, or review and move these files yourself. Corpus: '
              + report['corpus']]
    return lines


# Docker credential helpers

def docker_config_path():
    return Path(os.environ.get('DOCKER_CONFIG') or Path.home()/'.docker')/'config.json'


def _broken_link(program):
    return any((Path(folder)/program).is_symlink() and not (Path(folder)/program).exists()
               for folder in os.environ.get('PATH', '').split(os.pathsep) if folder)


def credential_helpers(path=None):
    """Helpers that the Docker config names but this Mac cannot run. Reads names, never secrets."""
    path = Path(path or docker_config_path())
    try:
        data = json.loads(path.read_text())
    except FileNotFoundError:
        return {'config': str(path), 'state': 'absent', 'stale': []}
    except (OSError, ValueError, RecursionError):
        return {'config': str(path), 'state': 'unreadable', 'stale': []}
    if not isinstance(data, dict):
        return {'config': str(path), 'state': 'unreadable', 'stale': []}
    uses = {}
    if isinstance(data.get('credsStore'), str) and data['credsStore']:
        uses.setdefault(data['credsStore'], []).append('credsStore')
    helpers = data.get('credHelpers')
    for helper in (helpers.values() if isinstance(helpers, dict) else ()):
        if isinstance(helper, str) and helper:
            uses.setdefault(helper, []).append('credHelpers')
    stale = []
    for helper, keys in sorted(uses.items()):
        # An odd value could be a misplaced secret, so it is not printed.
        valid = HELPER_NAME.fullmatch(helper) is not None
        program = 'docker-credential-'+(helper if valid else '[invalid name]')
        if not valid or not shutil.which(program):
            stale.append({'helper': program, 'settings': sorted(set(keys)),
                          'reason': 'invalid name' if not valid else 'broken link' if _broken_link(program) else 'not found on PATH'})
    return {'config': str(path), 'state': 'ok', 'stale': stale}


def credential_lines(report, image):
    if report['state'] == 'unreadable':
        return [f'Docker config cannot be read as JSON: {report["config"]}. Docker commands can fail. Nothing was changed.']
    lines = []
    for item in report['stale']:
        origin = ' It belongs to Docker Desktop, which may have been removed.' if item['helper'] == 'docker-credential-desktop' else ''
        lines.append(f'Stale Docker credential helper: {report["config"]} names {item["helper"]} ({", ".join(item["settings"])}), '
                     f'but the program is unavailable ({item["reason"]}).{origin}')
    if lines:
        lines += ['docker pull can fail because of this. Nothing was changed. A public image needs no credentials; pull it with an empty config:',
                  '  DOCKER_HOST="$(docker context inspect --format \'{{.Endpoints.docker.Host}}\')" '
                  'DOCKER_CONFIG="$(mktemp -d)" '+shlex.join(['docker', 'pull', image]),
                  'To fix it permanently, edit that setting yourself, or reinstall Docker Desktop.']
    return lines


# Podman machines

def machines_without_disk(folder=None):
    """Registered Podman machines whose disk image file is gone. They cannot start."""
    folder = Path(folder or Path(os.environ.get('XDG_CONFIG_HOME') or Path.home()/'.config')/'containers/podman/machine')
    missing = []
    for path in sorted(folder.glob('*/*.json')):
        try:
            data = json.loads(path.read_text())
            image = data['ImagePath']['Path']
            if isinstance(image, str) and os.path.isabs(image) and not os.path.exists(image):
                missing.append({'machine': str(data.get('Name') or path.stem), 'disk': image})
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
            continue  # Podman's private format can change; an unknown file proves nothing.
    return missing


def machine_lines(missing):
    return [f'Podman machine {m["machine"]!r} is registered, but its disk image is missing: {m["disk"]}. It cannot start. '
            'Nothing was changed. Create a machine with a new name, or restore the disk from a backup.' for m in missing]
