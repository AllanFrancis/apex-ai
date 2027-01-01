# SPEC-20261231-1953-interface-feed-radio: Interface feed radio

**Porte:** M | **Áreas:** interface, voz | **Branch:** spec/interface-feed-radio | **Base:** main
**Programa:** engenheiro-humanizado
**Ordem:** 6

## Pedido

> O que é: o feed de rádio vira uma conversa legível: quem falou, o que foi dito, botão para ouvir de novo e avisos de sistema fora do meio.
>
> Pedido do usuário (31/12/2026): "sugestões de melhorias na comunicação da VOZ do engenheiro, que seja uma fala mais humanizada e fluida. pode colocar girias (sem ofensas) e melhorias em todo o sistema. tanto nas informações mostradas como na usabilidade." Aprovou a lista de 14 SPECs.
>
> Áreas: interface, voz. Porte provável: M.
>
> Hoje (visto no código):
> - a etiqueta é "RÁDIO · " mais a chave interna, como "RÁDIO · ai_reply_12" (frontend/src/views/PitWallView.tsx:604, src/main.py:714, src/ai/strategist.py:1063).
> - as mensagens não têm clique, repetir, copiar nem filtro (PitWallView.tsx:573-611, FocusModeView.tsx:618-633); por voz existe "repete" (strategist.py:1239-1255), sem dica na tela.
> - "Configurações atualizadas e salvas." e os cliques de box entram no feed e em "Direção de Prova" (src/main.py:1513-1514, :1919-1920); o Modo Foco destaca a última mensagem que não seja do piloto, inclusive essas (FocusModeView.tsx:237-240, :405).
> - fala não aproveitada não aparece em lugar nenhum (ver demanda voz-nunca-muda).
>
> Regras propostas:
> - etiqueta por tipo: Engenheiro, Piloto, Alerta, Sistema; sem chave interna.
> - botão "ouvir de novo" na última fala do engenheiro.
> - avisos de sistema ficam fora da conversa e de "Direção de Prova", que guarda só bandeira e penalidade.
> - o que foi ouvido e descartado aparece discreto, com o motivo (sem palavra de chamada, áudio curto demais).
>
> Cuidados:
> - armadilha alertas/log-nao-prova-fala: o log de controle de corrida recebe o evento mesmo se o player descartar o áudio; o feed é que prova a fala.
> - "ouvir de novo" entra na fila do player e respeita voz/chave-sem-repeticao.

## Contrato

- [x] nova interface/feed-etiqueta-por-tipo: Cada mensagem do feed de rádio leva `type` (`engineer`, `pilot`, `alert` ou `system`), `label` ("Engenheiro", "Piloto", "Alerta", "Sistema"), `id` crescente e `turn`; a tela mostra a etiqueta e a hora, nunca a chave interna da fila (como `ai_reply_12`). É Engenheiro a fala de chave `ai_reply_*`, `feedback_*`, `voice_sample_*` e a repetição pedida pelo botão; as demais falas tocadas são Alerta. A pergunta do piloto e a resposta `ai_reply_*` do mesmo pedido levam o mesmo `turn`; alerta, retorno `feedback_*` e aviso de sistema levam `turn` nulo. Vale no Pit Wall, no histórico do Modo Foco, na aba Rádio da Telemetria (registro antigo gravado como "RÁDIO · chave" incluso), na interface antiga e nos dados do overlay do OBS (suposto)
- [x] nova interface/ouvir-de-novo: A última fala do engenheiro no feed tem o botão "Ouvir de novo", no Pit Wall e no histórico do Modo Foco, com a dica de que dizer "repete" faz o mesmo. `POST /api/radio/replay` põe o mesmo texto na fila do player com a chave fixa `replay_last`: pedido repetido com a repetição ainda na fila ou tocando é recusado (409), sem fala do engenheiro no feed responde 404, e pela rede local exige `allow_controls` e PIN. A repetição entra no feed quando toca, como Engenheiro, e fica fora do contexto da IA (suposto)
- [x] nova interface/aviso-de-sistema-fora-da-conversa: Aviso de sistema (configuração salva ou recriada, clique e comando de box, Auto-Fuel, macro de chat, Modo Economia, estado da IA, simulador conectado ou encerrado, atualização) sai no `state` em `system_notices` (os 12 últimos) e não em `feed`, que guarda só a conversa: Piloto, Engenheiro e Alerta. No Pit Wall e no histórico do Modo Foco ele aparece numa linha "Sistema" separada da conversa; a mensagem em destaque do Modo Foco e a resposta ao lado da frase ouvida nunca são um aviso de sistema (suposto)
- [x] nova interface/direcao-de-prova-so-bandeira-e-penalidade: "Direção de Prova" (`race_control`) guarda só bandeira (amarela, azul, branca, preta) e incidentes que levam a penalidade (`incident_warning`, `incident_near_limit`); os demais alertas das regras, o coach, o box, a configuração e o simulador não entram nela (suposto)
- [x] nova interface/descarte-discreto-com-motivo: O que a escuta ouviu e descartou sai em `voice.last_discard` (`reason`, `reason_label`, `heard`, `age_sec`) por 30 s, ou até uma frase ser aceita depois dele, e aparece no Pit Wall e no Modo Foco numa linha discreta, com o texto ouvido entre aspas quando houver e o motivo por extenso: "sem a palavra de chamada", "áudio curto demais", "não deu para entender" ou "eco da fala do engenheiro". Com o painel da rede local (Companion) ligado, `heard` sai vazio e a linha mostra só o motivo, porque o `state` vai sem PIN a qualquer aparelho da rede. Não entra em `feed`, no registro em arquivo nem no contexto da IA (suposto)
- [x] entrega tipos-da-interface: a interface compila com os campos novos | comando: `frontend/node_modules/.bin/tsc --noEmit -p frontend`

