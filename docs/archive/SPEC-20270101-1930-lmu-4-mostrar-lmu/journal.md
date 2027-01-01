# Journal

O que aconteceu nesta SPEC e por quê, na ordem. Só cresce. O que vale hoje está no main.md e nas áreas.

- 2027-01-01 19:37 · **modelo** — Falta a interface antiga em PySide6; em seguida confiro os tipos e escrevo os testes.
- 2027-01-01 19:38 · **modelo** — Só quatro testes que leem o texto do fonte quebraram.
- 2027-01-01 19:41 · **modelo** — As falhas que restam podem ser resíduo real na tela do LMU, então olho o trecho renderizado e o fonte.
- 2027-01-01 19:42 · **decisão** — o desenho de Le Mans fica fora do catálogo de pistas e só serve à prévia do OBS, porque no catálogo ele apareceria também no iRacing antes da primeira volta
- 2027-01-01 19:42 · **decisão** — bandeira do país virou capacidade do jogo (country), só do iRacing, porque o LMU não informa o país e a coluna ficaria vazia
- 2027-01-01 19:42 · **decisão** — laps_remaining da ponte continua só do combustível e a autonomia que limita vai em range_laps e range_limit, porque o processo dos overlays refaz a conta com os dois
- 2027-01-01 19:44 · **aviso automático** — Revisão da lmu-4-mostrar-lmu: 7 achados, registrados com `specctl review` (1 bloqueia, 3 importam, 3 menores). [bloqueia] `src/ui/desktop/analytics_dialog.py:486`: na interface antiga com o LMU ativo, a janela de análise pós-corrida ainda mostra incidentes. A causa é `can_finish_without_pit`, que só olha o tanque.
- 2027-01-01 19:46 · **modelo** — A única falha foi minha: passei o mesmo arquivo duas vezes e os dois processos disputaram a porta.
