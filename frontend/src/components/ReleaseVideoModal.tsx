import React from 'react';
import { Check, ExternalLink, Play, Video, X } from 'lucide-react';
import { RELEASE_VIDEO } from '../config/releaseVideo';

export const ReleaseVideoModal: React.FC<{
  open: boolean;
  onWatched: () => void;
  onOpenUrl: (url: string) => void;
}> = ({ open, onWatched, onOpenUrl }) => {
  if (!open) return null;

  const hasEmbed = Boolean(RELEASE_VIDEO.embedUrl);
  const ytUrl = RELEASE_VIDEO.youtubeUrl;

  return (
    <div
      className="fixed inset-0 z-50 bg-black/70 backdrop-blur-[2px] flex items-center justify-center p-4"
      onClick={onWatched}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="release-video-title"
        className="panel-card animate-modal-enter w-full max-w-[680px] max-h-[92vh] overflow-y-auto shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="p-4 sm:p-5 space-y-3.5">
          <div className="flex items-start justify-between gap-3">
            <div className="space-y-1 min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <span
                  className="px-2.5 py-0.5 rounded-full text-min font-bold tracking-wider border inline-flex items-center gap-1"
                  style={{
                    background: 'var(--accent-sky-soft)',
                    borderColor: 'var(--accent-sky-border)',
                    color: 'var(--accent-sky)',
                  }}
                >
                  <Video className="w-3 h-3" />
                  {RELEASE_VIDEO.badge}
                </span>
                <button
                  onClick={() => onOpenUrl(ytUrl)}
                  className="text-[0.6875rem] font-semibold hover:underline truncate max-w-[280px]"
                  style={{ color: 'var(--accent-sky)' }}
                  title={ytUrl}
                >
                  {ytUrl.replace(/^https?:\/\//, '')}
                </button>
              </div>
              <h3
                id="release-video-title"
                className="text-[1.0625rem] sm:text-[1.1875rem] font-bold text-app-primary leading-snug"
              >
                {RELEASE_VIDEO.title}
              </h3>
              <p className="text-[0.75rem] text-app-muted">{RELEASE_VIDEO.subtitle}</p>
            </div>
            <button
              onClick={onWatched}
              aria-label="Fechar vídeo"
              className="p-1.5 rounded-lg action-tile text-app-muted shrink-0"
            >
              <X className="w-4 h-4" />
            </button>
          </div>

          <div className="relative w-full aspect-video rounded-xl overflow-hidden border border-app bg-[#070a10]">
            {hasEmbed ? (
              <iframe
                src={RELEASE_VIDEO.embedUrl}
                title={RELEASE_VIDEO.title}
                className="w-full h-full border-0"
                referrerPolicy="strict-origin-when-cross-origin"
                allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
                allowFullScreen
              />
            ) : (
              <button
                onClick={() => onOpenUrl(ytUrl)}
                className="group relative w-full h-full block text-left"
                title="Abrir no YouTube"
              >
                <img
                  src="/assets/branding/apex_ai_banner.png"
                  alt={RELEASE_VIDEO.title}
                  className="w-full h-full object-cover opacity-80 group-hover:scale-[1.02] transition-transform duration-300"
                />
                <div className="absolute inset-0 bg-gradient-to-t from-black/75 via-black/15 to-transparent flex flex-col items-center justify-center p-4">
                  <span className="w-16 h-16 rounded-full bg-rose-600 group-hover:bg-rose-500 text-white flex items-center justify-center shadow-2xl transition-transform group-hover:scale-105">
                    <Play className="w-7 h-7 fill-white ml-1" />
                  </span>
                </div>
                <div className="absolute bottom-3 inset-x-0 flex justify-center px-3">
                  <span className="px-3 py-1 rounded-full bg-black/75 border border-white/15 text-[0.71875rem] font-semibold text-white backdrop-blur-sm">
                    Abrir vídeo de apresentação no canal @PerviousEight47
                  </span>
                </div>
              </button>
            )}
          </div>

          <p className="text-[0.75rem] text-app-secondary leading-relaxed">{RELEASE_VIDEO.description}</p>

          <div className="flex flex-wrap items-center justify-between gap-2.5 pt-1">
            <button
              onClick={() => onOpenUrl(ytUrl)}
              className="flex-1 min-w-[200px] h-10 px-4 rounded-xl bg-rose-600 hover:bg-rose-500 text-white font-semibold text-[0.78125rem] flex items-center justify-center gap-2 transition active:scale-[0.99]"
            >
              <ExternalLink className="w-4 h-4" />
              Assistir no YouTube
            </button>
            <button
              onClick={onWatched}
              className="h-10 px-5 rounded-xl bg-sky-500 hover:bg-sky-400 text-white font-semibold text-[0.78125rem] flex items-center justify-center gap-1.5 transition active:scale-[0.99]"
            >
              <Check className="w-4 h-4" />
              Já assisti
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
