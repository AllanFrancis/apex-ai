import React from 'react';
import type { CarCategory, ThemeMode } from '../types/telemetry';

const CATEGORY_LABEL: Record<CarCategory, string> = {
  formula: 'FÓRMULA',
  gt: 'GT',
  prototype: 'PROTÓTIPO',
  rally: 'RALLY',
  stock: 'STOCK',
};

export const CarSilhouette: React.FC<{
  category?: CarCategory;
  repairRequiredSec?: number;
  repairOptionalSec?: number;
  meatball?: boolean;
  theme?: ThemeMode;
  size?: 'md' | 'lg' | 'fluid';
}> = ({
  category = 'gt',
  repairRequiredSec = 0,
  repairOptionalSec = 0,
  meatball = false,
  theme = 'dark',
  size = 'md',
}) => {
  const isLight = theme === 'light';
  const bodyFill = isLight ? '#cbd5e1' : '#334155';
  const bodyStroke = isLight ? '#475569' : '#94a3b8';
  const glassFill = isLight ? '#1e293b' : '#0b1220';
  const wheelFill = isLight ? '#334155' : '#1e293b';
  const wheelStroke = isLight ? '#64748b' : '#64748b';

  const statusColor =
    meatball || repairRequiredSec > 0
      ? '#ef4444'
      : repairOptionalSec > 0
      ? '#f59e0b'
      : isLight
      ? '#059669'
      : '#2fd675';

  const cat: CarCategory = CATEGORY_LABEL[category] ? category : 'gt';

  const isFluid = size === 'fluid';
  return (
    <div
      className={
        isFluid
          ? 'w-full h-full min-h-0 flex flex-col items-center justify-center gap-1.5 select-none'
          : 'flex flex-col items-center justify-center gap-1 select-none'
      }
    >
      <svg
        viewBox="0 0 64 116"
        className={
          isFluid
            ? 'w-auto flex-1 min-h-0 max-h-[200px] max-w-full'
            : size === 'lg'
            ? 'w-[78px] h-[132px] shrink-0'
            : 'w-[64px] h-[110px] shrink-0'
        }
        aria-label={`Silhueta ${CATEGORY_LABEL[cat]}`}
      >
        {cat === 'formula' && (
          <g>
            {/* Asa dianteira */}
            <path d="M10 10 L32 6 L54 10 L52 17 L12 17 Z" fill={bodyFill} stroke={statusColor} strokeWidth="2.2" />
            {/* Rodas dianteiras expostas */}
            <rect x="6" y="21" width="12" height="22" rx="3" fill={wheelFill} stroke={wheelStroke} strokeWidth="1.5" />
            <rect x="46" y="21" width="12" height="22" rx="3" fill={wheelFill} stroke={wheelStroke} strokeWidth="1.5" />
            {/* Suspensao */}
            <line x1="18" y1="31" x2="27" y2="33" stroke={bodyStroke} strokeWidth="2" />
            <line x1="46" y1="31" x2="37" y2="33" stroke={bodyStroke} strokeWidth="2" />
            {/* Monocoque */}
            <path d="M32 11 L36 30 L43 44 L44 74 L38 94 L26 94 L20 74 L21 44 L28 30 Z" fill={bodyFill} stroke={bodyStroke} strokeWidth="1.8" />
            {/* Cockpit */}
            <ellipse cx="32" cy="54" rx="5.5" ry="9" fill={glassFill} stroke={bodyStroke} strokeWidth="1.2" />
            {/* Rodas traseiras */}
            <rect x="4" y="68" width="14" height="26" rx="3" fill={wheelFill} stroke={wheelStroke} strokeWidth="1.5" />
            <rect x="46" y="68" width="14" height="26" rx="3" fill={wheelFill} stroke={wheelStroke} strokeWidth="1.5" />
            <line x1="18" y1="81" x2="23" y2="81" stroke={bodyStroke} strokeWidth="2" />
            <line x1="46" y1="81" x2="41" y2="81" stroke={bodyStroke} strokeWidth="2" />
            {/* Asa traseira */}
            <rect x="13" y="99" width="38" height="10" rx="2" fill={bodyFill} stroke={statusColor} strokeWidth="2.2" />
          </g>
        )}

        {cat === 'prototype' && (
          <g>
            {/* Splitter dianteiro */}
            <path d="M16 14 Q32 4 48 14 L52 24 L12 24 Z" fill={bodyFill} stroke={statusColor} strokeWidth="2.2" />
            {/* Carenagem LMP/GTP esculpida */}
            <path d="M12 24 Q10 42 15 58 Q10 74 12 94 L18 100 L46 100 L52 94 Q54 74 49 58 Q54 42 52 24 Z" fill={bodyFill} stroke={bodyStroke} strokeWidth="1.8" />
            {/* Arcos dianteiros */}
            <ellipse cx="16" cy="30" rx="5" ry="11" fill={wheelFill} opacity="0.45" />
            <ellipse cx="48" cy="30" rx="5" ry="11" fill={wheelFill} opacity="0.45" />
            {/* Canopy estreito + barbatana dorsal */}
            <path d="M23 44 Q32 30 41 44 L38 64 L26 64 Z" fill={glassFill} stroke={bodyStroke} strokeWidth="1.2" />
            <rect x="30.5" y="64" width="3" height="28" rx="1.5" fill={bodyStroke} opacity="0.7" />
            {/* Asa traseira larga */}
            <rect x="10" y="98" width="44" height="9" rx="2" fill={bodyFill} stroke={statusColor} strokeWidth="2.2" />
          </g>
        )}

        {cat === 'rally' && (
          <g>
            {/* Para-choque dianteiro reforçado + barra de faróis */}
            <path d="M15 16 Q32 10 49 16 L51 24 L13 24 Z" fill={bodyFill} stroke={statusColor} strokeWidth="2.2" />
            <rect x="20" y="13" width="24" height="3" rx="1.5" fill="#fbbf24" opacity="0.9" />
            {/* Carroceria hatch larga (caixas de roda pronunciadas) */}
            <path d="M13 24 L10 34 L12 44 L14 70 L10 80 L13 94 L51 94 L54 80 L50 70 L52 44 L54 34 L51 24 Z" fill={bodyFill} stroke={bodyStroke} strokeWidth="1.8" />
            {/* Para-brisa e teto com tomada de ar */}
            <path d="M18 39 L46 39 L43 51 L21 51 Z" fill={glassFill} stroke={bodyStroke} strokeWidth="1.1" />
            <rect x="20" y="51" width="24" height="24" rx="3" fill={isLight ? '#94a3b8' : '#475569'} stroke={bodyStroke} strokeWidth="1.1" />
            <rect x="29" y="54" width="6" height="5" rx="1" fill={glassFill} />
            <path d="M21 75 L43 75 L45 84 L19 84 Z" fill={glassFill} stroke={bodyStroke} strokeWidth="1.1" />
            {/* Aerofólio traseiro compacto */}
            <rect x="13" y="92" width="38" height="8" rx="2" fill={bodyFill} stroke={statusColor} strokeWidth="2.2" />
          </g>
        )}

        {cat === 'stock' && (
          <g>
            {/* Frente longa chapada NASCAR/Stock */}
            <path d="M14 14 Q32 8 50 14 L52 26 L12 26 Z" fill={bodyFill} stroke={statusColor} strokeWidth="2.2" />
            {/* Carroceria reta robusta */}
            <rect x="12" y="22" width="40" height="76" rx="7" fill={bodyFill} stroke={bodyStroke} strokeWidth="1.8" />
            {/* Capô */}
            <path d="M19 26 L45 26 L43 44 L21 44 Z" fill={isLight ? '#94a3b8' : '#475569'} opacity="0.45" />
            {/* Para-brisa e vidro traseiro */}
            <path d="M17 45 L47 45 L44 55 L20 55 Z" fill={glassFill} stroke={bodyStroke} strokeWidth="1.1" />
            <rect x="19" y="55" width="26" height="19" rx="2" fill={isLight ? '#94a3b8' : '#475569'} opacity="0.7" />
            <path d="M20 74 L44 74 L46 84 L18 84 Z" fill={glassFill} stroke={bodyStroke} strokeWidth="1.1" />
            {/* Spoiler traseiro */}
            <rect x="14" y="94" width="36" height="5" rx="1.5" fill={statusColor} />
          </g>
        )}

        {cat === 'gt' && (
          <g>
            {/* Splitter GT3/GT4 */}
            <path d="M15 16 Q32 6 49 16 L51 26 L13 26 Z" fill={bodyFill} stroke={statusColor} strokeWidth="2.2" />
            {/* Carroceria esportiva esculpida */}
            <path d="M13 26 Q10 48 13 62 Q10 78 14 96 L50 96 Q54 78 51 62 Q54 48 51 26 Z" fill={bodyFill} stroke={bodyStroke} strokeWidth="1.8" />
            {/* Duto de capô */}
            <path d="M25 26 L39 26 L37 37 L27 37 Z" fill={glassFill} opacity="0.55" />
            {/* Para-brisa envolvente */}
            <path d="M18 42 Q32 36 46 42 L43 54 L21 54 Z" fill={glassFill} stroke={bodyStroke} strokeWidth="1.1" />
            {/* Teto */}
            <rect x="20" y="54" width="24" height="18" rx="4" fill={isLight ? '#94a3b8' : '#475569'} stroke={bodyStroke} strokeWidth="1" />
            {/* Vidro traseiro */}
            <path d="M21 72 L43 72 L45 83 L19 83 Z" fill={glassFill} stroke={bodyStroke} strokeWidth="1.1" />
            {/* Asa traseira GT */}
            <rect x="9" y="96" width="46" height="8" rx="2" fill={bodyFill} stroke={statusColor} strokeWidth="2.2" />
          </g>
        )}
      </svg>
      <span
        className="px-2 py-0.5 rounded text-[10px] font-bold tracking-wider leading-none border shrink-0"
        style={{
          color: statusColor,
          borderColor: statusColor,
          background: isLight ? 'rgba(255,255,255,0.85)' : 'rgba(9,12,16,0.78)',
        }}
      >
        {CATEGORY_LABEL[cat]}
      </span>
    </div>
  );
};