## Memória

- interface decisão tipo-decidido-no-python: tipo, etiqueta e motivo do descarte saem prontos de src/ui/radio_feed.py; a tela só repete as etiquetas para ler registro antigo "RÁDIO · chave", e um teste exige as duas listas iguais. Perde-se: a chave da fila não chega à tela, só ao radio.jsonl (campo key)
- interface decisão conversa-e-avisos-em-filas-separadas: _feed guarda a conversa (60) e _system_feed os avisos (30); get_recent_feed devolve as duas juntas por id e a ponte separa em feed e system_notices. Perde-se: quem lia app._feed direto não vê mais aviso de sistema
- interface decisão turno-vem-do-pedido: _add_feed devolve o turno da fala do piloto, handle_command(feed_turn) o guarda na thread e o estrategista avisa a chave ai_reply_N por on_reply_key antes de enfileirar; resposta sem pedido no feed (console, campo de texto da interface antiga) fica com turn nulo
- interface decisão descarte-so-o-ultimo-e-por-30s: o descarte não vira item do feed, só voice.last_discard; conversa ao redor sem a palavra de chamada encheria a conversa. Perde-se o histórico dos descartes
- interface decisão texto-descartado-fora-da-rede: com o Companion ligado o state vai sem PIN, então heard sai vazio para todos, inclusive para a janela do PC. Perde-se o texto ouvido na tela de quem usa o painel do celular
- interface decisão direcao-de-prova-pela-lista-de-alertas: RACE_CONTROL_ALERT_IDS (quatro bandeiras e dois alertas de incidentes) decide o que entra; alerta novo de bandeira ou penalidade precisa entrar nela
- interface armadilha aviso-com-kind-pit-vira-ultima-acao: os overlays do Apex AI mostram como "última ação" o último item de kind "pit"; aviso que não é ação de box usa add_system_notice (kind "system"), senão aparece no overlay a cada ocorrência
- interface armadilha repete-por-voz-nao-e-o-botao: o botão repete o texto do último item Engenheiro (inclusive "Fala, piloto."); por voz, "repete" vai ao estrategista, que reformula a última resposta ou o último alerta
- interface armadilha teste-que-le-app-feed: app._feed não tem mais aviso de sistema; teste que confere aviso usa get_recent_feed(), senão passa vazio
- interface armadilha turno-so-com-thread-do-pedido: on_reply_key lê o turno de um threading.local; se a resposta for enfileirada em outra thread que não a do handle_command, ela sai com turn nulo sem erro
- interface rejeitado feed-unico-filtrado-na-tela: mandar tudo em feed e filtrar no React deixaria a legenda de voz e o destaque do Modo Foco mostrando aviso de sistema em cada tela que esquecesse o filtro
- interface rejeitado turno-pelo-ultimo-pedido-aberto: um "último pedido aberto" trocava os turnos com duas perguntas seguidas e passava turno velho à resposta seguinte quando a fala era cortada
- voz decisão repeticao-com-chave-fixa: "Ouvir de novo" entra na fila como categoria ai, sem cooldown, com a chave replay_last; voz/chave-sem-repeticao recusa o segundo clique enquanto a repetição espera ou toca, e ela fica fora do contexto da IA
- projeto decisão fluxo-feed-de-radio: voz, alertas e box → _add_feed (tipo, etiqueta, id, turno) → web_bridge separa feed e system_notices → telas React; overlay_host junta os dois de novo para a última ação e o OBS lê get_apex_live_snapshot. Campo novo da mensagem entra em _add_feed, em _pick do snapshot e em FeedItem do telemetry.ts

