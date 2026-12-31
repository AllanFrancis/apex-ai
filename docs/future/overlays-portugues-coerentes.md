**Programa:** engenheiro-humanizado
**Ordem:** 13

O que é: os overlays usam português, o mesmo marcador de vazio, as mesmas cores e o mesmo formato entre si, e o piloto descobre como mover e travar.

Pedido do usuário (31/12/2026): "sugestões de melhorias na comunicação da VOZ do engenheiro, que seja uma fala mais humanizada e fluida. pode colocar girias (sem ofensas) e melhorias em todo o sistema. tanto nas informações mostradas como na usabilidade." Aprovou a lista de 14 SPECs.

Áreas: overlays. Porte provável: M ou G (são 11 nativos e 11 do OBS).

Hoje (visto no código; BO2 = src/ui/desktop/bo2_widgets.py, EX = src/ui/desktop/extra_overlays.py, OV = src/ui/desktop/overlays.py, OBS = src/obs/overlay_server.py):
- inglês e siglas: "Lap 5/~20", "BEST", "LAST", "GAP", "STINT", "TOW", "PIT", "OUT", "Class {id}" (BO2:159, :214, :252-258, :479-489); "HOLD", "Caution", "Clear" com número sem unidade (BO2:743-753, OBS:788); "LIMITADOR ON/OFF", "OBR 12s", "OPC 14s", "PIT ROAD", "STOP 6.4s", "LIM 60" (EX:169-234); "BOX: SEM FUEL", "L/v", "6.5v" (EX:423, :444, :447); "FUEL BOX" (OBS:1366); incidentes "×4/17" sem rótulo (BO2:546-547).
- "L12" é volta do líder (BO2:459) e voltas do stint (BO2:493); em outros overlays "L" é litro.
- oito marcadores de vazio diferentes ("--:--", "-:--.---", "--.---", "—", "--", "-.-k", "---", "9.9+"), nenhum com motivo; desgaste desconhecido "--%" sai em verde (EX:813); o Pit Lane assume 60 km/h sem avisar (EX:116).
- gap com 1 casa no Relative e no Standings (BO2:461, :664) e 2 em Frente & Trás (EX:1195); sinal diferente em cada um (EX:743).
- cores contraditórias: em Frente & Trás, à frente é verde e atrás vermelho (EX:1211-1212); no card de grid, atrás é verde e à frente amarelo (EX:744).
- margem: verde a partir de +0,5 no mini overlay (EX:390) e a partir de 0 no card (EX:765).
- "▲ -0.12s" vale tanto para o carro da frente quanto para o de trás (EX:1200-1204).
- cor como único sinal: volta a mais ou a menos no Relative (BO2:601-605, OBS:551), distância no radar (src/ui/desktop/radar_widget.py:311-319), rival a menos de 1 s (EX:1194, :1207, :1218).
- card "PNEUS" do OBS mostra combustível, limite e reparo, sem pneu (OBS:1361-1369).
- mover só destravado, com a etiqueta "ARRASTE" que não diz como travar de novo (OV:113-149); escala e opacidade gerais, de 0,75 a 1,50 (OV:216, :347-352); o botão mostra "Travados (click-through)" (frontend/src/views/OverlaysObsView.tsx:123).
- posições de fábrica: Pit Lane em y=190 e Frente & Trás em y=186, centralizados (OV:241-246); suposição: se cobrem no pit.
- nomes: "Standings BO2", "Radar Forza", "Delta Bar F1", "Pit Exit Ghost" (OverlaysObsView.tsx:6-16).

Regras propostas:
- rótulos em português, com as mesmas abreviações da demanda interface-vocabulario-numeros.
- um marcador de vazio só, em cor neutra, com motivo onde couber.
- gap, margem e tendência com o mesmo formato, o mesmo sinal e a mesma cor em todos.
- onde a cor é o único sinal, entra um símbolo ou texto curto.
- destravado, o overlay mostra como travar; posições de fábrica sem sobreposição.

Fora (pode virar demanda própria): escala e opacidade por overlay.

Cuidados:
- cada overlay tem versão nativa e versão OBS; mudar uma só deixa as duas diferentes.
- posição já salva pelo usuário em config/settings.yaml não é movida.
