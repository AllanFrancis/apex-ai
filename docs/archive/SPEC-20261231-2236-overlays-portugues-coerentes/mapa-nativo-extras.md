EX = src/ui/desktop/extra_overlays.py, OV = src/ui/desktop/overlays.py, HOST = src/ui/overlay_host.py. As linhas do pedido estao defasadas neste arquivo: valem as daqui.

## Onde a mudanca entra (texto exato desenhado)
Pit Lane Bar, `PitLaneBarWidget.paintEvent` (EX:114):
- velocidade `f"{speed:.0f}"` (EX:164) e `f"/ {limit:.0f} km/h"` (EX:172).
- selo "LIMITADOR ON" (EX:184) / "LIMITADOR OFF" (EX:189).
- direita: `f"OBR {rep_req:.0f}s"` (EX:198), `f"OPC {rep_opt:.0f}s"` (EX:200), `f"BOX {stop_sec:.1f}s"` (EX:202), "SEM REPAROS" (EX:204).
- rodape: "PARADO NO BOX" / "PIT ROAD" (EX:243); `f"STOP {stop_sec:.1f}s"` (EX:245), `f"OPC {rep_opt:.0f}s"` (EX:247), `f"LIM {limit:.0f}"` (EX:249).
- 60 km/h assumido: `float(self._state.pit.pit_speed_limit_kph or 60.0)` (EX:131), sem aviso; exemplo destravado 58/60 (EX:122-127). Limiares: over = speed > limit+2, warn = limit-1,5..limit+2 (EX:140-141); pisca a 4 Hz (EX:142).
Delta, `DeltaBarWidget.paintEvent` (EX:283):
- `f"{d_best:+.3f}s"` ou vazio "--.---" (EX:310); verde se <= 0, vermelho se > 0, cinza #94a3b8 sem dado (EX:299-311); barra satura em 1,5 s (EX:327).
- rodape `f"MELHOR {d_best:+.3f}"` / "MELHOR --" (EX:344), `f"ÓTIMO {d_opt:+.3f}"` / "ÓTIMO --" (EX:345): sem "s", ao contrario do valor central.
Mini combustivel, `MiniFuelWidget.paintEvent` (EX:382):
- "TANQUE" `f"{tank:.1f} L"` (EX:426-429); "AUTONOMIA" `f"{laps_rem:.1f}v"` ou "--" (EX:435-438); "MARGEM" (EX:445).
- margem `f"{margin:+.1f}v"`, verde >= +0,5, amarelo >= -1,0, vermelho abaixo; a borda do painel segue a mesma faixa (EX:404-407). Sem margem e autonomia <= 1,5 v: "CRÍTICO" (EX:408-409); senao "--" cinza (EX:411).
- rodape `f"BOX: +{pit_fuel:.0f} L"` (EX:456) / "BOX: SEM FUEL" (EX:459); `f"{avg_l:.2f} L/v"` / "-- L/v" (EX:462).
Frente & Tras, `GapRivalsWidget.paintEvent` (EX:1202), tupla montada em `_make_card` (EX:1217-1235):
- cabecalho "NA PISTA  ·  FRENTE & TRÁS" (EX:1251); rotulos "À FRENTE" / "ATRÁS" (EX:1238-1239).
- gap `f"{sign}{gap_abs:.2f}s"`, 2 casas, sinal fixo "+" a frente e "-" atras, vazio "—" (EX:1222). Cor: verde #4ade80 a frente, vermelho #f87171 atras, amarelo #fbbf24 se < 1,0 s (EX:1221, EX:1234, EX:1238-1239); borda laranja no cartao e no painel (EX:1245, EX:1263).
- tendencia: `f"▲ {diff:.2f}s"` se diff <= -0,05 (sai "▲ -0.12s"), `f"▼ +{diff:.2f}s"` se >= +0,05 (EX:1226-1231); janela de 4 s, minimo 0,8 s (EX:1161-1163). Mesma seta para frente e atras. Desenhada em cinza #94a3b8, sem cor propria (EX:1292).
- meta `f"{trend_txt} · {lap_txt}"` ou `f"Últ {lap_txt}"`, volta vazia "-:--.---" (EX:1232-1233); selo `f"P{pos_n} #{r.car_number}"` (EX:1224).
- sem carro: ("--", "Sem tráfego", "—", "—") em #64748b (EX:1219). Exemplo destravado com textos fixos "+0.68s", "▲ -0.14s · 1:33.5" (EX:1213-1214): mudar o formato exige mudar tambem estas duas linhas.
Cartoes de contexto, `ApexAIOverlayWidget._draw_context_card` (EX:684):
- titulos "GRID / RELATIVE", "COMBUSTÍVEL", "PNEUS", "MAPA DA PISTA", "CLIMA & VENTO", "PLANO DE BOX" (EX:690-697).
- grid: `f"SOF {state.sof:,}"` / "SOF --" (EX:709), `f"P{pos}/{total}"` / "--" (EX:710), "Sem dados de grid disponíveis." (EX:736), `f"P{pos}"`, `f"#{num}"` (EX:748-750), gap "VOCÊ" / `f"{gap:+.1f}s"` / "--" (EX:755); cor: gap < 0 verde, senao amarelo, inclusive o vazio (EX:756).
- combustivel: `f"Média: {avg_txt}"` com "-- L/v" (EX:765-767); "TANQUE" `f"{lvl_l:.1f} L"`, "AUTONOMIA" `f"{laps_rem:.1f} v"`, "MARGEM" `f"{margin:+.1f} v"` com espaco antes do v, vazio "--" (EX:772-776); margem verde >= 0, vermelha no resto, inclusive vazia (EX:777).
- pneus: `f"Stint {stint_laps}v · {comp_txt}"` com "CHUVA"/"SECO" (EX:804-806); cantos "FL","FR","RL","RR" (EX:811-814); desgaste `f"{..:.0f}%"` / "--%" (EX:824), verde >= 65 ou desconhecido, amarelo >= 35 (EX:825); "-- bar" (EX:828), "--°C" (EX:829).
- mapa: `f"Pit → P{...}"` (EX:839), "Mapeando traçado da pista..." (EX:850).
- clima: "PISTA / AR", "CHUVA", "VENTO", vento vazio "--" (EX:907-917).
- box: "COMBUSTÍVEL", "PNEUS", "PARA-BRISA", "FAST REPAIR" com "OFF", "LIMPAR", "ATIVO" (EX:935-938); `f"Reparo: {..:.0f}s / opc {..:.0f}s"` (EX:954).
- cabecalho fixo "APEX AI" (EX:1054).
Spotter: nao esta nestes arquivos. `Bo2SpotterRejoinWidget` vem de src/ui/desktop/bo2_widgets.py (OV:11-18): abrir depois.

