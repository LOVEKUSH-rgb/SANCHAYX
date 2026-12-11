import test from 'node:test';
import assert from 'node:assert/strict';

import {
  isHistoricalScheme,
  getLifecycleLabel,
  getJurisdictionDisplay,
  getSchemeUrls,
  getFreshnessTrustInfo,
} from './schemeMetadata.js';
import { INDIAN_STATES, INDIAN_UNION_TERRITORIES } from '../data/indiaJurisdictions.js';

test('jurisdictions catalog exposes exactly 28 states and 8 union territories', () => {
  assert.equal(INDIAN_STATES.length, 28);
  assert.equal(INDIAN_UNION_TERRITORIES.length, 8);
});

test('jurisdiction display distinguishes central, state, and UT cleanly', () => {
  assert.deepEqual(getJurisdictionDisplay({ level: 'central', state: null }), {
    level: 'central',
    stateName: null,
    badgeLabel: 'Central Govt',
    fullLabel: 'Central Government (All India)',
  });
  assert.deepEqual(getJurisdictionDisplay({ level: 'state', state: 'Maharashtra' }), {
    level: 'state',
    stateName: 'Maharashtra',
    badgeLabel: 'Maharashtra',
    fullLabel: 'Maharashtra • State Government',
  });
  assert.deepEqual(getJurisdictionDisplay({ level: 'ut', state: 'Chandigarh' }), {
    level: 'ut',
    stateName: 'Chandigarh',
    badgeLabel: 'Chandigarh (UT)',
    fullLabel: 'Chandigarh • Union Territory',
  });
});

test('historical detection labels closed, superseded, and discontinued schemes and hides application URLs', () => {
  const mssc = {
    scheme_id: 'wmn_mssc_001',
    legacy: true,
    active: false,
    lifecycle_status: 'closed_to_new_applicants',
    official_url: 'https://www.indiapost.gov.in/',
    application_url: 'https://example.gov.in/apply',
  };
  assert.equal(isHistoricalScheme(mssc), true);
  assert.equal(getLifecycleLabel(mssc), 'Closed to New Applicants');

  const urls = getSchemeUrls(mssc);
  assert.equal(urls.officialInfoUrl, 'https://www.indiapost.gov.in/');
  assert.equal(urls.applicationUrl, null);
  assert.equal(urls.hasClosedApplicationNotice, true);
});

test('getSchemeUrls never falls back to official_url when application_url is missing', () => {
  const activeNoApp = {
    scheme_id: 'ppf_001',
    active: true,
    legacy: false,
    official_url: 'https://www.nsiindia.gov.in/',
    application_url: null,
  };
  assert.deepEqual(getSchemeUrls(activeNoApp), {
    officialInfoUrl: 'https://www.nsiindia.gov.in/',
    applicationUrl: null,
    hasClosedApplicationNotice: false,
  });

  const activeWithApp = {
    ...activeNoApp,
    application_url: 'https://apply.example.gov.in/',
  };
  assert.deepEqual(getSchemeUrls(activeWithApp), {
    officialInfoUrl: 'https://www.nsiindia.gov.in/',
    applicationUrl: 'https://apply.example.gov.in/',
    hasClosedApplicationNotice: false,
  });
});

test('freshness and trust states honor backend verification data and never equate HTTP OK with verification', () => {
  const now = new Date('2026-12-11T00:00:00Z');

  assert.equal(
    getFreshnessTrustInfo({ last_verified_date: '2026-12-10', verification_status: 'verified' }, now).label,
    'Recently verified'
  );
  assert.equal(
    getFreshnessTrustInfo({ last_verified_date: '2026-08-28', verification_status: 'verified' }, now).label,
    'Potentially outdated'
  );
  assert.equal(
    getFreshnessTrustInfo({ verification_status: 'review_required', last_verified_date: null }, now).label,
    'Needs manual review'
  );
  assert.equal(
    getFreshnessTrustInfo({ freshness: { check_status: 'BROKEN_LINK' }, last_verified_date: '2026-12-10' }, now).label,
    'Source check failed'
  );

  // HTTP 200 reachability without verification date must remain unavailable, not verified
  const checkedOnly = getFreshnessTrustInfo(
    {
      verification_status: 'unverified',
      last_verified_date: null,
      freshness: { check_status: 'OK', last_checked_at: '2026-12-10T10:00:00Z' },
    },
    now
  );
  assert.equal(checkedOnly.label, 'Verification date unavailable');
  assert.match(checkedOnly.checkDisplay.note, /does not verify/i);
});
