import React, { Suspense, lazy } from 'react';
import { BrowserRouter as Router, Routes, Route } from 'react-router-dom';
import { LanguageProvider } from './context/LanguageContext';
import { AuthProvider } from './context/AuthContext';
import { AuthModal } from './components/auth/AuthModal';
import { CustomCursor } from './components/common/CustomCursor';
import { ScrollToTop } from './components/common/ScrollToTop';
import { LandingPage } from './pages/LandingPage';

const lazyNamed = (loader, exportName) =>
  lazy(() => loader().then((mod) => ({ default: mod[exportName] })));

const ProfilePage = lazyNamed(() => import('./pages/ProfilePage'), 'ProfilePage');
const GoalPage = lazyNamed(() => import('./pages/GoalPage'), 'GoalPage');
const PreferencesPage = lazyNamed(() => import('./pages/PreferencesPage'), 'PreferencesPage');
const RecommendationsPage = lazyNamed(() => import('./pages/RecommendationsPage'), 'RecommendationsPage');
const ComparePage = lazyNamed(() => import('./pages/ComparePage'), 'ComparePage');
const SourcesPage = lazyNamed(() => import('./pages/SourcesPage'), 'SourcesPage');
const MyPlansPage = lazyNamed(() => import('./pages/MyPlansPage'), 'MyPlansPage');
const MyProfilePage = lazyNamed(() => import('./pages/MyProfilePage'), 'MyProfilePage');
const LICPage = lazyNamed(() => import('./pages/LICPage'), 'LICPage');
const FreeBenefitsPage = lazyNamed(() => import('./pages/FreeBenefitsPage'), 'FreeBenefitsPage');
const ManualCalculatorPage = lazyNamed(() => import('./pages/ManualCalculatorPage'), 'ManualCalculatorPage');
const SchemesPage = lazyNamed(() => import('./pages/SchemesPage'), 'SchemesPage');
const MarketsPage = lazyNamed(() => import('./pages/MarketsPage'), 'MarketsPage');
const FinancialHealthPage = lazyNamed(() => import('./pages/FinancialHealthPage'), 'FinancialHealthPage');
const AdminReviewPage = lazyNamed(() => import('./pages/AdminReviewPage'), 'AdminReviewPage');

const RouteLoadingFallback = () => (
  <div className="min-h-screen flex items-center justify-center bg-[#F8FAF8] text-[#176B50]">
    <div className="flex flex-col items-center gap-3">
      <div className="w-8 h-8 rounded-full border-2 border-[#176B50] border-t-transparent animate-spin" />
      <span className="text-xs font-mono uppercase tracking-wider font-semibold">Loading SANCHAY...</span>
    </div>
  </div>
);

export default function App() {
  return (
    <LanguageProvider>
      <AuthProvider>
        <Router>
          <ScrollToTop />
          <CustomCursor />
          <div className="min-h-screen bg-[#F8FAF8] text-[#202B26] font-sans overflow-x-hidden w-full relative">
            <Suspense fallback={<RouteLoadingFallback />}>
              <Routes>
                <Route path="/" element={<LandingPage />} />
                <Route path="/profile" element={<ProfilePage />} />
                <Route path="/goal" element={<GoalPage />} />
                <Route path="/preferences" element={<PreferencesPage />} />
                <Route path="/recommendations" element={<RecommendationsPage />} />
                <Route path="/compare" element={<ComparePage />} />
                <Route path="/sources" element={<SourcesPage />} />
                <Route path="/my-plans" element={<MyPlansPage />} />
                <Route path="/my-profile" element={<MyProfilePage />} />
                <Route path="/lic" element={<LICPage />} />
                <Route path="/lic-plans" element={<LICPage />} />
                <Route path="/free-benefits" element={<FreeBenefitsPage />} />
                <Route path="/benefits" element={<FreeBenefitsPage />} />
                <Route path="/calculator" element={<ManualCalculatorPage />} />
                <Route path="/financial-health" element={<FinancialHealthPage />} />
                <Route path="/smart-budget" element={<FinancialHealthPage />} />
                <Route path="/budget" element={<FinancialHealthPage />} />
                <Route path="/schemes" element={<SchemesPage />} />
                <Route path="/markets" element={<MarketsPage />} />
                <Route path="/admin/review" element={<AdminReviewPage />} />
              </Routes>
            </Suspense>
            <AuthModal />
          </div>
        </Router>
      </AuthProvider>
    </LanguageProvider>
  );
}
