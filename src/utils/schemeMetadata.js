/**
 * Pure metadata helpers for Government Scheme jurisdiction, lifecycle, URLs, and freshness/trust state.
 * Never fabricates verification dates, required documents, or direct application URLs.
 */

const HISTORICAL_LIFECYCLE_STATES = new Set([
  'closed_to_new_applicants',
  'superseded',
  'discontinued',
  'legacy',
]);

const LIFECYCLE_LABELS = {
  closed_to_new_applicants: 'Closed to New Applicants',
  superseded: 'Superseded',
  discontinued: 'Discontinued',
  legacy: 'Historical Record',
};

const FAILED_CHECK_STATES = new Set(['BROKEN_LINK', 'TIMEOUT', 'BLOCKED']);

export function isHistoricalScheme(scheme) {
  if (!scheme) return false;
  const lc = String(scheme.lifecycle_status || scheme.status?.lifecycle_status || '').toLowerCase();
  return Boolean(
    scheme.legacy ||
      scheme.status?.legacy ||
      scheme.active === false ||
      scheme.status?.active === false ||
      HISTORICAL_LIFECYCLE_STATES.has(lc)
  );
}

export function getLifecycleLabel(scheme) {
  if (!isHistoricalScheme(scheme)) return null;
  const lc = String(scheme?.lifecycle_status || scheme?.status?.lifecycle_status || '').toLowerCase();
  return LIFECYCLE_LABELS[lc] || 'Historical Record';
}

export function getJurisdictionDisplay(scheme) {
  const rawLevel = String(scheme?.level || scheme?.ownership?.level || 'central').toLowerCase();
  const stateName = scheme?.state || scheme?.ownership?.state || null;

  if (rawLevel === 'ut') {
    return {
      level: 'ut',
      stateName,
      badgeLabel: stateName ? `${stateName} (UT)` : 'Union Territory',
      fullLabel: stateName ? `${stateName} • Union Territory` : 'Union Territory',
    };
  }
  if (rawLevel === 'state') {
    return {
      level: 'state',
      stateName,
      badgeLabel: stateName || 'State Govt',
      fullLabel: stateName ? `${stateName} • State Government` : 'State Government',
    };
  }
  return {
    level: 'central',
    stateName: null,
    badgeLabel: 'Central Govt',
    fullLabel: 'Central Government (All India)',
  };
}

