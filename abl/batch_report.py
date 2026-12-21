"""Offline batch comparison reports: Markdown, CSV and self-contained HTML.

Author: Ethan.

Every renderer reads the same `batch_summary` value, so the three formats cannot
disagree. No renderer decides parity: a task that failed the task, fixture, image
or runner check has no place in a comparison row, only in the excluded list with
its reason. An unknown cost prints as "unknown" and never as zero or blank.
Output depends only on saved records, so the same store gives the same bytes.
"""
import csv
import html
import io
import re

FORMATS = ('markdown', 'csv', 'html')
SUFFIXES = {'.md': 'markdown', '.markdown': 'markdown', '.csv': 'csv', '.html': 'html', '.htm': 'html'}
FINAL = ('COMPLETED', 'STOPPED', 'CANCELLED')
IDENTITY = ('task_id', 'task_version', 'task_artifact_id', 'fixture_hash', 'image_id', 'runner', 'task_set')
CSV_FIELDS = (
    'batch_id', 'batch_status', 'member', 'runner', 'provider', 'model', 'config_hash', 'run_id', 'task_id',
    'comparison', 'exclusion_reason', 'task_version', 'task_artifact_id', 'fixture_hash', 'image_id', 'task_set',
    'scheduled_slots', 'attempts', 'passes', 'verified_attempts', 'verified_passes', 'unverified_attempts',
    'contradicted_attempts', 'unfinished_attempts', 'not_started_slots', 'held_slots',
    'cost_status', 'cost_usd', 'known_cost_subtotal_usd', 'unknown_cost_attempts', 'cost_sources')


def money(value):
    if value is None:
        return 'unknown'
    return '<$0.000001' if 0 < value < .000001 else f'${value:.6f}'


def estimated(sources):
    """The provider reported no cost for a request, so the total is a local reserve."""
    return any(source.startswith('estimated') for source in sources)


def cost_status(row):
    """known, estimated, unknown or no_attempts. Only 'known' is a reported cost."""
    if not row['attempts'] and not row.get('unfinished_attempts'):
        return 'no_attempts'
    if row['cost_usd'] is None:
        return 'unknown'
    return 'estimated' if estimated(row['cost_sources']) else 'known'


def cost_text(row):
    status = cost_status(row)
    if status == 'no_attempts':
        return 'no attempts'
    if status == 'known':
        return money(row['cost_usd'])
    if status == 'estimated':
        return money(row['cost_usd']) + ' (estimate from request reserves; not reported by the provider)'
    subtotal = row.get('known_cost_subtotal_usd')
    return 'unknown' + (f' (known subtotal {money(subtotal)})' if subtotal is not None else '')


def rate(value):
    return 'n/a' if value is None else f'{value:.1%}'


def parity_problems(summary):
    """Reasons this batch is not a complete comparison. Empty means full parity."""
    problems = [] if summary['status'] in FINAL else [f'batch status is {summary["status"]}; results are not final']
    compared = [g for g in summary['comparison_groups'] if len(g['members']) > 1]
    if not compared:
        problems.append('no two members share a runner type; nothing is compared')
    for group in compared:
        problems += [f'{group["runner"]}: {task}: {reason}' for task, reason in group['excluded_tasks'].items()]
    return problems


def _comparison(summary):
    """(member label, task) -> (comparison state, reason)."""
    states = {}
    for group in summary['comparison_groups']:
        for label in group['members']:
            for task in summary['tasks']:
                if task in group['excluded_tasks']:
                    states[label, task] = ('excluded', group['excluded_tasks'][task])
                elif len(group['members']) == 1:
                    states[label, task] = ('no_peer', 'only member of its runner type')
                else:
                    states[label, task] = ('compared', '')
    return states


def _identity_cells(cell):
    """Verified identity values; more than one value is shown, never collapsed."""
    columns = {}
    for index, field in enumerate(IDENTITY):
        values = sorted({identity[index] for identity in cell['identity']})
        columns[field] = ' | '.join(values) if values else 'unverified'
    return columns


def _task_set(summary):
    value = summary['task_set']
    return f'{value["id"]} v{value["version"]} · {value["sha256"]}' if isinstance(value, dict) else 'legacy (not recorded)'


