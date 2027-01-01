ATENCAO: as linhas "BO2:NNN" do texto da SPEC estao defasadas (~+85 a +125). Use as daqui.

## Onde a mudanca entra (texto desenhado, arquivo:linha, texto exato)
Standings — Bo2StandingsWidget.paintEvent (src/ui/desktop/bo2_widgets.py:251):
- vazio de grid: "Aguardando grid da sessão..." (bo2_widgets.py:264)
- barra de sessao: state.session_type or "Race" cru da SDK (bo2_widgets.py:289, :295); f"Lap {laps_est}" com laps_est "5/~20" ou "5/~" (bo2_widgets.py:290-296); relogio _fmt_mmss (bo2_widgets.py:297)
- cabecalhos de coluna em _draw_col_headers: "BEST" :334, "LAST" :336, "GAP" :337, "Δ" :339, "STINT" :340 (bo2_widgets.py:330-340)
- subcabecalho monoclasse: nome da classe com fallback "Class" (bo2_widgets.py:345), caixa "SOF" (:364), valor format_irating_k ou "--" se sof<100 (:367)
- multiclasse: fallback f"Class {cid}" (bo2_widgets.py:242); f"SOF {..}" ou "SOF --" (bo2_widgets.py:416)
- numero do carro f"#{car_number}" com fallback f"#{car_idx}" (bo2_widgets.py:484)
- melhor/ultima volta: _fmt_lap_short (bo2_widgets.py:525, :536); roxo #d8b4fe = melhor geral, verde #4ade80 = melhor da classe/pessoal, so cor (bo2_widgets.py:516-533)
- GAP: lider f"L{max(1, entry.lap)}" em corrida, senao "0.0"; demais f"+{gap:.1f}" se >0, "0.0" se <=0, "--" se None (bo2_widgets.py:540-545). 1 casa, ponto decimal, sem "s"
- Δ: f"{d_sec:+.1f}" = ultima do rival menos a do piloto; verde se >0 (rival mais lento), vermelho se <=0 (bo2_widgets.py:548-552)
- STINT: "TOW" :561, "PIT" :566, "OUT" :571, senao f"L{max(1, entry.stint_laps)}" em amarelo (bo2_widgets.py:557-575)

Relative — Bo2RelativeWidget.paintEvent (bo2_widgets.py:601):
- vazio: "Aguardando carros na pista..." (bo2_widgets.py:614)
- cabecalho: f"PISTA {track_temp_c:.0f}°C" :621; f"SOF {sof_txt}" com "--" :622-623; incidentes f"×{n}/{lim}" com "∞" sem limite, sem rotulo :624-625; hora "%H:%M" :626
- posicao str(disp_pos or "-") — marcador de vazio "-" de um traco so (bo2_widgets.py:688)
- selo "PIT"/"OUT" (bo2_widgets.py:707); ultima volta _fmt_lap_short (:735)
- gap f"{abs(gap_to_player_sec):.1f}" SEM sinal, 1 casa; jogador e gap None nao desenham nada (bo2_widgets.py:739-742)
- rodape: session_type or "Race" :750; total de carros :752; f"Lap {laps_est}" :753-758; _fmt_mmss :759

Rejoin — Bo2SpotterRejoinWidget.paintEvent (bo2_widgets.py:779):
- pilula "HOLD" :821, "Caution" :823, "Clear" :825; numero f"{rejoin_gap:.1f}" sem unidade, ou "9.9+" se None (bo2_widgets.py:831-835)
- barras laterais do spotter: laranja #ff9f1c = carro ao lado, vermelho #ff3b30 + 2a barra = dois carros (bo2_widgets.py:798-815); aqui ha forma alem da cor