function normalizeHttpUrl(rawUrl) {
  if (!rawUrl || typeof rawUrl !== 'string') return null;
  const trimmed = rawUrl.trim();
  if (!trimmed) return null;
  if (trimmed.includes('wcd.nic.in/bbbp-schemes')) return 'https://wcd.nic.in';
  if (trimmed.includes('pmkmy.gov.in/schemes')) return 'https://pmkmy.gov.in';
  if (/^https?:\/\//i.test(trimmed)) return trimmed;
  return `https://${trimmed}`;
}

/**
 * Strictly separates authoritative information URLs (official_url) from direct application links (application_url).
 * Never falls back to officialInfoUrl for applicationUrl or invents URLs.
 */
export function getSchemeUrls(scheme) {
  const officialInfoUrl = normalizeHttpUrl(
    scheme?.official_url || scheme?.officialSourceUrl || scheme?.verification?.official_url
  );
  const rawAppUrl = scheme?.application_url || null;
  const applicationUrl = isHistoricalScheme(scheme) ? null : normalizeHttpUrl(rawAppUrl);
  return {
    officialInfoUrl,
    applicationUrl,
    hasClosedApplicationNotice: isHistoricalScheme(scheme),
  };
}

function parseDateOnlyMs(dateStr) {
  if (!dateStr || typeof dateStr !== 'string') return null;
  const trimmed = dateStr.trim();
  if (!trimmed) return null;
  const isoMatch = trimmed.match(/^(\d{4})-(\d{2})-(\d{2})/);
  if (isoMatch) {
    const ms = Date.parse(`${isoMatch[1]}-${isoMatch[2]}-${isoMatch[3]}T00:00:00Z`);
    return Number.isNaN(ms) ? null : ms;
  }
  const ms = Date.parse(trimmed);
  return Number.isNaN(ms) ? null : ms;
}

/**
 * Computes user-facing freshness & trust labels from verified backend fields only.
 * A successful HTTP check alone never marks a scheme verified.
 */
export function getFreshnessTrustInfo(scheme, now = new Date()) {
  const verStatus = String(
    scheme?.verification_status || scheme?.verification?.status || ''
  ).toLowerCase();
  const lastVerified =
    scheme?.last_verified_date ||
    scheme?.lastVerifiedDate ||
    scheme?.verification?.last_verified ||
    scheme?.freshness?.last_verified_at ||
    null;

  const freshness = scheme?.freshness && typeof scheme.freshness === 'object' ? scheme.freshness : null;
  const checkStatus = freshness?.check_status ? String(freshness.check_status).toUpperCase() : null;
  const lastCheckedAt = freshness?.last_checked_at || null;
  const staleAfterDays =
    typeof freshness?.stale_after_days === 'number' && freshness.stale_after_days > 0
      ? freshness.stale_after_days
      : 90;
  const needsHumanReview = Boolean(freshness?.needs_human_review || verStatus === 'review_required');
  const reviewReason =
    freshness?.review_reason ||
    scheme?.verification_note ||
    scheme?.verification?.verification_note ||
    null;

  let checkDisplay = null;
  if (freshness && (checkStatus || lastCheckedAt)) {
    checkDisplay = {
      status: checkStatus,
      lastCheckedAt,
      note:
        checkStatus === 'OK'
          ? 'Source URL reachable (link check only; does not verify scheme rule accuracy)'
          : `Check status: ${String(checkStatus || 'RECORDED').replace(/_/g, ' ')}`,
    };
  }

  if (needsHumanReview) {
    return {
      label: 'Needs manual review',
      tone: 'amber',
      lastVerified,
      reason: reviewReason || 'Pending manual review against official government notification.',
      checkDisplay,
    };
  }

  if (checkStatus && FAILED_CHECK_STATES.has(checkStatus)) {
    return {
      label: 'Source check failed',
      tone: 'red',
      lastVerified,
      reason: reviewReason || `Automated source check reported ${checkStatus.replace(/_/g, ' ').toLowerCase()}.`,
      checkDisplay,
    };
  }

  if (checkStatus === 'CONTENT_CHANGED') {
    return {
      label: 'Needs manual review',
      tone: 'amber',
      lastVerified,
      reason: reviewReason || 'Official source page changed; awaiting human verification.',
      checkDisplay,
    };
  }

  const parsedVerifiedMs = parseDateOnlyMs(lastVerified);
  if (parsedVerifiedMs === null) {
    return {
      label: 'Verification date unavailable',
      tone: 'slate',
      lastVerified: null,
      reason: null,
      checkDisplay,
    };
  }

  const nowUtcMs = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate());
  const ageDays = Math.floor((nowUtcMs - parsedVerifiedMs) / (1000 * 60 * 60 * 24));

  if (ageDays > staleAfterDays) {
    return {
      label: 'Potentially outdated',
      tone: 'amber',
      lastVerified,
      reason: `Last verified ${lastVerified} (${ageDays} days ago). Verify current terms on the official portal.`,
      checkDisplay,
    };
  }

  return {
    label: 'Recently verified',
    tone: 'emerald',
    lastVerified,
    reason: null,
    checkDisplay,
  };
}

/**
 * Distinguish operational status from application window status and verification state.
 */
