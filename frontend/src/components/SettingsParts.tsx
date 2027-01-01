import React, { useEffect, useState } from 'react';
import { ChevronDown, RotateCcw } from 'lucide-react';
import { SETTINGS_PANEL_ID, SETTINGS_TABS, settingsTabDomId, type SettingsTabId } from '../config/settingsSections';
import { tabKeyTarget } from '../config/uiGuards';

/** Prazo para o segundo clique que confirma o "Restaurar padrão". */
export const RESTORE_CONFIRM_MS = 4000;

/** Abas por assunto das Configurações (interface/configuracoes-por-assunto). */
export const SettingsTabs: React.FC<{ active: SettingsTabId; onChange: (tab: SettingsTabId) => void }> = ({
  active,
  onChange,
}) => (
  <div role="tablist" aria-label="Assuntos das configurações" className="flex flex-wrap gap-1 p-1 rounded-xl panel-inset">
    {SETTINGS_TABS.map((tab, index) => (
      <button
        key={tab.id}
        type="button"
        role="tab"
        id={settingsTabDomId(tab.id)}
        aria-selected={active === tab.id}
        aria-controls={SETTINGS_PANEL_ID}
        // interface/leitor-de-tela-voz-e-chaves: só a aba ativa entra na ordem do Tab; as setas trocam de aba
        tabIndex={active === tab.id ? 0 : -1}
        onKeyDown={(e) => {
          const target = tabKeyTarget(index, e.key, SETTINGS_TABS.length);
          if (target === null) return;
          e.preventDefault();
          onChange(SETTINGS_TABS[target].id);
          document.getElementById(settingsTabDomId(SETTINGS_TABS[target].id))?.focus();
        }}
        onClick={() => onChange(tab.id)}
        className="h-8 px-3 rounded-lg text-[0.71875rem] font-semibold transition"
        style={
          active === tab.id
            ? { background: 'var(--accent-sky-soft)', color: 'var(--accent-sky)' }
            : { color: 'var(--text-muted)' }
        }
      >
        {tab.label}
      </button>
    ))}
  </div>
);

/**
 * "Restaurar padrão" de uma seção (interface/restaurar-padrao-por-secao): o primeiro clique pede
 * confirmação, o segundo (em até 4 s) restaura. Sem os padrões do app, ou com a seção já no padrão,
 * o botão fica apagado.
 */
export const RestoreDefaultsButton: React.FC<{
  onRestore: () => void;
  disabled?: boolean;
  /** Os padrões de fábrica não chegaram do app: o botão fica apagado e diz por quê. */
  unavailable?: boolean;
  /** O que o restaurar não mexe nesta seção, dito na dica do botão. */
  keeps?: string;
}> = ({ onRestore, disabled = false, unavailable = false, keeps }) => {
  const [confirming, setConfirming] = useState(false);

  useEffect(() => {
    if (!confirming) return;
    const timer = window.setTimeout(() => setConfirming(false), RESTORE_CONFIRM_MS);
    return () => window.clearTimeout(timer);
  }, [confirming]);

  const click = () => {
    if (!confirming) {
      setConfirming(true);
      return;
    }
    setConfirming(false);
    onRestore();
  };

  return (
    <button
      type="button"
      onClick={click}
      disabled={disabled || unavailable}
      title={
        unavailable
          ? 'Os padrões de fábrica não foram carregados do app.'
          : disabled
          ? 'Esta seção já está no padrão de fábrica.'
          : `Volta esta seção aos valores de fábrica.${keeps ? ` ${keeps}` : ''}`
      }
      className="h-7 px-2.5 rounded-md chip-btn text-min font-semibold flex items-center gap-1 shrink-0"
      style={confirming ? { color: 'var(--accent-warn)', borderColor: 'var(--accent-warn-border)' } : undefined}
    >
      <RotateCcw className="w-3 h-3" />
      {confirming ? 'Clique de novo para confirmar' : 'Restaurar padrão'}
    </button>
  );
};

/** Bloco "Avançado", fechado por padrão: é onde ficam os termos técnicos (interface/opcao-descrita-pelo-efeito). */
export const Advanced: React.FC<{ children: React.ReactNode; title?: string; className?: string }> = ({
  children,
  title = 'Avançado',
  className = '',
}) => (
  <details data-advanced className={`panel-inset px-3 py-2 text-[0.71875rem] group ${className}`}>
    <summary className="cursor-pointer select-none list-none flex items-center gap-1.5 font-semibold text-app-muted">
      <ChevronDown className="w-3.5 h-3.5 transition-transform group-open:rotate-180" />
      {title}
    </summary>
    <div className="pt-2.5 space-y-2.5">{children}</div>
  </details>
);
