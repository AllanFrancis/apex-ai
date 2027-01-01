import React, { useState } from 'react';
import { EarOff, Info, RotateCcw } from 'lucide-react';
import {
  REPLAY_HINT,
  REPLAY_LABEL,
  discardLine,
  latestSystemNotice,
  requestRadioReplay,
  type DiscardLike,
} from '../config/radioFeed';

interface NoticeLike {
  text: string;
  time: string;
}

/** interface/ouvir-de-novo: botão da última fala do engenheiro, com a dica do pedido por voz. */
export const ReplayButton: React.FC<{ getPin?: () => string | undefined; disabled?: boolean }> = ({
  getPin,
  disabled = false,
}) => {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const replay = async () => {
    if (busy) return;
    setBusy(true);
    setError('');
    const result = await requestRadioReplay(getPin?.());
    setBusy(false);
    if (!result.ok) setError(result.error);
  };

  return (
    <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[0.65rem]">
      <button
        type="button"
        onClick={replay}
        disabled={busy || disabled}
        className="chip-btn inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md font-semibold disabled:opacity-45 disabled:cursor-not-allowed"
      >
        <RotateCcw className="w-3 h-3" />
        {REPLAY_LABEL}
      </button>
      <span className="text-app-muted">{REPLAY_HINT}</span>
      {error && (
        <span role="alert" className="font-semibold" style={{ color: 'var(--accent-bad)' }}>
          {error}
        </span>
      )}
    </div>
  );
};

/** interface/descarte-discreto-com-motivo: linha apagada com o que foi ouvido e por que não valeu. */
export const DiscardNote: React.FC<{ discard: DiscardLike | null | undefined; className?: string }> = ({
  discard,
  className = '',
}) => {
  const line = discardLine(discard);
  if (!line) return null;
  return (
    <div
      className={`flex items-center gap-1.5 text-[0.65rem] italic text-app-muted opacity-80 ${className}`}
      title={line}
      data-feed-discard={discard?.reason ?? ''}
    >
      <EarOff className="w-3 h-3 shrink-0" />
      <span className="truncate">{line}</span>
    </div>
  );
};

/** interface/aviso-de-sistema-fora-da-conversa: o aviso mais novo numa linha só; os anteriores ficam na dica. */
export const SystemNoticeLine: React.FC<{ notices: NoticeLike[] | null | undefined; className?: string }> = ({
  notices,
  className = '',
}) => {
  const latest = latestSystemNotice(notices);
  if (!latest) return null;
  const history = [...(notices ?? [])]
    .reverse()
    .map((n) => `${n.time} · ${n.text}`)
    .join('\n');
  return (
    <div
      className={`flex items-center gap-1.5 text-[0.65rem] text-app-muted ${className}`}
      title={history}
      data-feed-system
    >
      <Info className="w-3 h-3 shrink-0" />
      <span className="font-semibold tracking-wider uppercase shrink-0">Sistema</span>
      <span className="tabular shrink-0">{latest.time}</span>
      <span className="truncate">{latest.text}</span>
    </div>
  );
};
