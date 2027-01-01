# SPEC-20261231-2117-overlays-legenda-radio: Overlays legenda radio

**Porte:** M | **Áreas:** overlays, voz | **Branch:** spec/overlays-legenda-radio | **Base:** main
**Programa:** engenheiro-humanizado
**Ordem:** 12

## Pedido

> O que é: o overlay "Apex AI Ao Vivo" vira uma legenda de rádio legível no jogo e na transmissão: letra maior, texto que some, pergunta e resposta do mesmo turno.
>
> Pedido do usuário (31/12/2026): "sugestões de melhorias na comunicação da VOZ do engenheiro, que seja uma fala mais humanizada e fluida. pode colocar girias (sem ofensas) e melhorias em todo o sistema. tanto nas informações mostradas como na usabilidade." Aprovou a lista de 14 SPECs.
>
> Áreas: overlays, voz. Porte provável: M.
>
> Hoje (visto no código):
> - o overlay já mostra a fala do piloto, a resposta, a última ação e o estado (src/ui/desktop/extra_overlays.py:984-1090; src/obs/overlay_server.py:1418-1450); como _on_radio_play grava toda fala tocada (src/main.py:712-714), os alertas também aparecem.
> - vem desligado e é descrito como "Orbe animada da IA, transcrição e ações" (frontend/src/views/OverlaysObsView.tsx:16); a palavra "legenda" não aparece.
> - resposta em 10,5 px e pergunta em 9,2 px na escala 1.0 (extra_overlays.py:1073, :1087); janela de 90 px sem reticências (:454, :1089-1090); suposição do levantamento: cabem duas linhas e o resto é cortado.
> - pergunta e resposta são "a última do seu tipo" (src/main.py:688-690): um alerta novo aparece sob uma pergunta antiga.
> - o texto nativo não expira; no OBS recolhe após 14 s (overlay_server.py:1461).
> - estados diferentes: nativo tem PTT ATIVO, ESCUTANDO, PAUSADO e EM ESPERA (extra_overlays.py:965-982); OBS tem OUVINDO, COMANDO e AO VIVO (overlay_server.py:1372-1378) e só reconhece "thinking" (:1433).
>
> Regras propostas:
> - letra legível a um metro do monitor, com quebra de linha e reticências.
> - a legenda some alguns segundos depois do fim da fala, igual no nativo e no OBS.
> - pergunta e resposta só aparecem juntas se forem do mesmo turno; alerta aparece sozinho.
> - os mesmos estados da demanda interface-estado-real-voz, nos dois.
> - descrito como "legenda do rádio" na tela de overlays.
>
> Cuidados:
> - decisão projeto/fluxo-estado-na-tela: o OBS tem serializador próprio.
> - armadilha projeto/listas-gemeas para o nome do overlay.

## Contrato

