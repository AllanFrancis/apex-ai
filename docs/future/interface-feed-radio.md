**Programa:** engenheiro-humanizado
**Ordem:** 6

O que é: o feed de rádio vira uma conversa legível: quem falou, o que foi dito, botão para ouvir de novo e avisos de sistema fora do meio.

Pedido do usuário (31/12/2026): "sugestões de melhorias na comunicação da VOZ do engenheiro, que seja uma fala mais humanizada e fluida. pode colocar girias (sem ofensas) e melhorias em todo o sistema. tanto nas informações mostradas como na usabilidade." Aprovou a lista de 14 SPECs.

Áreas: interface, voz. Porte provável: M.

Hoje (visto no código):
- a etiqueta é "RÁDIO · " mais a chave interna, como "RÁDIO · ai_reply_12" (frontend/src/views/PitWallView.tsx:604, src/main.py:714, src/ai/strategist.py:1063).
- as mensagens não têm clique, repetir, copiar nem filtro (PitWallView.tsx:573-611, FocusModeView.tsx:618-633); por voz existe "repete" (strategist.py:1239-1255), sem dica na tela.
- "Configurações atualizadas e salvas." e os cliques de box entram no feed e em "Direção de Prova" (src/main.py:1513-1514, :1919-1920); o Modo Foco destaca a última mensagem que não seja do piloto, inclusive essas (FocusModeView.tsx:237-240, :405).
- fala não aproveitada não aparece em lugar nenhum (ver demanda voz-nunca-muda).

Regras propostas:
- etiqueta por tipo: Engenheiro, Piloto, Alerta, Sistema; sem chave interna.
- botão "ouvir de novo" na última fala do engenheiro.
- avisos de sistema ficam fora da conversa e de "Direção de Prova", que guarda só bandeira e penalidade.
- o que foi ouvido e descartado aparece discreto, com o motivo (sem palavra de chamada, áudio curto demais).

Cuidados:
- armadilha alertas/log-nao-prova-fala: o log de controle de corrida recebe o evento mesmo se o player descartar o áudio; o feed é que prova a fala.
- "ouvir de novo" entra na fila do player e respeita voz/chave-sem-repeticao.
