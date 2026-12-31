import { useState } from 'react';
import type { CreatedCase, OpsFlowApi, Role, WorkflowDef } from '../api';
import { SAMPLES } from '../samples';

interface Props {
  api: OpsFlowApi;
  role: Role;
  workflows: Record<string, WorkflowDef>;
  onSubmitted: (created: CreatedCase) => void;
}

export default function SubmitCase({ api, role, workflows, onSubmitted }: Props) {
  const [workflowType, setWorkflowType] = useState('invoice');
  const [title, setTitle] = useState('');
  const [documentText, setDocumentText] = useState(SAMPLES[0].text);
  const [processNow, setProcessNow] = useState(true);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const canSubmit = role === 'admin' || role === 'operator';

  function loadSample(id: string) {
    const sample = SAMPLES.find((s) => s.id === id);
    if (!sample) return;
    setWorkflowType(sample.workflowType);
    setDocumentText(sample.text);
    setMessage(null);
  }

  async function submit() {
    setBusy(true);
    setMessage(null);
    try {
      const created = await api.createCase({
        workflow_type: workflowType,
        document_text: documentText,
        title: title.trim() || undefined,
        idempotency_key: `ui-${Date.now()}`,
        process: processNow,
      });
      setMessage(
        `Case ${created.id}: ${created.status}` +
          (created.duplicate ? ' (duplicate — existing case returned)' : '') +
          (created.risk_flags.length ? ` — flags: ${created.risk_flags.join(', ')}` : ''),
      );
      onSubmitted(created);
    } catch (e) {
      setMessage(`Error: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section>
      <h2>Submit a case</h2>
      <div className="row">
        <select
          aria-label="Workflow"
          value={workflowType}
          onChange={(e) => setWorkflowType(e.target.value)}
          className="auto-width"
        >
          {Object.entries(workflows).map(([key, wf]) => (
            <option key={key} value={key}>
              {wf.label}
            </option>
          ))}
          {Object.keys(workflows).length === 0 && <option value="invoice">Invoice approval</option>}
        </select>
        {SAMPLES.map((s) => (
          <button key={s.id} type="button" className="secondary" onClick={() => loadSample(s.id)}>
            Sample: {s.label}
          </button>
        ))}
      </div>
      <p>
        <input
          aria-label="Title (optional)"
          placeholder="Title (optional)"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
        />
      </p>
      <p>
        <textarea
          aria-label="Document text"
          placeholder="Paste the document text here (synthetic data only)"
          value={documentText}
          onChange={(e) => setDocumentText(e.target.value)}
        />
      </p>
      <div className="row">
        <button type="button" onClick={submit} disabled={busy || !documentText.trim()}>
          {processNow ? 'Submit & process' : 'Submit only'}
        </button>
        <label className="checkbox">
          <input
            type="checkbox"
            checked={processNow}
            onChange={(e) => setProcessNow(e.target.checked)}
          />
          Process immediately
        </label>
        {!canSubmit && (
          <span className="muted">Role “{role}” cannot submit — switch to operator/admin.</span>
        )}
        {message && <span className="muted">{message}</span>}
      </div>
    </section>
  );
}
