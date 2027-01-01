import React, { useState } from 'react';
import { ExternalLink, X } from 'lucide-react';

const DISCORD_URL = 'https://discord.gg/dFawEuKMbr';

export const DiscordWelcomeModal: React.FC<{
  open: boolean;
  onClose: (dontShowAgain: boolean) => void;
  onOpenUrl: (url: string) => void;
}> = ({ open, onClose, onOpenUrl }) => {
  const [dontShow, setDontShow] = useState(false);
  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 bg-black/60 backdrop-blur-[2px] flex items-center justify-center p-4"
      onClick={() => onClose(dontShow)}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="discord-modal-title"
        className="panel-card animate-modal-enter w-full max-w-[540px] overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="relative h-52 overflow-hidden">
          <img
            src="/assets/branding/banner_paddock47.jpg"
            alt="Paddock 47"
            className="w-full h-full object-cover"
          />
          <button
            onClick={() => onClose(dontShow)}
            aria-label="Fechar"
            className="absolute top-3 right-3 p-1.5 rounded-lg bg-black/55 hover:bg-black/75 text-white transition"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 space-y-3.5">
          <div className="flex items-center justify-between gap-2 text-min">
            <span
              className="px-2.5 py-0.5 rounded-full font-bold tracking-wider border"
              style={{
                background: 'var(--accent-good-soft)',
                borderColor: 'var(--accent-good-border)',
                color: 'var(--accent-good)',
              }}
            >
              COMUNIDADE OFICIAL · PADDOCK 47
            </span>
            <button
              onClick={() => onOpenUrl(DISCORD_URL)}
              className="font-semibold hover:underline"
              style={{ color: 'var(--accent-good)' }}
              title={DISCORD_URL}
            >
              discord.gg/dFawEuKMbr
            </button>
          </div>

          <div>
            <h3 id="discord-modal-title" className="text-[1.1875rem] font-bold text-app-primary">
              Entre no nosso Discord de corridas!
            </h3>
            <p className="text-[0.78125rem] text-app-secondary mt-1 leading-relaxed">
              O Apex AI faz parte da comunidade brasileira Paddock 47. Cole lá para tirar dúvidas,
              acompanhar atualizações, trocar setups e correr junto no iRacing e outros simuladores.
            </p>
          </div>

          <div className="grid grid-cols-3 gap-2 text-[0.6875rem] font-semibold text-app-secondary">
            <div className="panel-inset py-2 px-2 text-center">Suporte & Novidades</div>
            <div className="panel-inset py-2 px-2 text-center">Setups & Telemetria</div>
            <div className="panel-inset py-2 px-2 text-center">Lobbies & Boxes</div>
          </div>

          <div className="flex items-center gap-2.5 pt-1">
            <button
              onClick={() => {
                onOpenUrl(DISCORD_URL);
                onClose(dontShow);
              }}
              className="flex-1 h-10 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-semibold text-[0.78125rem] flex items-center justify-center gap-2 transition"
            >
              <ExternalLink className="w-4 h-4" />
              Entrar no Discord — Paddock 47
            </button>
            <button
              onClick={() => onClose(dontShow)}
              className="h-10 px-4 rounded-xl action-tile text-[0.78125rem] font-semibold"
            >
              Continuar
            </button>
          </div>

          <label className="inline-flex items-center gap-2 text-[0.71875rem] text-app-muted cursor-pointer">
            <input
              type="checkbox"
              checked={dontShow}
              onChange={(e) => setDontShow(e.target.checked)}
              className="accent-emerald-500"
            />
            Não mostrar este convite novamente ao abrir
          </label>
        </div>
      </div>
    </div>
  );
};