- [x] nova overlays/legenda-legivel: No overlay "Legenda do rádio" (id `apex_ai`), nativo e do OBS, a resposta do engenheiro sai em 16 px e a pergunta do piloto em 13 px na escala 1,0 (no nativo multiplicados pela escala geral de 0,75 a 1,50, nunca abaixo de 12 px e 10 px); a resposta quebra em até 4 linhas e a pergunta fica em 1 linha, e o que não cabe termina em reticências ("…"), inclusive palavra maior que a linha, que é partida; os números ficam em `src/obs/radio_caption.py` e os dois desenhos os leem de lá (suposto)
- [x] nova overlays/legenda-some-depois-da-fala: A legenda (pergunta, resposta ou alerta, e a última ação do box) fica na tela enquanto o engenheiro fala ou a resposta é montada e some 6 s depois (`CAPTION_HOLD_SEC`, o único número, em `src/obs/radio_caption.py`), igual no nativo e no OBS, que só desenham o `caption` que o Python decide (`CaptionTracker`); sem legenda e sem cartão sobram a orbe e o estado da voz; legenda que já sumiu não volta com fala que não entra no feed (teste de voz); cada mensagem do feed leva `ts` (hora em segundos) para a contagem valer também em quem começa a olhar depois (suposto)
- [x] nova overlays/legenda-por-turno: Pergunta e resposta só aparecem juntas quando a resposta leva o mesmo `turn` da pergunta; alerta, retorno e repetição (sem `turn`) aparecem sozinhos, e a pergunta ainda sem resposta aparece sozinha; a última ação do box aparece com o turno quando é mais nova que a pergunta dele; aviso de sistema, frase de teste e áudio descartado não viram legenda
- [x] nova overlays/legenda-estado-da-voz: O selo de estado da legenda, no nativo e no OBS, mostra a fase de `voice_phase` com o rótulo de `VOICE_PHASE_LABELS` (as 14 fases de voz/fases-da-voz) e a cor de `PHASE_RGB`, uma tabela só para os dois; fase desconhecida ou ausente vira MICROFONE DESLIGADO; os estados próprios de cada um (PTT ATIVO, PAUSADO, OUVINDO, COMANDO, AO VIVO) deixam de existir
- [x] nova overlays/legenda-nome: O overlay `apex_ai` chama-se "Legenda do Rádio" e é descrito como legenda do rádio na tela Overlays & OBS, nas Configurações da interface antiga, no título da janela nativa, na lista do OBS, na Ajuda e no que o engenheiro fala ao ligar ou desligar; o id continua `apex_ai`; o comando de voz aceita "legenda" ("liga a legenda do rádio") e continua aceitando os nomes antigos ("overlay do Apex", "Apex AI", "orbe do Apex", "ao vivo")
- [x] muda overlays/altura-calculada: A altura de Standings e Relative vem do número de linhas, e a da Legenda do Rádio (`apex_ai`), do cartão aberto (148 px sem cartão, para caber o estado, a pergunta e 4 linhas de resposta); o `h` salvo desses três é ignorado. Nos outros vale o `h` salvo.

## Memória

- overlays decisão legenda-decidida-no-python: a legenda (o que mostrar, pareamento por turno e tempo de tela) sai de `CaptionTracker` em `src/obs/radio_caption.py` e vai pronta no campo `caption` do `apex_live`; o nativo e a página do OBS só desenham. Há dois trackers (o do app, para OBS e interface antiga, e o do processo dos overlays, alimentado pelo feed da ponte), então os dois podem divergir por frações de segundo
- overlays decisão legenda-em-src-obs: o módulo da legenda fica em `src/obs` e repete os quatro tipos do feed, porque `src/ui/__init__.py` importa a janela antiga, que importa `src.obs`; um teste confere que os tipos são iguais aos de `radio_feed`
- overlays decisão acao-pela-etiqueta: só vira "ação" na legenda o item `kind "pit"` com etiqueta PIT, AUTO-FUEL ou CHAT; CONFIG, STANDBY e o estado da IA usam o mesmo kind e ficam de fora. `last_action` do `apex_live` continua sem esse filtro e só serve aos cartões de contexto
- overlays armadilha fonte-do-qt-sem-janela: no Qt offscreen dos testes cada letra tem a largura do tamanho da fonte (bem mais larga que a Google Sans real); teste de quebra de linha deve conferir quantidade de linhas e reticências, não o texto exato de cada linha
- overlays armadilha janela-da-legenda-cresce-para-baixo: a janela nativa foi de 90 para 148 px a partir do `y` salvo; quem a deixou colada na borda de baixo do monitor perde as últimas linhas fora da tela até arrastar (fora-da-tela-volta-ao-padrao só age com menos de 40 px visíveis)
- overlays armadilha ts-do-feed-e-relogio-de-parede: o tempo de tela usa `time.time()` porque o `ts` do feed atravessa processos; o tracker puxa a marca para `now` se o relógio voltar, e fala por cima de mensagem com mais de 30 s não a traz de volta
- overlays rejeitado tempo-de-tela-no-javascript: manter no OBS um contador próprio (como os 14 s antigos) duplicaria o número e o pareamento em JS (armadilha desenho-duplicado-em-js)
- overlays rejeitado ts-no-pick-do-snapshot: `last_pilot`/`last_reply` do `apex_live` não levam `ts`, porque a página não conta tempo; o `ts` vai só nas mensagens do feed (e em `FeedItem` do telemetry.ts)
- projeto decisão fluxo-legenda-do-radio: voz, alertas e box → _add_feed (com `ts`) → CaptionTracker → `caption` no `apex_live` → overlay nativo e OBS; no processo dos overlays o tracker roda de novo sobre o feed e a fase da ponte (`apex_live_view`). Se o feed não chega, a legenda some e sobram a orbe e o estado

