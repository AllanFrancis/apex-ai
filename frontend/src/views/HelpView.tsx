import React, { useEffect, useRef, useState } from 'react';
import {
  CheckCircle2,
  Cpu,
  ExternalLink,
  Headphones,
  KeyRound,
  Mic,
  Play,
  RefreshCw,
  ShieldCheck,
  Square,
  Volume2,
  WifiOff,
} from 'lucide-react';
import type { ApexState, HelpDemo, HelpFacts, HelpGroup } from '../types/telemetry';
import { gameName, hasCap } from '../config/format';
import { SHORTCUTS, shortcutScopeLabel } from '../config/shortcuts';

type HelpSection = 'overview' | 'offline' | 'ai' | 'voice_obs' | 'quickstart' | 'shortcuts';

const SECTIONS: Array<{ id: HelpSection; label: string; sub: string }> = [
  { id: 'overview', label: '1. Visão Geral', sub: 'Como funciona e som' },
  { id: 'offline', label: '2. Sem IA (Offline)', sub: 'Grátis · 0 tokens' },
  { id: 'ai', label: '3. Com IA (Multi-Provedor)', sub: 'Estratégia & memória' },
  { id: 'voice_obs', label: '4. Voz, Volante & OBS', sub: 'PTT, Whisper e live' },
  { id: 'quickstart', label: '5. Guia Rápido', sub: 'Checklist & Paddock 47' },
  { id: 'shortcuts', label: '6. Atalhos', sub: 'Teclado e Push-to-Talk' },
];

/** "A, B e C": a lista por extenso, com a palavra de ligação escolhida. */
function joinNames(names: string[], last = 'e'): string {
  if (names.length <= 1) return names.join('');
  return `${names.slice(0, -1).join(', ')} ${last} ${names[names.length - 1]}`;
}

