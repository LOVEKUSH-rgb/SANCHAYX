
export const isProductionDomain = () => {
  return typeof window !== 'undefined' &&
    window.location.hostname !== 'localhost' &&
    window.location.hostname !== '127.0.0.1';
};

const getApiBaseUrl = () => {
  const isProd = isProductionDomain();
  const envUrl = import.meta.env?.VITE_API_URL;

  if (envUrl && envUrl.trim()) {
    const trimmed = envUrl.trim().replace(/\/+$/, '');

    if (
      isProd &&
      (trimmed.includes('localhost') || trimmed.includes('127.0.0.1'))
    ) {
      return '';
    }

    return trimmed;
  }

  // Production uses the existing same-origin configuration.
  if (isProd) {
    return '';
  }

  // Local development uses the Vite proxy.
  return '';
};

export const API_BASE_URL = getApiBaseUrl();

const getSelectedLanguage = () => {
  try {
    const language = localStorage.getItem('sanchay_language') || 'en';
    return ['en', 'hi', 'mr', 'bn', 'te'].includes(language) ? language : 'en';
  } catch (error) {
    return 'en';
  }
};

import { calculateLocalRecommendations } from './clientEngine.js';
import {
  FALLBACK_FREE_BENEFITS,
  filterLocalFreeBenefits
} from '../data/freeBenefitsFallback.js';
import {
  calculateFinancialHealth as calculateLocalFinancialHealth
} from './financialCalculations.js';

const _inFlightGetRequests = new Map();
const _shortGetCache = new Map();
const SHORT_CACHE_TTL_MS = 15000;

async function dedupeCachedGet(
  cacheKey,
  fetcher,
  {
    ttlMs = SHORT_CACHE_TTL_MS,
    useCache = true,
    signal = null
  } = {}
) {
  const now = Date.now();

  if (useCache) {
    const cached = _shortGetCache.get(cacheKey);

    if (cached && now - cached.timestamp < ttlMs) {
      return cached.data;
    }
  }

  if (!signal && _inFlightGetRequests.has(cacheKey)) {
    return _inFlightGetRequests.get(cacheKey);
  }

  const promise = (async () => {
    try {
      const data = await fetcher();

      if (useCache && data !== null && data !== undefined) {
        _shortGetCache.set(cacheKey, {
          data,
          timestamp: Date.now()
        });
      }

      return data;
    } finally {
      if (!signal) {
        _inFlightGetRequests.delete(cacheKey);
      }
    }
  })();

  if (!signal) {
    _inFlightGetRequests.set(cacheKey, promise);
  }

  return promise;
}

/**
 * Health check to verify backend connectivity
 */
export async function checkApiHealth() {
  try {
    const res = await fetch(`${API_BASE_URL}/api/health`);
    if (!res.ok) return null;
    return await res.json();
  } catch (err) {
    return null;
  }
}

/**
 * Fetch scheme catalog with filtering & search from master database
 */
export async function fetchSchemes(params = {}, options = {}) {
  try {
    const query = new URLSearchParams();

    if (typeof params === 'string') {
      if (params !== 'all' && params !== 'ALL') {
        query.append('category', params);
      }
      query.append('compact', 'true');
    } else {
      if (params.category && params.category !== 'all' && params.category !== 'ALL') {
        query.append('category', params.category);
      }
      if (params.search) query.append('search', params.search);
      if (params.goal && params.goal !== 'all') query.append('goal', params.goal);
      if (params.level && params.level !== 'all') query.append('level', params.level);
      if (params.state && params.state !== 'all') query.append('state', params.state);
      if (params.state_only) query.append('state_only', 'true');
      if (params.include_legacy) query.append('include_legacy', 'true');
      if (params.active_only !== undefined) {
        query.append('active_only', String(params.active_only));
      }
      if (params.verified !== undefined) {
        query.append('verified', params.verified);
      }
      if (params.compact !== false) query.append('compact', 'true');
      if (params.page) query.append('page', params.page);
      if (params.limit) query.append('limit', params.limit);
    }

    query.set('language', getSelectedLanguage());
    const url = `${API_BASE_URL}/api/schemes?${query.toString()}`;

    return await dedupeCachedGet(
      `schemes:${url}`,
      async () => {
        const res = await fetch(
          url,
          options.signal ? { signal: options.signal } : undefined
        );

        if (!res.ok) throw new Error(`API Error: ${res.statusText}`);
        return await res.json();
      },
      {
        ttlMs: 15000,
        useCache: !options.noCache,
        signal: options.signal || null
      }
    );
  } catch (err) {
    if (err?.name === 'AbortError') throw err;
    console.warn('Backend API unavailable:', err);
    return null;
  }
}

