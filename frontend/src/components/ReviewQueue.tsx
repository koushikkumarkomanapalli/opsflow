import type { OpsCase, WorkflowDef } from '../api';
import { RiskFlags, formatTime, shortId } from './common';

interface Props {
  queue: OpsCase[];
  workflows: Record<string, WorkflowDef>;
  onSelect: (id: string) => void;
}

export default function ReviewQueue({ queue, workflows, onSelect }: Props) {
  return (
    <section>
      <h2>Review queue ({queue.length})</h2>
      {queue.length === 0 ? (
        <p className="muted">Nothing waiting.</p>
      ) : (
        queue.map((c) => (
          <p key={c.id} className="queue-item">
            <button type="button" className="secondary" onClick={() => onSelect(c.id)}>
              Review
            </button>{' '}
            <code>{shortId(c.id)}</code> {workflows[c.workflow_type]?.label ?? c.workflow_type}
            {c.title ? ` · ${c.title}` : ''} · <RiskFlags flags={c.risk_flags} />{' '}
            <span className="muted">{formatTime(c.created_at)}</span>
          </p>
        ))
      )}
    </section>
  );
}
