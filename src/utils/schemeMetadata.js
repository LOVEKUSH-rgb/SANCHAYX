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
