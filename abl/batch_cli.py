"""Human-readable batch commands. Author: Ethan.

The preview always prints before consent. A model batch needs either an
interactive yes, or both --accept-cost (the exact cap) and --plan-hash (the
exact previewed plan), so a script cannot consent to a plan nobody reviewed.
"""
import json
import os
import shlex
from pathlib import Path
import sys
from typing import Annotated

import typer

from .batch import BatchSpec, batch_summary, cancel_batch, plan, read_spec, run_batch, spent_bound
from .batch_report import FORMATS, SUFFIXES, money, parity_problems, render
from .guided import Progress, command, setup_check
from .isolation import BoundaryError
from .models import validate_run_id
from .preflight import bundle_lines, bundle_problems
from .store import Store

app = typer.Typer(no_args_is_help=True, help='Run several configurations under one shared spending cap.')
Root = Annotated[Path, typer.Option('--root', help='Benchmark data directory')]


def show_preview(preview, root, resume=None, spent=None):
    typer.echo('Batch plan (dry run) · no setup, requests or charges happen during this preview')
    typer.echo('Results folder: ' + str(root.resolve()))
    if resume:
        typer.echo('Resume saved batch: ' + resume + ' (finished slots stay saved)')
    ts = preview['task_set']
    typer.echo(f'Task set: {ts["id"]} v{ts["version"]} ({ts["tasks"]} tasks) · identity {ts["sha256"][:12]}')
    typer.echo(f'Tasks: {len(preview["tasks"])} · {preview["repeats"]} repeat(s) · '
               f'{len(preview["members"])} member(s) · {preview["scheduled_trials"]} scheduled trial(s)')
    typer.echo('Order: ' + preview['order'])
    for line in bundle_lines(bundle_problems(), preview['tasks']):
        typer.echo(line)
    for m in preview['members']:
        if m['runner'] == 'reference':
            typer.echo(f'  {m["label"]}: reference control · no provider requests · $0')
            continue
        typer.echo(f'  {m["label"]}: {m["provider"]} · {m["model"]} · {m["endpoint"]}')
        typer.echo(f'    prices per million tokens: input ${m["input_price_per_million"]:g}, output ${m["output_price_per_million"]:g}'
                   f' · at most {m["max_requests"]} requests x {m["max_output_tokens"]} output tokens per trial')
        typer.echo(f'    first-request reserve {money(m["first_request_reserve_usd"])} · worst case per trial {money(m["trial_worst_case_usd"])}'
                   f' · all {m["trials"]} trials {money(m["schedule_worst_case_usd"])}')
        typer.echo(f'    basis: {m["worst_case_basis"]}')
    if preview['paid']:
        typer.echo(f'Shared spending cap: ${preview["spend_cap_usd"]:g} USD across all members, including earlier attempts on resume.')
        if spent is not None:
            typer.echo(f'Already counted against the cap: {money(spent)} (unsettled requests count at full reserve).')
        worst = preview['schedule_worst_case_usd']
        if worst > preview['spend_cap_usd']:
            typer.echo(f'Full-schedule worst case {money(worst)} exceeds the cap. Some slots may not start; they are reported as not started.')
        else:
            typer.echo(f'Full-schedule worst case {money(worst)} fits within the cap.')
        typer.echo('The cap is a local reserve using your price bounds, not a provider billing cap. Use a provider-side cap for a hard limit.')
        typer.echo('Unknown charges stay unknown in results and count against the cap at their full request reserve.')
        typer.echo('Requests are never retried automatically. Interrupted attempts that may have been charged are held for review.')
        typer.echo('Task text and tool results go to each selected provider. Credentials stay on the host.')
    else:
        typer.echo('Reference controls only · no provider requests · $0 API cost. These are not model scores.')
    typer.echo('Plan SHA256: ' + preview['plan_sha256'])


