import React from 'react';
import type { ThemeMode } from '../types/telemetry';

const DARK_PALETTE: Record<string, string> = {
  P: 'bg-[#1b1c20] border-[#9ca3af]/60 text-white',
  A: 'bg-[#0a3c8c]/85 border-[#2d84ff]/80 text-[#93c8ff]',
  B: 'bg-[#175c1f]/85 border-[#38c242]/80 text-[#9ff5a1]',
  C: 'bg-[#665008]/85 border-[#e0b516]/80 text-[#ffe36e]',
  D: 'bg-[#7d340a]/85 border-[#eb6d1e]/80 text-[#ffb885]',
  R: 'bg-[#6e1111]/85 border-[#e03131]/80 text-[#ff9e9e]',
};

const LIGHT_PALETTE: Record<string, string> = {
  P: 'bg-[#1f2937] border-[#374151] text-white',
  A: 'bg-[#dbeafe] border-[#3b82f6] text-[#1e40af]',
  B: 'bg-[#dcfce7] border-[#22c55e] text-[#166534]',
  C: 'bg-[#fef9c3] border-[#eab308] text-[#854d0e]',
  D: 'bg-[#ffedd5] border-[#f97316] text-[#9a3412]',
  R: 'bg-[#fee2e2] border-[#ef4444] text-[#991b1b]',
};

export const LicensePill: React.FC<{
  letter: string;
  licStr: string;
  irK: string;
  irDelta: number | null;
  theme?: ThemeMode;
}> = ({ letter, licStr, irK, irDelta, theme = 'dark' }) => {
  const palette = theme === 'light' ? LIGHT_PALETTE : DARK_PALETTE;
  const cls = palette[(letter || 'R').toUpperCase()] ?? palette.R;
  const deltaStr = irDelta !== null ? ` ${irDelta >= 0 ? '+' : ''}${irDelta}` : '';
  const deltaColor =
    theme === 'light'
      ? irDelta !== null && irDelta >= 0
        ? 'text-emerald-700 font-semibold'
        : 'text-rose-700 font-semibold'
      : irDelta !== null && irDelta >= 0
      ? 'text-emerald-300'
      : 'text-rose-300';

  return (
    <span
      className={`inline-flex items-center justify-center px-1.5 py-[2px] rounded text-[10px] font-medium border tabular whitespace-nowrap ${cls}`}
    >
      {licStr} · {irK}
      {deltaStr && <span className={`ml-1 ${deltaColor}`}>{deltaStr}</span>}
    </span>
  );
};
