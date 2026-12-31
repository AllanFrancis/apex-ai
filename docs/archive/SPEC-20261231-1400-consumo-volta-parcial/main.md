# SPEC-20261231-1400-consumo-volta-parcial: Consumo volta parcial

**Porte:** M | **Áreas:** telemetria | **Branch:** spec/correcoes-do-levantamento | **Base:** main
**Programa:** correcoes-do-levantamento
**Ordem:** 4

## Pedido

> Abrir o app com o carro no meio da volta faz o pedaço restante contar como volta inteira na média de consumo (`src/telemetry/iracing_client.py`, `_last_lap_seen == -1`). No levantamento, 0,6 L medidos a partir de 80% da volta viraram a média. O filtro da mediana só age com 3 voltas, então alerta, Auto-Fuel e resposta da IA erram até lá. Confirmado lendo.
>
> Relacionados, reproduzidos só no levantamento:
> - Voltas sob caution entram no consumo salvo da sessão (`lap_analyzer.py`, `session_store.py`), embora fiquem fora da média ao vivo.
> - Corrida com limite de voltas e de tempo ignora o tempo no cálculo até o fim (`state.py`).

## Contrato

- [x] muda telemetria/consumo-volta-valida: Só entra na média ao vivo a volta acompanhada desde a linha (até 2% da pista) que gastou entre 0,05 e 25 L, sem nenhum instante de pit road, box ou caution, nem de aquecimento, volta de apresentação, bandeirada ou resfriamento (`SessionState` 2, 3, 5 e 6). Abrir o app ou trocar de sessão no meio da volta descarta o consumo dela. Sair da pista não invalida o consumo.
- [x] nova telemetria/consumo-salvo-sem-caution: No consumo salvo da sessão também não entra volta com caution, aquecimento ou apresentação, nem a que começou a ser gravada depois de 2% da pista; a volta segue no relatório, sem consumo. A última volta, feita já com a bandeirada, conta. (suposto)
- [x] muda telemetria/combustivel-ate-o-fim: As voltas restantes vêm do limite de voltas da corrida ou, quando ela é por tempo, do ritmo do líder geral; com os dois limites, vale o que acabar primeiro, e o tempo só entra depois da largada e enquanto for maior que 0. "Chega ao fim" exige 0,15 volta de folga; o reabastecimento soma 0,8 volta (quem chama pode mudar) e não passa do tanque permitido na sessão.

## Memória

- telemetria decisão marca-de-volta-parcial: Volta parcial é a vista pela primeira vez depois de 2% da pista (`LAP_START_MAX_PCT`), porque a SDK só entrega alguns ticks junto à linha; o preço é um erro de até 2% no consumo dessa volta.
- telemetria decisão relogio-so-depois-da-largada: O tempo restante só encurta corrida com limite de voltas em `SessionState` 4, porque antes disso não se sabe se o relógio conta a espera da largada; errar ali faria o Auto-Fuel largar com pouco combustível.
- telemetria armadilha tempo-esgotado-com-dois-limites: Quando o tempo chega a 0 numa corrida com os dois limites, a conta volta ao limite de voltas, porque 0 pode ser só ausência de limite de tempo; na última volta a autonomia pode parecer menor que o necessário.
- telemetria armadilha sessoes-salvas-com-caution: Sessões gravadas antes desta mudança seguem com caution na média salva; elas saem da conta conforme entram cinco sessões novas do mesmo carro e pista.

## Fechamento

2026-12-31 14:03 · branch spec/correcoes-do-levantamento · base 1ad3cddc78

- Contrato: 3 de 3 com prova
- Suíte completa: 631 testes em 46,4 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: telemetria (~consumo-volta-valida, +consumo-salvo-sem-caution, ~combustivel-ate-o-fim, decisão marca-de-volta-parcial, decisão relogio-so-depois-da-largada, armadilha tempo-esgotado-com-dois-limites, armadilha sessoes-salvas-com-caution)
- Decidido sem o usuário: telemetria/consumo-salvo-sem-caution
