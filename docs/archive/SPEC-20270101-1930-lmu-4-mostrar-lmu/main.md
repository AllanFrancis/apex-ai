# SPEC-20270101-1930-lmu-4-mostrar-lmu: Lmu 4 mostrar lmu

**Porte:** M | **Áreas:** overlays, interface | **Branch:** spec/lmu-4-mostrar-lmu | **Base:** main
**Programa:** suporte-ao-lmu
**Ordem:** 4
**Depende de:** lmu-3-ler-lmu

## Pedido

> O que é: os overlays e as telas passam a mostrar o LMU sem nenhum elemento que só existe no iRacing, e ganham o que o LMU tem a mais: energia virtual, pneus ao vivo por roda e classes de endurance.
>
> Pedido do usuário (01/01/2027): "todas as partes dele (telemetria, box, alertas, IA, voz, overlays e interface) consultam essa mesma informação para se comportar de acordo." Sobre as perguntas do plano: "aceito as recomendações e decida por mim."
>
> Áreas: overlays, interface. Porte provável: M.
>
> Contexto do programa: docs/programs/suporte-ao-lmu.md.
>
> Hoje (visto no código em 01/01/2027):
> - os overlays não leem o simulador: consomem o RaceState, o OBS por serialize_obs_state e o Qt pelo WebSocket, reidratado em src/ui/overlay_host.py:128-316. Não há detecção de janela nem de processo do jogo; a visibilidade vem de connected, is_on_track e do box (src/ui/desktop/overlays.py:307-320).
> - não existe esconder elemento por falta de dado, só troca por "--": a pílula de licença é sempre desenhada e sem iRating vira "R --" ou "R 2.5" (src/ui/desktop/flags.py:259-260; src/obs/overlay_server.py:392-395; padrões em state.py:206-207); "SOF" continua com valor vazio (src/obs/overlay_text.py:235-237; bo2_widgets.py:41-42); "INC 0" aparece sempre (overlay_text.py:268-271).
> - campos do iRacing no payload: lic_letter, lic_str, ir_k, ir_delta por carro (overlay_server.py:76-79), sof_k, inc, inc_limit, car_left_right (:140-144), towing e meatball (:92-93); país ausente vira "IR" (:74, :368).
> - radar e spotter usam só o enum car_left_right, 2 a 6 (overlay_server.py:920-934, :842; bo2_widgets.py:792-805; radar_widget.py:30-51) e o gap em segundos do relative.
> - o cartão de box decodifica o plano marcado (overlay_host.py:281-312; extra_overlays.py:941-947) e o Mini Combustível usa pit_sv_flags & 0x10 (overlay_server.py:171).
> - nas telas React: LicensePill cai em "R" sem letra (frontend/src/components/LicensePill.tsx:30); coluna "Licença · iRating" (StandingsTable.tsx:51,159); SOF some na TopBar com valor 0 (TopBar.tsx:113) e vira "--" no Pit Wall (PitWallView.tsx:874); incidentes "0x" sempre aparecem (PitWallView.tsx:407,874; GridMapView.tsx:34; AllInOneDashboardView.tsx:768); botões de chat 1 a 6, "Reparo rápido" e "Para-brisa" (config/format.ts:390-404); filtros "Online oficial/não oficial" (TelemetryView.tsx:122,189-191).
> - o desenho dos overlays existe duas vezes, em Python (Qt) e em JavaScript (OBS); as páginas obs/*.html são geradas pelas funções _html_*.
> - /api/pit aceita fuel, tires_*, windshield, fast_repair, clear, box_this_lap e chat (src/ui/web_bridge.py:1062-1126).
>
> Regras propostas:
> - cada elemento que depende de um conceito do jogo aparece só quando a capacidade do jogo ativo o declara: pílula de licença e iRating, SOF, ganho de iRating, incidentes, reboque, bandeira de reparo, botões de chat, reparo rápido, para-brisa, botões de comando de box, cartão do plano de box, ambiente online oficial.
> - a regra vale igual no Qt, no OBS e no React, lida do mesmo "capabilities" do quadro de estado.
> - no LMU a Classificação e o Relativo mostram a classe de endurance com cor fixa por classe e o piloto ao volante.
> - radar e spotter funcionam no LMU com o lado calculado pelo leitor; os widgets não mudam.
> - cartão de pneus: no LMU mostra composto, desgaste e temperatura por roda, ao vivo, sem a marca de "estimado".
> - energia virtual: aparece ao lado do combustível no Mini Combustível, no painel e no Pit Wall quando o carro a usa; o limite do stint é o menor entre combustível e energia.
> - a pré-visualização do OBS usa uma amostra do jogo ativo.
> - a Barra do Box no LMU não mostra excesso de velocidade, porque o jogo não informa o limite.
>
> Regras existentes que esta fase toca: overlays/radar-de-proximidade, overlays/standings-multiclasse, overlays/pit-lane-excesso, overlays/cartoes-de-contexto, overlays/obs-preview-nao-cobre-o-real, overlays/margem-de-combustivel, overlays/cartao-mapa-sem-fora-do-mundo, overlays/texto-em-portugues, overlays/cartao-pneus-mostra-pneu, overlays/mapa-mesma-orientacao; interface/vocabulario-de-piloto, interface/formato-unico-por-grandeza, interface/botao-sem-acao-desabilitado, interface/box-diz-o-que-faz.
>
> Como se prova:
> - com o simulado do LMU, nenhum overlay e nenhuma tela mostra licença, iRating, SOF, INC, reboque, chat ou reparo rápido (testes do payload e do texto dos overlays, nos dois desenhos).
> - com o iRacing, as telas e os overlays ficam iguais aos de hoje.
> - energia virtual e pneus ao vivo aparecem no simulado do LMU com os valores do estado.
>
> Cuidados:
> - todo elemento escondido tem de ser escondido nos dois desenhos (Python e JavaScript).
> - frontend/dist não é versionado: compilar para conferir no app.
> - as janelas sempre no topo só cobrem jogo em janela sem borda; o LMU em tela cheia exclusiva não foi verificado.
> - o mapa da pista no LMU depende dos eixos apurados na fase 3.

## Contrato

- [x] nova overlays/so-mostra-o-que-o-jogo-tem: Nos overlays nativos e nas páginas do OBS, o elemento que depende de um conceito do jogo só aparece quando a capacidade do jogo ativo o declara: pílula de licença e iRating e SOF (`rating`), bandeira do país (`country`, capacidade nova só do iRacing, suposto), incidentes, reboque, bandeira de reparo, delta ótimo, tempo de reparo e plano de box. O espaço do que some vai para o nome do piloto; no lugar de SOF e incidentes não fica "--" nem zero. O estado do OBS leva `game` e `caps`; quadro sem `caps` é do iRacing. Com o iRacing nada muda
- [x] nova overlays/energia-virtual: No carro que usa energia virtual, o Mini Combustível (nativo e OBS) mostra "ENERGIA 62% · 7,4 v" no rodapé, onde o iRacing mostra o plano de box, e a autonomia e a margem são as do que acabar primeiro, combustível ou energia, com o rótulo da autonomia dizendo quando é a energia que limita (suposto). Carro do LMU sem energia deixa o rodapé só com a média de consumo
- [x] nova interface/so-mostra-o-que-o-jogo-tem: As telas React e a interface antiga escondem, pelo mesmo `capabilities` do quadro de estado, o que o jogo ativo não tem: licença, iRating, força do grid, ganho de iRating, país, incidentes, guincho, bandeira de reparo, delta ótimo, botões e resumo do box, botões de chat e reparos. Onde havia botões de box no Pit Wall e no painel do celular, uma linha diz que no jogo ativo o box se marca no próprio jogo (suposto). Na Telemetria, os filtros "Oficial" e "Não oficial" viram um só, "Online", no jogo sem sessão oficial (suposto)
- [x] nova interface/energia-e-pneus-ao-vivo: Pit Wall, Modo Foco, painel do celular e All-in-One mostram a energia virtual (porcentagem e voltas) junto do combustível quando o carro a usa, e cada roda com composto, temperatura e desgaste da pista no jogo que os informa, sem marca de estimativa nem "na última parada"
- [x] muda overlays/pit-lane-excesso: A Barra do Box acusa excesso acima de 2 km/h do limite. Sem limite informado pela pista, assume 60 km/h e avisa que é suposto: "/ ~60 km/h" ao lado da velocidade e "LIMITE ~60 (suposto: pista não informou)" no rodapé, no nativo e no OBS. No jogo que não informa limite nenhum (Le Mans Ultimate), não há limite, excesso nem barra de limite: só velocidade, limitador e tempo parado
- [x] muda overlays/cartao-pneus-mostra-pneu: O cartão PNEUS do OBS mostra o desgaste das quatro rodas (DE, DD, TE, TD) lido de `wear_pct` e `wear_estimated` (telemetria/desgaste-num-campo-so), com "~" na estimativa, as voltas do stint e o composto; o plano de box (ABASTECER, LIMITE DO BOX, REPARO) fica só no cartão PLANO DE BOX; o cartão nativo lê os mesmos dois campos. No jogo que informa o pneu na pista, os dois mostram também composto e temperatura de cada roda
- [x] muda overlays/margem-de-combustivel: Em corrida, a margem de combustível dos overlays, do OBS e das telas é a do cálculo de combustível até o fim, que vale também para corrida por tempo; fora de corrida, é a autonomia menos as voltas da sessão, e sem limite de voltas aparece "--" (suposto). No carro com energia virtual, autonomia e margem são as menores entre combustível e energia
- [x] muda overlays/obs-preview-nao-cobre-o-real: O preview (`?preview=1` ou o botão do app) troca a telemetria por dados de exemplo só quando o jogo está desconectado; o botão não é gravado nas configurações. A amostra é a do jogo ativo: no Le Mans Ultimate, Le Mans com Hypercar, LMP2 e LMGT3, energia virtual e pneu por roda
- [x] muda overlays/cartoes-de-contexto: O overlay Apex AI abre cartões (grid, combustível, pneus, mapa, clima, box) conforme palavras da conversa só se `show_context_cards` estiver ligado, e os fecha 14 s depois da última fala. No OBS, `?cards=1` ou `?cards=0` na URL vale mais que a configuração. No jogo que não informa o plano de box, a conversa sobre box não abre o cartão dele

## Memória

- overlays decisão autonomia-do-que-acaba-primeiro: display_range e range_lasts_to_finish, em state.py, decidem se é o tanque ou a energia que limita, para overlays, OBS, telas e faixas; compute_fuel_strategy continua só do combustível, porque o cálculo de litros do box depende dele
- overlays decisão le-mans-fora-do-catalogo: o desenho de Le Mans só serve à prévia do OBS; no catálogo de pistas ele apareceria também no iRacing antes da primeira volta
- interface decisão laps-remaining-so-do-tanque: a ponte manda laps_remaining só do combustível e a autonomia que limita em range_laps e range_limit, porque o processo dos overlays refaz a conta com os dois
- overlays armadilha quadro-sem-caps-e-iracing: página do OBS e tela que recebem estado sem a lista de capacidades mostram tudo do iRacing; capacidade nova entra também em default_caps, que sai da tabela de game.py
- interface armadilha conta-de-litros-nao-ve-energia: can_finish_without_pit e fuel_to_add_l só olham o tanque; quem os mostrar no LMU confere range_limit antes de dizer que dá até o fim
- overlays rejeitado traco-no-lugar-do-que-falta: mostrar "--" onde o jogo não tem o dado faria a tela parecer com defeito; o elemento some e o nome do piloto ganha o espaço
- projeto decisão fluxo-capacidade-na-tela: tabela GAMES (game.py) → RaceState.supports no Qt, caps no estado do OBS e capabilities no quadro da ponte → hasCap nas telas e ovHas nas páginas; elemento de um jogo só consulta aí

## Fora

- o LMU em tela cheia com os overlays por cima, e os valores reais de energia, pneu e posição nas telas: conferência com o jogo aberto, pendente do usuário
- alertas e banners de amarela geral, limite de pista e danos: lmu-5; prompt e respostas da IA: lmu-6; textos de Ajuda, Créditos, atalhos e descrições de configuração: lmu-7

## Fechamento

2027-01-01 19:51 · branch spec/lmu-4-mostrar-lmu · base 029fc02434

- Contrato: 9 de 9 com prova
- Suíte completa: 2898 testes em 173,2 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: overlays (+so-mostra-o-que-o-jogo-tem, +energia-virtual, ~pit-lane-excesso, ~cartao-pneus-mostra-pneu, ~margem-de-combustivel, ~obs-preview-nao-cobre-o-real, ~cartoes-de-contexto, decisão autonomia-do-que-acaba-primeiro, decisão le-mans-fora-do-catalogo, armadilha quadro-sem-caps-e-iracing, rejeitado traco-no-lugar-do-que-falta); interface (+so-mostra-o-que-o-jogo-tem, +energia-e-pneus-ao-vivo, decisão laps-remaining-so-do-tanque, armadilha conta-de-litros-nao-ve-energia); projeto (decisão fluxo-capacidade-na-tela)
- Revisão: 7 achados
  - [bloqueia] src/ui/desktop/analytics_dialog.py:486: na interface antiga com o LMU ativo, a janela de análise pós-corrida continua mostrando incidentes: "0x" em cada sessão, o cartão INCIDENTES (linha 325) e "Corrida limpa" / "Atenção ao SR" (linhas 553-554), além de "ONLINE NÃO-OFICIAL"; o arquivo não foi tocado e interface/so-mostra-o-que-o-jogo-tem manda a interface antiga esconder incidentes → corrigido, a análise pós-corrida da interface antiga esconde incidentes e o selo diz só ONLINE no jogo sem esses conceitos
  - [importa] src/ui/desktop/analytics_dialog.py:278: na mesma janela o filtro "Online" só busca `online_official`, e o leitor do LMU grava toda sessão online como `online_unofficial` (lmu_convert.py:114): com o LMU ativo, "Online" sempre diz "Sem sessões neste filtro"; o filtro único "Online" só foi feito na tela React → corrigido, o filtro Online dessa janela busca online_unofficial no jogo sem sessão oficial
  - [importa] frontend/src/views/AllInOneDashboardView.tsx:447: no LMU com a energia acabando antes do combustível, "Abastecer" e "Estratégia · Abastecer" mostram "OK" em verde ao lado de margem negativa, porque `can_finish_without_pit` só olha o tanque; caso rodado: tanque para 10 voltas, energia para 1,2, faltando 8, dá margem -6,8 e can_finish True → corrigido, com a energia acabando antes do fim o All-in-One escreve ENERGIA no lugar de OK
  - [importa] src/ui/desktop/window.py:1481: na interface antiga a faixa "JANELA DE PIT: VOLTAS x–y" e o aviso de combustível crítico usam `fuel.laps_remaining`, e não `display_range`; no mesmo caso (volta 5, energia para 1,2 volta) a faixa manda parar nas voltas 13–15 enquanto a autonomia ao lado diz 1,2 → corrigido, a janela de pit e o aviso crítico da interface antiga usam display_range e range_lasts_to_finish
  - [menor] src/ui/web_bridge.py:227: o banner das telas React também só olha o combustível: com energia para 1,2 volta e tanque para 10, nenhum aviso aparece, embora a autonomia exibida seja 1,2 → corrigido, a faixa das telas React fala da energia virtual quando é ela que acaba primeiro
  - [menor] frontend/src/views/AllInOneDashboardView.tsx:400: com o iRacing, All-in-One, painel do celular e Modo Foco ganharam dicas ao passar o mouse que não existiam (autonomia; temperatura da última parada nos dois primeiros); o contrato não declara essa mudança no iRacing → corrigido, as dicas novas só aparecem com energia limitando ou pneu lido na pista; com o iRacing nada mudou
  - [menor] frontend/src/views/OverlaysObsView.tsx:120: com o LMU ativo, a tela Overlays e OBS ainda diz "Controle os 11 overlays sobre o iRacing (Borderless)" → fica para a lmu-7, que é a demanda dos textos de tela e das descrições de configuração e de overlays
- Decidido sem o usuário: interface/so-mostra-o-que-o-jogo-tem