/**
 * Fetch dynamic categories with counts
 */
export async function fetchCategories() {
  try {
    return await dedupeCachedGet('schemes:categories', async () => {
      const res = await fetch(`${API_BASE_URL}/api/schemes/categories`);
      if (!res.ok) throw new Error('Could not fetch categories');
      return await res.json();
    });
  } catch (err) {
    return null;
  }
}

/**
 * Fetch catalog stats
 */
export async function fetchCatalogStats() {
  try {
    return await dedupeCachedGet('schemes:stats', async () => {
      const res = await fetch(`${API_BASE_URL}/api/schemes/stats`);
      if (!res.ok) throw new Error('Could not fetch stats');
      return await res.json();
    });
  } catch (err) {
    return null;
  }
}

/**
 * Fetch total verified scheme counts from database
 */
export async function fetchSchemeCount() {
  try {
    return await dedupeCachedGet('schemes:count', async () => {
      const res = await fetch(`${API_BASE_URL}/api/schemes/count`);
      if (!res.ok) throw new Error('Could not fetch count');
      return await res.json();
    });
  } catch (err) {
    return null;
  }
}

/**
 * Fetch individual scheme by ID
 */
export async function fetchSchemeById(schemeId) {
  try {
    const res = await fetch(
      `${API_BASE_URL}/api/schemes/${encodeURIComponent(schemeId)}?language=${encodeURIComponent(getSelectedLanguage())}`
    );

    if (!res.ok) throw new Error('Scheme not found');
    return await res.json();
  } catch (err) {
    console.warn(`Could not fetch scheme ${schemeId} from backend.`);
    return null;
  }
}

/**
 * Check single scheme deterministic eligibility
 */
export async function checkEligibility(schemeId, profile, goal = null) {
  try {
    const res = await fetch(`${API_BASE_URL}/api/eligibility/check`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        scheme_id: schemeId,
        profile: profile,
        goal: goal
      })
    });

    if (!res.ok) throw new Error('Eligibility check error');
    return await res.json();
  } catch (err) {
    console.warn('Eligibility check API error:', err);
    return null;
  }
}

/**
 * Post recommendation request to Deterministic Two-Stage Engine
 */
