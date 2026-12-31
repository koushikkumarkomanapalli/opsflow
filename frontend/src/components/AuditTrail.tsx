import type { AuditEvent } from '../api';
import { formatTime, shortId } from './common';

interface Props {
  audit: AuditEvent[];
  onSelectCase: (id: string) => void;
}

export default function AuditTrail({ audit, onSelectCase }: Props) {
  return (
    <section>
      <h2>Audit trail (latest {audit.length})</h2>
      {audit.length === 0 ? (
        <p className="muted">No audit events for this tenant yet.</p>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Time</th>
                <th>Action</th>
                <th>Actor</th>
                <th>Case</th>
                <th>Detail</th>
              </tr>
            </thead>
            <tbody>
              {audit.map((a) => (
                <tr key={a.id}>
                  <td className="muted">{formatTime(a.created_at)}</td>
                  <td>
                    <b>{a.action}</b>
                  </td>
                  <td>{a.actor}</td>
                  <td>
                    {a.case_id ? (
                      <button type="button" className="link" onClick={() => onSelectCase(a.case_id!)}>
                        <code>{shortId(a.case_id)}</code>
                      </button>
                    ) : (
                      '—'
                    )}
                  </td>
                  <td>
                    <code className="detail-code">{JSON.stringify(a.detail)}</code>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
