import React, { useState, useRef, useEffect } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { Navbar } from '../components/layout/Navbar';
import { Footer } from '../components/layout/Footer';
import { SakhiFloatingButton } from '../components/assistant/SakhiFloatingButton';
import { SakhiChatPanel } from '../components/assistant/SakhiChatPanel';
import { postRecommendation } from '../services/api';
import { Sliders, ArrowRight, ArrowLeft, Sparkles, AlertTriangle, RefreshCw, CheckCircle2 } from 'lucide-react';
import { useLanguage } from '../context/LanguageContext';
import { useAuth } from '../context/AuthContext';
import { FindMySchemesGateModal } from '../components/auth/FindMySchemesGateModal';
import {
  getGoalPreferenceConfig,
  loadGoalPreferences,
  saveGoalPreferences,
  buildGoalPreferenceKey,
  buildRecommendationRequestKey,
} from '../utils/goalPreferences';
import { reconcileGoalsForProfile } from '../utils/goalCompatibility';

function safeParseJson(raw, fallback) {
  if (!raw) return fallback;
  try {
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === 'object' ? parsed : fallback;
  } catch (_err) {
    return fallback;
  }
}

export const PreferencesPage = () => {
  const navigate = useNavigate();
  const { t, currentLang } = useLanguage();
  const { canUseFindMySchemes, recordFindMySchemesUsage } = useAuth();
  const [isGateOpen, setIsGateOpen] = useState(false);

  const storedProfile = safeParseJson(sessionStorage.getItem('sanchay_profile'), {});
  const storedGoal = safeParseJson(sessionStorage.getItem('sanchay_goal'), { goal: 'wealth', other_goals: [] });
  const reconciledGoals = reconcileGoalsForProfile(
    {
      primaryGoal: storedGoal?.goal || 'wealth',
      otherGoals: storedGoal?.other_goals || storedGoal?.secondary_goals || [],
    },
    storedProfile
  );
  const activeGoalId = reconciledGoals.primaryGoal || storedGoal?.goal || 'wealth';
  const activeOtherGoals = reconciledGoals.otherGoals || [];
  const goalPrefConfig = getGoalPreferenceConfig(activeGoalId, storedProfile, activeOtherGoals);
  const prefScopeKey = `${buildGoalPreferenceKey(activeGoalId, storedProfile)}|${goalPrefConfig.ageContext?.subjectAge ?? ''}|${activeOtherGoals.join(',')}`;

  const savedPrefMap = safeParseJson(sessionStorage.getItem('sanchay_goal_preferences_map'), {});
  const savedPref = safeParseJson(sessionStorage.getItem('sanchay_preferences'), {});
  const initialGoalPrefs = loadGoalPreferences(activeGoalId, storedProfile, savedPrefMap, savedPref, activeOtherGoals);

  const [monthlyBudget, setMonthlyBudget] = useState(initialGoalPrefs.monthlyBudget);
  const [horizonYears, setHorizonYears] = useState(initialGoalPrefs.horizonYears);
  const [liquidityNeed, setLiquidityNeed] = useState(initialGoalPrefs.liquidityNeed);
  const [taxPriority, setTaxPriority] = useState(initialGoalPrefs.taxPriority);
  const [goalDetails, setGoalDetails] = useState(initialGoalPrefs.goalDetails);
  const [allowExtendedBudget, setAllowExtendedBudget] = useState(Boolean(initialGoalPrefs.allowExtendedBudget));
  const [allowExtendedHorizon, setAllowExtendedHorizon] = useState(Boolean(initialGoalPrefs.allowExtendedHorizon));
  const [adjustmentNotices, setAdjustmentNotices] = useState(initialGoalPrefs.adjustmentNotices || []);
  const [sakhiChatOpen, setSakhiChatOpen] = useState(false);

  // Refresh preference form state cleanly if beneficiary, age, life stage, primary goal, or other goals change
  useEffect(() => {
    const latestProfile = safeParseJson(sessionStorage.getItem('sanchay_profile'), {});
    const latestGoal = safeParseJson(sessionStorage.getItem('sanchay_goal'), { goal: 'wealth', other_goals: [] });
    const latestReconciled = reconcileGoalsForProfile(
      {
        primaryGoal: latestGoal?.goal || 'wealth',
        otherGoals: latestGoal?.other_goals || latestGoal?.secondary_goals || [],
      },
      latestProfile
    );
    const latestGoalId = latestReconciled.primaryGoal || latestGoal?.goal || 'wealth';
    const latestOtherGoals = latestReconciled.otherGoals || [];
    const latestMap = safeParseJson(sessionStorage.getItem('sanchay_goal_preferences_map'), {});
    const loaded = loadGoalPreferences(latestGoalId, latestProfile, latestMap, {}, latestOtherGoals);
    setMonthlyBudget(loaded.monthlyBudget);
    setHorizonYears(loaded.horizonYears);
    setLiquidityNeed(loaded.liquidityNeed);
    setTaxPriority(loaded.taxPriority);
    setGoalDetails(loaded.goalDetails);
    setAllowExtendedBudget(Boolean(loaded.allowExtendedBudget));
    setAllowExtendedHorizon(Boolean(loaded.allowExtendedHorizon));
    setAdjustmentNotices(loaded.adjustmentNotices || []);
  }, [prefScopeKey]);

  // Loading & error state with bounded execution and cleanup
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState(null);
  const [loadingStep, setLoadingStep] = useState(t('preferences.analyzing', 'Finding schemes that fit your goals...'));

  const timersRef = useRef([]);
  const abortControllerRef = useRef(null);
  const isMountedRef = useRef(true);

  const clearScheduledTimers = () => {
    timersRef.current.forEach((id) => clearTimeout(id));
    timersRef.current = [];
  };

  useEffect(() => {
    isMountedRef.current = true;
    const searchParams = new URLSearchParams(window.location.search);
    const schemeId = searchParams.get('schemeId');
    const suffix = schemeId ? `?schemeId=${schemeId}` : '';

    const storedProfile = safeParseJson(sessionStorage.getItem('sanchay_profile'), null);
    if (!storedProfile) {
      navigate(`/profile${suffix}`, { replace: true });
      return () => { isMountedRef.current = false; };
    }
    const storedGoal = safeParseJson(sessionStorage.getItem('sanchay_goal'), null);
    if (!storedGoal?.goal && !schemeId) {
      navigate(`/goal${suffix}`, { replace: true });
      return () => { isMountedRef.current = false; };
    }

    return () => {
      isMountedRef.current = false;
      clearScheduledTimers();
      if (abortControllerRef.current) {
        abortControllerRef.current.abort();
      }
    };
  }, [navigate]);

  const handleCancelEvaluation = () => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    clearScheduledTimers();
    setIsSubmitting(false);
    setSubmitError('Scheme evaluation cancelled. Adjust your parameters or try again.');
  };

  const runEvaluation = async () => {
    if (!canUseFindMySchemes()) {
      setIsGateOpen(true);
      return;
    }

    if (isSubmitting) return;

    clearScheduledTimers();
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
    }
    const controller = new AbortController();
    abortControllerRef.current = controller;

    recordFindMySchemesUsage();
    setSubmitError(null);
    setLoadingStep(t('preferences.analyzing', 'Finding schemes that fit your goals...'));
    setIsSubmitting(true);

    const currentGoalObj = safeParseJson(sessionStorage.getItem('sanchay_goal'), { goal: 'wealth', other_goals: [] });
    const currentProfObj = safeParseJson(sessionStorage.getItem('sanchay_profile'), {});
    const currentReconciled = reconcileGoalsForProfile(
      {
        primaryGoal: currentGoalObj?.goal || 'wealth',
        otherGoals: currentGoalObj?.other_goals || currentGoalObj?.secondary_goals || [],
      },
      currentProfObj
    );
    const currentGoalId = currentReconciled.primaryGoal || currentGoalObj?.goal || 'wealth';
    const currentOtherGoals = currentReconciled.otherGoals || [];
    const currentPrefMap = safeParseJson(sessionStorage.getItem('sanchay_goal_preferences_map'), {});
    const { prefData, updatedMap } = saveGoalPreferences(
      currentGoalId,
      currentProfObj,
      {
        monthlyBudget,
        horizonYears,
        liquidityNeed,
        taxPriority,
        goalDetails,
        allowExtendedBudget,
        allowExtendedHorizon,
      },
      currentPrefMap,
      currentOtherGoals
    );

    try {
      sessionStorage.setItem('sanchay_preferences', JSON.stringify(prefData));
      sessionStorage.setItem('sanchay_goal_preferences_map', JSON.stringify(updatedMap));
      sessionStorage.removeItem('sanchay_recommendation_result');
    } catch (_storageErr) {
      // Continue cleanly even if sessionStorage quota is constrained
    }

    const searchParams = new URLSearchParams(window.location.search);
    const schemeId = searchParams.get('schemeId');
    const suffix = schemeId ? `?schemeId=${schemeId}` : '';

    const profile = safeParseJson(sessionStorage.getItem('sanchay_profile'), null);
    const goal = safeParseJson(sessionStorage.getItem('sanchay_goal'), null);

    if (!profile) {
      clearScheduledTimers();
      setIsSubmitting(false);
      navigate(`/profile${suffix}`, { replace: true });
      return;
    }
    if (!goal?.goal && !schemeId) {
      clearScheduledTimers();
      setIsSubmitting(false);
      navigate(`/goal${suffix}`, { replace: true });
      return;
    }

    timersRef.current.push(
      setTimeout(() => {
        if (isMountedRef.current) {
          setLoadingStep(currentLang === 'hi' ? 'आयु और निवास की वैधानिक पात्रता जांची जा रही है...' : 'Checking statutory age & residency eligibility...');
        }
      }, 400),
      setTimeout(() => {
        if (isMountedRef.current) {
          setLoadingStep(currentLang === 'hi' ? 'मासिक बजट और निवेश अवधि का मिलान हो रहा है...' : 'Matching your monthly budget & lock-in horizon...');
        }
      }, 900),
      setTimeout(() => {
        if (isMountedRef.current) {
          setLoadingStep(currentLang === 'hi' ? 'Fit Score के अनुसार शीर्ष योजनाओं की रैंकिंग जारी है...' : 'Ranking top verified options by Fit Score...');
        }
      }, 1400)
    );

    const dest = '/recommendations' + suffix;

    try {
      const res = await postRecommendation(profile, goal, prefData, 'all', schemeId, {
        timeoutMs: 10000,
        signal: controller.signal
      });

      if (controller.signal.aborted || !isMountedRef.current) return;

      if (!res || (!Array.isArray(res.recommendations) && res.recommendation_type !== 'no_exact_match')) {
        throw new Error('Unexpected response received while evaluating schemes.');
      }

      try {
        const requestKey = buildRecommendationRequestKey({
          profileRaw: sessionStorage.getItem('sanchay_profile') || '',
          goalRaw: sessionStorage.getItem('sanchay_goal') || '',
          prefRaw: sessionStorage.getItem('sanchay_preferences') || '',
          schemeId: schemeId || ''
        });
        sessionStorage.setItem('sanchay_recommendation_result', JSON.stringify({ ...res, _requestKey: requestKey }));
      } catch (_storageErr) {
        // Navigation still proceeds cleanly
      }

      clearScheduledTimers();
      setIsSubmitting(false);
      navigate(dest);
    } catch (err) {
      clearScheduledTimers();
      if (!isMountedRef.current) return;

      setIsSubmitting(false);
      if (err?.name === 'AbortError' && err?.code !== 'TIMEOUT') {
        return;
      }
      console.warn('API error during recommendation calculation:', err);
      setSubmitError(
        err?.message || 'Unable to reach the scheme recommendation service. Please check your connection and try again.'
      );
    } finally {
      if (abortControllerRef.current === controller) {
        abortControllerRef.current = null;
      }
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    await runEvaluation();
  };

  return (
    <div className="min-h-screen bg-[#060b08] text-slate-100 flex flex-col selection:bg-emerald-600 selection:text-white relative">
      <Navbar />

      {/* Progressive Loading Overlay */}
      {isSubmitting && (
        <div className="fixed inset-0 z-50 bg-[#020504]/90 backdrop-blur-md flex flex-col items-center justify-center p-6 text-white text-center animate-in fade-in duration-300">
          <div className="w-20 h-20 rounded-full bg-emerald-950/80 border border-emerald-500/40 flex items-center justify-center mb-6 shadow-2xl shadow-emerald-950/80 animate-pulse">
            <Sparkles className="w-10 h-10 text-emerald-400 animate-spin" style={{ animationDuration: '4s' }} />
          </div>
          <h2 className="font-serif font-extrabold text-2xl sm:text-3xl text-white mb-2">
            {t('preferences.title', 'Evaluating Verified Schemes')}
          </h2>
          <p className="font-mono text-sm text-emerald-400 font-bold max-w-md animate-pulse">
            {loadingStep}
          </p>
          <div className="w-64 h-1.5 bg-emerald-950 rounded-full overflow-hidden mt-6 border border-emerald-500/30">
            <div className="h-full bg-emerald-500 rounded-full animate-indeterminate" />
          </div>
          <button
            type="button"
            onClick={handleCancelEvaluation}
            className="mt-6 px-4 py-2 rounded-xl bg-[#0c1611] hover:bg-[#14251c] border border-emerald-500/30 text-xs font-mono font-bold uppercase tracking-wider text-slate-300 hover:text-white transition-colors cursor-pointer"
          >
            Cancel
          </button>
        </div>
      )}

      <main className="flex-1 py-10 sm:py-16">
        <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8">

          {submitError && (
            <div
              role="alert"
              className="mb-6 p-4 rounded-2xl bg-red-950/70 border border-red-500/40 text-red-100 flex flex-wrap items-center justify-between gap-3"
            >
              <div className="flex items-start gap-3">
                <AlertTriangle className="w-5 h-5 text-red-400 shrink-0 mt-0.5" />
                <div>
                  <p className="text-xs font-mono font-bold uppercase tracking-wider text-red-300">
                    Evaluation Failed
                  </p>
                  <p className="text-xs sm:text-sm text-red-100 mt-0.5">{submitError}</p>
                </div>
              </div>
              <button
                type="button"
                onClick={runEvaluation}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-red-600 hover:bg-red-500 text-white text-xs font-mono font-bold uppercase tracking-wider transition-colors cursor-pointer"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                <span>Retry</span>
              </button>
            </div>
          )}
          
          {/* Step Indicator Header */}
          <div className="mb-8">
            <div className="flex items-center justify-between text-xs font-mono font-bold text-slate-400 mb-2">
              <span className="text-emerald-400 uppercase tracking-widest">{t('preferences.stepIndicator', 'STEP 3 OF 3')}</span>
              <span className="uppercase tracking-widest text-slate-400">{t('preferences.title', 'Savings Capacity & Preferences')}</span>
            </div>
            <div className="w-full h-2 bg-emerald-950/60 rounded-full overflow-hidden border border-emerald-500/20">
              <div className="w-full h-full bg-emerald-500 rounded-full transition-all duration-300" />
            </div>
          </div>

          {/* Page Card Container */}
          <form onSubmit={handleSubmit} className="bg-[#0c1611]/90 rounded-3xl p-6 sm:p-10 shadow-2xl border border-emerald-500/20 space-y-8 backdrop-blur-sm">
            
            <div>
              <div className="inline-flex items-center gap-2 px-3.5 py-1 rounded-full bg-emerald-950/80 text-emerald-300 text-xs font-mono font-bold uppercase tracking-wider mb-3 border border-emerald-500/30">
                <Sliders className="w-3.5 h-3.5" />
                <span>{goalPrefConfig.badgeLabel}</span>
              </div>
              <h1 className="font-serif font-extrabold text-3xl sm:text-4xl text-white">
                {goalPrefConfig.heading}
              </h1>
              <p className="text-xs sm:text-sm text-slate-400 mt-2 leading-relaxed">
                {goalPrefConfig.subtitle}
              </p>
              {goalPrefConfig.profileContextSummary?.length > 0 && (
                <div className="mt-4 p-3.5 rounded-2xl bg-[#08120d] border border-emerald-500/20 flex flex-wrap items-center gap-x-4 gap-y-2 text-[11px] font-mono">
                  <span className="text-emerald-400 font-bold uppercase tracking-wider">Context Applied:</span>
                  {goalPrefConfig.profileContextSummary.map((item) => (
                    <span key={item.label} className="text-slate-300">
                      <strong className="text-slate-400">{item.label}:</strong> {item.value}
                    </span>
                  ))}
                  <Link
                    to="/profile"
                    className="ml-auto text-emerald-400 hover:text-emerald-300 underline font-bold"
                  >
                    Edit Profile
                  </Link>
                </div>
              )}
              {goalPrefConfig.legalNotice && (
                <div className="mt-4 p-3.5 rounded-2xl bg-emerald-950/40 border border-emerald-500/25 text-xs text-emerald-200 leading-relaxed">
                  {goalPrefConfig.legalNotice}
                </div>
              )}
            </div>

            <div className="space-y-6">

              {/* Goal- & Beneficiary-Specific Questions */}
              {goalPrefConfig.extraFields.length > 0 && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 p-5 rounded-2xl bg-[#08120d] border border-emerald-500/20">
                  {goalPrefConfig.extraFields.map((field) => (
                    <div key={field.key}>
                      <label className="text-xs font-mono font-bold uppercase tracking-wider text-slate-300 block mb-1.5">
                        {field.label}
                      </label>
                      {field.type === 'select' ? (
                        <select
                          value={goalDetails[field.key] ?? field.defaultValue}
                          onChange={(e) => {
                            const val = e.target.value;
                            setGoalDetails((prev) => ({ ...prev, [field.key]: val }));
                            if (field.key === 'intendedRetirementAge') {
                              const targetRetAge = Number(val);
                              const curAge = goalPrefConfig.ageContext?.subjectAge ?? 30;
                              if (!Number.isNaN(targetRetAge) && targetRetAge > curAge) {
                                const remaining = targetRetAge - curAge;
                                setHorizonYears(remaining);
                                if (remaining > goalPrefConfig.horizonConfig.max) {
                                  setAllowExtendedHorizon(true);
                                }
                              }
                            }
                          }}
                          className="w-full bg-[#060b08] border border-emerald-500/25 rounded-xl px-3 py-2 text-xs font-semibold text-white focus:outline-none focus:border-emerald-400 cursor-pointer"
                        >
                          {field.options.map((opt) => (
                            <option key={opt.value} value={opt.value}>{opt.label}</option>
                          ))}
                        </select>
                      ) : (
                        <input
                          type="number"
                          min="0"
                          placeholder={field.placeholder || ''}
                          value={goalDetails[field.key] ?? ''}
                          onChange={(e) => setGoalDetails((prev) => ({ ...prev, [field.key]: e.target.value }))}
                          className="w-full bg-[#060b08] border border-emerald-500/25 rounded-xl px-3 py-2 text-xs font-bold text-white focus:outline-none focus:border-emerald-400"
                        />
                      )}
                    </div>
                  ))}
                </div>
              )}

              {/* Adjustment confirmation notices if saved values sit outside current age/life-stage range */}
              {adjustmentNotices.length > 0 && (
                <div className="space-y-2.5">
                  {adjustmentNotices.map((notice) => (
                    <div
                      key={notice.field}
                      role="status"
                      className="p-4 rounded-2xl bg-amber-950/50 border border-amber-500/35 text-xs text-amber-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
                    >
                      <div>
                        <p className="font-mono font-bold uppercase text-[11px] text-amber-300">
                          Range Notice — {notice.label}
                        </p>
                        <p className="mt-1 leading-relaxed">{notice.reason}</p>
                      </div>
                      <div className="flex flex-wrap gap-2 shrink-0">
                        <button
                          type="button"
                          onClick={() => {
                            if (notice.field === 'monthlyBudget') {
                              setMonthlyBudget(notice.suggestedValue);
                              setAllowExtendedBudget(false);
                            } else if (notice.field === 'horizonYears') {
                              setHorizonYears(notice.suggestedValue);
                              setAllowExtendedHorizon(false);
                            }
                            setAdjustmentNotices((prev) => prev.filter((n) => n.field !== notice.field));
                          }}
                          className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white font-bold text-[11px] cursor-pointer"
                        >
                          Use Recommended ({notice.field === 'monthlyBudget' ? `₹${notice.suggestedValue.toLocaleString('en-IN')}/mo` : `${notice.suggestedValue} yrs`})
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            if (notice.field === 'monthlyBudget') setAllowExtendedBudget(true);
                            if (notice.field === 'horizonYears') setAllowExtendedHorizon(true);
                            setAdjustmentNotices((prev) => prev.filter((n) => n.field !== notice.field));
                          }}
                          className="px-3 py-1.5 rounded-lg bg-[#08120d] border border-amber-400/40 text-amber-200 hover:text-white font-bold text-[11px] cursor-pointer"
                        >
                          Keep My Extended Value
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {/* Dynamic Monthly Contribution / Repayment Slider & Selectable Bands */}
              {(() => {
                const bCfg = goalPrefConfig.budgetConfig;
                const bMin = allowExtendedBudget ? Math.min(bCfg.min, monthlyBudget) : bCfg.min;
                const bMax = allowExtendedBudget ? Math.max(bCfg.max, monthlyBudget) : bCfg.max;
                return (
                  <div className="p-6 rounded-2xl bg-[#08120d] border border-emerald-500/15 space-y-4">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="max-w-xl">
                        <label htmlFor="pref-budget-slider" className="text-xs font-mono font-bold uppercase tracking-wider text-slate-300 block">
                          {bCfg.label}
                        </label>
                        <span className="text-[11px] text-slate-400 block mt-1 leading-relaxed">{bCfg.explanation}</span>
                      </div>
                      <div className="text-right">
                        <span className="font-serif font-extrabold text-emerald-400 text-2xl font-mono block">
                          ₹{Number(monthlyBudget).toLocaleString('en-IN')} / mo
                        </span>
                        <span className="text-[10px] font-mono text-slate-400">
                          Range: {bCfg.minLabel} – {bMax !== bCfg.max ? `₹${bMax.toLocaleString('en-IN')}/mo (Extended)` : bCfg.maxLabel}
                        </span>
                      </div>
                    </div>

                    {/* Selectable affordability / repayment bands */}
                    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2" role="group" aria-label={`${bCfg.label} quick bands`}>
                      {bCfg.bands.map((band) => {
                        const isActiveBand = Number(monthlyBudget) === Number(band.value);
                        return (
                          <button
                            type="button"
                            key={band.id}
                            aria-pressed={isActiveBand}
                            onClick={() => {
                              setMonthlyBudget(band.value);
                              setAdjustmentNotices((prev) => prev.filter((n) => n.field !== 'monthlyBudget'));
                            }}
                            className={`p-3 rounded-xl border text-left transition-all cursor-pointer focus:outline-none focus:ring-2 focus:ring-emerald-400 ${
                              isActiveBand
                                ? 'bg-emerald-950/80 border-emerald-400 text-white ring-1 ring-emerald-400/50'
                                : 'bg-[#060b08] border-emerald-500/20 text-slate-300 hover:border-emerald-400/50 hover:text-white'
                            }`}
                          >
                            <div className="flex items-center justify-between gap-1.5">
                              <span className="text-xs font-mono font-bold text-emerald-300">{band.label}</span>
                              {isActiveBand && <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0" />}
                            </div>
                            <span className="text-[10px] text-slate-400 block mt-0.5 leading-snug">{band.description}</span>
                          </button>
                        );
                      })}
                    </div>

                    <div>
                      <input
                        id="pref-budget-slider"
                        type="range"
                        min={bMin}
                        max={bMax}
                        step={bCfg.step}
                        aria-label={bCfg.label}
                        aria-valuemin={bMin}
                        aria-valuemax={bMax}
                        aria-valuenow={monthlyBudget}
                        aria-valuetext={`₹${Number(monthlyBudget).toLocaleString('en-IN')} per month`}
                        value={Math.max(bMin, Math.min(bMax, Number(monthlyBudget)))}
                        onChange={(e) => {
                          setMonthlyBudget(Number(e.target.value));
                          setAdjustmentNotices((prev) => prev.filter((n) => n.field !== 'monthlyBudget'));
                        }}
                        className="w-full sanchay-slider cursor-pointer h-3 bg-emerald-950 border border-emerald-500/25 rounded-lg accent-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-400"
                      />
                      <div className="flex items-center justify-between text-[11px] font-mono text-slate-400 font-bold uppercase mt-2">
                        <span>Min: {bCfg.minLabel}</span>
                        <span>Default: ₹{bCfg.defaultValue.toLocaleString('en-IN')}/mo</span>
                        <span>Max: {bMax !== bCfg.max ? `₹${bMax.toLocaleString('en-IN')}/mo` : bCfg.maxLabel}</span>
                      </div>
                    </div>
                  </div>
                );
              })()}

              {/* Dynamic Age-Aware & Goal-Aware Time Horizon Slider & Bands */}
              {(() => {
                const hCfg = goalPrefConfig.horizonConfig;
                const hMin = allowExtendedHorizon ? Math.min(hCfg.min, horizonYears) : hCfg.min;
                const hMax = allowExtendedHorizon ? Math.max(hCfg.max, horizonYears) : hCfg.max;
                const yearsUnitText = currentLang === 'hi' ? 'वर्ष' : currentLang === 'mr' ? 'वर्षे' : currentLang === 'bn' ? 'বছর' : currentLang === 'te' ? 'సంవత్సరాలు' : 'Years';
                return (
                  <div className="p-6 rounded-2xl bg-[#08120d] border border-emerald-500/15 space-y-4">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="max-w-xl">
                        <label htmlFor="pref-horizon-slider" className="text-xs font-mono font-bold uppercase tracking-wider text-slate-300 block">
                          {hCfg.label}
                        </label>
                        <span className="text-[11px] text-slate-400 block mt-1 leading-relaxed">{hCfg.explanation}</span>
                      </div>
                      <div className="text-right">
                        <span className="font-serif font-extrabold text-white text-2xl font-mono block">
                          {horizonYears} {yearsUnitText}
                        </span>
                        <span className="text-[10px] font-mono text-slate-400">
                          {goalPrefConfig.ageContext?.isMinor
                            ? `Using child age: ${goalPrefConfig.ageContext.subjectAge} yrs`
                            : `Using age: ${goalPrefConfig.ageContext?.subjectAge} yrs`}
                        </span>
                      </div>
                    </div>

                    {/* Selectable planning horizon bands */}
                    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2" role="group" aria-label={`${hCfg.label} quick bands`}>
                      {hCfg.bands.map((band) => {
                        const isActiveBand = Number(horizonYears) === Number(band.value);
                        return (
                          <button
                            type="button"
                            key={band.id}
                            aria-pressed={isActiveBand}
                            onClick={() => {
                              setHorizonYears(band.value);
                              setAdjustmentNotices((prev) => prev.filter((n) => n.field !== 'horizonYears'));
                            }}
                            className={`p-3 rounded-xl border text-left transition-all cursor-pointer focus:outline-none focus:ring-2 focus:ring-emerald-400 ${
                              isActiveBand
                                ? 'bg-emerald-950/80 border-emerald-400 text-white ring-1 ring-emerald-400/50'
                                : 'bg-[#060b08] border-emerald-500/20 text-slate-300 hover:border-emerald-400/50 hover:text-white'
                            }`}
                          >
                            <div className="flex items-center justify-between gap-1.5">
                              <span className="text-xs font-mono font-bold text-emerald-300">{band.label}</span>
                              {isActiveBand && <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0" />}
                            </div>
                            <span className="text-[10px] text-slate-400 block mt-0.5 leading-snug">{band.description}</span>
                          </button>
                        );
                      })}
                    </div>

                    <div>
                      <input
                        id="pref-horizon-slider"
                        type="range"
                        min={hMin}
                        max={hMax}
                        step={hCfg.step}
                        aria-label={hCfg.label}
                        aria-valuemin={hMin}
                        aria-valuemax={hMax}
                        aria-valuenow={horizonYears}
                        aria-valuetext={`${horizonYears} years`}
                        value={Math.max(hMin, Math.min(hMax, Number(horizonYears)))}
                        onChange={(e) => {
                          setHorizonYears(Number(e.target.value));
                          setAdjustmentNotices((prev) => prev.filter((n) => n.field !== 'horizonYears'));
                        }}
                        className="w-full sanchay-slider cursor-pointer h-3 bg-emerald-950 border border-emerald-500/25 rounded-lg accent-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-400"
                      />
                      <div className="flex items-center justify-between text-[11px] font-mono text-slate-400 font-bold uppercase mt-2">
                        <span>Min: {hCfg.minLabel}</span>
                        <span>Suggested: {hCfg.defaultValue} Years</span>
                        <span>Max: {hMax !== hCfg.max ? `${hMax} Years (Extended)` : hCfg.maxLabel}</span>
                      </div>
                    </div>

                    {!allowExtendedHorizon && hCfg.max < 25 && (
                      <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-emerald-500/10 text-[11px] text-slate-400">
                        <span>Need a longer horizon beyond {hCfg.max} years?</span>
                        <button
                          type="button"
                          onClick={() => setAllowExtendedHorizon(true)}
                          className="text-emerald-400 hover:text-emerald-300 underline font-mono font-bold cursor-pointer"
                        >
                          Unlock up to {Math.max(25, hCfg.max)} years →
                        </button>
                      </div>
                    )}
                    {allowExtendedHorizon && horizonYears > hCfg.max && (
                      <p className="text-[11px] text-amber-200 bg-amber-950/40 border border-amber-500/25 rounded-xl px-3 py-2">
                        Extended Horizon Notice: Selecting {horizonYears} years goes beyond the typical {hCfg.minLabel}–{hCfg.maxLabel} range for this stage and may emphasize longer lock-in instruments with lower early liquidity.
                      </p>
                    )}
                  </div>
                );
              })()}

              {/* Liquidity Need & Tax Priority Grid */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                
                {/* Liquidity */}
                <div className={`p-5 rounded-2xl bg-[#08120d] border border-emerald-500/15 ${!goalPrefConfig.showTaxPriority ? 'sm:col-span-2' : ''}`}>
                  <label className="text-xs font-mono font-bold uppercase tracking-wider text-slate-300 block mb-1.5">
                    {t('preferences.liquidityLabel', 'Liquidity Preference')}
                  </label>
                  <p className="text-[11px] text-slate-400 mb-3">Partial premature withdrawal required?</p>
                  
                  <div className="grid grid-cols-3 gap-2">
                    {['high', 'medium', 'low'].map((mode) => {
                      const isSelected = liquidityNeed === mode;
                      return (
                        <button
                          type="button"
                          key={mode}
                          onClick={() => setLiquidityNeed(mode)}
                          className={`py-2 rounded-xl text-xs font-bold capitalize transition-all cursor-pointer ${
                            isSelected
                              ? 'bg-emerald-600 text-white shadow-xs'
                              : 'bg-[#060b08] border border-emerald-500/25 text-slate-300 hover:border-emerald-400/50 hover:text-white'
                          }`}
                        >
                          {mode}
                        </button>
                      );
                    })}
                  </div>
                </div>

                {/* Tax Priority (Optional / only shown when applicable or explicitly planning tax as adult taxpayer) */}
                {goalPrefConfig.showTaxPriority && (
                <div className="p-5 rounded-2xl bg-[#08120d] border border-emerald-500/15">
                  <label className="text-xs font-mono font-bold uppercase tracking-wider text-slate-300 block mb-1.5">
                    {goalPrefConfig.isMinor
                      ? 'Parent / Guardian Tax Priority (Optional)'
                      : t('preferences.taxLabel', 'Tax Saving Priority (80C / 80CCD)')}
                  </label>
                  <p className="text-[11px] text-slate-400 mb-3">
                    {goalPrefConfig.isMinor
                      ? 'Applies only if the contributing parent/guardian claims eligible deductions.'
                      : 'Prioritize tax-exempt / EEE status schemes?'}
                  </p>
                  
                  <div className="grid grid-cols-2 gap-2">
                    <button
                      type="button"
                      onClick={() => setTaxPriority(true)}
                      className={`py-2 rounded-xl text-xs font-bold transition-all cursor-pointer ${
                        taxPriority
                          ? 'bg-emerald-600 text-white shadow-xs'
                          : 'bg-[#060b08] border border-emerald-500/25 text-slate-300 hover:border-emerald-400/50 hover:text-white'
                      }`}
                    >
                      {t('preferences.taxYes', 'Yes, High Priority')}
                    </button>
                    <button
                      type="button"
                      onClick={() => setTaxPriority(false)}
                      className={`py-2 rounded-xl text-xs font-bold transition-all cursor-pointer ${
                        !taxPriority
                          ? 'bg-emerald-600 text-white shadow-xs'
                          : 'bg-[#060b08] border border-emerald-500/25 text-slate-300 hover:border-emerald-400/50 hover:text-white'
                      }`}
                    >
                      {t('preferences.taxNo', 'No / Not Needed')}
                    </button>
                  </div>
                </div>
                )}

              </div>

            </div>

            {/* Bottom Actions: Back to Goal & Submit */}
            <div className="flex items-center justify-between pt-4 border-t border-emerald-500/15">
              <Link
                to="/goal"
                className="inline-flex items-center gap-1.5 text-xs font-mono font-bold text-slate-400 hover:text-emerald-400 transition-colors uppercase tracking-wider"
              >
                <ArrowLeft className="w-4 h-4" />
                <span>{t('preferences.backBtn', '← Back to Goals')}</span>
              </Link>

              <button
                type="submit"
                disabled={isSubmitting}
                className="inline-flex items-center gap-2 px-8 py-4 rounded-2xl bg-emerald-600 hover:bg-emerald-500 text-white font-extrabold text-xs uppercase tracking-wider shadow-lg shadow-emerald-950/50 hover:-translate-y-0.5 transition-all disabled:opacity-50 cursor-pointer"
              >
                <span>{t('preferences.submitBtn', 'Evaluate & Rank My Schemes →')}</span>
                <ArrowRight className="w-4 h-4" />
              </button>
            </div>

          </form>

        </div>
      </main>

      <Footer />

      <SakhiFloatingButton
        isOpen={sakhiChatOpen}
        onClick={() => setSakhiChatOpen(!sakhiChatOpen)}
      />

      {sakhiChatOpen && (
        <SakhiChatPanel
          isOpen={sakhiChatOpen}
          onClose={() => setSakhiChatOpen(false)}
          context={{ page: 'Preferences' }}
        />
      )}

      <FindMySchemesGateModal
        isOpen={isGateOpen}
        onClose={() => setIsGateOpen(false)}
      />

    </div>
  );
};
