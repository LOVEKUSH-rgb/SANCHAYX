import React, { useState, useEffect, useRef, useCallback } from 'react';
import { Sparkles, Search, Filter, ShieldCheck, CheckCircle2, Gift, Building2, MapPin, ExternalLink, ArrowRight, RefreshCw, SlidersHorizontal, Bookmark, X } from 'lucide-react';
import { Navbar } from '../components/layout/Navbar';
import { Footer } from '../components/layout/Footer';
import { SakhiFloatingButton } from '../components/assistant/SakhiFloatingButton';
import { SakhiChatPanel } from '../components/assistant/SakhiChatPanel';
import { getFreeBenefits } from '../services/api';
import { FALLBACK_FREE_BENEFITS, filterLocalFreeBenefits, benefitMatchesStateFilter, extractBenefitJurisdictions } from '../data/freeBenefitsFallback';
import { INDIAN_STATES, INDIAN_UNION_TERRITORIES } from '../data/indiaJurisdictions';
import { FreeBenefitDetailsModal } from '../components/free_benefits/FreeBenefitDetailsModal';
import { FreeBenefitEligibilityModal } from '../components/free_benefits/FreeBenefitEligibilityModal';
import { useLanguage } from '../context/LanguageContext';
import { useAuth } from '../context/AuthContext';
import { localizeFreeBenefit, getLocalizedCommonText, getLocalizedBenefitType } from '../utils/contentLocalizer';

const STATE_NAMES = new Set(INDIAN_STATES.map((s) => s.name));
const UT_NAMES = new Set(INDIAN_UNION_TERRITORIES.map((u) => u.name));

