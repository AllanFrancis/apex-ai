**Programa:** correcoes-do-levantamento
**Ordem:** 5

Traçados diferentes da mesma pista dividem recorde, consumo salvo, perda no box e mapa: a pista é identificada só por `TrackDisplayName`, e `TrackConfigName` não é lido (`src/telemetry/iracing_client.py`). Confirmado lendo; falta ver no simulador se o nome já traz o traçado.

Decidir com o usuário o que fazer com o histórico já gravado sem o traçado.

Relacionado: o recorde some depois de 100 sessões do mesmo carro e pista, porque é recalculado das sessões guardadas (`session_store.py`). Reproduzido no levantamento.