## Fora

- aparência e conteúdo do overlay de legenda (SPEC overlays-legenda-radio); aqui só ficam `type`, `id` e `turn` no dado
- filtro, cópia e busca de mensagens no feed
- mostrar o descarte no overlay nativo e no OBS

## Desenho

Uma fila só em memória (`_feed`), com `type` em cada item; a ponte separa `feed` (conversa) de `system_notices`. O tipo sai de `kind` e da chave da fila do player em `src/ui/radio_feed.py`, que também guarda as etiquetas e os motivos do descarte: a tela só mostra o que o Python mandou.

## Fechamento

2026-12-31 20:19 · branch spec/interface-feed-radio · base 7adb379132

- Contrato: 6 de 6 com prova
- Regras que já valiam e ganharam teste: alertas/nome-fora-do-disco, interface/frase-ouvida-com-a-resposta, interface/lan-comanda-com-pin, voz/chave-sem-repeticao
- Suíte completa: 1943 testes em 139,7 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: interface (+feed-etiqueta-por-tipo, +ouvir-de-novo, +aviso-de-sistema-fora-da-conversa, +direcao-de-prova-so-bandeira-e-penalidade, +descarte-discreto-com-motivo, decisão tipo-decidido-no-python, decisão conversa-e-avisos-em-filas-separadas, decisão turno-vem-do-pedido, decisão descarte-so-o-ultimo-e-por-30s, decisão texto-descartado-fora-da-rede, decisão direcao-de-prova-pela-lista-de-alertas, armadilha aviso-com-kind-pit-vira-ultima-acao, armadilha repete-por-voz-nao-e-o-botao, armadilha teste-que-le-app-feed, armadilha turno-so-com-thread-do-pedido, rejeitado feed-unico-filtrado-na-tela, rejeitado turno-pelo-ultimo-pedido-aberto); voz (decisão repeticao-com-chave-fixa); projeto (decisão fluxo-feed-de-radio)
- Revisão: 9 achados
  - [bloqueia] src/ui/desktop/window.py:1312: o botão "Box nesta volta" da interface antiga ainda chama add_race_control_event("BOX CONFIRMADO · <litros> + 4 PNEUS"), e a janela mostra esse log em :1725; interface/direcao-de-prova-so-bandeira-e-penalidade diz que o box não entra em race_control. É o único chamador que sobrou além de _rules_stage (grep add_race_control_event em src). Reproduzir: abrir com --ui legacy, sessão conectada, clicar "Box nesta volta" e olhar get_race_control_log(). O teste da regra só cobre /pit, /chat, configuração e POST /api/pit → corrigido em src/ui/desktop/window.py: o "Box nesta volta" da interface antiga virou aviso de sistema; teste novo exige que só src/main.py chame add_race_control_event
  - [importa] src/main.py:840: o turno é um slot só (_open_turn), não é do pedido: com duas perguntas antes de a primeira resposta tocar (dois atalhos do Pit Wall seguidos, ou voz + texto enquanto a IA pensa), a resposta de A leva o turn de B e a de B fica nula; medido: piloto A=1, piloto B=2, ai_reply_1=2, ai_reply_2=None. O mesmo slot fica aberto quando a resposta não toca (barge-in, /pit digitado) e a próxima ai_reply sem entrada de piloto (campo de texto da interface antiga, window.py:1288→1314, e o console) herda o turno velho; medido também. O contrato pede o mesmo turn para pergunta e resposta do mesmo pedido → corrigido em src/main.py e src/ai/strategist.py: o turno vai do pedido à resposta por handle_command(feed_turn) e on_reply_key; testes com duas perguntas seguidas, respostas fora de ordem e resposta que nunca tocou
  - [importa] src/main.py:895: get_apex_live_snapshot._pick devolve só tag/text/time, então last_pilot/last_reply/last_action do OBS (e do overlay nativo da interface antiga, window.py:199) saem sem type, id e turn; o contrato diz que a regra vale nos dados do overlay do OBS e que "aqui só ficam type, id e turn no dado", e projeto/fluxo-estado-na-tela pede campo novo também no serializador do OBS. No processo dos overlays da v2 (overlay_host.py:459, dict(found)) os campos chegam, ou seja, os dois caminhos divergem. tests/test_feed_radio.py:218 fixa o dicionário sem esses campos, então passa com a regra incompleta → corrigido em src/main.py: last_pilot, last_reply e last_action do get_apex_live_snapshot levam type, id e turn; o teste do OBS confere os três
  - [importa] src/ui/web_bridge.py:735: voice.last_discard.heard leva para o state o texto de fala que NÃO era para o app (conversa sem a palavra de chamada, no modo wake_word tudo que o microfone pega), e o state vai sem PIN a qualquer aparelho da rede quando o Companion está ligado, mesmo em somente leitura (middleware em :955-992 só barra rotas de administração e de controle; GET /api/state e o WebSocket passam). Antes só saía last_heard, que é comando aceito. Reproduzir: Companion ligado, falar "vamos almoçar" perto do microfone, GET http://<ip>:4780/api/state de outro aparelho em até 30 s. Segue a letra do contrato (suposto), mas é exposição nova: vale o usuário decidir se heard sai só para loopback → corrigido em src/ui/web_bridge.py e src/ui/radio_feed.py: com o Companion ligado heard sai vazio e vai só o motivo; a regra do contrato foi emendada e o usuário é avisado no relatório
  - [menor] src/main.py:384: conversa e avisos dividem a mesma fila de 60 (radio_feed.py:76 filtra depois), então aviso de sistema continua expulsando conversa: a partir de 21 avisos o feed já vem com menos de 40, e com 60 (cada salvamento das Configurações sem _silent, cada clique de box, Auto-Fuel contínuo) o feed fica vazio e POST /api/radio/replay responde 404; medido: feed 0, avisos 12, replay "empty". tests/test_feed_radio.py:372 ("não empurram a conversa") passa porque usa só 13 avisos → corrigido em src/main.py: avisos de sistema têm fila própria (_system_feed); teste com 80 avisos mantém a conversa e o alvo do "Ouvir de novo"
  - [menor] frontend/src/views/FocusModeView.tsx:253: o botão é procurado só nos 12 últimos itens (historyFeed); com 12 alertas ou perguntas depois da última fala do engenheiro o histórico do Modo Foco fica sem "Ouvir de novo", enquanto o Pit Wall e a rota ainda repetem → corrigido em frontend/src/views/FocusModeView.tsx: a última fala do engenheiro entra no histórico mesmo fora das 12 últimas (replayTarget)
  - [menor] frontend/src/config/radioFeed.ts:67: a dica diz que "repete" faz o mesmo, mas não faz: por voz o alvo é a última resposta ou o último alerta, o que for mais novo (strategist.py:414-425), e com IA o texto é reformulado; o botão repete o último item Engenheiro, que inclui feedback_* e voice_sample_* (radio_feed.py:27). Caso: depois de "Apex" sozinho o botão passa a repetir "Fala, piloto." em vez da resposta que o piloto não entendeu → não mudei: a dica 'ou diga "repete"' é a que o contrato pede; por voz o engenheiro reformula e pode escolher o último alerta, e isso fica anotado como armadilha da área
  - [menor] src/main.py:1994: "Simulador conectado/encerrado" agora entra em _feed como kind "pit", vira last_action e mexe em last_activity_ts (main.py:919): o overlay Apex AI do OBS e o nativo passam a mostrar "SIMULADOR · Simulador conectado · <pista>" como ação (modo action por 6 s, texto por 14 s, overlay_server.py:1419 e :1455) a cada conexão; antes isso só ia para race_control. Efeito fora do contrato, que deixa o conteúdo do overlay para outra SPEC → corrigido em src/main.py e src/ui/radio_feed.py: simulador conectado/encerrado usa kind "system", que não vira last_action nem mexe em last_activity_ts; teste confere
  - [menor] src/ui/radio_feed.py:91: o descarte não some quando uma frase seguinte é aceita (voice_listener nunca limpa _last_discard): piloto diz "coloca 30 litros" sem a chamada, repete com "Apex", o engenheiro confirma e a linha "Ouvi “coloca 30 litros” e descartei: sem a palavra de chamada" segue na tela até fechar os 30 s → corrigido em src/ui/radio_feed.py: o descarte some quando uma frase é aceita depois dele (last_heard_age_sec menor que a idade do descarte); teste nos dois lados
- Decidido sem o usuário: interface/feed-etiqueta-por-tipo, interface/ouvir-de-novo, interface/aviso-de-sistema-fora-da-conversa, interface/direcao-de-prova-so-bandeira-e-penalidade, interface/descarte-discreto-com-motivo
- Contrato emendado, interface/descarte-discreto-com-motivo: a revisão independente mostrou que o texto ouvido sairia sem PIN para a rede local e que a linha ficava na tela depois de o piloto repetir com a chamada; a regra ganha os dois limites (era: "nova interface/descarte-discreto-com-motivo: O que a escuta ouviu e descartou sai em `voice.last_discard` (`reason`, `r…")
