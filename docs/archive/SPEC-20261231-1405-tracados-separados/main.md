# SPEC-20261231-1405-tracados-separados: Tracados separados

**Porte:** M | **Áreas:** telemetria | **Branch:** spec/correcoes-do-levantamento | **Base:** main
**Programa:** correcoes-do-levantamento
**Ordem:** 5

## Pedido

> Traçados diferentes da mesma pista dividem recorde, consumo salvo, perda no box e mapa: a pista é identificada só por `TrackDisplayName`, e `TrackConfigName` não é lido (`src/telemetry/iracing_client.py`). Confirmado lendo; falta ver no simulador se o nome já traz o traçado.
>
> Decidir com o usuário o que fazer com o histórico já gravado sem o traçado.
>
> Relacionado: o recorde some depois de 100 sessões do mesmo carro e pista, porque é recalculado das sessões guardadas (`session_store.py`). Reproduzido no levantamento.

## Contrato

- [x] nova telemetria/pista-com-tracado: O nome da pista leva o traçado, "<pista> · <traçado>" (`TrackDisplayName` e `TrackConfigName`); pista sem traçado fica só com o nome. Recorde, consumo salvo, perda no box e mapa seguem esse nome, então cada traçado tem os seus.
- [x] nova telemetria/historico-antigo-herdado: O histórico gravado antes de o app ler o traçado passa inteiro, carro por carro, para o primeiro traçado daquela pista em que o piloto entrar com o carro; o que já foi gravado sabendo o traçado, mesmo em pista sem traçado, nunca é herdado.
- [x] muda telemetria/historico-separado: O histórico é por carro, pista e traçado, com estatísticas próprias para online oficial, online não oficial e offline. Oficial exige `SubSessionID` maior que 0 e `Official` igual a 1. Sessão simulada vai para `cache/mock_sessions`, nunca para o histórico real.
- [x] muda telemetria/recorde: O recorde é o menor tempo entre a melhor volta da sessão ao vivo e as sessões salvas do carro naquele traçado, em qualquer ambiente, inclusive as que já saíram da lista das 100 guardadas. O arquivo da sessão em andamento fica fora do "recorde anterior". No modo simulado, sessões salvas não contam.
- [x] muda telemetria/mapa-da-pista: O traçado real é gravado ao cobrir 98,5% de uma volta contínua, fica em disco e substitui o desenho pronto; depois disso não é regravado. Mapa antigo, gravado sem saber o traçado, só serve de desenho provisório até a primeira volta completa em cada um. Entrar no pit ou sair do carro descarta a gravação parcial. O modo simulado nunca grava mapa. (suposto)

## Memória

- telemetria decisão tracado-no-nome-da-pista: O traçado entra no próprio `track_name`, separado por " · ", em vez de um campo novo; assim tudo o que já separa por pista separa por traçado, e o preço é um nome mais longo nas telas.
- telemetria decisão heranca-do-historico: O usuário escolheu passar o histórico antigo ao primeiro traçado rodado em vez de começar do zero; se ele já misturava dois traçados, a mistura fica nesse primeiro.
- telemetria decisão mapa-antigo-provisorio: O mapa antigo não é herdado como o histórico porque nunca seria regravado; ele vale de desenho até a primeira volta completa, que custa só um minuto ao piloto.
- telemetria armadilha marca-layout: A chave `layout` em `profile.json` e no arquivo do mapa, mesmo vazia, diz que ele foi gravado sabendo o traçado; sem ela o app o trata como antigo e o entrega a outro traçado.
- telemetria armadilha tracado-nao-visto-na-sdk: Os arquivos salvos mostram que `TrackDisplayName` não traz o traçado, mas o texto real de `TrackConfigName` ainda não foi conferido com o simulador aberto.

## Fechamento

2026-12-31 14:07 · branch spec/correcoes-do-levantamento · base 90896c080f

- Contrato: 5 de 5 com prova
- Suíte completa: 653 testes em 46,4 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: telemetria (+pista-com-tracado, +historico-antigo-herdado, ~historico-separado, ~recorde, ~mapa-da-pista, decisão tracado-no-nome-da-pista, decisão heranca-do-historico, decisão mapa-antigo-provisorio, armadilha marca-layout, armadilha tracado-nao-visto-na-sdk)
- Decidido sem o usuário: telemetria/mapa-da-pista