def _sections(summary):
    """Format-neutral (title, notes, headers, rows) blocks for Markdown and HTML."""
    states = _comparison(summary)
    facts = [['Batch', summary['id']], ['Status', summary['status']], ['Created', summary['created_at']],
             ['Task set', _task_set(summary)], ['Tasks', str(len(summary['tasks']))],
             ['Total cost', cost_text(summary | {
                 'attempts': sum(m['attempts'] for m in summary['members']),
                 'unfinished_attempts': sum(m['unfinished_attempts'] for m in summary['members'])})],
             ['Attempts with unknown cost', str(summary['unknown_cost_attempts'])]]
    if summary['paid']:
        facts += [['Spend bound (local reserve basis)', money(summary['spend_bound_usd'])],
                  ['Shared spending cap', money(summary['spend_cap_usd'])]]
    notes = summary.get('notes') or {}
    facts += [[f'{label} stopped', reason] for label, reason in (notes.get('stopped_members') or {}).items()]
    if notes.get('held_slots'):
        facts.append(['Held slots (may have been charged)', str(notes['held_slots'])])
    warning = [] if summary['status'] in FINAL else ['This batch is not finished. These results are not final.']
    yield 'Batch', warning, ['Field', 'Value'], facts

    for group in summary['comparison_groups']:
        single = len(group['members']) == 1
        title = 'Reference controls' if group['runner'] == 'reference' else 'Model members'
        lines = [f'{len(group["comparable_tasks"])} of {len(summary["tasks"])} tasks passed the task, fixture, image and runner parity checks.']
        if single:
            lines.append('One member only. There is no comparison in this group.')
        elif not group['comparable_tasks']:
            lines.append('No task passed the parity checks. No pass rate is reported.')
        lines.append('Costs are comparable.' if group['costs_comparable'] else
                     'Costs are not comparable: a cost is unknown or estimated, the sources differ, or there is no second member.')
        if group['runner'] == 'reference':
            lines.append('Reference controls check the harness. They are not model scores.')
        yield ('Comparison: ' + title, lines,
               ['Member', 'Passes', 'Verified attempts', 'Pass rate', 'Unverified attempts excluded', 'Cost of compared attempts', 'Cost sources'],
               [[r['label'], str(r['passes']), str(r['attempts']), rate(r['pass_rate']),
                 str(r['unverified_attempts_excluded']), cost_text(r),
                 ', '.join(sorted(r['cost_sources'])) or 'none'] for r in group['results']])
        if group['excluded_tasks']:
            yield ('Excluded tasks: ' + title, [], ['Task', 'Reason'],
                   [[task, reason] for task, reason in group['excluded_tasks'].items()])

    yield ('Members', ['All terminal attempts, including attempts that the comparison excludes.'],
           ['Member', 'Runner', 'Provider', 'Model', 'Run', 'Passes', 'Attempts', 'Slots', 'Cost'],
           [[m['label'], m['runner'] or 'unknown', m['provider'] or 'unknown', m['model'] or 'unknown', m['run_id'],
             str(m['passes']), str(m['attempts']),
             ', '.join(f'{n} {k.replace("_", " ")}' for k, n in sorted(m['slot_states'].items())), cost_text(m)]
            for m in summary['members']])
    yield ('Results by task', [], ['Task', 'Member', 'Passes', 'Attempts', 'Slots', 'Cost', 'Comparison'],
           [[task, m['label'], str(c['passes']), str(c['attempts']),
             ', '.join(f'{n} {k.replace("_", " ")}' for k, n in sorted(c['slot_states'].items())), cost_text(c),
             states.get((m['label'], task), ('excluded', ''))[0].replace('_', ' ')]
            for task in summary['tasks'] for m in summary['members'] if (c := m['cells'].get(task))])
    yield ('Verified identity by task', ['Full saved values. "unverified" means that no attempt could be matched to its saved run.'],
           ['Task', 'Member', 'Version', 'Task bytes', 'Fixture', 'Image'],
           [[task, m['label'], i['task_version'], i['task_artifact_id'], i['fixture_hash'], i['image_id']]
            for task in summary['tasks'] for m in summary['members']
            if (c := m['cells'].get(task)) and (i := _identity_cells(c))])


def _md(value):
    text = ' '.join(str(value).split()).replace('&', '&amp;')
    return re.sub(r'([\\`*_\[\]<>|~])', r'\\\1', text)


def render_markdown(summary):
    out = ['# Batch comparison report', '']
    for title, notes, headers, rows in _sections(summary):
        out += ['## ' + _md(title), '']
        for note in notes:
            out += [_md(note), '']
        if rows:
            out += ['| ' + ' | '.join(headers) + ' |', '|' + ' --- |' * len(headers)]
            out += ['| ' + ' | '.join(map(_md, row)) + ' |' for row in rows]
            out.append('')
    out += ['## Basis and limits', '', _md(summary['basis']), '', _md(summary['uncertainty']), '']
    return '\n'.join(out)


