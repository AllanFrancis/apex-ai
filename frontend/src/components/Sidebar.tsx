import React, { useState } from 'react';
import {
  Activity,
  Award,
  BarChart3,
  HelpCircle,
  Layers,
  ListOrdered,
  Moon,
  Settings,
  Sun,
} from 'lucide-react';
import type { TabId, ThemeMode } from '../types/telemetry';

const DiscordIcon: React.FC<{ className?: string }> = ({ className }) => (
  <svg viewBox="0 0 24 24" fill="currentColor" className={className} aria-hidden="true">
    <path d="M20.317 4.37a19.79 19.79 0 0 0-4.885-1.515.074.074 0 0 0-.079.037c-.21.375-.444.864-.608 1.25a18.27 18.27 0 0 0-5.487 0 12.64 12.64 0 0 0-.617-1.25.077.077 0 0 0-.079-.037A19.736 19.736 0 0 0 3.677 4.37a.07.07 0 0 0-.032.027C.533 9.046-.32 13.58.099 18.057a.082.082 0 0 0 .031.057 19.9 19.9 0 0 0 5.993 3.03.078.078 0 0 0 .084-.028c.462-.63.874-1.295 1.226-1.994a.076.076 0 0 0-.041-.106 13.107 13.107 0 0 1-1.872-.892.077.077 0 0 1-.008-.128 10.2 10.2 0 0 0 .372-.292.074.074 0 0 1 .077-.01c3.928 1.793 8.18 1.793 12.062 0a.074.074 0 0 1 .078.01c.12.098.246.198.373.292a.077.077 0 0 1-.006.127 12.299 12.299 0 0 1-1.873.892.077.077 0 0 0-.041.107c.36.698.772 1.362 1.225 1.993a.076.076 0 0 0 .084.028 19.839 19.839 0 0 0 6.002-3.03.077.077 0 0 0 .032-.054c.5-5.177-.838-9.674-3.549-13.66a.061.061 0 0 0-.031-.028zM8.02 15.33c-1.183 0-2.157-1.085-2.157-2.419 0-1.333.956-2.419 2.157-2.419 1.21 0 2.176 1.096 2.157 2.42 0 1.333-.956 2.418-2.157 2.418zm7.975 0c-1.183 0-2.157-1.085-2.157-2.419 0-1.333.955-2.419 2.157-2.419 1.21 0 2.176 1.096 2.157 2.42 0 1.333-.946 2.418-2.157 2.418z" />
  </svg>
);

const NAV_ITEMS: Array<{ id: TabId; label: string; icon: React.ComponentType<{ className?: string }> }> = [
  { id: 'pitwall', label: 'Pit Wall', icon: Activity },
  { id: 'grid', label: 'Grid & Mapa', icon: ListOrdered },
  { id: 'telemetry', label: 'Telemetria', icon: BarChart3 },
  { id: 'overlays', label: 'Overlays & OBS', icon: Layers },
  { id: 'discord', label: 'Discord · Paddock 47', icon: DiscordIcon },
  { id: 'help', label: 'Ajuda', icon: HelpCircle },
  { id: 'settings', label: 'Configurações', icon: Settings },
  { id: 'credits', label: 'Créditos', icon: Award },
];

/** interface/barra-lateral-com-nome: o nome aparece também para quem chega pelo teclado. */
const FOCUS_TIP = 'group-focus-visible:opacity-100 group-focus-visible:translate-x-0';

