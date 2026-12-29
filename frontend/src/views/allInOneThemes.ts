import type { AllInOnePalette, AllInOnePresetId, AllInOneThemeConfig } from '../types/telemetry';

export interface AllInOnePreset {
  id: Exclude<AllInOnePresetId, 'custom'>;
  name: string;
  description: string;
  palette: AllInOnePalette;
}

export const ALL_IN_ONE_PRESETS: AllInOnePreset[] = [
  {
    id: 'oled_hc',
    name: 'OLED Preto Puro',
    description: 'Máximo contraste preto absoluto e texto branco para telas superiores.',
    palette: {
      bg: '#000000',
      surface: '#09090b',
      surface_alt: '#111115',
      border: '#27272a',
      text: '#ffffff',
      muted: '#a1a1aa',
      accent: '#facc15',
      good: '#22c55e',
      warn: '#f59e0b',
      bad: '#ef4444',
      purple: '#c084fc',
      player_bg: '#2b2408',
    },
  },
  {
    id: 'f1_telemetry',
    name: 'Telemetria F1 / Pit Wall',
    description: 'Visual técnico azulado inspirado em consoles de engenharia.',
    palette: {
      bg: '#060911',
      surface: '#0d1320',
      surface_alt: '#131c2e',
      border: '#1e293b',
      text: '#f1f5f9',
      muted: '#94a3b8',
      accent: '#38bdf8',
      good: '#22c55e',
      warn: '#f59e0b',
      bad: '#fb7185',
      purple: '#c084fc',
      player_bg: '#0d253a',
    },
  },
  {
    id: 'gt3_amber',
    name: 'GT3 Carbono & Âmbar',
    description: 'Quente e legível de relance em cockpits escuros.',
    palette: {
      bg: '#0a0907',
      surface: '#14120e',
      surface_alt: '#1c1913',
      border: '#2d271e',
      text: '#faf6ee',
      muted: '#a89f91',
      accent: '#f59e0b',
      good: '#4ade80',
      warn: '#fbbf24',
      bad: '#f87171',
      purple: '#d8b4fe',
      player_bg: '#2c1f09',
    },
  },
  {
    id: 'night_red',
    name: 'Endurance Noturno',
    description: 'Baixa fadiga visual em stints longos no escuro.',
    palette: {
      bg: '#050203',
      surface: '#110709',
      surface_alt: '#190b0f',
      border: '#31141a',
      text: '#f8e5e7',
      muted: '#b58c92',
      accent: '#ef4444',
      good: '#34d399',
      warn: '#f59e0b',
      bad: '#fb7185',
      purple: '#c084fc',
      player_bg: '#320f16',
    },
  },
  {
    id: 'paddock_green',
    name: 'Esmeralda Paddock 47',
    description: 'Identidade verde-carbono da comunidade Paddock 47.',
    palette: {
      bg: '#040b08',
      surface: '#0a1611',
      surface_alt: '#10211a',
      border: '#163327',
      text: '#ecfdf5',
      muted: '#86b4a1',
      accent: '#10b981',
      good: '#34d399',
      warn: '#f59e0b',
      bad: '#fb7185',
      purple: '#c084fc',
      player_bg: '#0d2b1f',
    },
  },
  {
    id: 'daylight_hc',
    name: 'Claro Alto Contraste',
    description: 'Fundo claro e tipografia escura para ambientes muito iluminados.',
    palette: {
      bg: '#f1f5f9',
      surface: '#ffffff',
      surface_alt: '#e2e8f0',
      border: '#cbd5e1',
      text: '#020617',
      muted: '#475569',
      accent: '#0284c7',
      good: '#059669',
      warn: '#b45309',
      bad: '#dc2626',
      purple: '#7e22ce',
      player_bg: '#dbeafe',
    },
  },
];

export const ALL_IN_ONE_STORAGE_KEY = 'apex_allinone_theme_v1';

const HEX_RE = /^#[0-9a-fA-F]{6}$/;

export function isValidHex(value: string | undefined): value is string {
  return typeof value === 'string' && HEX_RE.test(value.trim());
}

export function getPresetById(id?: AllInOnePresetId): AllInOnePreset {
  return ALL_IN_ONE_PRESETS.find((p) => p.id === id) ?? ALL_IN_ONE_PRESETS[0];
}

export function computeLuminance(hex: string): number {
  const clean = isValidHex(hex) ? hex.trim().slice(1) : '000000';
  const r = parseInt(clean.slice(0, 2), 16) / 255;
  const g = parseInt(clean.slice(2, 4), 16) / 255;
  const b = parseInt(clean.slice(4, 6), 16) / 255;
  const lin = (c: number) => (c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4));
  return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
}

export function contrastTextFor(hex: string): string {
  return computeLuminance(hex) > 0.45 ? '#020617' : '#ffffff';
}

export function resolveAllInOnePalette(cfg?: AllInOneThemeConfig): {
  presetId: AllInOnePresetId;
  palette: AllInOnePalette;
  isLight: boolean;
  fontScale: number;
  density: 'normal' | 'compact';
} {
  const preset = getPresetById(cfg?.preset);
  const overrides = cfg?.colors ?? {};
  const merged: AllInOnePalette = { ...preset.palette };
  (Object.keys(preset.palette) as Array<keyof AllInOnePalette>).forEach((k) => {
    const val = overrides[k];
    if (isValidHex(val)) {
      merged[k] = val.trim().toLowerCase();
    }
  });
  const rawScale = Number(cfg?.font_scale ?? 100);
  const fontScale = Number.isFinite(rawScale)
    ? Math.max(85, Math.min(135, Math.round(rawScale)))
    : 100;
  const density = cfg?.density === 'compact' ? 'compact' : 'normal';
  const presetId: AllInOnePresetId = cfg?.preset === 'custom' ? 'custom' : preset.id;
  return {
    presetId,
    palette: merged,
    isLight: computeLuminance(merged.bg) > 0.45,
    fontScale,
    density,
  };
}

export function loadStoredAllInOneConfig(): AllInOneThemeConfig | null {
  try {
    const raw = window.localStorage.getItem(ALL_IN_ONE_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === 'object' ? (parsed as AllInOneThemeConfig) : null;
  } catch {
    return null;
  }
}

export function saveStoredAllInOneConfig(cfg: AllInOneThemeConfig): void {
  try {
    window.localStorage.setItem(ALL_IN_ONE_STORAGE_KEY, JSON.stringify(cfg));
  } catch {
    // Storage indisponivel
  }
}

export const ALL_IN_ONE_COLOR_FIELDS: Array<{ key: keyof AllInOnePalette; label: string }> = [
  { key: 'bg', label: 'Fundo principal' },
  { key: 'surface', label: 'Painéis' },
  { key: 'surface_alt', label: 'Painéis secundários' },
  { key: 'border', label: 'Bordas' },
  { key: 'text', label: 'Texto principal' },
  { key: 'muted', label: 'Texto secundário' },
  { key: 'accent', label: 'Destaque / Piloto' },
  { key: 'player_bg', label: 'Linha do piloto' },
  { key: 'good', label: 'Positivo (OK / Rápido)' },
  { key: 'warn', label: 'Alerta' },
  { key: 'bad', label: 'Perigo / Atraso' },
  { key: 'purple', label: 'Melhor volta (Roxo)' },
];