STYLE = '''
:root{color-scheme:light dark}
body{font:15px/1.5 system-ui,sans-serif;max-width:1200px;margin:2rem auto;padding:0 1rem;color:#1c2024;background:#fff}
h1{font-size:1.6rem}h2{font-size:1.15rem;margin-top:2rem}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%}
th,td{text-align:left;vertical-align:top;padding:.4rem .6rem;border-bottom:1px solid #8886;overflow-wrap:anywhere;min-width:5rem}
@media(prefers-color-scheme:dark){body{color:#e8eaed;background:#16181b}}
'''


def render_html(summary):
    esc = lambda value: html.escape(str(value), quote=True)
    out = ['<!DOCTYPE html>', '<html lang="en">', '<head>', '<meta charset="utf-8">',
           '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">',
           '<meta name="viewport" content="width=device-width, initial-scale=1">',
           f'<title>Batch comparison report {esc(summary["id"][:12])}</title>', f'<style>{STYLE}</style>', '</head>',
           '<body>', '<main>', '<h1>Batch comparison report</h1>']
    for title, notes, headers, rows in _sections(summary):
        out.append(f'<section><h2>{esc(title)}</h2>')
        out += [f'<p>{esc(note)}</p>' for note in notes]
        if rows:
            out.append(f'<div class="scroll" role="region" tabindex="0" aria-label="{esc(title)}"><table><thead><tr>'
                       + ''.join(f'<th scope="col">{esc(h)}</th>' for h in headers) + '</tr></thead><tbody>')
            out += ['<tr>' + f'<th scope="row">{esc(row[0])}</th>' + ''.join(f'<td>{esc(v)}</td>' for v in row[1:]) + '</tr>'
                    for row in rows]
            out.append('</tbody></table></div>')
        out.append('</section>')
    out += [f'<section><h2>Basis and limits</h2><p>{esc(summary["basis"])}</p><p>{esc(summary["uncertainty"])}</p></section>',
            '</main>', '</body>', '</html>', '']
    return '\n'.join(out)


def _csv(value):
    """Spreadsheet formula guard for text; numbers stay numbers."""
    return "'" + value if isinstance(value, str) and value.startswith(('=', '+', '-', '@', '\t', '\r')) else value


def render_csv(summary):
    """One row for each member and task."""
    states, out = _comparison(summary), io.StringIO()
    writer = csv.DictWriter(out, fieldnames=CSV_FIELDS)
    writer.writeheader()
    for member in summary['members']:
        for task in summary['tasks']:
            cell = member['cells'].get(task)
            if not cell:
                continue
            state, reason = states.get((member['label'], task), ('excluded', 'member has no saved runner'))
            identity, status = _identity_cells(cell), cost_status(cell)
            row = {'batch_id': summary['id'], 'batch_status': summary['status'], 'member': member['label'],
                   **{k: member[k] or 'unknown' for k in ('runner', 'provider', 'model')},
                   'config_hash': member['config_hash'], 'run_id': member['run_id'], 'task_id': task,
                   'comparison': state, 'exclusion_reason': reason,
                   **{k: identity[k] for k in ('task_version', 'task_artifact_id', 'fixture_hash', 'image_id', 'task_set')},
                   'scheduled_slots': cell['slots'],
                   **{k: cell[k] for k in ('attempts', 'passes', 'verified_attempts', 'verified_passes', 'unverified_attempts',
                                           'contradicted_attempts', 'unfinished_attempts', 'unknown_cost_attempts')},
                   'not_started_slots': cell['slot_states'].get('not_started', 0),
                   'held_slots': cell['slot_states'].get('held_may_be_charged', 0), 'cost_status': status,
                   'cost_usd': cell['cost_usd'] if status in ('known', 'estimated') else status,
                   'known_cost_subtotal_usd': 'unknown' if cell['known_cost_subtotal_usd'] is None and status != 'no_attempts'
                   else status if status == 'no_attempts' else cell['known_cost_subtotal_usd'],
                   'cost_sources': '; '.join(sorted(cell['cost_sources']))}
            writer.writerow({k: _csv(v) for k, v in row.items()})
    return out.getvalue()


def render(summary, format):
    return {'markdown': render_markdown, 'csv': render_csv, 'html': render_html}[format](summary)
