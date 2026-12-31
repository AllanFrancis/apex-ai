# SPEC-20261231-1926-interface-estado-real-voz: Interface estado real voz

**Porte:** M | **Áreas:** interface, voz | **Branch:** spec/interface-estado-real-voz | **Base:** main
**Programa:** engenheiro-humanizado
**Ordem:** 5

## Pedido

> O que é: todas as telas mostram o que a voz está fazendo de verdade: escutando, transcrevendo, pensando, falando, mudo ou microfone com erro.
>
> Pedido do usuário (31/12/2026): "sugestões de melhorias na comunicação da VOZ do engenheiro, que seja uma fala mais humanizada e fluida. pode colocar girias (sem ofensas) e melhorias em todo o sistema. tanto nas informações mostradas como na usabilidade." Aprovou a lista de 14 SPECs.
>
> Áreas: interface, voz. Porte provável: M.
>
> Hoje (visto no código):
> - o Python emite error, reconnecting, loading, unavailable, hearing, transcribing, processing e armed (src/audio/voice_listener.py:302, :505-507, :630, :645, :718); barra inferior, Pit Wall e Modo Foco mostram "ESCUTANDO" em todos (frontend/src/components/VoiceOrbDock.tsx:241-249, views/PitWallView.tsx:543-551, views/FocusModeView.tsx:285-295).
> - o Modo Foco espera "thinking", que ninguém emite (FocusModeView.tsx:289).
> - a mensagem "Erro no microfone: ..." não entra no payload (src/ui/web_bridge.py:651).
> - last_heard só aparece durante a gravação do Push-to-Talk, mostrando a frase anterior (VoiceOrbDock.tsx:269-270).
> - a dica é sempre "Diga “Apex” ou segure seu PTT", seja qual for o modo, o atalho ou a palavra de chamada (VoiceOrbDock.tsx:274, PitWallView.tsx:568).
> - All-in-One e painel do celular não mostram voz nem feed (AllInOneDashboardView.tsx, CompanionDashView.tsx).
> - perda de conexão com o app é "RECONECTANDO" em 9 px, e Foco e All-in-One nem recebem wsConnected (TopBar.tsx:84-91).
>
> Regras propostas:
> - um estado por fase, com texto em português, igual em todas as telas e no overlay.
> - microfone com erro aparece como erro, com o que fazer.
> - a última frase ouvida aparece depois de transcrita, junto da resposta.
> - a dica segue o modo de ativação, o atalho gravado e a palavra de chamada configurada.
> - dado congelado por perda de conexão fica marcado como antigo.
>
> Cuidados:
> - decisão projeto/fluxo-estado-na-tela: campo novo entra em web_bridge.py, em src/obs/overlay_server.py, em apply_bridge_messages_to_state e em frontend/src/types/telemetry.ts.

## Contrato

