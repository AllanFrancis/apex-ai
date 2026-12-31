**Programa:** correcoes-do-levantamento
**Ordem:** 2

O engenheiro diz "Aguarde! Tráfego chegando em 0.2 segundos. Segure fora da pista" com o carro parado na pista, sem ter saído dela. Está nos registros de três corridas de 30/12/2026, no começo; provavelmente é o grid de largada, a confirmar.

- `compute_rejoin_status` (`src/telemetry/irating_calc.py`) fica ativo abaixo de 22 km/h mesmo no traçado, e nada olha o estado da sessão. Reproduzido com o carro parado e outro 9 m atrás.
- O aviso continua valendo para quem rodou ou parou na pista depois da largada.
