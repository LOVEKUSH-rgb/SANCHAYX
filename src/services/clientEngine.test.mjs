import test from 'node:test';
import assert from 'node:assert/strict';

import { calculateLocalRecommendations } from './clientEngine.js';

test('adult Myself salaried profile excludes child/student schemes in offline engine', () => {
  const adultProfile = {
    persona: 'parents',
    life_stage: 'parents',
    saving_for: 'self',
    age: 32,
    gender: 'male',
    occupation: 'salaried',
    annual_income: 500000,
    residency_status: 'resident',
  };

  const eduRes = calculateLocalRecommendations(
    adultProfile,
    { id: 'education' },
    { monthly_budget: 2000, horizon_years: 5 }
  );
  const eduIds = eduRes.recommendations.map((s) => s.scheme_id || s.id);
  const eduClosestIds = eduRes.closest_fits.map((s) => s.scheme_id || s.id);
  assert.ok(!eduIds.includes('ssy_001'));
  assert.ok(!eduIds.includes('ssy'));
  assert.ok(!eduIds.includes('SC-EMP-002'));
  assert.ok(!eduIds.includes('SC-EMP-003'));
  assert.ok(eduClosestIds.includes('ppf_001'));
  assert.ok(eduClosestIds.includes('SC-FI-014'));

  const wealthRes = calculateLocalRecommendations(
    adultProfile,
    { id: 'wealth' },
    { monthly_budget: 2000, horizon_years: 15 }
  );
  const wealthIds = wealthRes.recommendations.map((s) => s.scheme_id || s.id);
  assert.ok(wealthIds.includes('ppf_001'));
  assert.ok(!wealthIds.includes('ssy_001'));
});

test('seniors Myself profile prioritizes senior/adult schemes without child/student leakage', () => {
  const res = calculateLocalRecommendations(
    {
      persona: 'seniors',
      life_stage: 'seniors',
      saving_for: 'self',
      age: 65,
      gender: 'all',
      occupation: 'retired',
      annual_income: 300000,
      residency_status: 'resident',
    },
    { id: 'retirement' },
    { monthly_budget: 2000, horizon_years: 5 }
  );

  const ids = res.recommendations.map((s) => s.scheme_id || s.id);
  assert.ok(ids.includes('scss_001'));
  assert.ok(!ids.includes('ssy_001'));
  assert.ok(!ids.includes('SC-EMP-002'));
});

test('child/minor profile with guardian receives child scheme while missing guardian fails', () => {
  const withGuardian = calculateLocalRecommendations(
    {
      persona: 'parents',
      life_stage: 'parents',
      saving_for: 'minor',
      age: 35,
      child_age: 6,
      has_guardian: true,
      gender: 'female',
      occupation: 'salaried',
      residency_status: 'resident',
    },
    { id: 'education' },
    { monthly_budget: 2000, horizon_years: 10 }
  );
  const withIds = withGuardian.recommendations.map((s) => s.scheme_id || s.id);
  assert.ok(withIds.includes('ssy_001'));

  const withoutGuardian = calculateLocalRecommendations(
    {
      persona: 'parents',
      life_stage: 'parents',
      saving_for: 'minor',
      age: 35,
      child_age: 6,
      has_guardian: false,
      gender: 'female',
      occupation: 'salaried',
      residency_status: 'resident',
    },
    { id: 'education' },
    { monthly_budget: 2000, horizon_years: 10 }
  );
  const withoutIds = withoutGuardian.recommendations.map((s) => s.scheme_id || s.id);
  assert.ok(!withoutIds.includes('ssy_001'));
});

test('genuine student and unemployed youth keep skill/employment schemes offline', () => {
  const studentRes = calculateLocalRecommendations(
    {
      persona: 'students',
      life_stage: 'students',
      saving_for: 'self',
      age: 20,
      gender: 'female',
      occupation: 'student',
      annual_income: 150000,
      residency_status: 'resident',
    },
    { id: 'education' },
    { monthly_budget: 500, horizon_years: 5 }
  );
  const studentIds = studentRes.recommendations.map((s) => s.scheme_id || s.id);
  assert.ok(studentIds.includes('SC-EMP-003'));
  assert.ok(!studentIds.includes('ssy_001'));

  const youthRes = calculateLocalRecommendations(
    {
      persona: 'workers',
      life_stage: 'workers',
      saving_for: 'self',
      age: 24,
      gender: 'male',
      occupation: 'unemployed',
      annual_income: 120000,
      residency_status: 'resident',
    },
    { id: 'employment' },
    { monthly_budget: 500, horizon_years: 3 }
  );
  const youthIds = youthRes.recommendations.map((s) => s.scheme_id || s.id);
  assert.ok(youthIds.includes('SC-EMP-002'));
  assert.ok(youthIds.includes('SC-EMP-004'));
});

