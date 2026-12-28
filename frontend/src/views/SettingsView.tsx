import React, { useEffect, useState } from 'react';
import { CheckCircle2, Eye, EyeOff, KeyRound, Mic, Save, Volume2 } from 'lucide-react';

interface AudioDev {
  index: number;
  name: string;
}

const RULE_LABELS: Record<string, string> = {
  fuel_low: 'Combustível baixo',
  fuel_critical: 'Combustível crítico',
  best_lap: 'Melhor volta pessoal',
  incident_warning: 'Aumento de incidentes',
  incident_near_limit: 'Perto do limite de inc.',
  rain_starting: 'Início de chuva',
  track_wet: 'Pista molhada',
  track_drying: 'Pista secando',
  rival_ahead_pit: 'Rival da frente no box',
  rival_behind_pit: 'Rival de trás no box',
  abs_heavy: 'ABS excessivo',
  yellow_flag: 'Bandeira amarela',
  blue_flag: 'Bandeira azul',
  white_flag: 'Última volta',
  black_flag: 'Bandeira preta',
  corner_coaching: 'Coach de curvas',
  rejoin_voice: 'Assistente de Rejoin',
};

export const SettingsView: React.FC<{
  onPatchSettings: (patch: Record<string, unknown>) => Promise<any>;
}> = ({ onPatchSettings }) => {
  const [cfg, setCfg] = useState<any>(null);
  const [inputs, setInputs] = useState<AudioDev[]>([]);
  const [outputs, setOutputs] = useState<AudioDev[]>([]);
  const [apiKey, setApiKey] = useState('');
  const [apiDirty, setApiDirty] = useState(false);
  const [showKey, setShowKey] = useState(false);
  const [capturingPtt, setCapturingPtt] = useState(false);
  const [savedMsg, setSavedMsg] = useState('');

  useEffect(() => {
    Promise.all([
      fetch('/api/settings').then((r) => r.json()),
      fetch('/api/devices').then((r) => r.json()),
    ]).then(([s, d]) => {
      setCfg(s);
      setInputs(d.inputs ?? []);
      setOutputs(d.outputs ?? []);
    });
  }, []);

  if (!cfg) {
    return (
      <div className="h-full flex items-center justify-center text-[13px] text-slate-500">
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

  const capturePtt = async () => {
    if (capturingPtt) return;
    setCapturingPtt(true);
    try {
      const res = await fetch('/api/ptt/capture', { method: 'POST' });
      const data = await res.json();
      if (data?.binding) {
        updateSection('voice', {
          ptt_binding: data.binding,
          mode: cfg.voice.mode === 'wake_word' ? 'ptt' : cfg.voice.mode,
        });
      }
    } finally {
      setCapturingPtt(false);
    }
  };

  const handleSave = async () => {
    const payload: Record<string, unknown> = {
      voice: {
        enabled: cfg.voice.enabled,
        mode: cfg.voice.mode,
        stt_provider: cfg.voice.stt_provider,
        ptt_binding: cfg.voice.ptt_binding,
        wake_words: cfg.voice.wake_words,
        mic_device: cfg.voice.mic_device,
        energy_threshold: Number(cfg.voice.energy_threshold),
      },
      audio: {
        radio_filter: cfg.audio.radio_filter,
        tts_provider: cfg.audio.tts_provider,
        piper_speed: Number(cfg.audio.piper_speed ?? 1.18),
        edge_rate: cfg.audio.edge_rate ?? '+40%',
        output_device: cfg.audio.output_device,
      },
      auto_fuel: {
        enabled: Boolean(cfg.auto_fuel?.enabled),
        safety_margin_laps: Number(cfg.auto_fuel?.safety_margin_laps ?? 0.7),
        trigger_mode: cfg.auto_fuel?.trigger_mode ?? 'on_pit_entry',
      },
      alerts: {
        rules: cfg.alerts?.rules ?? {},
      },
    };
    if (apiDirty) {
      payload.ai = { api_key: apiKey.trim() };
    }
    const res = await onPatchSettings(payload);
    if (res?.settings) setCfg(res.settings);
    setApiDirty(false);
    setApiKey('');
    setSavedMsg('Configurações salvas e aplicadas ao vivo.');
    window.setTimeout(() => setSavedMsg(''), 2600);
  };

  return (
    <div className="h-full overflow-auto space-y-3 pr-1 pb-6">
      <div className="flex items-center justify-between sticky top-0 z-20 bg-[#090C10]/95 py-2 backdrop-blur-sm">
        <div>
          <h2 className="text-[17px] font-semibold text-white">Configurações</h2>
          <p className="text-[11.5px] text-slate-400">Todas as mudanças são aplicadas imediatamente sem reiniciar.</p>
        </div>
        <div className="flex items-center gap-3">
          {savedMsg && (
            <span className="text-[11.5px] text-emerald-300 flex items-center gap-1">
              <CheckCircle2 className="w-3.5 h-3.5" /> {savedMsg}
            </span>
          )}
          <button
            onClick={handleSave}
            className="h-9 px-4 rounded-xl bg-sky-500 hover:bg-sky-400 text-slate-950 font-semibold text-[12px] flex items-center gap-1.5 transition"
          >
            <Save className="w-3.5 h-3.5" /> Salvar e Aplicar
          </button>
        </div>
      </div>

      {/* Gemini API */}
      <section className="panel-card p-4 space-y-2.5">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 text-[13px] font-semibold text-white">
            <KeyRound className="w-4 h-4 text-sky-400" /> Inteligência Artificial (Gemini API)
          </div>
          <span
            className={`px-2 py-0.5 rounded-full text-[10px] font-semibold border ${
              cfg.ai?.configured
                ? 'bg-emerald-500/15 border-emerald-400/30 text-emerald-300'
                : 'bg-amber-500/15 border-amber-400/30 text-amber-300'
            }`}
          >
            {cfg.ai?.configured ? `Ativa (${cfg.ai.api_key_masked})` : 'Modo Offline'}
          </span>
        </div>
        <div className="flex gap-2">
          <input
            type={showKey ? 'text' : 'password'}
            value={apiKey}
            onChange={(e) => {
              setApiKey(e.target.value);
              setApiDirty(true);
            }}
            placeholder={
              cfg.ai?.configured
                ? `Chave atual ${cfg.ai.api_key_masked} — cole uma nova para substituir`
                : 'Cole sua chave do Google AI Studio (AIza...)'
            }
            className="flex-1 h-9 px-3 rounded-lg bg-[#0B0F14] border border-white/[0.08] text-[12px] text-slate-100 focus:border-sky-400/60 focus:outline-none"
          />
          <button
            onClick={() => setShowKey((s) => !s)}
            className="h-9 px-3 rounded-lg bg-white/[0.05] hover:bg-white/[0.1] border border-white/[0.08] text-slate-200"
            title="Mostrar / ocultar"
          >
            {showKey ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
          </button>
        </div>
      </section>

      {/* Voz & PTT */}
      <section className="panel-card p-4 space-y-3">
        <div className="flex items-center gap-2 text-[13px] font-semibold text-white">
          <Mic className="w-4 h-4 text-emerald-400" /> Voz, Microfone & Push-to-Talk
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-[12px]">
          <label className="space-y-1">
            <span className="text-[11px] text-slate-400">Modo de ativação</span>
            <select
              value={cfg.voice.mode}
              onChange={(e) => updateSection('voice', { mode: e.target.value })}
              className="w-full h-9 px-2.5 rounded-lg bg-[#0B0F14] border border-white/[0.08] text-slate-100"
            >
              <option value="wake_word">Wake Word (Apex / Engenheiro)</option>
              <option value="ptt">Push-to-Talk (volante ou teclado)</option>
              <option value="both">Híbrido (PTT + Wake Word)</option>
            </select>
          </label>
          <label className="space-y-1">
            <span className="text-[11px] text-slate-400">Motor STT (Reconhecimento)</span>
            <select
              value={cfg.voice.stt_provider ?? 'whisper'}
              onChange={(e) => updateSection('voice', { stt_provider: e.target.value })}
              className="w-full h-9 px-2.5 rounded-lg bg-[#0B0F14] border border-white/[0.08] text-slate-100"
            >
              <option value="whisper">Whisper Local Offline (Zero internet)</option>
              <option value="google">Google Speech Online (Legacy)</option>
            </select>
          </label>
          <label className="space-y-1">
            <span className="text-[11px] text-slate-400">Microfone</span>
            <select
              value={cfg.voice.mic_device ?? ''}
              onChange={(e) => updateSection('voice', { mic_device: e.target.value === '' ? null : Number(e.target.value) })}
              className="w-full h-9 px-2.5 rounded-lg bg-[#0B0F14] border border-white/[0.08] text-slate-100"
            >
              <option value="">Padrão do Windows</option>
              {inputs.map((d) => (
                <option key={d.index} value={d.index}>
                  [{d.index}] {d.name}
                </option>
              ))}
            </select>
          </label>
          <div className="space-y-1">
            <span className="text-[11px] text-slate-400">Atalho Push-to-Talk (combo do volante ou tecla)</span>
            <div className="flex gap-2">
              <div className="flex-1 h-9 px-3 rounded-lg bg-[#0B0F14] border border-white/[0.08] flex items-center text-sky-300 font-semibold text-[11.5px] truncate">
                {cfg.voice.ptt_binding || 'Não configurado'}
              </div>
              <button
                onClick={capturePtt}
                disabled={capturingPtt}
                className="h-9 px-3 rounded-lg bg-white/[0.07] hover:bg-white/[0.14] border border-white/[0.1] text-[11.5px] font-semibold text-white shrink-0"
              >
                {capturingPtt ? 'Segure e solte...' : 'Gravar'}
              </button>
            </div>
          </div>
        </div>
      </section>

      {/* Audio & TTS */}
      <section className="panel-card p-4 space-y-3">
        <div className="flex items-center gap-2 text-[13px] font-semibold text-white">
          <Volume2 className="w-4 h-4 text-sky-400" /> Voz do Engenheiro & Áudio
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-[12px]">
          <label className="space-y-1">
            <span className="text-[11px] text-slate-400">Motor TTS</span>
            <select
              value={cfg.audio.tts_provider ?? 'piper'}
              onChange={(e) => updateSection('audio', { tts_provider: e.target.value })}
              className="w-full h-9 px-2.5 rounded-lg bg-[#0B0F14] border border-white/[0.08] text-slate-100"
            >
              <option value="piper">Piper Neural Local (~350 ms)</option>
              <option value="edge">Microsoft Edge Online (Legacy)</option>
            </select>
          </label>
          <label className="space-y-1">
            <span className="text-[11px] text-slate-400">
              Velocidade Piper ({Number(cfg.audio.piper_speed ?? 1.18).toFixed(2)}×)
            </span>
            <input
              type="range"
              min={0.8}
              max={1.6}
              step={0.05}
              value={Number(cfg.audio.piper_speed ?? 1.18)}
              onChange={(e) => updateSection('audio', { piper_speed: Number(e.target.value) })}
              className="w-full h-9 accent-sky-400"
            />
          </label>
          <label className="space-y-1">
            <span className="text-[11px] text-slate-400">Saída de áudio</span>
            <select
              value={cfg.audio.output_device ?? ''}
              onChange={(e) => updateSection('audio', { output_device: e.target.value === '' ? null : Number(e.target.value) })}
              className="w-full h-9 px-2.5 rounded-lg bg-[#0B0F14] border border-white/[0.08] text-slate-100"
            >
              <option value="">Padrão dinâmico do Windows</option>
              {outputs.map((d) => (
                <option key={d.index} value={d.index}>
                  [{d.index}] {d.name}
                </option>
              ))}
            </select>
          </label>
        </div>
        <label className="inline-flex items-center gap-2 text-[12px] text-slate-300 cursor-pointer">
          <input
            type="checkbox"
            checked={Boolean(cfg.audio.radio_filter)}
            onChange={(e) => updateSection('audio', { radio_filter: e.target.checked })}
            className="accent-sky-400"
          />
          Filtro de rádio de equipe (300–3400 Hz + squelch)
        </label>
      </section>

      {/* Auto-Fuel */}
      <section className="panel-card p-4 flex flex-wrap items-center justify-between gap-3">
        <label className="inline-flex items-center gap-2.5 text-[13px] font-semibold text-white cursor-pointer">
          <input
            type="checkbox"
            checked={Boolean(cfg.auto_fuel?.enabled)}
            onChange={(e) => updateSection('auto_fuel', { enabled: e.target.checked })}
            className="accent-emerald-400 w-4 h-4"
          />
          Auto-Fuel automático ao entrar no pit
        </label>
        <div className="flex items-center gap-2 text-[12px] text-slate-300">
          <span>Margem (voltas):</span>
          <input
            type="number"
            min={0.1}
            max={3.0}
            step={0.1}
            value={Number(cfg.auto_fuel?.safety_margin_laps ?? 0.7)}
            onChange={(e) => updateSection('auto_fuel', { safety_margin_laps: Number(e.target.value) })}
            className="w-20 h-8 px-2 rounded-lg bg-[#0B0F14] border border-white/[0.08] tabular text-center"
          />
        </div>
      </section>

      {/* Regras de alerta */}
      <section className="panel-card p-4 space-y-2.5">
        <div className="text-[13px] font-semibold text-white">Alertas Automáticos de Rádio</div>
        <div className="grid grid-cols-2 md:grid-cols-3 gap-2">
          {Object.entries(RULE_LABELS).map(([rid, lbl]) => {
            const on = Boolean(cfg.alerts?.rules?.[rid]);
            return (
              <label
                key={rid}
                className="flex items-center gap-2 rounded-lg bg-[#0B0F14] border border-white/[0.05] px-2.5 py-2 text-[11.5px] text-slate-200 cursor-pointer"
              >
                <input
                  type="checkbox"
                  checked={on}
                  onChange={(e) =>
                    setCfg((prev: any) => ({
                      ...prev,
                      alerts: {
                        ...prev.alerts,
                        rules: { ...(prev.alerts?.rules ?? {}), [rid]: e.target.checked },
                      },
                    }))
                  }
                  className="accent-sky-400"
                />
                <span className="truncate">{lbl}</span>
              </label>
            );
          })}
        </div>
      </section>
    </div>
  );
};