export async function postRecommendation(
  profile = {},
  goal = {},
  preferences = {},
  categoryFilter = 'all',
  schemeIdFilter = null,
  options = {}
) {
  const { timeoutMs = 10000, signal: externalSignal } = options;

  if (
    typeof window !== 'undefined' &&
    isProductionDomain() &&
    (!API_BASE_URL ||
      API_BASE_URL.includes('127.0.0.1') ||
      API_BASE_URL.includes('localhost'))
  ) {
    return calculateLocalRecommendations(
      profile,
      goal,
      preferences,
      categoryFilter,
      schemeIdFilter
    );
  }

  const controller = new AbortController();
  let timedOut = false;

  const timeoutId = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);

  const onExternalAbort = () => controller.abort();

  if (externalSignal) {
    if (externalSignal.aborted) {
      clearTimeout(timeoutId);
      const cancelErr = new Error('Recommendation request was cancelled.');
      cancelErr.name = 'AbortError';
      throw cancelErr;
    }

    externalSignal.addEventListener('abort', onExternalAbort, { once: true });
  }

  try {
    const safeProfile = profile || {};
    const safeGoal = goal || {};
    const safePreferences = preferences || {};

    // Normalize beneficiary selection from either naming convention.
    const normalizedSavingFor =
      safeProfile.savingFor ||
      safeProfile.saving_for ||
      'self';

    // Recognize the supported minor-beneficiary values.
    const isMinorProfile = [
      'minor',
      'children',
      'child',
      'daughter',
      'son'
    ].includes(String(normalizedSavingFor).toLowerCase());

    // Preserve the APY taxpayer declaration through the API payload.
    // Accept both the canonical snake_case key and the legacy camelCase key.
    const rawIncomeTaxPayerStatus =
      safeProfile.is_income_tax_payer ?? safeProfile.isIncomeTaxPayer;
    const normalizedIncomeTaxPayerStatus =
      rawIncomeTaxPayerStatus === true || rawIncomeTaxPayerStatus === 'true'
        ? true
        : rawIncomeTaxPayerStatus === false || rawIncomeTaxPayerStatus === 'false'
          ? false
          : null;

    // Keep the child's gender separate from the applicant's gender.
    // Legacy fallback is used only for older minor profiles.
    const normalizedChildGender =
      safeProfile.child_gender ||
      safeProfile.childGender ||
      (isMinorProfile ? safeProfile.gender : null) ||
      null;

    const res = await fetch(`${API_BASE_URL}/api/recommendations`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      signal: controller.signal,
      body: JSON.stringify({
        profile: {
          persona: safeProfile.persona || safeProfile.life_stage || null,
          life_stage: safeProfile.life_stage || safeProfile.persona || null,

          saving_for: normalizedSavingFor,

          age:
            safeProfile.age !== undefined && safeProfile.age !== null
              ? Number(safeProfile.age)
              : null,

          // This remains the applicant's gender.
          gender: safeProfile.gender || 'all',

          state: safeProfile.state || null,
          residency: safeProfile.residency || safeProfile.residency_status || 'Resident Indian',
          residency_status:
            safeProfile.residencyStatus || safeProfile.residency_status || 'resident',
          occupation: safeProfile.occupation || null,
          residence_type: safeProfile.residence_type || null,
          social_category: safeProfile.social_category || safeProfile.caste || null,
          marital_status: safeProfile.marital_status || null,

          annual_income:
            safeProfile.annual_income !== undefined
              ? Number(safeProfile.annual_income)
              : safeProfile.income !== undefined
                ? Number(safeProfile.income)
                : null,

          income:
            safeProfile.income !== undefined
              ? Number(safeProfile.income)
              : null,

          // Do not infer taxpayer status from salary or annual income.
          is_income_tax_payer: normalizedIncomeTaxPayerStatus,

          has_guardian:
            safeProfile.has_guardian !== undefined
              ? safeProfile.has_guardian
              : safeProfile.hasGuardian !== undefined
                ? safeProfile.hasGuardian
                : null,

          child_age:
            safeProfile.child_age !== undefined && safeProfile.child_age !== null
              ? Number(safeProfile.child_age)
              : null,

          // This is the minor beneficiary's gender.
          child_gender: normalizedChildGender,

          has_disability: safeProfile.has_disability || safeProfile.hasDisability || false,
          is_student: Boolean(safeProfile.is_student),
          is_unemployed: Boolean(safeProfile.is_unemployed),
          is_farmer: Boolean(safeProfile.is_farmer),
          is_senior: Boolean(safeProfile.is_senior)
        },

        goal: {
          goal: safeGoal.goal || safeGoal.id || 'wealth',

          other_goals: Array.isArray(
            safeGoal.other_goals || safeGoal.secondary_goals
          )
            ? safeGoal.other_goals || safeGoal.secondary_goals
            : [],

          secondary_goals: Array.isArray(
            safeGoal.other_goals || safeGoal.secondary_goals
          )
            ? safeGoal.other_goals || safeGoal.secondary_goals
            : [],

          horizon_years: (() => {
            const rawH =
              safeGoal.horizon_years ??
              safePreferences.horizonYears ??
              safePreferences.horizon_years;

            return (
              rawH !== undefined &&
              rawH !== null &&
              rawH !== '' &&
              !Number.isNaN(Number(rawH))
            )
              ? Number(rawH)
              : 10;
          })()
        },

        preferences: {
          monthly_budget: (() => {
            const rawB =
              safePreferences.monthlyBudget ??
              safePreferences.monthly_budget;

            return (
              rawB !== undefined &&
              rawB !== null &&
              rawB !== '' &&
              !Number.isNaN(Number(rawB))
            )
              ? Number(rawB)
              : 2000;
          })(),

          horizon_years: (() => {
            const rawH =
              safePreferences.horizonYears ??
              safePreferences.horizon_years;

            return (
              rawH !== undefined &&
              rawH !== null &&
              rawH !== '' &&
              !Number.isNaN(Number(rawH))
            )
              ? Number(rawH)
              : 10;
          })(),

          liquidity_preference:
            safePreferences.liquidityNeed ||
            safePreferences.liquidity_preference ||
            'medium',

          tax_preference:
            safePreferences.taxPriority !== undefined
              ? safePreferences.taxPriority
              : safePreferences.tax_preference !== undefined
                ? safePreferences.tax_preference
                : true,

          goal_details:
            safePreferences.goalDetails ||
            safePreferences.goal_details ||
            {}
        },

        category_filter: categoryFilter,
        scheme_id_filter: schemeIdFilter
      })
    });

    if (!res.ok) {
      throw new Error(
        `Recommendation service failed (HTTP ${res.status}).`
      );
    }

    const contentType = res.headers?.get?.('content-type') || '';

    if (contentType && !contentType.includes('application/json')) {
      if (typeof window !== 'undefined' && isProductionDomain()) {
        return calculateLocalRecommendations(
          safeProfile,
          safeGoal,
          safePreferences,
          categoryFilter,
          schemeIdFilter
        );
      }

      throw new Error('Unexpected non-JSON response from recommendation service.');
    }

    const data = await res.json();

    if (
      !data ||
      (!Array.isArray(data.recommendations) &&
        data.recommendation_type !== 'no_exact_match')
    ) {
      throw new Error('Unexpected response format from recommendation service.');
    }

    return data;
  } catch (err) {
    if (timedOut) {
      const timeoutErr = new Error(
        'Recommendation request timed out. Please try again.'
      );
      timeoutErr.code = 'TIMEOUT';
      throw timeoutErr;
    }

    throw err;
  } finally {
    clearTimeout(timeoutId);

    if (externalSignal) {
      externalSignal.removeEventListener('abort', onExternalAbort);
    }
  }
}

