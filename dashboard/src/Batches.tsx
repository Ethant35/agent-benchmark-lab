import { useEffect, useState } from 'react';

// Author: Ethan. Read-only batch view: per-member and per-task results under one shared cap.
type BatchListItem = { id: string; status: string; created_at: string; members: string[] };
type Cell = { slots: number; slot_states: Record<string, number>; attempts: number; passes: number; verified_attempts: number; attempt_ids: string[]; cost_usd: number | null; known_cost_subtotal_usd: number | null; unknown_cost_attempts: number };
type Member = { member: number; label: string; run_id: string; run_status: string | null; runner: string | null; provider: string | null; model: string | null; scheduled_slots: number; slot_states: Record<string, number>; attempts: number; passes: number; cost_usd: number | null; known_cost_subtotal_usd: number | null; unknown_cost_attempts: number; cells: Record<string, Cell> };
type GroupRow = { label: string; attempts: number; passes: number; pass_rate: number | null; cost_usd: number | null; unverified_attempts_excluded?: number };
type Group = { runner: string; members: string[]; comparable_tasks: string[]; excluded_tasks: Record<string, string>; results: GroupRow[]; costs_comparable: boolean };
type Batch = { id: string; status: string; task_set?: { id: string; version: string; tasks: number } | null; created_at: string; paid: boolean; spend_cap_usd: number; spend_bound_usd: number | null; cost_usd: number | null; known_cost_subtotal_usd: number | null; unknown_cost_attempts: number; notes: { stopped_members?: Record<string, string>; held_slots?: number }; tasks: string[]; members: Member[]; comparison_groups: Group[]; basis: string; uncertainty: string };

const money = (value: number | null | undefined) => value == null ? 'Unknown' : `$${value.toLocaleString(undefined, { minimumFractionDigits: 4, maximumFractionDigits: 6 })}`;
const words = (value: string) => value.replaceAll('_', ' ');
const STATE_ORDER = ['passed', 'failed', 'held_may_be_charged', 'interrupted_retryable', 'running', 'not_started'];
const stateText = (states: Record<string, number>) => STATE_ORDER.filter(k => states[k]).map(k => `${states[k]} ${words(k)}`).join(' · ') || 'No slots';

function memberCost(m: { cost_usd: number | null; known_cost_subtotal_usd: number | null; unknown_cost_attempts: number }) {
  if (m.cost_usd != null) return money(m.cost_usd);
  if (m.unknown_cost_attempts) return `Unknown (${m.unknown_cost_attempts} unsettled; known ${money(m.known_cost_subtotal_usd)})`;
  return 'Unknown';
}

function cellText(cell?: Cell) {
  if (!cell) return '—';
  if (!cell.attempts) return cell.slot_states.not_started ? 'Not started' : stateText(cell.slot_states);
  return `${cell.passes}/${cell.attempts}`;
}

