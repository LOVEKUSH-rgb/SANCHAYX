import test from 'node:test';
import assert from 'node:assert/strict';

import { postRecommendation } from './api.js';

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