## Trava e etiqueta ARRASTE
- `OverlayContainerWindow.paintEvent` (OV:116): so destravado; moldura tracejada #38bdf8 e etiqueta `f"⠿ ARRASTE: {self.overlay_title}"` (OV:133), em retangulo de no maximo 220 px de largura e 18 de altura, fonte 8 (OV:127-132). Texto maior para dizer como travar precisa de mais largura ou segunda linha.
- titulos passados a janela, em caixa alta: "STANDINGS BO2", "RELATIVE BO2", "SPOTTER / REJOIN", "INPUTS 60HZ", "RADAR PROXIMIDADE", "PIT LANE BAR", "DELTA BAR F1", "DELTA FRENTE & TRÁS", "MINI COMBUSTÍVEL", "MAPA DA PISTA" (OV:186-196).
- a janela nao tem atalho nem botao: travada e `WindowTransparentForInput` (OV:102-103) e nunca aceita foco (OV:100). Destravar liga o modo exemplo dos widgets (OV:106-107) e mostra todos os ligados, mesmo sem simulador (OV:283-284).
- quem alterna: botao do frontend, frontend/src/views/OverlaysObsView.tsx:132 (rotulos em :149); comando de voz, src/actions/command_router.py:1350-1352; menu e bandeja da janela antiga, src/ui/desktop/window.py:954-1012 e src/ui/desktop/settings_dialog.py:335. Atalho de teclado para travar: procurei `QShortcut` em src/ui, so ha F11 e F1 (src/ui/desktop/window.py:203-204). Nao existe.
- no host a trava chega so pela configuracao: `manager.apply_config(ov_msg)` quando o JSON de `overlays` muda (HOST:495-499). Posicao arrastada volta por PATCH com `_silent` (HOST:418-419).