## Fora

- português, marcador de vazio, cores e nomes dos outros overlays, e como mover/travar: SPEC overlays-portugues-coerentes
- a marca "APEX AI" desenhada dentro do overlay continua
- os cartões de contexto continuam fechando 14 s depois da última fala (overlays/cartoes-de-contexto)

## Desenho

- `src/obs/radio_caption.py` (puro, sem importar `src.ui`): números, `wrap_caption` (quebra e reticências com a medida que o chamador passa), `CaptionTracker` (escolhe o que mostrar e até quando) e a tabela de cores por fase. O app usa um tracker para o OBS e a interface antiga (`get_apex_live_snapshot`); o processo dos overlays usa outro, alimentado pelo feed e pela fase que a ponte já manda. O OBS quebra linha por CSS (`-webkit-line-clamp`) com os mesmos números.

## Fechamento

2026-12-31 21:43 · branch spec/overlays-legenda-radio · base d01b11415d

- Contrato: 6 de 6 com prova
- Regras que já valiam e ganharam teste: interface/feed-etiqueta-por-tipo, overlays/destravado-mostra-tudo-ligado, voz/fases-da-voz
- Suíte completa: 2162 testes em 119,9 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: overlays (+legenda-legivel, +legenda-some-depois-da-fala, +legenda-por-turno, +legenda-estado-da-voz, +legenda-nome, ~altura-calculada, decisão legenda-decidida-no-python, decisão legenda-em-src-obs, decisão acao-pela-etiqueta, armadilha fonte-do-qt-sem-janela, armadilha janela-da-legenda-cresce-para-baixo, armadilha ts-do-feed-e-relogio-de-parede, rejeitado tempo-de-tela-no-javascript, rejeitado ts-no-pick-do-snapshot); projeto (decisão fluxo-legenda-do-radio)
- Revisão: 11 achados
  - [importa] src/ui/desktop/extra_overlays.py:1023: na escala padrão 1,0 com cartão de contexto aberto a janela real tem 420 px (widget 412, sc = 0,981), o bloco da legenda fica com 129,5 px, a letra segue em 16 px e o `fit` da linha 986 dá 3: a resposta longa sai em 3 linhas, não 4 (medido pelo OverlayManager nas 16 escalas do slider; só a 1,0 falha, nos cartões fuel, grid e map). tests/test_legenda_radio.py:572 pinta em 420x226, tamanho que o gerenciador nunca produz, e por isso passa → corrigido em src/ui/desktop/extra_overlays.py (bloco da legenda com 136 e cartões +4; teste pelo OverlayManager em 5 escalas com cartão fuel e map)
  - [importa] src/obs/radio_caption.py:174: `pick_action` aceita todo `kind == "pit"`, e o app grava com esse kind "Configurações atualizadas e salvas." (src/main.py:1983, a cada gravação não silenciosa das Configurações), o aviso de settings recriado (src/main.py:222), o estado da IA (src/main.py:1977) e "Simulador desconectado..." (src/main.py:2279); cada um vira legenda `kind: "action"` por 6 s no nativo e no OBS (confirmado em `CaptionTracker.update`). O contrato diz que entra só a última ação do box e que aviso de sistema não vira legenda; o teste de tests/test_legenda_radio.py:387 só cobre `add_system_notice` → corrigido em src/obs/radio_caption.py (`ACTION_TAG_PREFIXES`; teste com CONFIG, STANDBY e IA no tracker e no app)
  - [importa] src/obs/radio_caption.py:228: ação do box mais antiga que a pergunta aparece junto do turno seguinte enquanto durarem os 6 s dela (ação em t=100, pergunta em t=102, resposta em t=102,5: `kind: "turn"` com a `action` do pedido anterior), e também ao lado de um alerta novo; o contrato diz que a ação aparece com o turno quando é mais nova que a pergunta dele e que alerta aparece sozinho. tests/test_legenda_radio.py:374-384 só usa ação já vencida (12 s e 100 s) e passa com a regra quebrada → corrigido em src/obs/radio_caption.py (com conversa na tela só entra ação mais nova que a pergunta; alerta e fala sem pedido ficam sem ação; teste com ação ainda dentro dos 6 s)
  - [menor] src/actions/command_router.py:580: `_FEMININE_OVERLAYS` não inclui `apex_ai`; com o rótulo novo o engenheiro fala, e o chip de ação mostra, "legenda do rádio ativado" e "legenda do rádio ocultado" (linhas 1708-1710) → corrigido em src/actions/command_router.py (`apex_ai` em `_FEMININE_OVERLAYS`)
  - [menor] src/obs/overlay_server.py:48: o tamanho 460x138 sugerido para a fonte do OBS não acompanhou a letra nova: com pergunta e 4 linhas de resposta o cartão mede 142,3 px (Edge headless; 140,8 sem o chip) e passa 2 px de cada lado da página; o texto fica inteiro, mas a borda de cima, a de baixo e os cantos são cortados → corrigido em src/obs/overlay_server.py (tamanho sugerido 460 × 150, README junto)
  - [menor] src/ui/desktop/overlays.py:47: a janela cresce de 90 para 148 px para baixo a partir do `y` salvo, sem conferir a tela: quem deixou o overlay encostado na borda de baixo do monitor perde as linhas 3 e 4 da resposta fora da tela, sem reticências (overlays/fora-da-tela-volta-ao-padrao só age com menos de 40 px visíveis) → aceito como armadilha registrada (janela-da-legenda-cresce-para-baixo); mudar a posição salva do usuário sozinho contraria overlays/fora-da-tela-volta-ao-padrao
  - [menor] src/obs/radio_caption.py:200: tracker que vê pela primeira vez uma mensagem antiga enquanto toca fala que não entra no feed (teste de voz, "Ouvir" de alerta) mostra a mensagem antiga de novo: `ts=100` com `speaking` em `now=500` devolve a legenda pela fala inteira mais 6 s; acontece ao abrir a fonte do OBS ou ligar o overlay durante um teste → corrigido em src/obs/radio_caption.py (`_LATE_SPEECH_SEC`)
  - [menor] src/obs/radio_caption.py:221: o tempo de tela usa `time.time()`; se o relógio do Windows for atrasado por sincronização, `now - _subject_at` fica negativo e a legenda fica presa na tela até o relógio alcançar a hora antiga → corrigido em src/obs/radio_caption.py (marca puxada para `now` quando o relógio volta)
  - [menor] src/ui/desktop/extra_overlays.py:1001: o fator da letra é `w/420` limitado a 1,45, com a largura já sem os 8 px de margem: na escala 1,50 a resposta sai em 23 px, e o contrato pede 16 x 1,50 = 24; tests/test_legenda_radio.py:145 fixa 23 → corrigido em src/ui/desktop/extra_overlays.py (teto do fator em 1,50; 24 px na escala 1,50)
  - [menor] src/ui/desktop/extra_overlays.py:1026: legenda só com ação (`kind: "action"`) desenha o painel inteiro de 148 px vazio no nativo, enquanto o OBS recolhe o corpo (`nocap`) → corrigido em src/ui/desktop/extra_overlays.py (legenda só com ação fica no cabeçalho)
  - [menor] README.md:81: o README (também na linha 177) ainda chama de "Apex AI Live (Orbe Animada + Voz + Comandos)" a fonte que a lista do OBS agora mostra como "Legenda do Rádio", e frontend/src/views/HelpView.tsx:428 ainda ensina "mostrar overlay do Apex" como exemplo de comando → corrigido em README.md e frontend/src/views/HelpView.tsx
- Decidido sem o usuário: overlays/legenda-legivel, overlays/legenda-some-depois-da-fala
- Contrato emendado, overlays/legenda-legivel: só o caminho do arquivo muda no texto: o módulo foi para src/obs/radio_caption.py porque a página do OBS não pode importar src.ui (import circular com a janela antiga); nenhum comportamento reduzido (era: "nova overlays/legenda-legivel: No overlay "Legenda do rádio" (id `apex_ai`), nativo e do OBS, a resposta do engenheiro …")
- Contrato emendado, overlays/legenda-some-depois-da-fala: só o caminho do arquivo muda no texto: o módulo foi para src/obs/radio_caption.py porque a página do OBS não pode importar src.ui (import circular com a janela antiga); nenhum comportamento reduzido (era: "nova overlays/legenda-some-depois-da-fala: A legenda (pergunta, resposta ou alerta, e a última ação do box) fica na tel…")
