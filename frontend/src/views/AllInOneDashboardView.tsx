import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  ArrowLeft,
  Clock,
  ExternalLink,
  Flag,
  Fuel,
  Gauge,
  Maximize2,
  Minimize2,
  Navigation,
  Palette,
  RotateCcw,
  Sliders,
  Thermometer,
  Timer,
  Wind,
  Wrench,
  X,
} from 'lucide-react';
import type { FastSubscriber } from '../hooks/useApexBridge';
import type {
  AllInOnePalette,
  AllInOnePresetId,
  AllInOneThemeConfig,
  ApexState,
  FastTelemetry,
  RivalRow,
  TireCorner,
} from '../types/telemetry';
import { TrackMapCanvas } from '../components/TrackMapCanvas';
import {
  ALL_IN_ONE_COLOR_FIELDS,
  ALL_IN_ONE_PRESETS,
  contrastTextFor,
  getPresetById,
  isValidHex,
  loadStoredAllInOneConfig,
  resolveAllInOnePalette,
  saveStoredAllInOneConfig,
} from './allInOneThemes';
import { hexDraftToColor } from '../config/uiGuards';
import { VoiceStatusStrip } from '../components/VoiceStatus';

import { NoData } from '../components/NoData';
import { EnergyChip } from '../components/EnergyChip';
import {
  DEMO_MODE_LABEL,
  NO_DATA,
  TIRE_CORNERS,
  TRACK_AIR_LABEL,
  compoundLabel,
  deltaMissingReason,
  fmtBrakeBias,
  fmtDelta,
  fmtFuelPerLap,
  fmtGap,
  fmtGapSeconds,
  fmtGapToLeader,
  fmtLapClock,
  fmtLapCount,
  fmtLapTime,
  fmtLaps,
  fmtLapsSigned,
  fmtLiters,
  fmtLitersSigned,
  fmtPercent,
  fmtTemp,
  fmtTrackAir,
  fmtWind,
  fuelMissingReason,
  hasCap,
  lapMissingReason,
  rangeView,
  tireView,
  tireWearView,
  gameName,
} from '../config/format';
import type { TireCornerKey } from '../config/format';

function fmtDurationMMSS(sec: number | null | undefined): string {
  if (sec === null || sec === undefined || !Number.isFinite(sec) || sec < 0) return '--:--';
  const tot = Math.floor(sec);
  const hh = Math.floor(tot / 3600);
  const mm = Math.floor((tot % 3600) / 60);
  const ss = tot % 60;
  if (hh > 0) return `${hh}:${String(mm).padStart(2, '0')}:${String(ss).padStart(2, '0')}`;
  return `${String(mm).padStart(2, '0')}:${String(ss).padStart(2, '0')}`;
}

function fmtClockNow(): string {
  const d = new Date();
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
}

function windCardinal(deg: number | null | undefined): string {
  if (deg === null || deg === undefined || !Number.isFinite(deg)) return '--';
  const dirs = ['N', 'NE', 'L', 'SE', 'S', 'SO', 'O', 'NO'];
  const idx = Math.round((((deg % 360) + 360) % 360) / 45) % 8;
  return dirs[idx];
}

const TireMiniBox: React.FC<{
  cornerKey: TireCornerKey;
  corner: TireCorner | undefined;
  carCompound: string;
}> = ({ cornerKey, corner, carCompound }) => {
  // interface/energia-e-pneus-ao-vivo
  const { isWet, main, unit, temp, tempTitle } = tireView(corner, carCompound);
  // telemetria/desgaste-num-campo-so: leitura do box ou estimativa, já decidida no Python
  const wearView = tireWearView(corner);
  const wear = wearView.pct;
  const wearTitle = wearView.title;
  const wearColor =
    wear === null
      ? 'var(--aio-muted)'
      : wear >= 65
      ? 'var(--aio-good)'
      : wear >= 35
      ? 'var(--aio-warn)'
      : 'var(--aio-bad)';

  return (
    <div
      className="rounded-lg border px-2 py-1 flex flex-col justify-between min-w-0 relative overflow-hidden"
      style={{
        background: 'var(--aio-surface-alt)',
        borderColor: 'var(--aio-border)',
        boxShadow: `inset 3px 0 0 ${wearColor}`,
      }}
    >
      <div className="flex items-center justify-between gap-1 pl-0.5">
        <span
          className="text-min font-extrabold tracking-wider"
          style={{ color: 'var(--aio-muted)' }}
          title={TIRE_CORNERS[cornerKey].full}
        >
          {TIRE_CORNERS[cornerKey].short}
        </span>
        <span
          className="text-min font-extrabold tabular"
          style={{ color: wearColor }}
          title={wearTitle}
        >
          {wearView.text}
        </span>
      </div>
      <div className="text-[1.02rem] font-black tabular leading-tight pl-0.5" style={{ color: 'var(--aio-text)' }}>
        {main}
        {unit && (
          <span className="text-min font-semibold ml-0.5" style={{ color: 'var(--aio-muted)' }}>
            {unit}
          </span>
        )}
      </div>
      <div className="flex items-center justify-between text-min font-semibold tabular pl-0.5">
        <span style={{ color: 'var(--aio-muted)' }} title={corner?.live ? tempTitle : undefined}>
          {temp}
        </span>
        <span
          className="w-1.5 h-1.5 rounded-full shrink-0"
          style={{ background: isWet ? '#38bdf8' : 'var(--aio-good)' }}
          title={isWet ? 'Chuva' : 'Seco'}
        />
      </div>
    </div>
  );
};

/** Campo hexadecimal com rascunho: o texto incompleto fica no campo e a cor só é aplicada quando válida. */
const HexColorInput: React.FC<{
  value: string;
  label: string;
  onApply: (hex: string) => void;
}> = ({ value, label, onApply }) => {
  const [draft, setDraft] = useState<string | null>(null);
  return (
    <input
      type="text"
      value={draft ?? value.toUpperCase()}
      onChange={(e) => {
        setDraft(e.target.value);
        const color = hexDraftToColor(e.target.value);
        if (color) onApply(color);
      }}
      onBlur={() => setDraft(null)}
      maxLength={7}
      aria-label={`Hex de ${label}`}
      className="w-[70px] h-6 px-1.5 rounded border text-min font-mono tabular uppercase"
      style={{
        background: 'var(--aio-surface)',
        borderColor: 'var(--aio-border)',
        color: 'var(--aio-text)',
      }}
    />
  );
};