## Posicoes e tamanhos de fabrica
- `DEFAULT_OVERLAY_CONFIG` (OV:31-48), w x h: standings 650x318, relative 530x276, spotter_rejoin 480x78, inputs 540x116, radar 260x260, pit_lane 460x88, delta_bar 360x74, gap_rivals 340x96, mini_fuel 300x84, track_map 320x260, apex_ai 420x148. Todos com x e y None e desligados; locked True, scale 1.0, opacity 0.96.
- `_default_position(oid, w, h)` (OV:234-257): standings canto superior esquerdo (24, 34); relative inferior direito; spotter centro y=18; radar centro da tela; pit_lane centro y=190 (OV:246); delta_bar centro y=104; gap_rivals centro y=186 (OV:250); mini_fuel inferior esquerdo; track_map esquerda no meio; apex_ai superior direito y=24; inputs cai no ramo geral, centro embaixo (OV:257).
- sobreposicao confirmada: pit_lane ocupa y 190-278 e gap_rivals 186-282, os dois centrados. Pit Lane so aparece no pit road (OV:289-290) e Frente & Tras com `is_on_track` (OV:291): a confirmar se `is_on_track` vale no pit road (src/telemetry/state.py, abrir depois).
- posicao salva e respeitada; so volta a de fabrica se x ou y faltar ou o retangulo sair de todas as telas (OV:343-354). `reset_positions` (OV:380-393) regrava x, y, w, h e o host confirma (HOST:432-441).
- config/settings.default.yaml:111-184 diverge do codigo: standings 620x310 em (24, 34) e ligado; relative 490x272 em (2046, 1096) e ligado; spotter em (1040, 18); inputs 470x98 em (1045, 1268) e ligado; apex_ai h 116. Sao coordenadas de um monitor 2560x1440 gravadas como padrao. Os outros seis batem com o codigo.

## O que nao pode quebrar
- escala e opacidade limitadas em `_merge_config` (OV:213-232); cada widget recalcula `sc` pela largura (EX:119, EX:288, EX:387, EX:1207).
- os widgets so repintam quando a assinatura muda (EX:100-112, EX:275-281, EX:371-380, EX:1185-1195): campo novo no texto precisa entrar na assinatura.
- `display_fuel_margin_laps` e a unica fonte da margem (EX:398, EX:764).

## Testes
- tests/test_telas_e_overlays.py:148-172 captura `drawText` do Mini Combustivel e exige "+0.0v" e "-0.5v" exatos e ausencia de "CRÍTICO": mudar o formato da margem quebra aqui.
- tests/test_telas_e_overlays.py:67-74 exige o literal `proj.get("traffic_status") == "TRÁFEGO"` em EX (EX:838).
- tests/test_telas_e_overlays.py:106-110 le o texto de `_do_reset` em HOST.
- tests/test_revisao_distribuicao.py:594-616 exige YAML igual a `DEFAULT_OVERLAY_CONFIG` em scale, opacity, linhas e nos seis overlays radar, pit_lane, delta_bar, gap_rivals, mini_fuel, track_map: mudar tamanho de um deles muda os dois lados.
- tests/test_revisao_overlays_qt.py:181 (tendencia recomeca ao trocar de carro), :207 (`_pick_on_track` ignora pit road e rebocado), :290 (cartao mapa), :378 (lista dos 11).
- tests/test_v210_visual_pro_overlays_and_map.py:148-229 pinta Frente & Tras em exemplo e captura textos; confere "R --" (:229), que vem de bo2_widgets.
- tests/test_overlays_v2_and_tray.py:61-111 registra os widgets; tests/test_disconnect_and_overlays.py:77 cobre `_should_show_overlay`.
- nao achei teste que fixe `_default_position`, "ARRASTE", "LIMITADOR", "SEM FUEL", "PIT ROAD", "OBR"/"OPC"/"STOP" nem os textos dos cartoes.

## Armadilhas
- sinal do gap: `gap_to_player_sec > 0` e carro a frente (EX:1143). O cartao de grid mostra o valor cru, entao a frente sai "+" amarelo e atras "-" verde (EX:755-756), o oposto de Frente & Tras.
- o cartao de grid usa `gap_to_leader_sec` quando falta o gap ao piloto (EX:719): mistura duas grandezas na mesma coluna.
- "v" colado no mini (EX:407, EX:438) e com espaco no cartao (EX:773-776).
- sao cinco marcadores de vazio so neste arquivo: "--", "--.---", "—", "-:--.---", "--%"; nenhum com motivo.
- ponto decimal em tudo (f-string); virgula decimal pede um formatador comum. Procurei um em EX e nao ha: so `format_lap_time`, de src/telemetry/state.py (EX:19).
