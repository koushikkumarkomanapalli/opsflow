/**
 * Typed client for the OpsFlow FastAPI backend.
 *
 * Auth (local demo): `Authorization: Bearer <tenant>-<role>-token`
 * for tenants acme/globex and roles admin/operator/reviewer/viewer.
 * Every query is tenant-scoped server-side.
 *
 * In dev/preview, Vite proxies /api and /health to http://127.0.0.1:8000
 * (see vite.config.ts), so all paths here are relative.
 */

export type Tenant = 'acme' | 'globex';
export type Role = 'admin' | 'operator' | 'reviewer' | 'viewer';

export const TENANTS: Tenant[] = ['acme', 'globex'];
export const ROLES: Role[] = ['admin', 'operator', 'reviewer', 'viewer'];

export interface Identity {
  tenant: Tenant;
  role: Role;
}

export function tokenFor({ tenant, role }: Identity): string {
  return `${tenant}-${role}-token`;
}

export interface Health {
  status: string;
  cache_backend: string;
  workflows: string[];
}

export interface WorkflowDef {
  label: string;
  description: string;
  fields: string[];
  required: string[];
  numeric_fields: string[];
  auto_approve_max_total: number | null;
  steps: string[];
}

export type ExtractedFields = Record<string, string | number | null>;

export interface OpsCase {
  id: string;
  tenant_id: string;
  workflow_type: string;
  title: string | null;
  document_text: string;
  status: string; // e.g. pending | needs_review | completed | rejected | failed
  decision: string; // e.g. pending | auto_approved | approved | rejected
  extracted: ExtractedFields;
  risk_flags: string[];
  idempotency_key: string | null;
  created_by: string | null;
  human_edited: boolean;
  created_at: string;
  updated_at: string;
}

export interface CreatedCase extends OpsCase {
  duplicate: boolean;
}

export interface CaseStep {
  id: string;
  case_id: string;
  step_name: string;
  status: string;
  attempts: number;
  output: Record<string, unknown>;
  last_error: string | null;
  updated_at: string;
}

export interface AuditEvent {
  id: string;
  tenant_id: string;
  case_id: string | null;
  actor: string;
  action: string;
  detail: Record<string, unknown>;
  created_at: string;
}

export interface CaseDetail extends OpsCase {
  steps: CaseStep[];
  audit: AuditEvent[];
}

export interface Metrics {
  tenant: string;
  total_cases: number;
  by_status: Record<string, number>;
  by_workflow: Record<string, number>;
  needs_review: number;
  completed: number;
  auto_approved: number;
  human_edited: number;
  audit_events: number;
  note: string;
}

export interface CreateCaseInput {
  workflow_type: string;
  document_text: string;
  title?: string;
  idempotency_key?: string;
  process?: boolean;
}

export type ReviewDecision = 'approve' | 'reject';

export class ApiError extends Error {
  readonly status: number;
  constructor(status: number, message: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

async function request<T>(token: string, path: string, init: RequestInit = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, {
      ...init,
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`,
        ...(init.headers ?? {}),
      },
    });
  } catch {
    throw new ApiError(0, 'Cannot reach the OpsFlow API. Is the backend running on http://127.0.0.1:8000?');
  }
  const data: unknown = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail =
      data && typeof data === 'object' && 'detail' in data
        ? String((data as { detail: unknown }).detail)
        : res.statusText;
    throw new ApiError(res.status, `${res.status}: ${detail}`);
  }
  return data as T;
}

export class OpsFlowApi {
  private readonly token: string;

  constructor(identity: Identity) {
    this.token = tokenFor(identity);
  }

  health(): Promise<Health> {
    return request<Health>(this.token, '/health');
  }

  async workflows(): Promise<Record<string, WorkflowDef>> {
    const data = await request<{ workflows: Record<string, WorkflowDef> }>(this.token, '/api/workflows');
    return data.workflows;
  }

  createCase(input: CreateCaseInput): Promise<CreatedCase> {
    return request<CreatedCase>(this.token, '/api/cases', {
      method: 'POST',
      body: JSON.stringify(input),
    });
  }

  async listCases(filters: { status?: string; workflow_type?: string } = {}): Promise<OpsCase[]> {
    const params = new URLSearchParams();
    if (filters.status) params.set('status', filters.status);
    if (filters.workflow_type) params.set('workflow_type', filters.workflow_type);
    const qs = params.toString();
    const data = await request<{ cases: OpsCase[] }>(this.token, `/api/cases${qs ? `?${qs}` : ''}`);
    return data.cases;
  }

  getCase(id: string): Promise<CaseDetail> {
    return request<CaseDetail>(this.token, `/api/cases/${encodeURIComponent(id)}`);
  }

  processCase(id: string): Promise<OpsCase> {
    return request<OpsCase>(this.token, `/api/cases/${encodeURIComponent(id)}/process`, {
      method: 'POST',
    });
  }

  reviewCase(id: string, decision: ReviewDecision, editedFields: ExtractedFields): Promise<OpsCase> {
    return request<OpsCase>(this.token, `/api/cases/${encodeURIComponent(id)}/review`, {
      method: 'POST',
      body: JSON.stringify({ decision, edited_fields: editedFields }),
    });
  }

  async reviewQueue(): Promise<OpsCase[]> {
    const data = await request<{ cases: OpsCase[] }>(this.token, '/api/review-queue');
    return data.cases;
  }

  async audit(caseId?: string): Promise<AuditEvent[]> {
    const qs = caseId ? `?case_id=${encodeURIComponent(caseId)}` : '';
    const data = await request<{ audit: AuditEvent[] }>(this.token, `/api/audit${qs}`);
    return data.audit;
  }

  metrics(): Promise<Metrics> {
    return request<Metrics>(this.token, '/api/metrics');
  }
}
