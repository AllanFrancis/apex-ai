**Programa:** correcoes-do-levantamento
**Ordem:** 8

O Auto-Fuel sobrescreve o combustível que o piloto marcou no F4 antes de entrar no pit: só percebe mudança manual depois de já ter enviado algo (`src/actions/auto_fuel.py`). No levantamento, 50 L marcados à mão viraram 23 L. O README e a tela de configurações prometem respeitar a edição manual.

Relacionado, só lido: "desfaz" volta à fotografia anterior à última fala e perde ajustes feitos depois por botão ou `/pit`.