export const HelpView: React.FC<{
  state: ApexState | null;
  onOpenSettings: () => void;
  onCheckUpdates: () => void;
  onOpenUrl: (url: string) => void;
  onOpenVideo: () => void;
  onOpenTour: () => void;
  /** Reabre o assistente de primeiro uso (microfone, Push-to-Talk, voz, chave de IA e pedido de teste). */
  onOpenWizard: () => void;
}> = ({ state, onOpenSettings, onCheckUpdates, onOpenUrl, onOpenVideo, onOpenTour, onOpenWizard }) => {
  const [section, setSection] = useState<HelpSection>('overview');
  const [demos, setDemos] = useState<HelpDemo[]>([]);
  // interface/ajuda-exemplos-atendidos e ajuda-numeros-da-lista: comandos, nomes e quantidades vêm do app
  const [groups, setGroups] = useState<HelpGroup[]>([]);
  const [facts, setFacts] = useState<HelpFacts | null>(null);
  const [playingId, setPlayingId] = useState<string | null>(null);
  const [loadingId, setLoadingId] = useState<string | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [demosError, setDemosError] = useState('');
  const [audioErrorId, setAudioErrorId] = useState<string | null>(null);

  // interface/ajuda-por-jogo: a tela acompanha o jogo ativo, e a resposta do jogo anterior não vale mais
  const game = gameName(state);
  const boxByApp = hasCap(state, 'pit.commands');
  const loadSeq = useRef(0);

  const loadDemos = () => {
    const seq = ++loadSeq.current;
    setDemosError('');
    fetch('/api/help/demos')
      .then(async (r) => ({ ok: r.ok, body: await r.json().catch(() => null) }))
      .catch(() => ({ ok: false, body: null }))
      .then(({ ok, body }) => {
        if (seq !== loadSeq.current) return;
        if (ok && Array.isArray(body?.demos)) {
          setDemos(body.demos);
          setGroups(Array.isArray(body.groups) ? body.groups : []);
          setFacts(body.facts ?? null);
        } else setDemosError('Não foi possível carregar os exemplos e comandos da Ajuda.');
      });
  };

  useEffect(() => {
    loadDemos();
    return () => {
      const current = audioRef.current;
      audioRef.current = null;
      current?.pause();
      setPlayingId(null);
      setLoadingId(null);
    };
  }, [game]);

  const togglePlay = (id: string) => {
    const demo = demos.find((d) => d.id === id);
    if (!demo || !demo.available) return;
    if (playingId === id || loadingId === id) {
      const current = audioRef.current;
      audioRef.current = null;
      current?.pause();
      setAudioErrorId(null);
      setPlayingId(null);
      setLoadingId(null);
      return;
    }
    audioRef.current?.pause();
    setAudioErrorId(null);
    // Só o áudio que ainda é o da vez pode avisar: parar ou trocar de exemplo não é falha
    const failed = (el: HTMLAudioElement) => {
      if (audioRef.current !== el) return;
      setLoadingId(null);
      setPlayingId(null);
      setAudioErrorId(id);
    };
    const activeVoiceId = state?.voice.active_voice_id || 'piper:pt_BR-faber-medium';
    const audioUrl = `/api/help/demos/${encodeURIComponent(id)}/audio?v=${encodeURIComponent(activeVoiceId)}`;
    const audio = new Audio(audioUrl);
    audio.volume = Math.max(0, Math.min(1, (state?.voice.volume ?? 100) / 100));
    audioRef.current = audio;
    audio.onplaying = () => {
      setLoadingId(null);
      setPlayingId(id);
    };
    audio.onended = () => {
      setLoadingId(null);
      setPlayingId(null);
    };
    audio.onerror = () => failed(audio);
    setLoadingId(id);
    setPlayingId(null);
    audio.play().catch(() => failed(audio));
  };

  const overlayNames = facts?.overlays ?? [];
  const overlayCount = overlayNames.length ? `${overlayNames.length} overlays` : 'overlays';
  const providerNames = facts ? joinNames(facts.providers, 'ou') : 'os provedores das Configurações';
  const freeProviders = facts ? joinNames(facts.free_providers, 'ou') : 'um provedor gratuito';
  const offlineVoices = facts ? joinNames(facts.offline_voices, 'ou') : 'uma das vozes';
  const intro = demos.find((d) => d.id === 'intro');
  const NO_VOICE = 'Sem voz configurada: escolha uma em Configurações > Voz e microfone.';

  const renderLoadError = () => (
    <div role="alert" className="panel-card p-4 flex flex-wrap items-center justify-between gap-2.5 text-[0.75rem]">
      <span style={{ color: 'var(--accent-bad)' }}>{demosError}</span>
      <button
        onClick={loadDemos}
        className="h-8 px-3 rounded-lg action-tile text-[0.71875rem] font-semibold text-app-primary"
      >
        Tentar de novo
      </button>
    </div>
  );

  // Os comandos ensinados, grupo a grupo: a frase e o que ela faz
  const renderGroups = (needsAi: boolean) => (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-2 text-[0.71875rem] text-app-secondary">
      {groups
        .filter((g) => g.needs_ai === needsAi)
        .map((g) => (
          <div key={g.id} className="panel-inset p-2.5 space-y-1">
            <strong className="text-app-primary">{g.title}</strong>
            <ul className="space-y-1">
              {g.examples.map((ex) => (
                <li key={ex.say}>
                  <span className="font-medium text-app-primary">“{ex.say}”</span>: {ex.does}
                </li>
              ))}
            </ul>
            {g.note && <p className="text-app-muted">{g.note}</p>}
          </div>
        ))}
    </div>
  );

  const renderDemoCards = (category: 'offline' | 'ai') => {
    const list = demos.filter((d) => d.category === category);
    if (demosError) return renderLoadError();
    return (
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {list.map((d) => {
          const active = playingId === d.id;
          return (
            <div key={d.id} className="panel-card p-4 flex flex-col gap-2">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <div className="text-[0.8125rem] font-semibold text-app-primary">{d.title}</div>
                  <div className="text-[0.6875rem] text-app-muted mt-0.5">{d.prompt}</div>
                </div>
                <button
                  onClick={() => togglePlay(d.id)}
                  disabled={!d.available}
                  title={d.available ? undefined : NO_VOICE}
                  className="h-8 px-3 rounded-lg text-[0.6875rem] font-semibold flex items-center gap-1.5 shrink-0 transition"
                  style={
                    active
                      ? { background: '#0ea5e9', color: '#fff' }
                      : {
                          background: 'var(--accent-sky-soft)',
                          color: 'var(--accent-sky)',
                          border: '1px solid var(--accent-sky-border)',
                        }
                  }
                >
                  {active || loadingId === d.id ? <Square className="w-3 h-3 fill-current" /> : <Play className="w-3 h-3 fill-current" />}
                  {active ? 'Parar' : loadingId === d.id ? 'Gerando...' : 'Ouvir'}
                </button>
              </div>
              {audioErrorId === d.id && (
                <div role="alert" className="text-[0.6875rem] font-medium" style={{ color: 'var(--accent-bad)' }}>
                  Não foi possível tocar este exemplo. Clique em Ouvir para tentar de novo.
                </div>
              )}
              {/* interface/ajuda-demonstracao-fala-real: o texto é o mesmo que o áudio fala */}
              <div className="panel-inset p-2.5 text-[0.71875rem] space-y-1">
                <div className="font-medium text-app-primary">“{d.text}”</div>
                <div className="text-app-muted text-[0.6875rem]">→ {d.effect}</div>
                {d.illustrative && (
                  <div className="text-app-muted text-[0.6875rem]">{facts?.ai_example_note}</div>
                )}
                {!d.available && <div className="text-app-muted text-[0.6875rem]">{NO_VOICE}</div>}
              </div>
            </div>
          );
        })}
      </div>
    );
  };

  return (
    <div className="min-h-full lg:h-full grid grid-cols-1 lg:grid-cols-12 gap-3.5 min-w-0">
      <aside className="lg:col-span-3 panel-card p-3.5 flex flex-col gap-2 shrink-0">
        <div className="px-1 pb-1">
          <div className="panel-label">Manual Interativo</div>
          <div className="text-[0.9375rem] font-semibold text-app-primary mt-0.5">
            Apex AI v{state?.version ?? '2.0.0'}
          </div>
        </div>

        <div className="flex flex-col gap-1.5">
          {SECTIONS.map((s) => {
            const active = section === s.id;
            return (
              <button
                key={s.id}
                onClick={() => setSection(s.id)}
                className="text-left px-3 py-2.5 rounded-xl border transition-all duration-150"
                style={
                  active
                    ? {
                        background: 'var(--accent-sky-soft)',
                        borderColor: 'var(--accent-sky-border)',
                        color: 'var(--accent-sky)',
                      }
                    : {
                        background: 'var(--bg-tile)',
                        borderColor: 'var(--border-app)',
                        color: 'var(--text-secondary)',
                      }
                }
              >
                <div className="text-[0.75rem] font-semibold">{s.label}</div>
                <div className="text-min text-app-muted mt-0.5">{s.sub}</div>
              </button>
            );
          })}
        </div>

        <div className="mt-auto pt-3 space-y-2 border-t border-app">
          <button
            onClick={onOpenWizard}
            className="w-full h-9 rounded-xl action-tile text-[0.71875rem] font-semibold flex items-center justify-center gap-1.5"
          >
            Configuração inicial (microfone, voz e IA)
          </button>
          <button
            onClick={onOpenVideo}
            className="w-full h-9 rounded-xl action-tile text-[0.71875rem] font-semibold flex items-center justify-center gap-1.5"
          >
            Assistir vídeo de novidades (v2)
          </button>
          <button
            onClick={onOpenTour}
            className="w-full h-9 rounded-xl action-tile text-[0.71875rem] font-semibold flex items-center justify-center gap-1.5"
          >
            Rever guia das novidades (v2)
          </button>
          <button
            onClick={onCheckUpdates}
            className="w-full h-9 rounded-xl action-tile text-[0.71875rem] font-semibold flex items-center justify-center gap-1.5"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Verificar Atualizações
          </button>

          <div
            className="rounded-xl border p-2.5 text-min space-y-0.5"
            style={
              state?.integrity.verified !== false
                ? {
                    background: 'var(--accent-good-soft)',
                    borderColor: 'var(--accent-good-border)',
                    color: 'var(--accent-good)',
                  }
                : {
                    background: 'var(--accent-bad-soft)',
                    borderColor: 'var(--accent-bad-border)',
                    color: 'var(--accent-bad)',
                  }
            }
          >
            <div className="font-semibold flex items-center gap-1">
              <ShieldCheck className="w-3.5 h-3.5" />
              {state?.integrity.verified !== false ? 'Integridade verificada' : 'Alerta de integridade'}
            </div>
            <div className="opacity-85">F1 abre a Ajuda, com a janela do Apex AI em foco.</div>
          </div>
        </div>
      </aside>

      <section className="lg:col-span-9 overflow-auto pr-1 space-y-3.5 pb-4">
        <div key={section} className="space-y-3.5 animate-view-enter">
          {section === 'overview' && (
            <>
              <div className="panel-card overflow-hidden relative">
                <img
                  src="/assets/branding/apex_ai_banner.png"
                  alt="Apex AI"
                  className="w-full h-40 object-cover"
                />
                <div className="absolute inset-0 bg-gradient-to-r from-[#090C10]/95 via-[#090C10]/88 to-[#090C10]/55 flex items-center px-6">
                  <div>
                    <div className="inline-flex items-center gap-1.5 text-min font-bold uppercase tracking-widest text-sky-300 mb-1">
                      <Volume2 className="w-3.5 h-3.5" /> Documentação Interativa
                    </div>
                    <h2 className="text-[1.3125rem] font-bold text-white">
                      Seu engenheiro de corrida nativo para {game}
                    </h2>
                    <p className="text-[0.75rem] text-slate-200 mt-1 max-w-xl">
                      Voz offline (Piper + Whisper), overlays transparentes, {boxByApp ? 'comandos' : 'conselho'} de box e
                      estratégia avançada com IA multi-provedor — tudo em um único app desktop.
                    </p>
                  </div>
                </div>
              </div>

              {demosError && renderLoadError()}
              {!!facts?.game_notes.length && (
                <div className="panel-card p-4 space-y-1.5 text-[0.75rem] text-app-secondary leading-relaxed">
                  {facts.game_notes.map((note) => (
                    <p key={note}>{note}</p>
                  ))}
                </div>
              )}
              <div className="panel-card p-4 flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  <span
                    className="w-10 h-10 rounded-xl border flex items-center justify-center"
                    style={{
                      background: 'var(--accent-sky-soft)',
                      borderColor: 'var(--accent-sky-border)',
                      color: 'var(--accent-sky)',
                    }}
                  >
                    <Headphones className="w-5 h-5" />
                  </span>
                  <div>
                    <div className="text-[0.8125rem] font-semibold text-app-primary">Teste o som do rádio agora</div>
                    <div className="text-[0.71875rem] text-app-muted">
                      {intro ? `“${intro.text}”` : 'A frase de teste, na voz e no estilo escolhidos.'}
                    </div>
                  </div>
                </div>
                <button
                  onClick={() => togglePlay('intro')}
                  disabled={!intro?.available}
                  title={intro ? (intro.available ? undefined : NO_VOICE) : 'Os exemplos ainda não foram carregados.'}
                  className="h-9 px-4 rounded-xl bg-sky-500 hover:bg-sky-400 text-white font-semibold text-[0.75rem] flex items-center gap-1.5 transition"
                >
                  {playingId === 'intro' || loadingId === 'intro' ? (
                    <Square className="w-3.5 h-3.5 fill-current" />
                  ) : (
                    <Play className="w-3.5 h-3.5 fill-current" />
                  )}
                  {playingId === 'intro' ? 'Parar' : loadingId === 'intro' ? 'Gerando...' : 'Ouvir o teste do rádio'}
                </button>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div className="panel-card p-4 space-y-1.5">
                  <div className="flex items-center gap-2 text-[0.8125rem] font-semibold" style={{ color: 'var(--accent-good)' }}>
                    <WifiOff className="w-4 h-4" /> Funciona 100% Offline (0 tokens)
                  </div>
                  <p className="text-[0.75rem] text-app-secondary leading-relaxed">
                    Piper TTS, Whisper STT local, Silero VAD, <strong>{overlayCount} nativos/OBS</strong>,{' '}
                    {boxByApp ? 'Auto-Fuel, alertas de bandeira, comandos de box/chat' : 'alertas de bandeira, conselho de box'}, <strong>reverter</strong>, controle de voz/volume e consultas factuais diretas não precisam de internet.
                  </p>
                </div>
                <div className="panel-card p-4 space-y-1.5">
                  <div className="flex items-center gap-2 text-[0.8125rem] font-semibold" style={{ color: 'var(--accent-warn)' }}>
                    <Cpu className="w-4 h-4" /> Com IA Multi-Provedor (Opcional)
                  </div>
                  <p className="text-[0.75rem] text-app-secondary leading-relaxed">
                    Cadastre uma ou mais chaves ({providerNames}) com prioridade e failover automático em Configurações para estratégia aberta, undercut, multiclasse, leitura de curvas e conversa livre.
                  </p>
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                <div className="panel-card p-3.5 space-y-1">
                  <div className="text-[0.78125rem] font-semibold text-app-primary">Dashboard All-in-One</div>
                  <p className="text-[0.71875rem] text-app-secondary leading-relaxed">
                    Painel completo para tela superior com classificação multiclasse, mapa 60 FPS, delta frente/trás, pneus, combustível e <strong>Temas &amp; Cores</strong> (incl. OLED Preto Puro e escala de fonte).
                  </p>
                </div>
                <div className="panel-card p-3.5 space-y-1">
                  <div className="text-[0.78125rem] font-semibold text-app-primary">Companion Mobile &amp; Modo Foco IA</div>
                  <p className="text-[0.71875rem] text-app-secondary leading-relaxed">
                    Acompanhe a corrida pelo celular/tablet na rede local protegido por <strong>PIN</strong>, ou use o <strong>Modo Foco IA</strong> com apenas a orbe animada e cards dinâmicos.
                  </p>
                </div>
                <div className="panel-card p-3.5 space-y-1">
                  <div className="text-[0.78125rem] font-semibold text-app-primary">
                    {hasCap(state, 'live_tires') ? 'Desgaste Medido de Pneus' : 'Desgaste Estimado de Pneus'}
                  </div>
                  <p className="text-[0.71875rem] text-app-secondary leading-relaxed">
                    {hasCap(state, 'live_tires') ? (
                      `O ${game} informa o desgaste de cada roda com o carro na pista, e o Apex mostra e fala esse número.`
                    ) : (
                      <>
                        A SDK oficial do iRacing só mede desgaste real ao parar no box; por isso o Apex calcula uma estimativa volta a volta (<code>~XX% est.</code>) pelo composto e queda de ritmo.
                      </>
                    )}
                  </p>
                </div>
              </div>
            </>
          )}

          {section === 'offline' && (
            <>
              <div className="panel-card p-4">
                <div className="panel-label" style={{ color: 'var(--accent-good)' }}>Sem IA · 100% Local</div>
                <h2 className="text-[1.125rem] font-semibold text-app-primary mt-0.5">
                  Exemplos que funcionam grátis e em milissegundos
                </h2>
                <p className="text-[0.75rem] text-app-muted mt-0.5">
                  Clique em “Ouvir” em qualquer card para escutar a frase que o engenheiro fala, no estilo escolhido
                  em Configurações.
                </p>
              </div>
              {renderDemoCards('offline')}

              <div className="panel-card p-4 space-y-2.5">
                <div className="text-[0.8125rem] font-semibold text-app-primary">Comandos rápidos de voz (0 tokens · &lt; 2 ms)</div>
                {demosError ? renderLoadError() : renderGroups(false)}
              </div>
            </>
          )}

          {section === 'ai' && (
            <>
              <div className="panel-card p-4 flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="panel-label" style={{ color: 'var(--accent-warn)' }}>Com IA (Multi-Provedor)</div>
                  <h2 className="text-[1.125rem] font-semibold text-app-primary mt-0.5">
                    Estratégia aberta, multiclasse, curvas e memória de rádio
                  </h2>
                  <p className="text-[0.75rem] text-app-muted mt-0.5">
                    {state?.ai.configured
                      ? `IA ativa · 1º ${state.ai.active_provider_label || state.ai.api_key_masked}${
                          (state.ai.configured_count ?? 1) > 1
                            ? ` (${state.ai.configured_count} provedores com failover)`
                            : ''
                        }`
                      : `Modo offline ativo — configure ao menos uma chave gratuita (${freeProviders}) nas Configurações.`}
                  </p>
                </div>
                <button
                  onClick={onOpenSettings}
                  className="h-9 px-3.5 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold text-[0.75rem] flex items-center gap-1.5 transition"
                >
                  <KeyRound className="w-3.5 h-3.5" />
                  {state?.ai.configured ? 'Gerenciar Provedores' : 'Configurar IA'}
                </button>
              </div>
              {renderDemoCards('ai')}
              {!demosError && renderGroups(true)}

              <div className="panel-card p-4 space-y-2">
                <div className="text-[0.8125rem] font-semibold text-app-primary">Como funciona o Multi-Provedor e Multiclasse</div>
                <p className="text-[0.75rem] text-app-secondary leading-relaxed">
                  <strong>{facts ? joinNames(facts.free_providers) : 'Alguns provedores'}</strong> têm plano gratuito que atende corridas. Se um provedor atingir cota (429) ou falhar, o Apex tenta automaticamente o próximo da sua lista de prioridade. Em corridas <strong>multiclasse</strong>, a IA recebe sua posição na classe, líder da classe, rivais da classe e tráfego físico separado.
                </p>
              </div>
            </>
          )}

          {section === 'voice_obs' && (
            <div className="space-y-3">
              <div className="panel-card p-4 space-y-2">
                <div className="flex items-center gap-2 text-[0.875rem] font-semibold text-app-primary">
                  <Mic className="w-4 h-4" style={{ color: 'var(--accent-sky)' }} />
                  Wake Word vs Push-to-Talk (Volante)
                </div>
                <p className="text-[0.75rem] text-app-secondary leading-relaxed">
                  Você pode falar dizendo <strong>“Apex”</strong> ou <strong>“Engenheiro”</strong>, ou gravar
                  qualquer botão/combinação do volante (via Raw Input / DirectInput / XInput, ex.: <strong>Botão 5</strong> ou <strong>RSB + A</strong>) em <em>Configurações → Gravar</em>.
                  No modo PTT o engenheiro captura ~560 ms antes do clique para nunca cortar o início da frase e responde ainda mais rápido.
                </p>
              </div>
              <div className="panel-card p-4 space-y-2">
                <div className="text-[0.875rem] font-semibold text-app-primary">
                  Groq Whisper Turbo vs Motor Offline (Piper + Whisper Local)
                </div>
                <p className="text-[0.75rem] text-app-secondary leading-relaxed">
                  Por padrão o Apex funciona 100% offline com <strong>Whisper base INT8</strong> + <strong>Silero VAD v6</strong> + <strong>Piper Neural pt-BR</strong>{facts ? ` (${joinNames(facts.offline_voices)})` : ''}.
                  Se você cadastrar uma chave da <strong>Groq</strong> e deixar ligado <strong>Entender mais rápido pela internet</strong> em Configurações → Voz e microfone, o reconhecimento de voz usa o modelo gratuito <code>whisper-large-v3-turbo</code> (~300 ms e precisão muito superior em termos de corrida em português) com fallback automático para o Whisper local se a internet oscilar.
                </p>
              </div>
              <div className="panel-card p-4 space-y-2">
                <div className="text-[0.875rem] font-semibold text-app-primary">
                  Overlays Nativos, Volante Real em Pedais e Volante &amp; OBS Studio
                </div>
                <p className="text-[0.75rem] text-app-secondary leading-relaxed">
                  Na aba <strong>Overlays &amp; OBS</strong>, você encontra <strong>{overlayCount}</strong>{overlayNames.length ? ` (${joinNames(overlayNames)})` : ''}; o Pedais e Volante detecta o modelo do seu volante. Para transmissões, adicione a URL local ou <em>Arquivo HTML Local</em> no OBS e use o <em>Modo Preview</em> para posicionar com o {game} fechado.
                </p>
              </div>
              <div className="panel-card p-4 space-y-2">
                <div className="text-[0.875rem] font-semibold text-app-primary">
                  Modo Economia (PCs com menos RAM)
                </div>
                <p className="text-[0.75rem] text-app-secondary leading-relaxed">
                  Em <em>Configurações → Aparência e desempenho</em>, ative o <strong>Modo Economia</strong> para reduzir o uso de memória RAM (desliga pré-carregamento do Whisper local quando desnecessário, pausa servidores OBS/Companion sem uso e reduz frequência secundária).
                </p>
              </div>
            </div>
          )}

          {section === 'quickstart' && (
            <div className="space-y-3">
              <div className="panel-card p-4 space-y-2.5">
                <h2 className="text-[1rem] font-semibold text-app-primary">Checklist de Primeiro Uso</h2>
                <button
                  onClick={onOpenWizard}
                  className="h-9 px-3 rounded-xl action-tile text-[0.71875rem] font-semibold"
                >
                  Abrir a configuração inicial passo a passo
                </button>
                {[
                  ...(facts?.game_notes ?? []),
                  `Abra Configurações e escolha seu microfone, saída de áudio e voz do engenheiro (${offlineVoices} sem internet).`,
                  'Opcional: grave um botão Push-to-Talk direto no seu volante em Configurações → Voz e microfone.',
                  `Opcional: cadastre uma chave gratuita (${freeProviders}); a da Groq também libera o Groq Whisper Turbo.`,
                  `Deixe o ${game} em Borderless Windowed para usar os ${overlayCount} transparentes no Monitor 1.`,
                  'Quer tela superior ou celular? Abra o Painel All-in-One (botão no topo) ou ative o Companion Mobile com PIN.',
                  facts
                    ? `Entre numa sessão (ou teste no modo demonstração) e diga “Apex, ${facts.first_question}”`
                    : 'Entre numa sessão (ou teste no modo demonstração) e faça uma pergunta ao engenheiro.',
                ].map((step, i) => (
                  <div key={i} className="flex items-start gap-2.5 text-[0.75rem] text-app-secondary">
                    <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" style={{ color: 'var(--accent-good)' }} />
                    <span>{step}</span>
                  </div>
                ))}
              </div>

              <div className="panel-card overflow-hidden grid grid-cols-1 md:grid-cols-12">
                <div className="md:col-span-5 h-48 md:h-auto">
                  <img
                    src="/assets/branding/banner_paddock47.jpg"
                    alt="Paddock 47"
                    className="w-full h-full object-cover"
                  />
                </div>
                <div className="md:col-span-7 p-5 flex flex-col justify-center gap-3">
                  <div className="panel-label" style={{ color: 'var(--accent-good)' }}>
                    Comunidade Oficial · Paddock 47
                  </div>
                  <h3 className="text-[1.125rem] font-bold text-app-primary">
                    Suporte, setups, clips e lobbies com a galera
                  </h3>
                  <p className="text-[0.75rem] text-app-secondary leading-relaxed">
                    Encontrou algum bug ou quer sugerir ideias para o Apex AI? Cole no nosso Discord brasileiro
                    de simulação!
                  </p>
                  <button
                    onClick={() => onOpenUrl('https://discord.gg/dFawEuKMbr')}
                    className="self-start h-9 px-4 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-semibold text-[0.75rem] flex items-center gap-2 transition"
                  >
                    <ExternalLink className="w-3.5 h-3.5" />
                    Entrar no Discord Paddock 47
                  </button>
                </div>
              </div>
            </div>
          )}

          {/* interface/atalhos-na-ajuda: a lista inteira, com onde cada atalho vale */}
          {section === 'shortcuts' && (
            <div className="panel-card p-5 space-y-3">
              <h3 className="text-[1.125rem] font-bold text-app-primary">Atalhos</h3>
              <p className="text-[0.75rem] text-app-secondary leading-relaxed">
                Os atalhos de teclado só funcionam com a janela do Apex AI em foco: com o {game} na frente, o
                teclado é do simulador. Na pista, fale com o engenheiro pela palavra de chamada ou pelo Push-to-Talk.
              </p>
              <table className="w-full text-left text-[0.75rem]">
                <thead>
                  <tr className="text-app-muted">
                    <th scope="col" className="py-1.5 pr-3 font-semibold">Atalho</th>
                    <th scope="col" className="py-1.5 pr-3 font-semibold">O que faz</th>
                    <th scope="col" className="py-1.5 font-semibold">Onde vale</th>
                  </tr>
                </thead>
                <tbody>
                  {SHORTCUTS.map((s) => (
                    <tr key={s.keys} className="border-t border-app align-top">
                      <td className="py-2 pr-3 font-semibold text-app-primary whitespace-nowrap">{s.keys}</td>
                      <td className="py-2 pr-3 text-app-secondary leading-relaxed">{s.does}</td>
                      <td
                        className="py-2 font-medium"
                        style={{ color: s.scope === 'window' ? 'var(--text-muted)' : 'var(--accent-good)' }}
                      >
                        {shortcutScopeLabel(s.scope, game)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </section>
    </div>
  );
};
