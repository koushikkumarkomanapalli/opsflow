import { useEffect, useState } from 'react';
import type { CaseDetail as CaseDetailData, ExtractedFields, OpsFlowApi, ReviewDecision, Role } from '../api';
import { RiskFlags, StatusBadge, formatTime, shortId } from './common';

interface Props {
  api: OpsFlowApi;
  role: Role;
  detail: CaseDetailData;
  onChanged: (caseId: string) => void;
}

/** Document beside editable extracted fields, with approve/reject when the
 * case is waiting for human review. Also shows steps + per-case audit. */
export default function CaseDetail({ api, role, detail, onChanged }: Props) {
  const [fields, setFields] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const inReview = detail.status === 'needs_review';
  const canReview = role === 'admin' || role === 'reviewer';
  const canProcess = role === 'admin' || role === 'operator';

  // Reset the editable copy whenever a different case (or a fresh fetch of
  // the same case after an action) is shown.
  useEffect(() => {
    const initial: Record<string, string> = {};
    for (const [k, v] of Object.entries(detail.extracted)) {
      initial[k] = v === null || v === undefined ? '' : String(v);
    }
    setFields(initial);
    setMessage(null);
  }, [detail]);

  function editedFields(): ExtractedFields {
    const out: ExtractedFields = {};
    for (const [k, original] of Object.entries(detail.extracted)) {
      const raw = fields[k] ?? '';
      const num = Number(raw);
      out[k] =
        raw !== '' && !Number.isNaN(num) && typeof original === 'number' ? num : raw;
    }
    return out;
  }

  const changedKeys = Object.keys(detail.extracted).filter(
    (k) => (fields[k] ?? '') !== String(detail.extracted[k] ?? ''),
  );

  async function act(action: () => Promise<unknown>, done: string) {
    setBusy(true);
    setMessage(null);
    try {
      await action();
      setMessage(done);
      onChanged(detail.id);
    } catch (e) {
      setMessage(`Error: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setBusy(false);
    }
  }

  const review = (decision: ReviewDecision) =>
    act(
      () => api.reviewCase(detail.id, decision, editedFields()),
      decision === 'approve' ? 'Approved.' : 'Rejected.',
    );

  return (
    <section>
      <h2>
        {detail.workflow_type} case <code>{shortId(detail.id)}</code>{' '}
        <StatusBadge status={detail.status} /> <RiskFlags flags={detail.risk_flags} />
      </h2>
      <p className="muted">
        Decision: {detail.decision} · Created by {detail.created_by ?? '—'} ·{' '}
        {formatTime(detail.created_at)}
        {detail.title ? ` · ${detail.title}` : ''}
        {detail.human_edited ? ' · human-edited' : ''}
      </p>

      <div className="review-grid">
        <div>
          <h3>Document</h3>
          <pre className="doc">{detail.document_text}</pre>
        </div>
        <div>
          <h3>Extracted fields{inReview ? ' (editable)' : ''}</h3>
          {Object.keys(detail.extracted).length === 0 && (
            <p className="muted">Nothing extracted yet — process the case.</p>
          )}
          {Object.entries(detail.extracted).map(([k]) => (
            <label key={k} className="field">
              {k}
              {changedKeys.includes(k) && <span className="badge badge-flag">changed</span>}
              <input
                value={fields[k] ?? ''}
                disabled={!inReview}
                onChange={(e) => setFields({ ...fields, [k]: e.target.value })}
              />
            </label>
          ))}

          {inReview && (
            <div className="row">
              <button type="button" disabled={busy} onClick={() => review('approve')}>
                Approve{changedKeys.length ? ` with ${changedKeys.length} edit(s)` : ''}
              </button>
              <button type="button" className="danger" disabled={busy} onClick={() => review('reject')}>
                Reject
              </button>
              {!canReview && (
                <span className="muted">
                  Role “{role}” cannot review — switch to reviewer/admin.
                </span>
              )}
            </div>
          )}
          {!inReview && detail.status !== 'completed' && detail.status !== 'rejected' && (
            <div className="row">
              <button
                type="button"
                className="secondary"
                disabled={busy || !canProcess}
                onClick={() => act(() => api.processCase(detail.id), 'Processed.')}
              >
                Process / resume steps
              </button>
              {!canProcess && (
                <span className="muted">Role “{role}” cannot process — switch to operator/admin.</span>
              )}
            </div>
          )}
          {message && <p className="muted">{message}</p>}
        </div>
      </div>

      <h3>Steps</h3>
      {detail.steps.length === 0 ? (
        <p className="muted">No steps yet.</p>
      ) : (
        <p className="muted">
          {detail.steps.map((s) => (
            <span key={s.id} className="breakdown-item">
              {s.step_name}: <StatusBadge status={s.status} /> (attempts {s.attempts})
              {s.last_error ? ` — ${s.last_error}` : ''}
            </span>
          ))}
        </p>
      )}

      <h3>Audit (this case)</h3>
      {detail.audit.length === 0 ? (
        <p className="muted">No audit events.</p>
      ) : (
        <ul className="audit">
          {detail.audit.map((a) => (
            <li key={a.id}>
              {formatTime(a.created_at)} · <b>{a.action}</b> · {a.actor} ·{' '}
              <code>{JSON.stringify(a.detail)}</code>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