export default function Batches({ refresh, onEvidence }: { refresh: number; onEvidence: (id: string, task: string, trigger: HTMLButtonElement) => void }) {
  const [list, setList] = useState<BatchListItem[]>([]);
  const [selected, setSelected] = useState(() => new URLSearchParams(window.location.search).get('batch_id') ?? '');
  const [data, setData] = useState<Batch | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    fetch('/api/batches', { signal: controller.signal }).then(r => { if (!r.ok) throw new Error(`Batch list request failed (${r.status})`); return r.json() as Promise<BatchListItem[]>; })
      .then(items => { setList(items); setSelected(current => current && items.some(b => b.id === current) ? current : items[0]?.id ?? ''); })
      .catch(e => { if (e.name !== 'AbortError') setError(String(e)); });
    return () => controller.abort();
  }, [refresh]);

  useEffect(() => {
    if (!selected) { setData(null); return; }
    const controller = new AbortController();
    fetch(`/api/batches/${encodeURIComponent(selected)}`, { signal: controller.signal }).then(r => { if (!r.ok) throw new Error(`Batch request failed (${r.status})`); return r.json() as Promise<Batch>; })
      .then(value => { setData(value); setError(''); })
      .catch(e => { if (e.name !== 'AbortError') setError(String(e)); });
    return () => controller.abort();
  }, [selected, refresh]);

  if (!list.length && !error) return null;
  const stopped = Object.entries(data?.notes?.stopped_members ?? {});
  return <section className="panel batch-panel" aria-label="Batch runs" data-testid="batch-panel">
    <div className="panel-title"><div><h2>Batch runs</h2><p>Several configurations on one task schedule under one shared spending cap.</p></div></div>
    {error && <p role="alert" className="batch-error">{error}</p>}
    <label className="batch-select">Batch<select data-testid="batch-select" value={selected} onChange={e => setSelected(e.target.value)}>{list.map(b => <option key={b.id} value={b.id}>{b.id.slice(0, 12)} · {b.status} · {b.members.join(', ')}</option>)}</select></label>
    {data && <>
      <dl className="batch-stats" data-testid="batch-stats">
        <div><dt>Status</dt><dd>{data.status}</dd></div>
        <div><dt>Task set</dt><dd>{data.task_set ? `${data.task_set.id} v${data.task_set.version}` : 'Legacy (unlabeled)'}</dd></div>
        <div><dt>Shared cap</dt><dd>{data.paid ? money(data.spend_cap_usd) : '$0 · reference only'}</dd></div>
        <div><dt>Total cost</dt><dd>{data.cost_usd != null ? money(data.cost_usd) : `Unknown · known ${money(data.known_cost_subtotal_usd)}`}</dd></div>
        {data.paid && <div><dt>Counted against cap</dt><dd>{data.spend_bound_usd == null ? 'No finite bound' : money(data.spend_bound_usd)}</dd></div>}
      </dl>
      {(stopped.length > 0 || !!data.notes?.held_slots) && <ul className="batch-notes" data-testid="batch-notes">
        {stopped.map(([label, reason]) => <li key={label}><strong>{label}</strong> stopped: {reason}.</li>)}
        {!!data.notes?.held_slots && <li>{data.notes.held_slots} interrupted slot(s) may have been charged and were not retried. Review their evidence before resuming with <code>--retry-charged</code>.</li>}
      </ul>}
      <h3 className="batch-heading">Per member</h3>
      <div className="table-wrap" role="region" aria-label="Batch member results" tabIndex={0}><table data-testid="batch-members"><thead><tr><th>Member</th><th>Attempts passed</th><th>Slots</th><th>Cost</th></tr></thead><tbody>
        {data.members.map(m => <tr key={m.member}><td><strong>{m.label}</strong><small>{m.runner === 'reference' ? 'Reference control' : `${m.provider ?? 'provider'} · ${m.model ?? 'model'}`} · run {m.run_id.slice(0, 8)} · {m.run_status ?? 'unknown'}</small></td><td>{m.passes}/{m.attempts}</td><td><small>{stateText(m.slot_states)}</small></td><td>{memberCost(m)}</td></tr>)}
      </tbody></table></div>
      <h3 className="batch-heading">Per task</h3>
      <div className="matrix-wrap" role="region" aria-label="Batch task results" tabIndex={0}><table data-testid="batch-matrix"><thead><tr><th>Task</th>{data.members.map(m => <th key={m.member}>{m.label}</th>)}</tr></thead><tbody>
        {data.tasks.map(task => <tr key={task}><th>{task}</th>{data.members.map(m => { const cell = m.cells[task]; const last = cell?.attempt_ids[cell.attempt_ids.length - 1]; const cls = !cell?.attempts ? 'matrix-empty' : cell.passes === cell.attempts ? 'matrix-score all-pass' : cell.passes ? 'matrix-score partial' : 'matrix-score no-pass'; return <td key={m.member} title={cell ? stateText(cell.slot_states) : 'Not scheduled'}>{last ? <button className={`trial-open ${cls}`} aria-label={`${cellText(cell)} — open latest ${task} attempt for ${m.label}`} onClick={event => onEvidence(last, task, event.currentTarget)}>{cellText(cell)}</button> : <span className={cls}>{cellText(cell)}</span>}{cell && cell.unknown_cost_attempts > 0 && <small>cost unknown</small>}</td>; })}</tr>)}
      </tbody></table></div>
      <h3 className="batch-heading">Comparable results</h3>
      {data.comparison_groups.map(g => <div key={g.runner} className="batch-group" data-testid="batch-comparison">
        <p><strong>{g.runner === 'reference' ? 'Reference controls (not model scores)' : 'Model members'}</strong>: {g.comparable_tasks.length} of {data.tasks.length} tasks comparable across {g.members.length} member(s).</p>
        {g.members.length < 2 ? <p>Only one member in this group, so there is nothing to compare.</p> : <div className="table-wrap"><table><thead><tr><th>Member</th><th>Pass rate on comparable tasks</th><th>Cost on comparable tasks</th></tr></thead><tbody>
          {g.results.map(r => <tr key={r.label}><td>{r.label}</td><td>{r.pass_rate == null ? 'No comparable attempts' : `${(r.pass_rate * 100).toFixed(1)}% (${r.passes}/${r.attempts})`}{!!r.unverified_attempts_excluded && <small>{r.unverified_attempts_excluded} unverified attempt(s) excluded</small>}</td><td>{g.costs_comparable ? money(r.cost_usd) : r.cost_usd == null ? 'Unknown' : `${money(r.cost_usd)} (not comparable)`}</td></tr>)}
        </tbody></table></div>}
        {Object.keys(g.excluded_tasks).length > 0 && <details><summary>{Object.keys(g.excluded_tasks).length} task(s) excluded from comparison</summary><ul>{Object.entries(g.excluded_tasks).map(([task, reason]) => <li key={task}>{task}: {reason}</li>)}</ul></details>}
      </div>)}
      <p className="batch-basis">{data.basis} {data.uncertainty}</p>
    </>}
  </section>;
}