- [x] nova voz/fases-da-voz: A voz está em uma fase por vez, de um vocabulário único (`VOICE_PHASES` em `src/audio/voice_state.py`, com o rótulo em português de cada uma em `VOICE_PHASE_LABELS`): `unavailable` (VOZ INDISPONÍVEL), `speaking` (FALANDO), `thinking` (PENSANDO), `off` (MICROFONE DESLIGADO), `mic_error` (ERRO NO MICROFONE), `reconnecting` (RECONECTANDO MICROFONE), `loading` (CARREGANDO VOZ), `standby` (EM ESPERA, sem sessão no simulador), `hearing` (OUVINDO VOCÊ, na escuta ou no Push-to-Talk), `transcribing` (TRANSCREVENDO), `armed` (PODE FALAR), `muted` (ENGENHEIRO MUDO, volume zero), `ptt_ready` (PTT PRONTO) e `listening` (ESCUTANDO). Quando mais de uma vale, ganha a que vem antes nessa ordem; `thinking` cobre o comando falado e o digitado enquanto a resposta é montada (suposto)
- [x] nova interface/fase-da-voz-em-toda-tela: A fase da voz sai em `voice.phase` do `state`, em `voice_phase` do quadro `fast` e em `voice_phase` do `apex_live` que o OBS e o processo dos overlays recebem; barra inferior, Pit Wall, Modo Foco, All-in-One e painel do celular mostram a mesma fase com o mesmo rótulo, tirado de um mapa único (`VOICE_PHASE_LABELS` em `frontend/src/config/voiceState.ts`, igual ao do Python); fase desconhecida ou ausente aparece como MICROFONE DESLIGADO (suposto)
- [x] nova interface/microfone-com-erro-diz-o-que-fazer: Problema no microfone sai em `voice.problem` (`code`, `text`, `action`) e aparece em cor de erro, com o que fazer, nas cinco telas que mostram a voz: erro de abertura que persiste (`mic_error`, com a mensagem do erro), microfone salvo que não está entre os dispositivos (`mic_missing`, com o nome salvo e o aviso de que a escuta segue no padrão do Windows) e reconhecimento de voz indisponível (`unavailable`); sem problema, o campo é `null` (suposto)
- [x] nova interface/frase-ouvida-com-a-resposta: A última frase aceita como chamada ou comando (`voice.last_heard`, com a idade em `voice.last_heard_age_sec`) aparece entre aspas depois de transcrita, junto da resposta do engenheiro quando ela já chegou, por 30 s; o que foi ouvido e descartado não entra em `last_heard`, fica só em `last_discard` (suposto)
- [x] nova interface/dica-segue-a-ativacao: A dica de como falar com o engenheiro segue o modo de ativação, o atalho gravado e a primeira palavra de chamada configurada (`voice.wake_words`): só a palavra de chamada no modo `wake_word`, só o atalho no `ptt`, os dois no `both`; modo com Push-to-Talk e sem atalho gravado manda gravar o atalho em Configurações (no `both`, depois da palavra de chamada) (suposto)
- [x] nova interface/dado-antigo-sem-conexao: Quando a tela perde a conexão com o app depois de já ter recebido dados, painel principal, Modo Foco, All-in-One e painel do celular mostram uma faixa no topo, em 12 px ou mais, com "SEM CONEXÃO COM O APP", a hora do último dado e há quanto tempo ele está parado, e os dados ficam sob um véu acinzentado até a conexão voltar; antes do primeiro dado não há faixa (suposto)
- [x] entrega tipos-da-interface: os tipos do frontend fecham com os campos novos | comando: `node frontend/node_modules/typescript/bin/tsc --noEmit -p frontend`

## Memória

- voz decisão fase-decidida-no-python: a fase sai de `voice_view` (`src/audio/voice_state.py`), que junta o status da escuta, o player e o app; as telas, o OBS e o processo dos overlays só recebem o nome pronto. Perde-se a fase no primeiro instante da tela (até o primeiro `state` ela mostra MICROFONE DESLIGADO).
- voz decisão erro-de-microfone-fora-do-status: o erro que persiste fica em `mic_error` da escuta e só some quando o stream abre; o status sozinho era sobrescrito pelo Push-to-Talk e por `update_config`, e o erro sumia da tela com o microfone ainda morto.
- voz decisão last-heard-so-do-aceito: `last_heard` guarda só a frase aceita como chamada ou comando; conversa sem palavra de chamada fica em `last_discard`. Perde-se ver na tela o que a escuta pegou e descartou, que é assunto de interface-feed-radio.
- voz armadilha status-e-de-duas-threads: captura e transcrição sobrescrevem o mesmo `_status`; "armed" expira na leitura (`status`), "hearing" de gravação que terminou por cima do engenheiro é desfeito no fim da transcrição e "loading" é mantido por `_warming`. Status novo que não seja desfeito por alguém fica preso na tela.
- voz armadilha microfone-ausente-so-na-abertura: `missing_mic` é recalculado só quando o stream abre; reconectar o microfone com a escuta rodando no padrão do Windows não troca nada até desligar e ligar o MIC, e por isso o texto da ação manda fazer isso.
- interface decisão rotulos-em-dois-lugares-conferidos: `VOICE_PHASE_LABELS` existe no Python (para o overlay nativo e o OBS da SPEC overlays-legenda-radio) e em `frontend/src/config/voiceState.ts`; um teste exige que sejam iguais, na mesma ordem.
- interface decisão microfone-ausente-cede-a-frase: na legenda de uma linha (barra inferior, All-in-One, celular) o aviso `mic_missing` cede a vez à frase ouvida por 30 s e depois volta; `mic_error` e `unavailable` ganham sempre. Pit Wall e Modo Foco mostram o problema em bloco próprio, sem disputa.
- interface decisão veu-por-backdrop-filter: o dado antigo é marcado por um véu fixo com `backdrop-filter: grayscale(1)` e uma faixa no topo, os dois sem capturar clique, montados no `App.tsx` em toda rota; nenhuma tela precisou receber `wsConnected`. Só marca queda do WebSocket: app travado com a conexão aberta não é detectado.
- interface armadilha resposta-nao-e-ligada-a-frase: a resposta ao lado da frase ouvida é o último item do feed que não é do piloto; para não mostrar item antigo como resposta ela some nas fases `armed`, `hearing`, `transcribing` e `thinking`. No Modo Foco, passado o prazo, a linha entre aspas volta a ser o último pedido do feed, como já era.
- interface armadilha arquivo-novo-nasce-crlf: arquivo de teste criado nesta máquina saiu com CRLF e o `specctl` não achou nenhuma prova nele até virar LF (o mesmo de crlf-esconde-a-prova, agora em arquivo novo ainda fora do Git).
- interface rejeitado fase-calculada-em-cada-tela: cada tela montar a fase a partir de `status`, `is_speaking` e `enabled` foi o que deixou três cascatas diferentes e um "thinking" que ninguém emitia.
- interface rejeitado filtro-css-na-raiz: marcar o dado antigo com `filter` no elemento raiz cria um novo bloco de contenção e desloca os elementos `fixed` (avisos e modais).
- projeto decisão fluxo-fase-da-voz: voz → interface → overlays. `voice_view` → `voice.phase`/`voice.problem` no `state` e `voice_phase` no `fast` (`web_bridge.py`) → `apply_bridge_voice_phase` no processo dos overlays; o OBS recebe `voice_phase` e `voice_problem` pelo `apex_live` de `get_apex_live_snapshot`. Fase nova entra em `VOICE_PHASE_LABELS` do Python e do `voiceState.ts`, senão a tela mostra MICROFONE DESLIGADO.

