# SPEC-20261231-1418-auto-fuel-respeita-f4: Auto fuel respeita f4

**Porte:** M | **Áreas:** box | **Branch:** spec/correcoes-do-levantamento | **Base:** main
**Programa:** correcoes-do-levantamento
**Ordem:** 8

## Pedido

> O Auto-Fuel sobrescreve o combustível que o piloto marcou no F4 antes de entrar no pit: só percebe mudança manual depois de já ter enviado algo (`src/actions/auto_fuel.py`). No levantamento, 50 L marcados à mão viraram 23 L. O README e a tela de configurações prometem respeitar a edição manual.
>
> Relacionado, só lido: "desfaz" volta à fotografia anterior à última fala e perde ajustes feitos depois por botão ou `/pit`.

## Contrato

- [x] muda box/auto-fuel-cede-ao-piloto: O Auto-Fuel se cala quando o piloto mexe no combustível ou limpa o box por voz, texto ou botão, e quando o combustível marcado no simulador muda sem ter sido ele, antes ou depois do primeiro envio. Volta ao sair da vaga do box, ao ser religado, ao trocar de sessão ou ao reconectar; passar pelo pit sem parar não o libera.
- [x] nova box/auto-fuel-ponto-de-partida: O valor marcado nos primeiros 2 s na pista, depois de ligar o Auto-Fuel ou de sair da vaga conta como ponto de partida, não como escolha do piloto (suposto); uma diferença só vale como mudança do piloto se durar 0,5 s ou se ainda estiver lá na entrada do pit (suposto).
- [x] nova box/auto-fuel-e-o-automatico-do-jogo: Enquanto o abastecimento automático do próprio iRacing está ativo, a mudança de valor feita por ele não cala o Auto-Fuel (suposto).
- [x] muda box/desfazer-por-lote: Desfazer volta, de uma vez, tudo o que o último comando mudou em box, overlays, tela, volume, velocidade e voz, e mantém o que foi marcado no box depois dele por botão, `/pit` ou Auto-Fuel. Guarda até 10 comandos e zera ao conectar, desconectar ou trocar de sessão. Só entram comandos do roteador ou da IA com ao menos um ajuste bem-sucedido; `/pit`, botões, Auto-Fuel e chat ficam de fora.

## Memória

- box armadilha zero-de-passagem: desfazer limpa o box e remarca tudo, então a telemetria mostra 0 L por instantes; por isso uma diferença só conta como mudança do piloto depois de 0,5 s, ou na entrada do pit.
- box decisão ajuste-direto-reescreve-a-fotografia: botão, `/pit` e Auto-Fuel aplicam seus comandos também sobre as fotografias já guardadas, em vez de virarem itens da pilha; assim desfazer nunca os apaga, mas também não os desfaz.
- box armadilha automatico-do-jogo-nao-visto: o nome `dpFuelAutoFillActive` veio da lista de variáveis da SDK e não foi conferido no simulador; se vier vazio, o app se comporta como se o automático do jogo estivesse desligado.

## Fora

- Desfazer continua perdendo o que o piloto mudou direto no F4 depois da última fala.
- Testar dentro do iRacing: a prova usa leituras simuladas da SDK.

## Fechamento

2026-12-31 14:21 · branch spec/correcoes-do-levantamento · base 64d0b96d38

- Contrato: 4 de 4 com prova
- Suíte completa: 698 testes em 54,1 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: box (~auto-fuel-cede-ao-piloto, +auto-fuel-ponto-de-partida, +auto-fuel-e-o-automatico-do-jogo, ~desfazer-por-lote, armadilha zero-de-passagem, decisão ajuste-direto-reescreve-a-fotografia, armadilha automatico-do-jogo-nao-visto)
