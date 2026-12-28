import React, { useState } from 'react';
import {
  Bell,
  Camera,
  Check,
  Copy,
  ExternalLink,
  Film,
  Headphones,
  Radio,
  ShieldCheck,
  Users,
  Wrench,
  Youtube,
  Bug,
} from 'lucide-react';

const DISCORD_URL = 'https://discord.gg/dFawEuKMbr';
const YOUTUBE_URL = 'https://www.youtube.com/@PerviousEight47';
const ISSUES_URL = 'https://github.com/ErikPervious/apex-ai/issues';

const CHANNELS = [
  { icon: Bell, name: '#avisos', desc: 'Novidades diárias de automobilismo e atualizações do Apex AI.' },
  { icon: Radio, name: '#lives', desc: 'Alertas dos vídeos e transmissões ao vivo de @PerviousEight47.' },
  { icon: Camera, name: '#cockpits', desc: 'Mostre seu volante, monitor, rig e setup para a comunidade.' },
  { icon: Film, name: '#clips', desc: 'Ultrapassagens, disputas limpas, salvadas e highlights.' },
  { icon: Wrench, name: '#setups', desc: 'Dúvidas de acerto, FFB, pedais e telemetria compartilhada.' },
  { icon: Users, name: '#lobbies', desc: 'Encontre pilotos para correr junto no iRacing, AC, F1 e AMS2.' },
  { icon: Headphones, name: '5 Boxes de Voz', desc: 'Salas de voz em 128 kbps para corridas e treinos em equipe.' },
  { icon: ShieldCheck, name: '#denuncias', desc: 'Canal privado por ticket com moderação ativa e ambiente limpo.' },
];

export const DiscordView: React.FC<{
  onOpenUrl: (url: string) => void;
}> = ({ onOpenUrl }) => {
  const [copied, setCopied] = useState(false);

  const copyInvite = async () => {
    try {
      await navigator.clipboard.writeText(DISCORD_URL);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      // Clipboard indisponivel
    }
  };

  return (
    <div className="h-full overflow-auto space-y-3.5 pr-1 pb-4">
      {/* Hero Banner */}
      <section className="panel-card overflow-hidden grid grid-cols-1 lg:grid-cols-12">
        <div className="lg:col-span-5 h-52 lg:h-auto relative">
          <img
            src="/assets/branding/banner_paddock47.jpg"
            alt="Paddock 47 — Comunidade no Discord"
            className="w-full h-full object-cover"
          />
        </div>
        <div className="lg:col-span-7 p-5 lg:p-6 flex flex-col justify-center gap-3.5">
          <div className="flex flex-wrap items-center gap-2">
            <span
              className="px-2.5 py-0.5 rounded-full text-[10px] font-bold tracking-wider border"
              style={{
                background: 'var(--accent-good-soft)',
                borderColor: 'var(--accent-good-border)',
                color: 'var(--accent-good)',
              }}
            >
              COMUNIDADE OFICIAL · PADDOCK 47
            </span>
            <span className="text-[11px] font-semibold tabular" style={{ color: 'var(--accent-good)' }}>
              discord.gg/dFawEuKMbr
            </span>
          </div>

          <div>
            <h2 className="text-[22px] font-bold text-app-primary leading-tight">
              Ponto de encontro nos bastidores das pistas
            </h2>
            <p className="text-[12.5px] text-app-secondary mt-1.5 leading-relaxed max-w-2xl">
              O Apex AI nasceu junto com o Paddock 47, a comunidade brasileira de @PerviousEight47 para
              quem curte acelerar em simuladores (iRacing, F1, Assetto Corsa, AMS2) e jogos arcade —
              volante, controle ou teclado.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5 pt-1">
            <button
              onClick={() => onOpenUrl(DISCORD_URL)}
              className="h-10 px-4 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-semibold text-[12.5px] flex items-center gap-2 transition active:scale-95"
            >
              <ExternalLink className="w-4 h-4" />
              Entrar no Discord Paddock 47
            </button>

            <button
              onClick={copyInvite}
              className="h-10 px-3.5 rounded-xl action-tile font-semibold text-[12px] flex items-center gap-1.5"
            >
              {copied ? <Check className="w-4 h-4" style={{ color: 'var(--accent-good)' }} /> : <Copy className="w-4 h-4" />}
              {copied ? 'Convite copiado!' : 'Copiar convite'}
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-app text-[11.5px]">
            <button
              onClick={() => onOpenUrl(YOUTUBE_URL)}
              className="chip-btn px-3 py-1.5 rounded-lg font-medium flex items-center gap-1.5"
            >
              <Youtube className="w-3.5 h-3.5 text-rose-500" />
              Canal @PerviousEight47
            </button>
            <button
              onClick={() => onOpenUrl(ISSUES_URL)}
              className="chip-btn px-3 py-1.5 rounded-lg font-medium flex items-center gap-1.5"
            >
              <Bug className="w-3.5 h-3.5" style={{ color: 'var(--accent-sky)' }} />
              Sugerir melhorias / Issues
            </button>
          </div>
        </div>
      </section>

      {/* Grade de canais */}
      <section className="space-y-2.5">
        <div className="px-0.5">
          <div className="panel-label">O que você encontra no servidor</div>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {CHANNELS.map(({ icon: Icon, name, desc }) => (
            <div key={name} className="panel-card p-3.5 flex flex-col gap-1.5">
              <div className="flex items-center gap-2">
                <span
                  className="w-7 h-7 rounded-lg border flex items-center justify-center shrink-0"
                  style={{
                    background: 'var(--accent-good-soft)',
                    borderColor: 'var(--accent-good-border)',
                    color: 'var(--accent-good)',
                  }}
                >
                  <Icon className="w-3.5 h-3.5" />
                </span>
                <span className="text-[12.5px] font-semibold text-app-primary truncate">{name}</span>
              </div>
              <p className="text-[11.5px] text-app-muted leading-snug">{desc}</p>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
};
