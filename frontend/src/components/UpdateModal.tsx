import React, { useEffect, useState } from 'react';
import { CheckCircle2, Download, ExternalLink, RefreshCw, X } from 'lucide-react';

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
  can_install?: boolean;
}

interface InstallStatus {
  phase: 'idle' | 'running' | 'done' | 'error';
  stage: string;
  progress_pct: number | null;
  error: string | null;
}

export const UpdateModal: React.FC<{
  open: boolean;
  onClose: () => void;
  onOpenUrl: (url: string) => void;
}> = ({ open, onClose, onOpenUrl }) => {
  const [loading, setLoading] = useState(false);
  const [info, setInfo] = useState<UpdateInfo | null>(null);

  const [install, setInstall] = useState<InstallStatus | null>(null);
  const installing = install?.phase === 'running' || install?.phase === 'done';

  const startInstall = async () => {
    setInstall({ phase: 'running', stage: 'Iniciando...', progress_pct: null, error: null });
    try {
      const res = await fetch('/api/updates/install', {
        method: 'POST',
        headers: { 'X-Apex-Action': 'install-update' },
      });
      const data = await res.json();
      // 409: outra janela do app já começou; basta acompanhar
      if (!res.ok && res.status !== 409) throw new Error(data?.error);
    } catch (err) {
      const reason = err instanceof Error && err.message ? err.message : 'Não foi possível iniciar a atualização.';
      setInstall({ phase: 'error', stage: '', progress_pct: null, error: reason });
    }
  };

  useEffect(() => {
    if (install?.phase !== 'running') return;
    const timer = window.setInterval(() => {
      fetch('/api/updates/status')
        .then((r) => r.json())
        .then((s: InstallStatus) => s.phase !== 'idle' && setInstall(s))
        .catch(() => {});
    }, 500);
    return () => window.clearInterval(timer);
  }, [install?.phase]);

  const check = async () => {
    setLoading(true);
    try {
      const res = await fetch('/api/updates/check');
      const data = (await res.json()) as UpdateInfo;
      setInfo(data);
    } catch {
      setInfo({
        update_available: false,
        current_version: '2.0.0',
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
            <h3 id="update-modal-title" className="text-[1.0625rem] font-semibold text-app-primary mt-0.5">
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
          <div className="py-6 flex items-center justify-center gap-2 text-[0.8125rem] text-app-muted">
            <RefreshCw className="w-4 h-4 animate-spin" />
            Consultando GitHub Releases...
          </div>
        )}

        {!loading && info?.error && (
          <div
            className="p-3 rounded-xl border text-[0.75rem]"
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
            <div className="text-[0.78125rem]">
              <div className="font-semibold">Você já está na versão mais recente!</div>
              <div className="opacity-80">Versão instalada: v{info.current_version}</div>
            </div>
          </div>
        )}

        {!loading && info?.update_available && info.release && (
          <div className="space-y-3">
            <div className="panel-inset p-3 text-[0.78125rem]">
              <div className="font-semibold text-app-primary">{info.release.title}</div>
              <div className="text-app-muted mt-0.5 tabular">
                Atual: v{info.current_version} → Nova: v{info.release.version}
              </div>
            </div>
            <div className="panel-inset p-3 max-h-48 overflow-auto text-[0.71875rem] text-app-secondary whitespace-pre-line leading-relaxed">
              {info.release.changelog}
            </div>
            {info.can_install && !installing && (
              <button
                onClick={startInstall}
                className="w-full h-10 rounded-xl bg-sky-500 hover:bg-sky-400 text-slate-950 font-semibold text-[0.78125rem] flex items-center justify-center gap-2 transition"
              >
                <Download className="w-4 h-4" />
                {install?.phase === 'error' ? 'Tentar de novo' : 'Atualizar agora (o app fecha e reabre)'}
              </button>
            )}
            <button
              onClick={() => onOpenUrl(info.release!.release_url)}
              className={`w-full h-10 rounded-xl font-semibold text-[0.78125rem] flex items-center justify-center gap-2 transition ${
                info.can_install ? 'action-tile' : 'bg-sky-500 hover:bg-sky-400 text-slate-950'
              }`}
            >
              <ExternalLink className="w-4 h-4" />
              Abrir Release Oficial no GitHub
            </button>
          </div>
        )}

        {install?.phase === 'error' && (
          <div
            role="alert"
            className="p-3 rounded-xl border text-[0.75rem] break-words"
            style={{
              background: 'var(--accent-warn-soft)',
              borderColor: 'var(--accent-warn-border)',
              color: 'var(--accent-warn)',
            }}
          >
            Nada foi instalado. {install.error}
          </div>
        )}
        {installing && (
          <div className="panel-inset p-3 space-y-2 text-[0.75rem] text-app-secondary" role="status">
            <div>{install?.stage}</div>
            <progress
              className="w-full h-2"
              max={100}
              value={install?.progress_pct ?? undefined}
              aria-label="Andamento da atualização"
            />
          </div>
        )}

        <div className="flex justify-end gap-2 pt-1">
          <button
            onClick={check}
            disabled={loading || installing}
            className="h-9 px-3.5 rounded-xl action-tile text-[0.75rem] font-medium flex items-center gap-1.5"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            Verificar novamente
          </button>
          <button
            onClick={onClose}
            className="h-9 px-4 rounded-xl action-tile text-[0.75rem] font-semibold"
          >
            Fechar
          </button>
        </div>
      </div>
    </div>
  );
};