test('minor goals adapt across education, health, wealth, and marriage without repeating unrelated schemes', () => {
  const girlMinor = {
    persona: 'parents',
    life_stage: 'parents',
    saving_for: 'minor',
    age: 35,
    child_age: 6,
    has_guardian: true,
    gender: 'female',
    occupation: 'salaried',
    residency_status: 'resident',
  };
  const boyMinor = { ...girlMinor, gender: 'male' };
  const prefs = { monthly_budget: 2000, horizon_years: 15 };

  const eduGirl = calculateLocalRecommendations(girlMinor, { goal: 'education' }, prefs);
  const eduBoy = calculateLocalRecommendations(boyMinor, { goal: 'education' }, prefs);
  const healthMinor = calculateLocalRecommendations(girlMinor, { goal: 'health' }, prefs);
  const wealthMinor = calculateLocalRecommendations(girlMinor, { goal: 'wealth' }, prefs);
  const marriageGirlOk = calculateLocalRecommendations(girlMinor, { goal: 'marriage' }, prefs);
  const marriageGirlOver = calculateLocalRecommendations({ ...girlMinor, child_age: 12 }, { goal: 'marriage' }, prefs);
  const marriageBoy = calculateLocalRecommendations(boyMinor, { goal: 'marriage' }, prefs);

  const eduGirlIds = eduGirl.recommendations.map((s) => s.scheme_id);
  const eduBoyIds = eduBoy.recommendations.map((s) => s.scheme_id);
  const healthIds = healthMinor.recommendations.map((s) => s.scheme_id);
  const wealthIds = wealthMinor.recommendations.map((s) => s.scheme_id);

  // Distinct goal responses (unrelated maternity/health schemes never appear on education/wealth/marriage)
  assert.deepEqual(eduGirlIds, ['ssy_001', 'ppf_001']);
  assert.deepEqual(eduBoyIds, ['ppf_001']);
  assert.ok(!eduGirlIds.includes('health_pmsma') && !eduGirlIds.includes('health_jssk'));
  assert.deepEqual(healthIds, ['health_pmabhim']);
  assert.deepEqual(wealthIds, ['ppf_001']);
  assert.deepEqual(marriageGirlOk.recommendations.map((s) => s.scheme_id), ['ssy_001']);

  // Marriage eligibility boundaries & honest no_exact_match
  assert.equal(marriageGirlOver.recommendation_type, 'no_exact_match');
  assert.deepEqual(marriageGirlOver.recommendations, []);
  assert.equal(marriageBoy.recommendation_type, 'no_exact_match');
  assert.deepEqual(marriageBoy.recommendations, []);
  assert.ok(marriageBoy.closest_fits.some((s) => s.scheme_id === 'ppf_001'));

  // Returning to previous goal yields consistent results
  const eduGirlAgain = calculateLocalRecommendations(girlMinor, { goal: 'education' }, prefs);
  assert.deepEqual(eduGirlAgain.recommendations.map((s) => s.scheme_id), eduGirlIds);

  // Offline engine explicitly declares offline_fallback data source and clean goal-relevant failure reasons
  assert.equal(marriageBoy.data_source, 'offline_fallback');
  assert.ok(marriageBoy.failed_reasons.some((r) => /female applicants/i.test(r)));

  const adultMarriage = calculateLocalRecommendations(
    { persona: 'workers', saving_for: 'self', age: 25, gender: 'all', occupation: 'salaried', residency_status: 'resident' },
    { goal: 'marriage' },
    { monthly_budget: 250, horizon_years: 15 }
  );
  assert.equal(adultMarriage.recommendation_type, 'no_exact_match');
  assert.equal(adultMarriage.data_source, 'offline_fallback');
});

test('offline engine respects Primary Goal priority while reflecting Other Goals and Young Adult / Unemployed stages', () => {
  const girlMinor = {
    persona: 'school_child',
    life_stage: 'school_child',
    saving_for: 'minor',
    age: 34,
    child_age: 6,
    has_guardian: true,
    gender: 'female',
    occupation: 'salaried',
    residency_status: 'resident',
  };
  const withOtherWealth = calculateLocalRecommendations(
    girlMinor,
    { goal: 'education', other_goals: ['wealth'] },
    { monthly_budget: 2000, horizon_years: 15 }
  );
  assert.ok(withOtherWealth.recommendations.length > 0);
  const top = withOtherWealth.recommendations[0];
  assert.ok(['ssy_001', 'ppf_001'].includes(top.scheme_id));
  assert.ok(
    withOtherWealth.recommendations.some((r) => (r.match_reasons || []).some((m) => /secondary goal/i.test(m)))
  );

  const unemployedSkillRes = calculateLocalRecommendations(
    {
      persona: 'unemployed',
      life_stage: 'unemployed',
      saving_for: 'self',
      age: 23,
      gender: 'male',
      occupation: 'unemployed',
      residency_status: 'resident',
    },
    { goal: 'employment', other_goals: ['business'] },
    { monthly_budget: 500, horizon_years: 2 }
  );
  assert.ok(unemployedSkillRes.recommendations.some((s) => ['SC-EMP-002', 'SC-EMP-003', 'SC-EMP-004'].includes(s.scheme_id)));

  // Senior age 65 short-horizon Retirement and Student age 19 0-budget Education keep parity cleanly
  const seniorRetRes = calculateLocalRecommendations(
    { persona: 'seniors', life_stage: 'seniors', saving_for: 'self', age: 65, occupation: 'retired', residency_status: 'resident' },
    { goal: 'retirement' },
    { monthly_budget: 5000, horizon_years: 5 }
  );
  assert.ok(seniorRetRes.recommendations.some((s) => s.scheme_id === 'scss_001'));

  const studentZeroRes = calculateLocalRecommendations(
    { persona: 'students', life_stage: 'students', saving_for: 'self', age: 19, occupation: 'student', gender: 'female', annual_income: 150000, residency_status: 'resident' },
    { goal: 'education' },
    { monthly_budget: 0, horizon_years: 4, tax_preference: false }
  );
  assert.ok(studentZeroRes.recommendations.length >= 1);
});