/**
 * Compare 2 to 4 schemes side-by-side
 */
export async function compareSchemes(schemeIds, profile = null) {
  try {
    const res = await fetch(`${API_BASE_URL}/api/compare`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        scheme_ids: schemeIds,
        profile: profile
      })
    });

    if (!res.ok) throw new Error('Compare API Error');
    return await res.json();
  } catch (err) {
    console.warn('Compare API offline.');
    return null;
  }
}

/**
 * Chat with Sakhi AI Assistant (Grounded in Verified MongoDB records)
 */
export async function sendSakhiChat({ message, language = 'en', context = null }) {
  if (
    !API_BASE_URL ||
    API_BASE_URL.includes('127.0.0.1') ||
    API_BASE_URL.includes('localhost')
  ) {
    if (
      typeof window !== 'undefined' &&
      isProductionDomain()
    ) {
      throw new Error(
        'Remote backend not configured in production. Switching to verified local engine.'
      );
    }
  }

  try {
    const res = await fetch(`${API_BASE_URL}/api/sakhi/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      signal:
        typeof AbortSignal !== 'undefined' && AbortSignal.timeout
          ? AbortSignal.timeout(30000)
          : undefined,
      body: JSON.stringify({
        message: message,
        language: language,
        context: context
      })
    });

    if (!res.ok) {
      throw new Error(`Sakhi API Error: ${res.status}`);
    }

    return await res.json();
  } catch (err) {
    console.warn('Sakhi backend unavailable, using local sovereign engine:', err);
    throw err;
  }
}

/**
 * Legacy query Sakhi endpoint
 */
export async function querySakhi(queryText, language = 'en') {
  try {
    const chatRes = await sendSakhiChat({
      message: queryText,
      language: language
    });

    if (chatRes) return chatRes;
  } catch (e) {
    console.warn('Legacy querySakhi fallback triggered.');
  }

  return null;
}

// -------------------------------------------------------------
// Authentication & My Plans API
// -------------------------------------------------------------

export async function registerUser(userData) {
  const res = await fetch(`${API_BASE_URL}/api/auth/register`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(userData)
  });

  const data = await res.json();

  if (!res.ok) {
    throw new Error(data.detail || 'Registration failed.');
  }

  return data;
}

export async function verifyUserEmail({ email, code }) {
  const res = await fetch(`${API_BASE_URL}/api/auth/verify-email`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, code })
  });

  const data = await res.json();

  if (!res.ok) {
    throw new Error(data.detail || 'Email verification failed.');
  }

  return data;
}

export async function loginUser({ email, password }) {
  const res = await fetch(`${API_BASE_URL}/api/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password })
  });

  const data = await res.json();

  if (!res.ok) {
    throw new Error(data.detail || 'Login failed.');
  }

  return data;
}

