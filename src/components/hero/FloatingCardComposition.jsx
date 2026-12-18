import React from 'react';
import { FinancialGalaxy } from './FinancialGalaxy';

export const FloatingCardComposition = ({ onOpenSakhi }) => (
  <div className="relative isolate mx-auto w-full max-w-[570px]">
    <div aria-hidden="true" className="pointer-events-none absolute inset-3 rounded-[42%] bg-[radial-gradient(ellipse_at_48%_46%,#E4EFE6_0%,rgba(231,241,235,0.45)_48%,transparent_74%)]" />
    <FinancialGalaxy onOpenSakhi={onOpenSakhi} />
  </div>
);