export const FreeBenefitsPage = () => {
  const { t, currentLang } = useLanguage();
  const { savedPlanIds, addToMyPlans, removeFromMyPlans, isAuthenticated, openAuthModal } = useAuth();
  const [sakhiChatOpen, setSakhiChatOpen] = useState(false);

  const [benefits, setBenefits] = useState([]);
  const [loading, setLoading] = useState(true);

  // Filters
  const [searchQuery, setSearchQuery] = useState('');
  const [debouncedSearch, setDebouncedSearch] = useState('');
  const [selectedLevel, setSelectedLevel] = useState('all');
  const [selectedState, setSelectedState] = useState('all');
  const [selectedCategory, setSelectedCategory] = useState('all');
  const [selectedBenefitType, setSelectedBenefitType] = useState('all');
  const [activeOnly, setActiveOnly] = useState(true);

  const requestIdRef = useRef(0);
  const abortControllerRef = useRef(null);

  // Modals
  const [selectedBenefit, setSelectedBenefit] = useState(null);
  const [eligibilityBenefit, setEligibilityBenefit] = useState(null);

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(searchQuery);
    }, 250);
    return () => clearTimeout(timer);
  }, [searchQuery]);

  const handleLevelChange = (newLevel) => {
    setSelectedLevel(newLevel);
    if (newLevel === 'central') {
      setSelectedState('all');
    } else if (newLevel === 'state' && (UT_NAMES.has(selectedState) || selectedState === 'All India')) {
      setSelectedState('all');
    } else if (newLevel === 'ut' && (STATE_NAMES.has(selectedState) || selectedState === 'All India')) {
      setSelectedState('all');
    }
  };

  const handleStateChange = (newState) => {
    setSelectedState(newState);
    if (newState === 'all') return;
    if (newState === 'All India') {
      if (selectedLevel === 'state' || selectedLevel === 'ut') {
        setSelectedLevel('all');
      }
      return;
    }
    if (selectedLevel === 'central') {
      setSelectedLevel('all');
    } else if (selectedLevel === 'ut' && STATE_NAMES.has(newState)) {
      setSelectedLevel('all');
    } else if (selectedLevel === 'state' && UT_NAMES.has(newState)) {
      setSelectedLevel('all');
    }
  };

  const fetchBenefits = useCallback(async (overrideSearch) => {
    const reqId = ++requestIdRef.current;
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
    }
    const controller = new AbortController();
    abortControllerRef.current = controller;

    const effectiveQuery = overrideSearch !== undefined ? overrideSearch : debouncedSearch;
    setLoading(true);
    const params = {
      level: selectedLevel !== 'all' ? selectedLevel : undefined,
      state: selectedState !== 'all' ? selectedState : undefined,
      category: selectedCategory !== 'all' ? selectedCategory : undefined,
      benefit_type: selectedBenefitType !== 'all' ? selectedBenefitType : undefined,
      status: activeOnly ? 'active_listed' : undefined,
      include_discontinued: !activeOnly,
      q: effectiveQuery.trim() || undefined
    };

    try {
      const data = await getFreeBenefits(params, { signal: controller.signal });
      if (reqId !== requestIdRef.current || controller.signal.aborted) return;
      if (Array.isArray(data)) {
        const safeFiltered = selectedState !== 'all'
          ? data.filter((b) => benefitMatchesStateFilter(b, selectedState))
          : data;
        setBenefits(safeFiltered);
      } else {
        setBenefits(filterLocalFreeBenefits(params));
      }
    } catch (err) {
      if (err?.name === 'AbortError' || reqId !== requestIdRef.current) return;
      console.warn('Free Benefits fetch notice, using verified local dataset:', err);
      setBenefits(filterLocalFreeBenefits(params));
    } finally {
      if (reqId === requestIdRef.current) {
        setLoading(false);
      }
    }
  }, [selectedLevel, selectedState, selectedCategory, selectedBenefitType, activeOnly, debouncedSearch, currentLang]);

  useEffect(() => {
    fetchBenefits();
    return () => {
      if (abortControllerRef.current) {
        abortControllerRef.current.abort();
      }
    };
  }, [fetchBenefits]);

  const handleSearchSubmit = (e) => {
    e.preventDefault();
    setDebouncedSearch(searchQuery);
    fetchBenefits(searchQuery);
  };

  const handleResetFilters = () => {
    setSearchQuery('');
    setDebouncedSearch('');
    setSelectedLevel('all');
    setSelectedState('all');
    setSelectedCategory('all');
    setSelectedBenefitType('all');
    setActiveOnly(true);
  };

  return (
    <div className="min-h-screen bg-[#060b08] text-slate-100 flex flex-col selection:bg-emerald-600 selection:text-white">
      {/* Sticky Sanchay Header / Navbar Banner */}
      <Navbar />

      <main className="flex-1 max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-8 pb-20 w-full">
        
        {/* Page Hero Header */}
        <div className="mb-10 text-center max-w-3xl mx-auto">
          <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-emerald-950/80 text-emerald-300 text-xs font-mono font-bold uppercase tracking-wider mb-4 border border-emerald-500/30 shadow-2xs">
            <Gift className="w-4 h-4 text-emerald-400" />
            <span>Verified Sovereign Free Benefits & Assistance</span>
          </div>
          
          <h1 className="font-serif font-extrabold text-3xl sm:text-5xl text-white tracking-tight leading-tight">
            Free Benefits & Direct Assistance
          </h1>
          <p className="mt-3 text-sm sm:text-base text-slate-300 leading-relaxed">
            Discover 100% free food grains, zero-cost skill development with stipends, and state educational scholarships without middleman commissions.
          </p>
        </div>

        {/* Filter Controls Bar */}
        <div className="bg-[#0c1611]/90 rounded-3xl p-6 shadow-2xl border border-emerald-500/20 mb-10">
          <form onSubmit={handleSearchSubmit} className="space-y-4">
            
            {/* Search row */}
            <div className="flex flex-col sm:flex-row items-center gap-3">
              <div className="relative flex-1 w-full">
                <Search className="w-4 h-4 text-slate-400 absolute left-4 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  placeholder="Search by benefit name, free coaching, PMGKAY, state, or keywords..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className="w-full pl-11 pr-10 py-3 rounded-2xl bg-[#060b08] border border-emerald-500/25 text-xs sm:text-sm font-medium text-white placeholder:text-slate-500 focus:border-emerald-400 focus:outline-hidden transition-colors"
                />
                {searchQuery && (
                  <button
                    type="button"
                    onClick={() => setSearchQuery('')}
                    aria-label="Clear free benefits search"
                    className="absolute right-3 top-1/2 -translate-y-1/2 p-1 rounded-full text-slate-400 hover:text-white transition-colors cursor-pointer"
                  >
                    <X className="w-4 h-4" />
                  </button>
                )}
              </div>

              <button
                type="submit"
                className="w-full sm:w-auto px-6 py-3 rounded-2xl bg-emerald-600 hover:bg-emerald-500 text-white font-mono font-bold text-xs uppercase tracking-wider transition-colors cursor-pointer shadow-xs"
              >
                Search Benefits
              </button>

              <button
                type="button"
                onClick={handleResetFilters}
                className="w-full sm:w-auto px-4 py-3 rounded-2xl bg-[#060b08] hover:bg-[#12221a] text-slate-300 border border-emerald-500/20 font-mono font-bold text-xs uppercase tracking-wider transition-colors cursor-pointer"
              >
                Reset
              </button>
            </div>

            {/* Dropdown Filters Grid */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 pt-2 text-xs">
              
              {/* 1. Level / Authority */}
              <div>
                <label className="block font-mono font-bold uppercase tracking-wider text-slate-400 mb-1">
                  Jurisdiction / Level
                </label>
                <select
                  value={selectedLevel}
                  onChange={(e) => handleLevelChange(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl bg-[#060b08] border border-emerald-500/25 font-bold text-white focus:border-emerald-400 focus:outline-hidden"
                >
                  <option value="all" className="bg-[#0c1611] text-white">All Levels (Central + State + UT)</option>
                  <option value="central" className="bg-[#0c1611] text-white">Central Government Only</option>
                  <option value="state" className="bg-[#0c1611] text-white">State Governments Only</option>
                  <option value="ut" className="bg-[#0c1611] text-white">Union Territories (UT) Only</option>
                </select>
              </div>

              {/* 2. State */}
              <div>
                <label className="block font-mono font-bold uppercase tracking-wider text-slate-400 mb-1">
                  State / UT
                </label>
                <select
                  value={selectedState}
                  onChange={(e) => handleStateChange(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl bg-[#060b08] border border-emerald-500/25 font-bold text-white focus:border-emerald-400 focus:outline-hidden"
                >
                  <option value="all" className="bg-[#0c1611] text-white">All States, UTs & Central</option>
                  <option value="All India" className="bg-[#0c1611] text-white">All India (Central Schemes)</option>
                  <optgroup label="States (28)" className="bg-[#0c1611] text-white">
                    {INDIAN_STATES.map((st) => (
                      <option key={st.code} value={st.name} className="bg-[#0c1611] text-white">{st.name}</option>
                    ))}
                  </optgroup>
                  <optgroup label="Union Territories (8)" className="bg-[#0c1611] text-white">
                    {INDIAN_UNION_TERRITORIES.map((ut) => (
                      <option key={ut.code} value={ut.name} className="bg-[#0c1611] text-white">{ut.name}</option>
                    ))}
                  </optgroup>
                </select>
              </div>

              {/* 3. Category */}
              <div>
                <label className="block font-mono font-bold uppercase tracking-wider text-slate-400 mb-1">
                  Category
                </label>
                <select
                  value={selectedCategory}
                  onChange={(e) => setSelectedCategory(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl bg-[#060b08] border border-emerald-500/25 font-bold text-white focus:border-emerald-400 focus:outline-hidden"
                >
                  <option value="all" className="bg-[#0c1611] text-white">All Categories</option>
                  <option value="food" className="bg-[#0c1611] text-white">Food & Essential Rations</option>
                  <option value="education" className="bg-[#0c1611] text-white">Education & Scholarships</option>
                  <option value="skill_employment" className="bg-[#0c1611] text-white">Skill & Employment</option>
                  <option value="health" className="bg-[#0c1611] text-white">Health & Healthcare</option>
                  <option value="energy_utility" className="bg-[#0c1611] text-white">Energy & Utility</option>
                </select>
              </div>

              {/* 4. Benefit Type */}
              <div>
                <label className="block font-mono font-bold uppercase tracking-wider text-slate-400 mb-1">
                  Benefit Type
                </label>
                <select
                  value={selectedBenefitType}
                  onChange={(e) => setSelectedBenefitType(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl bg-[#060b08] border border-emerald-500/25 font-bold text-white focus:border-emerald-400 focus:outline-hidden"
                >
                  <option value="all" className="bg-[#0c1611] text-white">All Benefit Types</option>
                  <option value="completely_free" className="bg-[#0c1611] text-white">Completely Free (100% Free)</option>
                  <option value="free_training" className="bg-[#0c1611] text-white">Free Training & Stipend</option>
                  <option value="free_coaching" className="bg-[#0c1611] text-white">Free Coaching</option>
                  <option value="scholarship" className="bg-[#0c1611] text-white">Scholarship & Allowance</option>
                  <option value="tuition_fee_assistance" className="bg-[#0c1611] text-white">Tuition Fee Assistance</option>
                  <option value="financial_assistance" className="bg-[#0c1611] text-white">Financial Incentive</option>
                  <option value="subsidy" className="bg-[#0c1611] text-white">Direct Subsidy & Financial Assistance</option>
                </select>
              </div>

            </div>

            {/* Active Only Switch */}
            <div className="pt-2 flex items-center justify-between border-t border-emerald-500/15">
              <label className="inline-flex items-center gap-2 cursor-pointer text-xs font-semibold text-slate-300">
                <input
                  type="checkbox"
                  checked={activeOnly}
                  onChange={(e) => setActiveOnly(e.target.checked)}
                  className="w-4 h-4 rounded text-emerald-600 border-emerald-500/30 bg-[#060b08] focus:ring-emerald-500"
                />
                <span className="text-emerald-300">Show Only Active & Verified Listed Benefits</span>
              </label>

              <span className="text-xs font-mono font-bold text-slate-400">
                {(() => {
                  const baseCount = activeOnly
                    ? `${benefits.length} active benefit(s) found`
                    : `${benefits.length} benefit(s) found (${benefits.filter((b) => b.status === 'discontinued').length} discontinued)`;
                  if (selectedState === 'all' || selectedState === 'All India') {
                    return baseCount;
                  }
                  const stateSpecificCount = benefits.filter((b) =>
                    extractBenefitJurisdictions(b).canonicalStates.has(selectedState)
                  ).length;
                  const allIndiaCount = benefits.filter((b) =>
                    !extractBenefitJurisdictions(b).canonicalStates.has(selectedState) &&
                    extractBenefitJurisdictions(b).isAllIndia
                  ).length;
                  return `${baseCount} (${stateSpecificCount} ${selectedState} + ${allIndiaCount} All India)`;
                })()}
              </span>
            </div>

          </form>
        </div>

        {/* Benefits Grid */}
        {loading ? (
          <div className="py-20 text-center space-y-3">
            <RefreshCw className="w-8 h-8 text-emerald-400 animate-spin mx-auto" />
            <p className="font-mono text-xs font-bold text-slate-400 uppercase">Loading verified Free Benefits...</p>
          </div>
        ) : benefits.length === 0 ? (
          <div className="bg-[#0c1611] rounded-3xl p-12 text-center border border-emerald-500/20 shadow-2xl">
            <Gift className="w-12 h-12 text-slate-500 mx-auto mb-3" />
            <h3 className="font-serif font-bold text-xl text-white">No matching Free Benefits found</h3>
            <p className="text-xs text-slate-300 mt-1 max-w-md mx-auto">
              Try adjusting your filter criteria or clear the search keyword to browse all active verified schemes.
            </p>
            <button
              onClick={handleResetFilters}
              className="mt-5 px-5 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-mono font-bold text-xs uppercase cursor-pointer"
            >
              Reset All Filters
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {benefits.map((item) => {
              const locItem = localizeFreeBenefit(item, currentLang);
              const displayName = locItem.displayName || item.name;
              const displayBenefit = locItem.displayBenefit || item.benefit;
              const displayElig = locItem.displayEligibility || item.eligibility_text || item.eligibility;
              const displayType = locItem.displayBenefitType || getLocalizedBenefitType(item.benefit_type, currentLang);
              const isCompletelyFree = item.benefit_type === 'completely_free';
              const isDiscontinued = item.status === 'discontinued';

              return (
                <div
                  key={item.benefit_id}
                  className="bg-[#0c1611]/90 rounded-3xl border border-emerald-500/20 shadow-card hover:shadow-[0_0_24px_rgba(16,185,129,0.2)] hover:border-emerald-400/50 hover:bg-[#101e17] transition-all p-6 flex flex-col justify-between space-y-4"
                >
                  <div>
                    {/* Top Badges */}
                    <div className="flex items-center justify-between gap-2 mb-3">
                      {isDiscontinued ? (
                        <span className="px-2.5 py-1 rounded-full bg-red-950/90 text-red-300 border border-red-500/40 text-[10.5px] font-mono font-bold uppercase tracking-wider">
                          DISCONTINUED
                        </span>
                      ) : isCompletelyFree ? (
                        <span className="px-2.5 py-1 rounded-full bg-emerald-950/90 text-emerald-300 text-[10.5px] font-mono font-bold uppercase tracking-wider border border-emerald-500/30">
                          ★ 100% FREE
                        </span>
                      ) : (
                        <span className="px-2.5 py-1 rounded-full bg-amber-950/90 text-amber-300 border border-amber-500/30 text-[10.5px] font-mono font-bold uppercase">
                          {displayType}
                        </span>
                      )}

                      <div className="flex items-center gap-1.5">
                        <span className="px-2.5 py-1 rounded-full bg-[#060b08] text-slate-300 border border-emerald-500/20 text-[10.5px] font-mono font-bold">
                          {item.state === 'All India' ? getLocalizedCommonText('central_govt', currentLang) : item.state}
                        </span>
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            if (!isAuthenticated) {
                              openAuthModal('login');
                              return;
                            }
                            const isSaved = savedPlanIds?.has(item.benefit_id);
                            if (isSaved) {
                              removeFromMyPlans(item.benefit_id);
                            } else {
                              addToMyPlans(item.benefit_id);
                            }
                          }}
                          title={savedPlanIds?.has(item.benefit_id) ? "Remove from My Plans" : "Save to My Plans"}
                          className={`p-1.5 rounded-full border transition-all cursor-pointer ${
                            savedPlanIds?.has(item.benefit_id)
                              ? 'bg-emerald-950/80 border-emerald-500/40 text-emerald-400 shadow-2xs'
                              : 'bg-[#060b08] border-emerald-500/20 text-slate-400 hover:text-emerald-300 hover:border-emerald-500/40'
                          }`}
                        >
                          <Bookmark className={`w-3.5 h-3.5 ${savedPlanIds?.has(item.benefit_id) ? 'fill-emerald-400 text-emerald-400' : ''}`} />
                        </button>
                      </div>
                    </div>

                    {/* Title */}
                    <h3 className="font-serif font-extrabold text-xl text-white leading-snug">
                      {displayName}
                    </h3>
                    <span className="text-[11px] font-mono text-slate-500 block mt-1">
                      ID: {item.benefit_id}
                    </span>

                    {isDiscontinued && item.lifecycle_warning && (
                      <div className="mt-2.5 p-2.5 rounded-xl bg-red-950/50 border border-red-500/30 text-[11px] text-red-200 leading-relaxed">
                        <strong className="font-mono uppercase text-[10px] text-red-300 block mb-0.5">
                          Discontinued Scheme Notice
                        </strong>
                        <span>{item.lifecycle_warning}</span>
                      </div>
                    )}

                    {/* Benefit summary box */}
                    <div className="mt-3 p-3 rounded-2xl bg-[#08120d] border border-emerald-500/20 text-xs text-slate-300">
                      <strong className="font-mono text-[10px] uppercase text-emerald-400 block mb-0.5">
                        {getLocalizedCommonText('what_you_get', currentLang)}:
                      </strong>
                      <p className="leading-relaxed line-clamp-3 font-medium">
                        {displayBenefit}
                      </p>
                    </div>

                    {/* Who can apply */}
                    <div className="mt-3 text-xs text-slate-300 line-clamp-2">
                      <strong className="text-white">{getLocalizedCommonText('who_can_apply', currentLang)}: </strong>
                      <span>{displayElig}</span>
                    </div>
                  </div>

                  {/* Actions Footer */}
                  <div className="pt-4 border-t border-emerald-500/15 flex items-center justify-between gap-2">
                    {isDiscontinued ? (
                      <span className="px-3 py-1.5 rounded-xl bg-red-950/60 text-red-300 border border-red-500/30 font-mono font-bold text-[10.5px] uppercase tracking-wider">
                        Applications Closed
                      </span>
                    ) : (
                      <button
                        onClick={() => setEligibilityBenefit(item)}
                        className="px-3.5 py-2 rounded-xl bg-emerald-950/60 hover:bg-emerald-900/80 text-emerald-300 border border-emerald-500/30 font-mono font-bold text-xs uppercase tracking-wider transition-colors inline-flex items-center gap-1 cursor-pointer"
                      >
                        <Sparkles className="w-3.5 h-3.5 text-amber-400" />
                        <span>Eligibility</span>
                      </button>
                    )}

                    <div className="flex items-center gap-1.5">
                      <button
                        onClick={() => setSelectedBenefit(item)}
                        className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-mono font-bold text-xs uppercase tracking-wider transition-colors cursor-pointer inline-flex items-center gap-1"
                      >
                        <span>Details</span>
                        <ArrowRight className="w-3.5 h-3.5" />
                      </button>

                      {!isDiscontinued && (item.application_url || item.official_source) && (
                        <a
                          href={item.application_url || item.official_source}
                          target="_blank"
                          rel="noreferrer"
                          title="Apply on Official Government Portal"
                          className="p-2 rounded-xl bg-[#060b08] hover:bg-[#12221a] text-slate-300 border border-emerald-500/20 transition-colors inline-flex items-center justify-center cursor-pointer"
                        >
                          <ExternalLink className="w-3.5 h-3.5 text-emerald-400" />
                        </a>
                      )}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}

      </main>

      {/* Editorial Footer */}
      <Footer />

      {/* Persistent Sakhi AI Floating Assistant */}
      <SakhiFloatingButton
        isOpen={sakhiChatOpen}
        onClick={() => setSakhiChatOpen(!sakhiChatOpen)}
      />

      {sakhiChatOpen && (
        <SakhiChatPanel
          isOpen={sakhiChatOpen}
          onClose={() => setSakhiChatOpen(false)}
        />
      )}

      {/* Details & Eligibility Modals */}
      <FreeBenefitDetailsModal
        benefit={selectedBenefit}
        isOpen={Boolean(selectedBenefit)}
        onClose={() => setSelectedBenefit(null)}
        onCheckEligibility={(b) => setEligibilityBenefit(b)}
      />

      <FreeBenefitEligibilityModal
        benefit={eligibilityBenefit}
        isOpen={Boolean(eligibilityBenefit)}
        onClose={() => setEligibilityBenefit(null)}
        onViewDetails={(b) => setSelectedBenefit(b)}
      />
    </div>
  );
};
