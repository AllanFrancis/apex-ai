# SPEC-20261231-2144-interface-vocabulario-numeros: Interface vocabulario numeros

**Porte:** M | **Áreas:** interface, telemetria | **Branch:** spec/interface-vocabulario-numeros | **Base:** main
**Programa:** engenheiro-humanizado
**Ordem:** 10

## Pedido

> O que é: as telas falam português de piloto, sem sigla solta, e a mesma grandeza aparece com o mesmo valor e o mesmo formato em todas.
>
> Pedido do usuário (31/12/2026): "sugestões de melhorias na comunicação da VOZ do engenheiro, que seja uma fala mais humanizada e fluida. pode colocar girias (sem ofensas) e melhorias em todo o sistema. tanto nas informações mostradas como na usabilidade." Aprovou a lista de 14 SPECs.
>
> Áreas: interface, telemetria. Porte provável: M.
>
> Hoje (visto em frontend/src):
> - Pit Wall: "Sai #2", "Esq #3", "Dir #4", "Desc #5", "Obrig #6", "Comb.", "Diant.", sem tooltip; "FR" é Fast Repair no botão (:696) e dianteiro direito no painel (:295) (views/PitWallView.tsx:28-33, :661-716).
> - o botão vermelho "Box" só envia a macro de chat nº 1, igual ao "Box #1" (PitWallView.tsx:675-685, src/ui/web_bridge.py:992-994).
> - pneus "FL/FR/RL/RR" (PitWallView.tsx:269-302, FocusModeView.tsx:510-522, CompanionDashView.tsx:398-401, AllInOneDashboardView.tsx:1305-1308).
> - "L12" é volta na tabela e "L" é litro nos painéis; volta também é "V12", "4.2v" e "3 voltas"; pneu seco genérico desenhado como "S", igual ao macio (components/StandingsTable.tsx:62, :178, :180; TopBar.tsx:105).
> - "MOCK" e "execute em modo Mock" para o usuário final (TopBar.tsx:67, :96; PitWallView.tsx:569; AllInOneDashboardView.tsx:725; HelpView.tsx:485).
> - Telemetria: "online official", "online unofficial", "PB", "Consistência σ", "KPIs", "P:", "R:", "ms"; não há filtro para online não oficial (views/TelemetryView.tsx:96-100, :139, :342-348).
> - "--" sem explicação em autonomia, margem, média e delta (PitWallView.tsx:219-240, :326, :419-448).
> - botões de box ativos sem simulador, com resposta ok:true e só uma linha no feed (PitWallView.tsx:661-716, web_bridge.py:952).
> - desgaste de pneu: Pit Wall e All-in-One usam a estimativa; Foco e celular só a última leitura do box ou "--%" (FocusModeView.tsx:510-522, CompanionDashView.tsx:33, :61).
> - margem de combustível: margin_laps no Pit Wall (:438) e fuel_margin_laps no All-in-One (:1341); fora de corrida seguem regras diferentes (src/telemetry/state.py:738-745).
> - vento com 0 ou 1 casa, temperatura "Pista / Ar" numa tela e Ar primeiro em outra, "bar" ou "b", gap com 1 ou 2 casas, decimal com ponto (PitWallView.tsx:818, :834; AllInOneDashboardView.tsx:81-82, :958, :1002).
>
> Regras propostas:
> - rótulo por extenso ou com tooltip; pneus como DE, DD, TE, TD; "modo demonstração" no lugar de Mock.
> - o botão "Box" diz o que faz, ou passa a marcar a parada (decidir com o usuário na abertura).
> - uma função de formato por grandeza, usada por todas as telas, com vírgula decimal.
> - "--" vem com o motivo ("complete uma volta").
> - botão que não pode agir fica desabilitado com o motivo.
> - todas as telas leem o mesmo campo para desgaste e para margem.
>
> Cuidados:
> - regra alertas/desgaste-estimado: é estimativa e a tela continua dizendo isso.
> - decisão projeto/fluxo-estado-na-tela para campo novo no celular e no Foco.

## Contrato

