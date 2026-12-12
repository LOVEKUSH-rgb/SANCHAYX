import React, { useState, useEffect, useCallback, useRef } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { Navbar } from '../components/layout/Navbar';
import { Footer } from '../components/layout/Footer';
import { SakhiFloatingButton } from '../components/assistant/SakhiFloatingButton';
import { SakhiChatPanel } from '../components/assistant/SakhiChatPanel';
import { ProductDetailsModal } from '../components/common/ProductDetailsModal';
import { getSchemeImage } from '../data/schemeImages';
import { postRecommendation } from '../services/api';
import { Sparkles, ArrowRight, RefreshCw, ExternalLink, AlertTriangle, ArrowLeftRight, ShieldCheck, MapPin, FileText, Info } from 'lucide-react';
import { useLanguage } from '../context/LanguageContext';
import { localizeScheme, getLocalizedCategory } from '../utils/contentLocalizer';
import {
  getOperationalWindowStatus,
  getProductTypeMeta,
  getFreshnessTrustInfo,
  getCatalogSourceMeta,
  formatTrustBadgeText,
} from '../utils/schemeMetadata';
import {
  isMinorBeneficiary,
  getSavingFor,
  getPersona,
  getLifeStageOption,
} from '../utils/goalCompatibility';
import {
  buildRecommendationRequestKey,
  shouldReuseCachedRecommendation,
} from '../utils/goalPreferences';

function getTrustToneClass(tone) {
  if (tone === 'red') return 'text-red-300';
  if (tone === 'amber') return 'text-amber-300';
  if (tone === 'slate') return 'text-slate-400';
  return 'text-emerald-300';
}

function formatRecommendationItem(item, currentLang) {
  const fin = item.financial || {};
  const ben = item.benefits || {};
  const verStatus = String(item.verification_status || 'UNVERIFIED').toUpperCase();
  const jurisdictionLabel =
    item.jurisdiction_label ||
    (item.state && item.state !== 'All India' ? `State: ${item.state}` : 'Central Government');
  const reqDocs = Array.isArray(item.required_documents) ? item.required_documents : [];
  const keyConditions = Array.isArray(item.key_eligibility_conditions) ? item.key_eligibility_conditions : [];
  const missingInfo = Array.isArray(item.missing_information) ? item.missing_information : [];
  const matchReasons = Array.isArray(item.match_reasons) && item.match_reasons.length > 0
    ? item.match_reasons
    : (item.why_it_fits ? [item.why_it_fits] : []);

  return {
    ...item,
    id: item.scheme_id || item.id,
    scheme_id: item.scheme_id || item.id,
    name: typeof item.name === 'object' ? (item.name[currentLang] || item.name.en) : item.name,
    shortName: item.short_name || item.name,
    category: item.category,
    fitScore: item.fit_score || 0,
    matchTier: item.match_tier || 'strong',
    matchLabel:
      item.match_label ||
      (item.match_tier === 'potential'
        ? 'Potential match — additional verification needed'
        : 'Strong profile match'),
    jurisdictionLabel,
    jurisdictionLevel: item.jurisdiction_level || 'central',
    officialAuthority: item.authority || 'Government of India',
    authority: item.authority || 'Government of India',
    officialSourceUrl: item.official_url || null,
    official_url: item.official_url || null,
    applicationUrl: item.application_url || null,
    application_url: item.application_url || null,
    verificationStatus: verStatus,
    lastVerifiedDate: item.last_verified_date || null,
    descriptionSimple: item.short_description || ben.summary,
    full_description: item.full_description || ben.summary,
    currentInterestRate: ben.interest_rate || ben.amount || 'Statutory Benefit',
    taxBenefit: fin.tax_treatment || ben.tax_benefit || 'See official guidelines',
    minimumContribution: fin.minimum_contribution ?? null,
    maximumContribution: fin.maximum_contribution ?? null,
    lockInYears: fin.lock_in_years || 0,
    benefits: ben,
    financial: fin,
    eligibility: item.eligibility || {},
    whyFits: item.why_it_fits || item.short_description,
    matchReasons,
    keyEligibilityConditions: keyConditions,
    missingInformation: missingInfo,
    requiredDocuments: reqDocs,
    isInsurance: item.is_insurance,
  };
}

function safeParseStorage(raw, fallback) {
  if (!raw) return fallback;
  try {
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === 'object' ? parsed : fallback;
  } catch (_err) {
    return fallback;
  }
}

