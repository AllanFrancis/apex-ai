import React, { useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Copy,
  Cpu,
  Disc,
  ExternalLink,
  Fuel,
  Gauge,
  Lock,
  Mic,
  Moon,
  RefreshCw,
  Smartphone,
  Sun,
  Tv,
  Volume2,
} from 'lucide-react';
import { AIProvidersCard } from '../components/AIProvidersCard';
import { AlertsSection } from '../components/AlertsSection';
import { Advanced, RestoreDefaultsButton, SettingsTabs } from '../components/SettingsParts';
import { SlangSection } from '../components/SlangSection';
import { QrCodeBox } from '../components/QrCodeBox';
import { MicLevelMeter, SpeakSomethingTest, VoiceTestButton } from '../components/MicTestTools';
import { DEFAULT_THRESHOLD, sensitivityPct, thresholdFromSensitivity } from '../config/firstRun';
import type { FastSubscriber } from '../hooks/useApexBridge';
import type { AIProviderState, ThemeMode, VoiceOption } from '../types/telemetry';
import {
  AUTOSAVE_DELAY_MS,
  DEFAULT_AI_PRIORITY,
  DEFAULT_ENGINEER_STYLE,
  ENGINEER_STYLES,
  aiDraftOf,
  autosaveStep,
  buildAiPatch,
  isTypedField,
  onlyChanges,
  refreshDraft,
  saveStatusOf,
  slangAlertOptions,
  slangOf,
  withoutSentKeys,
  type AiDraft,
} from '../config/settingsDraft';
import {
  SPEED_MAX,
  SPEED_MIN,
  SPEED_STEP,
  aiDraftDefaults,
  defaultsOfGroup,
  readSettingsCatalog,
  sectionIsDefault,
  speechSpeedOf,
  speechSpeedPatch,
  tabsOfGroup,
  voiceEngineOf,
  withSectionDefaults,
  type RestorableSection,
  type SettingsCatalog,
  type SettingsGame,
  type SettingsTabId,
  SETTINGS_PANEL_ID,
  settingsTabDomId,
} from '../config/settingsSections';
import { deviceOptions, isSettingsPayload, readSaveResult, readSettingsLoad, saveWarningOf } from '../config/uiGuards';

interface CompanionInfo {
  enabled: boolean;
  active: boolean;
  lan_ip: string;
  port: number;
  local_port: number;
  dash_url: string;
  focus_url: string;
  local_dash_url: string;
  local_focus_url: string;
  allow_controls: boolean;
  pin_required: boolean;
  pin?: string;
  error?: string;
}

interface AudioDev {
  name: string;
}

interface ControllerDev {
  id: string;
  backend: string;
  name: string;
  buttons: number;
}

const wakeTextOf = (s: any): string => (s?.voice?.wake_words ?? ['apex', 'engenheiro']).join(', ');
const voiceIdOf = (s: any): string => s?.audio?.active_voice_id || 'piper:pt_BR-faber-medium';

const parseWakeWords = (text: string): string[] => {
  const words = text
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean);
  return words.length ? words : ['apex', 'engenheiro'];
};

/** Campos que esta tela edita e que também podem mudar fora dela (voz, barra superior, bandeja). */
const buildSettingsPayload = (cfg: any, wakeWords: string[]) => ({
  voice: {
    enabled: Boolean(cfg.voice.enabled),
    mode: cfg.voice.mode,
    stt_provider: cfg.voice.stt_provider,
    groq_whisper_auto: Boolean(cfg.voice.groq_whisper_auto ?? true),
    ptt_binding: cfg.voice.ptt_binding,
    wake_words: wakeWords,
    mic_device: cfg.voice.mic_device,
    energy_threshold: Number(cfg.voice.energy_threshold),
    silence_timeout_sec: Number(cfg.voice.silence_timeout_sec ?? 1.15),
  },
  audio: {
    radio_filter: Boolean(cfg.audio.radio_filter),
    engineer_style: cfg.audio.engineer_style ?? DEFAULT_ENGINEER_STYLE,
    engineer_slang: slangOf(cfg.audio.engineer_slang),
    volume: Number(cfg.audio.volume ?? 100),
    tts_provider: cfg.audio.tts_provider,
    piper_speed: Number(cfg.audio.piper_speed ?? 1.18),
    edge_rate: String(cfg.audio.edge_rate ?? '+40%').trim() || '+40%',
    output_device: cfg.audio.output_device,
  },
  auto_fuel: {
    enabled: Boolean(cfg.auto_fuel?.enabled),
    safety_margin_laps: Number(cfg.auto_fuel?.safety_margin_laps ?? 0.7),
    trigger_mode: cfg.auto_fuel?.trigger_mode ?? 'on_pit_entry',
  },
  local_api: {
    enabled: Boolean(cfg.local_api?.enabled),
    port: Number(cfg.local_api?.port ?? 6397),
    write: Boolean(cfg.local_api?.write),
  },
  ui: {
    show_discord_card: Boolean(cfg.ui?.show_discord_card ?? true),
    minimize_to_tray: Boolean(cfg.ui?.minimize_to_tray ?? false),
    start_minimized_to_tray: Boolean(cfg.ui?.start_minimized_to_tray ?? false),
  },
  companion: {
    enabled: Boolean(cfg.companion?.enabled ?? false),
    port: Number(cfg.companion?.port ?? 4780),
    allow_controls: Boolean(cfg.companion?.allow_controls ?? false),
  },
  obs: {
    enabled: Boolean(cfg.obs?.enabled ?? false),
    port: Number(cfg.obs?.port ?? 4747),
  },
  alerts: {
    rules: cfg.alerts?.rules ?? {},
    chatter: cfg.alerts?.chatter,
  },
});

