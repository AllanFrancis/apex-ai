import React, { useMemo, useState } from 'react';
import {
  Award,
  Bug,
  CheckCircle2,
  Clock,
  Code2,
  Cpu,
  ExternalLink,
  Layers,
  Lightbulb,
  MessageSquarePlus,
  ShieldCheck,
  Users,
  Wrench,
} from 'lucide-react';

const DISCORD_URL = 'https://discord.gg/dFawEuKMbr';
const ISSUES_URL = 'https://github.com/ErikPervious/apex-ai/issues';

type ContributionCategory = 'idea' | 'bug' | 'fix';
type ContributionStatus = 'implemented' | 'planned';
type FilterMode = 'all' | 'ideas' | 'bugs' | 'planned';

interface ContributionItem {
  id: string;
  category: ContributionCategory;
  status: ContributionStatus;
  title: string;
  description: string;
  versionTag?: string;
}

interface Contributor {
  id: string;
  initials: string;
  name: string;
  origin: string;
  accent: 'sky' | 'good' | 'warn';
  contributions: ContributionItem[];
}

const CONTRIBUTORS: Contributor[] = [
  {
    id: 'fernando-neto',
    initials: 'FN',
    name: 'Fernando Neto',
    origin: 'Comunidade · Piloto iRacing',
    accent: 'good',
    contributions: [
      {
        id: 'fn-fuel-calc',
        category: 'bug',
        status: 'implemented',
        title: 'Cálculo oficial de combustível até o fim',
        description:
          'Identificou cálculo incorreto de combustível na v1 estável; reescrito com regra do líder em corridas por tempo, desconto da fração de volta (LapDistPct), respeito a DriverCarMaxFuelPct e descarte de voltas em bandeira amarela/apresentação.',
        versionTag: 'v2.0',
      },
      {
        id: 'fn-sprint-autonomy',
        category: 'bug',
        status: 'implemented',
        title: 'Autonomia em corridas sprint sem pit',
        description:
          'Reportou alerta indevido de combustível insuficiente em corridas sem abastecimento; adicionada margem direta de voltas e resposta instantânea offline/IA.',
        versionTag: 'v2.0',
      },
      {
        id: 'fn-cooldown-silence',
        category: 'bug',
        status: 'implemented',
        title: 'Silêncio na volta de resfriamento',
        description:
          'Reportou avisos contínuos após a bandeirada final; alertas proativos, coaching de curvas e auto-fuel agora silenciam automaticamente no CoolDown/Checkered.',
        versionTag: 'v2.0',
      },
      {
        id: 'fn-tts-pronunciation',
        category: 'bug',
        status: 'implemented',
        title: 'Pronúncia pt-BR no sintetizador de voz',
        description:
          'Reportou palavras pronunciadas incorretamente (como "posição"); criada camada de normalização fonética pt-BR antes da síntese TTS.',
        versionTag: 'v2.0',
      },
      {
        id: 'fn-free-chat',
        category: 'idea',
        status: 'implemented',
        title: 'Conversa livre e curiosidades na pista',
        description:
          'Sugeriu liberar perguntas descontraídas sobre pista, circuito e temas gerais durante corridas longas, mantendo zero alucinação nos dados de telemetria.',
        versionTag: 'v2.0',
      },
      {
        id: 'fn-dashboard-aio',
        category: 'idea',
        status: 'implemented',
        title: 'Dashboard All-in-One para tela superior',
        description:
          'Compartilhou referência (All-in-One Overtake.gg) com relógio do PC, tempo corrente/previsto, carro à frente/atrás ao vivo e painel completo de combustível para uso no monitor superior.',
        versionTag: 'v2.0',
      },
      {
        id: 'fn-multiclass-grid',
        category: 'bug',
        status: 'implemented',
        title: 'IA multiclasse, grid na volta 0 e GAP real no Qualify',
        description:
          'Reportou falta de posição na classe em corridas multiclasse, grid atrasando mais de 1 volta para aparecer e GAP incorreto em Open Qualify; corrigidos telemetria, contexto da IA e serialização dos overlays.',
        versionTag: 'v2.0.2',
      },
      {
        id: 'fn-visual-overlays-aio',
        category: 'idea',
        status: 'implemented',
        title: 'Redesign visual dos Overlays multiclasse, mapa 60 FPS e Dashboard AIO',
        description:
          'Enviou comparativo detalhado do cockpit com sugestões de separação visual por categoria nos overlays, mapa fluido desde a 1ª volta e visual mais limpo/legível no Dashboard AIO.',
        versionTag: 'v2.1',
      },
    ],
  },
  {
    id: 'derikdasb',
    initials: 'DD',
    name: '@derikdasb',
    origin: 'Inscrito · YouTube',
    accent: 'sky',
    contributions: [
      {
        id: 'dd-wind-overlay',
        category: 'idea',
        status: 'planned',
        title: 'Overlay de direção e força do vento',
        description:
          'Sugeriu nos comentários do YouTube um overlay dedicado mostrando direção e intensidade do vento em tempo real (Issue #3).',
        versionTag: 'Issue #3',
      },
    ],
  },
  {
    id: 'thiago-trindade',
    initials: 'TT',
    name: 'Thiago Trindade',
    origin: 'Inscrito · YouTube (@thiago.trindade) & Discord',
    accent: 'sky',
    contributions: [
      {
        id: 'tt-kaspersky-inno',
        category: 'bug',
        status: 'implemented',
        title: 'Falso positivo no Kaspersky e migração para Inno Setup 6',
        description:
          'Reportou o bloqueio heurístico (HEUR:Trojan.Win32.Generic) no Kaspersky Plus e validou a nova build nativa em Inno Setup 6 (0/60 no VirusTotal) com metadados PE oficiais e pacote portátil.',
        versionTag: 'v2.0.1',
      },
    ],
  },
  {
    id: 'gamer-darm',
    initials: 'GD',
    name: 'gamer_darm',
    origin: 'Comunidade · Discord',
    accent: 'good',
    contributions: [
      {
        id: 'gd-stt-ahead-behind',
        category: 'bug',
        status: 'implemented',
        title: 'Reconhecimento de voz e distinção frente vs. trás',
        description:
          'Sugeriu melhorar a precisão do entendimento das palavras do piloto e diferenciar perguntas sobre o carro à frente vs. detrás; atendido com Groq Whisper opcional, correções fonéticas PT-BR/PT-PT e roteamento separado.',
        versionTag: 'v2.0.2',
      },
      {
        id: 'gd-tire-wear-est',
        category: 'idea',
        status: 'implemented',
        title: 'Desgaste estimado de pneus volta a volta',
        description:
          'Reportou que o desgaste só atualizava ao ir ao box (limitação da SDK oficial do iRacing); adicionada estimativa dinâmica por voltas e ritmo do stint com indicação visual clara.',
        versionTag: 'v2.0.2',
      },
      {
        id: 'gd-gap-overlay',
        category: 'idea',
        status: 'implemented',
        title: 'Overlay dedicado de delta frente & trás',
        description:
          'Sugeriu um overlay compacto exibindo o delta em tempo real para o carro da frente e o carro de trás.',
        versionTag: 'v2.1',
      },
    ],
  },
  {
    id: 'carlos-meca',
    initials: 'CM',
    name: '@Carlos-MECA',
    origin: 'Inscrito · YouTube',
    accent: 'sky',
    contributions: [
      {
        id: 'cm-backup-restore',
        category: 'idea',
        status: 'planned',
        title: 'Backup e restauração de histórico de corridas e configurações',
        description:
          'Sugeriu nos comentários do YouTube proteger e permitir backup do histórico de voltas e estatísticas entre atualizações de versão (Issue #5).',
        versionTag: 'Issue #5',
      },
    ],
  },
  {
    id: 'aluisio-cabrall',
    initials: 'AC',
    name: '@AluisioCabrall',
    origin: 'Inscrito · YouTube',
    accent: 'sky',
    contributions: [
      {
        id: 'ac-start-with-windows',
        category: 'idea',
        status: 'planned',
        title: 'Iniciar automaticamente com o Windows',
        description:
          'Sugeriu nos comentários do YouTube adicionar a opção de iniciar o Apex AI junto com o Windows (Issue #6).',
        versionTag: 'Issue #6',
      },
    ],
  },
  {
    id: 'paddock-47',
    initials: 'P47',
    name: 'Comunidade Paddock 47 & Pilotos Beta',
    origin: 'Discord & YouTube',
    accent: 'warn',
    contributions: [
      {
        id: 'p47-chat-pos',
        category: 'bug',
        status: 'implemented',
        title: 'Chat livre vs. macro de pit e posição em tempo real',
        description:
          'Relatos da versão estável que originaram a blindagem do chat livre (sem disparar "Pitting in/out"), atualização imediata de posição sem esperar cruzar a linha e eliminação de atraso nos gaps.',
        versionTag: 'v2.0',
      },
      {
        id: 'p47-v2-modes',
        category: 'idea',
        status: 'implemented',
        title: 'Modo Foco IA, Companion Mobile e Overlays OBS',
        description:
          'Sugestões de uso em segunda tela, celular/tablet e transmissões ao vivo que deram forma à interface v2.',
        versionTag: 'v2.0',
      },
      {
        id: 'p47-app-themes',
        category: 'idea',
        status: 'planned',
        title: 'Temas e designs alternativos para o Apex AI',
        description:
          'Expansão do sistema de temas e paletas personalizáveis (estreado na janela Painel All-in-One) para toda a interface principal do Apex AI.',
        versionTag: 'No radar',
      },
    ],
  },
];

