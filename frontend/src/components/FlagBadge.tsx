import React from 'react';

export const FlagBadge: React.FC<{ code: string }> = ({ code }) => {
  const cc = (code || 'IR').toUpperCase();

  if (cc === 'BR') {
    return (
      <svg viewBox="0 0 21 14" className="w-[18px] h-[12px] rounded-[2px] shrink-0 ring-1 ring-black/40">
        <rect width="21" height="14" fill="#009c3b" />
        <polygon points="10.5,1.6 18.8,7 10.5,12.4 2.2,7" fill="#ffdf00" />
        <circle cx="10.5" cy="7" r="3.2" fill="#002776" />
        <path d="M7.6,6.8 Q10.5,5.9 13.4,7.3" stroke="#fff" strokeWidth="0.9" fill="none" />
      </svg>
    );
  }
  if (cc === 'US') {
    return (
      <svg viewBox="0 0 21 14" className="w-[18px] h-[12px] rounded-[2px] shrink-0 ring-1 ring-black/40">
        <rect width="21" height="14" fill="#fff" />
        {[0, 2, 4, 6, 8, 10, 12].map((y) => (
          <rect key={y} y={y} width="21" height="1.15" fill="#b22234" />
        ))}
        <rect width="9.2" height="7.6" fill="#0a3161" />
      </svg>
    );
  }
  if (cc === 'DE') {
    return (
      <svg viewBox="0 0 21 14" className="w-[18px] h-[12px] rounded-[2px] shrink-0 ring-1 ring-black/40">
        <rect width="21" height="4.7" fill="#111" />
        <rect y="4.7" width="21" height="4.7" fill="#dd0000" />
        <rect y="9.4" width="21" height="4.7" fill="#ffce00" />
      </svg>
    );
  }
  if (cc === 'ES') {
    return (
      <svg viewBox="0 0 21 14" className="w-[18px] h-[12px] rounded-[2px] shrink-0 ring-1 ring-black/40">
        <rect width="21" height="14" fill="#aa151b" />
        <rect y="3.5" width="21" height="7" fill="#f1bf00" />
      </svg>
    );
  }
  if (cc === 'IT') {
    return (
      <svg viewBox="0 0 21 14" className="w-[18px] h-[12px] rounded-[2px] shrink-0 ring-1 ring-black/40">
        <rect width="7" height="14" fill="#009246" />
        <rect x="7" width="7" height="14" fill="#fff" />
        <rect x="14" width="7" height="14" fill="#ce2b37" />
      </svg>
    );
  }
  if (cc === 'FR') {
    return (
      <svg viewBox="0 0 21 14" className="w-[18px] h-[12px] rounded-[2px] shrink-0 ring-1 ring-black/40">
        <rect width="7" height="14" fill="#002395" />
        <rect x="7" width="7" height="14" fill="#fff" />
        <rect x="14" width="7" height="14" fill="#ed2939" />
      </svg>
    );
  }
  if (cc === 'CA') {
    return (
      <svg viewBox="0 0 21 14" className="w-[18px] h-[12px] rounded-[2px] shrink-0 ring-1 ring-black/40">
        <rect width="21" height="14" fill="#fff" />
        <rect width="5.5" height="14" fill="#d80621" />
        <rect x="15.5" width="5.5" height="14" fill="#d80621" />
        <circle cx="10.5" cy="7" r="2.2" fill="#d80621" />
      </svg>
    );
  }
  if (cc === 'GB') {
    return (
      <svg viewBox="0 0 21 14" className="w-[18px] h-[12px] rounded-[2px] shrink-0 ring-1 ring-black/40">
        <rect width="21" height="14" fill="#012169" />
        <path d="M0,0 L21,14 M21,0 L0,14" stroke="#fff" strokeWidth="2.6" />
        <path d="M0,0 L21,14 M21,0 L0,14" stroke="#c8102e" strokeWidth="1.2" />
        <rect x="8.5" width="4" height="14" fill="#fff" />
        <rect y="5" width="21" height="4" fill="#fff" />
        <rect x="9.3" width="2.4" height="14" fill="#c8102e" />
        <rect y="5.8" width="21" height="2.4" fill="#c8102e" />
      </svg>
    );
  }
  if (cc === 'PT') {
    return (
      <svg viewBox="0 0 21 14" className="w-[18px] h-[12px] rounded-[2px] shrink-0 ring-1 ring-black/40">
        <rect width="8.5" height="14" fill="#006600" />
        <rect x="8.5" width="12.5" height="14" fill="#ff0000" />
        <circle cx="8.5" cy="7" r="2.6" fill="#ffcc00" />
      </svg>
    );
  }
  if (cc === 'AR') {
    return (
      <svg viewBox="0 0 21 14" className="w-[18px] h-[12px] rounded-[2px] shrink-0 ring-1 ring-black/40">
        <rect width="21" height="4.7" fill="#74acdf" />
        <rect y="4.7" width="21" height="4.7" fill="#fff" />
        <rect y="9.4" width="21" height="4.7" fill="#74acdf" />
        <circle cx="10.5" cy="7" r="1.9" fill="#f6b40e" />
      </svg>
    );
  }
  if (cc === 'JP') {
    return (
      <svg viewBox="0 0 21 14" className="w-[18px] h-[12px] rounded-[2px] shrink-0 ring-1 ring-black/40">
        <rect width="21" height="14" fill="#fff" />
        <circle cx="10.5" cy="7" r="3.6" fill="#bc002d" />
      </svg>
    );
  }
  return (
    <span className="inline-flex items-center justify-center w-[18px] h-[12px] rounded-[2px] bg-slate-700/80 text-[8px] font-bold text-slate-200 shrink-0">
      {cc.slice(0, 2)}
    </span>
  );
};