export const Sidebar: React.FC<{
  activeTab: TabId;
  onSelect: (tab: TabId) => void;
  aiConfigured: boolean;
  theme: ThemeMode;
  onToggleTheme: () => void;
}> = ({ activeTab, onSelect, aiConfigured, theme, onToggleTheme }) => {
  const [dismissedTip, setDismissedTip] = useState<string | null>(null);
  return (
    <aside className="w-[68px] shrink-0 h-full bg-app-chrome border-r border-app flex flex-col items-center py-3.5 select-none z-30">
      <button
        onClick={() => onSelect('pitwall')}
        title="Apex AI — Pit Wall"
        aria-label="Apex AI — Pit Wall"
        className="group relative w-10 h-10 rounded-xl mb-4 ring-1 ring-[var(--border-strong)] hover:ring-[var(--accent-sky)] transition-all duration-150"
      >
        <img
          src="/assets/branding/apex_ai_logo.png"
          alt=""
          className="w-full h-full object-cover rounded-xl"
        />
        <span
          className={`pointer-events-none opacity-0 translate-x-1 group-hover:opacity-100 group-hover:translate-x-0 group-hover:delay-300 transition-all duration-150 absolute left-[52px] top-1.5 z-50 px-2.5 py-1.5 rounded-lg text-[0.6875rem] font-medium whitespace-nowrap shadow-lg ${FOCUS_TIP}`}
          style={{
            background: 'var(--bg-surface)',
            color: 'var(--text-primary)',
            border: '1px solid var(--border-strong)',
          }}
        >
          Pit Wall
        </span>
      </button>

      <nav className="flex-1 flex flex-col gap-1.5 w-full px-2.5">
        {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
          const active = activeTab === id;
          const isDiscord = id === 'discord';
          return (
            <button
              key={id}
              onClick={() => {
                setDismissedTip(id);
                onSelect(id);
              }}
              onMouseLeave={() => {
                if (dismissedTip === id) setDismissedTip(null);
              }}
              title={label}
              aria-label={label}
              className="group relative h-10 rounded-xl flex items-center justify-center transition-all duration-150 active:scale-95"
              style={
                active
                  ? {
                      background: isDiscord ? 'var(--accent-good-soft)' : 'var(--accent-sky-soft)',
                      color: isDiscord ? 'var(--accent-good)' : 'var(--accent-sky)',
                      boxShadow: `inset 0 0 0 1px ${isDiscord ? 'var(--accent-good-border)' : 'var(--accent-sky-border)'}`,
                    }
                  : { color: 'var(--text-muted)' }
              }
            >
              {active && (
                <span
                  className="absolute -left-2.5 top-2 bottom-2 w-[3px] rounded-r transition-all"
                  style={{ background: isDiscord ? 'var(--accent-good)' : 'var(--accent-sky)' }}
                />
              )}
              <Icon className="w-[18px] h-[18px] transition-colors group-hover:text-[var(--text-primary)]" />
              <span
                className={`pointer-events-none opacity-0 translate-x-1 transition-all duration-150 absolute left-[58px] z-50 px-2.5 py-1.5 rounded-lg text-[0.6875rem] font-medium whitespace-nowrap shadow-lg ${
                  dismissedTip === id ? '' : 'group-hover:opacity-100 group-hover:translate-x-0 group-hover:delay-300'
                } ${FOCUS_TIP}`}
                style={{
                  background: 'var(--bg-surface)',
                  color: 'var(--text-primary)',
                  border: '1px solid var(--border-strong)',
                }}
              >
                {label}
              </span>
            </button>
          );
        })}
      </nav>

      <div className="flex flex-col items-center gap-3 pt-2">
        <button
          onClick={onToggleTheme}
          title={theme === 'dark' ? 'Mudar para Tema Claro' : 'Mudar para Tema Escuro'}
          aria-label={theme === 'dark' ? 'Mudar para Tema Claro' : 'Mudar para Tema Escuro'}
          className="group relative w-10 h-10 rounded-xl flex items-center justify-center action-tile"
        >
          {theme === 'dark' ? (
            <Sun className="w-[17px] h-[17px] text-amber-400" />
          ) : (
            <Moon className="w-[17px] h-[17px] text-slate-600" />
          )}
          <span
            className={`pointer-events-none opacity-0 translate-x-1 group-hover:opacity-100 group-hover:translate-x-0 group-hover:delay-300 transition-all duration-150 absolute left-[52px] z-50 px-2.5 py-1.5 rounded-lg text-[0.6875rem] font-medium whitespace-nowrap shadow-lg ${FOCUS_TIP}`}
            style={{
              background: 'var(--bg-surface)',
              color: 'var(--text-primary)',
              border: '1px solid var(--border-strong)',
            }}
          >
            {theme === 'dark' ? 'Tema Claro' : 'Tema Escuro'}
          </span>
        </button>

        <div
          title={aiConfigured ? 'IA ativa' : 'Sem IA (nenhum provedor configurado): respostas locais'}
          className="flex flex-col items-center gap-1"
        >
          <span
            className="w-2.5 h-2.5 rounded-full transition-colors"
            style={{
              background: aiConfigured ? 'var(--accent-good)' : 'var(--accent-warn)',
              boxShadow: aiConfigured ? '0 0 8px var(--accent-good-border)' : 'none',
            }}
          />
          <span className="text-min font-semibold text-app-muted whitespace-nowrap">
            {aiConfigured ? 'IA' : 'SEM IA'}
          </span>
        </div>
      </div>
    </aside>
  );
};
