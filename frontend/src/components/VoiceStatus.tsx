import React from 'react';
import { AlertTriangle } from 'lucide-react';
import {
  VOICE_PHASE_TONES,
  VOICE_TONE_STYLES,
  voiceCaption,
  voicePhaseLabel,
  voicePhaseOf,
  type VoiceLike,
} from '../config/voiceState';
import { lastSpokenAnnouncement, type FeedRow } from '../config/radioFeed';

interface FeedLike {
  kind: string;
  text: string;
}

/** A fase da voz com o rótulo e a cor do mapa único; é a mesma etiqueta em todas as telas. */
export const VoicePhaseChip: React.FC<{ voice: VoiceLike | null | undefined; className?: string }> = ({
  voice,
  className = 'px-2 py-0.5 rounded-full text-min font-bold border shrink-0 whitespace-nowrap',
}) => (
  <span className={className} style={VOICE_TONE_STYLES[VOICE_PHASE_TONES[voicePhaseOf(voice)]]} data-voice-phase={voicePhaseOf(voice)}>
    {voicePhaseLabel(voice)}
  </span>
);

/** Legenda da voz: problema do microfone em cor de erro, ou a frase ouvida com a resposta, ou a dica. */
export const VoiceCaptionText: React.FC<{
  voice: VoiceLike | null | undefined;
  feed: FeedLike[] | null | undefined;
  simConnected?: boolean;
  game?: string;
  className?: string;
  errorClassName?: string;
}> = ({ voice, feed, simConnected = true, game, className = 'text-xs text-app-secondary', errorClassName }) => {
  const caption = voiceCaption(voice, feed, simConnected, game);
  if (caption.isError) {
    return (
      <span
        role="alert"
        title={caption.text}
        className={`${errorClassName ?? className} font-semibold`}
        style={{ color: 'var(--accent-bad)' }}
      >
        <AlertTriangle className="w-3.5 h-3.5 inline-block mr-1 -mt-0.5" />
        {caption.text}
      </span>
    );
  }
  return (
    <span className={className} title={caption.heard ? `“${caption.heard}” ${caption.text}` : caption.text}>
      {caption.heard && <span className="text-app-muted">“{caption.heard}”{caption.text ? ' · ' : ''}</span>}
      {caption.text}
    </span>
  );
};

/** Faixa de voz das telas que não têm rádio próprio (All-in-One e painel do celular): fase e legenda. */
export const VoiceStatusStrip: React.FC<{
  voice: VoiceLike | null | undefined;
  feed: FeedLike[] | null | undefined;
  simConnected?: boolean;
  game?: string;
  className?: string;
}> = ({ voice, feed, simConnected = true, game, className = '' }) => (
  <div className={`flex flex-wrap items-center gap-x-2 gap-y-1 min-w-0 ${className}`} data-voice-strip>
    <VoicePhaseChip voice={voice} />
    {/* O problema quebra em várias linhas para o "o que fazer" caber inteiro; a legenda comum fica numa linha só */}
    <VoiceCaptionText
      voice={voice}
      feed={feed}
      simConnected={simConnected}
      game={game}
      className="text-xs min-w-0 flex-1 truncate"
      errorClassName="text-xs min-w-0 basis-full whitespace-normal break-words leading-snug"
    />
  </div>
);

/**
 * interface/leitor-de-tela-voz-e-chaves: a fase da voz e a última fala, ditas pelo leitor de tela.
 * Ficam fora da vista e em regiões separadas, para a troca de fase não repetir a fala.
 */
export const VoiceAnnouncer: React.FC<{
  voice: VoiceLike | null | undefined;
  feed: FeedRow[] | null | undefined;
}> = ({ voice, feed }) => (
  <div className="visually-hidden" data-voice-announcer>
    <div role="status" aria-live="polite" aria-atomic="true">
      {voicePhaseLabel(voice)}
    </div>
    <div aria-live="polite" aria-atomic="true">
      {lastSpokenAnnouncement(feed)}
    </div>
  </div>
);
