import type { OpsCase, WorkflowDef } from '../api';
import { RiskFlags, StatusBadge, formatTime, shortId } from './common';

interface Props {
  cases: OpsCase[];
  workflows: Record<string, WorkflowDef>;
  statusFilter: string;
  workflowFilter: string;
  selectedId: string | null;
  onFilterChange: (status: string, workflowType: string) => void;
  onSelect: (id: string) => void;
}

const STATUSES = ['', 'pending', 'needs_review', 'completed', 'rejected', 'failed'];

export default function CasesList({
  cases,
  workflows,
  statusFilter,
  workflowFilter,
  selectedId,
  onFilterChange,
  onSelect,
}: Props) {
  return (
    <section>
      <h2>Cases ({cases.length})</h2>
      <div className="row">
        <label>
          Status{' '}
          <select
            className="auto-width"
            value={statusFilter}
            onChange={(e) => onFilterChange(e.target.value, workflowFilter)}
          >
            {STATUSES.map((s) => (
              <option key={s} value={s}>
                {s || 'all'}
              </option>
            ))}
          </select>
        </label>
        <label>
          Workflow{' '}
          <select
            className="auto-width"
            value={workflowFilter}
            onChange={(e) => onFilterChange(statusFilter, e.target.value)}
          >
            <option value="">all</option>
            {Object.entries(workflows).map(([key, wf]) => (
              <option key={key} value={key}>
                {wf.label}
              </option>
            ))}
          </select>
        </label>
      </div>
      {cases.length === 0 ? (
        <p className="muted">No cases match.</p>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Case</th>
                <th>Workflow</th>
                <th>Status</th>
                <th>Decision</th>
                <th>Risk flags</th>
                <th>Created by</th>
                <th>Created</th>
              </tr>
            </thead>
            <tbody>
              {cases.map((c) => (
                <tr
                  key={c.id}
                  className={`case-row${c.id === selectedId ? ' selected' : ''}`}
                  onClick={() => onSelect(c.id)}
                >
                  <td>
                    <code>{shortId(c.id)}</code>
                    {c.title ? <span className="muted"> · {c.title}</span> : null}
                    {c.human_edited ? <span className="badge badge-flag">edited</span> : null}
                  </td>
                  <td>{workflows[c.workflow_type]?.label ?? c.workflow_type}</td>
                  <td>
                    <StatusBadge status={c.status} />
                  </td>
                  <td>{c.decision}</td>
                  <td>
                    <RiskFlags flags={c.risk_flags} />
                  </td>
                  <td>{c.created_by ?? '—'}</td>
                  <td className="muted">{formatTime(c.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
