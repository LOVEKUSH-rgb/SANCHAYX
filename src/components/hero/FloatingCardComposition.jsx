import React from 'react';
import { SovereignVault3D } from './SovereignVault3D';

export const FloatingCardComposition = () => {
  return (
    <div className="relative isolate mx-auto h-[clamp(260px,70vw,330px)] w-full max-w-[540px] md:h-[clamp(340px,41vw,420px)] lg:h-[clamp(410px,36vw,500px)]">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-4 rounded-full bg-[radial-gradient(ellipse_at_48%_46%,#E4EFE6_0%,rgba(231,241,235,0.45)_48%,transparent_74%)]"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-[26%] bottom-[7%] h-[6.5%] rounded-[50%] bg-[radial-gradient(ellipse,rgba(23,107,80,0.16),transparent_72%)] blur-[4px]"
      />
      <SovereignVault3D />
    </div>
  );
};