- [x] nova interface/vocabulario-de-piloto: As telas React não mostram sigla solta: todo botão do Pit Wall tem rótulo por extenso ou `title` dizendo o que faz ("Abastecer", "4 pneus", "Dianteiros", "Sem pneus", "Para-brisa", "Reparo rápido", "Limpar", e as mensagens de chat "1 Box", "2 Saindo", "3 Esquerda", "4 Direita", "5 Desculpa", "6 Obrigado"); as rodas são DE, DD, TE e TD (dianteiro esquerdo, dianteiro direito, traseiro esquerdo, traseiro direito) no Pit Wall, no Modo Foco, no painel do celular e no All-in-One, e "FR" não aparece em lugar nenhum; volta é "V12" (número da volta) ou "4,2 v" (quantidade) e "L" só vem depois de litros; o composto seco genérico é "SC" e o macio é "S"; na Telemetria o ambiente é "Online oficial", "Online não oficial", "Offline" ou "Demonstração", com um filtro para cada um dos três primeiros, e os rótulos são "Melhor volta", "Regularidade", "Pergunta:", "Resposta:" e tempo de resposta em segundos. As abreviações saem de `frontend/src/config/format.ts`, espelhadas em `src/ui/vocabulary.py` com teste de igualdade
- [x] nova interface/modo-demonstracao: O usuário final lê "modo demonstração" (etiqueta "DEMONSTRAÇÃO" na barra do topo) e nunca "Mock": barra do topo, Pit Wall, All-in-One, Telemetria e Ajuda; a opção `--mode mock` e os `.bat` de desenvolvedor não mudam
- [x] nova interface/formato-unico-por-grandeza: Cada grandeza tem uma função de formato só, em `frontend/src/config/format.ts`, usada por Pit Wall, Modo Foco, painel do celular, All-in-One, barra do topo, tabela de posições e Telemetria, com vírgula decimal e espaço antes da unidade: litros "42,5 L" (1 casa), consumo "2,35 L" (2 casas), voltas "4,2 v" e margem "+1,3 v" (1 casa), pressão "1,72 bar" (2 casas), temperatura "32 °C" (inteira) e sempre pista antes do ar, vento "12 km/h" (inteiro), gap "+1,2" (1 casa), delta e tempo de setor "+0,123 s" (3 casas), porcentagem "45%" (inteira; balanço de freio com 1 casa). Tempo de volta é a exceção: "1:23.456", a notação do iRacing e dos overlays (suposto). Nessas telas não há `toFixed` fora do módulo
- [x] nova interface/sem-dado-com-motivo: Valor ausente de autonomia, margem, média de consumo, delta e tempos de volta aparece como "--" com o motivo no `title` e, no Pit Wall e no painel do celular, numa linha visível abaixo do bloco: "sem simulador conectado", "complete uma volta" ou, para a margem fora de corrida, "sessão sem limite de voltas"
- [x] nova interface/botao-sem-acao-desabilitado: Botão que não pode agir fica desabilitado e diz o motivo no `title`: sem simulador conectado, todos os botões de box e de mensagem de chat do Pit Wall ("Sem simulador conectado: entre numa sessão do iRacing"); sem média de consumo, o "Abastecer" ("Sem média de consumo: complete uma volta"). `POST /api/pit` sem simulador responde 409 com `ok:false` e o motivo em `error`, e não grava aviso de sistema
- [x] nova interface/box-diz-o-que-faz: O botão vermelho do Pit Wall chama-se "Avisar box" e o `title` diz o que ele faz: envia a mensagem de chat nº 1 do iRacing aos outros pilotos e não marca nenhum serviço; o que ele executa continua igual ao do "1 Box" (suposto)
- [x] nova telemetria/desgaste-num-campo-so: O desgaste de cada roda que as telas mostram sai de uma conta só, `display_tire_wear` em `src/telemetry/state.py`: a última leitura do box, ou a estimativa do stint quando não há leitura ou quando a leitura ainda é a de pneu novo (99,5% ou mais) com 1 volta ou mais de stint e estimativa abaixo de 99. A ponte manda em cada roda `wear_pct` e `wear_estimated`; Pit Wall, Modo Foco, painel do celular e All-in-One leem só esses dois campos e marcam a estimativa com "~" e "est." ou com `title`
- [x] nova telemetria/margem-num-campo-so: A margem de combustível das telas vem só de `fuel.margin_laps` do `state`, que é `display_fuel_margin_laps`; o `state` da ponte não leva `fuel.fuel_margin_laps`, e Pit Wall, Modo Foco, painel do celular e All-in-One leem o mesmo campo

## Memória

