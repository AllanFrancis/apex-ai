import React, { useEffect, useState } from 'react';
import { AlertTriangle, ExternalLink, X } from 'lucide-react';

interface CrashInfo {
  seq: number;
  timestamp: string;
  summary: string;
  location: string;
  issue_url: string;
  log_file: string | null;
}

/** Aviso de erro inesperado do app. `seq` vem no estado ao vivo; 0 quer dizer que não há aviso. */
export const CrashNotice: React.FC<{ seq: number; onOpenUrl: (url: string) => void }> = ({ seq, onOpenUrl }) => {
  const [crash, setCrash] = useState<CrashInfo | null>(null);

  useEffect(() => {
    if (seq === 0) {
      setCrash(null);
      return;
    }
    let alive = true;
    fetch('/api/crash')
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => alive && setCrash(data?.crash ?? null))
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [seq]);

  if (!crash) return null;

  const dismiss = () => {
    setCrash(null);
    fetch(`/api/crash/dismiss?seq=${crash.seq}`, { method: 'POST' }).catch(() => {});
  };

  return (
    <div
      role="alert"
      className="panel-card fixed z-40 right-4 bottom-24 w-[min(24rem,calc(100vw-2rem))] p-4 space-y-3"
      style={{ borderColor: 'var(--accent-warn-border)' }}
    >
      <div className="flex items-start gap-2.5">
        <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0" style={{ color: 'var(--accent-warn)' }} />
        <div className="min-w-0 flex-1 text-[0.75rem]">
          <div className="font-semibold text-app-primary">O Apex AI encontrou um erro</div>
          <div className="text-app-secondary mt-1 break-words line-clamp-4">{crash.summary}</div>
          <div className="text-app-muted mt-1 break-words">
            {crash.timestamp} · {crash.location}
            {crash.log_file && ` · logs/crashes/${crash.log_file}`}
          </div>
        </div>
        <button onClick={dismiss} aria-label="Fechar aviso de erro" className="p-1.5 rounded-lg action-tile text-app-muted">
          <X className="w-4 h-4" />
        </button>
      </div>
      <button
        onClick={() => onOpenUrl(crash.issue_url)}
        className="w-full h-9 rounded-xl action-tile text-[0.75rem] font-semibold flex items-center justify-center gap-2"
      >
        <ExternalLink className="w-3.5 h-3.5" />
        Relatar no GitHub (abre a issue preenchida)
      </button>
    </div>
  );
};