## Fora

- aparência da fase no overlay nativo e no OBS (SPEC overlays-legenda-radio): aqui o campo só fica disponível nos dois serializadores
- descartes da escuta no feed (SPEC interface-feed-radio)
- interface antiga em PySide6
- WebSocket aberto com o app travado (sem queda de conexão) não é marcado como antigo

## Desenho

- o Python decide a fase (inclusive `standby` e `muted`); as telas só traduzem pelo mapa único, conferido por teste contra o Python

## Fechamento

2026-12-31 19:52 · branch spec/interface-estado-real-voz · base 7e10f794ee

- Contrato: 7 de 7 com prova
- Regras que já valiam e ganharam teste: interface/reconexao-da-tela, projeto/estado-lido-por-copia-unica, voz/microfone-salvo-ausente, voz/palavra-de-chamada
- Suíte completa: 1877 testes em 107,7 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: voz (+fases-da-voz, decisão fase-decidida-no-python, decisão erro-de-microfone-fora-do-status, decisão last-heard-so-do-aceito, armadilha status-e-de-duas-threads, armadilha microfone-ausente-so-na-abertura); interface (+fase-da-voz-em-toda-tela, +microfone-com-erro-diz-o-que-fazer, +frase-ouvida-com-a-resposta, +dica-segue-a-ativacao, +dado-antigo-sem-conexao, decisão rotulos-em-dois-lugares-conferidos, decisão microfone-ausente-cede-a-frase, decisão veu-por-backdrop-filter, armadilha resposta-nao-e-ligada-a-frase, armadilha arquivo-novo-nasce-crlf, rejeitado fase-calculada-em-cada-tela, rejeitado filtro-css-na-raiz); projeto (decisão fluxo-fase-da-voz)
- Revisão: 12 achados
  - [bloqueia] frontend/src/components/VoiceStatus.tsx:58: no painel do celular e no All-in-One o problema do microfone sai numa linha só com truncate, sem title nem quebra; o "o que fazer" fica cortado → corrigido em frontend/src/components/VoiceStatus.tsx: o problema usa classe própria que quebra em linhas (`basis-full whitespace-normal`), com o texto inteiro no `title`; teste test_o_que_fazer_nao_e_cortado_nas_telas_estreitas
  - [importa] src/audio/voice_state.py:63: a fase armed (PODE FALAR) fica presa depois que a janela de 8,5 s expira, porque o status "armed" só é desfeito na próxima transcrição → corrigido em src/audio/voice_listener.py: `status` devolve o repouso quando a janela armada já fechou; teste test_armado_acaba_quando_a_janela_da_chamada_fecha
  - [importa] src/audio/voice_listener.py:339: com o microfone em erro, apertar e soltar o Push-to-Talk ou salvar um ajuste de voz troca o status e apaga o erro da tela, com o microfone ainda morto → corrigido em src/audio/voice_listener.py e src/audio/voice_state.py: o erro fica em `mic_error` até o stream abrir e `voice_view` o mantém como fase e problema; teste test_erro_do_microfone_continua_na_tela_ate_o_microfone_abrir
  - [importa] src/audio/voice_listener.py:549: a fase hearing fica presa quando a gravação começa em silêncio e o engenheiro fala no meio dela (item com during_speech não restaura o status), e também com a fila cheia → corrigido em src/audio/voice_listener.py: o fim da transcrição desfaz "hearing" que sobrou e a fila cheia volta ao repouso; teste test_ouvindo_voce_nao_fica_preso_depois_de_fala_descartada
  - [importa] frontend/src/config/voiceState.ts:139: o problema mic_missing, que é permanente e com a escuta funcionando, esconde para sempre a frase ouvida e a resposta na barra inferior, no All-in-One e no celular → corrigido em frontend/src/config/voiceState.ts: `mic_missing` cede a vez à frase ouvida recente e volta depois; teste test_legenda_mostra_o_problema_como_erro_com_o_que_fazer
  - [importa] src/audio/voice_listener.py:162: o aviso de microfone ausente só é recalculado ao abrir o stream; reconectar o microfone não o apaga, e a ação exibida manda justamente reconectar → corrigido em src/audio/voice_state.py só no texto: a ação diz para reconectar e desligar e ligar o MIC, que é o que de fato reabre o microfone; reabrir sozinho ao reconectar não foi feito e ficou anotado como armadilha da voz
  - [menor] frontend/src/config/voiceState.ts:124: a resposta ao lado da frase ouvida é o último item do feed, sem saber se responde àquela frase; chamada sozinha mostra “apex” com um item antigo → corrigido em frontend/src/config/voiceState.ts: a resposta não aparece enquanto a fase é armed, hearing, transcribing ou thinking
  - [menor] frontend/src/views/FocusModeView.tsx:299: passados os 30 s o Modo Foco volta a mostrar o último pedido do feed, sem prazo → mantido: o Modo Foco já mostrava o último pedido do feed sem prazo; anotado como armadilha
  - [menor] frontend/src/views/PitWallView.tsx:543: a dica não olha a fase: diz "Diga Apex" com o microfone desligado, em erro ou carregando; na barra, microfone desligado sem sessão manda digitar → corrigido em frontend/src/config/voiceState.ts: `voiceHowTo` olha a fase e a legenda recebe se há sessão no simulador
  - [menor] frontend/src/components/StaleDataBanner.tsx:39: a faixa de dado antigo é fixa no topo sem pointer-events-none e bloqueia os botões do cabeçalho → corrigido em frontend/src/components/StaleDataBanner.tsx: a faixa não captura clique
  - [menor] src/audio/voice_listener.py:303: status e detalhe gravados em duas atribuições podem sair trocados por um quadro; "loading" é sobrescrito por "listening" quando a captura abre o stream → corrigido em src/audio/voice_listener.py: o texto do erro vem de `mic_error`, não do detalhe, e "loading" é mantido por `_warming`
  - [menor] src/ui/web_bridge.py:464: get_voice_view lê app.latest_state de novo em vez do estado guardado no começo do payload (projeto/estado-lido-por-copia-unica) → corrigido em src/main.py e src/ui/web_bridge.py: `get_voice_view(s)` usa o estado guardado
- Decidido sem o usuário: voz/fases-da-voz, interface/fase-da-voz-em-toda-tela, interface/microfone-com-erro-diz-o-que-fazer, interface/frase-ouvida-com-a-resposta, interface/dica-segue-a-ativacao, interface/dado-antigo-sem-conexao