- interface decisão tabela-de-abreviacoes: rodas DE/DD/TE/TD (fl, fr, rl, rr); compostos S Macio, M Médio, H Duro, SC Seco (o "D" genérico da SDK), CH Chuva; "L" só para litros, "v" depois da quantidade de voltas e "V" antes do número da volta; ambientes Online oficial, Online não oficial, Offline, Demonstração. Vivem em `frontend/src/config/format.ts` e, para overlays e OBS reutilizarem, em `src/ui/vocabulary.py` (TIRE_CORNERS, TIRE_COMPOUNDS, UNITS, DIGITS, ENVIRONMENT_LABELS, SDK_WHEELS, format_number); um teste confere a igualdade das duas tabelas
- interface decisão formato-de-cada-grandeza: litros 1 casa "42,5 L"; consumo 2 casas "2,35 L"; voltas 1 casa "4,2 v" e margem com sinal "+1,3 v"; pressão 2 casas "1,72 bar"; temperatura inteira "32 °C", pista antes do ar; vento inteiro "12 km/h"; gap 1 casa sem unidade ("+1,2"; líder mostra a volta "V12"); delta e tempo curto 3 casas "+0,123 s"; porcentagem inteira colada "45%" e balanço de freio com 1 casa; zero sai sem sinal e nunca "-0"; tempo de volta "1:23.456" é a única grandeza com ponto, por ser a notação do iRacing, da fala e dos overlays
- interface decisão box-so-avisa: o botão vermelho virou "Avisar box" e continua enviando só a mensagem de chat nº 1; marcar a parada ficou como pergunta ao usuário, e trocar depois é mudar a ação em `BOX_CALL_BUTTON` e no `box_this_lap` da ponte
- interface decisão resumo-de-rodas-traduzido-na-tela: `tires_summary` continua "LF, RR" no Python, porque o mesmo texto vai para o contexto da IA e a voz só sabe ler LF, RF, LR e RR por extenso; quem troca por "DE, TD" é `tiresSummaryLabel`, na tela
- interface armadilha format-ts-sem-import-de-valor: `format.ts` é avaliado pelo node nos testes; um import de valor (ou de `.tsx`) quebra todos os testes do arquivo, então só `import type` cabe ali
- interface armadilha lider-com-gap-zero: a SDK manda o gap do líder como 0, não como ausente; quem testar "gap nulo" para achar o líder nunca o encontra (`standingsGapCell` trata os dois)
- interface armadilha arredondamento-python-e-tela: `toFixed` afasta do zero no empate exato e o `format` do Python vai para o par; `format_number` usa Decimal com ROUND_HALF_UP para dar o mesmo texto da tela
- interface armadilha recusa-409-no-celular: `POST /api/pit` sem simulador responde 409 sem passar pelo feed; tela que chama a rota precisa mostrar `error`, como o painel do celular faz no aviso acima dos botões
- telemetria decisão desgaste-decidido-no-python: a escolha entre leitura do box e estimativa saiu do React e foi para `display_tire_wear`; a ponte manda `wear_pct` e `wear_estimated` por roda e não manda estimativa sem simulador, para a tela mostrar "--" em vez de "~100% est."; `TireCornerState` ganhou os dois campos, que só são preenchidos no processo dos overlays, por `apply_bridge_messages_to_state`
- telemetria decisão margem-so-em-margin-laps: `fuel.fuel_margin_laps` saiu do `state` da ponte; o contexto da IA e o OBS têm serializadores próprios e continuam com o nome deles
- telemetria armadilha estimativa-nunca-e-nula: `estimate_stint_status` sempre devolve um inteiro (100 sem voltas), então "sem estimativa" precisa ser decidido por quem chama, olhando `connected`
- interface rejeitado rodas-traduzidas-no-state: trocar `tires_summary` para "DE, TD" no `state.py` mudava de carona o overlay nativo do box e o texto que a IA repete em voz alta
- interface rejeitado virgula-no-tempo-de-volta: exigiria trocar `format_lap_time` do Python, que alimenta fala, overlays e OBS, fora desta SPEC

## Fora

- Overlays nativos (PySide6) e páginas do OBS: vocabulário e formatos deles são da SPEC overlays-portugues-coerentes; aqui só fica a tabela pronta para reuso.
- Revisão geral da Ajuda (SPEC ajuda-fiel-app): aqui só troca "Mock" por "demonstração".
- O botão "Avisar box" passar a marcar a parada: fica como pergunta ao usuário.
- Interface antiga em PySide6.

## Desenho

- `format.ts` é TypeScript puro, sem import de valor, para o pytest avaliar pelo node.
- `wear_pct`/`wear_estimated` entram no `_tire` da ponte, em `TireCornerState` (preenchidos no processo dos overlays por `apply_bridge_messages_to_state`) e em `telemetry.ts`; o serializador do OBS não leva pneus.

## Fechamento

2026-12-31 22:11 · branch spec/interface-vocabulario-numeros · base a325a53de2

