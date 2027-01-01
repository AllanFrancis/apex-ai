import React, { useEffect, useState } from 'react';
import { SettingsGroupPicker } from '../components/SettingsParts';
import { GENERAL_GROUP, type SettingsGame } from '../config/settingsSections';
import { SettingsView } from './SettingsView';

type GameInfo = { games: SettingsGame[]; choice: string; active: string; selectable: Array<{ id: string; name: string }> };

/** O que o app diz dos jogos em `telemetry` (`GET /api/settings`); `null` se não veio no formato esperado. */
function readGameInfo(body: any): GameInfo | null {
  const tel = body?.telemetry;
  if (!Array.isArray(tel?.all_games) || typeof tel?.active_game !== 'string') return null;
  return {
    games: tel.all_games,
    choice: String(tel.game ?? 'auto'),
    active: tel.active_game,
    selectable: Array.isArray(tel.games) ? tel.games : [],
  };
}

/**
 * Configurações em grupos (interface/configuracoes-por-jogo): guarda o grupo aberto e monta a tela dele.
 * A chave por grupo desmonta a tela na troca, e o desmonte já envia o que estava pendente.
 */
export const SettingsScreen: React.FC<
  Omit<React.ComponentProps<typeof SettingsView>, 'game' | 'groupPicker'> & { activeGame: string | null }
> = ({ activeGame, ...view }) => {
  const [info, setInfo] = useState<GameInfo | null>(null);
  const [failed, setFailed] = useState(false);
  const [seq, setSeq] = useState(0);
  // Até o piloto escolher, vale o grupo do jogo ativo
  const [picked, setPicked] = useState<string | null>(null);
  const [choiceError, setChoiceError] = useState('');

  useEffect(() => {
    let cancelled = false;
    setFailed(false);
    fetch('/api/settings')
      .then(async (r) => (r.ok ? readGameInfo(await r.json()) : null))
      .catch(() => null)
      .then((loaded) => {
        if (cancelled) return;
        if (loaded) {
          setInfo(loaded);
          setPicked((prev) => prev ?? loaded.active);
        } else setFailed(true);
      });
    return () => {
      cancelled = true;
    };
  }, [seq]);

  if (!info || !picked) {
    return (
      <div className="h-full flex flex-col items-center justify-center gap-2.5 text-[0.8125rem] text-app-muted">
        {failed ? (
          <>
            <div role="alert" style={{ color: 'var(--accent-bad)' }}>
              Não foi possível carregar as configurações.
            </div>
            <button
              type="button"
              onClick={() => setSeq((n) => n + 1)}
              className="h-8 px-3 rounded-lg action-tile text-[0.71875rem] font-semibold text-app-primary"
            >
              Tentar de novo
            </button>
          </>
        ) : (
          'Carregando configurações...'
        )}
      </div>
    );
  }

  const chooseGame = async (choice: string) => {
    setChoiceError('');
    const result = await view.onPatchSettings({ telemetry: { game: choice }, _silent: true }, true);
    const saved = readGameInfo(result?.settings);
    if (saved) setInfo(saved);
    else setChoiceError('Não foi possível trocar o jogo. Escolha de novo para tentar outra vez.');
  };

  const game = picked === GENERAL_GROUP ? null : info.games.find((g) => g.id === picked) ?? null;
  const picker = (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5">
      <SettingsGroupPicker
        games={info.games}
        active={game?.id ?? GENERAL_GROUP}
        activeGame={activeGame ?? info.active}
        onChange={setPicked}
      />
      {!game && info.selectable.length > 1 && (
        <label className="flex items-center gap-2 text-[0.71875rem] text-app-muted">
          Jogo em uso
          <select
            value={info.choice}
            onChange={(e) => void chooseGame(e.target.value)}
            className="input-field h-8 rounded-lg text-[0.71875rem]"
          >
            <option value="auto">Automático (o que estiver aberto)</option>
            {info.selectable.map((g) => (
              <option key={g.id} value={g.id}>
                Sempre {g.name}
              </option>
            ))}
          </select>
          <span>A troca vale assim que o app estiver fora de uma sessão.</span>
        </label>
      )}
      {choiceError && (
        <span role="alert" className="text-[0.71875rem]" style={{ color: 'var(--accent-bad)' }}>
          {choiceError}
        </span>
      )}
    </div>
  );

  return <SettingsView key={game?.id ?? GENERAL_GROUP} {...view} game={game} groupPicker={picker} />;
};
