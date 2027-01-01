# SPEC-20270101-0158-rejoin-sem-carros-fantasmas-qualificacao-solo: Rejoin sem carros fantasmas na qualificacao solo

**Porte:** P | **Áreas:** telemetria, alertas | **Branch:** spec/rejoin-sem-carros-fantasmas-qualificacao-solo | **Base:** main

## Pedido

> Pedido do usuário (01/01/2027): "encontrei um bug, quando estou em uma qualificação, não existem outros carros e o (Rejoin) avisa que tem trafego chegando, sendo que não tem"

## Contrato

- [x] nova telemetria/rejoin-so-carro-no-mundo: O Rejoin só conta como tráfego o carro que está no mundo do piloto: carro com `CarIdxTrackSurface` igual a -1 (fora do mundo) não conta, e em sessão "Lone Qualify" nenhum carro conta, porque cada piloto anda sozinho na pista; sem carro contado o Rejoin fica em "clear" e não fala

## Memória

- telemetria decisão rejoin-qualificacao-solo-por-nome: a qualificação solo é reconhecida pelo nome da sessão conter "lone" (a SDK manda "Lone Qualify"); nela nenhum carro conta, mesmo que a SDK informe posição e superfície válidas dos outros. Se o iRacing mudar o nome, volta a valer só o filtro da superfície.
- telemetria armadilha sdk-informa-carro-de-outra-pista: na qualificação solo a SDK segue informando `CarIdxLapDistPct` dos outros pilotos, que andam ao mesmo tempo cada um na sua pista; nas sessões gravadas do usuário isso fazia o Rejoin falar "vem carro em 2.4 segundos" sozinho na pista. O Relativo, o radar e os alertas de rival leem a mesma lista e não foram conferidos nesta SPEC.

## Fechamento

2027-01-01 02:01 · branch spec/rejoin-sem-carros-fantasmas-qualificacao-solo · base 301d46216f

- Contrato: 1 de 1 com prova
- Suíte completa: 2472 testes em 144,5 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: telemetria (+rejoin-so-carro-no-mundo, decisão rejoin-qualificacao-solo-por-nome, armadilha sdk-informa-carro-de-outra-pista)
- Desafio: 8 de 8 quebras de propósito percebidas pelos testes
