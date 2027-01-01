import React, { useEffect, useState } from 'react';
import { WifiOff } from 'lucide-react';
import { staleNotice } from '../config/voiceState';

/**
 * interface/dado-antigo-sem-conexao: sem conexão com o app, os dados da tela ficam sob um véu acinzentado
 * e uma faixa no topo diz de quando eles são. Não aparece antes do primeiro dado.
 */
export const StaleDataBanner: React.FC<{ wsConnected: boolean; lastDataAt: number | null }> = ({
  wsConnected,
  lastDataAt,
}) => {
  const [now, setNow] = useState(() => Date.now());
  const stale = !wsConnected && lastDataAt !== null;

  useEffect(() => {
    if (!stale) return;
    setNow(Date.now());
    const id = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, [stale]);

  const notice = staleNotice(wsConnected, lastDataAt, now);
  if (!notice) return null;
  return (
    <>
      <div
        aria-hidden
        data-stale-veil
        className="fixed inset-0 z-[55] pointer-events-none"
        style={{
          background: 'rgba(15, 23, 42, 0.38)',
          backdropFilter: 'grayscale(1)',
          WebkitBackdropFilter: 'grayscale(1)',
        }}
      />
      <div
        role="alert"
        className="fixed top-0 inset-x-0 z-[58] pointer-events-none px-3 py-1.5 flex flex-wrap items-center justify-center gap-x-2 gap-y-0.5 text-[0.9375rem] font-bold text-white text-center"
        style={{ background: '#be123c', paddingTop: 'max(0.375rem, env(safe-area-inset-top))' }}
      >
        <WifiOff className="w-4 h-4 shrink-0" />
        <span>{notice.title}</span>
        {/* interface/dado-antigo-sem-conexao: 0,9 rem ainda dá 12 px com o Tamanho da Fonte em 85% */}
        <span className="text-[0.9rem] font-semibold tabular">{notice.detail}</span>
      </div>
    </>
  );
};