interface TechCredit {
  title: string;
  detail: string;
  icon: React.ComponentType<{ className?: string }>;
  accent: 'sky' | 'good' | 'warn';
}

const TECH_CREDITS: TechCredit[] = [
  {
    title: 'Idealização & Desenvolvimento',
    detail: 'Erick (@PerviousEight47) · Comunidade Paddock 47 · Licença MIT',
    icon: Award,
    accent: 'good',
  },
  {
    title: 'Logos de Marcas de Carros',
    detail: 'bo2-official-overlays (fixfactory / benofficial2)',
    icon: Layers,
    accent: 'sky',
  },
  {
    title: 'Voz Local & Reconhecimento',
    detail: 'Piper TTS · Faster-Whisper · Silero VAD',
    icon: Cpu,
    accent: 'good',
  },
  {
    title: 'Telemetria iRacing',
    detail: 'pyirsdk (iRacing SDK oficial)',
    icon: Wrench,
    accent: 'warn',
  },
  {
    title: 'Telemetria Le Mans Ultimate',
    detail: 'Memória compartilhada oficial da Studio 397 · estruturas de TinyPedal/pyLMUSharedMemory (MIT)',
    icon: Wrench,
    accent: 'warn',
  },
  {
    title: 'Interface & Tipografia',
    detail: 'React + Vite + Tailwind CSS · Google Sans (SIL OFL) · Lucide Icons',
    icon: Code2,
    accent: 'sky',
  },
  {
    title: 'Engine Multi-Provedor IA',
    detail: 'Google Gemini · Groq · OpenRouter · OpenAI · xAI · Ollama',
    icon: Users,
    accent: 'warn',
  },
];

