import React, { useEffect, useRef, useState } from 'react';
import { Play, Square, Volume2 } from 'lucide-react';
import type { HelpDemo } from '../types/telemetry';

export const HelpView: React.FC = () => {
  const [demos, setDemos] = useState<HelpDemo[]>([]);
  const [playingId, setPlayingId] = useState<string | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);

  useEffect(() => {
    fetch('/api/help/demos')
      .then((r) => r.json())
      .then((d) => setDemos(d.demos ?? []))
      .catch(() => setDemos([]));
    return () => {
      audioRef.current?.pause();
    };
  }, []);

  const togglePlay = (demo: HelpDemo) => {
    if (playingId === demo.id) {
      audioRef.current?.pause();
      setPlayingId(null);
      return;
    }
    audioRef.current?.pause();
    const audio = new Audio(demo.url);
    audioRef.current = audio;
    audio.onended = () => setPlayingId(null);
    audio.onerror = () => setPlayingId(null);
    setPlayingId(demo.id);
    audio.play().catch(() => setPlayingId(null));
  };

  const renderGroup = (title: string, subtitle: string, cat: string, accent: string) => {
    const list = demos.filter((d) => d.category === cat);
    if (!list.length) return null;
    return (
      <section className="panel-card p-4 space-y-3">
        <div>
          <h3 className={`text-[14px] font-semibold ${accent}`}>{title}</h3>
          <p className="text-[11.5px] text-slate-400">{subtitle}</p>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
          {list.map((d) => {
            const active = playingId === d.id;
            return (
              <div
                key={d.id}
                className="flex items-center justify-between gap-3 rounded-xl bg-[#0B0F14] border border-white/[0.06] px-3 py-2.5"
              >
                <div className="min-w-0">
                  <div className="text-[12px] font-semibold text-slate-100 truncate">{d.title}</div>
                  <div className="text-[11px] text-slate-400 truncate">{d.prompt}</div>
                </div>
                <button
                  onClick={() => togglePlay(d)}
                  disabled={!d.available}
                  className={`h-8 px-3 rounded-lg text-[11px] font-semibold flex items-center gap-1.5 shrink-0 transition ${
                    active
                      ? 'bg-sky-500 text-slate-950'
                      : 'bg-white/[0.06] hover:bg-white/[0.12] text-slate-100 disabled:opacity-40'
                  }`}
                >
                  {active ? <Square className="w-3 h-3 fill-current" /> : <Play className="w-3 h-3 fill-current" />}
                  {active ? 'Parar' : 'Ouvir'}
                </button>
              </div>
            );
          })}
        </div>
      </section>
    );
  };

  return (
    <div className="h-full overflow-auto space-y-3 pr-1">
      <section className="panel-card overflow-hidden relative">
        <img
          src="/assets/branding/apex_ai_banner.png"
          alt="Apex AI"
          className="w-full h-36 object-cover opacity-85"
        />
        <div className="absolute inset-0 bg-gradient-to-r from-[#090C10]/95 via-[#090C10]/65 to-transparent flex items-center px-6">
          <div>
            <div className="inline-flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-widest text-sky-300 mb-1">
              <Volume2 className="w-3.5 h-3.5" /> Guia Interativo com Áudio
            </div>
            <h2 className="text-[20px] font-bold text-white">Como tirar o máximo do Apex AI</h2>
            <p className="text-[12px] text-slate-300 mt-0.5 max-w-xl">
              Voz, comandos de box, consultas factuais e overlays rodam 100% offline no PC.
              Cole sua chave gratuita do Google AI Studio para liberar estratégia avançada.
            </p>
          </div>
        </div>
      </section>

      {renderGroup('Introdução', 'Visão geral rápida do sistema de rádio.', 'intro', 'text-sky-300')}
      {renderGroup(
        'Sem IA (100% Local · 0 tokens)',
        'Comandos de box, overlays, alertas e consultas diretas direto da telemetria.',
        'offline',
        'text-emerald-300'
      )}
      {renderGroup(
        'Com IA Gemini (Estratégia & Memória)',
        'Perguntas abertas, undercut, análise de curvas e continuidade no rádio.',
        'ai',
        'text-amber-300'
      )}
    </div>
  );
};
