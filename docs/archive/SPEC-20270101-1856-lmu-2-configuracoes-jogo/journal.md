# Journal

O que aconteceu nesta SPEC e por quê, na ordem. Só cresce. O que vale hoje está no main.md e nas áreas.

- 2027-01-01 18:59 · **modelo** — Vou ajustar a saída do script e ver só as falhas.
- 2027-01-01 19:03 · **modelo** — Só uma falha, e é na forma da resposta do PATCH. Confiro isso, porque a tela também depende dela.
- 2027-01-01 19:03 · **modelo** — Era um defeito real: a escolha do jogo na tela lia a resposta no lugar errado e acusaria falha mesmo gravando.
- 2027-01-01 19:03 · **aviso automático** — Revisão concluída: 9 achados registrados com `specctl review`, nenhum bloqueia, 5 importam e 4 são menores. `C:\dev\apex-ai\src\main.py:2231` (`_keep_active_part`): PATCH com `_game` de um jogo que não é o ativo grava qualquer chave por jogo (`coaching`, `hotkeys`, `mock`, limites de `alerts`). Depois disso o PATCH, `get_public_settings("lmu")` e a troca para o LMU falham com TypeError. Falta aceitar só `alerts.rules`, `overlays` e `auto_fuel`. Toda escolha de jogo que gravou mostra "Não foi possível trocar o jogo" e o seletor volta ao valor antigo.
- 2027-01-01 19:03 · **modelo** — O 3 eu já tinha corrigido; trato os outros agora.
- 2027-01-01 19:05 · **modelo** — O fechamento foi disparado com um teste ainda por ajustar, então ele deve recusar.
- 2027-01-01 19:06 · **modelo** — Recusou só por esse teste.