def summary_lines(summary):
    typer.echo(f'Batch {summary["id"]} · {summary["status"]}')
    for m in summary['members']:
        states = ' · '.join(f'{n} {k.replace("_", " ")}' for k, n in sorted(m['slot_states'].items()))
        cost = money(m['cost_usd']) if m['cost_usd'] is not None else f'unknown (known subtotal {money(m["known_cost_subtotal_usd"])})'
        typer.echo(f'  {m["label"]}: {m["passes"]}/{m["attempts"]} attempts passed · {states} · cost {cost}')
    for group in summary['comparison_groups']:
        label = 'Reference controls' if group['runner'] == 'reference' else 'Model members'
        typer.echo(f'{label}: {len(group["comparable_tasks"])} of {len(summary["tasks"])} tasks comparable across members')
        for row in group['results']:
            rate = 'n/a' if row['pass_rate'] is None else f'{row["pass_rate"]:.1%}'
            typer.echo(f'    {row["label"]}: {row["passes"]}/{row["attempts"]} on comparable tasks ({rate})')
    if summary['paid']:
        typer.echo(f'Spend: {money(summary["cost_usd"])} · known subtotal {money(summary["known_cost_subtotal_usd"])}'
                   f' · bound {money(summary["spend_bound_usd"])} of cap ${summary["spend_cap_usd"]:g}')
    notes = summary.get('notes') or {}
    for label, reason in (notes.get('stopped_members') or {}).items():
        typer.echo(f'  {label} stopped: {reason}')
    if notes.get('held_slots'):
        typer.echo(f'  {notes["held_slots"]} interrupted slot(s) may have been charged and were not retried. Review them, then resume with --retry-charged if you accept new spending.')


@app.command('start')
def start(spec_path: Annotated[Path | None, typer.Argument(help='Batch YAML file')] = None,
          root: Root = Path('.abl'),
          resume: Annotated[str | None, typer.Option('--resume', help='Saved batch ID')] = None,
          plan_only: Annotated[bool, typer.Option('--plan', help='Dry-run cost preview only')] = False,
          accept_cost: Annotated[float | None, typer.Option('--accept-cost', help='Noninteractive consent: the exact shared cap')] = None,
          plan_hash: Annotated[str | None, typer.Option('--plan-hash', help='Noninteractive consent: the previewed Plan SHA256')] = None,
          retry_charged: Annotated[bool, typer.Option('--retry-charged', help='Re-run interrupted attempts that may have been charged')] = False):
    """Preview, consent to and run a batch, or resume a saved one."""
    root = root.resolve()
    try:
        spent = None
        if resume is not None:
            validate_run_id(resume)
            if spec_path is not None:
                raise ValueError('Use --resume without a batch file; the saved specification is required.')
            if not (root / 'results.sqlite3').is_file():
                raise ValueError('Results folder not found. Use the original --root.')
            store = Store(root)
            saved = store.batch(resume)
            if not saved:
                raise ValueError('Batch not found. Use abl batch list with the original --root.')
            spec = BatchSpec.model_validate(saved['spec'])
            spent = spent_bound(store, resume)
        elif spec_path is None:
            raise ValueError('Give a batch file, or --resume BATCH_ID.')
        else:
            spec = read_spec(spec_path)
        preview = plan(spec)
        show_preview(preview, root, resume, spent if preview['paid'] else None)
        if plan_only:
            return
        if preview['paid']:
            if accept_cost is not None or plan_hash is not None:
                if accept_cost != spec.spend_cap_usd or plan_hash != preview['plan_sha256']:
                    raise ValueError('--accept-cost must equal the shared cap and --plan-hash must equal the previewed Plan SHA256.')
            elif not typer.confirm('Start this batch and accept the shared spending cap?', default=False):
                typer.echo('No batch started.')
                return
            if spent is None and resume is not None:
                raise ValueError('An earlier attempt has no finite charge bound. Review its generation records; paid members cannot resume.')
        elif accept_cost is not None or plan_hash is not None:
            raise ValueError('--accept-cost and --plan-hash apply only to batches with model members.')
        if not setup_check(spec.runtime, spec.image):
            raise typer.Exit(2)
        entered = []
        from .batch import member_configs
        for env in sorted({c.api_key_env for c in member_configs(spec) if c.runner == 'agent'}):
            if not os.environ.get(env):
                if not sys.stdin.isatty():
                    raise ValueError(f'Credential missing: set {env} in this process environment, or run interactively for hidden input.')
                value = typer.prompt(f'{env} (hidden, used for this batch only)', hide_input=True)
                if not value.strip():
                    raise ValueError('Credential is empty. No batch started.')
                os.environ[env] = value
                entered.append(env)
        progress = Progress(root)
        state = {}

        def observe(event):
            if event['kind'] == 'batch_started':
                state['batch_id'] = event['batch_id']
                typer.echo('Batch ' + event['batch_id'])
                typer.echo('Cancel safely: Ctrl+C, or ' + shlex.join(['abl', 'batch', 'cancel', event['batch_id'], '--root', str(root)]))
            elif event['kind'] in ('trial_started', 'trial_finished'):
                progress(event | {'task_id': event.get('label', '?') + ' · ' + event['task_id']})
            elif event['kind'] != 'run_started':
                progress(event)
        try:
            bid = run_batch(root, spec, resume, retry_charged, observer=observe)
        except KeyboardInterrupt:
            typer.echo('Batch interrupted. Cleanup was attempted; saved evidence is retained.')
            if state.get('batch_id'):
                typer.echo('Resume: ' + shlex.join(['abl', 'batch', 'start', '--root', str(root), '--resume', state['batch_id']]))
            raise typer.Exit(130)
        finally:
            for env in entered:
                os.environ.pop(env, None)
        summary_lines(batch_summary(Store(root), bid))
        typer.echo('Open results: ' + command('dashboard', root) + ' and choose the batch.')
    except (ValueError, OSError, BoundaryError) as error:
        typer.echo('Cannot start batch: ' + str(error), err=True)
        raise typer.Exit(2) from None


