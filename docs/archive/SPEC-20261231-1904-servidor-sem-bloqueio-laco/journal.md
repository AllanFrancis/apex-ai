# Journal

O que aconteceu nesta SPEC e por quê, na ordem. Só cresce. O que vale hoje está no main.md e nas áreas.

- 2026-12-31 19:04 · **modelo** — `voz-nunca-muda` está mergeada na `main` local (`f4a803a`) e `servidor-sem-bloqueio-laco` (9 de 23) está em execução. Limites de repetição (suposto): "Não peguei" 1 a cada 4 s, "Fala, piloto" 1 a cada 5 s, sem simulador 1 a cada 30 s, sem IA 1 a cada 5 min. Sem fala para áudio sem palavra de chamada na escuta contínua (suposto), para não responder a eco e ruído; o motivo do descarte fica guardado como dado para o feed.
- 2026-12-31 19:06 · **decisão** — dois locks (fila de aplicações + _settings_lock solto só em volta da operação lenta) em vez de reescrever apply_settings_update em fases decidir/aplicar/gravar; a função tem 480 linhas e o Modo Economia lê o resultado das operações anteriores do mesmo pedido, então adiar as operações mudaria o comportamento
