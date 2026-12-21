"""CLI acceptance: free reference batch, then offline reports from the saved store.

Author: Ethan. Real containers, no provider requests. The report runs with no
container runtime on PATH, which shows that it needs only the saved records.
"""
import argparse
import csv
import json
import os
from pathlib import Path
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cli', required=True, type=Path)
    parser.add_argument('--runtime', default='podman', choices=('podman', 'docker'))
    args = parser.parse_args()
    env = {k: v for k, v in os.environ.items() if not k.endswith('_API_KEY')}

    def cli(*arguments, code=0, env=env):
        result = subprocess.run([str(args.cli.absolute()), *map(str, arguments)], text=True, env=env, timeout=600,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        assert result.returncode == code, (arguments, result.returncode, result.stdout)
        return result.stdout

    with tempfile.TemporaryDirectory(prefix='abl-batch-e2e-') as directory:
        base = Path(directory)
        root, spec = base / 'data', base / 'batch.yaml'
        spec.write_text(json.dumps({
            'spend_cap_usd': .01, 'tasks': ['bugfix-rounding', 'feature-slugify'], 'runtime': args.runtime,
            'members': [{'label': 'solution', 'config': {'runner': 'reference'}},
                        {'label': 'wrong', 'config': {'runner': 'reference', 'reference_mode': 'fail'}}]}))
        cli('batch', 'start', spec, '--root', root)
        batch = json.loads(cli('batch', 'list', '--root', root))[0]
        assert batch['status'] == 'COMPLETED', batch
        print('PASS: free reference batch completed', flush=True)
        offline = env | {'PATH': '/usr/bin:/bin'}
        for name in ('report.md', 'report.csv', 'report.html'):
            out = cli('batch', 'report', batch['id'], base / name, '--root', root, '--require-parity', env=offline)
            assert 'every task passed' in out, out
        rows = list(csv.DictReader((base / 'report.csv').open(newline='')))
        assert [(r['member'], r['passes'], r['comparison'], float(r['cost_usd'])) for r in rows] == [
            ('solution', '1', 'compared', 0.0)] * 2 + [('wrong', '0', 'compared', 0.0)] * 2, rows
        for field in ('task_artifact_id', 'fixture_hash', 'image_id'):
            assert len({(r['task_id'], r[field]) for r in rows}) == 2 and 'unverified' not in {r[field] for r in rows}, field
        assert '100.0%' in (base / 'report.md').read_text() and '100.0%' in (base / 'report.html').read_text()
        cli('batch', 'report', batch['id'], base / 'report.md', '--root', root, code=2)
        print('PASS: Markdown, CSV and HTML reports agree with verified identities; overwrite refused', flush=True)


if __name__ == '__main__':
    main()
