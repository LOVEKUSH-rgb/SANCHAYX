import React, { useState, useCallback, useEffect } from 'react';
import {
  ShieldCheck,
  Lock,
  LogOut,
  AlertTriangle,
  CheckCircle2,
  XCircle,
  HelpCircle,
  ExternalLink,
  RefreshCw,
  History,
  FileText,
  ArrowRight,
} from 'lucide-react';
import { Navbar } from '../components/layout/Navbar';
import { Footer } from '../components/layout/Footer';
import {
  fetchAdminCandidates,
  fetchAdminCandidateDetail,
  validateCandidateEvidence,
  approveAdminCandidate,
  rejectAdminCandidate,
  requestMoreCandidateEvidence,
  supersedeAdminCandidate,
  fetchCandidateVersionHistory,
  fetchCandidateAuditLogs,
  fetchIntelligenceHealth,
  fetchIntelligenceRuns,
  fetchAdminSources,
  checkAdminSourceAccess,
  updateAdminSourceAccessPolicy,
  reconcileStaleRuns,
} from '../services/adminApi';

const PILOT_SOURCE_IDS = new Set([
  'src_in_www_nsiindia_gov_in_3bfea87eb5',
  'src_in_www_nsiindia_gov_in_5ac9937645',
]);

const PORTAL_ONLY_FIELD_PATHS = new Set([
  'extraction.needs_ocr_review',
  'extraction.status',
  'external_links_observed',
  'fees_or_charges',
  'monetary_values_review',
]);

function formatAdminError(err) {
  const status = err?.status;
  const msg = err?.message || 'Unexpected server error';
  if (status === 403) return `HTTP 403 — Admin authentication failure: ${msg}`;
  if (status === 409) return `HTTP 409 — Conflict / stale candidate: ${msg}`;
  if (status === 422) return `HTTP 422 — Validation failure: ${msg}`;
  if (status === 503) return `HTTP 503 — Transaction unavailable: ${msg}`;
  return status ? `HTTP ${status}: ${msg}` : msg;
}

function formatMetric(val) {
  return val === null || val === undefined ? 'N/A (unknown)' : String(val);
}

const QUEUE_TABS = [
  { id: 'awaiting_review', label: 'Pending Review', approval_status: 'pending_review', review_substatus: 'awaiting_review' },
  { id: 'needs_more_evidence', label: 'Needs More Evidence', approval_status: 'pending_review', review_substatus: 'needs_more_evidence' },
  { id: 'approved', label: 'Approved', approval_status: 'approved', review_substatus: null },
  { id: 'rejected', label: 'Rejected', approval_status: 'rejected', review_substatus: null },
  { id: 'superseded', label: 'Superseded', approval_status: 'superseded', review_substatus: null },
];

const RISK_STYLES = {
  critical: 'bg-red-50 text-red-700 border-red-200',
  high: 'bg-amber-50 text-amber-800 border-amber-200',
  medium: 'bg-sky-50 text-sky-800 border-sky-200',
  low: 'bg-slate-50 text-slate-700 border-slate-200',
};

function formatValue(val) {
  if (val === null || val === undefined) return 'Not set';
  if (typeof val === 'string') return val;
  try {
    return JSON.stringify(val, null, 2);
  } catch {
    return String(val);
  }
}