@app.command('list')
def list_batches(root: Root = Path('.abl')):
    """List saved batches as JSON."""
    store = Store(root)
    typer.echo(json.dumps([{k: b[k] for k in ('id', 'status', 'created_at')} | {'members': [m['label'] for m in b['members']]}
                           for b in store.batches()], indent=2))


@app.command('show')
def show(batch_id: str, root: Root = Path('.abl'), as_json: Annotated[bool, typer.Option('--json')] = False):
    """Show per-member and per-task results."""
    summary = batch_summary(Store(root), batch_id)
    if not summary:
        raise typer.BadParameter('Batch not found')
    if as_json:
        typer.echo(json.dumps(summary, indent=2))
    else:
        summary_lines(summary)


@app.command('report')
def report(batch_id: str, output: Annotated[Path, typer.Argument(help='New file: .md, .csv or .html')],
           root: Root = Path('.abl'),
           format: Annotated[str | None, typer.Option('--format', help='markdown, csv or html; default follows the file name')] = None,
           force: Annotated[bool, typer.Option('--force', help='Replace an existing file')] = False,
           require_parity: Annotated[bool, typer.Option('--require-parity', help='Exit 3 unless every task passed the parity checks')] = False):
    """Write an offline comparison report. No provider, container or network access."""
    try:
        validate_run_id(batch_id)
        kind = format or SUFFIXES.get(output.suffix.lower())
        if kind not in FORMATS:
            raise ValueError('Use a .md, .csv or .html file name, or --format markdown, csv or html.')
        if not (root / 'results.sqlite3').is_file():
            raise ValueError('Results folder not found. Use the original --root.')
        summary = batch_summary(Store(root), batch_id)
        if not summary:
            raise ValueError('Batch not found. Use abl batch list with the original --root.')
        content = render(summary, kind).encode()
        if output.is_symlink():
            raise ValueError('The report file must not be a symlink.')
        # Results can be private: owner-only, and no silent overwrite.
        flags = os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | (os.O_TRUNC if force else os.O_EXCL)
        try:
            with os.fdopen(os.open(output, flags, 0o600), 'wb') as handle:
                os.fchmod(handle.fileno(), 0o600)
                handle.write(content)
        except FileExistsError:
            raise ValueError('The report file exists. Choose a new name, or use --force.') from None
    except (ValueError, OSError) as error:
        typer.echo('Cannot write report: ' + str(error), err=True)
        raise typer.Exit(2) from None
    typer.echo('Report: ' + str(output.resolve()))
    problems = parity_problems(summary)
    if problems:
        typer.echo(f'Parity: {len(problems)} limit(s); affected tasks have no comparison result.')
        for problem in problems:
            typer.echo('  ' + problem)
    else:
        typer.echo('Parity: every task passed for every compared member.')
    if problems and require_parity:
        raise typer.Exit(3)


@app.command('cancel')
def cancel(batch_id: str, root: Root = Path('.abl')):
    """Request cancellation of an active batch."""
    try:
        typer.echo(json.dumps(cancel_batch(Store(root), batch_id)))
    except ValueError as error:
        raise typer.BadParameter(str(error)) from None