export async function loginWithGoogleApi(googleData) {
  const res = await fetch(`${API_BASE_URL}/api/auth/google`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(googleData)
  });

  const data = await res.json();

  if (!res.ok) {
    throw new Error(data.detail || 'Google login failed.');
  }

  return data;
}

export async function getCurrentUser(token) {
  if (!token) return null;

  const isProd = isProductionDomain();

  if (
    isProd &&
    (!API_BASE_URL ||
      API_BASE_URL.includes('127.0.0.1') ||
      API_BASE_URL.includes('localhost'))
  ) {
    return null;
  }

  try {
    const controller =
      typeof AbortController !== 'undefined'
        ? new AbortController()
        : null;

    const timer = controller
      ? setTimeout(() => controller.abort(), 3500)
      : null;

    const res = await fetch(`${API_BASE_URL}/api/auth/me`, {
      headers: { 'Authorization': `Bearer ${token}` },
      signal: controller ? controller.signal : undefined
    });

    if (timer) clearTimeout(timer);

    if (res.status === 401) {
      return { unauthorized: true };
    }

    if (!res.ok) return null;
    return await res.json();
  } catch (err) {
    return null;
  }
}

export async function uploadProfilePhotoApi(token, photoData) {
  if (!token) throw new Error('Authentication required.');

  const isProd = isProductionDomain();

  if (
    isProd &&
    (!API_BASE_URL ||
      API_BASE_URL.includes('127.0.0.1') ||
      API_BASE_URL.includes('localhost'))
  ) {
    throw new Error('Profile photo upload requires backend connection.');
  }

  const res = await fetch(`${API_BASE_URL}/api/auth/profile-photo`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${token}`
    },
    body: JSON.stringify({ profile_photo: photoData })
  });

  const data = await res.json();

  if (!res.ok) {
    throw new Error(data.detail || 'Failed to update profile photo.');
  }

  return data;
}

export async function updateAvatarApi(token, avatarId) {
  if (!token) throw new Error('Authentication required.');

  const isProd = isProductionDomain();

  if (
    isProd &&
    (!API_BASE_URL ||
      API_BASE_URL.includes('127.0.0.1') ||
      API_BASE_URL.includes('localhost'))
  ) {
    return { user: { avatar_id: avatarId } };
  }

  const res = await fetch(`${API_BASE_URL}/api/auth/avatar`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${token}`
    },
    body: JSON.stringify({ avatar_id: avatarId })
  });

  const data = await res.json();

  if (!res.ok) {
    throw new Error(data.detail || 'Failed to update avatar.');
  }

  return data;
}

