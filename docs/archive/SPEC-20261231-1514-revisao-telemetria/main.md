# SPEC-20261231-1514-revisao-telemetria: Revisao telemetria

**Porte:** M | **Áreas:** telemetria | **Branch:** spec/revisao-telemetria | **Base:** main

## Pedido

> Preciso que você faça um code-review desse projeto todo. E caso encontre problemas ja corrija, caso a mudança seja grande crie spec future. não tem necessidade de criar uma branch para fazer esse code review.

## Contrato

- [x] muda telemetria/combustivel-ate-o-fim: As voltas restantes vêm do limite de voltas da corrida ou, quando ela é por tempo, do ritmo do líder geral; com os dois limites, vale o que acabar primeiro, e o tempo só entra depois da largada e enquanto for maior que 0. Na corrida por tempo, o piloto que está mais de 1% da pista à frente do líder na fração da volta cruza a linha antes dele e por isso dá uma volta a mais até a bandeirada (suposto). "Chega ao fim" exige 0,15 volta de folga; o reabastecimento soma 0,8 volta (quem chama pode mudar) e não passa do tanque permitido na sessão.
- [x] muda telemetria/posicao-ao-vivo: Em corrida, com `SessionState` 4 ou 5, a ordem é calculada pelo progresso na pista, sem esperar a linha; quem já recebeu a bandeirada fica na posição oficial. Carro que já estava fora do mundo quando a bandeirada saiu (abandono, desconexão) não conta como quem terminou e fica atrás de quem ainda corre. Nos outros estados e tipos de sessão vale a posição oficial da SDK.
- [x] muda telemetria/sessao-nova: Trocar carro, pista, tipo de sessão ou subsessão começa arquivo e lista de voltas novos, mesmo que o log do rádio seja pedido antes da primeira leitura da sessão nova. A troca de sessão dentro do mesmo evento (`SessionNum`) zera também as voltas recentes, o consumo da última volta e o stint dos rivais. As curvas aprendidas só se perdem ao trocar carro ou pista, ou ao desconectar.
- [x] nova telemetria/parada-so-depois-da-pista: Estar na vaga do box só conta como parada depois de o carro ter estado fora do pit road naquela sessão; entrar no carro na garagem não conta (suposto).
- [x] nova telemetria/relatorio-gravado-inteiro: O relatório da sessão é escrito num arquivo temporário e trocado de uma vez, como o `profile.json`; fechar o app no meio da gravação não deixa o arquivo pela metade.

## Memória

- telemetria decisão folga-do-lider: a volta a mais só entra com o piloto mais de 1% da pista à frente do líder (`LEADER_AHEAD_MIN_PCT`), para o próprio líder não ganhar uma volta por ruído de leitura; quem anda colado à frente do líder perde a conta por esse 1%.
- telemetria decisão terminou-quem-foi-visto: carro fora do mundo só conta como quem terminou se foi visto no mundo ou com a bandeirada depois de `SessionState` 5; abrir o app com a corrida já encerrada deixa quem já saiu atrás dos que ainda estão na pista.
- telemetria armadilha identidade-da-sessao-num-lugar-so: `ensure_session_files` e `record_frame` passam por `_sync_session_identity`; gravar carro, pista ou tipo de sessão fora dela esconde a troca e mistura voltas de duas sessões.
- telemetria rejeitado bandeirada-por-carro: exigir a marca 0x0001 de cada carro para considerá-lo terminado foi descartado, porque não se sabe se a SDK mantém a marca depois que o carro sai do mundo.

## Fora

- Correção de deriva do mapa da pista aplicada no ponto errado: não foi medida; fica em docs/future.

## Fechamento

2026-12-31 15:20 · branch spec/revisao-telemetria · base 2b67e28a14

- Contrato: 5 de 5 com prova
- Suíte completa: 786 testes em 57,1 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: telemetria (~combustivel-ate-o-fim, ~posicao-ao-vivo, ~sessao-nova, +parada-so-depois-da-pista, +relatorio-gravado-inteiro, decisão folga-do-lider, decisão terminou-quem-foi-visto, armadilha identidade-da-sessao-num-lugar-so, rejeitado bandeirada-por-carro)
- Contrato emendado, telemetria/posicao-ao-vivo: criterio mais seguro: carro que termina e sai do mundo continua contando como quem terminou (era: "muda telemetria/posicao-ao-vivo: Em corrida, com `SessionState` 4 ou 5, a ordem é calculada pelo progresso na pista, se…")
