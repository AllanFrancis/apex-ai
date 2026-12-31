**Programa:** correcoes-do-levantamento
**Ordem:** 4

Abrir o app com o carro no meio da volta faz o pedaço restante contar como volta inteira na média de consumo (`src/telemetry/iracing_client.py`, `_last_lap_seen == -1`). No levantamento, 0,6 L medidos a partir de 80% da volta viraram a média. O filtro da mediana só age com 3 voltas, então alerta, Auto-Fuel e resposta da IA erram até lá. Confirmado lendo.

Relacionados, reproduzidos só no levantamento:
- Voltas sob caution entram no consumo salvo da sessão (`lap_analyzer.py`, `session_store.py`), embora fiquem fora da média ao vivo.
- Corrida com limite de voltas e de tempo ignora o tempo no cálculo até o fim (`state.py`).