export async function fetchSavedPlans(token) {
  if (!token) return [];

  const isProd = isProductionDomain();

  if (
    isProd &&
    (!API_BASE_URL ||
      API_BASE_URL.includes('127.0.0.1') ||
      API_BASE_URL.includes('localhost'))
  ) {
    return [];
  }

  try {
    const controller =
      typeof AbortController !== 'undefined'
        ? new AbortController()
        : null;

    const timer = controller
      ? setTimeout(() => controller.abort(), 3500)
      : null;

    const res = await fetch(`${API_BASE_URL}/api/auth/plans`, {
      headers: { 'Authorization': `Bearer ${token}` },
      signal: controller ? controller.signal : undefined
    });

    if (timer) clearTimeout(timer);

    if (!res.ok) return [];
    return await res.json();
  } catch (err) {
    return [];
  }
}

export async function addSavedPlan(schemeId, token) {
  if (!token) throw new Error('Authentication required.');

  const isProd = isProductionDomain();

  if (
    isProd &&
    (!API_BASE_URL ||
      API_BASE_URL.includes('127.0.0.1') ||
      API_BASE_URL.includes('localhost'))
  ) {
    return { status: 'success', saved_plans: [schemeId] };
  }

  const controller =
    typeof AbortController !== 'undefined'
      ? new AbortController()
      : null;

  const timer = controller
    ? setTimeout(() => controller.abort(), 3500)
    : null;

  try {
    const res = await fetch(`${API_BASE_URL}/api/auth/plans/add`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`
      },
      signal: controller ? controller.signal : undefined,
      body: JSON.stringify({ scheme_id: schemeId })
    });

    if (timer) clearTimeout(timer);

    const data = await res.json();

    if (!res.ok) {
      throw new Error(data.detail || 'Failed to save scheme.');
    }

    return data;
  } catch (err) {
    if (timer) clearTimeout(timer);
    throw err;
  }
}

export async function removeSavedPlan(schemeId, token) {
  if (!token) throw new Error('Authentication required.');

  const isProd = isProductionDomain();

  if (
    isProd &&
    (!API_BASE_URL ||
      API_BASE_URL.includes('127.0.0.1') ||
      API_BASE_URL.includes('localhost'))
  ) {
    return { status: 'success', saved_plans: [] };
  }

  const controller =
    typeof AbortController !== 'undefined'
      ? new AbortController()
      : null;

  const timer = controller
    ? setTimeout(() => controller.abort(), 3500)
    : null;

  try {
    const res = await fetch(`${API_BASE_URL}/api/auth/plans/remove`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`
      },
      signal: controller ? controller.signal : undefined,
      body: JSON.stringify({ scheme_id: schemeId })
    });

    if (timer) clearTimeout(timer);

    const data = await res.json();

    if (!res.ok) {
      throw new Error(data.detail || 'Failed to remove scheme.');
    }

    return data;
  } catch (err) {
    if (timer) clearTimeout(timer);
    throw err;
  }
}

// ==========================================
// LIC MASTER API CLIENTS
// ==========================================

