# Journal

O que aconteceu nesta SPEC e por quê, na ordem. Só cresce. O que vale hoje está no main.md e nas áreas.

- 2027-01-01 19:51 · **modelo** — Falta um detalhe no leitor (a pausa não pode parecer o fim da amarela geral); depois, os testes.
- 2027-01-01 19:54 · **decisão** — combustível e energia dividem o mesmo disparo e rearme, para o piloto não ouvir dois avisos da mesma faixa quando os dois acabam quase juntos
- 2027-01-01 19:56 · **aviso automático** — Revisão da lmu-5-alertas-lmu: 8 achados registrados no `specctl review`: nenhum bloqueia, 3 importam e 5 são menores. Ele ouve "box fechado", sai do carro (garagem ou troca de piloto), a amarela acaba e ele volta muito depois: sai `fcy_resume` ("Verde! Com amarela geral e um setor em amarelo, a fase 9 troca `caution` por `yellow`. Acontece quando a primeira etapa ouvida já é `pits_closed` ou `pits_open`: o piloto volta ao carro no meio dela, ou o jogo pula a etapa pendente. Essa primeira fala não é `one_shot`: um PTT na hora a descarta, e o contrato protege a entrada.
- 2027-01-01 19:57 · **modelo** — Vou ao código corrigi-los.
- 2027-01-01 19:58 · **modelo** — Os 8 achados estão corrigidos e com teste.