export const RecommendationsPage = () => {
  const navigate = useNavigate();
  const { t, currentLang } = useLanguage();
  const [selectedItem, setSelectedItem] = useState(null);
  const [sakhiChatOpen, setSakhiChatOpen] = useState(false);
  const [loading, setLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState(null);
  const [recommendationResult, setRecommendationResult] = useState(null);
  const abortControllerRef = useRef(null);
  const isMountedRef = useRef(true);

  const profileRaw = sessionStorage.getItem('sanchay_profile');
  const goalRaw = sessionStorage.getItem('sanchay_goal');
  const prefRaw = sessionStorage.getItem('sanchay_preferences');

  const loadRecommendations = useCallback(async (forceRefresh = false) => {
    const searchParams = new URLSearchParams(window.location.search);
    const schemeId = searchParams.get('schemeId');
    const suffix = schemeId ? `?schemeId=${schemeId}` : '';

    if (!profileRaw) {
      navigate(`/profile${suffix}`, { replace: true });
      return;
    }

    const parsedProfile = safeParseStorage(profileRaw, null);
    if (!parsedProfile) {
      navigate(`/profile${suffix}`, { replace: true });
      return;
    }

    const parsedGoal = safeParseStorage(goalRaw, null);
    if (!parsedGoal?.goal && !schemeId) {
      navigate(`/goal${suffix}`, { replace: true });
      return;
    }

    const requestKey = buildRecommendationRequestKey({
      profileRaw,
      goalRaw,
      prefRaw,
      schemeId,
    });

    if (!forceRefresh) {
      const cached = safeParseStorage(sessionStorage.getItem('sanchay_recommendation_result'), null);
      if (shouldReuseCachedRecommendation(cached, requestKey)) {
        if (isMountedRef.current) {
          setErrorMessage(null);
          setRecommendationResult(cached);
          setLoading(false);
        }
        return;
      }
    }

    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
    }
    const controller = new AbortController();
    abortControllerRef.current = controller;

    if (isMountedRef.current) {
      setLoading(true);
      setErrorMessage(null);
    }

    try {
      const profileObj = safeParseStorage(profileRaw, { age: 25, gender: 'any', residency_status: 'resident' });
      const goalObj = safeParseStorage(goalRaw, { goal: 'wealth' });
      const prefObj = safeParseStorage(prefRaw, {
        monthly_budget: 2000,
        horizon_years: 10,
        liquidity_preference: 'medium',
        tax_preference: true
      });

      const searchParams = new URLSearchParams(window.location.search);
      const schemeId = searchParams.get('schemeId');

      const res = await postRecommendation(profileObj, goalObj, prefObj, 'all', schemeId, {
        timeoutMs: 10000,
        signal: controller.signal
      });

      if (controller.signal.aborted || !isMountedRef.current) return;

      if (!res || (!Array.isArray(res.recommendations) && res.recommendation_type !== 'no_exact_match')) {
        throw new Error('Received an invalid recommendation response.');
      }

      const resultWithKey = { ...res, _requestKey: requestKey };
      setRecommendationResult(resultWithKey);
      try {
        sessionStorage.setItem('sanchay_recommendation_result', JSON.stringify(resultWithKey));
      } catch (_storageErr) {
        // Non-blocking storage quota error
      }
    } catch (err) {
      if (!isMountedRef.current || (err?.name === 'AbortError' && err?.code !== 'TIMEOUT')) return;
      console.warn('Recommendation API call error:', err);
      setErrorMessage(err?.message || 'Unable to calculate recommendations right now. Please try again.');
    } finally {
      if (isMountedRef.current) {
        setLoading(false);
      }
    }
  }, [profileRaw, goalRaw, prefRaw, navigate]);

  useEffect(() => {
    isMountedRef.current = true;
    loadRecommendations(false);
    return () => {
      isMountedRef.current = false;
      if (abortControllerRef.current) {
        abortControllerRef.current.abort();
      }
    };
  }, [loadRecommendations]);

  const profile = safeParseStorage(profileRaw, { age: 25, gender: 'any', residency_status: 'resident' });
  const goal = safeParseStorage(goalRaw, { goal: 'wealth', other_goals: [] });
  const preferences = safeParseStorage(prefRaw, { monthly_budget: 2000, horizon_years: 10 });
  const isMinorProfile = isMinorBeneficiary(getSavingFor(profile));
  const lifeStageMeta = getLifeStageOption(getPersona(profile), isMinorProfile ? 'minor' : 'self');
  const otherGoalsList = Array.isArray(goal.other_goals || goal.secondary_goals)
    ? (goal.other_goals || goal.secondary_goals)
    : [];
  const primaryGoalLabel = (isMinorProfile && goal.goal === 'marriage')
    ? 'Future Financial Security'
    : String(goal.goal || 'wealth').replace(/_/g, ' ');
  const dataSourceMode = recommendationResult?.data_source || (recommendationResult?.recommendation_id?.startsWith('local_rec_') ? 'offline_fallback' : 'backend_catalog');
  const isOfflineMode = dataSourceMode === 'offline_fallback';
  const catalogSourceMeta = getCatalogSourceMeta(dataSourceMode);

  // Parse Recommendations from Result
  let topMatch = null;
  let otherMatches = [];
  let closestFits = [];
  let isNoMatch = false;

  if (recommendationResult) {
    closestFits = (recommendationResult.closest_fits || []).map((item) =>
      formatRecommendationItem({ ...item, match_tier: 'potential' }, currentLang)
    );

    if (
      recommendationResult.recommendation_type === 'no_exact_match' ||
      (Array.isArray(recommendationResult.recommendations) && recommendationResult.recommendations.length === 0)
    ) {
      isNoMatch = true;
    } else if (recommendationResult.recommendations && recommendationResult.recommendations.length > 0) {
      const apiTop = formatRecommendationItem(recommendationResult.recommendations[0], currentLang);
      const topFin = apiTop.financial || {};
      const topBreakdown = recommendationResult.recommendations[0].breakdown || {};

      topMatch = {
        ...apiTop,
        fitScore: apiTop.fitScore || 90,
        monthlyTarget: preferences.monthly_budget || preferences.monthlyBudget || 2000,
        horizon: preferences.horizon_years || preferences.horizonYears || 10,
        whyItFitsReasons: [
          {
            label: t('recommendations.goalMatch', 'Goal Relevance'),
            score: Math.round(topBreakdown.goal_score || 95),
            text: `Aligned with your '${goal.goal || 'Savings'}' objective.`
          },
          {
            label: t('recommendations.statutoryEligibility', 'Profile Criteria Checked'),
            score: Math.round(topBreakdown.eligibility_score || 90),
            text: `Matched against Age (${profile.age} yrs), Residency (${profile.residency_status === 'nri' ? 'NRI' : 'Resident'})${profile.state ? `, Jurisdiction (${profile.state})` : ''}. Official rules still apply at application.`
          },
          {
            label: t('recommendations.budgetFit', 'Budget Fit'),
            score: Math.round(topBreakdown.monthly_budget_score || 90),
            text: `Evaluated against ₹${(preferences.monthly_budget || preferences.monthlyBudget || 2000).toLocaleString('en-IN')}/mo capacity.`
          },
          {
            label: t('recommendations.timeHorizon', 'Time Horizon'),
            score: Math.round(topBreakdown.time_horizon_score || 90),
            text: `Checked against your ${preferences.horizon_years || preferences.horizonYears || 10}-year planning horizon.`
          },
        ]
      };

      otherMatches = recommendationResult.recommendations
        .slice(1)
        .map((item) => formatRecommendationItem(item, currentLang));
    }
  }

  return (
    <div className="min-h-screen bg-[#060b08] text-slate-100 flex flex-col selection:bg-emerald-600 selection:text-white">
      <Navbar />

      <main className="flex-1 py-10 sm:py-16">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          
          {/* Header Bar */}
          <div className="flex flex-col md:flex-row md:items-end justify-between gap-6 mb-10 pb-6 border-b border-emerald-500/15">
            <div>
              <div className="inline-flex items-center gap-2 px-3.5 py-1 rounded-full bg-emerald-950/80 text-emerald-300 text-xs font-mono font-bold uppercase tracking-wider mb-3 border border-emerald-500/30">
                <Sparkles className="w-3.5 h-3.5 text-emerald-400" />
                <span>Deterministic Recommendation Engine</span>
              </div>
              <h1 className="font-serif font-extrabold text-3xl sm:text-4xl lg:text-5xl text-white tracking-tight">
                {t('recommendations.title', 'Your Matched Financial & Scheme Guidance')}
              </h1>
              <p className="text-sm sm:text-base text-slate-400 mt-2">
                {isMinorProfile
                  ? (
                    <>
                      Planning for <strong className="text-white">Child / Dependent Minor (Age {profile.child_age ?? 'Not set'} yrs)</strong>
                      {lifeStageMeta?.title ? <> ({lifeStageMeta.title})</> : null} • Guardian Age {profile.age ?? 'Not set'}, Primary Goal: <strong className="capitalize text-emerald-400">{primaryGoalLabel}</strong>
                      {otherGoalsList.length > 0 ? <>, Other Goals: <strong className="capitalize text-slate-200">{otherGoalsList.join(', ')}</strong></> : null}
                      , Budget: <strong className="text-emerald-400 font-mono">₹{(preferences.monthly_budget ?? preferences.monthlyBudget ?? 2000).toLocaleString('en-IN')}/mo</strong>, Horizon: <strong className="text-white font-mono">{preferences.horizon_years ?? preferences.horizonYears ?? 10} yrs</strong>
                    </>
                  )
                  : (
                    <>
                      Matched for <strong className="text-white">{lifeStageMeta?.title || 'Myself'}</strong> • Age {profile.age}, {profile.residency_status === 'nri' ? 'NRI' : 'Indian Resident'}, Primary Goal: <strong className="capitalize text-emerald-400">{primaryGoalLabel}</strong>
                      {otherGoalsList.length > 0 ? <>, Other Goals: <strong className="capitalize text-slate-200">{otherGoalsList.join(', ')}</strong></> : null}
                      , {goal.goal === 'business' ? 'Repayment Capacity' : 'Budget'}: <strong className="text-emerald-400 font-mono">₹{(preferences.monthly_budget ?? preferences.monthlyBudget ?? 2000).toLocaleString('en-IN')}/mo</strong>, Horizon: <strong className="text-white font-mono">{preferences.horizon_years ?? preferences.horizonYears ?? 10} yrs</strong>
                    </>
                  )}
              </p>
              {recommendationResult && (
                <div className="mt-2 inline-flex flex-wrap items-center gap-2 text-[11px] font-mono">
                  <span className={`px-2.5 py-0.5 rounded-full border ${isOfflineMode ? 'bg-amber-950/60 text-amber-300 border-amber-500/30' : 'bg-emerald-950/60 text-emerald-300 border-emerald-500/30'}`}>
                    {catalogSourceMeta.label}
                  </span>
                </div>
              )}
            </div>

            <div className="flex items-center gap-3">
              <Link
                to="/preferences"
                className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-[#08120d] border border-emerald-500/25 hover:border-emerald-400/50 hover:bg-[#101e17] text-xs font-mono font-bold uppercase text-slate-300 hover:text-white transition-colors shadow-2xs"
              >
                <RefreshCw className="w-3.5 h-3.5 text-emerald-400" />
                <span>{t('recommendations.recalculate', 'Adjust Parameters')}</span>
              </Link>
            </div>
          </div>

          {/* Loading State */}
          {loading && (
            <div className="text-center py-20 bg-[#0c1611]/90 rounded-3xl border border-emerald-500/20 shadow-2xl backdrop-blur-sm">
              <div className="w-14 h-14 rounded-full bg-emerald-950/80 text-emerald-400 border border-emerald-500/30 flex items-center justify-center mx-auto mb-4 animate-pulse">
                <Sparkles className="w-7 h-7" />
              </div>
              <h3 className="font-serif font-bold text-xl text-white">{t('common.loading', 'Calculating Eligibility & Fit Scores...')}</h3>
              <p className="text-xs text-slate-400 mt-1">Applying statutory rules from official gazettes</p>
            </div>
          )}

          {/* ZERO MATCH FLOW */}
          {!loading && isNoMatch && (
            <div className="bg-[#0c1611]/90 rounded-3xl p-8 sm:p-12 border border-amber-500/30 shadow-2xl mb-12 space-y-6 backdrop-blur-sm">
              <div className="flex items-start gap-4">
                <div className="w-12 h-12 rounded-2xl bg-amber-950/60 text-amber-400 border border-amber-500/30 flex items-center justify-center shrink-0">
                  <AlertTriangle className="w-6 h-6" />
                </div>
                <div className="space-y-2">
                  <h2 className="font-serif font-extrabold text-2xl sm:text-3xl text-white">
                    {t('recommendations.noMatchTitle', 'No Exact Match Found')}
                  </h2>
                  <p className="text-sm text-slate-300 leading-relaxed">
                    {recommendationResult.explanation || t('recommendations.noMatchDesc', 'Based on your input parameters, no matching active scheme met 100% of the goal and statutory criteria:')}
                  </p>
                  
                  {recommendationResult.failed_reasons && recommendationResult.failed_reasons.length > 0 && (
                    <ul className="list-disc list-inside text-xs text-amber-300 font-mono space-y-1 pt-2">
                      {[...new Set(recommendationResult.failed_reasons)].slice(0, 6).map((r, idx) => (
                        <li key={idx}>{r}</li>
                      ))}
                    </ul>
                  )}

                  <div className="flex flex-wrap items-center gap-3 pt-4">
                    <Link
                      to="/preferences"
                      className="px-4 py-2 rounded-xl bg-amber-600 hover:bg-amber-500 text-white text-xs font-bold uppercase tracking-wider transition-colors"
                    >
                      Adjust Preferences
                    </Link>
                    <Link
                      to="/schemes"
                      className="px-4 py-2 rounded-xl bg-[#08120d] border border-emerald-500/25 hover:border-emerald-400/50 text-slate-200 text-xs font-bold uppercase tracking-wider transition-colors"
                    >
                      Browse All Schemes
                    </Link>
                  </div>
                </div>
              </div>

              {/* Closest Eligible Options */}
              {closestFits.length > 0 && (
                <div className="pt-6 border-t border-emerald-500/15">
                  <h3 className="font-serif font-bold text-lg text-white mb-1">
                    {t('recommendations.closestMatches', 'Closest Relevant Alternatives — Verification or Goal Caveats Apply')}
                  </h3>
                  <p className="text-xs text-slate-400 mb-4">
                    Each option below requires additional confirmation (e.g., girl-child status) or is a general savings/investment instrument rather than a dedicated welfare scheme for this goal.
                  </p>
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                    {closestFits.map((item) => {
                      const loc = localizeScheme(item, currentLang);
                      const typeMeta = getProductTypeMeta(item);
                      const opMeta = getOperationalWindowStatus(item);
                      return (
                        <div key={item.scheme_id} className="p-5 rounded-2xl bg-[#08120d] border border-emerald-500/20 flex flex-col justify-between space-y-3">
                          <div className="space-y-2">
                            <div className="flex flex-wrap items-center gap-1.5 text-[10px] font-mono font-bold">
                              <span className="uppercase text-emerald-300 bg-emerald-950/60 border border-emerald-500/25 px-2 py-0.5 rounded">{typeMeta.label}</span>
                              <span className="uppercase text-slate-300 bg-[#060b08] border border-emerald-500/15 px-2 py-0.5 rounded">{opMeta.label}</span>
                            </div>
                            <span className="text-[10px] font-mono font-bold uppercase text-slate-400 block">
                              {loc.displayCategory || getLocalizedCategory(item.category, currentLang)} • {item.jurisdictionLabel}
                            </span>
                            <h4 className="font-serif font-bold text-base text-white">{loc.displayName || item.name}</h4>
                            <p className="text-xs text-slate-400">{loc.displayDescription || item.short_description}</p>
                            {item.missingInformation?.[0] && (
                              <p className="text-[11px] text-amber-300 bg-amber-950/30 border border-amber-500/20 rounded-lg p-2">
                                <strong>Why not exact match: </strong>{item.missingInformation[0]}
                              </p>
                            )}
                          </div>
                          <button
                            onClick={() => setSelectedItem(item)}
                            className="inline-flex items-center gap-1 text-xs font-bold text-emerald-400 hover:text-emerald-300 uppercase cursor-pointer"
                          >
                            <span>{t('recommendations.viewDetails', 'Review Scheme')}</span>
                            <ArrowRight className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* TOP MATCH HERO CARD */}
          {!loading && topMatch && (() => {
            const locTop = localizeScheme(topMatch, currentLang);
            const topTitle = locTop.displayName || topMatch.name;
            const topDesc = locTop.displayDescription || topMatch.descriptionSimple;
            const topCategory = locTop.displayCategory || getLocalizedCategory(topMatch.category, currentLang);
            const topTypeMeta = getProductTypeMeta(topMatch);
            const topOpMeta = getOperationalWindowStatus(topMatch);
            const topTrustInfo = getFreshnessTrustInfo(topMatch);
            const topTrustLabel = formatTrustBadgeText(topMatch);

            return (
              <div className="bg-[#0c1611]/95 rounded-3xl border border-emerald-500/40 shadow-2xl backdrop-blur-sm overflow-hidden mb-12">
                <div className="grid grid-cols-1 lg:grid-cols-12">
                  
                  {/* Left: Large Photo Banner */}
                  <div className="lg:col-span-5 relative h-72 lg:h-auto min-h-[320px] bg-[#060b08] overflow-hidden flex items-center justify-center border-b lg:border-b-0 lg:border-r border-emerald-500/20">
                    <img
                      src={getSchemeImage(topMatch.id || topMatch.shortName, topMatch.category, topMatch.name)?.url || '/schemes/_fallback.svg'}
                      alt={topTitle}
                      onError={(e) => {
                        e.target.onerror = null;
                        e.target.src = '/schemes/_fallback.svg';
                      }}
                      className="w-full h-full object-contain p-6"
                    />
                    <div className="absolute inset-0 bg-gradient-to-t from-[#060b08] via-transparent to-transparent pointer-events-none" />
                    
                    {/* Top Badges */}
                    <div className="absolute top-4 left-4 right-4 flex flex-wrap items-center justify-between gap-2">
                      <span className="px-3 py-1 rounded-full bg-emerald-500 text-black font-mono font-extrabold text-[10px] uppercase tracking-wider shadow-md">
                        ★ Strong Profile Match ({topMatch.fitScore}% Fit)
                      </span>
                      <span className="px-2.5 py-1 rounded-full bg-[#0c1611]/90 text-emerald-300 border border-emerald-500/40 font-mono font-bold text-[10px] uppercase inline-flex items-center gap-1">
                        <MapPin className="w-3 h-3" />
                        <span>{topMatch.jurisdictionLabel}</span>
                      </span>
                    </div>

                    <div className="absolute bottom-4 left-6 right-6 text-white">
                      <span className="text-[10px] font-mono text-emerald-400 uppercase tracking-widest block font-bold">Main Benefit / Yield</span>
                      <span className="font-serif font-extrabold text-xl sm:text-2xl text-emerald-300 font-mono">{topMatch.currentInterestRate}</span>
                    </div>
                  </div>

                  {/* Right: Detailed Match Evaluation */}
                  <div className="lg:col-span-7 p-6 sm:p-10 flex flex-col justify-between space-y-6">
                    <div>
                      <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="text-xs font-mono font-bold uppercase tracking-wider text-emerald-300 bg-emerald-950/80 px-3 py-1 rounded-full border border-emerald-500/30">
                            {topCategory}
                          </span>
                          <span className="text-[11px] font-mono font-bold uppercase tracking-wider text-slate-200 bg-[#08120d] px-2.5 py-1 rounded-full border border-emerald-500/20">
                            {topTypeMeta.label}
                          </span>
                          <span className="text-[11px] font-mono font-bold uppercase tracking-wider text-emerald-300 bg-[#08120d] px-2.5 py-1 rounded-full border border-emerald-500/20">
                            {topOpMeta.label}
                          </span>
                        </div>
                        <span className={`text-xs font-mono font-bold inline-flex items-center gap-1 ${getTrustToneClass(topTrustInfo.tone)}`}>
                          <ShieldCheck className="w-3.5 h-3.5" />
                          <span>{topTrustLabel}</span>
                        </span>
                      </div>

                      {isMinorProfile && (
                        <div className="mb-3 px-3 py-2 rounded-xl bg-emerald-950/35 border border-emerald-500/20 text-[11px] text-emerald-200">
                          <strong>Parent / Guardian Action:</strong> Apply via parent or natural guardian with child’s birth/school proof and guardian KYC on the official portal.
                        </div>
                      )}

                      <h2 className="font-serif font-extrabold text-2xl sm:text-3xl text-white">
                        {topTitle}
                      </h2>
                      <p className="text-xs sm:text-sm text-slate-400 mt-2 leading-relaxed">
                        {topDesc}
                      </p>

                      {/* Key Eligibility Conditions & Documents */}
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 mt-4 text-xs">
                        {topMatch.keyEligibilityConditions?.length > 0 && (
                          <div className="p-3 rounded-xl bg-[#08120d] border border-emerald-500/15">
                            <span className="font-mono font-bold text-[10px] uppercase text-emerald-400 block mb-1">Key Eligibility Conditions</span>
                            <ul className="space-y-0.5 text-slate-300 list-disc list-inside">
                              {topMatch.keyEligibilityConditions.slice(0, 3).map((cond, i) => (
                                <li key={i}>{cond}</li>
                              ))}
                            </ul>
                          </div>
                        )}
                        <div className="p-3 rounded-xl bg-[#08120d] border border-emerald-500/15">
                          <span className="font-mono font-bold text-[10px] uppercase text-emerald-400 block mb-1">Required Documents & Source</span>
                          <p className="text-slate-300">
                            {topMatch.requiredDocuments?.length > 0
                              ? topMatch.requiredDocuments.join(', ')
                              : 'Confirm exact document checklist on the official government portal.'}
                          </p>
                          <p className="text-[11px] text-slate-400 mt-1">Authority: {topMatch.authority}</p>
                        </div>
                      </div>

                      {/* Breakdown Reasons */}
                      <div className="mt-5 space-y-3">
                        <h3 className="font-serif font-bold text-sm text-white flex items-center gap-1.5">
                          <Sparkles className="w-4 h-4 text-emerald-400" />
                          <span>{t('recommendations.whyThisFits', 'Why this matches your profile (indicative — final approval by official authority)')}</span>
                        </h3>
                        {topMatch.whyItFitsReasons.map((reason, idx) => (
                          <div key={idx} className="space-y-1">
                            <div className="flex items-center justify-between text-xs font-bold">
                              <span className="text-slate-200">{reason.label}</span>
                              <span className="font-mono text-emerald-400">{reason.score}%</span>
                            </div>
                            <div className="h-1.5 w-full bg-emerald-950/60 rounded-full overflow-hidden border border-emerald-500/20">
                              <div className="h-full bg-emerald-500 rounded-full" style={{ width: `${reason.score}%` }} />
                            </div>
                            <p className="text-[11px] text-slate-400">{reason.text}</p>
                          </div>
                        ))}
                      </div>
                    </div>

                    {/* CTAs */}
                    <div className="pt-4 border-t border-emerald-500/15 flex flex-wrap items-center justify-between gap-3">
                      <button
                        onClick={() => setSelectedItem(topMatch)}
                        className="px-6 py-3 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-extrabold text-xs uppercase tracking-wider shadow-lg shadow-emerald-950/50 transition-all cursor-pointer"
                      >
                        {t('recommendations.viewDetails', 'View Full Details')}
                      </button>

                      <div className="flex flex-wrap items-center gap-2">
                        <Link
                          to={`/compare?scheme1=${topMatch.id || topMatch.scheme_id || ''}&scheme2=${otherMatches[0]?.id || otherMatches[0]?.scheme_id || ''}&scheme3=${otherMatches[1]?.id || otherMatches[1]?.scheme_id || ''}`}
                          className="px-4 py-2.5 rounded-xl bg-[#08120d] border border-emerald-500/25 text-white text-xs font-bold uppercase tracking-wider hover:border-emerald-400/60 hover:bg-[#101e17] flex items-center gap-1.5 transition-colors"
                        >
                          <ArrowLeftRight className="w-3.5 h-3.5 text-emerald-400" />
                          <span>{t('nav.compare', 'Compare Recommendations')}</span>
                        </Link>

                        {topMatch.officialSourceUrl && (
                          <a
                            href={topMatch.officialSourceUrl}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="px-4 py-2.5 rounded-xl bg-emerald-950/80 border border-emerald-500/30 text-emerald-300 text-xs font-bold uppercase tracking-wider hover:bg-emerald-900/80 flex items-center gap-1.5 transition-colors"
                          >
                            <span>{t('recommendations.officialSource', 'Official Source')}</span>
                            <ExternalLink className="w-3.5 h-3.5" />
                          </a>
                        )}

                        {topMatch.applicationUrl && (
                          <a
                            href={topMatch.applicationUrl}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="px-4 py-2.5 rounded-xl bg-emerald-600/90 text-white text-xs font-bold uppercase tracking-wider hover:bg-emerald-500 flex items-center gap-1.5 transition-colors"
                          >
                            <span>Apply Online</span>
                            <ExternalLink className="w-3.5 h-3.5" />
                          </a>
                        )}
                      </div>
                    </div>

                  </div>

                </div>
              </div>
            );
          })()}

          {/* OTHER STRONG MATCHES */}
          {!loading && otherMatches.length > 0 && (
            <div className="mb-12">
              <div className="flex flex-wrap items-center justify-between gap-2 mb-6">
                <h3 className="font-serif font-extrabold text-2xl text-white">
                  {t('recommendations.topMatches', 'Additional Strong Profile Matches')}
                </h3>
                <span className="text-xs font-mono text-emerald-400 font-bold">
                  {otherMatches.length + 1} strong matches ranked by relevance
                </span>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
                {otherMatches.map((scheme) => {
                  const loc = localizeScheme(scheme, currentLang);
                  const sTitle = loc.displayName || scheme.name;
                  const sDesc = loc.displayDescription || scheme.descriptionSimple;
                  const sCategory = loc.displayCategory || getLocalizedCategory(scheme.category, currentLang);
                  const sTypeMeta = getProductTypeMeta(scheme);
                  const sOpMeta = getOperationalWindowStatus(scheme);
                  const sTrustInfo = getFreshnessTrustInfo(scheme);
                  const sTrustLabel = formatTrustBadgeText(scheme);

                  return (
                    <div
                      key={scheme.id}
                      className="bg-[#0c1611]/90 rounded-2xl border border-emerald-500/20 shadow-lg hover:shadow-emerald-950/50 hover:border-emerald-400/60 hover:bg-[#101e17] transition-all p-6 flex flex-col justify-between space-y-4"
                    >
                      <div className="space-y-3">
                        <div className="flex flex-wrap items-center justify-between gap-1.5 text-[11px] font-mono font-bold text-slate-400">
                          <span className="uppercase text-emerald-300 bg-emerald-950/80 border border-emerald-500/30 px-2.5 py-0.5 rounded-full">{sCategory}</span>
                          <span className="text-emerald-400 font-extrabold">{scheme.fitScore}% Fit</span>
                        </div>
                        <div className="flex flex-wrap items-center gap-1.5 text-[10px] font-mono">
                          <span className="px-2 py-0.5 rounded bg-emerald-950/60 text-emerald-300 border border-emerald-500/20">
                            {sTypeMeta.label}
                          </span>
                          <span className="px-2 py-0.5 rounded bg-[#060b08] text-slate-300 border border-emerald-500/15">
                            {sOpMeta.label}
                          </span>
                          <span className="px-2 py-0.5 rounded bg-[#060b08] text-slate-300 border border-emerald-500/15">
                            {scheme.jurisdictionLabel}
                          </span>
                        </div>
                        <h4 className="font-serif font-extrabold text-lg text-white">{sTitle}</h4>
                        <p className="text-xs text-slate-400 line-clamp-2">{sDesc}</p>

                        <div className="p-2.5 rounded-xl bg-[#060b08] border border-emerald-500/15 space-y-1 text-xs">
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-slate-400 font-mono">Benefit:</span>
                            <span className="font-bold text-emerald-400 font-mono text-right">{scheme.currentInterestRate}</span>
                          </div>
                          {scheme.matchReasons?.[0] && (
                            <p className="text-[11px] text-slate-300 pt-1 border-t border-emerald-500/10">
                              <strong className="text-emerald-400">Why it matches: </strong>{scheme.matchReasons[0]}
                            </p>
                          )}
                          {scheme.keyEligibilityConditions?.[0] && (
                            <p className="text-[11px] text-slate-400">
                              <strong>Key criteria: </strong>{scheme.keyEligibilityConditions.slice(0, 2).join(' • ')}
                            </p>
                          )}
                          <p className={`text-[10px] font-mono ${getTrustToneClass(sTrustInfo.tone)}`}>
                            {sTrustLabel}
                          </p>
                        </div>
                      </div>

                      <div className="pt-3 border-t border-emerald-500/15 flex flex-wrap items-center justify-between gap-2">
                        <button
                          onClick={() => setSelectedItem(scheme)}
                          className="text-xs font-bold text-slate-300 hover:text-emerald-400 uppercase cursor-pointer"
                        >
                          {t('recommendations.viewDetails', 'View Details →')}
                        </button>
                        <div className="flex items-center gap-3">
                          {scheme.officialSourceUrl && (
                            <a
                              href={scheme.officialSourceUrl}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="text-xs font-mono font-bold text-slate-300 hover:text-emerald-300 inline-flex items-center gap-1"
                            >
                              <span>Source</span>
                              <ExternalLink className="w-3 h-3" />
                            </a>
                          )}
                          {scheme.applicationUrl && (
                            <a
                              href={scheme.applicationUrl}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="text-xs font-mono font-bold text-emerald-300 hover:text-emerald-200 inline-flex items-center gap-1"
                            >
                              <span>Apply</span>
                              <ExternalLink className="w-3 h-3" />
                            </a>
                          )}
                          <Link
                            to={`/compare?scheme1=${topMatch?.id || 'ppf'}&scheme2=${scheme.id}`}
                            className="text-xs font-mono font-bold text-emerald-400 hover:text-emerald-300 uppercase flex items-center gap-1"
                          >
                            <ArrowLeftRight className="w-3 h-3" />
                            <span>{t('nav.compare', 'Compare')}</span>
                          </Link>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* POTENTIAL MATCHES — SEPARATED FROM STRONG MATCHES */}
          {!loading && !isNoMatch && closestFits.length > 0 && (
            <div className="mb-12 pt-8 border-t border-emerald-500/15">
              <div className="mb-6">
                <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-amber-950/70 text-amber-300 border border-amber-500/30 text-[11px] font-mono font-bold uppercase tracking-wider mb-2">
                  <Info className="w-3.5 h-3.5" />
                  <span>Potential Matches — Additional Eligibility Verification Needed</span>
                </span>
                <h3 className="font-serif font-extrabold text-2xl text-white">
                  Schemes Requiring Additional Criteria Confirmation
                </h3>
                <p className="text-xs text-slate-400 mt-1">
                  These schemes align with your goal or jurisdiction, but depend on attributes not yet confirmed in your profile (such as category, residence area, or ration-card status).
                </p>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
                {closestFits.map((scheme) => {
                  const loc = localizeScheme(scheme, currentLang);
                  const sTitle = loc.displayName || scheme.name;
                  const sDesc = loc.displayDescription || scheme.descriptionSimple;
                  const sCategory = loc.displayCategory || getLocalizedCategory(scheme.category, currentLang);
                  const sTrustInfo = getFreshnessTrustInfo(scheme);
                  const sTrustLabel = formatTrustBadgeText(scheme);

                  return (
                    <div
                      key={scheme.id}
                      className="bg-[#0c1611]/90 rounded-2xl border border-amber-500/25 p-6 flex flex-col justify-between space-y-4"
                    >
                      <div className="space-y-2.5">
                        <div className="flex flex-wrap items-center justify-between gap-2 text-[10px] font-mono font-bold">
                          <span className="uppercase text-amber-300 bg-amber-950/80 border border-amber-500/30 px-2.5 py-0.5 rounded-full">
                            {sCategory}
                          </span>
                          <span className="text-slate-300">{scheme.jurisdictionLabel}</span>
                        </div>
                        <h4 className="font-serif font-bold text-lg text-white">{sTitle}</h4>
                        <p className="text-xs text-slate-400 line-clamp-2">{sDesc}</p>
                        {scheme.missingInformation?.length > 0 && (
                          <div className="p-2.5 rounded-xl bg-amber-950/40 border border-amber-500/25 text-[11px] text-amber-200">
                            <strong className="block font-mono text-[10px] uppercase text-amber-300 mb-0.5">Missing / To Verify:</strong>
                            <span>{scheme.missingInformation[0]}</span>
                          </div>
                        )}
                        <p className={`text-[10px] font-mono ${getTrustToneClass(sTrustInfo.tone)}`}>
                          {sTrustLabel}
                        </p>
                      </div>
                      <div className="pt-3 border-t border-emerald-500/15 flex items-center justify-between gap-2">
                        <button
                          onClick={() => setSelectedItem(scheme)}
                          className="text-xs font-bold text-amber-300 hover:text-amber-200 uppercase cursor-pointer"
                        >
                          Review Requirements →
                        </button>
                        {scheme.officialSourceUrl && (
                          <a
                            href={scheme.officialSourceUrl}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="text-xs font-mono font-bold text-slate-300 hover:text-white inline-flex items-center gap-1"
                          >
                            <span>Official Source</span>
                            <ExternalLink className="w-3 h-3" />
                          </a>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* ERROR OR EMPTY RECALCULATE FALLBACK */}
          {!loading && errorMessage && (
            <div role="alert" className="bg-[#0c1611]/90 rounded-3xl p-10 text-center border border-red-500/40 shadow-2xl my-6 backdrop-blur-sm">
              <div className="w-16 h-16 rounded-2xl bg-red-950/70 text-red-400 border border-red-500/30 flex items-center justify-center mx-auto mb-4">
                <AlertTriangle className="w-8 h-8 text-red-400" />
              </div>
              <h3 className="font-serif font-bold text-2xl text-white">Unable to Load Recommendations</h3>
              <p className="text-sm text-red-200 max-w-md mx-auto mt-2">
                {errorMessage}
              </p>
              <div className="flex flex-wrap items-center justify-center gap-4 mt-6">
                <button
                  type="button"
                  onClick={() => {
                    sessionStorage.removeItem('sanchay_recommendation_result');
                    loadRecommendations(true);
                  }}
                  className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold uppercase tracking-wider shadow-lg shadow-emerald-950/50 cursor-pointer"
                >
                  <RefreshCw className="w-4 h-4" />
                  <span>Retry Calculation</span>
                </button>
                <Link
                  to="/preferences"
                  className="px-6 py-3 rounded-xl bg-[#08120d] border border-emerald-500/25 hover:border-emerald-400/50 hover:bg-[#101e17] text-white text-xs font-bold uppercase tracking-wider"
                >
                  Back to Preferences
                </Link>
              </div>
            </div>
          )}

          {!loading && !errorMessage && !topMatch && !isNoMatch && (
            <div className="bg-[#0c1611]/90 rounded-3xl p-10 text-center border border-emerald-500/20 shadow-2xl my-6 backdrop-blur-sm">
              <div className="w-16 h-16 rounded-2xl bg-emerald-950/80 text-emerald-400 border border-emerald-500/30 flex items-center justify-center mx-auto mb-4">
                <Sparkles className="w-8 h-8 text-emerald-400" />
              </div>
              <h3 className="font-serif font-bold text-2xl text-white">Ready to Match Government & Savings Schemes</h3>
              <p className="text-sm text-slate-400 max-w-md mx-auto mt-2">
                Click below to calculate and view the highest-matching schemes for your profile.
              </p>
              <div className="flex items-center justify-center gap-4 mt-6">
                <button
                  type="button"
                  onClick={() => {
                    sessionStorage.removeItem('sanchay_recommendation_result');
                    loadRecommendations(true);
                  }}
                  className="px-6 py-3 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold uppercase tracking-wider shadow-lg shadow-emerald-950/50 cursor-pointer"
                >
                  Calculate Recommendations
                </button>
                <Link
                  to="/schemes"
                  className="px-6 py-3 rounded-xl bg-[#08120d] border border-emerald-500/25 hover:border-emerald-400/50 hover:bg-[#101e17] text-white text-xs font-bold uppercase tracking-wider"
                >
                  Explore All Schemes
                </Link>
              </div>
            </div>
          )}

        </div>
      </main>

      <Footer />

      {selectedItem && (
        <ProductDetailsModal
          item={selectedItem}
          onClose={() => setSelectedItem(null)}
        />
      )}

      <SakhiFloatingButton
        isOpen={sakhiChatOpen}
        onClick={() => setSakhiChatOpen(!sakhiChatOpen)}
      />

      {sakhiChatOpen && (
        <SakhiChatPanel
          isOpen={sakhiChatOpen}
          onClose={() => setSakhiChatOpen(false)}
          context={{
            page: 'Recommendations',
            scheme_id: topMatch?.scheme_id || topMatch?.id,
            recommendation_id: recommendationResult?.recommendation_id || null,
            profile: profile,
            scheme_name: topMatch?.name,
            top_scheme: topMatch?.name,
            fit_score: topMatch?.fitScore,
            goal: goal?.goal,
            monthly_budget: preferences?.monthly_budget ?? preferences?.monthlyBudget,
            horizon_years: preferences?.horizon_years ?? preferences?.horizonYears,
            failed_reasons: recommendationResult?.failed_reasons
          }}
        />
      )}

    </div>
  );
};
