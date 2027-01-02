import React, { useState } from 'react';
import { BellRing, Volume2 } from 'lucide-react';
import type { SettingsCatalog } from '../config/settingsSections';
import { RestoreDefaultsButton } from './SettingsParts';

type ListenState = { rule: string; kind: 'busy' | 'ok' | 'error'; text: string } | null;

/**
 * Aba Alertas (interface/alerta-com-quando-e-ouvir): no grupo Geral, o nível de falação; no grupo de
 * um jogo (`part` = "regras", interface/configuracoes-por-jogo), os avisos dele por assunto,
 * cada um com quando dispara e o botão "Ouvir". Grupos, rótulos e textos vêm do app
 * (alertas/catalogo-unico): aqui não há lista de regras.
 */
export const AlertsSection: React.FC<{
  part: 'falacao' | 'regras';
  catalog: SettingsCatalog | null;
  catalogError: string;
  onRetryCatalog: () => void;
  rules: Record<string, boolean>;
  chatter: string;
  onToggleRule: (ruleId: string, enabled: boolean) => void;
  onChangeChatter: (level: string) => void;
  onRestore: () => void;
  isDefault: boolean;
  /** Jogo do grupo aberto; vazio no grupo Geral. */
  game: string;
  defaultsMissing?: boolean;
}> = ({
  part,
  catalog,
  catalogError,
  onRetryCatalog,
  rules,
  chatter,
  onToggleRule,
  onChangeChatter,
  onRestore,
  isDefault,
  game,
  defaultsMissing = false,
}) => {
  const [listen, setListen] = useState<ListenState>(null);

  const listenTo = async (rule: string) => {
    if (listen?.kind === 'busy') return;
    setListen({ rule, kind: 'busy', text: '' });
    try {
      const res = await fetch('/api/alerts/example', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ rule }),
      });
      const data = await res.json().catch(() => null);
      if (!res.ok || !data?.ok) {
        const why = typeof data?.error === 'string' && data.error ? data.error : 'Não foi possível tocar o exemplo.';
        setListen({ rule, kind: 'error', text: `${why} Clique em Ouvir para tentar de novo.` });
        return;
      }
      setListen({ rule, kind: 'ok', text: typeof data.text === 'string' ? data.text : '' });
    } catch {
      setListen({ rule, kind: 'error', text: 'Sem resposta do app. Clique em Ouvir para tentar de novo.' });
    }
  };

  if (!catalog) {
    return (
      <section className="panel-card p-4 space-y-2.5 text-[0.75rem]">
        <div className="text-[0.8125rem] font-semibold text-app-primary">Alertas falados</div>
        {catalogError ? (
          <div className="flex flex-wrap items-center gap-2.5">
            <span role="alert" style={{ color: 'var(--accent-bad)' }}>
              {catalogError}
            </span>
            <button
              type="button"
              onClick={onRetryCatalog}
              className="h-8 px-3 rounded-lg action-tile text-[0.71875rem] font-semibold text-app-primary"
            >
              Tentar de novo
            </button>
          </div>
        ) : (
          <div className="text-app-muted">Carregando a lista de alertas...</div>
        )}
      </section>
    );
  }

  const level = catalog.alerts.chatter_levels.find((l) => l.value === chatter);
  const quietLevel = chatter === 'pouco';

  return (
    <div className="space-y-3.5">
      {part === 'falacao' && (
      <section className="panel-card p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-[0.8125rem] font-semibold text-app-primary">
            <BellRing className="w-4 h-4" style={{ color: 'var(--accent-sky)' }} /> Quanto o engenheiro fala sozinho
          </div>
          <RestoreDefaultsButton onRestore={onRestore} disabled={isDefault} unavailable={defaultsMissing} />
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <div role="radiogroup" aria-label="Nível de falação" className="flex p-1 rounded-xl panel-inset gap-1">
            {catalog.alerts.chatter_levels.map((l) => (
              <button
                key={l.value}
                type="button"
                role="radio"
                aria-checked={chatter === l.value}
                onClick={() => onChangeChatter(l.value)}
                className="h-8 px-3.5 rounded-lg text-[0.71875rem] font-semibold transition"
                style={
                  chatter === l.value
                    ? { background: 'var(--accent-sky-soft)', color: 'var(--accent-sky)' }
                    : { color: 'var(--text-muted)' }
                }
              >
                {l.label}
              </button>
            ))}
          </div>
          <div className="text-[0.71875rem] text-app-muted flex-1 min-w-[220px]">{level?.effect ?? ''}</div>
        </div>
        <div className="text-[0.6875rem] text-app-muted">
          Aviso crítico (combustível no fim, limite de incidentes, bandeira preta, limitador de box) fala em
          qualquer nível. Mudar o nível no meio de uma situação não repete o aviso que já passou.
        </div>
      </section>
      )}

      {part === 'regras' && (
        <div className="flex flex-wrap items-center justify-between gap-2 text-[0.71875rem] text-app-muted">
          Avisos falados neste jogo. O nível de falação fica no grupo Geral.
          <RestoreDefaultsButton onRestore={onRestore} disabled={isDefault} unavailable={defaultsMissing} />
        </div>
      )}
      {part === 'regras' && catalog.alerts.groups.filter((group) => group.rules.some((rule) => rule.id in rules)).map((group) => (
        <section key={group.id} className="panel-card p-4 space-y-2.5">
          <div className="text-[0.8125rem] font-semibold text-app-primary">{group.label}</div>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-2">
            {group.rules.filter((rule) => rule.id in rules).map((rule) => {
              const on = Boolean(rules[rule.id]);
              const muted = on && quietLevel && rule.quiet_on_low_chatter;
              const mine = listen?.rule === rule.id ? listen : null;
              return (
                <div key={rule.id} className="panel-inset px-3 py-2.5 space-y-1.5" data-alert-rule={rule.id}>
                  <div className="flex items-start justify-between gap-2">
                    <label className="flex items-start gap-2 text-[0.75rem] text-app-primary cursor-pointer min-w-0">
                      <input
                        type="checkbox"
                        checked={on}
                        onChange={(e) => onToggleRule(rule.id, e.target.checked)}
                        className="accent-sky-500 mt-0.5 shrink-0"
                      />
                      <span className="min-w-0">
                        <span className="font-semibold">{rule.label}</span>
                        <span className="block text-[0.6875rem] text-app-muted leading-snug">{rule.when_in?.[game] ?? rule.when}</span>
                      </span>
                    </label>
                    <button
                      type="button"
                      onClick={() => void listenTo(rule.id)}
                      disabled={mine?.kind === 'busy'}
                      title="Toca um exemplo deste aviso na voz do engenheiro"
                      className="h-7 px-2 rounded-md chip-btn text-min font-semibold flex items-center gap-1 shrink-0"
                    >
                      <Volume2 className="w-3 h-3" /> {mine?.kind === 'busy' ? 'Tocando...' : 'Ouvir'}
                    </button>
                  </div>
                  {muted && (
                    <div className="text-min" style={{ color: 'var(--accent-warn)' }}>
                      Calado no nível “Pouco”.
                    </div>
                  )}
                  {mine?.kind === 'ok' && mine.text && (
                    <div role="status" className="text-min text-app-secondary italic">
                      “{mine.text}”
                    </div>
                  )}
                  {mine?.kind === 'error' && (
                    <div role="alert" className="text-min font-medium" style={{ color: 'var(--accent-bad)' }}>
                      {mine.text}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </section>
      ))}
    </div>
  );
};
