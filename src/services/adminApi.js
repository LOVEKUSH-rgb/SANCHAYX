import { API_BASE_URL } from './api.js';

function buildAdminHeaders(adminKey, operatorLabel = '', hasJsonBody = false) {
  const headers = {
    'X-Admin-Key': String(adminKey || '').trim(),
  };
  if (operatorLabel && operatorLabel.trim()) {
    headers['X-Admin-Operator'] = operatorLabel.trim();
  }
  if (hasJsonBody) {
    headers['Content-Type'] = 'application/json';
  }
  return headers;
}

async function handleAdminResponse(res) {
  let payload = null;
  try {
    payload = await res.json();
  } catch {
    payload = null;
  }
  if (!res.ok) {
    const detail = payload?.detail || res.statusText || 'Request failed';
    const err = new Error(typeof detail === 'string' ? detail : JSON.stringify(detail));
    err.status = res.status;
    err.payload = payload;
    throw err;
  }
  return payload;
}

export async function fetchAdminCandidates(adminKey, operatorLabel = '', params = {}) {
  const query = new URLSearchParams();
  if (params.approval_status) query.append('approval_status', params.approval_status);
  if (params.review_substatus) query.append('review_substatus', params.review_substatus);
  if (params.application_status) query.append('application_status', params.application_status);
  if (params.risk_level && params.risk_level !== 'all') query.append('risk_level', params.risk_level);
  if (params.change_type && params.change_type !== 'all') query.append('change_type', params.change_type);
  if (params.target_entity_type && params.target_entity_type !== 'all') {
    query.append('target_entity_type', params.target_entity_type);
  }
  if (params.page) query.append('page', String(params.page));
  if (params.limit) query.append('limit', String(params.limit));

  const res = await fetch(`${API_BASE_URL}/api/admin/candidates?${query.toString()}`, {
    headers: buildAdminHeaders(adminKey, operatorLabel, false),
  });
  return handleAdminResponse(res);
}

export async function fetchAdminCandidateDetail(adminKey, operatorLabel = '', candidateId) {
  const res = await fetch(`${API_BASE_URL}/api/admin/candidates/${encodeURIComponent(candidateId)}`, {
    headers: buildAdminHeaders(adminKey, operatorLabel, false),
  });
  return handleAdminResponse(res);
}

export async function validateCandidateEvidence(adminKey, operatorLabel = '', candidateId) {
  const res = await fetch(
    `${API_BASE_URL}/api/admin/candidates/${encodeURIComponent(candidateId)}/validate-evidence`,
    {
      method: 'POST',
      headers: buildAdminHeaders(adminKey, operatorLabel, false),
    },
  );
  return handleAdminResponse(res);
}

export async function approveAdminCandidate(adminKey, operatorLabel = '', candidateId, body) {
  const res = await fetch(
    `${API_BASE_URL}/api/admin/candidates/${encodeURIComponent(candidateId)}/approve`,
    {
      method: 'POST',
      headers: buildAdminHeaders(adminKey, operatorLabel, true),
      body: JSON.stringify(body),
    },
  );
  return handleAdminResponse(res);
}

export async function rejectAdminCandidate(adminKey, operatorLabel = '', candidateId, body) {
  const res = await fetch(
    `${API_BASE_URL}/api/admin/candidates/${encodeURIComponent(candidateId)}/reject`,
    {
      method: 'POST',
      headers: buildAdminHeaders(adminKey, operatorLabel, true),
      body: JSON.stringify(body),
    },
  );
  return handleAdminResponse(res);
}

export async function requestMoreCandidateEvidence(adminKey, operatorLabel = '', candidateId, body) {
  const res = await fetch(
    `${API_BASE_URL}/api/admin/candidates/${encodeURIComponent(candidateId)}/request-evidence`,
    {
      method: 'POST',
      headers: buildAdminHeaders(adminKey, operatorLabel, true),
      body: JSON.stringify(body),
    },
  );
  return handleAdminResponse(res);
}

export async function supersedeAdminCandidate(adminKey, operatorLabel = '', candidateId, body) {
  const res = await fetch(
    `${API_BASE_URL}/api/admin/candidates/${encodeURIComponent(candidateId)}/supersede`,
    {
      method: 'POST',
      headers: buildAdminHeaders(adminKey, operatorLabel, true),
      body: JSON.stringify(body),
    },
  );
  return handleAdminResponse(res);
}

export async function fetchCandidateVersionHistory(adminKey, operatorLabel = '', params = {}) {
  const query = new URLSearchParams();
  if (params.scheme_id) query.append('scheme_id', params.scheme_id);
  if (params.candidate_id) query.append('candidate_id', params.candidate_id);
  if (params.limit) query.append('limit', String(params.limit));
  const res = await fetch(`${API_BASE_URL}/api/admin/candidates/history/versions?${query.toString()}`, {
    headers: buildAdminHeaders(adminKey, operatorLabel, false),
  });
  return handleAdminResponse(res);
}

export async function fetchCandidateAuditLogs(adminKey, operatorLabel = '', limit = 50) {
  const res = await fetch(`${API_BASE_URL}/api/admin/candidates/audit/logs?limit=${limit}`, {
    headers: buildAdminHeaders(adminKey, operatorLabel, false),
  });
  return handleAdminResponse(res);
}

export async function fetchIntelligenceHealth(adminKey, operatorLabel = '') {
  const res = await fetch(`${API_BASE_URL}/api/admin/intelligence/health`, {
    headers: buildAdminHeaders(adminKey, operatorLabel, false),
  });
  return handleAdminResponse(res);
}

export async function fetchIntelligenceRuns(adminKey, operatorLabel = '', limit = 15) {
  const res = await fetch(`${API_BASE_URL}/api/admin/intelligence/runs?limit=${limit}`, {
    headers: buildAdminHeaders(adminKey, operatorLabel, false),
  });
  return handleAdminResponse(res);
}

export async function fetchAdminSources(adminKey, operatorLabel = '', params = {}) {
  const query = new URLSearchParams();
  if (params.jurisdiction) query.append('jurisdiction', params.jurisdiction);
  if (params.level) query.append('level', params.level);
  if (typeof params.enabled === 'boolean') query.append('enabled', String(params.enabled));
  const qs = query.toString();
  const res = await fetch(`${API_BASE_URL}/api/admin/sources${qs ? `?${qs}` : ''}`, {
    headers: buildAdminHeaders(adminKey, operatorLabel, false),
  });
  return handleAdminResponse(res);
}

export async function checkAdminSourceAccess(adminKey, operatorLabel = '', sourceId) {
  const res = await fetch(`${API_BASE_URL}/api/admin/sources/${encodeURIComponent(sourceId)}/check-access`, {
    method: 'POST',
    headers: buildAdminHeaders(adminKey, operatorLabel, true),
    body: JSON.stringify({}),
  });
  return handleAdminResponse(res);
}

export async function updateAdminSourceAccessPolicy(adminKey, operatorLabel = '', sourceId, payload) {
  const res = await fetch(`${API_BASE_URL}/api/admin/sources/${encodeURIComponent(sourceId)}/access-policy`, {
    method: 'PATCH',
    headers: buildAdminHeaders(adminKey, operatorLabel, true),
    body: JSON.stringify(payload),
  });
  return handleAdminResponse(res);
}

export async function reconcileStaleRuns(adminKey, operatorLabel = '') {
  const res = await fetch(`${API_BASE_URL}/api/admin/intelligence/reconcile-stale-runs`, {
    method: 'POST',
    headers: buildAdminHeaders(adminKey, operatorLabel, false),
  });
  return handleAdminResponse(res);
}
