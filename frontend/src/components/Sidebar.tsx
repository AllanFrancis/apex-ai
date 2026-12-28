import React from 'react';
import {
  Activity,
  BarChart3,
  HelpCircle,
  Layers,
  ListOrdered,
  Settings,
} from 'lucide-react';
import type { TabId } from '../types/telemetry';

const NAV_ITEMS: Array<{ id: TabId; label: string; icon: React.ComponentType<{ className?: string }> }> = [
  { id: 'pitwall', label: 'Pit Wall', icon: Activity },
  { id: 'grid', label: 'Grid & Mapa', icon: ListOrdered },
  { id: 'telemetry', label: 'Telemetria', icon: BarChart3 },
  { id: 'overlays', label: 'Overlays & OBS', icon: Layers },
  { id: 'help', label: 'Ajuda', icon: HelpCircle },
  { id: 'settings', label: 'Config', icon: Settings },
];

export const Sidebar: React.FC<{
  activeTab: TabId;
  onSelect: (tab: TabId) => void;
  aiConfigured: boolean;
}> = ({ activeTab, onSelect, aiConfigured }) => {
  return (
    <aside className="w-[68px] shrink-0 h-full bg-[#0C1016] border-r border-white/[0.06] flex flex-col items-center py-3 select-none">
      <button
        onClick={() => onSelect('pitwall')}
        title="Apex AI — Pit Wall"
        className="w-10 h-10 rounded-xl overflow-hidden mb-5 ring-1 ring-white/10 hover:ring-sky-400/50 transition"
      >
        <img
          src="/assets/branding/apex_ai_logo.png"
          alt="Apex AI"
          className="w-full h-full object-cover"
        />
      </button>

      <nav className="flex-1 flex flex-col gap-1.5 w-full px-2">
        {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
          const active = activeTab === id;
          return (
            <button
              key={id}
              onClick={() => onSelect(id)}
              title={label}
              aria-label={label}
              className={`group relative h-11 rounded-xl flex items-center justify-center transition ${
                active
                  ? 'bg-sky-500/15 text-sky-300 ring-1 ring-sky-400/30'
                  : 'text-slate-400 hover:text-slate-100 hover:bg-white/[0.04]'
              }`}
            >
              {active && (
                <span className="absolute -left-2 top-2.5 bottom-2.5 w-[3px] rounded-r bg-sky-400" />
              )}
              <Icon className="w-[18px] h-[18px]" />
              <span className="pointer-events-none opacity-0 group-hover:opacity-100 transition absolute left-[58px] z-50 px-2.5 py-1 rounded-md bg-[#18202c] border border-white/10 text-[11px] font-medium text-slate-100 whitespace-nowrap shadow-xl">
                {label}
              </span>
            </button>
          );
        })}
      </nav>

      <div
        title={aiConfigured ? 'Gemini IA ativa' : 'Modo offline (sem chave Gemini)'}
        className="mt-2 flex flex-col items-center gap-1"
      >
        <span
          className={`w-2.5 h-2.5 rounded-full ${
            aiConfigured ? 'bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.7)]' : 'bg-amber-400'
          }`}
        />
        <span className="text-[9px] font-semibold tracking-wider text-slate-500">
          {aiConfigured ? 'IA' : 'OFF'}
        </span>
      </div>
    </aside>
  );
};