- Contrato: 8 de 8 com prova
- Regras que já valiam e ganharam teste: alertas/desgaste-estimado, box/chat-so-com-pedido, overlays/margem-de-combustivel
- Suíte completa: 2246 testes em 124,2 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: interface (+vocabulario-de-piloto, +modo-demonstracao, +formato-unico-por-grandeza, +sem-dado-com-motivo, +botao-sem-acao-desabilitado, +box-diz-o-que-faz, decisão tabela-de-abreviacoes, decisão formato-de-cada-grandeza, decisão box-so-avisa, decisão resumo-de-rodas-traduzido-na-tela, armadilha format-ts-sem-import-de-valor, armadilha lider-com-gap-zero, armadilha arredondamento-python-e-tela, armadilha recusa-409-no-celular, rejeitado rodas-traduzidas-no-state, rejeitado virgula-no-tempo-de-volta); telemetria (+desgaste-num-campo-so, +margem-num-campo-so, decisão desgaste-decidido-no-python, decisão margem-so-em-margin-laps, armadilha estimativa-nunca-e-nula)
- Revisão: 9 achados
  - [bloqueia] frontend/src/views/AllInOneDashboardView.tsx:1228: "Melhor" e "Última" do All-in-One mostram o tempo de volta ausente sem motivo e formatado pelo Python, fora de fmtLapTime; o teste só confere a margem nessa tela → corrigido em frontend/src/views/AllInOneDashboardView.tsx (Melhor e Última com NoData, motivo no title e fmtLapTime); teste em tests/test_vocabulario_numeros.py
  - [importa] frontend/src/components/StandingsTable.tsx:61: o líder chega com gap_leader 0.0 e não nulo, então a linha dele mostra "--" com "sem diferença medida ainda" em vez da volta "V12"; nenhum teste passa pela linha do líder → corrigido em frontend/src/config/format.ts (standingsGapCell trata gap 0 do líder) e frontend/src/components/StandingsTable.tsx; teste test_lider_mostra_a_volta_e_os_outros_o_gap
  - [importa] src/telemetry/state.py:598: tires_summary "DE, TD" também vai para o contexto da IA e para o overlay nativo do box; a voz só sabe ler LF, RF, LR e RR por extenso, e o overlay é de outra SPEC → corrigido em src/telemetry/state.py (resumo voltou a "LF, RR") e a tradução foi para tiresSummaryLabel em frontend/src/config/format.ts
  - [menor] src/ui/vocabulary.py:69: format_number arredonda empate para o par e fmtNumber para cima (4,25 vira "4,2" e "4,3"); o teste de igualdade não tem amostra de empate → corrigido em src/ui/vocabulary.py (ROUND_HALF_UP) com amostras de empate no teste
  - [menor] src/telemetry/state.py:769: sem simulador a ponte sempre manda estimativa 100, então as telas mostram "~100% est." onde o Foco e o celular mostravam "--%"; o ramo sem dado nunca é alcançado → corrigido em src/ui/web_bridge.py (sem simulador não há estimativa) com teste test_sem_simulador_a_roda_fica_sem_desgaste
  - [menor] src/ui/web_bridge.py:1164: a segunda conferência de connected dentro de _exec nunca dispara e, se disparasse, daria 400 e não 409 → corrigido em src/ui/web_bridge.py (conferência morta removida)
  - [menor] frontend/src/views/AllInOneDashboardView.tsx:1331: carro à frente ou atrás com gap nulo aparece como "-- s" → corrigido em frontend/src/config/format.ts (fmtGapSeconds) e AllInOneDashboardView.tsx
  - [menor] frontend/src/views/AllInOneDashboardView.tsx:908: a tabela do All-in-One ainda escreve PIT e TOW; SOF, TC, ABS e ERS seguem sem title; o aviso do clique diz "Fast Repair ativado." e "Macro #1 (Entrando Box) enviada." → corrigido em AllInOneDashboardView.tsx (BOX, SAÍDA, GUINCHO, Força do grid), GridMapView.tsx, PitWallView.tsx (title em TC, ABS, ERS) e nos avisos de clique de src/ui/web_bridge.py
  - [menor] frontend/src/config/format.ts:296: fuelMissingHint sempre lista "média", mesmo no Foco e no celular, que não mostram a média → corrigido em frontend/src/config/format.ts (fuelMissingHint recebe os campos que o bloco mostra), FocusModeView.tsx e CompanionDashView.tsx
- Decidido sem o usuário: interface/box-diz-o-que-faz
