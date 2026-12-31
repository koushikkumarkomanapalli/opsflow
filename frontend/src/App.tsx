import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  OpsFlowApi,
  type AuditEvent,
  type CaseDetail as CaseDetailData,
  type Health,
  type Identity,
  type Metrics,
  type OpsCase,
  type WorkflowDef,
} from './api';
import AuditTrail from './components/AuditTrail';
import CaseDetail from './components/CaseDetail';
import CasesList from './components/CasesList';
import Dashboard from './components/Dashboard';
import ReviewQueue from './components/ReviewQueue';
import SubmitCase from './components/SubmitCase';
import UserSwitcher from './components/UserSwitcher';

export default function App() {
  const [identity, setIdentity] = useState<Identity>({ tenant: 'acme', role: 'operator' });
  const api = useMemo(() => new OpsFlowApi(identity), [identity]);

  const [health, setHealth] = useState<Health | null>(null);
  const [metrics, setMetrics] = useState<Metrics | null>(null);
  const [workflows, setWorkflows] = useState<Record<string, WorkflowDef>>({});
  const [cases, setCases] = useState<OpsCase[]>([]);
  const [queue, setQueue] = useState<OpsCase[]>([]);
  const [audit, setAudit] = useState<AuditEvent[]>([]);
  const [detail, setDetail] = useState<CaseDetailData | null>(null);
  const [statusFilter, setStatusFilter] = useState('');
  const [workflowFilter, setWorkflowFilter] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const detailRef = useRef<HTMLDivElement>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const [h, m, w, c, q, a] = await Promise.all([
        api.health(),
        api.metrics(),
        api.workflows(),
        api.listCases({ status: statusFilter || undefined, workflow_type: workflowFilter || undefined }),
        api.reviewQueue(),
        api.audit(),
      ]);
      setHealth(h);
      setMetrics(m);
      setWorkflows(w);
      setCases(c);
      setQueue(q);
      setAudit(a.slice(0, 50));
      setError(null);
    } catch (e) {
      setHealth(null);
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, [api, statusFilter, workflowFilter]);

  useEffect(() => {
    setDetail(null);
    void refresh();
  }, [refresh]);

  const openCase = useCallback(
    async (id: string, scroll = true) => {
      try {
        setDetail(await api.getCase(id));
        setError(null);
        if (scroll) {
          requestAnimationFrame(() =>
            detailRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }),
          );
        }
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e));
      }
    },
    [api],
  );

  const afterChange = useCallback(
    async (caseId: string) => {
      await refresh();
      await openCase(caseId, false);
    },
    [refresh, openCase],
  );

  return (
    <>
      <header>
        <h1>OpsFlow</h1>
        <span className="sub">
          Invoice / refund / vendor approval workflows — synthetic demo data
        </span>
        <span className="spacer" />
        <UserSwitcher identity={identity} onChange={setIdentity} health={health} />
        <button type="button" className="secondary" onClick={() => void refresh()} disabled={loading}>
          {loading ? 'Refreshing…' : 'Refresh'}
        </button>
      </header>

      <main>
        {error && (
          <div className="error-banner" role="alert">
            {error}
          </div>
        )}

        <Dashboard metrics={metrics} workflows={workflows} />

        <SubmitCase
          api={api}
          role={identity.role}
          workflows={workflows}
          onSubmitted={(created) => void afterChange(created.id)}
        />

        <ReviewQueue queue={queue} workflows={workflows} onSelect={(id) => void openCase(id)} />

        {detail && (
          <div ref={detailRef}>
            <CaseDetail
              api={api}
              role={identity.role}
              detail={detail}
              onChanged={(id) => void afterChange(id)}
            />
          </div>
        )}

        <CasesList
          cases={cases}
          workflows={workflows}
          statusFilter={statusFilter}
          workflowFilter={workflowFilter}
          selectedId={detail?.id ?? null}
          onFilterChange={(s, w) => {
            setStatusFilter(s);
            setWorkflowFilter(w);
          }}
          onSelect={(id) => void openCase(id)}
        />

        <AuditTrail audit={audit} onSelectCase={(id) => void openCase(id)} />
      </main>
    </>
  );
}