export const AdminReviewPage = () => {
  // Credentials remain strictly in ephemeral React state (never stored in browser storage or source)
  const [adminKeyInput, setAdminKeyInput] = useState('');
  const [operatorInput, setOperatorInput] = useState('');
  const [adminKey, setAdminKey] = useState('');
  const [operatorLabel, setOperatorLabel] = useState('');
  const [authError, setAuthError] = useState('');
  const [isUnlocked, setIsUnlocked] = useState(false);
  const [unlocking, setUnlocking] = useState(false);

  const [activeTab, setActiveTab] = useState('awaiting_review');
  const [riskFilter, setRiskFilter] = useState('all');
  const [queueData, setQueueData] = useState({ items: [], total: 0, page: 1, total_pages: 1 });
  const [queueLoading, setQueueLoading] = useState(false);

  const [selectedId, setSelectedId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const [versions, setVersions] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);
  const [opsHealth, setOpsHealth] = useState(null);
  const [opsRuns, setOpsRuns] = useState([]);
  const [pilotSources, setPilotSources] = useState([]);
  const [showOpsPanel, setShowOpsPanel] = useState(true);
  const [showPilotPanel, setShowPilotPanel] = useState(true);
  const [pilotBusyId, setPilotBusyId] = useState(null);
  const [pilotConfirmTerms, setPilotConfirmTerms] = useState({});
  const [pilotPolicyNotes, setPilotPolicyNotes] = useState({});
  const [historyView, setHistoryView] = useState('candidate'); // 'candidate' | 'versions' | 'audits'

  // Decision inputs
  const [normalizedOverride, setNormalizedOverride] = useState('');
  const [useOverrideValue, setUseOverrideValue] = useState(false);
  const [substantiveConfirmed, setSubstantiveConfirmed] = useState(false);
  const [reviewNotes, setReviewNotes] = useState('');
  const [evidenceHint, setEvidenceHint] = useState('');
  const [supersededByScheme, setSupersededByScheme] = useState('');
  const [closedDate, setClosedDate] = useState('');
  const [transitionNote, setTransitionNote] = useState('');
  const [actionBusy, setActionBusy] = useState(false);
  const [actionFeedback, setActionFeedback] = useState(null);

  const loadQueueAndHistory = useCallback(async (key, opLabel, tabId, risk, page = 1) => {
    const tab = QUEUE_TABS.find((t) => t.id === tabId) || QUEUE_TABS[0];
    setQueueLoading(true);
    try {
      const [qRes, vRes, aRes, hRes, rRes, sRes] = await Promise.all([
        fetchAdminCandidates(key, opLabel, {
          approval_status: tab.approval_status,
          review_substatus: tab.review_substatus,
          risk_level: risk,
          page,
          limit: 20,
        }),
        fetchCandidateVersionHistory(key, opLabel, { limit: 25 }),
        fetchCandidateAuditLogs(key, opLabel, 30),
        fetchIntelligenceHealth(key, opLabel),
        fetchIntelligenceRuns(key, opLabel, 10),
        fetchAdminSources(key, opLabel, { level: 'central' }),
      ]);
      setQueueData(qRes);
      setVersions(vRes || []);
      setAuditLogs(aRes || []);
      setOpsHealth(hRes || null);
      setOpsRuns(rRes?.items || []);
      const filteredPilots = (sRes || []).filter((s) => PILOT_SOURCE_IDS.has(s.source_id));
      setPilotSources(filteredPilots);
    } catch (err) {
      if (err.status === 403) {
        setIsUnlocked(false);
        setAdminKey('');
        setAuthError(formatAdminError(err));
      } else {
        setActionFeedback({ type: 'error', message: formatAdminError(err) });
      }
    } finally {
      setQueueLoading(false);
    }
  }, []);

  const loadDetail = useCallback(async (key, opLabel, cid) => {
    if (!cid) return;
    setDetailLoading(true);
    setActionFeedback(null);
    try {
      const data = await fetchAdminCandidateDetail(key, opLabel, cid);
      setDetail(data);
      const prop = data?.validation?.proposed_catalog_value ?? data?.candidate?.current_document_value;
      setNormalizedOverride(typeof prop === 'string' ? prop : JSON.stringify(prop ?? ''));
      setUseOverrideValue(false);
      setSubstantiveConfirmed(false);
      setReviewNotes('');
      setEvidenceHint('');
      setSupersededByScheme('');
      setClosedDate('');
      setTransitionNote('');
    } catch (err) {
      if (err.status === 403) {
        setIsUnlocked(false);
        setAdminKey('');
        setAuthError(formatAdminError(err));
      } else {
        setActionFeedback({ type: 'error', message: formatAdminError(err) });
      }
    } finally {
      setDetailLoading(false);
    }
  }, []);

  const handleUnlock = async (e) => {
    e.preventDefault();
    if (!adminKeyInput.trim()) {
      setAuthError('Admin key is required.');
      return;
    }
    setUnlocking(true);
    setAuthError('');
    try {
      await fetchAdminCandidates(adminKeyInput, operatorInput, { page: 1, limit: 1 });
      setAdminKey(adminKeyInput.trim());
      setOperatorLabel(operatorInput.trim());
      setAdminKeyInput('');
      setIsUnlocked(true);
    } catch (err) {
      setAuthError(formatAdminError(err));
    } finally {
      setUnlocking(false);
    }
  };

  const handleLockSession = () => {
    setIsUnlocked(false);
    setAdminKey('');
    setAdminKeyInput('');
    setOperatorLabel('');
    setDetail(null);
    setSelectedId(null);
    setActionFeedback(null);
  };

  useEffect(() => {
    if (isUnlocked && adminKey) {
      loadQueueAndHistory(adminKey, operatorLabel, activeTab, riskFilter, 1);
    }
  }, [isUnlocked, adminKey, operatorLabel, activeTab, riskFilter, loadQueueAndHistory]);

  useEffect(() => {
    if (isUnlocked && adminKey && selectedId) {
      loadDetail(adminKey, operatorLabel, selectedId);
    }
  }, [isUnlocked, adminKey, operatorLabel, selectedId, loadDetail]);

  const parseOverrideInput = () => {
    const raw = normalizedOverride.trim();
    if (raw.startsWith('{') || raw.startsWith('[')) {
      try {
        return JSON.parse(raw);
      } catch {
        return raw;
      }
    }
    return raw;
  };

  const runDecisionAction = async (kind) => {
    if (!detail?.candidate) return;
    const cid = detail.candidate.candidate_id;
    const notes = reviewNotes.trim();
    if (kind !== 'validate' && notes.length < 5) {
      setActionFeedback({ type: 'error', message: 'Please enter meaningful review notes (>= 5 characters).' });
      return;
    }
    if ((kind === 'approve' || kind === 'acknowledge') && !substantiveConfirmed) {
      setActionFeedback({
        type: 'error',
        message: 'Check the explicit substantive human confirmation box before approving.',
      });
      return;
    }

    setActionBusy(true);
    setActionFeedback(null);
    try {
      if (kind === 'validate') {
        await validateCandidateEvidence(adminKey, operatorLabel, cid);
        setActionFeedback({ type: 'success', message: 'Technical provenance validation updated.' });
      } else if (kind === 'approve' || kind === 'acknowledge') {
        await approveAdminCandidate(adminKey, operatorLabel, cid, {
          substantive_review_confirmed: true,
          review_notes: notes,
          approved_value: useOverrideValue ? parseOverrideInput() : null,
          expected_review_version: detail.candidate.review_version ?? 0,
          expected_catalog_value_supplied: Boolean(detail.candidate.scheme_id),
          expected_catalog_value: detail.live_catalog_field_value,
          superseded_by: supersededByScheme.trim() || null,
          closed_date: closedDate.trim() || null,
          transition_note: transitionNote.trim() || null,
          acknowledge_portal_only: kind === 'acknowledge',
        });
        setActionFeedback({
          type: 'success',
          message: kind === 'acknowledge'
            ? 'Portal candidate acknowledged cleanly (no catalog mutation).'
            : 'Candidate approved and applied with SchemeVersion archival.',
        });
      } else if (kind === 'reject') {
        await rejectAdminCandidate(adminKey, operatorLabel, cid, {
          review_notes: notes,
          expected_review_version: detail.candidate.review_version ?? 0,
        });
        setActionFeedback({ type: 'success', message: 'Candidate rejected without modifying catalog data.' });
      } else if (kind === 'request_evidence') {
        await requestMoreCandidateEvidence(adminKey, operatorLabel, cid, {
          review_notes: notes,
          requested_evidence_hint: evidenceHint.trim() || null,
          expected_review_version: detail.candidate.review_version ?? 0,
        });
        setActionFeedback({ type: 'success', message: 'Candidate moved to Needs More Evidence.' });
      } else if (kind === 'supersede') {
        await supersedeAdminCandidate(adminKey, operatorLabel, cid, {
          review_notes: notes,
          expected_review_version: detail.candidate.review_version ?? 0,
        });
        setActionFeedback({ type: 'success', message: 'Candidate marked superseded.' });
      }
      await loadDetail(adminKey, operatorLabel, cid);
      await loadQueueAndHistory(adminKey, operatorLabel, activeTab, riskFilter, queueData.page || 1);
    } catch (err) {
      if (err.status === 403) {
        setIsUnlocked(false);
        setAdminKey('');
        setAuthError(formatAdminError(err));
      } else {
        setActionFeedback({
          type: 'error',
          message: formatAdminError(err),
        });
      }
    } finally {
      setActionBusy(false);
    }
  };

  const handlePilotPreflight = async (sourceId) => {
    setPilotBusyId(sourceId);
    setActionFeedback(null);
    try {
      const res = await checkAdminSourceAccess(adminKey, operatorLabel, sourceId);
      const pf = res?.preflight || {};
      setActionFeedback({
        type: pf.technical_accessible ? 'success' : 'error',
        message: `Pre-flight check finished for ${sourceId}: accessible=${String(pf.technical_accessible)}, robots=${String(pf.robots_allowed)}, recommended=${pf.recommended_collection_method || 'manual_only'} (still disabled until explicit approval).`,
      });
      await loadQueueAndHistory(adminKey, operatorLabel, activeTab, riskFilter, queueData.page || 1);
    } catch (err) {
      if (err.status === 403) {
        setIsUnlocked(false);
        setAdminKey('');
        setAuthError(formatAdminError(err));
      } else {
        setActionFeedback({ type: 'error', message: formatAdminError(err) });
      }
    } finally {
      setPilotBusyId(null);
    }
  };

  const handlePilotPolicyTransition = async (src, enableCollection) => {
    const sid = src.source_id;
    const notes = (pilotPolicyNotes[sid] || '').trim();
    if (notes.length < 5) {
      setActionFeedback({ type: 'error', message: 'Enter operator policy notes (>= 5 characters) before updating source policy.' });
      return;
    }
    if (enableCollection && !pilotConfirmTerms[sid]) {
      setActionFeedback({
        type: 'error',
        message: 'Confirm human review of official domain, robots.txt, HTML suitability, mapping, and terms before approving.',
      });
      return;
    }

    const recMethod = src.last_access_check?.recommended_collection_method || 'manual_only';
    const minDelay = Math.max(5, Math.ceil(Number(src.last_access_check?.crawl_delay_seconds || 5)));

    setPilotBusyId(sid);
    setActionFeedback(null);
    try {
      await updateAdminSourceAccessPolicy(adminKey, operatorLabel, sid, {
        verification_state: enableCollection ? 'approved_for_collection' : 'pending_access_check',
        collection_method: enableCollection ? recMethod : 'manual_only',
        crawl_allowed: Boolean(enableCollection),
        min_delay_seconds: minDelay,
        requires_agreement: false,
        terms_reviewed: Boolean(enableCollection),
        enabled: Boolean(enableCollection),
        notes,
      });
      setActionFeedback({
        type: 'success',
        message: enableCollection
          ? `Approved ${sid} for bounded ${recMethod} collection (server-attributed & audited).`
          : `Returned ${sid} to disabled manual_only gate.`,
      });
      await loadQueueAndHistory(adminKey, operatorLabel, activeTab, riskFilter, queueData.page || 1);
    } catch (err) {
      if (err.status === 403) {
        setIsUnlocked(false);
        setAdminKey('');
        setAuthError(formatAdminError(err));
      } else {
        setActionFeedback({ type: 'error', message: formatAdminError(err) });
      }
    } finally {
      setPilotBusyId(null);
    }
  };

  const handleReconcileStaleRuns = async () => {
    setPilotBusyId('__reconcile__');
    setActionFeedback(null);
    try {
      const res = await reconcileStaleRuns(adminKey, operatorLabel);
      setActionFeedback({
        type: 'success',
        message: `Stale collector run reconciliation complete (reconciled=${res?.reconciled_count ?? 0}).`,
      });
      await loadQueueAndHistory(adminKey, operatorLabel, activeTab, riskFilter, queueData.page || 1);
    } catch (err) {
      setActionFeedback({ type: 'error', message: formatAdminError(err) });
    } finally {
      setPilotBusyId(null);
    }
  };

  const cand = detail?.candidate;
  const val = detail?.validation;
  const isPending = cand?.approval_status === 'pending_review';
  const fieldPath = String(cand?.field_path || '');
  const isPortalOnly = Boolean(
    cand &&
      (cand.target_entity_type === 'portal_source' ||
        !cand.scheme_id ||
        PORTAL_ONLY_FIELD_PATHS.has(fieldPath) ||
        fieldPath.endsWith('_unpaired_review')),
  );
  const isMappedCatalogBlocked = Boolean(
    !isPortalOnly &&
      val &&
      (!val.technical_provenance_valid ||
        !val.catalog_mutation_allowed ||
        val.stale_detected ||
        val.newer_snapshot_conflict),
  );

  return (
    <div className="min-h-screen bg-[#F8FAF8] text-[#202B26] flex flex-col">
      <Navbar />
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 mb-6">
          <div>
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-[#E7F1EB] text-[#176B50] text-xs font-semibold mb-2">
              <ShieldCheck className="w-3.5 h-3.5" />
              Stage 2C Governance Console (Human Review Only)
            </div>
            <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-[#202B26]">
              Government Data Human Review Queue
            </h1>
            <p className="text-sm text-[#66736C] mt-1">
              Inspect evidence provenance, validate against live catalog records, and authorize controlled updates.
            </p>
          </div>
          {isUnlocked && (
            <button
              type="button"
              onClick={handleLockSession}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-xl border border-[#E7ECE8] bg-white hover:bg-[#FAFAFC] text-sm font-medium text-[#202B26]"
            >
              <LogOut className="w-4 h-4 text-[#66736C]" />
              Lock Session
            </button>
          )}
        </div>

        {!isUnlocked ? (
          <div className="max-w-md mx-auto bg-white border border-[#E7ECE8] rounded-2xl p-6 shadow-sm mt-8">
            <div className="flex items-center gap-2 text-[#176B50] font-semibold mb-2">
              <Lock className="w-4 h-4" />
              Admin Authentication Required
            </div>
            <p className="text-xs text-[#66736C] mb-4">
              Enter your server-configured admin key to unlock candidate review. Keys stay in volatile memory only and are never saved to browser storage.
            </p>
            <form onSubmit={handleUnlock} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-[#202B26] mb-1">X-Admin-Key</label>
                <input
                  type="password"
                  value={adminKeyInput}
                  onChange={(e) => setAdminKeyInput(e.target.value)}
                  placeholder="Enter ADMIN_API_KEY"
                  className="w-full px-3 py-2 rounded-xl border border-[#E7ECE8] bg-[#FAFAFC] text-sm focus:outline-none focus:ring-2 focus:ring-[#176B50]"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#202B26] mb-1">
                  Operator Label (optional advisory note)
                </label>
                <input
                  type="text"
                  value={operatorInput}
                  onChange={(e) => setOperatorInput(e.target.value)}
                  placeholder="e.g. Policy Desk Reviewer"
                  className="w-full px-3 py-2 rounded-xl border border-[#E7ECE8] bg-[#FAFAFC] text-sm focus:outline-none focus:ring-2 focus:ring-[#176B50]"
                />
              </div>
              {authError && (
                <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700">
                  {authError}
                </div>
              )}
              <button
                type="submit"
                disabled={unlocking}
                className="w-full py-2.5 rounded-xl bg-[#176B50] hover:bg-[#125540] text-white text-sm font-semibold transition-colors disabled:opacity-60"
              >
                {unlocking ? 'Verifying...' : 'Unlock Review Console'}
              </button>
            </form>
          </div>
        ) : (
          <div className="space-y-6">
            {/* Top-Level Operational Error / Status Feedback Banner */}
            {actionFeedback && (
              <div
                role="alert"
                className={`p-3.5 rounded-2xl text-xs border flex items-center justify-between gap-3 ${
                  actionFeedback.type === 'success'
                    ? 'bg-[#E7F1EB] border-[#176B50]/30 text-[#176B50]'
                    : 'bg-red-50 border-red-200 text-red-700'
                }`}
              >
                <span className="font-medium">{actionFeedback.message}</span>
                <button
                  type="button"
                  onClick={() => setActionFeedback(null)}
                  className="text-[11px] font-semibold underline shrink-0"
                >
                  Dismiss
                </button>
              </div>
            )}

            {/* Compact Read-Only Operations Summary Panel */}
            <div className="bg-white border border-[#E7ECE8] rounded-2xl p-4">
              <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-[#202B26]">
                  <ShieldCheck className="w-4 h-4 text-[#176B50]" />
                  Operations Summary (Read-Only Telemetry)
                </div>
                <button
                  type="button"
                  onClick={() => setShowOpsPanel((prev) => !prev)}
                  className="text-xs font-semibold text-[#176B50] hover:underline"
                >
                  {showOpsPanel ? 'Hide Summary' : 'Show Summary'}
                </button>
              </div>
              {showOpsPanel && (
                opsHealth ? (
                  <div className="space-y-3">
                    <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5 text-xs">
                      <div className="p-2.5 rounded-xl bg-[#FAFAFC] border border-[#E7ECE8]">
                        <div className="text-[11px] text-[#66736C]">Sources (Enabled / Dis.)</div>
                        <div className="font-bold text-[#202B26] mt-0.5">
                          {formatMetric(opsHealth.collection?.enabled_sources_count)} / {formatMetric(opsHealth.collection?.disabled_sources_count)}
                        </div>
                      </div>
                      <div className="p-2.5 rounded-xl bg-[#FAFAFC] border border-[#E7ECE8]">
                        <div className="text-[11px] text-[#66736C]">Latest Collector Run</div>
                        <div className="font-bold text-[#202B26] mt-0.5 truncate">
                          {opsHealth.collection?.last_run_status || 'None yet'}
                        </div>
                        <div className="text-[10px] text-[#66736C]">
                          Running: {formatMetric(opsHealth.collection?.running_jobs_count)} • Int/Fail: {formatMetric((opsHealth.collection?.interrupted_runs_count ?? 0) + (opsHealth.collection?.failed_runs_count ?? 0))}
                        </div>
                      </div>
                      <div className="p-2.5 rounded-xl bg-[#FAFAFC] border border-[#E7ECE8]">
                        <div className="text-[11px] text-[#66736C]">429 / Backoff Sources</div>
                        <div className="font-bold text-[#202B26] mt-0.5">
                          {formatMetric(opsHealth.collection?.http_429_sources_count)} / {formatMetric(opsHealth.collection?.backed_off_sources_count)}
                        </div>
                        <div className="text-[10px] text-[#66736C]">
                          Degraded: {formatMetric(opsHealth.collection?.degraded_sources_count)}
                        </div>
                      </div>
                      <div className="p-2.5 rounded-xl bg-[#FAFAFC] border border-[#E7ECE8]">
                        <div className="text-[11px] text-[#66736C]">Snapshots / OCR / Miss.</div>
                        <div className="font-bold text-[#202B26] mt-0.5">
                          {formatMetric(opsHealth.documents?.snapshots_total)} / {formatMetric(opsHealth.documents?.ocr_review_required_count)} / {formatMetric(opsHealth.documents?.missing_artifact_warnings)}
                        </div>
                        <div className="text-[10px] text-[#66736C]">
                          Extract OK/Fail: {formatMetric(opsHealth.documents?.extraction_successes)}/{formatMetric(opsHealth.documents?.extraction_failures)}
                        </div>
                      </div>
                      <div className="p-2.5 rounded-xl bg-[#FAFAFC] border border-[#E7ECE8]">
                        <div className="text-[11px] text-[#66736C]">Pending / Evidence / Rec.</div>
                        <div className="font-bold text-[#176B50] mt-0.5">
                          {formatMetric(opsHealth.candidate_workflow?.pending_review_count)} / {formatMetric(opsHealth.candidate_workflow?.needs_more_evidence_count)} / {formatMetric(opsHealth.candidate_workflow?.failed_application_recovery_count)}
                        </div>
                        <div className="text-[10px] text-[#66736C]">
                          Versions: {formatMetric(opsHealth.candidate_workflow?.versions_total)}
                        </div>
                      </div>
                      <div className={`p-2.5 rounded-xl border ${
                        opsHealth.system_readiness?.transaction_supported
                          ? 'bg-[#E7F1EB]/60 border-[#176B50]/25'
                          : 'bg-amber-50 border-amber-200'
                      }`}>
                        <div className="text-[11px] text-[#66736C]">Mongo Transactions</div>
                        <div className="font-bold text-[#202B26] mt-0.5">
                          {opsHealth.system_readiness?.transaction_supported ? 'Ready (Replica Set)' : 'Unavailable / Fallback'}
                        </div>
                        <div className="text-[10px] text-[#66736C] truncate" title={opsHealth.system_readiness?.transaction_reason || ''}>
                          {opsHealth.system_readiness?.mongodb_active ? 'Mongo Connected' : 'In-Memory Mode'}
                        </div>
                      </div>
                    </div>
                    <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#66736C]">
                      <span>
                        {opsRuns.length > 0
                          ? `Recent runs: ${opsRuns.slice(0, 3).map((r) => `${r.run_id} (${r.status})`).join(' • ')}`
                          : 'No collector runs recorded yet.'}
                        {' '}• Active locks: {formatMetric(opsHealth.collection?.active_locks?.length ?? 0)}
                      </span>
                      <button
                        type="button"
                        onClick={handleReconcileStaleRuns}
                        disabled={pilotBusyId === '__reconcile__'}
                        className="px-2.5 py-1 rounded-lg border border-[#E7ECE8] bg-[#FAFAFC] hover:bg-white text-[11px] font-semibold text-[#202B26] disabled:opacity-50"
                      >
                        {pilotBusyId === '__reconcile__' ? 'Reconciling...' : 'Reconcile Stale Runs'}
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className="text-xs text-[#66736C]">Operations health metrics unavailable.</div>
                )
              )}
            </div>

            {/* Controlled Pilot Source Pre-Flight & Human Policy Gate (PPF & SSY only) */}
            <div className="bg-white border border-[#E7ECE8] rounded-2xl p-4">
              <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-[#202B26]">
                  <Lock className="w-4 h-4 text-[#176B50]" />
                  Controlled Pilot Source Gate (PPF &amp; SSY Only)
                </div>
                <button
                  type="button"
                  onClick={() => setShowPilotPanel((prev) => !prev)}
                  className="text-xs font-semibold text-[#176B50] hover:underline"
                >
                  {showPilotPanel ? 'Hide Pilot Gate' : 'Show Pilot Gate'}
                </button>
              </div>
              {showPilotPanel && (
                pilotSources.length === 0 ? (
                  <div className="text-xs text-[#66736C]">No PPF/SSY pilot sources loaded in current registry view.</div>
                ) : (
                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                    {pilotSources.map((src) => {
                      const sid = src.source_id;
                      const pf = src.last_access_check || null;
                      const isBusy = pilotBusyId === sid;
                      const canApproveMethod = pf && pf.recommended_collection_method && pf.recommended_collection_method !== 'manual_only';
                      return (
                        <div key={sid} className="p-3.5 rounded-xl bg-[#FAFAFC] border border-[#E7ECE8] space-y-2.5 text-xs">
                          <div className="flex items-start justify-between gap-2">
                            <div>
                              <div className="font-bold text-[#202B26]">{src.source_name || sid}</div>
                              <div className="text-[11px] font-mono text-[#66736C] break-all">{sid}</div>
                              <div className="text-[11px] text-[#66736C]">
                                Mapped scheme: <span className="font-mono font-semibold">{(src.associated_scheme_ids || []).join(', ') || 'None'}</span>
                              </div>
                            </div>
                            <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase border ${
                              src.enabled ? 'bg-[#E7F1EB] text-[#176B50] border-[#176B50]/30' : 'bg-amber-50 text-amber-800 border-amber-200'
                            }`}>
                              {src.enabled ? 'Enabled' : 'Disabled'}
                            </span>
                          </div>
                          <div className="text-[11px] text-[#66736C] break-all">
                            URL: <span className="font-mono">{src.source_url}</span>
                          </div>
                          <div className="text-[11px] text-[#66736C]">
                            State: <strong>{src.access_policy?.verification_state || 'pending_access_check'}</strong> • Method:{' '}
                            <strong>{src.collection_method || 'manual_only'}</strong> • Last HTTP: <strong>{src.last_http_status ?? 'N/A'}</strong>
                          </div>
                          {pf && (
                            <div className="p-2 rounded-lg bg-white border border-[#E7ECE8] text-[11px] space-y-0.5">
                              <div>
                                Pre-Flight ({pf.checked_at}): accessible=<strong>{String(pf.technical_accessible)}</strong>,
                                {' '}domain=<strong>{String(pf.official_domain_valid)}</strong>,
                                {' '}robots=<strong>{String(pf.robots_allowed)}</strong>
                              </div>
                              <div>
                                Content-Type: <strong>{pf.content_type || 'unknown'}</strong> • SPA shell: <strong>{String(pf.likely_js_spa_shell)}</strong> • Recommended: <strong>{pf.recommended_collection_method}</strong>
                              </div>
                            </div>
                          )}
                          <div className="flex flex-wrap gap-2">
                            <button
                              type="button"
                              onClick={() => handlePilotPreflight(sid)}
                              disabled={isBusy}
                              className="px-3 py-1.5 rounded-lg border border-[#176B50] text-[#176B50] hover:bg-[#E7F1EB] font-semibold disabled:opacity-50"
                            >
                              {isBusy ? 'Checking...' : 'Run Read-Only Pre-Flight'}
                            </button>
                            {src.enabled && (
                              <button
                                type="button"
                                onClick={() => handlePilotPolicyTransition(src, false)}
                                disabled={isBusy}
                                className="px-3 py-1.5 rounded-lg border border-red-300 text-red-700 hover:bg-red-50 font-semibold disabled:opacity-50"
                              >
                                Disable / Revert to manual_only
                              </button>
                            )}
                          </div>
                          {!src.enabled && (
                            <div className="pt-2 border-t border-[#E7ECE8] space-y-2">
                              <input
                                type="text"
                                value={pilotPolicyNotes[sid] || ''}
                                onChange={(e) => setPilotPolicyNotes((prev) => ({ ...prev, [sid]: e.target.value }))}
                                placeholder="Policy review notes (min 5 chars, terms & mapping verified)"
                                className="w-full px-2.5 py-1.5 rounded-lg border border-[#E7ECE8] bg-white text-[11px]"
                              />
                              <label className="flex items-start gap-2 text-[11px] text-[#202B26] cursor-pointer">
                                <input
                                  type="checkbox"
                                  checked={Boolean(pilotConfirmTerms[sid])}
                                  onChange={(e) => setPilotConfirmTerms((prev) => ({ ...prev, [sid]: e.target.checked }))}
                                  className="mt-0.5"
                                />
                                <span>I verified official domain, robots.txt, HTML suitability, scheme mapping, and terms.</span>
                              </label>
                              <button
                                type="button"
                                onClick={() => handlePilotPolicyTransition(src, true)}
                                disabled={isBusy || !canApproveMethod}
                                className="px-3 py-1.5 rounded-lg bg-[#176B50] text-white font-semibold hover:bg-[#125540] disabled:opacity-50"
                              >
                                Approve Source Policy ({pf?.recommended_collection_method || 'run pre-flight first'})
                              </button>
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )
              )}
            </div>

            {/* Queue Controls */}
            <div className="bg-white border border-[#E7ECE8] rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap gap-2">
                {QUEUE_TABS.map((tab) => (
                  <button
                    key={tab.id}
                    type="button"
                    onClick={() => setActiveTab(tab.id)}
                    className={`px-3.5 py-1.5 rounded-xl text-xs font-semibold transition-colors ${
                      activeTab === tab.id
                        ? 'bg-[#176B50] text-white'
                        : 'bg-[#FAFAFC] text-[#66736C] border border-[#E7ECE8] hover:text-[#202B26]'
                    }`}
                  >
                    {tab.label}
                  </button>
                ))}
              </div>
              <div className="flex items-center gap-2">
                <select
                  value={riskFilter}
                  onChange={(e) => setRiskFilter(e.target.value)}
                  className="px-3 py-1.5 rounded-xl border border-[#E7ECE8] bg-[#FAFAFC] text-xs font-medium"
                >
                  <option value="all">All Risk Levels</option>
                  <option value="critical">Critical Risk</option>
                  <option value="high">High Risk</option>
                  <option value="medium">Medium Risk</option>
                  <option value="low">Low Risk</option>
                </select>
                <button
                  type="button"
                  onClick={() => loadQueueAndHistory(adminKey, operatorLabel, activeTab, riskFilter, queueData.page || 1)}
                  className="p-2 rounded-xl border border-[#E7ECE8] hover:bg-[#FAFAFC] text-[#66736C]"
                  title="Refresh Queue"
                >
                  <RefreshCw className="w-4 h-4" />
                </button>
              </div>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
              {/* Left Queue Column */}
              <div className="lg:col-span-5 bg-white border border-[#E7ECE8] rounded-2xl overflow-hidden flex flex-col">
                <div className="px-4 py-3 border-b border-[#E7ECE8] bg-[#FAFAFC] flex items-center justify-between">
                  <span className="text-xs font-bold uppercase tracking-wider text-[#66736C]">
                    Candidates ({queueData.total || 0})
                  </span>
                  <div className="flex gap-1">
                    {['candidate', 'versions', 'audits'].map((hv) => (
                      <button
                        key={hv}
                        type="button"
                        onClick={() => setHistoryView(hv)}
                        className={`px-2 py-1 rounded-lg text-[11px] font-semibold ${
                          historyView === hv ? 'bg-[#E7F1EB] text-[#176B50]' : 'text-[#66736C]'
                        }`}
                      >
                        {hv === 'candidate' ? 'Queue' : hv === 'versions' ? 'Versions' : 'Audits'}
                      </button>
                    ))}
                  </div>
                </div>

                {historyView === 'versions' ? (
                  <div className="divide-y divide-[#E7ECE8] max-h-[640px] overflow-y-auto">
                    {versions.length === 0 ? (
                      <p className="p-6 text-xs text-[#66736C]">No SchemeVersion records archived yet.</p>
                    ) : (
                      versions.map((v) => (
                        <div key={v.version_id} className="p-4 text-xs space-y-1">
                          <div className="flex items-center justify-between font-semibold">
                            <span>{v.scheme_id} (v{v.version_number})</span>
                            <span className="text-[#176B50]">{v.changed_field_path}</span>
                          </div>
                          <div className="text-[#66736C]">
                            Reviewer: {v.reviewed_by} {v.operator_label ? `(${v.operator_label})` : ''}
                          </div>
                          <div className="text-[#202B26] truncate">Note: {v.review_notes}</div>
                        </div>
                      ))
                    )}
                  </div>
                ) : historyView === 'audits' ? (
                  <div className="divide-y divide-[#E7ECE8] max-h-[640px] overflow-y-auto">
                    {auditLogs.length === 0 ? (
                      <p className="p-6 text-xs text-[#66736C]">No Stage 2C audit events yet.</p>
                    ) : (
                      auditLogs.map((a) => (
                        <div key={a.audit_id} className="p-4 text-xs space-y-1">
                          <div className="flex items-center justify-between font-semibold">
                            <span>{a.action}</span>
                            <span className="text-[#66736C]">{a.target_id}</span>
                          </div>
                          <div className="text-[#66736C]">
                            Attribution: {a.change_summary?.reviewed_by || a.actor_type}
                          </div>
                          <div className="text-[11px] text-[#66736C]">{a.timestamp}</div>
                        </div>
                      ))
                    )}
                  </div>
                ) : queueLoading ? (
                  <div className="p-8 text-center text-xs text-[#66736C]">Loading candidates...</div>
                ) : queueData.items?.length === 0 ? (
                  <div className="p-8 text-center text-xs text-[#66736C]">
                    No candidates match this queue filter.
                  </div>
                ) : (
                  <div className="divide-y divide-[#E7ECE8] max-h-[640px] overflow-y-auto">
                    {queueData.items.map((item) => (
                      <button
                        key={item.candidate_id}
                        type="button"
                        onClick={() => setSelectedId(item.candidate_id)}
                        className={`w-full text-left p-4 hover:bg-[#FAFAFC] transition-colors ${
                          selectedId === item.candidate_id ? 'bg-[#E7F1EB]/50' : ''
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2 mb-1">
                          <span className="text-xs font-bold text-[#202B26] truncate">
                            {item.scheme_id || `Portal (${item.source_id})`}
                          </span>
                          <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase border ${RISK_STYLES[item.risk_level] || RISK_STYLES.medium}`}>
                            {item.risk_level}
                          </span>
                        </div>
                        <div className="text-xs text-[#176B50] font-medium mb-1">
                          {item.change_type} • {item.field_path}
                        </div>
                        <div className="text-[11px] text-[#66736C] flex items-center justify-between">
                          <span>Status: {item.review_substatus || item.approval_status}</span>
                          <span>App: {item.application_status}</span>
                        </div>
                      </button>
                    ))}
                  </div>
                )}
              </div>

              {/* Right Detail & Review Column */}
              <div className="lg:col-span-7 bg-white border border-[#E7ECE8] rounded-2xl p-6">
                {!selectedId ? (
                  <div className="h-full min-h-[360px] flex flex-col items-center justify-center text-center text-[#66736C]">
                    <FileText className="w-8 h-8 mb-2 text-[#176B50]" />
                    <p className="text-sm font-semibold text-[#202B26]">Select a candidate to inspect evidence</p>
                    <p className="text-xs max-w-sm mt-1">
                      Review source provenance, live catalog values, and document excerpts before approving or rejecting.
                    </p>
                  </div>
                ) : detailLoading || !cand ? (
                  <div className="p-8 text-center text-xs text-[#66736C]">Loading candidate details...</div>
                ) : (
                  <div className="space-y-5">
                    <div className="flex flex-wrap items-start justify-between gap-3 pb-4 border-b border-[#E7ECE8]">
                      <div>
                        <div className="text-xs text-[#66736C]">{cand.candidate_id}</div>
                        <h2 className="text-lg font-bold text-[#202B26]">
                          {cand.scheme_id || cand.source_id} — {cand.change_type}
                        </h2>
                        <div className="flex flex-wrap gap-2 mt-2 text-xs">
                          <span className="px-2.5 py-0.5 rounded-full bg-[#E7F1EB] text-[#176B50] font-semibold">
                            Decision: {cand.approval_status} ({cand.review_substatus})
                          </span>
                          <span className="px-2.5 py-0.5 rounded-full bg-[#FAFAFC] border border-[#E7ECE8] text-[#202B26] font-medium">
                            Application: {cand.application_status}
                          </span>
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() => runDecisionAction('validate')}
                        disabled={actionBusy}
                        className="px-3 py-1.5 rounded-xl border border-[#176B50] text-[#176B50] hover:bg-[#E7F1EB] text-xs font-semibold"
                      >
                        Re-run Technical Provenance Check
                      </button>
                    </div>

                    {/* Technical Validation Banner */}
                    {val && (
                      <div className={`p-4 rounded-xl border text-xs space-y-2 ${
                        val.technical_provenance_valid ? 'bg-[#FAFAFC] border-[#E7ECE8]' : 'bg-red-50 border-red-200'
                      }`}>
                        <div className="flex items-center justify-between font-semibold">
                          <span>
                            Technical Provenance: {val.technical_provenance_valid ? 'Verified Links & Hashes' : 'Blocking Issues Detected'}
                          </span>
                          <span className="text-[11px] text-[#66736C]">
                            {(cand.target_entity_type === 'portal_source' || !val.catalog_mutation_allowed)
                              ? 'Catalog mutation disabled'
                              : 'Allowed target mapping'}
                          </span>
                        </div>
                        <p className="text-[11px] text-[#66736C]">{val.provenance_summary_note}</p>
                        {val.blocking_issues?.length > 0 && (
                          <ul className="list-disc pl-4 text-red-700 space-y-0.5">
                            {val.blocking_issues.map((issue, idx) => <li key={idx}>{issue}</li>)}
                          </ul>
                        )}
                        {val.review_warnings?.length > 0 && (
                          <div className="pt-1 text-amber-800">
                            <span className="font-semibold">Warnings:</span> {val.review_warnings.join(', ')}
                          </div>
                        )}
                      </div>
                    )}

                    {/* Before / Live / Proposed Comparison */}
                    <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
                      <div className="p-3 rounded-xl bg-[#FAFAFC] border border-[#E7ECE8]">
                        <div className="font-semibold text-[#66736C] mb-1">Live Catalog Value</div>
                        <pre className="whitespace-pre-wrap break-words font-sans text-[#202B26]">
                          {formatValue(detail.live_catalog_field_value)}
                        </pre>
                      </div>
                      <div className="p-3 rounded-xl bg-[#FAFAFC] border border-[#E7ECE8]">
                        <div className="font-semibold text-[#66736C] mb-1">Previous Doc Value</div>
                        <pre className="whitespace-pre-wrap break-words font-sans text-[#202B26]">
                          {formatValue(cand.previous_document_value)}
                        </pre>
                      </div>
                      <div className="p-3 rounded-xl bg-[#E7F1EB]/60 border border-[#176B50]/20">
                        <div className="font-semibold text-[#176B50] mb-1 flex items-center gap-1">
                          <ArrowRight className="w-3.5 h-3.5" /> Proposed Doc Value
                        </div>
                        <pre className="whitespace-pre-wrap break-words font-sans text-[#202B26]">
                          {formatValue(cand.current_document_value)}
                        </pre>
                      </div>
                    </div>

                    {/* Evidence & Provenance */}
                    <div className="space-y-2">
                      <h3 className="text-xs font-bold uppercase tracking-wider text-[#66736C]">
                        Source Provenance & Evidence Excerpts
                      </h3>
                      {(cand.evidence_spans || []).map((sp, i) => (
                        <div key={i} className="p-3.5 rounded-xl border border-[#E7ECE8] bg-[#FAFAFC] text-xs space-y-1.5">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-semibold text-[#202B26]">
                              Snapshot: {sp.snapshot_id} {sp.page_number ? `• Page ${sp.page_number}` : ''} {sp.section_heading ? `• ${sp.section_heading}` : ''}
                            </span>
                            <a
                              href={sp.final_url || sp.source_url}
                              target="_blank"
                              rel="noreferrer"
                              className="inline-flex items-center gap-1 text-[#176B50] font-semibold hover:underline"
                            >
                              Official Source <ExternalLink className="w-3 h-3" />
                            </a>
                          </div>
                          <div className="text-[11px] font-mono text-[#66736C] truncate">
                            SHA-256: {sp.sha256_hash} • Extraction: {sp.extraction_id}
                          </div>
                          <div className="p-2.5 rounded-lg bg-white border border-[#E7ECE8] text-[#202B26]">
                            "{sp.excerpt}"
                          </div>
                          {sp.previous_excerpt && (
                            <div className="text-[11px] text-[#66736C]">
                              Prior excerpt: "{sp.previous_excerpt}"
                            </div>
                          )}
                        </div>
                      ))}
                    </div>

                    {/* Review Controls */}
                    {isPending ? (
                      <div className="pt-4 border-t border-[#E7ECE8] space-y-4">
                        {!isPortalOnly && (
                          <div className="space-y-2">
                            <label className="flex items-center gap-2 text-xs font-semibold text-[#202B26]">
                              <input
                                type="checkbox"
                                checked={useOverrideValue}
                                onChange={(e) => setUseOverrideValue(e.target.checked)}
                              />
                              Provide curated/normalized catalog value (recommended for descriptive text/amounts)
                            </label>
                            {useOverrideValue && (
                              <input
                                type="text"
                                value={normalizedOverride}
                                onChange={(e) => setNormalizedOverride(e.target.value)}
                                className="w-full px-3 py-2 rounded-xl border border-[#E7ECE8] bg-[#FAFAFC] text-xs"
                                placeholder="Normalized catalog value (or JSON object)"
                              />
                            )}
                          </div>
                        )}

                        {cand.change_type === 'lifecycle_status' && (
                          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                            <input
                              type="text"
                              value={supersededByScheme}
                              onChange={(e) => setSupersededByScheme(e.target.value)}
                              placeholder="superseded_by scheme_id (optional)"
                              className="px-3 py-2 rounded-xl border border-[#E7ECE8] text-xs"
                            />
                            <input
                              type="text"
                              value={closedDate}
                              onChange={(e) => setClosedDate(e.target.value)}
                              placeholder="closed_date YYYY-MM-DD"
                              className="px-3 py-2 rounded-xl border border-[#E7ECE8] text-xs"
                            />
                            <input
                              type="text"
                              value={transitionNote}
                              onChange={(e) => setTransitionNote(e.target.value)}
                              placeholder="Transition note"
                              className="px-3 py-2 rounded-xl border border-[#E7ECE8] text-xs"
                            />
                          </div>
                        )}

                        <div>
                          <label className="block text-xs font-semibold text-[#202B26] mb-1">
                            Required Review Notes
                          </label>
                          <textarea
                            rows={2}
                            value={reviewNotes}
                            onChange={(e) => setReviewNotes(e.target.value)}
                            placeholder="Document the exact rationale and official verification basis..."
                            className="w-full px-3 py-2 rounded-xl border border-[#E7ECE8] bg-[#FAFAFC] text-xs"
                          />
                        </div>

                        <input
                          type="text"
                          value={evidenceHint}
                          onChange={(e) => setEvidenceHint(e.target.value)}
                          placeholder="Optional hint if requesting more evidence (e.g. 'Attach ministry PDF circular')"
                          className="w-full px-3 py-2 rounded-xl border border-[#E7ECE8] bg-[#FAFAFC] text-xs"
                        />

                        <label className="flex items-start gap-2 text-xs text-[#202B26] p-3 rounded-xl bg-[#E7F1EB]/50 border border-[#176B50]/20">
                          <input
                            type="checkbox"
                            checked={substantiveConfirmed}
                            onChange={(e) => setSubstantiveConfirmed(e.target.checked)}
                            className="mt-0.5"
                          />
                          <span>
                            I confirm I have substantively reviewed the official source evidence above and verify that this decision accurately reflects official policy.
                          </span>
                        </label>

                        {actionFeedback && (
                          <div
                            className={`p-3 rounded-xl text-xs border ${
                              actionFeedback.type === 'success'
                                ? 'bg-[#E7F1EB] border-[#176B50]/30 text-[#176B50]'
                                : 'bg-red-50 border-red-200 text-red-700'
                            }`}
                          >
                            {actionFeedback.message}
                          </div>
                        )}

                        {isMappedCatalogBlocked && (
                          <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-900">
                            Catalog application is blocked ({val?.blocking_issues?.join('; ') || 'see validation issues above'}). Reject or mark superseded rather than approving.
                          </div>
                        )}

                        <div className="flex flex-wrap gap-2">
                          {isPortalOnly ? (
                            <button
                              type="button"
                              disabled={actionBusy}
                              onClick={() => runDecisionAction('acknowledge')}
                              className="px-4 py-2 rounded-xl bg-[#176B50] hover:bg-[#125540] text-white text-xs font-semibold inline-flex items-center gap-1.5"
                            >
                              <CheckCircle2 className="w-4 h-4" /> Acknowledge Portal Alert
                            </button>
                          ) : (
                            <button
                              type="button"
                              disabled={actionBusy || isMappedCatalogBlocked}
                              onClick={() => runDecisionAction('approve')}
                              className="px-4 py-2 rounded-xl bg-[#176B50] hover:bg-[#125540] text-white text-xs font-semibold inline-flex items-center gap-1.5 disabled:opacity-50"
                            >
                              <CheckCircle2 className="w-4 h-4" /> Approve & Apply Update
                            </button>
                          )}
                          <button
                            type="button"
                            disabled={actionBusy}
                            onClick={() => runDecisionAction('request_evidence')}
                            className="px-4 py-2 rounded-xl border border-amber-300 bg-amber-50 hover:bg-amber-100 text-amber-900 text-xs font-semibold inline-flex items-center gap-1.5"
                          >
                            <HelpCircle className="w-4 h-4" /> Request More Evidence
                          </button>
                          <button
                            type="button"
                            disabled={actionBusy}
                            onClick={() => runDecisionAction('reject')}
                            className="px-4 py-2 rounded-xl border border-red-200 bg-red-50 hover:bg-red-100 text-red-700 text-xs font-semibold inline-flex items-center gap-1.5"
                          >
                            <XCircle className="w-4 h-4" /> Reject
                          </button>
                          <button
                            type="button"
                            disabled={actionBusy}
                            onClick={() => runDecisionAction('supersede')}
                            className="px-4 py-2 rounded-xl border border-[#E7ECE8] bg-[#FAFAFC] hover:bg-slate-100 text-[#66736C] text-xs font-semibold inline-flex items-center gap-1.5"
                          >
                            <AlertTriangle className="w-4 h-4" /> Mark Superseded
                          </button>
                        </div>
                      </div>
                    ) : (
                      <div className="p-4 rounded-xl bg-[#FAFAFC] border border-[#E7ECE8] text-xs space-y-1">
                        <div className="font-semibold flex items-center gap-1.5">
                          <History className="w-4 h-4 text-[#176B50]" /> Review Decision Recorded
                        </div>
                        <div>Server Attribution: {cand.reviewed_by || 'N/A'} ({cand.reviewer_auth_method || 'shared_admin_api_key'})</div>
                        {cand.operator_label && <div>Operator Label: {cand.operator_label}</div>}
                        <div>Reviewed At: {cand.reviewed_at || 'N/A'}</div>
                        <div>Notes: {cand.review_notes || 'N/A'}</div>
                        {cand.applied_version_id && <div>SchemeVersion ID: {cand.applied_version_id}</div>}
                      </div>
                    )}
                  </div>
                )}
              </div>
            </div>
          </div>
        )}
      </main>
      <Footer />
    </div>
  );
};
