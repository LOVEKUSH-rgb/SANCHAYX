import React, { useState, useRef, useEffect } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { Navbar } from '../components/layout/Navbar';
import { Footer } from '../components/layout/Footer';
import { SakhiFloatingButton } from '../components/assistant/SakhiFloatingButton';
import { SakhiChatPanel } from '../components/assistant/SakhiChatPanel';
import { postRecommendation } from '../services/api';
import { Sliders, ArrowRight, ArrowLeft, Sparkles, AlertTriangle, RefreshCw } from 'lucide-react';
import { useLanguage } from '../context/LanguageContext';
import { useAuth } from '../context/AuthContext';
import { FindMySchemesGateModal } from '../components/auth/FindMySchemesGateModal';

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

  const savedPref = safeParseJson(sessionStorage.getItem('sanchay_preferences'), {});
  const [monthlyBudget, setMonthlyBudget] = useState(savedPref.monthlyBudget || savedPref.monthly_budget || 2000);
  const [horizonYears, setHorizonYears] = useState(savedPref.horizonYears || savedPref.horizon_years || 10);
  const [liquidityNeed, setLiquidityNeed] = useState(savedPref.liquidityNeed || savedPref.liquidity_preference || 'medium');
  const [taxPriority, setTaxPriority] = useState(savedPref.taxPriority !== undefined ? savedPref.taxPriority : true);
  const [sakhiChatOpen, setSakhiChatOpen] = useState(false);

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

    const prefData = {
      monthlyBudget: Number(monthlyBudget),
      monthly_budget: Number(monthlyBudget),
      horizonYears: Number(horizonYears),
      horizon_years: Number(horizonYears),
      liquidityNeed,
      liquidity_preference: liquidityNeed,
      taxPriority,
      tax_preference: taxPriority
    };

    try {
      sessionStorage.setItem('sanchay_preferences', JSON.stringify(prefData));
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
        sessionStorage.setItem('sanchay_recommendation_result', JSON.stringify(res));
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
                <span>{t('preferences.stepIndicator', 'Step 3: Financial Capacity')}</span>
              </div>
              <h1 className="font-serif font-extrabold text-3xl sm:text-4xl text-white">
                {t('preferences.title', 'What are your budget and time preferences?')}
              </h1>
              <p className="text-xs sm:text-sm text-slate-400 mt-2 leading-relaxed">
                {t('preferences.subtitle', 'Set your monthly contribution capacity, timeframe, and liquidity requirements.')}
              </p>
            </div>

            <div className="space-y-6">
              
              {/* Monthly Contribution Slider */}
              <div className="p-6 rounded-2xl bg-[#08120d] border border-emerald-500/15">
                <div className="flex items-center justify-between mb-3">
                  <div>
                    <label className="text-xs font-mono font-bold uppercase tracking-wider text-slate-300 block">
                      {t('preferences.budgetLabel', 'Monthly Contribution Capacity')}
                    </label>
                    <span className="text-[11px] text-slate-400">{t('preferences.budgetHint', 'Amount you can comfortably deposit each month')}</span>
                  </div>
                  <span className="font-serif font-extrabold text-emerald-400 text-2xl font-mono">
                    ₹{Number(monthlyBudget).toLocaleString('en-IN')} / mo
                  </span>
                </div>
                <input
                  type="range"
                  min="250"
                  max="50000"
                  step="250"
                  value={monthlyBudget}
                  onChange={(e) => setMonthlyBudget(Number(e.target.value))}
                  className="w-full sanchay-slider cursor-pointer h-2.5 bg-emerald-950 border border-emerald-500/20 rounded-lg accent-emerald-500"
                />
                <div className="flex items-center justify-between text-[11px] font-mono text-slate-400 font-bold uppercase mt-2">
                  <span>Min ₹250/mo (SSY/APY)</span>
                  <span>₹10,000</span>
                  <span>₹25,000</span>
                  <span>₹50,000+/mo</span>
                </div>
              </div>

              {/* Time Horizon Slider */}
              <div className="p-6 rounded-2xl bg-[#08120d] border border-emerald-500/15">
                <div className="flex items-center justify-between mb-3">
                  <div>
                    <label className="text-xs font-mono font-bold uppercase tracking-wider text-slate-300 block">
                      {t('preferences.horizonLabel', 'Planned Time Horizon')}
                    </label>
                    <span className="text-[11px] text-slate-400">{t('preferences.horizonHint', 'How many years can you stay invested?')}</span>
                  </div>
                  <span className="font-serif font-extrabold text-white text-2xl font-mono">
                    {horizonYears} {currentLang === 'hi' ? 'वर्ष' : currentLang === 'mr' ? 'वर्षे' : currentLang === 'bn' ? 'বছর' : currentLang === 'te' ? 'సంవత్సరాలు' : 'Years'}
                  </span>
                </div>
                <input
                  type="range"
                  min="1"
                  max="25"
                  step="1"
                  value={horizonYears}
                  onChange={(e) => setHorizonYears(Number(e.target.value))}
                  className="w-full sanchay-slider cursor-pointer h-2.5 bg-emerald-950 border border-emerald-500/20 rounded-lg accent-emerald-500"
                />
                <div className="flex items-center justify-between text-[11px] font-mono text-slate-400 font-bold uppercase mt-2">
                  <span>1 Year</span>
                  <span>5 Years (NSC)</span>
                  <span>15 Years (PPF)</span>
                  <span>21+ Years (SSY/NPS)</span>
                </div>
              </div>

              {/* Liquidity Need & Tax Priority Grid */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                
                {/* Liquidity */}
                <div className="p-5 rounded-2xl bg-[#08120d] border border-emerald-500/15">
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

                {/* Tax Priority */}
                <div className="p-5 rounded-2xl bg-[#08120d] border border-emerald-500/15">
                  <label className="text-xs font-mono font-bold uppercase tracking-wider text-slate-300 block mb-1.5">
                    {t('preferences.taxLabel', 'Tax Saving Priority (80C / 80CCD)')}
                  </label>
                  <p className="text-[11px] text-slate-400 mb-3">Prioritize tax-exempt / EEE status schemes?</p>
                  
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

      <SakhiChatPanel
        isOpen={sakhiChatOpen}
        onClose={() => setSakhiChatOpen(false)}
        context={{ page: 'Preferences' }}
      />

      <FindMySchemesGateModal
        isOpen={isGateOpen}
        onClose={() => setIsGateOpen(false)}
      />

    </div>
  );
};
