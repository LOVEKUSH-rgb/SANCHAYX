import test from 'node:test';
import assert from 'node:assert/strict';

import { postRecommendation, fetchSchemes } from './api.js';

const sampleProfile = { age: 28, gender: 'female', residency_status: 'resident', occupation: 'salaried' };
const sampleGoal = { goal: 'wealth' };
const samplePrefs = { monthlyBudget: 3000, horizonYears: 10, liquidityNeed: 'medium', taxPriority: true };

test('postRecommendation resolves verified results on HTTP 200 JSON response', async () => {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async () => ({
    ok: true,
    status: 200,
    headers: { get: () => 'application/json' },
    json: async () => ({
      recommendation_id: 'rec_test_1',
      recommendation_type: 'exact_match',
      recommendations: [{ scheme_id: 'ppf_001', name: 'Public Provident Fund', fit_score: 94 }],
    }),
  });

  try {
    const res = await postRecommendation(sampleProfile, sampleGoal, samplePrefs);
    assert.equal(res.recommendation_type, 'exact_match');
    assert.equal(res.recommendations.length, 1);
    assert.equal(res.recommendations[0].scheme_id, 'ppf_001');
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test('postRecommendation preserves empty no_exact_match result cleanly', async () => {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async () => ({
    ok: true,
    status: 200,
    headers: { get: () => 'application/json' },
    json: async () => ({
      recommendation_id: 'rec_empty_1',
      recommendation_type: 'no_exact_match',
      recommendations: [],
      closest_fits: [],
      failed_reasons: ['Requires Resident Indian status.'],
    }),
  });

  try {
    const res = await postRecommendation(sampleProfile, sampleGoal, samplePrefs);
    assert.equal(res.recommendation_type, 'no_exact_match');
    assert.deepEqual(res.recommendations, []);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test('postRecommendation aborts stalled requests instead of hanging indefinitely', async () => {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = (_url, init) =>
    new Promise((_resolve, reject) => {
      init.signal.addEventListener('abort', () => {
        const err = new Error('The operation was aborted');
        err.name = 'AbortError';
        reject(err);
      });
    });

  try {
    await assert.rejects(
      () => postRecommendation(sampleProfile, sampleGoal, samplePrefs, 'all', null, { timeoutMs: 40 }),
      (err) => err.code === 'TIMEOUT' && /timed out/i.test(err.message)
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test('postRecommendation rejects HTTP 500 instead of masking server failure', async () => {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async () => ({
    ok: false,
    status: 500,
    headers: { get: () => 'application/json' },
  });

  try {
    await assert.rejects(
      () => postRecommendation(sampleProfile, sampleGoal, samplePrefs),
      /HTTP 500/
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test('postRecommendation rejects external abort signal cleanly on user cancel', async () => {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = (_url, init) =>
    new Promise((_resolve, reject) => {
      init.signal.addEventListener('abort', () => {
        const err = new Error('Cancelled');
        err.name = 'AbortError';
        reject(err);
      });
    });

  const externalController = new AbortController();
  setTimeout(() => externalController.abort(), 20);

  try {
    await assert.rejects(
      () => postRecommendation(sampleProfile, sampleGoal, samplePrefs, 'all', null, {
        timeoutMs: 5000,
        signal: externalController.signal,
      }),
      (err) => err.name === 'AbortError' && err.code !== 'TIMEOUT'
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test('postRecommendation forwards complete Beneficiary, Life Stage, Primary Goal, Other Goals, and goal_details context', async () => {
  const originalFetch = globalThis.fetch;
  let capturedBody = null;
  globalThis.fetch = async (_url, init) => {
    capturedBody = JSON.parse(init.body);
    return {
      ok: true,
      status: 200,
      headers: { get: () => 'application/json' },
      json: async () => ({
        recommendation_id: 'rec_ctx_1',
        recommendation_type: 'exact_match',
        recommendations: [{ scheme_id: 'ssy_001', name: 'Sukanya Samriddhi Yojana', fit_score: 96 }],
      }),
    };
  };

  try {
    await postRecommendation(
      {
        saving_for: 'minor',
        persona: 'school_child',
        life_stage: 'school_child',
        age: 34,
        child_age: 6,
        gender: 'female',
        has_guardian: true,
        state: 'Rajasthan',
        residency_status: 'resident',
      },
      { goal: 'education', other_goals: ['health', 'wealth'] },
      {
        monthlyBudget: 2500,
        horizonYears: 15,
        liquidityNeed: 'low',
        taxPriority: false,
        goalDetails: { educationStage: 'primary_middle', scholarshipFocus: 'both', existingHealthCover: 'none' },
      }
    );

    assert.equal(capturedBody.profile.saving_for, 'minor');
    assert.equal(capturedBody.profile.persona, 'school_child');
    assert.equal(capturedBody.profile.child_age, 6);
    assert.equal(capturedBody.profile.child_gender, 'female');
    assert.equal(capturedBody.profile.has_guardian, true);
    assert.equal(capturedBody.profile.state, 'Rajasthan');
    assert.equal(capturedBody.goal.goal, 'education');
    assert.deepEqual(capturedBody.goal.other_goals, ['health', 'wealth']);
    assert.equal(capturedBody.preferences.monthly_budget, 2500);
    assert.equal(capturedBody.preferences.goal_details.scholarshipFocus, 'both');

    await postRecommendation(
      { saving_for: 'self', persona: 'students', age: 19, occupation: 'student', residency_status: 'resident' },
      { goal: 'education', other_goals: [] },
      { monthlyBudget: 0, horizonYears: 4, liquidityNeed: 'high', taxPriority: false, goalDetails: {} }
    );
    assert.equal(capturedBody.preferences.monthly_budget, 0);
    assert.equal(capturedBody.preferences.horizon_years, 4);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test('fetchSchemes deduplicates concurrent identical requests and uses compact list mode by default', async () => {
  const originalFetch = globalThis.fetch;
  let fetchCount = 0;
  let capturedUrl = '';
  globalThis.fetch = async (url) => {
    fetchCount += 1;
    capturedUrl = String(url);
    return {
      ok: true,
      status: 200,
      json: async () => ([{ scheme_id: 'ppf_001', name: 'PPF' }]),
    };
  };

  try {
    const [r1, r2] = await Promise.all([
      fetchSchemes({ limit: 150, search: 'perf_dedup_check' }, { noCache: true }),
      fetchSchemes({ limit: 150, search: 'perf_dedup_check' }, { noCache: true }),
    ]);
    assert.equal(fetchCount, 1);
    assert.match(capturedUrl, /compact=true/);
    assert.equal(r1.length, 1);
    assert.equal(r2.length, 1);
  } finally {
    globalThis.fetch = originalFetch;
  }
});
