# SPEC-20261231-1422-alertas-perdem: Alertas perdem

**Porte:** M | **Áreas:** alertas, voz | **Branch:** spec/correcoes-do-levantamento | **Base:** main
**Programa:** correcoes-do-levantamento
**Ordem:** 9

## Pedido

> Situações em que um alerta deixa de sair (`src/rules/engine.py`, `src/audio/`), simuladas no levantamento:
>
> - Combustível crítico não repete depois de abastecer pouco: só rearma acima de 4 voltas.
> - Desligar "perto do limite de incidentes" cala também o aviso comum nessa faixa; o mesmo com "combustível crítico" e o aviso de combustível baixo.
> - Bandeira amarela que aparece com o piloto no box não é anunciada quando ele sai. Pode ser intencional: perguntar.
> - Interromper a fala descarta alertas pendentes que não voltam a disparar.
> - A frase de combustível baixo diz sempre "três voltas", seja qual for a autonomia.
> - `abs_heavy` e `blue_flag` têm padrões diferentes no código e em `config/settings.default.yaml`. Decidir qual vale.

## Contrato

- [x] muda alertas/combustivel-baixo-e-critico: Avisa uma vez com 3,0 voltas de autonomia ou menos e outra com 1,5 ou menos; os dois rearmam quando a autonomia passa de 4,0 voltas (aviso + 1) ou depois de abastecer mais de 0,5 L (suposto), e a conta só roda com o carro na pista, fora do box e sem estar fora do traçado. Com o crítico desligado, a faixa crítica usa o aviso de combustível baixo.
- [x] nova alertas/combustivel-baixo-diz-a-autonomia: A frase de combustível baixo diz a autonomia do momento, arredondada para cima ("menos de duas voltas"), e é sintetizada na hora; um áudio gravado em cache só toca se não houver voz configurada.
- [x] muda alertas/incidentes: Fala a cada subida de pelo menos 1 incidente entre duas avaliações com o piloto no carro; se faltarem 3 ou menos para o limite da sessão, troca a frase comum pela de limite próximo, que é crítica, ou usa a comum se a de limite próximo estiver desligada. Sem limite definido, usa sempre a comum.
- [x] muda alertas/bandeiras-so-pilotando: Amarela, azul e branca só são faladas fora do box e a 25 km/h ou mais; a preta é falada sempre que o piloto está no carro, mesmo parado ou no box. A amarela que aparece com o piloto no box ou fora do carro (suposto) é falada uma vez quando ele volta à pista, se ainda estiver ativa.
- [x] muda alertas/interrupcao-pelo-piloto: Quando o piloto aperta o PTT, ou manda um comando enquanto o app fala, a fala em curso é cortada, seja qual for a prioridade, e os alertas na fila são descartados, com duas exceções: os críticos que ainda não começaram a tocar e os que só disparam uma vez (combustível baixo, chuva começando, pista molhada, pista secando, bandeira amarela e última volta).
- [x] nova alertas/aviso-unico-volta-depois: Alerta que só dispara uma vez e estava na fila quando o piloto interrompeu toca 6 s depois da última interrupção (suposto), para não falar por cima dele.
- [x] muda voz/interrupcao-da-fala: Interromper corta na hora a fala atual, mesmo CRITICAL, e descarta o que espera na fila, exceto os itens CRITICAL, que tocam em seguida, e os avisos que só disparam uma vez, que voltam para a fila 6 s depois.
- [x] muda alertas/liga-desliga-por-regra: Cada aviso tem chave em `alerts.rules`, vale na hora ao salvar as configurações, e `rejoin_voice` liga ou desliga as três frases do Rejoin juntas; regra ausente do arquivo segue `DEFAULT_ENABLED_RULES`, que traz os mesmos valores de `config/settings.default.yaml`, com ABS e bandeira azul ligados (suposto).

## Memória

- alertas armadilha dois-padroes-de-regras: regra nova precisa entrar em `DEFAULT_ENABLED_RULES`, em `config/settings.default.yaml` (um teste compara os dois) e nos rótulos de `settings_dialog.py` e `SettingsView.tsx`.
- alertas armadilha bandeira-vista-sem-falar: bandeira que aparece com o piloto na pista abaixo de 25 km/h é dada como vista e não é anunciada quando ele acelera; escapam disso a azul da primeira volta e a amarela que surgiu com ele no box ou fora do carro.
- alertas decisão padrao-do-arquivo-vale: `abs_heavy` e `blue_flag` ficaram ligadas no código porque é o que toda instalação já usa, vindo do arquivo; quem quiser silêncio desliga nas configurações.
- alertas decisão adiar-em-vez-de-repetir: o aviso interrompido espera no player com a chave pendente, e as regras seguem disparando só na mudança; perde-se o aviso que já tinha começado a tocar.

## Fora

- Alerta cortado no meio da frase não é repetido: só volta o que ainda esperava na fila.
- Rival no box, incidente comum, bandeira azul e as frases do Rejoin continuam descartados na interrupção, porque ficam velhos em segundos.

## Fechamento

2026-12-31 14:25 · branch spec/correcoes-do-levantamento · base 7c1774e3b3

- Contrato: 8 de 8 com prova
- Suíte completa: 719 testes em 55,6 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: alertas (~combustivel-baixo-e-critico, +combustivel-baixo-diz-a-autonomia, ~incidentes, ~bandeiras-so-pilotando, ~interrupcao-pelo-piloto, +aviso-unico-volta-depois, ~liga-desliga-por-regra, armadilha dois-padroes-de-regras, armadilha bandeira-vista-sem-falar, decisão padrao-do-arquivo-vale, decisão adiar-em-vez-de-repetir); voz (~interrupcao-da-fala)