export function getOperationalWindowStatus(scheme) {
  const rawOp = String(scheme?.operational_status || '').toLowerCase();
  const rawWindow = String(scheme?.application_window_status || scheme?.status?.application_window_status || '').toLowerCase();
  const lc = String(scheme?.lifecycle_status || scheme?.status?.lifecycle_status || '').toLowerCase();
  const verStatus = String(scheme?.verification_status || scheme?.verification?.status || '').toUpperCase();

  if (lc === 'superseded' || rawOp === 'superseded') {
    return { status: 'superseded', label: 'Superseded', tone: 'amber', applicationsOpen: false };
  }
  if (lc === 'discontinued' || lc === 'legacy' || scheme?.legacy || scheme?.status?.legacy || rawOp === 'discontinued') {
    return { status: 'discontinued', label: 'Discontinued', tone: 'red', applicationsOpen: false };
  }
  if (lc === 'temporarily_suspended' || rawOp === 'temporarily_suspended') {
    return { status: 'temporarily_suspended', label: 'Temporarily Suspended', tone: 'amber', applicationsOpen: false };
  }
  if (lc === 'closed_to_new_applicants' || scheme?.active === false || scheme?.status?.active === false || rawOp === 'closed_to_new_applicants') {
    return { status: 'closed_to_new_applicants', label: 'Closed to New Applicants', tone: 'red', applicationsOpen: false };
  }
  if (rawWindow === 'closed' || lc === 'operational_applications_closed' || lc === 'applications_closed') {
    return { status: 'operational_applications_closed', label: 'Operational — Applications Closed', tone: 'amber', applicationsOpen: false };
  }
  if (verStatus === 'UNVERIFIED' || verStatus === 'REVIEW_REQUIRED' || rawOp === 'unverified') {
    return { status: 'unverified', label: 'Status Not Verified', tone: 'amber', applicationsOpen: false };
  }
  const hasAppUrl = Boolean(scheme?.application_url || scheme?.applicationUrl);
  return {
    status: 'operational_open',
    label: (rawWindow === 'open' || hasAppUrl) ? 'Operational — Applications Open' : 'Operational — Check Application Window on Portal',
    tone: 'emerald',
    applicationsOpen: rawWindow === 'open' || hasAppUrl,
  };
}

/**
 * Clearly separate government schemes, government-backed savings, insurance, and market-linked products.
 */
export function getProductTypeMeta(scheme) {
  const rawType = String(scheme?.product_type || '').toLowerCase().trim();
  const sid = String(scheme?.scheme_id || scheme?.id || '').toLowerCase();
  const cat = String(scheme?.category || '').toLowerCase();
  const sub = String(scheme?.sub_category || '').toLowerCase();

  let resolved = rawType;
  if (!resolved) {
    if (sid.includes('sgb') || sid.includes('nps') || sub.includes('gold bond')) {
      resolved = 'market_linked';
    } else if (cat.includes('insurance') || sid.includes('bima') || sid.includes('pmjjby') || sid.includes('pmsby')) {
      resolved = 'insurance';
    } else if (cat.includes('saving') || cat.includes('pension') || ['ssy_001', 'ppf_001', 'nsc_001', 'kvp_001', 'pomis_001', 'scss_001', 'apy_001'].includes(sid)) {
      resolved = 'government_savings';
    } else {
      resolved = 'government_scheme';
    }
  }

  if (resolved === 'market_linked') {
    return { key: 'market_linked', label: 'Market-Linked Option', tone: 'amber' };
  }
  if (resolved === 'insurance') {
    return { key: 'insurance', label: 'Insurance Protection', tone: 'sky' };
  }
  if (resolved === 'government_savings') {
    return { key: 'government_savings', label: 'Government-Backed Savings', tone: 'teal' };
  }
  return { key: 'government_scheme', label: 'Government Scheme / Benefit', tone: 'emerald' };
}

/**
 * Describe catalog source without overclaiming live/verified status for every record.
 */
export function getCatalogSourceMeta(dataSourceMode) {
  if (dataSourceMode === 'offline_fallback') {
    return {
      mode: 'offline_fallback',
      shortLabel: 'Offline fallback catalog',
      label: 'Offline fallback catalog (29 bundled sample records — connect backend for nationwide catalog)',
      tone: 'amber',
    };
  }
  return {
    mode: 'backend_catalog',
    shortLabel: 'Backend catalog',
    label: 'Backend catalog (Central, State & UT records — check individual verification status below)',
    tone: 'emerald',
  };
}

/**
 * Format honest per-scheme trust/freshness badge text using verified metadata only.
 */
export function formatTrustBadgeText(scheme, now = new Date()) {
  const trust = getFreshnessTrustInfo(scheme, now);
  if (trust.label === 'Recently verified' && trust.lastVerified) {
    return `Recently verified • Verified: ${trust.lastVerified}`;
  }
  if (trust.lastVerified) {
    return `${trust.label} • Last verified: ${trust.lastVerified}`;
  }
  return trust.label;
}