Radar — ForzaRadarWidget.paintEvent (src/ui/desktop/radar_widget.py:261): NAO desenha texto nenhum.
Inputs — InputsTelemetryWidget: legenda "● ACEL", "● FREIO", "● EMBR" (src/ui/desktop/inputs_widget.py:124-126); "ABS" :138; pedais f"{pct}" sem % :219 com letras "C","B","T" em ingles :208-210, :237; marcha "R"/"N"/numero :255; velocidade inteira :262; "KM/H" :266; volante f"{steer_deg:+.0f}°" :307
Mapa — TrackMapWidget.paintEvent (src/ui/desktop/track_map_widget.py:108): "Aguardando sessão para desenhar o mapa..." :124; "Gravando traçado da pista\n(complete 1 volta limpa)..." / "Gravando traçado..." :130; etiqueta "BOX" :189; pilula f"BOX → P{pos}  ·  {traffic_status}{gap_txt}" :254; sem projecao, nome da pista em maiusculas, preview "INTERLAGOS" :260

## Assinaturas que a mudanca usa ou altera
- _fmt_mmss(seconds: float | None) -> str: "--:--" se None ou <0 (bo2_widgets.py:32-38); so usado em :297 e :759
- _fmt_lap_short(seconds: float | None) -> str: "-:--.---" se None ou <=0 (bo2_widgets.py:41-44); usado em :525, :536, :735
- format_lap_time devolve "--:--.---" (nono marcador, nunca chega a tela por aqui): src/telemetry/state.py:778-781
- format_irating_k(None|<=0) -> "-.-k": src/telemetry/irating_calc.py:223-227; os widgets trocam por "--" antes (bo2_widgets.py:367, :416, :622)
- _format_projection_gap(proj: dict[str, Any]) -> str: " +2.4s" (a frente) ou " -1.2s" (atras) quando TRÁFEGO, o menor dos dois; "" se >=50 s (track_map_widget.py:29-45). Unico gap destes 4 arquivos com sinal e com "s"
- RadarCarBlip(side, lane_idx, gap_sec, severity: "far"|"near"|"danger") (radar_widget.py:14-20); compute_radar_blips(state) -> (blips, wl, wr, dl, dr) (radar_widget.py:23)
- RivalInfo.lap_rel: -1 retardatario, 0 mesma volta, +1 volta a frente (src/telemetry/state.py:222); rejoin_status "inactive"|"clear"|"caution"|"hold" (src/telemetry/state.py:269)
- quem instancia: src/ui/desktop/overlays.py:173-182 (flutuantes) e src/ui/desktop/window.py:706, :714, :771 (compact=True na janela principal). Mudar o texto muda as duas telas

## Cor como unico sinal
- Relative, volta a mais/a menos: txt_col rosa #fb7185 se lap_rel>0, azul #60a5fa se <0, branco se 0; pinta posicao, nome e gap (bo2_widgets.py:679-683, :686, :713, :740). Espelho OBS: src/obs/overlay_server.py:577 (abrir depois; la in_pit tambem vira cinza, no nativo nao)
- Relative: o gap nao tem sinal; frente/atras so pela ordem da linha em relacao ao jogador (bo2_widgets.py:742)
- Radar: limiares em compute_radar_blips, |gap|<0,20 danger, <=0,50 near, senao far (radar_widget.py:82-87); cores vermelho/ambar/branco em radar_widget.py:316-324. A posicao vertical ja codifica frente/atras (radar_widget.py:299-301), mas a gravidade e so cor
- Mapa: ar limpo verde vs trafego ambar (track_map_widget.py:177-178, :255-258) — aqui o texto da pilula repete o estado, ok
- Inputs: freio vira amarelo com ABS (inputs_widget.py:209), mas ha a pilula "ABS" (:138)