export const SettingsView: React.FC<{
  /** O jogo do grupo aberto; `null` no grupo Geral (interface/configuracoes-por-jogo). */
  game: SettingsGame | null;
  /** O seletor de grupo, que vive fora: trocar de grupo desmonta esta tela e envia o pendente. */
  groupPicker: React.ReactNode;
  theme: ThemeMode;
  onSetTheme: (theme: ThemeMode) => void;
  fontScale: number;
  onChangeFontScale: (next: number) => void;
  /** Nunca rejeita. Com `quiet`, a falha não vira o aviso do topo: esta tela mostra a sua no cabeçalho. */
  onPatchSettings: (patch: Record<string, unknown>, quiet?: boolean) => Promise<any>;
  /** Quadro rápido do app: o medidor de nível do microfone lê `voice_rms` dele. */
  subscribeFast: (cb: FastSubscriber) => () => void;
  onOpenUrl: (url: string) => void;
  voices: VoiceOption[];
  onSelectVoice: (voiceId: string) => Promise<boolean>;
  selectingVoiceId: string | null;
  /** `obs.error` do estado do app: por que o servidor do OBS não abriu (interface/obs-erro-na-tela). */
  obsError?: string | null;
}> = ({
  game,
  groupPicker,
  theme,
  onSetTheme,
  fontScale,
  onChangeFontScale,
  onPatchSettings,
  subscribeFast,
  onOpenUrl,
  voices,
  onSelectVoice,
  selectingVoiceId,
  obsError,
}) => {
  const [cfg, setCfg] = useState<any>(null);
  const [inputs, setInputs] = useState<AudioDev[]>([]);
  const [outputs, setOutputs] = useState<AudioDev[]>([]);
  const [controllers, setControllers] = useState<ControllerDev[]>([]);
  // Nome legível do atalho, válido só para o atalho a que se refere (o rascunho pode já ser outro)
  const [pttFormatted, setPttFormatted] = useState<{ binding: string | null; text: string }>({ binding: null, text: '' });
  const pttLabelOf = (s: any) => ({ binding: s?.voice?.ptt_binding ?? null, text: s?.voice?.ptt_formatted || '' });
  const [aiDraft, setAiDraft] = useState<AiDraft>(() => aiDraftOf(null));
  const [aiNewKeys, setAiNewKeys] = useState<Record<string, string[]>>({});
  const [aiRemovedKeyIds, setAiRemovedKeyIds] = useState<Record<string, string[]>>({});
  const [wakeText, setWakeText] = useState('apex, engenheiro');
  const [capturingPtt, setCapturingPtt] = useState(false);
  const [micMeterOn, setMicMeterOn] = useState(false);
  const [savedMsg, setSavedMsg] = useState('');
  const [saveError, setSaveError] = useState('');
  const [saving, setSaving] = useState(false);
  const [typing, setTyping] = useState(false);
  const [retrySeq, setRetrySeq] = useState(0);
  // Avisos de chamadas que não são o salvamento: aparecem ao lado do botão que falhou
  const [inlineErrors, setInlineErrors] = useState<Record<string, string>>({});
  const setInlineError = (where: string, text: string) => setInlineErrors((prev) => ({ ...prev, [where]: text }));
  const [loadError, setLoadError] = useState('');
  const [loadSeq, setLoadSeq] = useState(0);
  const [aiSaveSeq, setAiSaveSeq] = useState(0);
  const [selectedVoiceId, setSelectedVoiceId] = useState<string>('piper:pt_BR-faber-medium');
  const [compInfo, setCompInfo] = useState<CompanionInfo | null>(null);
  const [qrTab, setQrTab] = useState<'dash' | 'focus'>('dash');
  const [copiedUrl, setCopiedUrl] = useState('');
  const [ecoBusy, setEcoBusy] = useState(false);
  const [pttMsg, setPttMsg] = useState<{ ok: boolean; text: string; failed?: boolean } | null>(null);
  const [refreshingCtrls, setRefreshingCtrls] = useState(false);
  const tabs = tabsOfGroup(game);
  const [tab, setTab] = useState<SettingsTabId>(tabs[0].id);
  const settingsUrl = game ? `/api/settings?game=${game.id}` : '/api/settings';
  /** De que jogo são as chaves por jogo do pedido; no grupo Geral não há nenhuma. */
  const target = game ? { _game: game.id } : {};
  // Padrões de fábrica e catálogo dos alertas: vêm do app, a tela não repete nenhum dos dois
  const [catalog, setCatalog] = useState<SettingsCatalog | null>(null);
  const [catalogError, setCatalogError] = useState('');
  const [catalogSeq, setCatalogSeq] = useState(0);

  // Último valor conhecido do app: a diferença entre ele e `cfg` é o que foi editado aqui
  const serverCfg = useRef<any>(null);
  // Mudança que o app recusou: não é reenviada sozinha, só com nova edição ou "Tentar de novo"
  const blockedKey = useRef<string | null>(null);
  const inFlightKey = useRef('');
  const mounted = useRef(true);
  /**
   * O que segura a gravação enquanto tem o foco: o campo em que se digita, ou a linha inteira marcada
   * com `data-hold-save` (chave nova com seus botões de mostrar, colar e testar).
   */
  const heldBy = (target: EventTarget): Element | null => {
    if (!(target instanceof Element)) return null;
    const group = target.closest('[data-hold-save]');
    return group ?? (isTypedField(target.tagName, target.getAttribute('type')) ? target : null);
  };
  // O erro do cabeçalho veio de uma recusa do salvamento (e some se a edição recusada for desfeita)
  const refusalShown = useRef(false);

  const replaceCfg = (s: any) => {
    serverCfg.current = s;
    setCfg(s);
    setWakeText(wakeTextOf(s));
    setSelectedVoiceId(voiceIdOf(s));
  };

  const mergeCfg = (s: any) => {
    const base = serverCfg.current;
    serverCfg.current = s;
    setCfg((prev: any) => (prev ? refreshDraft(prev, base, s) : s));
    setWakeText((prev) => (prev === wakeTextOf(base) ? wakeTextOf(s) : prev));
    setSelectedVoiceId((prev) => (prev === voiceIdOf(base) ? voiceIdOf(s) : prev));
    setAiDraft((prev) => refreshDraft(prev, aiDraftOf(base?.ai), aiDraftOf(s.ai)));
    setPttFormatted((prev) => (prev.binding === (base?.voice?.ptt_binding ?? null) ? pttLabelOf(s) : prev));
  };

  /** Busca o valor atual do app sem tocar no que está em edição. */
  const syncFromApp = () =>
    fetch(settingsUrl)
      .then(async (r) => (r.ok ? r.json() : null))
      .then((s) => {
        if (isSettingsPayload(s) && serverCfg.current) mergeCfg(s);
      })
      .catch(() => {});

  const refreshControllers = async () => {
    if (refreshingCtrls) return;
    setRefreshingCtrls(true);
    setInlineError('controllers', '');
    try {
      const res = await fetch('/api/devices');
      const data = await res.json().catch(() => null);
      if (!res.ok || !Array.isArray(data?.controllers)) throw new Error('devices');
      setControllers(data.controllers);
    } catch {
      setInlineError('controllers', 'Não foi possível listar os controles. Clique em Atualizar para tentar de novo.');
    } finally {
      setRefreshingCtrls(false);
    }
  };

  const toggleEconomyMode = async (next: boolean) => {
    if (ecoBusy) return;
    setEcoBusy(true);
    // O motivo de uma recusa ainda pendente fica: sem ele o cabeçalho diria só "pendentes"
    if (!blockedKey.current) setSaveError('');
    try {
      const result = readSaveResult(await onPatchSettings({ performance: { economy_mode: next } }, true));
      if (result.kind === 'error') {
        showSaveError(`${result.message} Clique no botão do Modo Economia para tentar de novo.`);
        return;
      }
      // Como nos checkboxes do Companion: o que está em edição nesta tela fica
      mergeCfg(result.data);
      refreshCompanionInfo();
      setSavedMsg(
        next
          ? 'Modo Economia ativado — RAM reduzida e voz em nuvem leve.'
          : 'Modo Economia desativado — preferências anteriores restauradas.'
      );
      window.setTimeout(() => setSavedMsg(''), 3200);
    } finally {
      setEcoBusy(false);
    }
  };

  const showSaveError = (message: string) => {
    setSavedMsg('');
    setSaveError(message);
  };

  const refreshCompanionInfo = () => {
    fetch('/api/companion/info')
      .then((r) => r.json())
      .then((info) => setCompInfo(info as CompanionInfo))
      .catch(() => {});
  };

  useEffect(() => {
    let cancelled = false;
    // Falha de rede ou resposta que não é JSON vira `ok: false`, para cair na mesma mensagem de erro
    const getJson = (url: string) =>
      fetch(url)
        .then(async (r) => ({ ok: r.ok, body: await r.json().catch(() => null) }))
        .catch(() => ({ ok: false, body: null }));
    setLoadError('');
    Promise.all([getJson(settingsUrl), getJson('/api/devices'), getJson('/api/companion/info')]).then(
      ([s, d, c]) => {
        if (cancelled) return;
        const result = readSettingsLoad(s.ok, s.body, d.ok, d.body);
        if (result.kind === 'error') {
          setLoadError(result.message);
          return;
        }
        const { settings, devices } = result.data;
        replaceCfg(settings);
        setAiDraft(aiDraftOf(settings.ai));
        setInputs(devices.inputs ?? []);
        setOutputs(devices.outputs ?? []);
        setControllers(devices.controllers ?? []);
        setPttFormatted(pttLabelOf(settings));
        if (c.ok && c.body) setCompInfo(c.body as CompanionInfo);
      }
    );
    return () => {
      cancelled = true;
    };
  }, [loadSeq]);

  useEffect(() => {
    let cancelled = false;
    setCatalogError('');
    fetch('/api/settings/catalog')
      .then(async (r) => readSettingsCatalog(r.ok, await r.json().catch(() => null)))
      .catch(() => null)
      .then((loaded) => {
        if (cancelled) return;
        if (loaded) setCatalog(loaded);
        else setCatalogError('Não foi possível carregar a lista de alertas e os padrões de fábrica.');
      });
    return () => {
      cancelled = true;
    };
  }, [catalogSeq]);

  // Acompanha o que muda fora desta tela (chaves de IA, volume, voz, microfone) sem tocar no que esta sendo editado
  useEffect(() => {
    const timer = window.setInterval(syncFromApp, 5000);
    return () => window.clearInterval(timer);
  }, []);

  // --- Salvamento automático: o pedido é sempre a diferença entre a tela e o último valor do app
  const aiProviders: AIProviderState[] = Array.isArray(cfg?.ai?.providers) ? cfg.ai.providers : [];
  const buildPatch = (): Record<string, unknown> | null => {
    if (!cfg || !serverCfg.current) return null;
    const patch: Record<string, unknown> = onlyChanges(
      buildSettingsPayload(cfg, parseWakeWords(wakeText)),
      buildSettingsPayload(serverCfg.current, parseWakeWords(wakeTextOf(serverCfg.current)))
    );
    const ai = buildAiPatch(aiProviders, aiDraft, aiDraftOf(serverCfg.current.ai), aiNewKeys, aiRemovedKeyIds);
    if (ai) patch.ai = ai;
    return Object.keys(patch).length > 0 ? patch : null;
  };
  const pendingPatch = buildPatch();
  const changesKey = pendingPatch ? JSON.stringify(pendingPatch) : '';
  const saveNow = async () => {
    if (!pendingPatch) return;
    const sent = { cfg, wakeText, aiDraft, newKeys: aiNewKeys, removed: aiRemovedKeyIds, key: changesKey };
    // `_silent`: a tela grava muitas vezes, e cada linha "CONFIG" tiraria do feed uma mensagem da corrida
    const request = { ...pendingPatch, ...target, _silent: true };
    inFlightKey.current = changesKey;
    refusalShown.current = false;
    setSaveError('');
    setSavedMsg('');
    setSaving(true);
    // Sem a confirmação do app nada é anunciado nem limpo: o que foi digitado fica para a nova tentativa
    const rawSave = await onPatchSettings(request, true);
    const result = readSaveResult(rawSave);
    const saveWarning = saveWarningOf(rawSave);
    inFlightKey.current = '';
    if (result.kind === 'error') {
      // A tela já foi fechada: o motivo não teria onde aparecer, então o pedido vai para o aviso do topo
      if (!mounted.current) {
        void onPatchSettings(request);
        return;
      }
      blockedKey.current = sent.key;
      refusalShown.current = true;
      showSaveError(result.message);
      setSaving(false);
      return;
    }
    const saved = result.data;
    const before = serverCfg.current;
    serverCfg.current = saved;
    // O que não mudou durante o envio passa a ser o valor do app (já ajustado ao limite); o resto fica
    setCfg((prev: any) => refreshDraft(prev, sent.cfg, saved));
    setWakeText((prev) => (prev === sent.wakeText ? wakeTextOf(saved) : prev));
    setSelectedVoiceId((prev) => (prev === voiceIdOf(before) ? voiceIdOf(saved) : prev));
    setAiDraft((prev) => refreshDraft(prev, sent.aiDraft, aiDraftOf(saved.ai)));
    setPttFormatted(pttLabelOf(saved));
    if (pendingPatch.ai) {
      if (!saveWarning) {
        setAiNewKeys((prev) => withoutSentKeys(prev, sent.newKeys));
        setAiRemovedKeyIds((prev) => withoutSentKeys(prev, sent.removed));
      }
      setAiSaveSeq((n) => n + 1);
    }
    refreshCompanionInfo();
    if (saveWarning) {
      // As chaves continuam na tela e no pedido pendente: sem bloqueio, o mesmo aviso voltaria a cada 0,6 s
      blockedKey.current = 'warning';
      showSaveError(saveWarning);
    } else {
      setSavedMsg('Salvo');
      window.setTimeout(() => setSavedMsg((cur) => (cur === 'Salvo' ? '' : cur)), 2800);
    }
    setSaving(false);
  };
  const saveNowRef = useRef(saveNow);
  saveNowRef.current = saveNow;

  // Depois de um aviso de salvamento parcial, o que sobrou pendente é a mudança bloqueada
  if (blockedKey.current === 'warning' && !saving) blockedKey.current = changesKey || null;
  if (!changesKey) blockedKey.current = null;

  useEffect(() => {
    // Campo que sai da tela com o foco não avisa a saída: sem isto a gravação ficaria presa
    if (typing && !(document.activeElement && heldBy(document.activeElement))) {
      setTyping(false);
      return;
    }
    if (autosaveStep(changesKey, typing, saving, blockedKey.current) !== 'schedule') return;
    const timer = window.setTimeout(() => void saveNowRef.current(), AUTOSAVE_DELAY_MS);
    return () => window.clearTimeout(timer);
  }, [changesKey, typing, saving, retrySeq]);

  // Sair da tela com mudança pendente: envia antes de fechar, e a falha aparece no aviso do topo
  const leaveRef = useRef<{ patch: Record<string, unknown> | null; key: string }>({ patch: null, key: '' });
  leaveRef.current = { patch: pendingPatch, key: changesKey };
  useEffect(() => {
    // O pedido em voo e a mudança que o app já recusou não são repetidos
    const sendPending = () => {
      const { patch, key } = leaveRef.current;
      if (patch && key !== inFlightKey.current && key !== blockedKey.current) {
        void onPatchSettings({ ...patch, ...target, _silent: true });
      }
    };
    mounted.current = true;
    window.addEventListener('pagehide', sendPending);
    return () => {
      mounted.current = false;
      window.removeEventListener('pagehide', sendPending);
      sendPending();
    };
  }, []);

  // Desfeita à mão a edição recusada, o motivo dela sai do cabeçalho
  useEffect(() => {
    if (!changesKey && refusalShown.current) {
      refusalShown.current = false;
      setSaveError('');
    }
  }, [changesKey]);

  const retrySave = () => {
    blockedKey.current = null;
    setSaveError('');
    setRetrySeq((n) => n + 1);
  };

  // Sair de um campo grava na hora, mesmo que o foco vá direto para outro campo de texto
  const leaveField = () => {
    setTyping(false);
    if (autosaveStep(changesKey, false, saving, blockedKey.current) === 'schedule') void saveNowRef.current();
  };

  const saveStatus = saveStatusOf(changesKey, saving, saveError, savedMsg === 'Salvo');

  if (!cfg && loadError) {
    return (
      <div className="h-full flex flex-col items-center justify-center gap-2.5 text-[0.8125rem]">
        {groupPicker}
        <div style={{ color: 'var(--accent-bad)' }}>{loadError}</div>
        <button
          onClick={() => setLoadSeq((n) => n + 1)}
          className="h-8 px-3 rounded-lg action-tile text-[0.71875rem] font-semibold text-app-primary"
        >
          Tentar de novo
        </button>
      </div>
    );
  }

  if (!cfg) {
    return (
      <div className="h-full flex items-center justify-center text-[0.8125rem] text-app-muted">
        Carregando configurações...
      </div>
    );
  }

  const updateSection = (section: string, patch: Record<string, unknown>) => {
    setCfg((prev: any) => ({
      ...prev,
      [section]: { ...(prev?.[section] ?? {}), ...patch },
    }));
  };

  // --- Restaurar padrão: só muda o rascunho; quem grava é o salvamento automático de sempre
  const defaults = defaultsOfGroup(catalog, game);
  const defaultWakeText: string | null = Array.isArray(defaults?.voice?.wake_words)
    ? defaults.voice.wake_words.join(', ')
    : null;
  const draftForDefaults = { ...cfg, voice: { ...cfg.voice, wake_words: parseWakeWords(wakeText) } };
  // Modo Economia ligado: o que ele trocou (reconhecimento, coach) não volta num "Restaurar padrão"
  const economyOn = Boolean(cfg.performance?.economy_mode);
  const isDefault = (section: RestorableSection) =>
    !defaults || sectionIsDefault(draftForDefaults, defaults, section, economyOn);
  const restoreSection = (section: RestorableSection) => {
    if (!defaults) return;
    setCfg((prev: any) => withSectionDefaults(prev, defaults, section, economyOn));
    if (section === 'microfone' && defaultWakeText !== null) setWakeText(defaultWakeText);
  };
  const restoreButton = (section: RestorableSection, keeps?: string) => (
    <RestoreDefaultsButton
      onRestore={() => restoreSection(section)}
      disabled={isDefault(section)}
      unavailable={!defaults}
      keeps={keeps}
    />
  );
  const aiDefaultDraft = aiDraftDefaults(aiDraft, defaults);
  const defaultTheme: ThemeMode | null = defaults?.ui?.theme === 'light' || defaults?.ui?.theme === 'dark' ? defaults.ui.theme : null;
  const defaultFontScale: number | null = typeof defaults?.ui?.font_scale === 'number' ? defaults.ui.font_scale : null;

  const voiceEngine = voiceEngineOf(selectedVoiceId);
  const speechSpeed = speechSpeedOf(voiceEngine, cfg.audio);

  const moveAiPriority = (pid: string, dir: -1 | 1) => {
    setAiDraft((prev) => {
      const idx = prev.priority.indexOf(pid);
      const target = idx + dir;
      if (idx < 0 || target < 0 || target >= prev.priority.length) return prev;
      const priority = [...prev.priority];
      [priority[idx], priority[target]] = [priority[target], priority[idx]];
      return { ...prev, priority };
    });
  };

  const toggleRemoveAiKey = (pid: string, keyId: string) => {
    setAiRemovedKeyIds((prev) => {
      const cur = prev[pid] ?? [];
      const next = cur.includes(keyId) ? cur.filter((id) => id !== keyId) : [...cur, keyId];
      return { ...prev, [pid]: next };
    });
  };

  const capturePtt = async () => {
    if (capturingPtt) return;
    setCapturingPtt(true);
    setPttMsg(null);
    try {
      const res = await fetch('/api/ptt/capture', { method: 'POST' });
      const data = await res.json().catch(() => null);
      if (!res.ok || !data) {
        setPttMsg({
          ok: false,
          failed: true,
          text: `${data?.error || 'Erro ao gravar atalho Push-to-Talk.'} Clique em Gravar para tentar de novo.`,
        });
        return;
      }
      if (Array.isArray(data.controllers)) {
        setControllers(data.controllers);
      }
      if (data.binding) {
        const nextMode = cfg.voice.mode === 'wake_word' ? 'ptt' : cfg.voice.mode;
        const formatted = data.formatted || data.binding;
        // Entra no rascunho e é gravado como o resto da tela; "Salvo" no cabeçalho confirma
        updateSection('voice', { ptt_binding: data.binding, mode: nextMode });
        setPttFormatted({ binding: data.binding, text: formatted });
        const micNote = cfg.voice.enabled ? '' : ' (ative o microfone para usar)';
        setPttMsg({ ok: true, text: `Atalho capturado: ${formatted}${micNote}` });
      } else {
        setPttMsg({
          ok: false,
          text: 'Nenhum botão detectado em 10s — clique em Gravar, aperte e solte o botão do volante ou tecla (ESC cancela).',
        });
      }
    } catch {
      setPttMsg({
        ok: false,
        failed: true,
        text: 'Sem resposta do app ao gravar o atalho. Clique em Gravar para tentar de novo.',
      });
    } finally {
      setCapturingPtt(false);
    }
  };

  const regeneratePin = async () => {
    setInlineError('pin', '');
    try {
      const r = await fetch('/api/companion/regenerate-pin', { method: 'POST' });
      const d = await r.json().catch(() => null);
      if (!r.ok || !d || typeof d.pin !== 'string') throw new Error('pin');
      setCompInfo(d as CompanionInfo);
    } catch {
      setInlineError('pin', 'Não foi possível gerar o PIN. Clique em Novo PIN para tentar de novo.');
    }
  };

  const pickVoice = async (vid: string) => {
    setInlineError('voice', '');
    setSelectedVoiceId(vid);
    const ok = await onSelectVoice(vid);
    if (ok) {
      await syncFromApp();
      return;
    }
    // A troca é feita por inteiro no app (pode baixar a voz): recusada, o seletor volta à voz que vale
    setSelectedVoiceId(voiceIdOf(serverCfg.current));
    setInlineError('voice', 'Não foi possível trocar a voz. Escolha de novo para tentar.');
  };

  const copyUrl = async (id: string, url: string) => {
    setInlineError('copy', '');
    try {
      await navigator.clipboard.writeText(url);
    } catch {
      setInlineError('copy', 'Não foi possível copiar. Selecione o endereço e use Ctrl+C.');
      return;
    }
    setCopiedUrl(id);
    window.setTimeout(() => setCopiedUrl(''), 1800);
  };

  const inlineError = (where: string) =>
    inlineErrors[where] ? (
      <span role="alert" className="text-min font-medium" style={{ color: 'var(--accent-bad)' }}>
        {inlineErrors[where]}
      </span>
    ) : null;

  const typedTarget = (target: EventTarget): HTMLElement | null =>
    target instanceof HTMLElement && isTypedField(target.tagName, target.getAttribute('type')) ? target : null;

  return (
    <div
      className="h-full overflow-auto space-y-3.5 pr-1 pb-6"
      onFocus={(e) => heldBy(e.target) && setTyping(true)}
      onBlur={(e) => {
        const held = heldBy(e.target);
        if (held && !(e.relatedTarget instanceof Node && held.contains(e.relatedTarget))) leaveField();
      }}
      onKeyDown={(e) => e.key === 'Enter' && typedTarget(e.target)?.blur()}
    >
      <div
        className="flex flex-wrap items-center justify-between gap-3 sticky top-0 z-20 py-2 border-b border-app"
        style={{ background: 'var(--bg-sticky)' }}
      >
        <div>
          <h2 className="text-[1.0625rem] font-semibold text-app-primary">Configurações</h2>
          <p className="text-[0.71875rem] text-app-muted">
            Tudo é salvo sozinho e vale na hora, sem reiniciar. Campo de texto grava ao sair dele ou no Enter.
          </p>
        </div>
        <div className="flex items-center gap-3">
          {saveStatus === 'pending' && (
            <span className="text-[0.71875rem] font-medium" style={{ color: 'var(--accent-warn)' }}>
              Alterações pendentes
            </span>
          )}
          {saveStatus === 'saving' && <span className="text-[0.71875rem] font-medium text-app-muted">Salvando...</span>}
          {savedMsg && saveStatus !== 'pending' && saveStatus !== 'saving' && (
            <span className="text-[0.71875rem] font-medium flex items-center gap-1" style={{ color: 'var(--accent-good)' }}>
              <CheckCircle2 className="w-3.5 h-3.5" /> {savedMsg}
            </span>
          )}
          {saveStatus === 'error' && (
            <span
              role="alert"
              className="text-[0.71875rem] font-medium flex items-center gap-1"
              style={{ color: 'var(--accent-bad)' }}
            >
              <AlertTriangle className="w-3.5 h-3.5 shrink-0" /> {saveError}
            </span>
          )}
          {saveStatus === 'error' && changesKey && (
            <button
              onClick={retrySave}
              className="h-8 px-3 rounded-lg action-tile text-[0.71875rem] font-semibold text-app-primary flex items-center gap-1.5"
            >
              <RefreshCw className="w-3.5 h-3.5" /> Tentar de novo
            </button>
          )}
        </div>
        <div className="w-full space-y-1.5">
          {groupPicker}
          <SettingsTabs tabs={tabs} active={tab} onChange={setTab} />
          {catalogError && (
            <div role="alert" className="flex flex-wrap items-center gap-2 text-[0.6875rem]" style={{ color: 'var(--accent-bad)' }}>
              {catalogError} Sem eles o “Restaurar padrão” fica indisponível.
              <button
                type="button"
                onClick={() => setCatalogSeq((n) => n + 1)}
                className="h-6 px-2 rounded-md chip-btn text-min font-semibold"
              >
                Tentar de novo
              </button>
            </div>
          )}
        </div>
      </div>

      {/* interface/leitor-de-tela-voz-e-chaves: o painel da aba; as seções de dentro mantêm o recuo que as provas leem */}
      <div role="tabpanel" id={SETTINGS_PANEL_ID} aria-labelledby={settingsTabDomId(tab)} className="space-y-3.5">
      {/* Voz e microfone vêm primeiro: é o que o piloto acerta antes de ir para a pista */}
      {tab === 'voz' && (
        <section className="panel-card p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-[0.8125rem] font-semibold text-app-primary">
              <Mic className="w-4 h-4" style={{ color: 'var(--accent-good)' }} /> Microfone e Push-to-Talk
            </div>
            {restoreButton('microfone', 'O atalho Push-to-Talk gravado fica como está.')}
            <label className="inline-flex items-center gap-2 text-[0.75rem] text-app-secondary cursor-pointer">
              <input
                type="checkbox"
                checked={Boolean(cfg.voice.enabled)}
                onChange={(e) => updateSection('voice', { enabled: e.target.checked })}
                className="accent-emerald-500"
              />
              Ativar microfone
            </label>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-[0.75rem]">
            <label className="flex flex-col gap-1.5">
              <span className="text-[0.6875rem] text-app-muted">Como chamar o engenheiro</span>
              <select
                value={cfg.voice.mode}
                onChange={(e) => updateSection('voice', { mode: e.target.value })}
                className="input-field w-full rounded-lg"
              >
                <option value="wake_word">Chamar pelo nome (“Apex” ou “Engenheiro”)</option>
                <option value="ptt">Apertar um botão para falar (Push-to-Talk)</option>
                <option value="both">Os dois: botão ou nome</option>
              </select>
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-[0.6875rem] text-app-muted">Como o app entende a sua fala</span>
              <select
                value={cfg.voice.stt_provider ?? 'whisper'}
                onChange={(e) => updateSection('voice', { stt_provider: e.target.value })}
                className="input-field w-full rounded-lg"
              >
                <option value="whisper">Melhor entendimento, funciona sem internet</option>
                <option value="google">Mais leve para o PC, precisa de internet</option>
              </select>
            </label>
            {(cfg.voice.stt_provider ?? 'whisper') !== 'google' && (
              <label className="md:col-span-2 flex items-start gap-2.5 px-3 py-2.5 rounded-lg border border-app-border bg-app-surface/50 cursor-pointer">
                <input
                  type="checkbox"
                  checked={Boolean(cfg.voice.groq_whisper_auto ?? true)}
                  onChange={(e) => updateSection('voice', { groq_whisper_auto: e.target.checked })}
                  className="accent-emerald-500 mt-0.5 shrink-0"
                />
                <div className="min-w-0">
                  <div className="text-[0.75rem] font-medium text-app-primary leading-snug">
                    Entender mais rápido pela internet, quando ela estiver disponível
                  </div>
                  <div className="text-[0.6875rem] text-app-muted leading-snug mt-0.5">
                    {Boolean(cfg.voice.groq_whisper_auto ?? true)
                      ? cfg.voice.groq_key_available
                        ? 'Ligado: a sua fala é entendida em cerca de um quarto de segundo e, se a internet cair, o app continua entendendo no PC.'
                        : 'Falta a chave gratuita do Groq (aba Inteligência artificial). Até lá a sua fala é entendida no PC, sem internet.'
                      : 'Desligado: a sua voz nunca sai deste PC.'}
                  </div>
                </div>
              </label>
            )}
            <label className="flex flex-col gap-1.5">
              <span className="text-[0.6875rem] text-app-muted">Nomes que chamam o engenheiro (separados por vírgula)</span>
              <input
                type="text"
                value={wakeText}
                onChange={(e) => setWakeText(e.target.value)}
                className="input-field w-full h-9 px-3 rounded-lg"
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-[0.6875rem] text-app-muted" title="Mais alto capta voz mais baixa (e mais ruído)">
                Sensibilidade do microfone ({sensitivityPct(Number(cfg.voice.energy_threshold ?? DEFAULT_THRESHOLD))}%)
              </span>
              <input
                type="range"
                min={0}
                max={100}
                step={1}
                value={sensitivityPct(Number(cfg.voice.energy_threshold ?? DEFAULT_THRESHOLD))}
                onChange={(e) =>
                  updateSection('voice', { energy_threshold: thresholdFromSensitivity(Number(e.target.value)) })
                }
                className="w-full h-9 accent-sky-500"
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-[0.6875rem] text-app-muted">
                Pausa antes de enviar ({Number(cfg.voice.silence_timeout_sec ?? 1.15).toFixed(2)}s)
              </span>
              <input
                type="range"
                min={0.6}
                max={2.2}
                step={0.05}
                value={Number(cfg.voice.silence_timeout_sec ?? 1.15)}
                onChange={(e) => updateSection('voice', { silence_timeout_sec: Number(e.target.value) })}
                className="w-full h-9 accent-sky-500"
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-[0.6875rem] text-app-muted">Microfone</span>
              <select
                value={cfg.voice.mic_device ?? ''}
                onChange={(e) => updateSection('voice', { mic_device: e.target.value === '' ? null : e.target.value })}
                className="input-field w-full rounded-lg"
              >
                {deviceOptions(inputs, cfg.voice.mic_device, 'Padrão do Windows').map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </label>
            <div className="flex flex-col gap-1.5">
              <span className="text-[0.6875rem] text-app-muted">Atalho Push-to-Talk (botão do volante ou tecla)</span>
              <div className="flex gap-2">
                <div
                  className="flex-1 h-9 px-3 rounded-lg panel-inset flex items-center font-semibold text-[0.71875rem] truncate"
                  style={{ color: 'var(--accent-sky)' }}
                  title={cfg.voice.ptt_binding || ''}
                >
                  {(pttFormatted.binding === (cfg.voice.ptt_binding ?? null) && pttFormatted.text) ||
                    cfg.voice.ptt_binding ||
                    'Não configurado'}
                </div>
                <button
                  onClick={capturePtt}
                  disabled={capturingPtt}
                  className="h-9 px-3 rounded-lg action-tile text-[0.71875rem] font-semibold shrink-0"
                >
                  {capturingPtt ? 'Segure e solte...' : 'Gravar'}
                </button>
                <button
                  onClick={() => {
                    updateSection('voice', { ptt_binding: null });
                    setPttMsg(null);
                  }}
                  className="h-9 px-2.5 rounded-lg action-tile text-[0.6875rem] shrink-0"
                >
                  Limpar
                </button>
              </div>
              {pttMsg && (
                <span
                  className="text-min font-medium"
                  style={{
                    color: pttMsg.ok ? 'var(--accent-good)' : pttMsg.failed ? 'var(--accent-bad)' : 'var(--accent-warn)',
                  }}
                >
                  {pttMsg.text}
                </span>
              )}
              <div className="flex items-center gap-2 text-min text-app-muted min-w-0">
                <span className="truncate flex-1">
                  {controllers.length > 0
                    ? `Controles detectados (${controllers.length}): ${controllers.map((c) => `${c.name} [${c.backend}]`).join(', ')}`
                    : 'Nenhum volante detectado agora — conecte o volante (XInput, DirectInput ou HID) para gravar botões.'}
                </span>
                <button
                  type="button"
                  onClick={refreshControllers}
                  disabled={refreshingCtrls}
                  className="px-2 py-0.5 rounded-md chip-btn text-min font-semibold shrink-0 flex items-center gap-1"
                >
                  <RefreshCw className={`w-2.5 h-2.5 ${refreshingCtrls ? 'animate-spin' : ''}`} />
                  Atualizar
                </button>
              </div>
              {inlineError('controllers')}
            </div>
          </div>

          <Advanced>
            <div className="text-app-muted leading-relaxed">
              Reconhecimento de fala (STT): a primeira opção usa o Whisper; com “entender mais rápido” ligada e uma
              chave Groq, usa o Groq Whisper (whisper-large-v3-turbo) na nuvem e cai para o Whisper local offline. A
              opção leve usa o Google Speech online (legacy). Chamar pelo nome é o modo Wake Word. Motor em uso agora:{' '}
              <code>{String(cfg.voice.active_stt_engine ?? 'whisper_local')}</code>.
            </div>
          </Advanced>

          <div className="panel-inset p-3 space-y-2.5">
            <div className="flex items-center justify-between gap-2">
              <div className="text-[0.71875rem] font-semibold text-app-primary">Testar microfone e voz</div>
              <button
                type="button"
                onClick={() => setMicMeterOn((on) => !on)}
                className="px-2.5 py-1 rounded-md chip-btn text-min font-semibold"
              >
                {micMeterOn ? 'Parar medidor' : 'Medir nível do microfone'}
              </button>
            </div>
            {/* O medidor abre o microfone: só enquanto o usuário pede, não a cada visita a Configurações */}
            {micMeterOn && (
              <MicLevelMeter
                subscribeFast={subscribeFast}
                threshold={Number(cfg.voice.energy_threshold ?? DEFAULT_THRESHOLD)}
              />
            )}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5 items-start">
              <VoiceTestButton />
              <SpeakSomethingTest />
            </div>
            <div className="text-min text-app-muted">
              Os testes funcionam sem o simulador aberto. O “Fale algo” só mostra o que o app entendeu: não executa
              comando nem consulta a IA.
            </div>
          </div>
        </section>
      )}

      {tab === 'voz' && (
        <section className="panel-card p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-[0.8125rem] font-semibold text-app-primary">
              <Volume2 className="w-4 h-4" style={{ color: 'var(--accent-sky)' }} /> Voz do engenheiro
            </div>
            {restoreButton('voz', 'A voz escolhida fica como está.')}
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3 text-[0.75rem]">
            <label className="flex flex-col gap-1.5">
              <span className="text-[0.6875rem] text-app-muted">Voz do Engenheiro</span>
              <select
                value={selectedVoiceId}
                disabled={Boolean(selectingVoiceId)}
                onChange={(e) => void pickVoice(e.target.value)}
                className="input-field w-full rounded-lg"
              >
                {voices.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.label} ·{' '}
                    {v.mode === 'offline'
                      ? v.installed
                        ? 'funciona sem internet'
                        : `funciona sem internet (baixar ${v.size_mb} MB)`
                      : 'precisa de internet'}
                  </option>
                ))}
              </select>
              {inlineError('voice')}
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-[0.6875rem] text-app-muted">
                Volume do Engenheiro ({Number(cfg.audio.volume ?? 100)}%)
              </span>
              <input
                type="range"
                min={0}
                max={100}
                step={1}
                value={Number(cfg.audio.volume ?? 100)}
                onChange={(e) => updateSection('audio', { volume: Number(e.target.value) })}
                className="w-full h-9 accent-sky-500"
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-[0.6875rem] text-app-muted">Estilo do engenheiro</span>
              <select
                value={cfg.audio.engineer_style ?? DEFAULT_ENGINEER_STYLE}
                onChange={(e) => updateSection('audio', { engineer_style: e.target.value })}
                className="input-field w-full rounded-lg"
              >
                {ENGINEER_STYLES.map((s) => (
                  <option key={s.value} value={s.value}>
                    {s.label}
                  </option>
                ))}
              </select>
            </label>
            {/* Um controle só: grava no campo do motor da voz escolhida; voz sem velocidade esconde o controle */}
            {speechSpeed !== null && (
              <label className="flex flex-col gap-1.5">
                <span className="text-[0.6875rem] text-app-muted">Velocidade da fala ({speechSpeed.toFixed(2)}×)</span>
                <input
                  type="range"
                  min={SPEED_MIN}
                  max={SPEED_MAX}
                  step={SPEED_STEP}
                  value={speechSpeed}
                  onChange={(e) => updateSection('audio', speechSpeedPatch(voiceEngine, Number(e.target.value)))}
                  className="w-full h-9 accent-sky-500"
                />
              </label>
            )}
            <label className="flex flex-col gap-1.5">
              <span className="text-[0.6875rem] text-app-muted">Saída de áudio</span>
              <select
                value={cfg.audio.output_device ?? ''}
                onChange={(e) =>
                  updateSection('audio', { output_device: e.target.value === '' ? null : e.target.value })
                }
                className="input-field w-full rounded-lg"
              >
                {deviceOptions(outputs, cfg.audio.output_device, 'Padrão dinâmico do Windows').map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <label className="inline-flex items-center gap-2 text-[0.75rem] text-app-secondary cursor-pointer">
            <input
              type="checkbox"
              checked={Boolean(cfg.audio.radio_filter)}
              onChange={(e) => updateSection('audio', { radio_filter: e.target.checked })}
              className="accent-sky-500"
            />
            Som de rádio de equipe (voz abafada, com o chiado do rádio)
          </label>
          <SlangSection
            items={slangOf(cfg.audio.engineer_slang)}
            seriousStyle={(cfg.audio.engineer_style ?? DEFAULT_ENGINEER_STYLE) === 'serio'}
            alertOptions={slangAlertOptions(catalog)}
            onChange={(items) => updateSection('audio', { engineer_slang: items })}
          />
          <Advanced>
            <div className="text-app-muted leading-relaxed">
              O som de rádio é um filtro passa-faixa de 300 a 3400 Hz com squelch. O motor da voz (TTS) vem da voz
              escolhida: Piper para as que funcionam sem internet, Edge para as online; a velocidade é gravada em{' '}
              <code>piper_speed</code> ou em <code>edge_rate</code>, conforme o motor. Motor em uso agora:{' '}
              <code>{String(cfg.audio.tts_provider ?? 'piper')}</code>.
            </div>
          </Advanced>
        </section>
      )}

      {tab === 'alertas' && (
        <AlertsSection
          part={game ? 'regras' : 'falacao'}
          game={game?.id ?? ''}
          catalog={catalog}
          catalogError={catalogError}
          onRetryCatalog={() => setCatalogSeq((n) => n + 1)}
          rules={cfg.alerts?.rules ?? {}}
          chatter={String(cfg.alerts?.chatter ?? catalog?.alerts.default_chatter ?? '')}
          onToggleRule={(ruleId, enabled) =>
            setCfg((prev: any) => ({
              ...prev,
              alerts: { ...prev.alerts, rules: { ...(prev.alerts?.rules ?? {}), [ruleId]: enabled } },
            }))
          }
          onChangeChatter={(level) => updateSection('alerts', { chatter: level })}
          onRestore={() => restoreSection(game ? 'alertas' : 'falacao')}
          isDefault={isDefault(game ? 'alertas' : 'falacao')}
          defaultsMissing={!defaults}
        />
      )}

      {tab === 'alertas' && game?.id === 'lmu' && (
        <section className="panel-card p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-[0.8125rem] font-semibold text-app-primary">
              <Fuel className="w-4 h-4" style={{ color: 'var(--accent-good)' }} /> Plano de box e previsão do tempo
            </div>
            {restoreButton('plano_lmu')}
          </div>
          <label className="inline-flex items-center gap-2.5 text-[0.75rem] font-semibold text-app-primary cursor-pointer">
            <input
              type="checkbox"
              checked={Boolean(cfg.local_api?.enabled)}
              onChange={(e) => updateSection('local_api', { enabled: e.target.checked })}
              className="accent-emerald-500 w-4 h-4"
            />
            Ler o plano de box do jogo
          </label>
          <div className="text-[0.71875rem] text-app-muted">
            O engenheiro lê o que você marcou no menu de box, o tempo da parada, o consumo e a previsão do tempo, tudo
            neste PC.
          </div>
          <label
            className={`inline-flex items-center gap-2.5 text-[0.75rem] font-semibold text-app-primary ${
              cfg.local_api?.enabled ? 'cursor-pointer' : 'opacity-50'
            }`}
          >
            <input
              type="checkbox"
              disabled={!cfg.local_api?.enabled}
              checked={Boolean(cfg.local_api?.enabled && cfg.local_api?.write)}
              onChange={(e) => updateSection('local_api', { write: e.target.checked })}
              className="accent-emerald-500 w-4 h-4"
            />
            Deixar o engenheiro alterar o box
          </label>
          <div className="text-[0.71875rem] text-app-muted">
            Quando você pedir, por voz ou texto, ele marca energia, litros e pneus no menu do jogo e confere se mudou.
            Precisa da leitura ligada. Usa uma interface do jogo sem documentação pública, testada só em treino offline.
          </div>
          <label className="flex flex-col gap-1.5 text-[0.75rem] max-w-[220px]">
            <span className="text-[0.6875rem] text-app-muted">Porta da interface do jogo (WebUI port)</span>
            <input
              type="number"
              min={1}
              max={65535}
              value={Number(cfg.local_api?.port ?? 6397)}
              onChange={(e) => updateSection('local_api', { port: Number(e.target.value) })}
              className="input-field w-full h-9 px-2.5 rounded-lg tabular"
            />
          </label>
        </section>
      )}

      {tab === 'ia' && (
        <AIProvidersCard
          providers={Array.isArray(cfg.ai?.providers) ? cfg.ai.providers : []}
          priority={aiDraft.priority}
          activeLabel={String(cfg.ai?.active_provider_label || '')}
          configuredCount={Number(cfg.ai?.configured_count || 0)}
          newKeys={aiNewKeys}
          removedKeyIds={aiRemovedKeyIds}
          modelDrafts={aiDraft.models}
          enabledDrafts={aiDraft.enabled}
          baseUrlDrafts={aiDraft.urls}
          onMovePriority={moveAiPriority}
          onResetPriority={() => setAiDraft((prev) => ({ ...prev, priority: DEFAULT_AI_PRIORITY }))}
          onToggleEnabled={(pid, en) => setAiDraft((prev) => ({ ...prev, enabled: { ...prev.enabled, [pid]: en } }))}
          onChangeModel={(pid, model) => setAiDraft((prev) => ({ ...prev, models: { ...prev.models, [pid]: model } }))}
          onChangeBaseUrl={(pid, url) => setAiDraft((prev) => ({ ...prev, urls: { ...prev.urls, [pid]: url } }))}
          onChangeNewKeys={(pid, keys) => setAiNewKeys((prev) => ({ ...prev, [pid]: keys }))}
          onToggleRemoveKey={toggleRemoveAiKey}
          onOpenUrl={onOpenUrl}
          saveSeq={aiSaveSeq}
          headerExtra={
            <RestoreDefaultsButton
              onRestore={() => setAiDraft((prev) => aiDraftDefaults(prev, defaults))}
              disabled={!defaults || JSON.stringify(aiDefaultDraft) === JSON.stringify(aiDraft)}
            unavailable={!defaults}
              keeps="As chaves cadastradas ficam como estão."
            />
          }
        />
      )}

      {tab === 'box' && (
        <section className="panel-card p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-[0.8125rem] font-semibold text-app-primary">
              <Fuel className="w-4 h-4" style={{ color: 'var(--accent-good)' }} /> Combustível automático no box
            </div>
            {restoreButton('box')}
          </div>
          <label className="inline-flex items-center gap-2.5 text-[0.75rem] font-semibold text-app-primary cursor-pointer">
            <input
              type="checkbox"
              checked={Boolean(cfg.auto_fuel?.enabled)}
              onChange={(e) => updateSection('auto_fuel', { enabled: e.target.checked })}
              className="accent-emerald-500 w-4 h-4"
            />
            Calcular e pedir o combustível sozinho (Auto-Fuel)
          </label>
          <div className="text-[0.71875rem] text-app-muted">
            O engenheiro calcula quanto falta para o fim da corrida, soma a margem de segurança e deixa o pedido pronto
            no box.
          </div>
          <div className="grid grid-cols-2 gap-3 text-[0.75rem]">
            <label className="flex flex-col gap-1.5">
              <span className="text-[0.6875rem] text-app-muted">Margem de segurança (voltas)</span>
              <input
                type="number"
                min={0.0}
                max={5.0}
                step={0.1}
                value={Number(cfg.auto_fuel?.safety_margin_laps ?? 0.7)}
                onChange={(e) => updateSection('auto_fuel', { safety_margin_laps: Number(e.target.value) })}
                className="input-field w-full h-9 px-2.5 rounded-lg tabular"
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-[0.6875rem] text-app-muted">Quando calcular</span>
              <select
                value={cfg.auto_fuel?.trigger_mode ?? 'on_pit_entry'}
                onChange={(e) => updateSection('auto_fuel', { trigger_mode: e.target.value })}
                className="input-field w-full rounded-lg"
              >
                <option value="on_pit_entry">Ao entrar no pit</option>
                <option value="continuous">Contínuo (a cada volta)</option>
              </select>
            </label>
          </div>
        </section>
      )}

      {tab === 'telas' && (
        <section className="panel-card p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-[0.8125rem] font-semibold text-app-primary">
              <Smartphone className="w-4 h-4" style={{ color: 'var(--accent-sky)' }} />
              Painel no celular, tablet ou segunda tela
            </div>
            {restoreButton('celular', 'O PIN fica como está.')}
            <span
              className="px-2.5 py-0.5 rounded-full text-min font-semibold border"
              style={
                compInfo?.active
                  ? {
                      background: 'var(--accent-good-soft)',
                      borderColor: 'var(--accent-good-border)',
                      color: 'var(--accent-good)',
                    }
                  : {
                      background: 'var(--bg-tile)',
                      borderColor: 'var(--border-app)',
                      color: 'var(--text-muted)',
                    }
              }
            >
              {compInfo?.active
                ? `REDE LOCAL ATIVA · ${compInfo.lan_ip}:${compInfo.port}`
                : 'DESATIVADO (APENAS ESTE PC)'}
            </span>
          </div>

          <p className="text-[0.71875rem] text-app-muted leading-relaxed">
            Use um celular, tablet ou monitor secundário como painel de corrida (<code>/dash</code>) ou tela limpa da orbe IA (<code>/focus</code>). Desativado por padrão por privacidade — quando ativado, aceita conexões apenas na sua rede local.
          </p>

          <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_auto] gap-4 items-start">
            <div className="space-y-3">
              <div className="flex flex-wrap items-center gap-4 text-[0.75rem]">
                <label className="inline-flex items-center gap-2 font-semibold text-app-primary cursor-pointer">
                  <input
                    type="checkbox"
                    checked={Boolean(cfg.companion?.enabled ?? false)}
                    onChange={(e) => updateSection('companion', { enabled: e.target.checked })}
                    className="accent-sky-500 w-4 h-4"
                  />
                  Permitir acesso pela rede local (o Wi-Fi de casa)
                </label>

                <label className="inline-flex items-center gap-1.5 text-app-muted">
                  Porta:
                  <input
                    type="number"
                    min={1024}
                    max={65535}
                    value={Number(cfg.companion?.port ?? 4780)}
                    onChange={(e) => updateSection('companion', { port: Number(e.target.value) })}
                    className="input-field w-24 h-8 px-2 rounded-lg tabular"
                  />
                </label>
              </div>

              {compInfo?.error && (
                <div
                  className="px-3 py-2 rounded-lg border text-[0.71875rem] font-medium"
                  style={{
                    background: 'var(--accent-bad-soft)',
                    borderColor: 'var(--accent-bad-border)',
                    color: 'var(--accent-bad)',
                  }}
                >
                  {compInfo.error}
                </div>
              )}

              <div className="panel-inset p-3 space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <label className="inline-flex items-center gap-2 text-[0.75rem] font-semibold text-app-primary cursor-pointer">
                    <input
                      type="checkbox"
                      checked={Boolean(cfg.companion?.allow_controls ?? false)}
                      onChange={(e) => updateSection('companion', { allow_controls: e.target.checked })}
                      className="accent-sky-500"
                    />
                    <Lock className="w-3.5 h-3.5 text-app-muted" />
                    Permitir comandos táteis pelo celular (Box/Chat protegido por PIN)
                  </label>

                  {Boolean(cfg.companion?.allow_controls) && (
                    <div className="flex items-center gap-2">
                      <span className="text-[0.6875rem] text-app-muted">PIN:</span>
                      <span className="px-2.5 py-1 rounded-lg bg-sky-500/15 border border-sky-500/30 text-sm font-bold tracking-[0.25em] tabular text-app-primary">
                        {compInfo?.pin || cfg.companion?.pin || '----'}
                      </span>
                      <button
                        onClick={regeneratePin}
                        className="h-8 px-2.5 rounded-lg action-tile text-[0.6875rem] font-semibold flex items-center gap-1"
                        title="Gerar novo PIN de 4 dígitos"
                      >
                        <RefreshCw className="w-3.5 h-3.5" /> Novo PIN
                      </button>
                    </div>
                  )}
                </div>
                {inlineError('pin')}
                <div className="text-[0.6875rem] text-app-muted">
                  {Boolean(cfg.companion?.allow_controls)
                    ? 'Pelo celular não dá para mudar configurações, ver chaves nem baixar nada: só este PC faz isso.'
                    : 'Modo somente leitura ativo: celulares podem visualizar telemetria em tempo real sem enviar comandos.'}
                </div>
              </div>

              <div className="space-y-2">
                {([
                  {
                    id: 'dash' as const,
                    label: 'Companion Dash',
                    icon: Gauge,
                    lanUrl: compInfo?.dash_url || '',
                    localUrl: compInfo?.local_dash_url || '/dash',
                  },
                  {
                    id: 'focus' as const,
                    label: 'Modo Foco IA',
                    icon: Disc,
                    lanUrl: compInfo?.focus_url || '',
                    localUrl: compInfo?.local_focus_url || '/focus',
                  },
                ]).map((item) => {
                  const Icon = item.icon;
                  const displayUrl = compInfo?.active ? item.lanUrl : item.localUrl;
                  return (
                    <div
                      key={item.id}
                      className="panel-inset px-3 py-2 flex flex-wrap items-center justify-between gap-2 text-[0.71875rem]"
                    >
                      <div className="flex items-center gap-2 min-w-0">
                        <Icon className="w-4 h-4 shrink-0" style={{ color: 'var(--accent-sky)' }} />
                        <span className="font-semibold text-app-primary shrink-0">{item.label}:</span>
                        <code className="text-app-secondary truncate">{displayUrl}</code>
                      </div>
                      <div className="flex items-center gap-1.5 shrink-0">
                        <button
                          onClick={() => copyUrl(item.id, displayUrl)}
                          className="h-7 px-2 rounded-md chip-btn text-min font-semibold flex items-center gap-1"
                        >
                          {copiedUrl === item.id ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
                          {copiedUrl === item.id ? 'Copiado' : 'Copiar'}
                        </button>
                        <button
                          onClick={() => window.open(item.localUrl, '_blank', 'noopener')}
                          className="h-7 px-2 rounded-md action-tile text-min font-semibold flex items-center gap-1"
                        >
                          <ExternalLink className="w-3 h-3" /> Preview
                        </button>
                      </div>
                    </div>
                  );
                })}
                {inlineError('copy')}
              </div>
            </div>

            <div className="panel-inset p-3 flex flex-col items-center gap-2 min-w-[200px]">
              <div className="flex p-0.5 rounded-lg bg-black/20 border border-app w-full">
                <button
                  onClick={() => setQrTab('dash')}
                  className="flex-1 py-1 rounded-md text-min font-bold transition"
                  style={
                    qrTab === 'dash'
                      ? { background: 'var(--accent-sky-soft)', color: 'var(--accent-sky)' }
                      : { color: 'var(--text-muted)' }
                  }
                >
                  Dash
                </button>
                <button
                  onClick={() => setQrTab('focus')}
                  className="flex-1 py-1 rounded-md text-min font-bold transition"
                  style={
                    qrTab === 'focus'
                      ? { background: 'var(--accent-sky-soft)', color: 'var(--accent-sky)' }
                      : { color: 'var(--text-muted)' }
                  }
                >
                  Foco IA
                </button>
              </div>
              <QrCodeBox
                value={
                  compInfo?.active
                    ? qrTab === 'dash'
                      ? compInfo.dash_url
                      : compInfo.focus_url
                    : qrTab === 'dash'
                    ? compInfo?.local_dash_url || `${window.location.origin}/dash`
                    : compInfo?.local_focus_url || `${window.location.origin}/focus`
                }
                size={148}
                label={
                  compInfo?.active
                    ? `Escaneie no celular (${qrTab === 'dash' ? '/dash' : '/focus'})`
                    : 'Ative o acesso pela rede local para usar no celular'
                }
              />
            </div>
          </div>
        </section>
      )}

      {tab === 'telas' && (
        <section className="panel-card p-4 space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-[0.8125rem] font-semibold text-app-primary">
              <Tv className="w-4 h-4" style={{ color: 'var(--accent-sky)' }} /> OBS e janela
            </div>
            {restoreButton('janela')}
          </div>
          <div className="flex flex-wrap items-center gap-3 text-[0.75rem]">
            <label className="inline-flex items-center gap-2 text-app-secondary cursor-pointer">
              <input
                type="checkbox"
                checked={Boolean(cfg.obs?.enabled ?? false)}
                onChange={(e) => updateSection('obs', { enabled: e.target.checked })}
                className="accent-sky-500"
              />
              Mostrar os overlays na transmissão (OBS)
            </label>
            <label className="inline-flex items-center gap-1.5 text-app-muted">
              Porta:
              <input
                type="number"
                min={1024}
                max={65535}
                value={Number(cfg.obs?.port ?? 4747)}
                onChange={(e) => updateSection('obs', { port: Number(e.target.value) })}
                className="input-field w-20 h-8 px-2 rounded-lg tabular"
              />
            </label>
          </div>
          {Boolean(cfg.obs?.enabled ?? false) && obsError && (
            <div role="alert" className="text-[0.6875rem] font-semibold" style={{ color: 'var(--accent-bad)' }}>
              {obsError}
            </div>
          )}
          <div className="space-y-1.5 text-[0.75rem] text-app-secondary pt-1">
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={Boolean(cfg.ui?.minimize_to_tray ?? false)}
                onChange={(e) => updateSection('ui', { minimize_to_tray: e.target.checked })}
                className="accent-sky-500"
              />
              Minimizar para a bandeja ao fechar
            </label>
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={Boolean(cfg.ui?.start_minimized_to_tray ?? false)}
                onChange={(e) => updateSection('ui', { start_minimized_to_tray: e.target.checked })}
                className="accent-sky-500"
              />
              Iniciar direto na bandeja (modo 1 monitor)
            </label>
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={Boolean(cfg.ui?.show_discord_card ?? true)}
                onChange={(e) => updateSection('ui', { show_discord_card: e.target.checked })}
                className="accent-sky-500"
              />
              Mostrar convite do Discord Paddock 47 ao abrir
            </label>
          </div>
        </section>
      )}

      {tab === 'aparencia' && (
        <section className="panel-card p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="text-[0.8125rem] font-semibold text-app-primary">Aparência</div>
              <div className="text-[0.71875rem] text-app-muted">
                Escolha entre o modo escuro (ideal no simulador) ou claro (estúdio diurno).
              </div>
            </div>
            <RestoreDefaultsButton
              onRestore={() => {
                if (defaultTheme) onSetTheme(defaultTheme);
                if (defaultFontScale !== null) onChangeFontScale(defaultFontScale);
              }}
              disabled={!defaults || ((defaultTheme ?? theme) === theme && (defaultFontScale ?? fontScale) === fontScale)}
            unavailable={!defaults}
            />
            <div className="flex p-1 rounded-xl panel-inset gap-1">
              <button
                onClick={() => onSetTheme('dark')}
                className="h-8 px-3 rounded-lg text-[0.71875rem] font-semibold flex items-center gap-1.5 transition"
                style={
                  theme === 'dark'
                    ? { background: 'var(--accent-sky-soft)', color: 'var(--accent-sky)' }
                    : { color: 'var(--text-muted)' }
                }
              >
                <Moon className="w-3.5 h-3.5" /> Escuro
              </button>
              <button
                onClick={() => onSetTheme('light')}
                className="h-8 px-3 rounded-lg text-[0.71875rem] font-semibold flex items-center gap-1.5 transition"
                style={
                  theme === 'light'
                    ? { background: 'var(--accent-sky-soft)', color: 'var(--accent-sky)' }
                    : { color: 'var(--text-muted)' }
                }
              >
                <Sun className="w-3.5 h-3.5" /> Claro
              </button>
            </div>
          </div>

          <div className="pt-3 border-t border-app flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="text-[0.78125rem] font-semibold text-app-primary">Tamanho da Fonte ({fontScale}%)</div>
              <div className="text-[0.6875rem] text-app-muted">
                Ajuste a leitura global do painel para monitor/TV mais distante (85% a 135%).
              </div>
            </div>
            <div className="flex items-center gap-2">
              <button
                onClick={() => onChangeFontScale(Math.max(85, fontScale - 5))}
                className="h-8 px-2.5 rounded-lg action-tile text-xs font-bold"
              >
                A-
              </button>
              <input
                type="range"
                min={85}
                max={135}
                step={5}
                value={fontScale}
                onChange={(e) => onChangeFontScale(Number(e.target.value))}
                className="w-32 sm:w-44 accent-sky-500"
              />
              <button
                onClick={() => onChangeFontScale(Math.min(135, fontScale + 5))}
                className="h-8 px-2.5 rounded-lg action-tile text-xs font-bold"
              >
                A+
              </button>
              <button
                onClick={() => onChangeFontScale(100)}
                className="h-8 px-2.5 rounded-lg chip-btn text-[0.6875rem] font-semibold"
              >
                100%
              </button>
            </div>
          </div>
        </section>
      )}

      {tab === 'aparencia' && (
        <section className="panel-card p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="space-y-0.5">
              <div className="flex items-center gap-2 text-[0.8125rem] font-semibold text-app-primary">
                <Cpu className="w-4 h-4" style={{ color: cfg.performance?.economy_mode ? 'var(--accent-good)' : 'var(--accent-sky)' }} />
                Desempenho e Modo Economia (PC fraco)
              </div>
              <div className="text-[0.71875rem] text-app-muted">
                Ideal para notebooks ou PCs com 8 GB de RAM: reduz o uso de memória e CPU durante a corrida.
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              <span
                className="px-2.5 py-0.5 rounded-full text-min font-semibold border"
                style={
                  cfg.performance?.economy_mode
                    ? {
                        background: 'var(--accent-good-soft)',
                        borderColor: 'var(--accent-good-border)',
                        color: 'var(--accent-good)',
                      }
                    : {
                        background: 'var(--bg-tile)',
                        borderColor: 'var(--border-app)',
                        color: 'var(--text-muted)',
                      }
                }
              >
                {cfg.performance?.economy_mode ? 'ECONOMIA ATIVA · MENOS MEMÓRIA' : 'MODO PADRÃO · RESPOSTA MÁXIMA'}
              </span>
              <button
                onClick={() => toggleEconomyMode(!Boolean(cfg.performance?.economy_mode))}
                disabled={ecoBusy}
                className="h-9 px-3.5 rounded-xl border text-[0.75rem] font-semibold flex items-center gap-2 transition active:scale-95"
                style={
                  cfg.performance?.economy_mode
                    ? {
                        background: 'var(--accent-good-soft)',
                        borderColor: 'var(--accent-good-border)',
                        color: 'var(--accent-good)',
                      }
                    : {
                        background: 'var(--bg-tile)',
                        borderColor: 'var(--border-strong)',
                        color: 'var(--text-primary)',
                      }
                }
              >
                {cfg.performance?.economy_mode ? 'Desativar Modo Economia' : 'Ativar Modo Economia'}
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5 text-[0.71875rem]">
            <div className="panel-inset p-3 space-y-1">
              <div className="font-semibold text-app-primary">O que é ajustado automaticamente</div>
              <div className="text-app-muted leading-relaxed">
                O app passa a entender e a falar pela internet (mais leve para o PC), desliga os overlays, as telas
                para o OBS, o painel no celular e o coach de curvas, e reduz as animações da tela.
              </div>
            </div>
            <div
              className="p-3 rounded-xl border space-y-1"
              style={{
                background: 'var(--accent-warn-soft)',
                borderColor: 'var(--accent-warn-border)',
              }}
            >
              <div className="font-semibold" style={{ color: 'var(--accent-warn)' }}>
                Atenção ao tempo de resposta
              </div>
              <div className="text-app-secondary leading-relaxed">
                Como o reconhecimento e a voz passam a usar serviços online, as respostas do engenheiro podem ficar um
                pouco mais lentas (+0,8s a +1,5s) e dependem de internet. Ao desativar, suas preferências anteriores são
                restauradas automaticamente.
              </div>
            </div>
          </div>

          <div className="text-[0.6875rem] text-app-muted">
            Mesmo no modo padrão o app já economiza sozinho: libera memória depois de{' '}
            {Number(cfg.performance?.auto_unload_standby_sec ?? 45)}s parado e só abre os overlays que você ligar.
          </div>
          <Advanced>
            <div className="text-app-muted leading-relaxed">
              O Modo Economia troca o Whisper e o Piper locais por Google Speech (STT) e Edge (TTS), desativa os
              overlays nativos, o servidor OBS, o Companion na LAN e a análise de curvas a 60 Hz, e baixa a taxa da
              interface de 30 Hz para 10 Hz. No modo padrão, a sessão ONNX do Piper é enxuta e os modelos são
              descarregados em espera.
            </div>
          </Advanced>
        </section>
      )}
      </div>
    </div>
  );
};
