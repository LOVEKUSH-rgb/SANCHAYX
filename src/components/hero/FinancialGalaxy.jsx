import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  MessageCircle, Landmark, Gift, ShieldCheck, Wallet, Target,
  Sparkles, ArrowUpRight
} from 'lucide-react';
import { API_BASE_URL, fetchSchemes, fetchLicPlans } from '../../services/api';

const FEATURES = [
  { id: 'sakhi', title: 'Sakhi AI', subtitle: 'Your money companion', icon: MessageCircle, href: null, color: '#176B50', action: 'Ask Sakhi' },
  { id: 'schemes', title: 'Government Schemes', subtitle: 'Verified public support', icon: Landmark, href: '/schemes', color: '#C18B38', action: 'Explore' },
  { id: 'benefits', title: 'Free Benefits', subtitle: 'Support you can access', icon: Gift, href: '/free-benefits', color: '#398A78', action: 'Discover' },
  { id: 'lic', title: 'LIC Plans', subtitle: 'Understand protection', icon: ShieldCheck, href: '/lic', color: '#B58A4A', action: 'Explore' },
  { id: 'budget', title: 'Smart Budget', subtitle: 'Build financial health', icon: Wallet, href: '/financial-health', color: '#477A9B', action: 'Plan' },
  { id: 'goal', title: 'Goal Simulator', subtitle: 'Plan your next milestone', icon: Target, href: '/goal', color: '#8B78A8', action: 'Simulate' }
];

const getCount = (payload, keys = []) => {
  if (Array.isArray(payload)) return payload.length;
  for (const key of keys) {
    if (Array.isArray(payload?.[key])) return payload[key].length;
    if (Number.isFinite(Number(payload?.[key]))) return Number(payload[key]);
  }
  return null;
};

export function FinancialGalaxy({ onOpenSakhi }) {
  const [counts, setCounts] = useState({ schemes: null, benefits: null, lic: null });

  useEffect(() => {
    let active = true;
    Promise.allSettled([
      fetchSchemes({ limit: 300 }),
      fetch(`${API_BASE_URL}/api/v1/free-benefits?status=active_listed`).then((response) => {\n        if (!response.ok) throw new Error('Free Benefits API unavailable');\n        return response.json();\n      }),
      fetchLicPlans({})
    ]).then(([schemesResult, benefitsResult, licResult]) => {
      if (!active) return;
      const schemes = schemesResult.status === 'fulfilled'
        ? getCount(schemesResult.value, ['total', 'total_count', 'count', 'items', 'schemes'])
        : null;
      const benefits = benefitsResult.status === 'fulfilled'
        ? getCount(benefitsResult.value, ['total', 'total_count', 'count', 'items', 'benefits'])
        : null;
      const lic = licResult.status === 'fulfilled'
        ? getCount(licResult.value, ['total', 'total_count', 'count', 'items', 'plans'])
        : null;
      setCounts({ schemes, benefits, lic });
    });
    return () => { active = false; };
  }, []);

  const metricFor = (id) => {
    if (id === 'schemes') return counts.schemes;
    if (id === 'benefits') return counts.benefits;
    if (id === 'lic') return counts.lic;
    return null;
  };

  return (
    <div className="financial-galaxy relative mx-auto w-full max-w-[570px] py-3 sm:py-5" aria-label="Explore SANCHAY features">
      <style>{`
        .financial-galaxy .galaxy-core{background:radial-gradient(circle at 35% 28%,#3b9872 0%,#176b50 42%,#0d4432 78%,#092e23 100%);box-shadow:0 18px 48px rgba(23,107,80,.24),inset 0 2px 12px rgba(255,255,255,.25)}
        .financial-galaxy .galaxy-orbit{border:1px solid rgba(193,139,56,.35);border-radius:50%;position:absolute;inset:7%;transform:rotate(-18deg);pointer-events:none}
        .financial-galaxy .galaxy-orbit:after{content:"";position:absolute;inset:10%;border:1px dashed rgba(23,107,80,.2);border-radius:50%}
        .financial-galaxy .galaxy-card{background:rgba(255,255,255,.94);border:1px solid #e0eae3;box-shadow:0 8px 24px rgba(28,58,43,.07);transition:transform .2s ease,box-shadow .2s ease,border-color .2s ease}
        .financial-galaxy .galaxy-card:hover{transform:translateY(-4px);box-shadow:0 14px 30px rgba(28,58,43,.12);border-color:#9bbfa9}
        .financial-galaxy .galaxy-card:focus-visible{outline:3px solid #c18b38;outline-offset:3px}
        @media(prefers-reduced-motion:reduce){.financial-galaxy .galaxy-card{transition:none}}
      `}</style>
      <div className="galaxy-orbit" aria-hidden="true" />
      <div className="galaxy-core relative z-10 mx-auto mb-5 flex h-[82px] w-[82px] flex-col items-center justify-center rounded-full border-[4px] border-[#E7D4A8] text-white ring-4 ring-white/70 sm:mb-6 sm:h-[96px] sm:w-[96px]">\n        <Sparkles size={18} className="mb-1 text-[#F2D89B]" />\n        <span className="text-xs font-extrabold tracking-[.16em]">SANCHAY</span>\n        <span className="mt-0.5 text-[7px] font-medium tracking-[.12em] text-white/75">FINANCIAL GALAXY</span>\n      </div>\n      <div className="relative z-10 grid grid-cols-2 gap-3 sm:gap-4">
        {FEATURES.map((feature, index) => {
          const Icon = feature.icon;
          const metric = metricFor(feature.id);
          const content = (
            <>
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-2xl" style={{ backgroundColor: feature.color + '18', color: feature.color }}>
                <Icon size={21} strokeWidth={1.8} />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block text-[13px] font-bold leading-tight text-[#202B26] sm:text-sm">{feature.title}</span>
                <span className="mt-1 block text-[11px] leading-snug text-[#77827C]">{feature.subtitle}</span>
                {metric !== null && <span className="mt-2 block text-xs font-semibold tabular-nums" style={{ color: feature.color }}>{metric.toLocaleString('en-IN')} in catalogue</span>}
                <span className="mt-2 inline-flex items-center gap-1 text-[10px] font-bold uppercase tracking-wider" style={{ color: feature.color }}>{feature.action}<ArrowUpRight size={12}/></span>
              </span>
            </>
          );
          const classes = "galaxy-card flex min-h-[116px] items-start gap-2.5 rounded-2xl p-3 text-left sm:min-h-[128px] sm:p-4";
          return feature.href ? (
            <Link key={feature.id} to={feature.href} className={classes}>{content}</Link>
          ) : (
            <button key={feature.id} type="button" onClick={onOpenSakhi} className={classes}>
              {content}
            </button>
          );
        })}
      </div>
      <p className="mt-4 text-center text-[10px] text-[#77827C]">Explore SANCHAY's six connected tools. Catalogue counts appear only when the live services respond.</p>
    </div>
  );
}
