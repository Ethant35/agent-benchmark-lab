"""Batch report renderers and CLI. No containers, no provider. Author: Ethan."""
import csv
from html.parser import HTMLParser
import io
import re
import socket
import stat
import uuid

import pytest
from typer.testing import CliRunner

from abl.batch import batch_summary, run_batch
from abl.batch_report import CSV_FIELDS, money, parity_problems, render
from abl.cli import app
from abl.store import Store
from test_batch import AGENT, fake, spec  # noqa: F401 (fixture)

runner = CliRunner()
REFERENCES = [{'label': 'ok', 'config': {'runner': 'reference'}},
              {'label': 'fail', 'config': {'runner': 'reference', 'reference_mode': 'fail'}}]


def rows(text):
    return list(csv.DictReader(io.StringIO(text)))


def edit(store, bid, member, task, **changes):
    rid = store.batch(bid)['members'][member]['run_id']
    trial = next(t for t in store.trials(run_id=rid) if t['task_id'] == task)
    store.save(trial | changes)


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.tags, self.attributes, self.text, self.stack = [], [], [], []
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attributes += attrs
        if tag not in ('meta',):
            self.stack.append(tag)

    def handle_endtag(self, tag):
        assert self.stack.pop() == tag

    def handle_data(self, data):
        self.text.append(data)


def test_formats_agree_on_a_full_comparison(tmp_path, fake):
    calls, plans = fake
    plans[('x/b', 1)] = {'status': 'FAIL'}
    s = batch_summary(Store(tmp_path), run_batch(tmp_path, spec()))
    assert parity_problems(s) == []
    table = rows(render(s, 'csv'))
    assert tuple(table[0]) == CSV_FIELDS and len(table) == 4
    assert {r['comparison'] for r in table} == {'compared'}
    assert [r['passes'] for r in table] == ['1', '1', '1', '0']
    assert all(float(r['cost_usd']) == .001 and r['cost_status'] == 'known' for r in table)
    markdown, page = render(s, 'markdown'), Page(render(s, 'html'))
    assert '| a | 2 | 2 | 100.0% | 0 | $0.002000 |' in markdown
    assert '| b | 1 | 2 | 50.0% | 0 | $0.002000 |' in markdown
    assert {'100.0%', '50.0%', 'Costs are comparable.'} <= set(page.text)
    # Each identity value in the report is the saved value, in full.
    identity = s['members'][0]['cells']['bugfix-rounding']['identity'][0]
    for value in identity[2:5]:
        assert value in page.text and value in [v for r in table for v in r.values()]


def test_output_is_deterministic(tmp_path, fake):
    bid = run_batch(tmp_path, spec())
    for kind in ('markdown', 'csv', 'html'):
        assert render(batch_summary(Store(tmp_path), bid), kind) == render(batch_summary(Store(tmp_path), bid), kind)


@pytest.mark.parametrize('field,value', [
    ('task_version', '99'), ('task_artifact_id', 'f' * 64), ('image_id', 'image-2'), ('config_hash', 'f' * 64),
    ('fixture_hash', 'f' * 64), ('fixture_hash', None), ('image_id', None)])
def test_each_identity_mismatch_removes_the_task_from_comparison(tmp_path, fake, field, value):
    store, bid = Store(tmp_path), run_batch(tmp_path, spec())
    edit(store, bid, 1, 'bugfix-rounding', **{field: value})
    s = batch_summary(store, bid)
    assert s['comparison_groups'][0]['comparable_tasks'] == ['feature-slugify']
    assert any('bugfix-rounding' in p for p in parity_problems(s))
    table = rows(render(s, 'csv'))
    assert {(r['task_id'], r['comparison']) for r in table} == {('bugfix-rounding', 'excluded'), ('feature-slugify', 'compared')}
    assert all(r['exclusion_reason'] for r in table if r['comparison'] == 'excluded')
    assert '| a | 1 | 1 | 100.0% |' in render(s, 'markdown')
    assert 'Excluded tasks: Model members' in render(s, 'html')


def test_no_comparable_task_gives_no_pass_rate(tmp_path, fake):
    store, bid = Store(tmp_path), run_batch(tmp_path, spec(tasks=('bugfix-rounding',)))
    edit(store, bid, 0, 'bugfix-rounding', image_id='image-2')
    text = render(batch_summary(store, bid), 'markdown')
    assert 'No pass rate is reported' in text and '100.0%' not in text
    assert '| a | 0 | 0 | n/a | 0 | no attempts |' in text


