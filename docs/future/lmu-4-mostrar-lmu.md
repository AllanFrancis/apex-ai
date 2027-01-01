**Programa:** suporte-ao-lmu
**Ordem:** 4
**Depende de:** lmu-3-ler-lmu

O que é: os overlays e as telas passam a mostrar o LMU sem nenhum elemento que só existe no iRacing, e ganham o que o LMU tem a mais: energia virtual, pneus ao vivo por roda e classes de endurance.

Pedido do usuário (01/01/2027): "todas as partes dele (telemetria, box, alertas, IA, voz, overlays e interface) consultam essa mesma informação para se comportar de acordo." Sobre as perguntas do plano: "aceito as recomendações e decida por mim."

Áreas: overlays, interface. Porte provável: M.

Contexto do programa: docs/programs/suporte-ao-lmu.md.

Hoje (visto no código em 01/01/2027):
- os overlays não leem o simulador: consomem o RaceState, o OBS por serialize_obs_state e o Qt pelo WebSocket, reidratado em src/ui/overlay_host.py:128-316. Não há detecção de janela nem de processo do jogo; a visibilidade vem de connected, is_on_track e do box (src/ui/desktop/overlays.py:307-320).
- não existe esconder elemento por falta de dado, só troca por "--": a pílula de licença é sempre desenhada e sem iRating vira "R --" ou "R 2.5" (src/ui/desktop/flags.py:259-260; src/obs/overlay_server.py:392-395; padrões em state.py:206-207); "SOF" continua com valor vazio (src/obs/overlay_text.py:235-237; bo2_widgets.py:41-42); "INC 0" aparece sempre (overlay_text.py:268-271).
- campos do iRacing no payload: lic_letter, lic_str, ir_k, ir_delta por carro (overlay_server.py:76-79), sof_k, inc, inc_limit, car_left_right (:140-144), towing e meatball (:92-93); país ausente vira "IR" (:74, :368).
- radar e spotter usam só o enum car_left_right, 2 a 6 (overlay_server.py:920-934, :842; bo2_widgets.py:792-805; radar_widget.py:30-51) e o gap em segundos do relative.
- o cartão de box decodifica o plano marcado (overlay_host.py:281-312; extra_overlays.py:941-947) e o Mini Combustível usa pit_sv_flags & 0x10 (overlay_server.py:171).
- nas telas React: LicensePill cai em "R" sem letra (frontend/src/components/LicensePill.tsx:30); coluna "Licença · iRating" (StandingsTable.tsx:51,159); SOF some na TopBar com valor 0 (TopBar.tsx:113) e vira "--" no Pit Wall (PitWallView.tsx:874); incidentes "0x" sempre aparecem (PitWallView.tsx:407,874; GridMapView.tsx:34; AllInOneDashboardView.tsx:768); botões de chat 1 a 6, "Reparo rápido" e "Para-brisa" (config/format.ts:390-404); filtros "Online oficial/não oficial" (TelemetryView.tsx:122,189-191).
- o desenho dos overlays existe duas vezes, em Python (Qt) e em JavaScript (OBS); as páginas obs/*.html são geradas pelas funções _html_*.
- /api/pit aceita fuel, tires_*, windshield, fast_repair, clear, box_this_lap e chat (src/ui/web_bridge.py:1062-1126).

Regras propostas:
- cada elemento que depende de um conceito do jogo aparece só quando a capacidade do jogo ativo o declara: pílula de licença e iRating, SOF, ganho de iRating, incidentes, reboque, bandeira de reparo, botões de chat, reparo rápido, para-brisa, botões de comando de box, cartão do plano de box, ambiente online oficial.
- a regra vale igual no Qt, no OBS e no React, lida do mesmo "capabilities" do quadro de estado.
- no LMU a Classificação e o Relativo mostram a classe de endurance com cor fixa por classe e o piloto ao volante.
- radar e spotter funcionam no LMU com o lado calculado pelo leitor; os widgets não mudam.
- cartão de pneus: no LMU mostra composto, desgaste e temperatura por roda, ao vivo, sem a marca de "estimado".
- energia virtual: aparece ao lado do combustível no Mini Combustível, no painel e no Pit Wall quando o carro a usa; o limite do stint é o menor entre combustível e energia.
- a pré-visualização do OBS usa uma amostra do jogo ativo.
- a Barra do Box no LMU não mostra excesso de velocidade, porque o jogo não informa o limite.

Regras existentes que esta fase toca: overlays/radar-de-proximidade, overlays/standings-multiclasse, overlays/pit-lane-excesso, overlays/cartoes-de-contexto, overlays/obs-preview-nao-cobre-o-real, overlays/margem-de-combustivel, overlays/cartao-mapa-sem-fora-do-mundo, overlays/texto-em-portugues, overlays/cartao-pneus-mostra-pneu, overlays/mapa-mesma-orientacao; interface/vocabulario-de-piloto, interface/formato-unico-por-grandeza, interface/botao-sem-acao-desabilitado, interface/box-diz-o-que-faz.

Como se prova:
- com o simulado do LMU, nenhum overlay e nenhuma tela mostra licença, iRating, SOF, INC, reboque, chat ou reparo rápido (testes do payload e do texto dos overlays, nos dois desenhos).
- com o iRacing, as telas e os overlays ficam iguais aos de hoje.
- energia virtual e pneus ao vivo aparecem no simulado do LMU com os valores do estado.

Cuidados:
- todo elemento escondido tem de ser escondido nos dois desenhos (Python e JavaScript).
- frontend/dist não é versionado: compilar para conferir no app.
- as janelas sempre no topo só cobrem jogo em janela sem borda; o LMU em tela cheia exclusiva não foi verificado.
- o mapa da pista no LMU depende dos eixos apurados na fase 3.
