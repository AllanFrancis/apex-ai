# Journal

O que aconteceu nesta SPEC e por quê, na ordem. Só cresce. O que vale hoje está no main.md e nas áreas.

- 2027-01-01 18:51 · **modelo** — Falta o relatório do revisor para fechar a SPEC 1 (jogo ativo).
- 2027-01-01 18:51 · **aviso automático** — Revisão registrada no specctl: 4 achados, nenhum bloqueia. [importa] `c:\dev\apex-ai\src\main.py:1634`: a preferência `telemetry.game` agora é gravada por `apply_settings_update` e vale sem reabrir o app. [menor] `c:\dev\apex-ai\src\telemetry\monitor.py:304`: o painel de texto avulso (`python -m src.telemetry.monitor`) escolhe o jogo, mas não o carimba no estado lido. Hoje não aparece, porque só o iRacing tem leitor. Ele é criado no `__init__` do app, então o app não abre, em vez de valer `auto` ou iRacing.
- 2027-01-01 18:52 · **contrato** — entrou "muda interface/config-que-pede-reinicio: Só valem ao reabrir o app: `telemetry` (menos `telemetry.game`, que a interface grava e vale assim que o app está desconectado), `coaching`, `hotkeys`, os limites e o cooldown de `alerts`, `audio.sample_rate`, `audio.cache_dir`, `ai.history_turns` e `ui.star…"
- 2027-01-01 18:52 · **contrato** — entrou "muda voz/surdo-sem-simulador: Sem sessão conectada no jogo ativo, o áudio do microfone é descartado e o Push-to-Talk não grava, mesmo com a voz ligada; o aperto do Push-to-Talk sem sessão, com a voz ligada, ganha um aviso falado de simulador desconectado, no máximo um a cada 30 s (suposto), e a esc…"
- 2027-01-01 18:52 · **decisão** — --mode iracing virou apelido de real e não fixa o jogo, porque o .bat e o app empacotado sempre o passavam e o LMU nunca seria alcançado
