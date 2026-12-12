import test from 'node:test';
import assert from 'node:assert/strict';
import { INDIAN_STATES, INDIAN_UNION_TERRITORIES } from './indiaJurisdictions.js';
import {
  FALLBACK_FREE_BENEFITS,
  filterLocalFreeBenefits,
  benefitMatchesStateFilter,
} from './freeBenefitsFallback.js';

const EXPECTED_ALL_STATES = new Set([
  ...INDIAN_STATES.map((s) => s.name),
  ...INDIAN_UNION_TERRITORIES.map((u) => u.name),
]);

test('Rajasthan filter returns All India + Rajasthan benefits and excludes all other states', () => {
  const results = filterLocalFreeBenefits({ state: 'Rajasthan' });
  const ids = results.map((b) => b.benefit_id);
  const states = new Set(results.map((b) => b.state));

  assert.ok(ids.includes('RAJASTHAN-FREE-HOSTEL'));
  assert.ok(ids.includes('RAJASTHAN-SC-POSTMATRIC'));
  assert.ok(ids.includes('RAJASTHAN-EBC-POSTMATRIC'));
  assert.ok(ids.includes('CENTRAL-PMGKAY'));
  assert.deepEqual(states, new Set(['All India', 'Rajasthan']));
  // Rajasthan-specific benefits appear first before Central/All India benefits
  assert.deepEqual(
    results.slice(0, 3).map((b) => b.state),
    ['Rajasthan', 'Rajasthan', 'Rajasthan']
  );
});

test('Maharashtra filter returns All India + Maharashtra benefits only', () => {
  const results = filterLocalFreeBenefits({ state: 'Maharashtra' });
  const ids = results.map((b) => b.benefit_id);
  const states = new Set(results.map((b) => b.state));

  assert.ok(ids.includes('MAHARASHTRA-PMS-VJNT'));
  assert.ok(ids.includes('CENTRAL-PMJAY-FREE-HEALTH'));
  assert.ok(!ids.includes('RAJASTHAN-FREE-HOSTEL'));
  assert.ok(!ids.includes('GUJARAT-PRE-MATRIC-SEBC'));
  assert.deepEqual(states, new Set(['All India', 'Maharashtra']));
});

test('Delhi UT and canonical aliases filter accurately across all 28 states and 8 UTs', () => {
  const delhi = filterLocalFreeBenefits({ state: 'Delhi' });
  const delhiIds = delhi.map((b) => b.benefit_id);
  assert.ok(delhiIds.includes('DELHI-DHTESS'));
  assert.ok(delhiIds.includes('DELHI-JBMPVY'));
  assert.deepEqual(new Set(delhi.map((b) => b.state)), new Set(['All India', 'Delhi']));

  const nctAlias = filterLocalFreeBenefits({ state: 'NCT of Delhi' });
  assert.deepEqual(nctAlias.map((b) => b.benefit_id), delhiIds);

  const pondicherryAlias = filterLocalFreeBenefits({ state: 'Pondicherry' });
  assert.deepEqual(
    new Set(pondicherryAlias.map((b) => b.state)),
    new Set(['All India', 'Puducherry'])
  );

  // Every canonical state and UT returns only Central/All India or that exact jurisdiction
  assert.equal(EXPECTED_ALL_STATES.size, 36);
  for (const jurisdiction of EXPECTED_ALL_STATES) {
    const filtered = filterLocalFreeBenefits({ state: jurisdiction });
    assert.ok(filtered.length >= 10, `${jurisdiction} should include active Central benefits`);
    for (const item of filtered) {
      assert.ok(
        item.state === 'All India' || item.state === jurisdiction,
        `Unexpected state ${item.state} returned when filtering for ${jurisdiction}`
      );
    }
  }
});

test('All States (all) returns all active benefits while search and category filters still work', () => {
  const allActive = filterLocalFreeBenefits({ state: 'all' });
  const expectedActive = FALLBACK_FREE_BENEFITS.filter((b) => b.status === 'active_listed').length;
  assert.equal(allActive.length, expectedActive);

  const rajasthanHostel = filterLocalFreeBenefits({ state: 'Rajasthan', q: 'Rajasthan hostel' });
  assert.deepEqual(rajasthanHostel.map((b) => b.benefit_id), ['RAJASTHAN-FREE-HOSTEL']);

  const mhFood = filterLocalFreeBenefits({ state: 'Maharashtra', category: 'food' });
  assert.deepEqual(mhFood.map((b) => b.benefit_id), ['CENTRAL-PMGKAY']);
});

test('benefits with missing or ambiguous jurisdiction metadata are handled conservatively', () => {
  const missingStateBenefit = {
    benefit_id: 'TEST-MISSING',
    name: 'Test Missing State',
    level: 'state',
    state: '',
    status: 'active_listed',
  };
  const ambiguousStateBenefit = {
    benefit_id: 'TEST-AMBIGUOUS',
    name: 'Test Ambiguous Regional',
    level: 'state',
    state: 'Multiple States / Regional',
    structured_eligibility: { allowed_states: ['Unknown Region'] },
    status: 'active_listed',
  };
  const centralMissingState = {
    benefit_id: 'TEST-CENTRAL-AMBIGUOUS',
    name: 'Test Central With Conflicting Empty State',
    level: 'central',
    state: '',
    status: 'active_listed',
  };

  for (const benefit of [missingStateBenefit, ambiguousStateBenefit, centralMissingState]) {
    assert.equal(benefitMatchesStateFilter(benefit, 'Rajasthan'), false);
    assert.equal(benefitMatchesStateFilter(benefit, 'Maharashtra'), false);
    assert.equal(benefitMatchesStateFilter(benefit, 'Delhi'), false);
    assert.equal(benefitMatchesStateFilter(benefit, 'All India'), false);
    // Still visible when no state filter is selected ('all')
    assert.equal(benefitMatchesStateFilter(benefit, 'all'), true);
  }
});