export async function fetchLicPlans(params = {}) {
  try {
    const query = new URLSearchParams();

    if (params.category && params.category !== 'all' && params.category !== 'ALL') {
      query.append('category', params.category);
    }

    if (params.search && params.search.trim()) {
      query.append('search', params.search.trim());
    }

    query.set('language', getSelectedLanguage());
    const url = `${API_BASE_URL}/api/v1/lic/plans?${query.toString()}`;
    const res = await fetch(url);

    if (!res.ok) throw new Error(`LIC API Error: ${res.statusText}`);
    return await res.json();
  } catch (err) {
    console.warn('Backend LIC API unavailable:', err);
    return null;
  }
}

export async function fetchLicPlanById(planId) {
  try {
    const language = encodeURIComponent(getSelectedLanguage());
    const res = await fetch(
      `${API_BASE_URL}/api/v1/lic/plans/${encodeURIComponent(planId)}?language=${language}`
    );

    if (!res.ok) throw new Error('LIC Plan not found');
    return await res.json();
  } catch (err) {
    console.warn(`Could not fetch LIC plan ${planId}:`, err);
    return null;
  }
}

export async function recommendLicPlans(profileData) {
  try {
    const res = await fetch(`${API_BASE_URL}/api/v1/lic/recommend`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...profileData, language: getSelectedLanguage() })
    });

    if (!res.ok) throw new Error('LIC Recommendation API error');
    return await res.json();
  } catch (err) {
    console.warn('LIC Recommendation API error:', err);
    return null;
  }
}

export async function fetchLicInfo() {
  try {
    const language = encodeURIComponent(getSelectedLanguage());
    const res = await fetch(`${API_BASE_URL}/api/v1/lic/info?language=${language}`);
    if (!res.ok) throw new Error('Could not fetch LIC information');
    return await res.json();
  } catch (err) {
    return null;
  }
}

// -------------------------------------------------------------
// Free Benefits & Assistance API
// -------------------------------------------------------------

export async function getFreeBenefits(params = {}, options = {}) {
  try {
    const query = new URLSearchParams();

    if (params.state && params.state !== 'all' && params.state !== 'ALL') {
      query.append('state', params.state);
    }

    if (params.level && params.level !== 'all' && params.level !== 'ALL') {
      query.append('level', params.level);
    }

    if (params.category && params.category !== 'all' && params.category !== 'ALL') {
      query.append('category', params.category);
    }

    if (params.benefit_type && params.benefit_type !== 'all' && params.benefit_type !== 'ALL') {
      query.append('benefit_type', params.benefit_type);
    }

    if (params.status && params.status !== 'all') {
      query.append('status', params.status);
    }

    if (params.include_discontinued) {
      query.append('include_discontinued', 'true');
    }

    if (params.q && params.q.trim()) {
      query.append('q', params.q.trim());
    }

    query.set('language', getSelectedLanguage());

    const url = `${API_BASE_URL}/api/v1/free-benefits?${query.toString()}`;

    return await dedupeCachedGet(
      `free_benefits:${url}`,
      async () => {
        const res = await fetch(
          url,
          options.signal ? { signal: options.signal } : undefined
        );

        if (!res.ok) {
          throw new Error(`Free Benefits API Error: ${res.statusText}`);
        }

        const data = await res.json();

        if (!Array.isArray(data)) {
          throw new Error('Invalid Free Benefits API payload');
        }

        return data;
      },
      {
        ttlMs: 15000,
        useCache: !options.noCache,
        signal: options.signal || null
      }
    );
  } catch (err) {
    if (err?.name === 'AbortError') throw err;

    console.warn(
      'Backend Free Benefits API unavailable, using verified local dataset:',
      err
    );

    return filterLocalFreeBenefits(params);
  }
}

export async function getFreeBenefitById(benefitId) {
  try {
    const language = encodeURIComponent(getSelectedLanguage());
    const res = await fetch(
      `${API_BASE_URL}/api/v1/free-benefits/${encodeURIComponent(benefitId)}?language=${language}`
    );

    if (!res.ok) {
      throw new Error(`Could not fetch Free Benefit ${benefitId}`);
    }

    return await res.json();
  } catch (err) {
    console.warn(
      `Error fetching Free Benefit ${benefitId}, using verified fallback:`,
      err
    );

    return (
      FALLBACK_FREE_BENEFITS.find(
        b => b.benefit_id === benefitId
      ) || null
    );
  }
}

