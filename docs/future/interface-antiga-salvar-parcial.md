**Programa:** pendencias-do-code-review
**Ordem:** 8

O que é: na interface antiga em PySide6 (`--ui legacy` ou sem `frontend/dist`), "Salvar e Aplicar" regrava todos os campos lidos na abertura do diálogo e altera o que o usuário não tocou: microfone ou saída ausentes no momento viram `None`; `piper_speed` fora de 0,80–1,60 e `energy_threshold` fora de 0,004–0,08 são truncados pelo spinbox (as regras permitem 0,6–2,0 e mínimo 0,002); overlay ligado por voz com o diálogo aberto é revertido.

Achado no code review de 31/12/2026 em `src/ui/desktop/settings_dialog.py` (regras `interface/salvar-so-o-que-mudou` e `interface/limites-das-configuracoes`). Proposta: guardar o retrato inicial e enviar só as chaves diferentes; item "(indisponível)" para dispositivo ausente; faixas iguais às da regra. Vale decidir antes se a interface antiga ainda merece manutenção.

Áreas: interface. Porte provável: M.
