**Programa:** engenheiro-humanizado
**Ordem:** 12

O que é: o overlay "Apex AI Ao Vivo" vira uma legenda de rádio legível no jogo e na transmissão: letra maior, texto que some, pergunta e resposta do mesmo turno.

Pedido do usuário (31/12/2026): "sugestões de melhorias na comunicação da VOZ do engenheiro, que seja uma fala mais humanizada e fluida. pode colocar girias (sem ofensas) e melhorias em todo o sistema. tanto nas informações mostradas como na usabilidade." Aprovou a lista de 14 SPECs.

Áreas: overlays, voz. Porte provável: M.

Hoje (visto no código):
- o overlay já mostra a fala do piloto, a resposta, a última ação e o estado (src/ui/desktop/extra_overlays.py:984-1090; src/obs/overlay_server.py:1418-1450); como _on_radio_play grava toda fala tocada (src/main.py:712-714), os alertas também aparecem.
- vem desligado e é descrito como "Orbe animada da IA, transcrição e ações" (frontend/src/views/OverlaysObsView.tsx:16); a palavra "legenda" não aparece.
- resposta em 10,5 px e pergunta em 9,2 px na escala 1.0 (extra_overlays.py:1073, :1087); janela de 90 px sem reticências (:454, :1089-1090); suposição do levantamento: cabem duas linhas e o resto é cortado.
- pergunta e resposta são "a última do seu tipo" (src/main.py:688-690): um alerta novo aparece sob uma pergunta antiga.
- o texto nativo não expira; no OBS recolhe após 14 s (overlay_server.py:1461).
- estados diferentes: nativo tem PTT ATIVO, ESCUTANDO, PAUSADO e EM ESPERA (extra_overlays.py:965-982); OBS tem OUVINDO, COMANDO e AO VIVO (overlay_server.py:1372-1378) e só reconhece "thinking" (:1433).

Regras propostas:
- letra legível a um metro do monitor, com quebra de linha e reticências.
- a legenda some alguns segundos depois do fim da fala, igual no nativo e no OBS.
- pergunta e resposta só aparecem juntas se forem do mesmo turno; alerta aparece sozinho.
- os mesmos estados da demanda interface-estado-real-voz, nos dois.
- descrito como "legenda do rádio" na tela de overlays.

Cuidados:
- decisão projeto/fluxo-estado-na-tela: o OBS tem serializador próprio.
- armadilha projeto/listas-gemeas para o nome do overlay.