function accentStyles(accent: 'sky' | 'good' | 'warn') {
  if (accent === 'good') {
    return {
      bg: 'var(--accent-good-soft)',
      border: 'var(--accent-good-border)',
      color: 'var(--accent-good)',
    };
  }
  if (accent === 'warn') {
    return {
      bg: 'var(--accent-warn-soft)',
      border: 'var(--accent-warn-border)',
      color: 'var(--accent-warn)',
    };
  }
  return {
    bg: 'var(--accent-sky-soft)',
    border: 'var(--accent-sky-border)',
    color: 'var(--accent-sky)',
  };
}

function categoryMeta(category: ContributionCategory) {
  if (category === 'bug') {
    return {
      label: 'Bug encontrado',
      icon: Bug,
      bg: 'var(--accent-bad-soft)',
      border: 'var(--accent-bad-border)',
      color: 'var(--accent-bad)',
    };
  }
  if (category === 'fix') {
    return {
      label: 'Correção',
      icon: Wrench,
      bg: 'var(--accent-good-soft)',
      border: 'var(--accent-good-border)',
      color: 'var(--accent-good)',
    };
  }
  return {
    label: 'Ideia',
    icon: Lightbulb,
    bg: 'var(--accent-sky-soft)',
    border: 'var(--accent-sky-border)',
    color: 'var(--accent-sky)',
  };
}

