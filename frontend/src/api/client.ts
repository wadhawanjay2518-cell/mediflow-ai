import type {
  AuditLogEntry,
  CopilotResponse,
  DashboardState,
  StressTestParams,
} from '../types';

const API_BASE = (import.meta.env.VITE_API_BASE as string | undefined) || '';

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${url}`, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  });
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(`API ${res.status}: ${txt}`);
  }
  return res.json() as Promise<T>;
}

export async function fetchDashboard(params: Partial<StressTestParams>): Promise<DashboardState> {
  const qs = new URLSearchParams();
  if (params.scenario) qs.set('scenario', params.scenario);
  if (params.demand_surge_pct !== undefined) qs.set('demand_surge_pct', String(params.demand_surge_pct));
  if (params.supplier_delay_days !== undefined) qs.set('supplier_delay_days', String(params.supplier_delay_days));
  if (params.closed_road !== undefined) qs.set('closed_road', params.closed_road ?? '');
  if (params.budget_cap_inr !== undefined) qs.set('budget_cap_inr', String(params.budget_cap_inr));
  return requestJson<DashboardState>(`/api/dashboard?${qs.toString()}`);
}

export async function runStressTest(params: StressTestParams): Promise<DashboardState> {
  return requestJson<DashboardState>('/api/stress-test', {
    method: 'POST',
    body: JSON.stringify(params),
  });
}

export async function submitApproval(
  scenario: string,
  payload: {
    item_type: 'transfer' | 'procurement';
    item_id: string;
    action: 'approve' | 'edit' | 'reject';
    edited_quantity?: number;
    reason_code: string;
    reviewer: string;
    notes?: string;
  }
): Promise<{ status: string; audit_entry: AuditLogEntry }> {
  return requestJson(`/api/approvals?scenario=${encodeURIComponent(scenario)}`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function fetchAuditLog(): Promise<AuditLogEntry[]> {
  const data = await requestJson<{ entries: AuditLogEntry[] }>('/api/audit-log');
  return data.entries;
}

export async function resolveAnomaly(
  anomalyId: string,
  status: 'resolved' | 'dismissed' | 'quarantined'
): Promise<void> {
  await requestJson(`/api/anomalies/${encodeURIComponent(anomalyId)}/resolve?status=${status}`, {
    method: 'POST',
  });
}

export async function askCopilot(
  question: string,
  params: StressTestParams
): Promise<CopilotResponse> {
  return requestJson<CopilotResponse>('/api/copilot', {
    method: 'POST',
    body: JSON.stringify({
      question,
      ...params,
    }),
  });
}
