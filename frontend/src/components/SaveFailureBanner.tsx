import React from 'react';
import { AlertTriangle, RefreshCw, X } from 'lucide-react';
import type { SaveFailure } from '../config/uiGuards';

/**
 * Aviso do topo para a chamada que falhou em qualquer tela: diz o motivo e refaz o mesmo pedido.
 * `title` troca o começo da frase e `second` desce o aviso, para dois caberem ao mesmo tempo.
 */
export const SaveFailureBanner: React.FC<{
  failure: Pick<SaveFailure, 'message'> | null;
  onRetry: () => void;
  onDismiss: () => void;
  title?: string;
  second?: boolean;
}> = ({ failure, onRetry, onDismiss, title = 'A mudança não foi salva', second = false }) => {
  if (!failure) return null;
  return (
    <div
      role="alert"
      className={`fixed ${second ? 'top-16' : 'top-3'} left-1/2 -translate-x-1/2 z-[60] max-w-[92vw] px-3.5 py-2 rounded-xl border flex flex-wrap items-center gap-2.5 text-[0.75rem] font-medium shadow-lg`}
      style={{
        background: 'var(--bg-sticky)',
        borderColor: 'var(--accent-bad-border)',
        color: 'var(--accent-bad)',
      }}
    >
      <AlertTriangle className="w-4 h-4 shrink-0" />
      <span>
        {title}: {failure.message}
      </span>
      <button
        onClick={onRetry}
        className="h-7 px-2.5 rounded-lg action-tile text-[0.71875rem] font-semibold text-app-primary flex items-center gap-1"
      >
        <RefreshCw className="w-3 h-3" /> Tentar de novo
      </button>
      <button onClick={onDismiss} aria-label="Fechar aviso" className="h-7 px-1.5 rounded-lg chip-btn">
        <X className="w-3.5 h-3.5" />
      </button>
    </div>
  );
};
