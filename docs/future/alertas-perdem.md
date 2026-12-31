**Programa:** correcoes-do-levantamento
**Ordem:** 9

Situações em que um alerta deixa de sair (`src/rules/engine.py`, `src/audio/`), simuladas no levantamento:

- Combustível crítico não repete depois de abastecer pouco: só rearma acima de 4 voltas.
- Desligar "perto do limite de incidentes" cala também o aviso comum nessa faixa; o mesmo com "combustível crítico" e o aviso de combustível baixo.
- Bandeira amarela que aparece com o piloto no box não é anunciada quando ele sai. Pode ser intencional: perguntar.
- Interromper a fala descarta alertas pendentes que não voltam a disparar.
- A frase de combustível baixo diz sempre "três voltas", seja qual for a autonomia.
- `abs_heavy` e `blue_flag` têm padrões diferentes no código e em `config/settings.default.yaml`. Decidir qual vale.
