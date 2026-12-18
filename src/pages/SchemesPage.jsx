import React, { useState, useEffect, useCallback, useRef } from 'react';
import { Navbar } from '../components/layout/Navbar';
import { Footer } from '../components/layout/Footer';
import { FeaturedSchemesSection } from '../components/sections/FeaturedSchemesSection';
import { ProductDetailsModal } from '../components/common/ProductDetailsModal';
import { SakhiFloatingButton } from '../components/assistant/SakhiFloatingButton';
import { SakhiChatPanel } from '../components/assistant/SakhiChatPanel';
import { MOCK_SCHEMES } from '../data/mockSchemes';
import { INDIAN_STATES, INDIAN_UNION_TERRITORIES } from '../data/indiaJurisdictions';
import { fetchSchemes } from '../services/api';
import { useLocation } from 'react-router-dom';
import { useLanguage } from '../context/LanguageContext';

const STATE_NAMES = new Set(INDIAN_STATES.map((s) => s.name));
const UT_NAMES = new Set(INDIAN_UNION_TERRITORIES.map((u) => u.name));

export const SchemesPage = () => {
  const { currentLang } = useLanguage();
  const [sakhiChatOpen, setSakhiChatOpen] = useState(false);
  const [selectedItem, setSelectedItem] = useState(null);
  const [schemesList, setSchemesList] = useState(
    MOCK_SCHEMES.map(s => ({ ...s, isInsurance: false }))
  );
  const [loading, setLoading] = useState(false);
  const [apiError, setApiError] = useState(null);
  const [usingFallback, setUsingFallback] = useState(false);

  const location = useLocation();
  const searchParams = new URLSearchParams(location.search);
  const initialCategory = searchParams.get('category') || 'all';
  const initialSearch = searchParams.get('q') || '';
  const initialLifeStage = searchParams.get('stage') || 'all';

  // Nationwide jurisdiction & lifecycle filters (integrated with Stage 1B backend API)
  const [selectedLevel, setSelectedLevel] = useState('all');
  const [selectedState, setSelectedState] = useState('all');
  const [stateOnly, setStateOnly] = useState(false);
  const [includeLegacy, setIncludeLegacy] = useState(false);
  const [searchTerm, setSearchTerm] = useState(initialSearch);
  const [debouncedSearch, setDebouncedSearch] = useState(initialSearch);
  const [isSearching, setIsSearching] = useState(false);

  const requestIdRef = useRef(0);
  const abortControllerRef = useRef(null);
  const hasLoadedRef = useRef(false);
  const baseCatalogRef = useRef([]);
  const lastScopeKeyRef = useRef('');

  useEffect(() => {
    setSearchTerm(initialSearch);
    setDebouncedSearch(initialSearch);
  }, [initialSearch]);

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(searchTerm);
    }, 250);
    return () => clearTimeout(timer);
  }, [searchTerm]);

  const handleLevelChange = (newLevel) => {
    setSelectedLevel(newLevel);
    if (newLevel === 'central') {
      setSelectedState('all');
      setStateOnly(false);
    } else if (newLevel === 'state' && UT_NAMES.has(selectedState)) {
      setSelectedState('all');
      setStateOnly(false);
    } else if (newLevel === 'ut' && STATE_NAMES.has(selectedState)) {
      setSelectedState('all');
      setStateOnly(false);
    }
  };

  const handleStateChange = (newState) => {
    setSelectedState(newState);
    if (newState === 'all') {
      setStateOnly(false);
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

  const loadSchemes = useCallback(async () => {
    const reqId = ++requestIdRef.current;
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
    }
    const controller = new AbortController();
    abortControllerRef.current = controller;

    const trimmedSearch = debouncedSearch.trim();
    const scopeKey = `${selectedLevel}|${selectedState}|${stateOnly}|${includeLegacy}`;
    const isSearchRefresh = hasLoadedRef.current && lastScopeKeyRef.current === scopeKey;

    if (!isSearchRefresh) {
      baseCatalogRef.current = [];
      setLoading(true);
    } else {
      setIsSearching(true);
    }
    setApiError(null);

    const params = {
      limit: 300,
      level: selectedLevel !== 'all' ? selectedLevel : undefined,
      state: selectedState !== 'all' ? selectedState : undefined,
      state_only: selectedState !== 'all' && stateOnly ? true : undefined,
      include_legacy: includeLegacy ? true : undefined,
      search: trimmedSearch || undefined,
    };

    try {
      const liveSchemes = await fetchSchemes(params, { signal: controller.signal });
      if (reqId !== requestIdRef.current || controller.signal.aborted) return;

      if (liveSchemes !== null && Array.isArray(liveSchemes)) {
        const govtOnly = liveSchemes.filter(
          (s) => !s.isInsurance && s.category !== 'insurance' && s.source !== 'lic'
        );
        hasLoadedRef.current = true;
        lastScopeKeyRef.current = scopeKey;

        if (!trimmedSearch) {
          baseCatalogRef.current = govtOnly;
          setSchemesList(govtOnly);
        } else {
          // Keep full catalog for the current jurisdiction scope alongside backend search hits
          // so instant typing/backspacing never loses results before debounced sync settles.
          const mergedMap = new Map();
          for (const item of govtOnly) {
            mergedMap.set(item.scheme_id || item.id, item);
          }
          for (const item of baseCatalogRef.current) {
            const id = item.scheme_id || item.id;
            if (!mergedMap.has(id)) {
              mergedMap.set(id, item);
            }
          }
          setSchemesList(Array.from(mergedMap.values()));
        }
        setUsingFallback(false);
      } else {
        setSchemesList(MOCK_SCHEMES.map((s) => ({ ...s, isInsurance: false })));
        setUsingFallback(true);
        setApiError('Unable to reach live backend catalog; displaying local fallback snapshot.');
      }
    } catch (err) {
      if (err?.name === 'AbortError' || reqId !== requestIdRef.current) return;
      console.warn('API scheme load notice, using local verified dataset:', err);
      setSchemesList(MOCK_SCHEMES.map((s) => ({ ...s, isInsurance: false })));
      setUsingFallback(true);
      setApiError('Unable to reach live backend catalog; displaying local fallback snapshot.');
    } finally {
      if (reqId === requestIdRef.current) {
        setLoading(false);
        setIsSearching(false);
      }
    }
  }, [selectedLevel, selectedState, stateOnly, includeLegacy, debouncedSearch, currentLang]);

  useEffect(() => {
    loadSchemes();
    return () => {
      if (abortControllerRef.current) {
        abortControllerRef.current.abort();
      }
    };
  }, [loadSchemes]);

  return (
    <div className="min-h-screen bg-[#F8FAF8] text-[#202B26] flex flex-col font-sans">
      <Navbar />
      <main className="flex-1 pt-4 sm:pt-6">
        <FeaturedSchemesSection
          schemes={schemesList}
          onSelectScheme={(scheme) => setSelectedItem(scheme)}
          initialCategory={initialCategory}
          initialSearch={initialSearch}
          onSearchQueryChange={setSearchTerm}
          isSearching={isSearching}
          initialLifeStage={initialLifeStage}
          selectedLevel={selectedLevel}
          onLevelChange={handleLevelChange}
          selectedState={selectedState}
          onStateChange={handleStateChange}
          stateOnly={stateOnly}
          onStateOnlyChange={setStateOnly}
          includeLegacy={includeLegacy}
          onIncludeLegacyChange={setIncludeLegacy}
          loading={loading}
          apiError={apiError}
          usingFallback={usingFallback}
          onRetry={loadSchemes}
        />
      </main>
      {selectedItem && (
        <ProductDetailsModal
          item={selectedItem}
          onClose={() => setSelectedItem(null)}
        />
      )}
      <Footer />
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
    </div>
  );
};