export const CreditsView: React.FC<{
  onOpenUrl: (url: string) => void;
}> = ({ onOpenUrl }) => {
  const [filter, setFilter] = useState<FilterMode>('all');

  const stats = useMemo(() => {
    const allItems = CONTRIBUTORS.flatMap((c) => c.contributions);
    return {
      contributors: CONTRIBUTORS.length,
      total: allItems.length,
      ideas: allItems.filter((i) => i.category === 'idea').length,
      bugs: allItems.filter((i) => i.category === 'bug' || i.category === 'fix').length,
      planned: allItems.filter((i) => i.status === 'planned').length,
    };
  }, []);

  const filteredContributors = useMemo(() => {
    return CONTRIBUTORS.map((contributor) => {
      const items = contributor.contributions.filter((item) => {
        if (filter === 'all') return true;
        if (filter === 'ideas') return item.category === 'idea';
        if (filter === 'bugs') return item.category === 'bug' || item.category === 'fix';
        return item.status === 'planned';
      });
      return { ...contributor, contributions: items };
    }).filter((contributor) => contributor.contributions.length > 0);
  }, [filter]);

  const filterOptions: Array<{ id: FilterMode; label: string; count: number }> = [
    { id: 'all', label: 'Todos', count: stats.total },
    { id: 'ideas', label: 'Ideias', count: stats.ideas },
    { id: 'bugs', label: 'Bugs & Correções', count: stats.bugs },
    { id: 'planned', label: 'No Radar', count: stats.planned },
  ];

  const [leftColumn, rightColumn] = useMemo(() => {
    const left: Contributor[] = [];
    const right: Contributor[] = [];
    let leftWeight = 0;
    let rightWeight = 0;
    for (const contributor of filteredContributors) {
      const weight = contributor.contributions.length + 1;
      if (leftWeight <= rightWeight) {
        left.push(contributor);
        leftWeight += weight;
      } else {
        right.push(contributor);
        rightWeight += weight;
      }
    }
    return [left, right];
  }, [filteredContributors]);

  const renderContributorCard = (contributor: Contributor) => {
    const avatar = accentStyles(contributor.accent);
    return (
      <article key={contributor.id} className="panel-card p-4 space-y-3">
        <header className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <div
              className="w-10 h-10 rounded-xl border flex items-center justify-center font-bold text-[0.78125rem] shrink-0"
              style={{
                background: avatar.bg,
                borderColor: avatar.border,
                color: avatar.color,
              }}
            >
              {contributor.initials}
            </div>
            <div className="min-w-0">
              <h3 className="text-[0.875rem] font-bold text-app-primary truncate">{contributor.name}</h3>
              <p className="text-[0.71875rem] text-app-muted truncate">{contributor.origin}</p>
            </div>
          </div>
          <span
            className="px-2.5 py-1 rounded-full text-min font-semibold border shrink-0 tabular"
            style={{
              background: 'var(--bg-inset)',
              borderColor: 'var(--border-app)',
              color: 'var(--text-secondary)',
            }}
          >
            {contributor.contributions.length}{' '}
            {contributor.contributions.length === 1 ? 'registro' : 'registros'}
          </span>
        </header>

        <div className="space-y-2">
          {contributor.contributions.map((item) => {
            const cat = categoryMeta(item.category);
            const CatIcon = cat.icon;
            const isPlanned = item.status === 'planned';
            return (
              <div key={item.id} className="panel-inset p-3 space-y-1.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span
                      className="px-2 py-0.5 rounded-md text-min font-bold border inline-flex items-center gap-1"
                      style={{
                        background: cat.bg,
                        borderColor: cat.border,
                        color: cat.color,
                      }}
                    >
                      <CatIcon className="w-3 h-3" />
                      {cat.label}
                    </span>
                    {item.versionTag && (
                      <span
                        className="px-2 py-0.5 rounded-md text-min font-semibold border"
                        style={{
                          background: 'var(--bg-surface)',
                          borderColor: 'var(--border-app)',
                          color: 'var(--text-muted)',
                        }}
                      >
                        {item.versionTag}
                      </span>
                    )}
                  </div>

                  <span
                    className="px-2 py-0.5 rounded-full text-min font-bold border inline-flex items-center gap-1"
                    style={
                      isPlanned
                        ? {
                            background: 'var(--accent-warn-soft)',
                            borderColor: 'var(--accent-warn-border)',
                            color: 'var(--accent-warn)',
                          }
                        : {
                            background: 'var(--accent-good-soft)',
                            borderColor: 'var(--accent-good-border)',
                            color: 'var(--accent-good)',
                          }
                    }
                  >
                    {isPlanned ? (
                      <Clock className="w-3 h-3" />
                    ) : (
                      <CheckCircle2 className="w-3 h-3" />
                    )}
                    {isPlanned ? 'Planejado' : 'Implementado'}
                  </span>
                </div>

                <div className="text-[0.78125rem] font-semibold text-app-primary leading-snug">
                  {item.title}
                </div>
                <p className="text-[0.71875rem] text-app-secondary leading-relaxed">
                  {item.description}
                </p>
              </div>
            );
          })}
        </div>
      </article>
    );
  };

  return (
    <div className="h-full overflow-auto space-y-3.5 pr-1 pb-4">
      <section className="panel-card p-5 space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-start lg:justify-between gap-4">
          <div className="space-y-2 max-w-3xl">
            <div className="flex flex-wrap items-center gap-2">
              <span
                className="px-2.5 py-0.5 rounded-full text-min font-bold tracking-wider border inline-flex items-center gap-1.5"
                style={{
                  background: 'var(--accent-good-soft)',
                  borderColor: 'var(--accent-good-border)',
                  color: 'var(--accent-good)',
                }}
              >
                <Award className="w-3 h-3" />
                COMUNIDADE & RECONHECIMENTO · APEX AI
              </span>
            </div>

            <h2 className="text-[1.375rem] font-bold text-app-primary leading-tight">
              Créditos — Ideias, Bugs & Correções
            </h2>
            <p className="text-[0.78125rem] text-app-secondary leading-relaxed">
              O Apex AI evolui com testes de pista, relatos reais de bugs e sugestões práticas da comunidade{' '}
              <strong className="text-app-primary">Paddock 47</strong> e dos inscritos do canal{' '}
              <strong className="text-app-primary">@PerviousEight47</strong>. Aqui ficam registrados todos
              que ajudam a melhorar o engenheiro corrida após corrida.
            </p>
          </div>

          <div className="grid grid-cols-3 gap-2.5 shrink-0 w-full sm:w-auto">
            <div className="panel-inset px-3.5 py-2.5 min-w-[96px]">
              <div className="text-min font-semibold uppercase tracking-wider text-app-muted">
                Contribuidores
              </div>
              <div className="text-[1.25rem] font-bold tabular text-app-primary leading-tight mt-0.5">
                {stats.contributors}
              </div>
            </div>
            <div className="panel-inset px-3.5 py-2.5 min-w-[96px]">
              <div className="text-min font-semibold uppercase tracking-wider text-app-muted">
                Ideias
              </div>
              <div
                className="text-[1.25rem] font-bold tabular leading-tight mt-0.5"
                style={{ color: 'var(--accent-sky)' }}
              >
                {stats.ideas}
              </div>
            </div>
            <div className="panel-inset px-3.5 py-2.5 min-w-[96px]">
              <div className="text-min font-semibold uppercase tracking-wider text-app-muted">
                Bugs & Fix
              </div>
              <div
                className="text-[1.25rem] font-bold tabular leading-tight mt-0.5"
                style={{ color: 'var(--accent-good)' }}
              >
                {stats.bugs}
              </div>
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-app">
          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={() => onOpenUrl(DISCORD_URL)}
              className="h-9 px-3.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-semibold text-[0.75rem] flex items-center gap-2 transition active:scale-95"
            >
              <ExternalLink className="w-3.5 h-3.5" />
              Entrar no Discord Paddock 47
            </button>
            <button
              onClick={() => onOpenUrl(ISSUES_URL)}
              className="h-9 px-3.5 rounded-xl action-tile font-semibold text-[0.75rem] flex items-center gap-2"
            >
              <MessageSquarePlus className="w-3.5 h-3.5" style={{ color: 'var(--accent-sky)' }} />
              Sugerir ideia / Reportar bug
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Filtrar contribuições">
            {filterOptions.map((opt) => {
              const active = filter === opt.id;
              return (
                <button
                  key={opt.id}
                  onClick={() => setFilter(opt.id)}
                  aria-pressed={active}
                  className="px-2.5 py-1.5 rounded-lg text-[0.71875rem] font-semibold border transition-all duration-150 inline-flex items-center gap-1.5 active:scale-95"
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
                  <span>{opt.label}</span>
                  <span
                    className="px-1.5 py-0.2 rounded-full text-min tabular"
                    style={{
                      background: active ? 'var(--bg-surface)' : 'var(--bg-inset)',
                      color: active ? 'var(--accent-sky)' : 'var(--text-muted)',
                    }}
                  >
                    {opt.count}
                  </span>
                </button>
              );
            })}
          </div>
        </div>
      </section>

      <aside
        role="note"
        aria-label="Aviso de privacidade e remoção de créditos"
        className="rounded-xl border px-4 py-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
        style={{
          background: 'var(--accent-warn-soft)',
          borderColor: 'var(--accent-warn-border)',
        }}
      >
        <div className="flex items-start gap-3 min-w-0">
          <span
            className="w-9 h-9 rounded-lg border flex items-center justify-center shrink-0 mt-0.5"
            style={{
              background: 'var(--bg-surface)',
              borderColor: 'var(--accent-warn-border)',
              color: 'var(--accent-warn)',
            }}
          >
            <ShieldCheck className="w-4 h-4" />
          </span>
          <div className="min-w-0 space-y-0.5">
            <h3
              className="text-[0.8125rem] font-bold leading-snug"
              style={{ color: 'var(--accent-warn)' }}
            >
              Privacidade — Não quer seu nome ou @ exibido aqui?
            </h3>
            <p className="text-[0.75rem] text-app-secondary leading-relaxed">
              Se você é inscrito ou piloto citado nos créditos e prefere não aparecer no Apex AI,
              basta solicitar a remoção no grupo do Discord{' '}
              <strong className="text-app-primary">Paddock 47</strong> apresentando uma comprovação
              simples de autoria (como enviar mensagem pela mesma conta usada no feedback ou um print
              logado da conta do YouTube/Discord).
            </p>
          </div>
        </div>

        <button
          onClick={() => onOpenUrl(DISCORD_URL)}
          className="h-9 px-3.5 rounded-xl border font-semibold text-[0.75rem] flex items-center justify-center gap-2 shrink-0 transition active:scale-95 hover:brightness-110"
          style={{
            background: 'var(--bg-surface)',
            borderColor: 'var(--accent-warn-border)',
            color: 'var(--accent-warn)',
          }}
        >
          <ExternalLink className="w-3.5 h-3.5" />
          Solicitar remoção no Discord
        </button>
      </aside>

      <section className="space-y-2.5">
        <div className="px-0.5 flex items-center justify-between gap-2">
          <div className="panel-label">Contribuidores da Comunidade</div>
          <div className="text-[0.6875rem] text-app-muted tabular">
            Exibindo {filteredContributors.reduce((acc, c) => acc + c.contributions.length, 0)} de {stats.total}{' '}
            registros
          </div>
        </div>

        <div className="grid grid-cols-1 xl:grid-cols-2 gap-3.5 items-start">
          <div className="space-y-3.5">{leftColumn.map(renderContributorCard)}</div>
          {rightColumn.length > 0 && (
            <div className="space-y-3.5">{rightColumn.map(renderContributorCard)}</div>
          )}
        </div>
      </section>

      <section className="panel-card p-4 space-y-3">
        <div className="px-0.5">
          <div className="panel-label">Créditos Técnicos & Open Source</div>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
          {TECH_CREDITS.map(({ title, detail, icon: Icon, accent }) => {
            const st = accentStyles(accent);
            return (
              <div key={title} className="panel-inset p-3 flex items-start gap-2.5">
                <span
                  className="w-8 h-8 rounded-lg border flex items-center justify-center shrink-0 mt-0.5"
                  style={{
                    background: st.bg,
                    borderColor: st.border,
                    color: st.color,
                  }}
                >
                  <Icon className="w-4 h-4" />
                </span>
                <div className="min-w-0">
                  <div className="text-[0.75rem] font-semibold text-app-primary leading-snug">{title}</div>
                  <div className="text-[0.6875rem] text-app-muted leading-snug mt-0.5">{detail}</div>
                </div>
              </div>
            );
          })}
        </div>
      </section>
    </div>
  );
};