def test_unknown_cost_is_never_zero_or_blank(tmp_path, fake):
    calls, plans = fake
    plans[('x/a', 0)] = {'cost': None, 'reserve': .01}
    s = batch_summary(Store(tmp_path), run_batch(tmp_path, spec()))
    first = rows(render(s, 'csv'))[0]
    assert (first['member'], first['cost_status'], first['cost_usd'], first['unknown_cost_attempts']) == ('a', 'unknown', 'unknown', '1')
    markdown = render(s, 'markdown')
    assert re.search(r'\| Total cost \| unknown \(known subtotal \$0\.003000\) \|', markdown)
    assert '| a | 2 | 2 | 100.0% | 0 | unknown |' in markdown and 'Costs are not comparable' in markdown


def test_unknown_cost_without_subtotal_is_only_unknown(tmp_path, fake):
    store, bid = Store(tmp_path), run_batch(tmp_path, spec())
    for member in (0, 1):
        for task in ('bugfix-rounding', 'feature-slugify'):
            edit(store, bid, member, task, cost_usd=None, known_cost_subtotal_usd=None)
    s = batch_summary(store, bid)
    assert all(r['cost_usd'] == r['known_cost_subtotal_usd'] == 'unknown' for r in rows(render(s, 'csv')))
    text = render(s, 'markdown')
    assert '| Total cost | unknown |' in text and '$0.000000' not in text


def test_unfinished_paid_attempt_makes_cost_unknown(tmp_path, fake):
    store, bid = Store(tmp_path), run_batch(tmp_path, spec())
    rid = store.batch(bid)['members'][0]['run_id']
    store.save(store.trials(run_id=rid)[0] | {'id': uuid.uuid4().hex, 'status': 'RUNNING', 'cost_usd': None})
    store.batch_state(bid, 'RUNNING')
    s = batch_summary(store, bid)
    assert s['cost_usd'] is None and s['members'][0]['cost_usd'] is None and s['members'][1]['cost_usd'] is not None
    assert s['comparison_groups'][0]['results'][0]['cost_usd'] is None
    assert not s['comparison_groups'][0]['costs_comparable']
    assert 'not final' in parity_problems(s)[0] and 'not final' in render(s, 'html')


def test_not_started_is_not_a_zero_cost(tmp_path, fake):
    calls, plans = fake
    for slot in range(2):
        plans[('x/a', slot)] = {'cost': .0225}
    s = batch_summary(Store(tmp_path), run_batch(tmp_path, spec()))
    last = rows(render(s, 'csv'))[-1]
    assert (last['member'], last['attempts'], last['not_started_slots'], last['cost_usd']) == ('b', '0', '1', 'no_attempts')
    assert 'b stopped' in render(s, 'markdown')


def test_estimated_cost_is_marked_and_not_compared(tmp_path, fake):
    store, bid = Store(tmp_path), run_batch(tmp_path, spec())
    for member in (0, 1):
        for task in ('bugfix-rounding', 'feature-slugify'):
            edit(store, bid, member, task, cost_source='estimated request reserves; byte upper bound and configured prices')
    s = batch_summary(store, bid)
    assert not s['comparison_groups'][0]['costs_comparable']
    assert {r['cost_status'] for r in rows(render(s, 'csv'))} == {'estimated'}
    assert 'not reported by the provider' in render(s, 'markdown')


def test_tiny_known_cost_does_not_round_to_zero():
    assert (money(None), money(0), money(1e-9), money(.5)) == ('unknown', '$0.000000', '<$0.000001', '$0.500000')


def test_reference_cost_is_a_known_zero_and_runner_types_do_not_pool(tmp_path, fake):
    s = batch_summary(Store(tmp_path), run_batch(tmp_path, spec(members=[REFERENCES[0], {'label': 'a', 'config': AGENT | {'model': 'x/a'}}])))
    table = rows(render(s, 'csv'))
    assert {r['comparison'] for r in table} == {'no_peer'}
    assert {float(r['cost_usd']) for r in table if r['runner'] == 'reference'} == {0}
    assert parity_problems(s) == ['no two members share a runner type; nothing is compared']
    assert 'They are not model scores' in render(s, 'markdown')


