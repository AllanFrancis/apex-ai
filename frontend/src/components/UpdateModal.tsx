import React, { useEffect, useState } from 'react';
import { CheckCircle2, ExternalLink, RefreshCw, X } from 'lucide-react';

interface UpdateInfo {
  update_available: boolean;
  current_version: string;
  error?: string | null;
  release?: {
    version: string;
    title: string;
    changelog: string;
    release_url: string;
  } | null;
}

export const UpdateModal: React.FC<{
  open: boolean;
  onClose: () => void;
  onOpenUrl: (url: string) => void;
}> = ({ open, onClose, onOpenUrl }) => {
  const [loading, setLoading] = useState(false);
  const [info, setInfo] = useState<UpdateInfo | null>(null);

  const check = async () => {
    setLoading(true);
    try {
      const res = await fetch('/api/updates/check');
      const data = (await res.json()) as UpdateInfo;
      setInfo(data);
    } catch {
      setInfo({
        update_available: false,
        current_version: '1.2.0',
        error: 'Não foi possível consultar o GitHub Releases agora.',
      });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (open) check();
  }, [open]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 bg-black/55 backdrop-blur-[2px] flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="update-modal-title"
        className="panel-card animate-modal-enter w-full max-w-lg p-5 space-y-4"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3">
          <div>
            <div className="panel-label">Atualizações Oficiais</div>
            <h3 id="update-modal-title" className="text-[17px] font-semibold text-app-primary mt-0.5">
              Verificar nova versão do Apex AI
            </h3>
          </div>
          <button
            onClick={onClose}
            aria-label="Fechar"
            className="p-1.5 rounded-lg action-tile text-app-muted"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {loading && (
          <div className="py-6 flex items-center justify-center gap-2 text-[13px] text-app-muted">
            <RefreshCw className="w-4 h-4 animate-spin" />
            Consultando GitHub Releases...
          </div>
        )}

        {!loading && info?.error && (
          <div
            className="p-3 rounded-xl border text-[12px]"
            style={{
              background: 'var(--accent-warn-soft)',
              borderColor: 'var(--accent-warn-border)',
              color: 'var(--accent-warn)',
            }}
          >
            {info.error}
          </div>
        )}

        {!loading && info && !info.error && !info.update_available && (
          <div
            className="p-4 rounded-xl border flex items-center gap-3"
            style={{
              background: 'var(--accent-good-soft)',
              borderColor: 'var(--accent-good-border)',
              color: 'var(--accent-good)',
            }}
          >
            <CheckCircle2 className="w-5 h-5 shrink-0" />
            <div className="text-[12.5px]">
              <div className="font-semibold">Você já está na versão mais recente!</div>
              <div className="opacity-80">Versão instalada: v{info.current_version}</div>
            </div>
          </div>
        )}

        {!loading && info?.update_available && info.release && (
          <div className="space-y-3">
            <div className="panel-inset p-3 text-[12.5px]">
              <div className="font-semibold text-app-primary">{info.release.title}</div>
              <div className="text-app-muted mt-0.5 tabular">
                Atual: v{info.current_version} → Nova: v{info.release.version}
              </div>
            </div>
            <div className="panel-inset p-3 max-h-48 overflow-auto text-[11.5px] text-app-secondary whitespace-pre-line leading-relaxed">
              {info.release.changelog}
            </div>
            <button
              onClick={() => onOpenUrl(info.release!.release_url)}
              className="w-full h-10 rounded-xl bg-sky-500 hover:bg-sky-400 text-slate-950 font-semibold text-[12.5px] flex items-center justify-center gap-2 transition"
            >
              <ExternalLink className="w-4 h-4" />
              Abrir Release Oficial no GitHub
            </button>
          </div>
        )}

        <div className="flex justify-end gap-2 pt-1">
          <button
            onClick={check}
            disabled={loading}
            className="h-9 px-3.5 rounded-xl action-tile text-[12px] font-medium flex items-center gap-1.5"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            Verificar novamente
          </button>
          <button
            onClick={onClose}
            className="h-9 px-4 rounded-xl action-tile text-[12px] font-semibold"
          >
            Fechar
          </button>
        </div>
      </div>
    </div>
  );
};
