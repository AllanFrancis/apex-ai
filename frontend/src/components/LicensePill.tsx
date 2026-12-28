import React from 'react';

const PALETTE: Record<string, string> = {
  P: 'bg-[#1b1c20] border-[#9ca3af]/60 text-white',
  A: 'bg-[#0a3c8c]/85 border-[#2d84ff]/80 text-[#93c8ff]',
  B: 'bg-[#175c1f]/85 border-[#38c242]/80 text-[#9ff5a1]',
  C: 'bg-[#665008]/85 border-[#e0b516]/80 text-[#ffe36e]',
  D: 'bg-[#7d340a]/85 border-[#eb6d1e]/80 text-[#ffb885]',
  R: 'bg-[#6e1111]/85 border-[#e03131]/80 text-[#ff9e9e]',
};

export const LicensePill: React.FC<{
  letter: string;
  licStr: string;
  irK: string;
  irDelta: number | null;
}> = ({ letter, licStr, irK, irDelta }) => {
  const cls = PALETTE[(letter || 'R').toUpperCase()] ?? PALETTE.R;
  const deltaStr = irDelta !== null ? ` ${irDelta >= 0 ? '+' : ''}${irDelta}` : '';
  return (
    <span
      className={`inline-flex items-center justify-center px-1.5 py-[2px] rounded text-[10px] font-medium border tabular whitespace-nowrap ${cls}`}
    >
      {licStr} · {irK}
      {deltaStr && (
        <span className={irDelta! >= 0 ? 'text-emerald-300 ml-1' : 'text-rose-300 ml-1'}>
          {deltaStr}
        </span>
      )}
    </span>
  );
};
