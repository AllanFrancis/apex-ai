import React from 'react';
import {
  Activity,
  BarChart3,
  HelpCircle,
  Layers,
  ListOrdered,
  Moon,
  Settings,
  Sun,
} from 'lucide-react';
import type { TabId, ThemeMode } from '../types/telemetry';

const NAV_ITEMS: Array<{ id: TabId; label: string; icon: React.ComponentType<{ className?: string }> }> = [
  { id: 'pitwall', label: 'Pit Wall', icon: Activity },
  { id: 'grid', label: 'Grid & Mapa', icon: ListOrdered },
  { id: 'telemetry', label: 'Telemetria', icon: BarChart3 },
  { id: 'overlays', label: 'Overlays & OBS', icon: Layers },
  { id: 'help', label: 'Ajuda', icon: HelpCircle },
  { id: 'settings', label: 'Configurações', icon: Settings },
];

export const Sidebar: React.FC<{
  activeTab: TabId;
  onSelect: (tab: TabId) => void;
  aiConfigured: boolean;
  theme: ThemeMode;
  onToggleTheme: () => void;
}> = ({ activeTab, onSelect, aiConfigured, theme, onToggleTheme }) => {
  return (
    <aside className="w-[68px] shrink-0 h-full bg-app-chrome border-r border-app flex flex-col items-center py-3.5 select-none z-30">
      <button
        onClick={() => onSelect('pitwall')}
        title="Apex AI — Pit Wall"
        className="w-10 h-10 rounded-xl overflow-hidden mb-5 ring-1 ring-[var(--border-strong)] hover:ring-[var(--accent-sky)] transition-all duration-150"
      >
        <img
          src="/assets/branding/apex_ai_logo.png"
          alt="Apex AI"
          className="w-full h-full object-cover"
        />
      </button>

      <nav className="flex-1 flex flex-col gap-2 w-full px-2.5">
        {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
          const active = activeTab === id;
          return (
            <button
              key={id}
              onClick={() => onSelect(id)}
              title={label}
              aria-label={label}
              className="group relative h-11 rounded-xl flex items-center justify-center transition-all duration-150 active:scale-95"
              style={
                active
                  ? {
                      background: 'var(--accent-sky-soft)',
                      color: 'var(--accent-sky)',
                      boxShadow: 'inset 0 0 0 1px var(--accent-sky-border)',
                    }
                  : { color: 'var(--text-muted)' }
              }
            >
              {active && (
                <span
                  className="absolute -left-2.5 top-2.5 bottom-2.5 w-[3px] rounded-r transition-all"
                  style={{ background: 'var(--accent-sky)' }}
                />
              )}
              <Icon className="w-[18px] h-[18px] transition-colors group-hover:text-[var(--text-primary)]" />
              <span
                className="pointer-events-none opacity-0 translate-x-1 group-hover:opacity-100 group-hover:translate-x-0 group-hover:delay-300 transition-all duration-150 absolute left-[58px] z-50 px-2.5 py-1.5 rounded-lg text-[11px] font-medium whitespace-nowrap shadow-lg"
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
            className="pointer-events-none opacity-0 translate-x-1 group-hover:opacity-100 group-hover:translate-x-0 group-hover:delay-300 transition-all duration-150 absolute left-[52px] z-50 px-2.5 py-1.5 rounded-lg text-[11px] font-medium whitespace-nowrap shadow-lg"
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
          title={aiConfigured ? 'Gemini IA ativa' : 'Modo offline (sem chave Gemini)'}
          className="flex flex-col items-center gap-1"
        >
          <span
            className="w-2.5 h-2.5 rounded-full transition-colors"
            style={{
              background: aiConfigured ? 'var(--accent-good)' : 'var(--accent-warn)',
              boxShadow: aiConfigured ? '0 0 8px var(--accent-good-border)' : 'none',
            }}
          />
          <span className="text-[9px] font-semibold tracking-wider text-app-muted">
            {aiConfigured ? 'IA' : 'OFF'}
          </span>
        </div>
      </div>
    </aside>
  );
};