## O que o codigo garante e nao pode perder
- "AR LIMPO" e "TRÁFEGO" sao valores de dado comparados por igualdade: gerados em src/telemetry/track_map.py:263, lidos em track_map_widget.py:33, :177, :251, src/ui/desktop/extra_overlays.py:838 e no JS de src/obs/overlay_server.py:1136-1173. Trocar o texto exige trocar todos, e tests/test_telas_e_overlays.py:67-74 confere as comparacoes literais
- larguras de coluna sao fixas por escala: gap 42 px no Relative (bo2_widgets.py:643), cabecalhos com fonte 9,4 px (bo2_widgets.py:332). Rotulo mais longo que "STINT"/"BEST" ou gap com sinal+unidade pode nao caber; nao ha elide nessas colunas
- colunas somem por largura: show_best w>=590 (bo2_widgets.py:299), show_last no Relative w>=460 (:635)
- pilula de rejoin tem 172 px fixos, rotulo a esquerda e numero a direita no mesmo retangulo (bo2_widgets.py:818, :834-835): "ATENÇÃO" + "2.4 s" precisa caber
- ForzaRadarWidget.set_state usa assinatura para nao repintar (radar_widget.py:129-134): simbolo novo que dependa de outro campo precisa entrar na assinatura

## Testes
- tests/test_v210_visual_pro_overlays_and_map.py:181-229: pinta Bo2StandingsWidget multiclasse e espia QPainter.drawText, mas so afirma "R --" da pilula de licenca (desenhada em src/ui/desktop/flags.py, abrir depois: draw_license_irating_pill); :380-392 pinta InputsTelemetryWidget sem conferir texto
- tests/test_overlays_v2_and_tray.py:189-195: instancia e pinta Standings e Relative, sem texto
- tests/test_revisao_overlays_qt.py:67, :123-139, :158: metricas e multiclasse (numeros exatos de standings_metrics/relative_metrics), :235, :264 radar
- tests/test_radar_overlay.py:17-39: lados e severidade de compute_radar_blips
- tests/test_track_map_and_pit_ghost.py:95, :111: traffic_status "AR LIMPO"/"TRÁFEGO"
- tests/test_irating_and_rejoin.py:27: format_irating_k(None) == "-.-k"
- tests/test_vocabulario_numeros.py:355-367: no frontend o vazio ja e "--", volta "-:--.---", relogio "--:--" (regra interface/formato-unico-por-grandeza) — referencia para o marcador unico
- molde de espiao de texto pronto para copiar: tests/test_telas_e_overlays.py:148-172 (subclasse de QPainter com drawText, monkeypatch no modulo, widget.grab())
- procurei e NAO achei teste que fixe "Lap ", "BEST", "LAST", "GAP", "STINT", "TOW", "HOLD", "Caution", "Clear", "9.9+", "KM/H", "ACEL", "BOX →" nem os "Aguardando..." destes widgets: mudar o texto nao quebra teste, e tambem nada os prova hoje

## Armadilhas e o que o pedido supoe e o codigo desmente
- "—" (travessao), "---" e "-.-k" NAO aparecem nestes 4 arquivos: "---" e do OBS (src/obs/overlay_server.py:815), "-.-k" vem de irating_calc.py:226 e do OBS (:115), "--.---" e de src/ui/desktop/extra_overlays.py:310. Aqui ha "--:--", "-:--.---", "--", "-" (bo2_widgets.py:688) e "9.9+"
- "9.9+" nao e teto: sai quando rejoin_gap e None, ou seja, "sem carro chegando"; o OBS mostra "---" no mesmo caso (overlay_server.py:815)
- "L12" tem dois sentidos na mesma tabela: volta do lider na coluna GAP (bo2_widgets.py:541) e voltas do stint (bo2_widgets.py:575)
- gap ao lider <=0 vira "0.0" e nao vazio (bo2_widgets.py:543)
- Δ do Standings: verde = rival mais lento que o piloto; convencao propria, conferir com a regra unica de cor
- nenhum marcador de vazio tem cor propria: herdam a do campo (branco, #cbd5e1 ou a cor de volta a mais/a menos)
- session_type vem cru da SDK em ingles ("Race", "Practice", "Lone Qualify") e e mostrado direto (bo2_widgets.py:289, :750)
- radar e mapa nao tem helper de texto: por simbolo no radar significa criar o primeiro drawText do arquivo
