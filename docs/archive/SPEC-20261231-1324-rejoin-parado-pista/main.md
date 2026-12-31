# SPEC-20261231-1324-rejoin-parado-pista: Rejoin parado pista

**Porte:** P | **Áreas:** alertas, telemetria | **Branch:** spec/rejoin-parado-pista | **Base:** main
**Programa:** correcoes-do-levantamento
**Ordem:** 2

## Pedido

> O engenheiro diz "Aguarde! Tráfego chegando em 0.2 segundos. Segure fora da pista" com o carro parado na pista, sem ter saído dela. Está nos registros de três corridas de 30/12/2026, no começo; provavelmente é o grid de largada, a confirmar.
>
> - `compute_rejoin_status` (`src/telemetry/irating_calc.py`) fica ativo abaixo de 22 km/h mesmo no traçado, e nada olha o estado da sessão. Reproduzido com o carro parado e outro 9 m atrás.
> - O aviso continua valendo para quem rodou ou parou na pista depois da largada.

## Contrato

- [x] muda alertas/rejoin-quando-fala: O Rejoin fica ativo com o carro fora da pista ou abaixo de 22 km/h, e nunca no box. Em corrida, ele fica inativo enquanto o grid se forma (`SessionState` até 2), e andar devagar ou parado no traçado só conta depois que o carro passou de 22 km/h com a corrida em verde: esperar a largada, a volta de apresentação e arrancar do grid não ativam (suposto: quem trava no grid e nunca arranca também fica sem aviso). Por voz, só começa abaixo de 65 km/h ou depois de 0,7 s seguidos ativo, para não falar ao passar rápido pela zebra.

## Memória

- alertas decisão rejoin-cala-na-telemetria: A trava do grid fica em `read_state` (`_left_the_grid`), não na regra de voz, para o overlay, o OBS e o texto da tela também não mostrarem "aguarde" no grid. Com isso, app aberto com o carro já parado na pista em plena corrida só passa a avisar por lentidão depois de ele andar.
- alertas armadilha verde-com-carro-parado: Olhar só o `SessionState` não resolve: na largada parada ele vira 4 com o carro ainda a 0 km/h e outro logo atrás.

## Fechamento

2026-12-31 13:26 · branch spec/rejoin-parado-pista · base 66314c5acf

- Contrato: 1 de 1 com prova
- Suíte completa: 505 testes em 47,8 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: alertas (~rejoin-quando-fala, decisão rejoin-cala-na-telemetria, armadilha verde-com-carro-parado)
- Desafio: 16 de 16 quebras de propósito percebidas pelos testes
