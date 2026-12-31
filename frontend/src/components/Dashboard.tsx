import type { Metrics, WorkflowDef } from '../api';
import { StatusBadge } from './common';

interface Props {
  metrics: Metrics | null;
  workflows: Record<string, WorkflowDef>;
}

export default function Dashboard({ metrics, workflows }: Props) {
  const cards: Array<[number, string]> = metrics
    ? [
        [metrics.total_cases, 'total cases'],
        [metrics.completed, 'completed'],
        [metrics.auto_approved, 'auto-approved'],
        [metrics.needs_review, 'needs review'],
        [metrics.human_edited, 'human-edited'],
        [metrics.audit_events, 'audit events'],
      ]
    : [];

  return (
    <section>
      <h2>Dashboard{metrics ? ` — ${metrics.tenant}` : ''}</h2>
      {metrics ? (
        <>
          <div className="cards">
            {cards.map(([n, label]) => (
              <div className="card" key={label}>
                <b>{n}</b>
                <span>{label}</span>
              </div>
            ))}
          </div>
          <div className="breakdowns">
            <p>
              By status:{' '}
              {Object.entries(metrics.by_status).length === 0 && <span className="muted">no cases yet</span>}
              {Object.entries(metrics.by_status).map(([status, n]) => (
                <span key={status} className="breakdown-item">
                  <StatusBadge status={status} /> {n}
                </span>
              ))}
            </p>
            <p>
              By workflow:{' '}
              {Object.entries(metrics.by_workflow).map(([wf, n]) => (
                <span key={wf} className="breakdown-item">
                  {workflows[wf]?.label ?? wf}: <b>{n}</b>
                </span>
              ))}
            </p>
            <p className="muted">{metrics.note}</p>
          </div>
        </>
      ) : (
        <p className="muted">Loading metrics…</p>
      )}

      <h3>Workflows</h3>
      {Object.entries(workflows).map(([key, wf]) => (
        <p key={key} className="workflow-desc">
          <b>{wf.label}</b> — {wf.description}
          <br />
          <span className="muted">
            Fields: {wf.fields.join(', ')} · Required: {wf.required.join(', ')} · Steps:{' '}
            {wf.steps.join(' → ')}
            {wf.auto_approve_max_total !== null &&
              ` · Auto-approve up to total ${wf.auto_approve_max_total}`}
          </span>
        </p>
      ))}
    </section>
  );
}