export const AllInOneDashboardView: React.FC<{
  state: ApexState | null;
  isStandalone?: boolean;
  subscribeFast: (cb: FastSubscriber) => () => void;
  onPatchSettings: (patch: Record<string, unknown>) => Promise<unknown>;
  onExit?: () => void;
}> = ({ state, isStandalone = false, subscribeFast, onPatchSettings, onExit }) => {
  const [tableMode, setTableMode] = useState<'standings' | 'relative'>('standings');
  const [classFilter, setClassFilter] = useState<'multiclass' | 'my_class' | 'all'>('multiclass');
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [pcClock, setPcClock] = useState<string>(fmtClockNow);

  const [themeCfg, setThemeCfg] = useState<AllInOneThemeConfig>(() => {
    return (
      loadStoredAllInOneConfig() ??
      state?.ui?.all_in_one ?? {
        preset: 'oled_hc',
        font_scale: 100,
        density: 'normal',
        colors: {},
      }
    );
  });
  const [syncedFromServer, setSyncedFromServer] = useState(false);
  const saveTimerRef = useRef<number | null>(null);
  const rootRef = useRef<HTMLDivElement | null>(null);

  const [liveClock, setLiveClock] = useState<{
    currentLapSec: number;
    deltaBest: number | null;
    deltaOpt: number | null;
  }>({
    currentLapSec: state?.timing.current_lap_sec ?? 0,
    deltaBest: state?.timing.delta_best_sec ?? null,
    deltaOpt: state?.timing.delta_opt_sec ?? null,
  });
  const lastLiveUiUpdateRef = useRef(0);

  useEffect(() => {
    const id = window.setInterval(() => setPcClock(fmtClockNow()), 1000);
    return () => window.clearInterval(id);
  }, []);

  useEffect(() => {
    const onFs = () => setIsFullscreen(Boolean(document.fullscreenElement));
    document.addEventListener('fullscreenchange', onFs);
    return () => document.removeEventListener('fullscreenchange', onFs);
  }, []);

  useEffect(() => {
    if (!state?.ui?.all_in_one || syncedFromServer) return;
    setThemeCfg(state.ui.all_in_one);
    saveStoredAllInOneConfig(state.ui.all_in_one);
    setSyncedFromServer(true);
  }, [state?.ui?.all_in_one, syncedFromServer]);

  useEffect(() => {
    const unsub = subscribeFast((f: FastTelemetry) => {
      const now = performance.now();
      if (now - lastLiveUiUpdateRef.current < 90) return;
      lastLiveUiUpdateRef.current = now;
      setLiveClock({
        currentLapSec: f.current_lap_time_sec ?? 0,
        deltaBest: f.delta_best_sec,
        deltaOpt: f.delta_opt_sec,
      });
    });
    return unsub;
  }, [subscribeFast]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && drawerOpen) {
        e.stopPropagation();
        setDrawerOpen(false);
      }
    };
    window.addEventListener('keydown', onKey, true);
    return () => window.removeEventListener('keydown', onKey, true);
  }, [drawerOpen]);

  const persistThemeCfg = useCallback(
    (next: AllInOneThemeConfig) => {
      setThemeCfg(next);
      saveStoredAllInOneConfig(next);
      if (saveTimerRef.current !== null) {
        window.clearTimeout(saveTimerRef.current);
      }
      saveTimerRef.current = window.setTimeout(() => {
        onPatchSettings({ ui: { all_in_one: next }, _silent: true }).catch(() => {});
      }, 250);
    },
    [onPatchSettings]
  );

  const resolved = useMemo(() => resolveAllInOnePalette(themeCfg), [themeCfg]);
  const { palette, isLight, fontScale, density } = resolved;

  const handleSelectPreset = (presetId: Exclude<AllInOnePresetId, 'custom'>) => {
    persistThemeCfg({
      preset: presetId,
      font_scale: themeCfg.font_scale ?? 100,
      density: themeCfg.density ?? 'normal',
      colors: {},
    });
  };

  const handleColorChange = (key: keyof AllInOnePalette, value: string) => {
    const clean = value.trim().toLowerCase();
    const nextColors = { ...(themeCfg.colors ?? {}) };
    if (isValidHex(clean)) {
      nextColors[key] = clean;
    } else {
      return;
    }
    persistThemeCfg({
      preset: themeCfg.preset && themeCfg.preset !== 'custom' ? themeCfg.preset : 'oled_hc',
      font_scale: themeCfg.font_scale ?? 100,
      density: themeCfg.density ?? 'normal',
      colors: nextColors,
    });
  };

  const handleResetPreset = () => {
    const targetPreset = themeCfg.preset && themeCfg.preset !== 'custom' ? themeCfg.preset : 'oled_hc';
    persistThemeCfg({
      preset: targetPreset,
      font_scale: 100,
      density: 'normal',
      colors: {},
    });
  };

  const handleOpenPopoutWindow = async () => {
    try {
      const res = await fetch('/api/allinone/open-window', { method: 'POST' });
      const data = await res.json().catch(() => null);
      if (res.ok && data?.ok && data?.mode === 'native') return;
    } catch {
      // Fallback navegador
    }
    window.open('/allinone', 'ApexAI_AllInOne', 'width=1380,height=780,menubar=no,toolbar=no,location=no');
  };

  const handleToggleFullscreen = async () => {
    try {
      if (document.fullscreenElement) {
        await document.exitFullscreen();
      } else if (rootRef.current) {
        await rootRef.current.requestFullscreen();
      }
    } catch {
      // Fullscreen indisponivel
    }
  };

  const sess = state?.session;
  const connected = Boolean(sess?.connected);
  const fuel = state?.fuel;
  const timing = state?.timing;
  const tires = state?.tires;
  const pit = state?.pit;
  const diag = state?.diagnostics;
  const weather = state?.weather;
  const rawStandings: RivalRow[] = state?.standings ?? [];
  const rawRelative: RivalRow[] = state?.relative ?? [];
  const rows: RivalRow[] = tableMode === 'standings' ? rawStandings : rawRelative;
  const isCompact = density === 'compact';

  // Escala de fonte usa --font-scale no :root para que todos os tamanhos `rem` respondam imediatamente
  useEffect(() => {
    const html = document.documentElement;
    const prev = html.style.getPropertyValue('--font-scale');
    html.style.setProperty('--font-scale', String(fontScale / 100));
    return () => {
      if (prev) html.style.setProperty('--font-scale', prev);
      else html.style.removeProperty('--font-scale');
    };
  }, [fontScale]);

  const { isMulticlass, groupedStandings, playerClassKey } = useMemo(() => {
    const groups = new Map<string, RivalRow[]>();
    for (const r of rawStandings) {
      const key = String(r.class_id || r.class_name || 'default');
      const list = groups.get(key);
      if (list) list.push(r);
      else groups.set(key, [r]);
    }
    const player = rawStandings.find((r) => r.is_player);
    const pKey = player ? String(player.class_id || player.class_name || 'default') : null;
    const mc = groups.size > 1;
    const orderedKeys = Array.from(groups.keys()).sort(
      (a, b) =>
        Math.min(...(groups.get(a) ?? []).map((x) => x.pos || 999)) -
        Math.min(...(groups.get(b) ?? []).map((x) => x.pos || 999))
    );
    const grouped = orderedKeys.map((key) => {
      const allInCls = groups.get(key) ?? [];
      const isPlayerCls = key === pKey;
      const shown =
        !mc || classFilter === 'all' || isPlayerCls ? allInCls : allInCls.slice(0, 3);
      return {
        key,
        name: allInCls[0]?.class_name || 'Classe',
        color: allInCls[0]?.class_color || '#38bdf8',
        totalCount: allInCls.length,
        isPlayerCls,
        rows: shown,
      };
    });
    return {
      isMulticlass: mc,
      groupedStandings: classFilter === 'my_class' && pKey ? grouped.filter((g) => g.isPlayerCls) : grouped,
      playerClassKey: pKey,
    };
  }, [rawStandings, classFilter]);

  const bestLapSec = timing?.best_lap_sec ?? null;
  const liveDelta = liveClock.deltaBest ?? timing?.delta_best_sec ?? null;
  const livePredictedSec =
    bestLapSec && bestLapSec > 10 && liveDelta !== null && bestLapSec + liveDelta > 10
      ? bestLapSec + liveDelta
      : timing?.predicted_lap_sec ?? null;
  const currentLapDisplay = liveClock.currentLapSec > 0 ? liveClock.currentLapSec : timing?.current_lap_sec ?? 0;

  // Adjacent cars physically on track (from relative, fallback standings)
  const { carAhead, carBehind } = useMemo(() => {
    const rel = state?.relative ?? [];
    const relIdx = rel.findIndex((r) => r.is_player);
    if (relIdx >= 0) {
      const ahead = relIdx > 0 ? rel[relIdx - 1] : null;
      const behind = relIdx < rel.length - 1 ? rel[relIdx + 1] : null;
      return { carAhead: ahead, carBehind: behind };
    }
    const std = state?.standings ?? [];
    const stdIdx = std.findIndex((r) => r.is_player);
    if (stdIdx >= 0) {
      return {
        carAhead: stdIdx > 0 ? std[stdIdx - 1] : null,
        carBehind: stdIdx < std.length - 1 ? std[stdIdx + 1] : null,
      };
    }
    return { carAhead: null, carBehind: null };
  }, [state?.relative, state?.standings]);

  const fuelMax = Math.max(10, fuel?.max_capacity_l ?? 100);
  const fuelPct = fuel ? Math.max(0, Math.min(100, (fuel.level_l / fuelMax) * 100)) : 0;
  // A conta de abastecer só olha o tanque: com a energia acabando antes do fim, "OK" enganaria
  const energyShort = fuel?.range_limit === 'energy' && (fuel?.margin_laps ?? 0) < 0;
  const canFinish = !energyShort && fuel?.can_finish_without_pit;
  const fuelToAdd = fuel?.fuel_to_add_l ?? null;
  const refuelStatusText =
    energyShort
      ? 'ENERGIA'
      : canFinish === true
      ? 'OK'
      : fuelToAdd !== null && fuelToAdd > 0.1
      ? fmtLitersSigned(fuelToAdd)
      : NO_DATA;
  // interface/sem-dado-com-motivo
  const range = rangeView(fuel);
  const fuelCtx = {
    connected,
    avg: fuel?.avg_per_lap_l,
    range: range.laps,
    margin: fuel?.margin_laps,
  };
  const refuelStatusColor =
    energyShort
      ? palette.bad
      : canFinish === true
      ? palette.good
      : fuelToAdd !== null && fuelToAdd > 0.1
      ? fuelToAdd > fuelMax * 0.45
        ? palette.bad
        : palette.warn
      : palette.muted;

  const fullTankLaps =
    fuel?.avg_per_lap_l && fuel.avg_per_lap_l > 0 ? fuelMax / fuel.avg_per_lap_l : null;
  const deltaBarPct = liveDelta === null ? 50 : Math.max(4, Math.min(96, 50 + (liveDelta / 2.0) * 46));
  const deltaColor =
    liveDelta === null
      ? palette.muted
      : liveDelta <= 0
      ? palette.good
      : liveDelta <= 0.4
      ? palette.warn
      : palette.bad;

  const mapPalette = useMemo(
    () => ({
      trackOuter: isLight ? 'rgba(2,6,23,0.16)' : 'rgba(255,255,255,0.16)',
      trackInner: isLight ? '#64748b' : '#475569',
      startFinish: palette.text,
      player: palette.accent,
      playerStroke: palette.bg,
      pitGhost: '#38bdf8',
      pitGhostText: isLight ? '#0369a1' : '#bae6fd',
      mutedText: palette.muted,
      rivalDefault: isLight ? '#1e293b' : '#f1f5f9',
    }),
    [palette, isLight]
  );

  const rootStyle = useMemo(
    () =>
      ({
        '--aio-bg': palette.bg,
        '--aio-surface': palette.surface,
        '--aio-surface-alt': palette.surface_alt,
        '--aio-border': palette.border,
        '--aio-text': palette.text,
        '--aio-muted': palette.muted,
        '--aio-accent': palette.accent,
        '--aio-good': palette.good,
        '--aio-warn': palette.warn,
        '--aio-bad': palette.bad,
        '--aio-purple': palette.purple,
        '--aio-player-bg': palette.player_bg,
        backgroundColor: palette.bg,
        color: palette.text,
        fontSize: `${fontScale}%`,
        colorScheme: isLight ? 'light' : 'dark',
      }) as React.CSSProperties,
    [palette, fontScale, isLight]
  );

  const accentTextColor = contrastTextFor(palette.accent);
  const sessionBestSec = timing?.session_best_sec ?? null;
  const isWet = tires?.compound === 'W';

  const padCell = isCompact ? 'px-1.5 py-[2px] text-[0.70rem]' : 'px-2 py-1 text-[0.76rem]';
  const cardPad = isCompact ? 'px-2 py-1' : 'px-3 py-2';

  const activePreset = getPresetById(themeCfg.preset);
  const customCount = Object.keys(themeCfg.colors ?? {}).length;

  return (
    <div
      ref={rootRef}
      style={rootStyle}
      className="h-screen w-screen overflow-hidden flex flex-col select-none relative"
    >
      {/* FAIXA 1 — KPI HEADER STRIP */}
      <header
        className={`shrink-0 border-b flex items-center justify-between gap-2 ${isCompact ? 'px-2.5 py-1' : 'px-3 py-1.5'}`}
        style={{ background: 'var(--aio-surface)', borderColor: 'var(--aio-border)' }}
      >
        <div className="flex items-center gap-1.5 xl:gap-2 min-w-0 overflow-hidden">
          <div className="flex items-center gap-1.5 pr-2 border-r shrink-0" style={{ borderColor: 'var(--aio-border)' }}>
            <span
              className="w-2.5 h-2.5 rounded-full shrink-0"
              style={{ background: connected ? 'var(--aio-good)' : 'var(--aio-muted)' }}
            />
            <div className="min-w-0">
              <div className="text-min uppercase tracking-wider font-bold leading-none" style={{ color: 'var(--aio-muted)' }}>
                {connected ? sess?.session_type || 'SESSÃO' : 'OFFLINE'}
              </div>
              <div className="text-[0.75rem] font-bold leading-tight truncate max-w-[150px] xl:max-w-[260px] 2xl:max-w-[360px]" style={{ color: 'var(--aio-text)' }}>
                {connected ? sess?.track_name : `Aguardando ${gameName(state)}`}
              </div>
            </div>
          </div>

          <div className="px-2 py-0.5 shrink-0">
            <div className="text-min uppercase tracking-wider font-bold leading-none" style={{ color: 'var(--aio-muted)' }}>
              Na Pista
            </div>
            <div className="text-[1.15rem] font-black tabular leading-tight">
              <span style={{ color: 'var(--aio-good)' }}>{connected && sess?.position ? `P${sess.position}` : '--'}</span>
              <span className="text-[0.72rem] font-semibold" style={{ color: 'var(--aio-muted)' }}>
                /{sess?.total_cars || '--'}
              </span>
            </div>
          </div>

          <div className="px-2 py-0.5 border-l shrink-0 hidden sm:block" style={{ borderColor: 'var(--aio-border)' }}>
            <div className="text-min uppercase tracking-wider font-bold leading-none" style={{ color: 'var(--aio-muted)' }}>
              Na Classe
            </div>
            <div className="text-[1.15rem] font-black tabular leading-tight">
              <span style={{ color: 'var(--aio-accent)' }}>
                {connected && (sess?.class_position || sess?.position) ? `P${sess.class_position || sess.position}` : '--'}
              </span>
              <span className="text-[0.72rem] font-semibold" style={{ color: 'var(--aio-muted)' }}>
                /{sess?.class_total || sess?.total_cars || '--'}
              </span>
            </div>
          </div>

          <div className="px-2 py-0.5 border-l shrink-0" style={{ borderColor: 'var(--aio-border)' }}>
            <div className="text-min uppercase tracking-wider font-bold leading-none" style={{ color: 'var(--aio-muted)' }}>
              Sessão
            </div>
            <div className="text-[1.12rem] font-black tabular leading-tight" style={{ color: 'var(--aio-text)' }}>
              {connected ? sess?.time_str || '--:--' : '--:--'}
            </div>
          </div>

          <div className="px-2 py-0.5 border-l shrink-0" style={{ borderColor: 'var(--aio-border)' }}>
            <div className="text-min uppercase tracking-wider font-bold leading-none" style={{ color: 'var(--aio-muted)' }}>
              Volta
            </div>
            <div className="text-[1.12rem] font-black tabular leading-tight" style={{ color: 'var(--aio-text)' }}>
              {connected ? sess?.lap ?? 0 : '--'}
              <span className="text-[0.72rem] font-semibold" style={{ color: 'var(--aio-muted)' }}>
                /{sess?.laps_total ?? 0}
              </span>
            </div>
          </div>

          <div className="px-2 py-0.5 border-l shrink-0 hidden md:block" style={{ borderColor: 'var(--aio-border)' }}>
            <div className="text-min uppercase tracking-wider font-bold leading-none" style={{ color: 'var(--aio-muted)' }}>
              Carro
            </div>
            <div className="text-[1.12rem] font-black tabular leading-tight" style={{ color: 'var(--aio-text)' }}>
              #{sess?.car_number || '--'}
            </div>
          </div>

          <div className="px-2 py-0.5 border-l shrink-0 hidden xl:block" style={{ borderColor: 'var(--aio-border)' }}>
            <div className="text-min uppercase tracking-wider font-bold leading-none" style={{ color: 'var(--aio-muted)' }}>
              Melhor Sessão
            </div>
            <div className="text-[1.1rem] font-black tabular leading-tight" style={{ color: 'var(--aio-purple)' }}>
              {timing?.session_best_str || '-:--.---'}
            </div>
          </div>

          <div className="px-2 py-0.5 border-l shrink-0 hidden 2xl:block" style={{ borderColor: 'var(--aio-border)' }}>
            <div className="text-min uppercase tracking-wider font-bold leading-none" style={{ color: 'var(--aio-muted)' }}>
              Melhor Classe
            </div>
            <div className="text-[1.1rem] font-black tabular leading-tight" style={{ color: 'var(--aio-purple)' }}>
              {timing?.class_best_str || '-:--.---'}
            </div>
          </div>

          <div className="px-2 py-0.5 border-l shrink-0" style={{ borderColor: 'var(--aio-border)' }}>
            <div className="text-min uppercase tracking-wider font-bold leading-none flex items-center gap-1" style={{ color: 'var(--aio-muted)' }}>
              <Clock className="w-2.5 h-2.5" />
              Hora PC
            </div>
            <div className="text-[1.12rem] font-black tabular leading-tight" style={{ color: 'var(--aio-text)' }}>
              {pcClock}
            </div>
          </div>
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          <button
            onClick={() => setDrawerOpen((v) => !v)}
            title="Temas & Cores"
            aria-label="Temas & Cores"
            className="w-8 h-8 rounded-lg border flex items-center justify-center transition hover:opacity-90 active:scale-95"
            style={{
              background: drawerOpen ? 'var(--aio-accent)' : 'var(--aio-surface-alt)',
              borderColor: drawerOpen ? 'var(--aio-accent)' : 'var(--aio-border)',
              color: drawerOpen ? accentTextColor : 'var(--aio-text)',
            }}
          >
            <Palette className="w-4 h-4 shrink-0" />
          </button>

          {!isStandalone ? (
            <button
              onClick={handleOpenPopoutWindow}
              title="Abrir o Painel All-in-One em janela separada para o monitor superior"
              aria-label="Abrir em nova janela"
              className="w-8 h-8 rounded-lg border flex items-center justify-center transition hover:opacity-90 active:scale-95"
              style={{
                background: 'var(--aio-surface-alt)',
                borderColor: 'var(--aio-border)',
                color: 'var(--aio-text)',
              }}
            >
              <ExternalLink className="w-4 h-4 shrink-0" />
            </button>
          ) : (
            <button
              onClick={handleToggleFullscreen}
              title={isFullscreen ? 'Sair da tela cheia' : 'Tela cheia (ideal para monitor superior)'}
              aria-label={isFullscreen ? 'Sair da tela cheia' : 'Tela cheia'}
              className="w-8 h-8 rounded-lg border flex items-center justify-center transition hover:opacity-90 active:scale-95"
              style={{
                background: 'var(--aio-surface-alt)',
                borderColor: 'var(--aio-border)',
                color: 'var(--aio-text)',
              }}
            >
              {isFullscreen ? <Minimize2 className="w-4 h-4" /> : <Maximize2 className="w-4 h-4" />}
            </button>
          )}

          {!isStandalone && onExit && (
            <button
              onClick={onExit}
              title="Voltar ao Apex AI"
              aria-label="Voltar ao Apex AI"
              className="w-8 h-8 rounded-lg border flex items-center justify-center transition hover:opacity-90 active:scale-95"
              style={{
                background: 'var(--aio-surface-alt)',
                borderColor: 'var(--aio-border)',
                color: 'var(--aio-text)',
              }}
            >
              <ArrowLeft className="w-4 h-4 shrink-0" />
            </button>
          )}
        </div>
      </header>

      {/* Voz do engenheiro: mesma fase e mesma legenda das outras telas */}
      <div
        className={`shrink-0 border-b ${isCompact ? 'px-2.5 py-0.5' : 'px-3 py-1'}`}
        style={{ background: 'var(--aio-surface)', borderColor: 'var(--aio-border)', color: 'var(--aio-text)' }}
      >
        <VoiceStatusStrip voice={state?.voice} feed={state?.feed} simConnected={connected} game={gameName(state)} />
      </div>

      {/* FAIXA 2 — ÁREA CENTRAL (STANDINGS/RELATIVE + MAPA/CLIMA) */}
      <div className={`flex-1 min-h-0 grid grid-cols-12 gap-2 ${isCompact ? 'p-1.5' : 'p-2'} overflow-hidden`}>
        {/* Esquerda — Tabela */}
        <section
          className="col-span-12 lg:col-span-8 min-h-0 rounded-xl border flex flex-col overflow-hidden"
          style={{ background: 'var(--aio-surface)', borderColor: 'var(--aio-border)' }}
        >
          <div
            className="shrink-0 flex items-center justify-between px-3 py-1.5 border-b gap-2"
            style={{ borderColor: 'var(--aio-border)' }}
          >
            <div className="flex items-center gap-2">
              <div className="inline-flex rounded-lg border overflow-hidden" style={{ borderColor: 'var(--aio-border)' }}>
                {(['standings', 'relative'] as const).map((m) => {
                  const active = tableMode === m;
                  return (
                    <button
                      key={m}
                      onClick={() => setTableMode(m)}
                      className="px-2.5 py-0.5 text-min font-bold uppercase tracking-wider transition"
                      style={{
                        background: active ? 'var(--aio-accent)' : 'var(--aio-surface-alt)',
                        color: active ? accentTextColor : 'var(--aio-muted)',
                      }}
                    >
                      {m === 'standings' ? 'Standings' : 'Relative'}
                    </button>
                  );
                })}
              </div>
              {tableMode === 'standings' && isMulticlass && (
                <div className="inline-flex rounded-lg border overflow-hidden" style={{ borderColor: 'var(--aio-border)' }}>
                  {([
                    ['multiclass', 'Classes'],
                    ['my_class', 'Minha Classe'],
                    ['all', 'Todos'],
                  ] as const).map(([fid, flbl]) => {
                    const active = classFilter === fid;
                    return (
                      <button
                        key={fid}
                        onClick={() => setClassFilter(fid)}
                        className="px-2 py-0.5 text-min font-bold uppercase tracking-wider transition"
                        style={{
                          background: active ? 'var(--aio-player-bg)' : 'var(--aio-surface-alt)',
                          color: active ? 'var(--aio-text)' : 'var(--aio-muted)',
                        }}
                      >
                        {flbl}
                      </button>
                    );
                  })}
                </div>
              )}
              <span className="text-min font-semibold hidden sm:inline" style={{ color: 'var(--aio-muted)' }}>
                {sess?.class_name ? `${sess.class_name} · ` : ''}
                {rows.length} carros
              </span>
            </div>
            <div className="text-min font-bold tabular" style={{ color: 'var(--aio-muted)' }}>
              {hasCap(state, 'rating') && sess?.sof && sess.sof >= 100 ? `Força do grid ${sess.sof_k} · ` : ''}
              {hasCap(state, 'incidents') && sess?.incidents !== undefined
                ? `${sess.incidents}${sess.incident_limit ? `/${sess.incident_limit}` : ''}x`
                : ''}
            </div>
          </div>

          <div className="flex-1 min-h-0 overflow-y-auto overflow-x-auto">
            {rows.length === 0 ? (
              <div className="h-full flex items-center justify-center text-[0.8rem]" style={{ color: 'var(--aio-muted)' }}>
                {connected ? 'Aguardando dados do grid...' : `Conecte ao ${gameName(state)} ou abra o app no ${DEMO_MODE_LABEL} para exibir a corrida.`}
              </div>
            ) : (
              <table className="w-full border-collapse text-[0.76rem] tabular">
                <thead
                  className="sticky top-0 z-10 border-b text-min font-bold uppercase tracking-wider"
                  style={{
                    background: 'var(--aio-surface-alt)',
                    borderColor: 'var(--aio-border)',
                    color: 'var(--aio-muted)',
                  }}
                >
                  <tr>
                    <th className={`${padCell} text-left w-[72px]`}>Pos</th>
                    <th className={`${padCell} text-center w-[46px]`}>#</th>
                    <th className={`${padCell} text-left`}>Piloto</th>
                    <th className={`${padCell} text-right w-[40px] hidden sm:table-cell`} title="Volta em que o carro está">Volta</th>
                    <th className={`${padCell} text-right w-[68px]`} title="Diferença em segundos">Gap</th>
                    <th className={`${padCell} text-right w-[86px] hidden md:table-cell`}>Melhor</th>
                    <th className={`${padCell} text-right w-[86px]`}>Última</th>
                    <th className={`${padCell} text-right w-[68px] hidden xl:table-cell`} title="Pneu e voltas desde a última parada">Stint</th>
                  </tr>
                </thead>
                <tbody>
                  {(tableMode === 'standings' && isMulticlass
                    ? groupedStandings.flatMap((grp) => [
                        { kind: 'hdr' as const, grp },
                        ...grp.rows.map((r) => ({ kind: 'row' as const, r })),
                      ])
                    : rows.map((r) => ({ kind: 'row' as const, r }))
                  ).map((item, idx) => {
                    if (item.kind === 'hdr') {
                      const { grp } = item;
                      return (
                        <tr key={`hdr-${grp.key}`}>
                          <td colSpan={8} className="p-0">
                            <div
                              className="flex items-center justify-between px-2.5 py-0.5 text-min font-extrabold uppercase tracking-wider border-y"
                              style={{
                                background: 'var(--aio-surface-alt)',
                                borderColor: grp.color,
                              }}
                            >
                              <span
                                className="px-2 py-[1px] rounded-sm"
                                style={{ background: grp.color, color: contrastTextFor(grp.color) }}
                              >
                                {grp.name}
                              </span>
                              <span style={{ color: 'var(--aio-muted)' }}>
                                {grp.totalCount} carros
                                {playerClassKey === grp.key ? ' · SUA CLASSE' : ''}
                              </span>
                            </div>
                          </td>
                        </tr>
                      );
                    }
                    const r = item.r;
                    const clsColor = r.class_color || palette.accent;
                    const dispPos = isMulticlass ? r.class_pos || r.pos : r.pos;
                    const isBestSession =
                      sessionBestSec !== null &&
                      r.best_sec !== null &&
                      r.best_sec !== undefined &&
                      Math.abs(r.best_sec - sessionBestSec) < 0.002;
                    const gapTxt =
                      tableMode === 'relative'
                        ? fmtGap(r.gap_player, true)
                        : dispPos === 1
                        ? '—'
                        : fmtGapToLeader(r.gap_leader);
                    const relColor =
                      tableMode === 'relative' && !r.is_player
                        ? r.lap_rel > 0
                          ? palette.bad
                          : r.lap_rel < 0
                          ? '#38bdf8'
                          : palette.text
                        : palette.text;
                    const posDelta = r.pos_delta || 0;

                    return (
                      <tr
                        key={`${tableMode}-${r.car_idx ?? idx}-${r.pos}-${r.num}`}
                        className="border-b transition-colors"
                        style={{
                          borderColor: 'var(--aio-border)',
                          background: r.is_player ? 'var(--aio-player-bg)' : 'transparent',
                          boxShadow: `inset 4px 0 0 ${r.is_player ? palette.accent : clsColor}`,
                          color: r.in_pit ? 'var(--aio-muted)' : relColor,
                        }}
                      >
                        <td className={`${padCell} whitespace-nowrap font-bold pl-2.5`}>
                          <span className="inline-flex items-center gap-1.5">
                            <span
                              className="inline-block min-w-[24px] text-center rounded px-1 py-[1px] text-[0.7rem] font-black"
                              style={{
                                background: r.is_player ? palette.accent : palette.surface_alt,
                                color: r.is_player ? accentTextColor : palette.text,
                                border: `1px solid ${r.is_player ? palette.accent : palette.border}`,
                              }}
                            >
                              {dispPos}
                            </span>
                            {posDelta !== 0 && (
                              <span
                                className="text-min font-bold"
                                style={{ color: posDelta > 0 ? palette.good : palette.bad }}
                              >
                                {posDelta > 0 ? `+${posDelta}` : posDelta}
                              </span>
                            )}
                          </span>
                        </td>
                        <td className={`${padCell} text-center`}>
                          <span
                            className="inline-block min-w-[30px] rounded px-1 py-[1px] text-min font-black"
                            style={{ background: clsColor, color: contrastTextFor(clsColor) }}
                          >
                            #{r.num}
                          </span>
                        </td>
                        <td className={`${padCell} max-w-[220px]`}>
                          <div className="flex items-center gap-1.5 min-w-0">
                            <span className="truncate font-semibold" style={{ color: r.is_player ? 'var(--aio-text)' : relColor }}>
                              {r.name}
                            </span>
                            {r.in_pit && (
                              <span
                                className="px-1 rounded text-min font-bold shrink-0"
                                style={{ background: 'var(--aio-warn)', color: '#09090b' }}
                                title="No box"
                              >
                                BOX
                              </span>
                            )}
                            {r.out_lap && !r.in_pit && (
                              <span
                                className="px-1 rounded text-min font-bold shrink-0"
                                style={{ background: '#2563eb', color: '#ffffff' }}
                                title="Volta de saída do box"
                              >
                                SAÍDA
                              </span>
                            )}
                            {hasCap(state, 'towing') && r.towing && (
                              <span
                                className="px-1 rounded text-min font-bold shrink-0"
                                style={{ background: 'var(--aio-bad)', color: '#ffffff' }}
                                title="Sendo rebocado para o box"
                              >
                                GUINCHO
                              </span>
                            )}
                            {hasCap(state, 'repair_flag') && r.meatball && (
                              <span
                                className="px-1 rounded text-min font-bold shrink-0"
                                style={{ background: 'var(--aio-bad)', color: '#ffffff' }}
                              >
                                REP
                              </span>
                            )}
                          </div>
                        </td>
                        <td className={`${padCell} text-right hidden sm:table-cell`} style={{ color: 'var(--aio-muted)' }}>
                          {r.lap}
                        </td>
                        <td
                          className={`${padCell} text-right font-bold`}
                          style={{
                            color:
                              tableMode === 'relative' && r.gap_player !== null && Math.abs(r.gap_player) < 1.0 && !r.is_player
                                ? palette.warn
                                : undefined,
                          }}
                        >
                          {gapTxt}
                        </td>
                        <td
                          className={`${padCell} text-right hidden md:table-cell font-semibold`}
                          style={{ color: isBestSession ? 'var(--aio-purple)' : 'var(--aio-muted)' }}
                        >
                          {r.best || '-:--.---'}
                        </td>
                        <td className={`${padCell} text-right font-semibold`}>{r.last}</td>
                        <td className={`${padCell} text-right hidden xl:table-cell whitespace-nowrap`}>
                          <span className="inline-flex items-center gap-1">
                            <span
                              className="min-w-4 h-4 px-0.5 rounded-full text-min font-extrabold inline-flex items-center justify-center"
                              style={{
                                background: r.tire === 'W' ? '#0284c7' : palette.surface_alt,
                                color: r.tire === 'W' ? '#ffffff' : palette.text,
                                border: `1px solid ${r.tire === 'W' ? '#38bdf8' : palette.border}`,
                              }}
                              title={`Pneu: ${compoundLabel(r.tire).full}`}
                            >
                              {compoundLabel(r.tire).short}
                            </span>
                            <span style={{ color: 'var(--aio-muted)' }} title="Voltas no stint">
                              {fmtLapCount(r.stint)}
                            </span>
                          </span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            )}
          </div>
        </section>

        {/* Direita — Mapa + Clima + Vento */}
        <section
          className="col-span-12 lg:col-span-4 min-h-0 rounded-xl border flex flex-col overflow-hidden"
          style={{ background: 'var(--aio-surface)', borderColor: 'var(--aio-border)' }}
        >
          <div
            className="shrink-0 flex items-center justify-between px-3 py-1.5 border-b gap-2"
            style={{ borderColor: 'var(--aio-border)' }}
          >
            <div>
              <div className="text-min font-bold uppercase tracking-wider leading-none" style={{ color: 'var(--aio-muted)' }}>
                Aderência / Grip
              </div>
              <div className="text-[0.8rem] font-bold leading-tight" style={{ color: 'var(--aio-text)' }}>
                {weather?.track_rubber || weather?.wetness || 'Seco'}
              </div>
            </div>

            <div className="flex items-center gap-2">
              <div className="text-right">
                <div className="text-min font-bold uppercase tracking-wider leading-none flex items-center justify-end gap-1" style={{ color: 'var(--aio-muted)' }}>
                  <Wind className="w-2.5 h-2.5" />
                  Vento {windCardinal(weather?.wind_dir_deg)}
                </div>
                <div className="text-[0.8rem] font-bold tabular leading-tight" style={{ color: 'var(--aio-text)' }}>
                  {fmtWind(weather?.wind_vel_kph)}
                </div>
              </div>
              <div
                className="w-7 h-7 rounded-full border flex items-center justify-center shrink-0"
                style={{ background: 'var(--aio-surface-alt)', borderColor: 'var(--aio-border)' }}
                title={`Direção do vento: ${weather?.wind_dir_deg ?? 0}°`}
              >
                <Navigation
                  className="w-3.5 h-3.5 transition-transform"
                  style={{
                    color: 'var(--aio-accent)',
                    transform: `rotate(${Number(weather?.wind_dir_deg ?? 0)}deg)`,
                  }}
                />
              </div>
            </div>
          </div>

          <div className="flex-1 min-h-[120px] p-1.5 relative">
            <TrackMapCanvas
              points={state?.track_map_points ?? null}
              rivals={rawRelative.length ? rawRelative : rawStandings}
              pitExit={pit?.exit_projection ?? null}
              theme={isLight ? 'light' : 'dark'}
              palette={mapPalette}
              showCarNumbers
              subscribeFast={subscribeFast}
              recordingProgress={state?.track_map_progress ?? 0}
            />
          </div>

          <div
            className="shrink-0 grid grid-cols-3 gap-1.5 p-2 border-t text-min"
            style={{ borderColor: 'var(--aio-border)', background: 'var(--aio-surface-alt)' }}
          >
            <div className="flex items-center gap-1.5 min-w-0">
              <Thermometer className="w-3.5 h-3.5 shrink-0" style={{ color: 'var(--aio-warn)' }} />
              <div className="min-w-0">
                <div className="text-min uppercase font-bold leading-none" style={{ color: 'var(--aio-muted)' }}>
                  {TRACK_AIR_LABEL}
                </div>
                <div className="font-bold tabular truncate">
                  {fmtTrackAir(weather?.track_temp_c, weather?.air_temp_c)}
                </div>
              </div>
            </div>

            <div className="flex items-center gap-1.5 min-w-0">
              <Fuel className="w-3.5 h-3.5 shrink-0" style={{ color: 'var(--aio-accent)' }} />
              <div className="min-w-0">
                <div className="text-min uppercase font-bold leading-none" style={{ color: 'var(--aio-muted)' }}>
                  Tanque
                </div>
                <div className="font-bold tabular truncate">{fmtPercent(fuelPct)}</div>
              </div>
            </div>

            <div className="flex items-center gap-1.5 min-w-0">
              <Flag className="w-3.5 h-3.5 shrink-0" style={{ color: weather && weather.precipitation_pct > 10 ? '#38bdf8' : 'var(--aio-good)' }} />
              <div className="min-w-0">
                <div className="text-min uppercase font-bold leading-none" style={{ color: 'var(--aio-muted)' }}>
                  Chuva
                </div>
                <div className="font-bold tabular truncate">
                  {fmtPercent(weather?.precipitation_pct)}
                </div>
              </div>
            </div>

            <div className="col-span-3 pt-1 border-t flex flex-wrap items-center justify-between gap-2 text-min tabular" style={{ borderColor: 'var(--aio-border)', color: 'var(--aio-muted)' }}>
              <span>
                Água <strong style={{ color: 'var(--aio-text)' }}>{fmtTemp(diag?.water_temp_c)}</strong>
              </span>
              <span>
                Óleo <strong style={{ color: 'var(--aio-text)' }}>{fmtTemp(diag?.oil_temp_c)}</strong>
              </span>
              <span title="Balanço de freio: quanto da frenagem vai para as rodas dianteiras">
                Freio <strong style={{ color: 'var(--aio-text)' }}>{fmtBrakeBias(diag?.brake_bias_pct)}</strong>
              </span>
              <span title="Nível do controle de tração e do ABS">
                TC/ABS <strong style={{ color: 'var(--aio-text)' }}>{diag?.tc_level ?? '-'}/{diag?.abs_level ?? '-'}</strong>
              </span>
            </div>
          </div>
        </section>
      </div>

      {/* FAIXA 3 — COMBUSTÍVEL & ESTRATÉGIA HORIZONTAL */}
      <section
        className={`shrink-0 border-y grid grid-cols-3 sm:grid-cols-5 lg:grid-cols-9 gap-1.5 ${isCompact ? 'px-2 py-1' : 'px-2.5 py-1.5'}`}
        style={{ background: 'var(--aio-surface)', borderColor: 'var(--aio-border)' }}
      >
        <div className="px-2 py-0.5 rounded border" style={{ background: 'var(--aio-surface-alt)', borderColor: 'var(--aio-border)' }}>
          <div className="text-min font-bold uppercase tracking-wider leading-none" style={{ color: 'var(--aio-muted)' }}>
            Tanque
          </div>
          <div className="text-[0.95rem] font-extrabold tabular leading-tight">
            {fmtLiters(fuel?.level_l)}
          </div>
        </div>

        <div className="px-2 py-0.5 rounded border" style={{ background: 'var(--aio-surface-alt)', borderColor: 'var(--aio-border)' }}>
          <div className="text-min font-bold uppercase tracking-wider leading-none" style={{ color: 'var(--aio-muted)' }}>
            Litros por volta
          </div>
          <div className="text-[0.95rem] font-extrabold tabular leading-tight">
            {fuelMissingReason('avg', fuelCtx) ? (
              <NoData reason={fuelMissingReason('avg', fuelCtx)} />
            ) : (
              fmtFuelPerLap(fuel?.avg_per_lap_l)
            )}
          </div>
        </div>

        <div className="px-2 py-0.5 rounded border" style={{ background: 'var(--aio-surface-alt)', borderColor: 'var(--aio-border)' }}>
          <div className="text-min font-bold uppercase tracking-wider leading-none" style={{ color: 'var(--aio-muted)' }} title={range.energyTitle}>
            {range.label}
          </div>
          <div
            className="text-[0.95rem] font-extrabold tabular leading-tight"
            style={{
              color:
                range.laps !== null && range.laps !== undefined
                  ? range.laps <= 2
                    ? 'var(--aio-bad)'
                    : 'var(--aio-good)'
                  : 'var(--aio-text)',
            }}
          >
            {fuelMissingReason('range', fuelCtx) ? (
              <NoData reason={fuelMissingReason('range', fuelCtx)} />
            ) : (
              <span title="voltas">{fmtLaps(range.laps)}</span>
            )}
          </div>
        </div>

        <div className="px-2 py-0.5 rounded border" style={{ background: 'var(--aio-surface-alt)', borderColor: 'var(--aio-border)' }}>
          <div className="text-min font-bold uppercase tracking-wider leading-none" style={{ color: 'var(--aio-muted)' }}>
            Tempo Tanque
          </div>
          <div className="text-[0.95rem] font-extrabold tabular leading-tight">
            {fmtDurationMMSS(fuel?.fuel_time_sec)}
          </div>
        </div>

        <div className="px-2 py-0.5 rounded border" style={{ background: 'var(--aio-surface-alt)', borderColor: refuelStatusColor }}>
          <div className="text-min font-bold uppercase tracking-wider leading-none" style={{ color: 'var(--aio-muted)' }}>
            Abastecer
          </div>
          <div className="text-[0.95rem] font-extrabold tabular leading-tight" style={{ color: refuelStatusColor }}>
            {refuelStatusText}
          </div>
        </div>

        <div className="px-2 py-0.5 rounded border hidden sm:block" style={{ background: 'var(--aio-surface-alt)', borderColor: 'var(--aio-border)' }}>
          <div className="text-min font-bold uppercase tracking-wider leading-none" style={{ color: 'var(--aio-muted)' }}>
            Até o Fim
          </div>
          <div className="text-[0.95rem] font-extrabold tabular leading-tight">
            {fmtLiters(fuel?.fuel_needed_total_l)}
          </div>
        </div>

        <div className="px-2 py-0.5 rounded border hidden lg:block" style={{ background: 'var(--aio-surface-alt)', borderColor: 'var(--aio-border)' }}>
          <div className="text-min font-bold uppercase tracking-wider leading-none" style={{ color: 'var(--aio-muted)' }}>
            Stint Atual
          </div>
          <div className="text-[0.95rem] font-extrabold tabular leading-tight">
            {pit?.stint_laps ?? tires?.stint_laps ?? 0} voltas
          </div>
        </div>

        <div className="px-2 py-0.5 rounded border hidden lg:block" style={{ background: 'var(--aio-surface-alt)', borderColor: 'var(--aio-border)' }}>
          <div className="text-min font-bold uppercase tracking-wider leading-none" style={{ color: 'var(--aio-muted)' }}>
            Paradas no box
          </div>
          <div className="text-[0.95rem] font-extrabold tabular leading-tight">
            {pit?.pit_stops_count ?? 0}
          </div>
        </div>

        <div className="px-2 py-0.5 rounded border hidden lg:block" style={{ background: 'var(--aio-surface-alt)', borderColor: 'var(--aio-border)' }}>
          <div className="text-min font-bold uppercase tracking-wider leading-none" style={{ color: 'var(--aio-muted)' }}>
            Última parada
          </div>
          <div className="text-[0.95rem] font-extrabold tabular leading-tight">
            {fmtDurationMMSS(pit?.last_pit_duration_sec)}
          </div>
        </div>
      </section>

      {/* FAIXA 4 — 5 MÓDULOS INFERIORES */}
      <section
        className={`shrink-0 grid grid-cols-12 gap-2 ${isCompact ? 'p-1.5' : 'p-2'}`}
        style={{ background: 'var(--aio-bg)' }}
      >
        {/* Bloco 1: Cronômetro & Voltas */}
        <div
          className={`col-span-6 md:col-span-4 xl:col-span-2 rounded-xl border flex flex-col justify-between gap-1 ${cardPad}`}
          style={{ background: 'var(--aio-surface)', borderColor: 'var(--aio-border)' }}
        >
          <div>
            <div className="text-min font-bold uppercase tracking-wider flex items-center gap-1" style={{ color: 'var(--aio-muted)' }}>
              <Timer className="w-2.5 h-2.5" />
              Volta Atual
            </div>
            <div className="text-[1.72rem] font-black tabular leading-tight" style={{ color: 'var(--aio-text)' }}>
              {fmtLapClock(currentLapDisplay)}
            </div>
          </div>
          <div className="grid grid-cols-2 gap-1.5 pt-1 border-t" style={{ borderColor: 'var(--aio-border)' }}>
            <div>
              <div className="text-min font-bold uppercase" style={{ color: 'var(--aio-muted)' }}>
                Melhor
              </div>
              <div className="text-[0.78rem] font-bold tabular" style={{ color: 'var(--aio-purple)' }}>
                {lapMissingReason(timing?.best_lap_sec, connected) ? (
                  <NoData reason={lapMissingReason(timing?.best_lap_sec, connected)} text={fmtLapTime(null)} />
                ) : (
                  fmtLapTime(timing?.best_lap_sec)
                )}
              </div>
            </div>
            <div>
              <div className="text-min font-bold uppercase" style={{ color: 'var(--aio-muted)' }}>
                Última
              </div>
              <div className="text-[0.78rem] font-bold tabular" style={{ color: 'var(--aio-warn)' }}>
                {lapMissingReason(timing?.last_lap_sec, connected) ? (
                  <NoData reason={lapMissingReason(timing?.last_lap_sec, connected)} text={fmtLapTime(null)} />
                ) : (
                  fmtLapTime(timing?.last_lap_sec)
                )}
              </div>
            </div>
          </div>
        </div>

        {/* Bloco 2: Tempo Previsto & Delta */}
        <div
          className={`col-span-6 md:col-span-4 xl:col-span-2 rounded-xl border flex flex-col justify-between gap-1 ${cardPad}`}
          style={{ background: 'var(--aio-surface)', borderColor: 'var(--aio-border)' }}
        >
          <div>
            <div className="text-min font-bold uppercase tracking-wider flex items-center gap-1" style={{ color: 'var(--aio-muted)' }}>
              <Gauge className="w-2.5 h-2.5" />
              Tempo Previsto
            </div>
            <div className="text-[1.72rem] font-black tabular leading-tight" style={{ color: deltaColor }}>
              {fmtLapTime(livePredictedSec)}
            </div>
          </div>
          <div className="space-y-1 pt-1 border-t" style={{ borderColor: 'var(--aio-border)' }}>
            <div className="flex items-center justify-between text-min font-bold tabular">
              <span style={{ color: 'var(--aio-muted)' }} title="Diferença para a sua melhor volta">
                Delta da melhor
              </span>
              <span style={{ color: deltaColor }}>
                {liveDelta !== null ? fmtDelta(liveDelta) : <NoData reason={deltaMissingReason(liveDelta, connected)} />}
              </span>
            </div>
            <div className="h-1.5 rounded-full relative overflow-hidden" style={{ background: 'var(--aio-border)' }}>
              <div
                className="absolute top-0 bottom-0 w-0.5 left-1/2 -translate-x-1/2"
                style={{ background: 'var(--aio-text)' }}
              />
              <div
                className="absolute top-0 bottom-0 w-2.5 -translate-x-1/2 rounded-full"
                style={{ left: `${deltaBarPct}%`, background: deltaColor }}
              />
            </div>
            {hasCap(state, 'delta_optimal') && <div className="flex items-center justify-between text-min tabular" style={{ color: 'var(--aio-muted)' }}>
              <span title="Diferença para a sua volta ideal (soma dos melhores setores)">Delta da ideal</span>
              <span>
                {(liveClock.deltaOpt ?? timing?.delta_opt_sec) !== null &&
                (liveClock.deltaOpt ?? timing?.delta_opt_sec) !== undefined ? (
                  fmtDelta(liveClock.deltaOpt ?? timing?.delta_opt_sec)
                ) : (
                  <NoData reason={deltaMissingReason(null, connected)} />
                )}
              </span>
            </div>}
          </div>
        </div>

        {/* Bloco 3: Na Pista — Frente & Atrás */}
        <div
          className={`col-span-12 md:col-span-4 xl:col-span-3 rounded-xl border flex flex-col justify-between gap-1.5 ${cardPad}`}
          style={{ background: 'var(--aio-surface)', borderColor: 'var(--aio-border)' }}
        >
          <div className="text-min font-bold uppercase tracking-wider text-center" style={{ color: 'var(--aio-muted)' }}>
            Na Pista — À Frente & Atrás
          </div>
          <div className="grid grid-cols-2 gap-1.5 flex-1">
            {[
              { label: 'À FRENTE', car: carAhead, fallbackColor: palette.good },
              { label: 'ATRÁS', car: carBehind, fallbackColor: palette.bad },
            ].map(({ label, car, fallbackColor }) => {
              const gapVal = car?.gap_player ?? null;
              const isClose = gapVal !== null && Math.abs(gapVal) < 1.0;
              return (
                <div
                  key={label}
                  className="rounded-lg border px-2 py-1 flex flex-col justify-between min-w-0"
                  style={{
                    background: 'var(--aio-surface-alt)',
                    borderColor: isClose ? palette.warn : palette.border,
                  }}
                >
                  <div className="flex items-center justify-between gap-1 text-min font-bold uppercase" style={{ color: 'var(--aio-muted)' }}>
                    <span>{label}</span>
                    {car && (
                      <span
                        className="px-1 py-[0.5px] rounded-sm font-black"
                        style={{
                          background: car.class_color || palette.accent,
                          color: contrastTextFor(car.class_color || palette.accent),
                        }}
                      >
                        P{isMulticlass ? car.class_pos || car.pos : car.pos} #{car.num}
                      </span>
                    )}
                  </div>
                  <div
                    className="text-[1.35rem] font-black tabular leading-tight"
                    style={{ color: car ? (isClose ? palette.warn : fallbackColor) : palette.muted }}
                  >
                    {car ? fmtGapSeconds(gapVal) : '—'}
                  </div>
                  <div className="text-min font-semibold truncate" style={{ color: 'var(--aio-text)' }}>
                    {car ? car.name : 'Sem tráfego'}
                  </div>
                  <div className="text-min tabular truncate" style={{ color: 'var(--aio-muted)' }}>
                    {car ? `Últ: ${car.last}` : '—'}
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Bloco 4: Pneus & Composto */}
        <div
          className={`col-span-6 xl:col-span-2 rounded-xl border flex flex-col gap-1 ${cardPad}`}
          style={{ background: 'var(--aio-surface)', borderColor: 'var(--aio-border)' }}
        >
          <div className="flex items-center justify-between">
            <span className="text-min font-bold uppercase tracking-wider" style={{ color: 'var(--aio-muted)' }}>
              Pneus
            </span>
            <span
              className="px-1.5 py-[1px] rounded text-min font-bold"
              style={{
                background: isWet ? '#0284c7' : 'var(--aio-surface-alt)',
                color: isWet ? '#ffffff' : 'var(--aio-text)',
                border: `1px solid ${isWet ? '#38bdf8' : palette.border}`,
              }}
            >
              {isWet ? 'CHUVA' : 'SECO'}
            </span>
          </div>
          <div className="grid grid-cols-2 gap-1 flex-1">
            <TireMiniBox cornerKey="fl" corner={tires?.fl} carCompound={tires?.compound ?? 'D'} />
            <TireMiniBox cornerKey="fr" corner={tires?.fr} carCompound={tires?.compound ?? 'D'} />
            <TireMiniBox cornerKey="rl" corner={tires?.rl} carCompound={tires?.compound ?? 'D'} />
            <TireMiniBox cornerKey="rr" corner={tires?.rr} carCompound={tires?.compound ?? 'D'} />
          </div>
        </div>

        {/* Bloco 5: Detalhes Combustível & Reparos */}
        <div
          className={`col-span-6 xl:col-span-3 rounded-xl border flex flex-col justify-between gap-1.5 ${cardPad}`}
          style={{ background: 'var(--aio-surface)', borderColor: 'var(--aio-border)' }}
        >
          <div className="flex items-baseline justify-between gap-2">
            <div>
              <div className="text-min font-bold uppercase tracking-wider" style={{ color: 'var(--aio-muted)' }}>
                Estratégia · Abastecer
              </div>
              <div className="text-[1.5rem] font-black tabular leading-none mt-0.5" style={{ color: refuelStatusColor }}>
                {refuelStatusText}
              </div>
            </div>
            <div className="text-right tabular">
              <div className="text-min font-bold uppercase tracking-wider" style={{ color: 'var(--aio-muted)' }}>
                Margem
              </div>
              <div
                className="text-[1.1rem] font-black leading-tight"
                style={{
                  color:
                    fuel?.margin_laps !== null && fuel?.margin_laps !== undefined
                      ? fuel.margin_laps >= 0
                        ? 'var(--aio-good)'
                        : 'var(--aio-bad)'
                      : 'var(--aio-text)',
                }}
              >
                {fuelMissingReason('margin', fuelCtx) ? (
                  <NoData reason={fuelMissingReason('margin', fuelCtx)} />
                ) : (
                  <span title="voltas">{fmtLapsSigned(fuel?.margin_laps)}</span>
                )}
              </div>
            </div>
          </div>

          <div className="h-2 rounded-full overflow-hidden" style={{ background: 'var(--aio-border)' }}>
            <div
              className="h-full rounded-full"
              style={{
                width: `${fuelPct}%`,
                background: fuelPct <= 15 ? 'var(--aio-bad)' : fuelPct <= 35 ? 'var(--aio-warn)' : 'var(--aio-good)',
              }}
            />
          </div>

          <div className="flex items-center justify-between text-min tabular">
            <span style={{ color: 'var(--aio-muted)' }}>
              <span title="Consumo da última volta">Última volta:</span>{' '}
              <strong style={{ color: 'var(--aio-text)' }}>{fmtFuelPerLap(fuel?.last_lap_used_l || null)}</strong> ·{' '}
              <span title="Tanque cheio e quantas voltas ele dá">Tanque cheio:</span>{' '}
              <strong style={{ color: 'var(--aio-text)' }}>
                {fmtLiters(fuelMax)}
                {fullTankLaps ? ` (${fmtLapCount(fullTankLaps)})` : ''}
              </strong>
            </span>
            {!hasCap(state, 'pit.repair_time') ? (
              <EnergyChip state={state} />
            ) : ((diag?.pit_repair_left_sec ?? 0) > 0 || (diag?.pit_opt_repair_left_sec ?? 0) > 0 || sess?.active_flags?.includes('repair')) ? (
              <span
                className="px-1.5 py-[1px] rounded font-extrabold flex items-center gap-1"
                style={{
                  background: (diag?.pit_repair_left_sec ?? 0) > 0 || sess?.active_flags?.includes('repair') ? 'var(--aio-bad)' : 'var(--aio-warn)',
                  color: (diag?.pit_repair_left_sec ?? 0) > 0 || sess?.active_flags?.includes('repair') ? '#ffffff' : '#09090b',
                }}
              >
                <Wrench className="w-2.5 h-2.5" />
                <span title="Reparo obrigatório / reparo opcional">
                  {fmtDurationMMSS(diag?.pit_repair_left_sec ?? 0)} / {fmtDurationMMSS(diag?.pit_opt_repair_left_sec ?? 0)}
                </span>
              </span>
            ) : (
              <span className="font-bold flex items-center gap-1" style={{ color: 'var(--aio-good)' }}>
                <Wrench className="w-2.5 h-2.5" />
                Sem danos
              </span>
            )}
          </div>
        </div>
      </section>

      {/* DRAWER LATERAL — TEMAS & CORES (EXCLUSIVO DESTA JANELA) */}
      {drawerOpen && (
        <div
          className="absolute inset-0 z-40 flex justify-end"
          style={{ background: 'rgba(0,0,0,0.45)' }}
          onClick={() => setDrawerOpen(false)}
        >
          <aside
            className="w-full max-w-[390px] h-full border-l flex flex-col overflow-hidden shadow-2xl"
            style={{ background: 'var(--aio-surface)', borderColor: 'var(--aio-border)' }}
            onClick={(e) => e.stopPropagation()}
            aria-label="Personalizar tema e cores do Painel All-in-One"
          >
            <div
              className="shrink-0 px-4 py-3 border-b flex items-center justify-between gap-2"
              style={{ borderColor: 'var(--aio-border)' }}
            >
              <div className="min-w-0">
                <h2 className="text-[0.95rem] font-bold flex items-center gap-2">
                  <Palette className="w-4 h-4 shrink-0" style={{ color: 'var(--aio-accent)' }} />
                  Temas & Cores (All-in-One)
                </h2>
                <p className="text-min mt-0.5" style={{ color: 'var(--aio-muted)' }}>
                  Personalização exclusiva desta janela — não altera o Apex AI principal.
                </p>
              </div>
              <button
                onClick={() => setDrawerOpen(false)}
                aria-label="Fechar painel de temas"
                className="w-8 h-8 rounded-lg border flex items-center justify-center shrink-0 hover:opacity-85"
                style={{ background: 'var(--aio-surface-alt)', borderColor: 'var(--aio-border)' }}
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto p-4 space-y-5">
              {/* Presets */}
              <div className="space-y-2">
                <div className="text-min font-bold uppercase tracking-wider" style={{ color: 'var(--aio-muted)' }}>
                  Temas Prontos ({ALL_IN_ONE_PRESETS.length})
                </div>
                <div className="grid grid-cols-1 gap-2">
                  {ALL_IN_ONE_PRESETS.map((preset) => {
                    const selected = activePreset.id === preset.id && customCount === 0;
                    return (
                      <button
                        key={preset.id}
                        onClick={() => handleSelectPreset(preset.id)}
                        className="text-left rounded-xl border p-2.5 flex items-center justify-between gap-2.5 transition hover:opacity-95"
                        style={{
                          background: selected ? 'var(--aio-player-bg)' : 'var(--aio-surface-alt)',
                          borderColor: selected ? 'var(--aio-accent)' : 'var(--aio-border)',
                        }}
                      >
                        <div className="min-w-0">
                          <div className="text-[0.78rem] font-bold leading-snug">{preset.name}</div>
                          <div className="text-min leading-snug mt-0.5" style={{ color: 'var(--aio-muted)' }}>
                            {preset.description}
                          </div>
                        </div>
                        <div className="flex items-center gap-1 shrink-0">
                          {[preset.palette.bg, preset.palette.surface, preset.palette.text, preset.palette.accent].map(
                            (sw, i) => (
                              <span
                                key={`${preset.id}-${i}`}
                                className="w-4 h-4 rounded-full border"
                                style={{ background: sw, borderColor: 'rgba(128,128,128,0.45)' }}
                              />
                            )
                          )}
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Escala e Densidade */}
              <div className="space-y-2.5 pt-3 border-t" style={{ borderColor: 'var(--aio-border)' }}>
                <div className="text-min font-bold uppercase tracking-wider flex items-center gap-1.5" style={{ color: 'var(--aio-muted)' }}>
                  <Sliders className="w-3.5 h-3.5" />
                  Leitura & Densidade
                </div>

                <div className="space-y-1">
                  <div className="flex justify-between text-[0.72rem] font-semibold">
                    <span>Escala de fonte</span>
                    <span className="tabular" style={{ color: 'var(--aio-accent)' }}>
                      {fontScale}%
                    </span>
                  </div>
                  <input
                    type="range"
                    min={85}
                    max={135}
                    step={5}
                    value={fontScale}
                    onChange={(e) =>
                      persistThemeCfg({
                        ...themeCfg,
                        font_scale: Number(e.target.value),
                      })
                    }
                    className="w-full accent-sky-400"
                  />
                </div>

                <div className="grid grid-cols-2 gap-2">
                  {(['normal', 'compact'] as const).map((d) => {
                    const active = density === d;
                    return (
                      <button
                        key={d}
                        onClick={() => persistThemeCfg({ ...themeCfg, density: d })}
                        className="h-8 rounded-lg border text-[0.72rem] font-bold transition"
                        style={{
                          background: active ? 'var(--aio-accent)' : 'var(--aio-surface-alt)',
                          borderColor: active ? 'var(--aio-accent)' : 'var(--aio-border)',
                          color: active ? accentTextColor : 'var(--aio-text)',
                        }}
                      >
                        {d === 'normal' ? 'Densidade Normal' : 'Compacto'}
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Customização Livre de Cores */}
              <div className="space-y-2 pt-3 border-t" style={{ borderColor: 'var(--aio-border)' }}>
                <div className="flex items-center justify-between">
                  <span className="text-min font-bold uppercase tracking-wider" style={{ color: 'var(--aio-muted)' }}>
                    Cores Personalizadas
                  </span>
                  {customCount > 0 && (
                    <span className="text-min font-bold" style={{ color: 'var(--aio-accent)' }}>
                      {customCount} alterada{customCount > 1 ? 's' : ''}
                    </span>
                  )}
                </div>

                <div className="grid grid-cols-1 gap-1.5">
                  {ALL_IN_ONE_COLOR_FIELDS.map(({ key, label }) => {
                    const currentVal = palette[key];
                    return (
                      <label
                        key={key}
                        className="flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-lg border"
                        style={{ background: 'var(--aio-surface-alt)', borderColor: 'var(--aio-border)' }}
                      >
                        <span className="text-[0.72rem] font-semibold truncate">{label}</span>
                        <div className="flex items-center gap-1.5 shrink-0">
                          <input
                            type="color"
                            value={currentVal}
                            onChange={(e) => handleColorChange(key, e.target.value)}
                            aria-label={`Cor de ${label}`}
                            className="w-6 h-6 rounded border cursor-pointer bg-transparent p-0"
                            style={{ borderColor: 'var(--aio-border)' }}
                          />
                          <HexColorInput
                            value={currentVal}
                            label={label}
                            onApply={(hex) => handleColorChange(key, hex)}
                          />
                        </div>
                      </label>
                    );
                  })}
                </div>
              </div>
            </div>

            <div className="shrink-0 p-3 border-t" style={{ borderColor: 'var(--aio-border)' }}>
              <button
                onClick={handleResetPreset}
                className="w-full h-9 rounded-lg border text-[0.74rem] font-bold flex items-center justify-center gap-2 transition hover:opacity-90"
                style={{
                  background: 'var(--aio-surface-alt)',
                  borderColor: 'var(--aio-border)',
                  color: 'var(--aio-text)',
                }}
              >
                <RotateCcw className="w-3.5 h-3.5" />
                Restaurar padrão do preset
              </button>
            </div>
          </aside>
        </div>
      )}
    </div>
  );
};
