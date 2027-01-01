import React, { useEffect, useState } from 'react';
import {
  ChevronLeft,
  ChevronRight,
  Gauge,
  LayoutGrid,
  Mic,
  Radio,
  Users,
  X,
} from 'lucide-react';

const TOUR_STEPS: Array<{
  title: string;
  subtitle: string;
  description: string;
  highlights: string[];
  icon: React.ComponentType<{ className?: string }>;
  accent: string;
}> = [
  {
    title: 'Bem-vindo ao novo Apex AI v2',
    subtitle: 'Interface nativa redesenhada',
    description:
      'Agora o painel roda em React nativo dentro do app desktop, com tema Escuro e Claro, transições suaves e layout adaptativo do notebook ao monitor de 27 polegadas.',
    highlights: [
      'Alterne entre Tema Escuro e Claro a qualquer hora no canto inferior da barra lateral.',
      'Em telas grandes (1920×1080+), o Pit Wall abre uma 4ª coluna com mapa ao vivo, vento e resumo da sessão.',
    ],
    icon: LayoutGrid,
    accent: 'var(--accent-sky)',
  },
  {
    title: 'Pit Wall focado no que importa',
    subtitle: 'Pneus ampliados + silhueta dinâmica',
    description:
      'O rádio ficou mais compacto para dar espaço aos dados críticos de pista: números de pneus maiores, barra de vida útil e silhueta que muda conforme o tipo do carro.',
    highlights: [
      'Silhuetas dedicadas para Fórmula, GT, Protótipo, Rally e Stock.',
      'Asas e para-choques mudam de cor para indicar integridade ou reparo pendente.',
    ],
    icon: Gauge,
    accent: 'var(--accent-good)',
  },
  {
    title: 'Orbe de Voz fixa + multi-vozes',
    subtitle: 'Sempre acessível em qualquer tela',
    description:
      'A barra inferior traz a orbe animada que reage ao seu microfone e à voz real do engenheiro, além de controles rápidos de troca de voz e volume.',
    highlights: [
      'Voz padrão Faber (offline), a mesma em alertas e respostas.',
      'Troque entre vozes offline (Piper) e online (Edge) ou ajuste o volume falando “aumenta o volume para 50%”.',
    ],
    icon: Mic,
    accent: 'var(--accent-sky)',
  },
  {
    title: 'Comandos mais seguros e inteligentes',
    subtitle: 'Controle de telas, chat livre e anti-ruído',
    description:
      'O Apex agora entende pausas maiores na fala, protege contra transcrições corrompidas e só envia mensagens no chat quando você pede explicitamente.',
    highlights: [
      'Diga “quero ver o mapa no programa”, “abre a telemetria” ou “manda boa noite no chat”.',
      'Dizer “quero entrar no box” não dispara macro de chat automática.',
    ],
    icon: Radio,
    accent: 'var(--accent-warn)',
  },
  {
    title: 'Comunidade Paddock 47 & Ajuda (F1)',
    subtitle: 'Suporte, setups e demos com som',
    description:
      'A nova aba Discord reúne todos os canais do Paddock 47, atalho direto para o YouTube e Issues no GitHub. Com a janela do Apex AI em foco, pressione F1 para abrir o manual com exemplos em áudio.',
    highlights: [
      'Você pode rever este guia das novidades quando quiser dentro da aba Ajuda.',
    ],
    icon: Users,
    accent: 'var(--accent-good)',
  },
];

export const WhatsNewTourModal: React.FC<{
  open: boolean;
  onFinish: () => void;
}> = ({ open, onFinish }) => {
  const [step, setStep] = useState(0);

  useEffect(() => {
    if (open) setStep(0);
  }, [open]);

  if (!open) return null;

  const cur = TOUR_STEPS[step];
  const Icon = cur.icon;
  const isLast = step === TOUR_STEPS.length - 1;
  const pct = ((step + 1) / TOUR_STEPS.length) * 100;

  return (
    <div
      className="fixed inset-0 z-50 bg-black/60 backdrop-blur-[2px] flex items-center justify-center p-4"
      onClick={onFinish}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="tour-modal-title"
        className="panel-card animate-modal-enter w-full max-w-[540px] p-5 space-y-4 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-3">
            <span
              className="w-10 h-10 rounded-xl border flex items-center justify-center shrink-0"
              style={{
                background: 'var(--bg-inset)',
                borderColor: 'var(--border-strong)',
                color: cur.accent,
              }}
            >
              <Icon className="w-5 h-5" />
            </span>
            <div>
              <div className="panel-label">
                Novidades da v2 · Passo {step + 1} de {TOUR_STEPS.length}
              </div>
              <h3 id="tour-modal-title" className="text-[1.125rem] font-bold text-app-primary leading-tight">
                {cur.title}
              </h3>
            </div>
          </div>
          <button
            onClick={onFinish}
            aria-label="Pular guia"
            className="p-1.5 rounded-lg action-tile text-app-muted"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="h-1.5 rounded-full overflow-hidden" style={{ background: 'var(--bg-hover)' }}>
          <div
            className="h-full rounded-full transition-all duration-300"
            style={{ width: `${pct}%`, background: cur.accent }}
          />
        </div>

        <div key={step} className="space-y-3 animate-view-enter">
          <div className="text-[0.75rem] font-semibold" style={{ color: cur.accent }}>
            {cur.subtitle}
          </div>
          <p className="text-[0.8125rem] text-app-secondary leading-relaxed">{cur.description}</p>
          <div className="space-y-2">
            {cur.highlights.map((h, i) => (
              <div key={i} className="panel-inset px-3 py-2 text-[0.75rem] text-app-primary leading-snug">
                {h}
              </div>
            ))}
          </div>
        </div>

        <div className="flex items-center justify-between gap-2 pt-2 border-t border-app">
          <button
            onClick={onFinish}
            className="h-9 px-3 rounded-lg text-[0.75rem] font-medium text-app-muted hover:text-app-primary transition"
          >
            Pular guia
          </button>

          <div className="flex items-center gap-2">
            <button
              onClick={() => setStep((s) => Math.max(0, s - 1))}
              disabled={step === 0}
              className="h-9 px-3 rounded-xl action-tile text-[0.75rem] font-semibold flex items-center gap-1 disabled:cursor-not-allowed"
            >
              <ChevronLeft className="w-4 h-4" /> Anterior
            </button>
            {isLast ? (
              <button
                onClick={onFinish}
                className="h-9 px-4 rounded-xl bg-sky-500 hover:bg-sky-400 text-white text-[0.75rem] font-semibold transition active:scale-95"
              >
                Começar a usar
              </button>
            ) : (
              <button
                onClick={() => setStep((s) => Math.min(TOUR_STEPS.length - 1, s + 1))}
                className="h-9 px-4 rounded-xl bg-sky-500 hover:bg-sky-400 text-white text-[0.75rem] font-semibold flex items-center gap-1 transition active:scale-95"
              >
                Próximo <ChevronRight className="w-4 h-4" />
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