def test_saved_text_cannot_inject_markup_or_formulas(tmp_path, fake):
    hostile = '=HYPERLINK("http://x")|<script>alert(1)</script>`[a](b)'
    s = batch_summary(Store(tmp_path), run_batch(tmp_path, spec(members=[
        {'label': 'a', 'config': AGENT | {'model': 'x/a'}}, {'label': 'b', 'config': AGENT | {'model': hostile}}])))
    page = Page(render(s, 'html'))
    assert 'script' not in page.tags and hostile in page.text
    assert {r['model'] for r in rows(render(s, 'csv'))} == {'x/a', "'" + hostile}
    line = next(l for l in render(s, 'markdown').splitlines() if l.startswith('| b | agent'))
    assert len(re.findall(r'(?<!\\)\|', line)) == 10 and '\\<script\\>' in line


def test_html_is_self_contained_and_well_formed(tmp_path, fake):
    text = render(batch_summary(Store(tmp_path), run_batch(tmp_path, spec())), 'html')
    page = Page(text)
    assert page.stack == [] and text.startswith('<!DOCTYPE html>')
    assert not {'script', 'link', 'img', 'iframe'} & set(page.tags)
    assert not {'src', 'href', 'srcset'} & {k for k, v in page.attributes}
    assert 'url(' not in text and '@import' not in text and "default-src 'none'" in text


@pytest.mark.parametrize('name,marker', [('r.md', '# Batch comparison report'), ('r.csv', 'batch_id,'), ('r.html', '<!DOCTYPE html>')])
def test_cli_writes_each_format_offline(tmp_path, fake, monkeypatch, name, marker):
    root, output = tmp_path / 'data', tmp_path / name
    bid = run_batch(root, spec())
    before = Store(root).trials()

    def refuse(*args, **kwargs):
        raise AssertionError('the report must not use the network')
    monkeypatch.setattr(socket.socket, 'connect', refuse)
    monkeypatch.setattr(socket, 'create_connection', refuse)
    result = runner.invoke(app, ['batch', 'report', bid, str(output), '--root', str(root), '--require-parity'])
    assert result.exit_code == 0, result.output
    assert output.read_text().startswith(marker) and 'every task passed' in result.output
    assert stat.S_IMODE(output.stat().st_mode) == 0o600
    assert Store(root).trials() == before


def test_cli_refuses_overwrite_symlink_and_bad_input(tmp_path, fake):
    root, output = tmp_path / 'data', tmp_path / 'r.md'
    bid = run_batch(root, spec())
    call = lambda *args: runner.invoke(app, ['batch', 'report', *map(str, args)])
    output.write_text('keep')
    refused = call(bid, output, '--root', root)
    assert refused.exit_code == 2 and '--force' in refused.output and output.read_text() == 'keep'
    assert call(bid, output, '--root', root, '--force').exit_code == 0 and output.read_text() != 'keep'
    link, target = tmp_path / 'l.md', tmp_path / 'target'
    target.write_text('keep')
    link.symlink_to(target)
    assert call(bid, link, '--root', root, '--force').exit_code == 2 and target.read_text() == 'keep'
    assert call(bid, tmp_path / 'r.txt', '--root', root).exit_code == 2
    assert call(bid, tmp_path / 'r.txt', '--root', root, '--format', 'csv').exit_code == 0
    assert call(bid, tmp_path / 'x.md', '--root', root, '--format', 'pdf').exit_code == 2
    assert call(uuid.uuid4().hex, tmp_path / 'x.md', '--root', root).exit_code == 2
    assert call('../bad', tmp_path / 'x.md', '--root', root).exit_code == 2
    missing = tmp_path / 'absent'
    assert call(bid, tmp_path / 'x.md', '--root', missing).exit_code == 2 and not missing.exists()
    assert not (tmp_path / 'x.md').exists()


def test_cli_require_parity_writes_report_then_exits_3(tmp_path, fake):
    root, output = tmp_path / 'data', tmp_path / 'r.md'
    store, bid = Store(root), run_batch(root, spec())
    edit(store, bid, 1, 'bugfix-rounding', image_id='image-2')
    args = ['batch', 'report', bid, str(output), '--root', str(root)]
    relaxed = runner.invoke(app, args)
    assert relaxed.exit_code == 0 and 'contradicts' in relaxed.output
    strict = runner.invoke(app, args + ['--force', '--require-parity'])
    assert strict.exit_code == 3 and output.is_file()
