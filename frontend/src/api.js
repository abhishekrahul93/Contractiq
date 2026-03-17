/**
 * ContractIQ API Service Layer.
 *
 * Communicates with the FastAPI backend. In development, Vite proxies
 * /api requests to localhost:8000. In production (Vercel), set
 * VITE_API_URL environment variable.
 */

const BASE = import.meta.env.VITE_API_URL || '';

async function request(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...options.headers },
    ...options,
  });
  if (!res.ok) {
    const error = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(error.detail || `API Error: ${res.status}`);
  }
  return res.json();
}

// ── Contracts ─────────────────────────────────────────────

export async function listContracts(page = 1, perPage = 20) {
  return request(`/api/v1/contracts/?page=${page}&per_page=${perPage}`);
}

export async function getContract(id) {
  return request(`/api/v1/contracts/${id}`);
}

export async function uploadContract(file, customerName, contractType) {
  const form = new FormData();
  form.append('file', file);
  if (customerName) form.append('customer_name', customerName);
  if (contractType) form.append('contract_type', contractType);

  const res = await fetch(`${BASE}/api/v1/contracts/upload`, {
    method: 'POST',
    body: form,
  });
  if (!res.ok) throw new Error('Upload failed');
  return res.json();
}

// ── Alerts ────────────────────────────────────────────────

export async function listAlerts({ severity, status, alertType, limit = 50 } = {}) {
  const params = new URLSearchParams();
  if (severity) params.set('severity', severity);
  if (status) params.set('status', status);
  if (alertType) params.set('alert_type', alertType);
  params.set('limit', limit);
  return request(`/api/v1/alerts/?${params}`);
}

export async function getAlertSummary() {
  return request('/api/v1/alerts/summary');
}

export async function updateAlertStatus(id, newStatus, note) {
  const params = new URLSearchParams({ new_status: newStatus });
  if (note) params.set('resolution_note', note);
  return request(`/api/v1/alerts/${id}/status?${params}`, { method: 'PATCH' });
}

// ── Analytics ─────────────────────────────────────────────

export async function getLeakageByCategory() {
  return request('/api/v1/analytics/leakage-by-category');
}

export async function getLeakageTrend(months = 12) {
  return request(`/api/v1/analytics/leakage-trend?months=${months}`);
}

export async function getContractHealth() {
  return request('/api/v1/analytics/contract-health');
}

export async function getTopLeakageCustomers(limit = 10) {
  return request(`/api/v1/analytics/top-leakage-customers?limit=${limit}`);
}

// ── AI Explainer ──────────────────────────────────────────

export async function explainClause(clauseId, forceRefresh = false) {
  return request('/api/v1/explain/clause', {
    method: 'POST',
    body: JSON.stringify({ clause_id: clauseId, force_refresh: forceRefresh }),
  });
}

export async function askFollowUp(clauseId, question) {
  return request('/api/v1/explain/followup', {
    method: 'POST',
    body: JSON.stringify({ clause_id: clauseId, question }),
  });
}

export async function explainAllClauses(contractId, forceRefresh = false) {
  return request(`/api/v1/explain/contract/${contractId}/bulk?force_refresh=${forceRefresh}`, {
    method: 'POST',
  });
}

// ── Health ────────────────────────────────────────────────

export async function healthCheck() {
  return request('/health');
}