export async function getLatestFreeBenefits(limit = 4) {
  try {
    return await dedupeCachedGet(
      `free_benefits:latest:${limit}`,
      async () => {
        const res = await fetch(
          `${API_BASE_URL}/api/v1/free-benefits/latest?limit=${limit}`
        );

        if (!res.ok) {
          throw new Error('Could not fetch latest free benefits');
        }

        const data = await res.json();

        const activeFallback = FALLBACK_FREE_BENEFITS
          .filter(b => b.status === 'active_listed')
          .slice(0, limit);

        return Array.isArray(data) && data.length > 0
          ? data
          : activeFallback;
      }
    );
  } catch (err) {
    console.warn(
      'Error fetching latest free benefits, using verified fallback:',
      err
    );

    return FALLBACK_FREE_BENEFITS
      .filter(b => b.status === 'active_listed')
      .slice(0, limit);
  }
}

export async function evaluateFreeBenefitEligibility(payload) {
  try {
    const res = await fetch(
      `${API_BASE_URL}/api/v1/free-benefits/evaluate`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      }
    );

    if (!res.ok) {
      throw new Error('Free Benefits evaluation API error');
    }

    return await res.json();
  } catch (err) {
    console.warn('Free Benefits evaluation error:', err);
    return null;
  }
}

// -------------------------------------------------------------
// Financial Journey & Smart Budget API
// -------------------------------------------------------------

/**
 * Calculate 50/30/20 budget allocations, disposable surplus, and 100-point Health Score.
 * Accessible to public guest visitors without requiring authentication.
 */
export async function calculateFinancialHealth(input) {
  try {
    const res = await fetch(`${API_BASE_URL}/api/financial/calculate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(input)
    });

    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));

      throw new Error(
        errData.detail || `Financial calculation error: ${res.statusText}`
      );
    }

    return await res.json();
  } catch (err) {
    console.warn(
      'Backend financial calculation API unavailable, using verified local engine:',
      err
    );

    return calculateLocalFinancialHealth(input);
  }
}

/**
 * Save or update the authenticated user's financial profile and health calculation.
 * Strictly isolated by the authenticated user's session token.
 */
export async function saveFinancialProfile(input, token) {
  const authToken =
    token ||
    (typeof localStorage !== 'undefined'
      ? localStorage.getItem('sanchay_auth_token')
      : null);

  if (!authToken) {
    throw new Error('Authentication required to save financial profile.');
  }

  const res = await fetch(`${API_BASE_URL}/api/financial/my-health`, {
    method: 'PUT',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${authToken}`
    },
    body: JSON.stringify(input)
  });

  const data = await res.json();

  if (!res.ok) {
    throw new Error(data.detail || 'Failed to save financial profile.');
  }

  return data;
}

/**
 * Retrieve the authenticated user's saved financial journey.
 * Strictly isolated by the authenticated user's session token.
 */
export async function fetchFinancialHealth(token) {
  const authToken =
    token ||
    (typeof localStorage !== 'undefined'
      ? localStorage.getItem('sanchay_auth_token')
      : null);

  if (!authToken) {
    return {
      status: 'unauthenticated',
      has_data: false,
      financial_journey: null
    };
  }

  try {
    const res = await fetch(`${API_BASE_URL}/api/financial/my-health`, {
      headers: { 'Authorization': `Bearer ${authToken}` }
    });

    if (!res.ok) {
      if (res.status === 401) {
        return {
          unauthorized: true,
          has_data: false,
          financial_journey: null
        };
      }

      return null;
    }

    return await res.json();
  } catch (err) {
    console.warn('Could not fetch saved financial health:', err);
    return null;
  }
}
