# Feature: voz

**Keywords:** voz, microfone, escuta, palavra de chamada, wake word, apex, push-to-talk, ptt, volante, transcrição, whisper, groq, silero, vad, tts, piper, edge, fila de áudio, interrupção, barge-in, rádio, volume, velocidade de fala
**Arquivos principais:** src/audio/player.py, src/audio/tts_client.py, src/audio/voice_listener.py, src/audio/local_stt.py, src/audio/model_paths.py, src/audio/radio_fx.py, src/input/**, tests/test_ptt.py, tests/test_interrupcao_fala_windows.py
**Resumo:** Tudo entre o microfone e a caixa de som: escuta por palavra de chamada ou Push-to-Talk, transcrição, síntese da voz do engenheiro e fila de reprodução com prioridade e interrupção.

## Regras vigentes

- **ordem-da-fila** — A fila toca por prioridade (CRITICAL, HIGH, NORMAL, LOW) e, no empate, por ordem de chegada; um item CRITICAL passa à frente dos que esperam, mas não corta a fala que já está tocando.
- **cooldown-global** — Depois de uma fala, itens NORMAL e LOW são recusados por 4 s (`alerts.global_cooldown_sec`), exceto texto de categoria `ai` e itens com cooldown próprio zero; CRITICAL e HIGH só respeitam o cooldown da própria chave.
- **chave-sem-repeticao** — Um item é recusado se outro com a mesma chave está na fila ou tocando, qualquer que seja a prioridade.
- **interrupcao-da-fala** — Interromper corta na hora a fala atual, mesmo CRITICAL, e descarta o que espera na fila, exceto os itens CRITICAL, que tocam em seguida, e os avisos que só disparam uma vez, que voltam para a fila 6 s depois. (SPEC-20261231-1422)
- **surdo-sem-simulador** — Sem sessão conectada no iRacing, o áudio do microfone é descartado e o Push-to-Talk não grava, mesmo com a voz ligada; o aperto do Push-to-Talk sem sessão, com a voz ligada, ganha um aviso falado de simulador desconectado, no máximo um a cada 30 s (suposto), e a escuta contínua segue calada. (SPEC-20261231-1846)
- **palavra-de-chamada** — Fora do Push-to-Talk, só vale o que vem depois da palavra de chamada, em qualquer ponto da frase; havendo mais de uma, conta a primeira dita, e as variações de som ("ápice", "alex") só contam se nenhuma palavra exata aparecer (suposto); dita sozinha, ela abre 8,5 s para falar o comando sem repeti-la. (SPEC-20261231-1414)
- **chamada-durante-a-fala** — Enquanto o engenheiro fala, só a palavra de chamada o interrompe, mesmo dentro da janela de 8,5 s; a exceção são os 6 s seguintes à resposta à chamada ("Fala, piloto."), em que o comando dito por cima dela vale e o que só repete palavras dela é eco (suposto); transcrição de duas ou mais palavras contida no texto que ele está falando é tratada como eco e ignorada. (SPEC-20261231-1846)
- **ptt-dispensa-chamada** — No Push-to-Talk a frase inteira vira comando, exceto quando ela abre com a palavra de chamada (aceita "ei", "oi", "olá", "ok" ou "fala" antes) seguida de texto: aí vale só o que vem depois dela. "Ápice" ou "Apex" no meio da frase, ou no começo e seguido de "da curva" e afins, é o ponto da curva, não a chamada (suposto); apertar o botão já interrompe o engenheiro. (SPEC-20261231-1414)
- **tamanho-da-gravacao** — A gravação para em 12 s, ou em 4,5 s quando fala por cima do engenheiro; o Push-to-Talk inclui até 0,56 s anteriores ao aperto e descarta menos de 0,2 s de áudio.
- **silencio-encerra-frase** — A frase termina após 0,90 s de silêncio (ajustável de 0,5 a 2,5 s), exceto sem o Silero VAD, quando o mínimo é 1,25 s, e por cima do engenheiro, quando o máximo é 0,55 s.
- **ordem-da-transcricao** — Com `stt_provider: whisper`, a transcrição usa o Groq na nuvem se houver chave válida e `groq_whisper_auto` ligado (o padrão), depois o Whisper local e, sem o modelo local, o Google; com `google`, usa só o Google.
- **pausa-do-groq** — Falha do Groq na transcrição o deixa de fora por 45 s (429), 180 s (401 ou 403) ou 15 s (rede e demais erros), e a mesma frase segue para o motor seguinte; salvar a opção ligada zera a pausa.
- **voz-reserva** — Se a voz Piper escolhida não está no disco, o app fala com a Edge; com `auto`, a ordem é Piper, Gemini (se houver chave) e Edge.
- **troca-de-voz-na-pista** — Trocar de voz por comando só aceita voz já instalada e nunca baixa modelo; pela interface o app baixa, um download por vez e só das quatro vozes Piper da lista oficial.
- **limites-de-velocidade** — Por comando de voz, a velocidade fica entre 0,75x e 1,65x na Piper e entre -25% e +65% na Edge; pelas configurações, a Piper aceita de 0,6x a 2,0x e a Edge não tem limite conferido.
- **volume-e-mudo** — O volume vai de 0 a 100 e fica salvo; reativar o som volta ao último volume diferente de zero, nunca abaixo de 10%, e com volume zero as falas saem da fila sem som, menos a confirmação do pedido que silenciou: a primeira resposta ao piloto nos 10 s seguintes toca no volume anterior (suposto). (SPEC-20261231-1846)
- **modelos-em-espera** — Com o simulador desconectado por 45 s (`performance.auto_unload_standby_sec`, mínimo de 5 s), os modelos de voz, inclusive a Piper de reserva, e o cache de falas saem da memória, exceto se o engenheiro estiver falando; ao conectar, eles voltam a ser carregados. (SPEC-20261231-1409)
- **voz-no-modo-economia** — O modo economia troca a transcrição para o Google e a voz para a Edge (se instalada), e ao sair restaura os provedores que estavam em uso.
- **atalho-combinado** — No Push-to-Talk com vários botões, a gravação começa com todos apertados e termina ao soltar qualquer um; o monitor só funciona com a voz ligada, atalho definido e modo `ptt` ou `both`.
- **microfone-reconecta** — Se o microfone falha, a escuta tenta de novo sem desistir, com espera de 1,5 s que cresce até 10 s; havendo microfone escolhido, as tentativas alternam entre ele e o padrão do Windows.
- **fala-sem-picote** — No dispositivo padrão, os blocos de uma fala que já chegaram tocam juntos, sem silêncio entre eles; a fala da Edge toca inteira de uma vez, e interromper continua cortando na hora. (SPEC-20261231-1409)
- **reserva-sem-internet** — Se a voz online (Edge ou Gemini) falha ou não devolve áudio antes de começar a tocar, a mesma fala sai numa voz Piper instalada, a escolhida pelo usuário ou a primeira do catálogo em português do Brasil; sem nenhuma instalada, a fala se perde e o erro vai para o log (suposto). (SPEC-20261231-1409)
- **pausa-da-voz-online** — Depois de uma falha da voz online, as falas dos 30 s seguintes vão direto para a Piper de reserva, para um alerta não esperar outro tempo esgotado; passado esse prazo, a voz online é tentada de novo (suposto). (SPEC-20261231-1409)
- **limite-da-voz-gemini** — A voz Gemini desiste depois de 10,5 s sem receber dados, em vez de esperar para sempre (suposto). (SPEC-20261231-1409)
- **escuta-reinicia-inteira** — Trocar de microfone, ou desligar e religar a voz, durante uma transcrição deixa a escuta funcionando no microfone atual; a fala que já estava sendo transcrita ainda é atendida, e as que esperavam na fila são descartadas (suposto). (SPEC-20261231-1414)
- **voz-desligada-fica-desligada** — Transcrição que termina depois de a voz ser desligada não volta a mostrar a escuta como ativa. (SPEC-20261231-1414)
- **tecla-mais-no-atalho** — A tecla "+" funciona como Push-to-Talk, sozinha ou num atalho combinado, e a gravação termina ao soltá-la mesmo que o Shift tenha sido solto antes. (SPEC-20261231-1414)
- **transcricao-google-com-prazo** — A transcrição pelo Google tem prazo de 8 s; estourou, a fala é descartada e a escuta segue viva. (SPEC-20261231-1522)
- **saida-que-sumiu-cai-no-padrao** — Se o dispositivo de saída escolhido falha ao abrir, a fala toca pelo som padrão do Windows e o aviso sai uma vez só. (SPEC-20261231-1522)
- **audio-religa-limpo** — Parar o player com fala em andamento e ligar de novo deixa o worker vivo; liberar os alertas retidos libera também as chaves pendentes deles; cliente de voz Edge descartado encerra o laço e a thread dele; bloco PCM de tamanho ímpar na voz em streaming guarda o byte que sobra para o bloco seguinte. (SPEC-20261231-1522)
- **ptt-hid-leitura-que-falha** — No Push-to-Talk por HID, relatório cujos botões não puderam ser lidos não muda o estado do botão; só leitura bem-sucedida aperta ou solta. (SPEC-20261231-1522)
- **instrucao-de-estilo-gemini** — A instrução de estilo enviada à voz Gemini acompanha o estilo do engenheiro no momento de cada fala: "serio" guarda a de antes (firme, ágil, clara e objetiva), "parceiro" pede tom próximo e descontraído e "resenha" tom solto e bem-humorado, sem gritar; instrução passada explicitamente ao cliente continua valendo no lugar delas (SPEC-20261231-1741)
- **simbolos-lidos-por-extenso** — Antes de a Piper falar, `normalize_ptbr_for_tts` troca "P5" por "pê 5", "4/17" por "4 de 17", "~" por "cerca de", "%" por "por cento", "1,3x" por "1,3 vezes" e LF, RF, LR e RR pela roda por extenso (SPEC-20261231-1810)
- **retorno-quando-nao-entende** — Quando o piloto fala e a transcrição vem vazia ou falha, o engenheiro responde curto, no estilo escolhido ("Não peguei, repete?"): sempre que o Push-to-Talk gravou, e na janela de 8,5 s aberta pela palavra de chamada, uma vez por chamada, reabrindo a janela. Fora do Push-to-Talk e da janela, áudio sem palavra de chamada, eco e ruído não ganham fala: o motivo do descarte e o texto ouvido ficam como dado em `last_discard` da escuta (`sem_palavra_de_chamada`, `audio_curto`, `transcricao_vazia`, `eco`). O mesmo retorno sai no máximo uma vez a cada 4 s (SPEC-20261231-1846)
- **chamada-sozinha-responde** — Dita sozinha, a palavra de chamada ganha resposta falada com o primeiro nome do piloto ou "piloto" ("Fala, piloto."), no máximo uma a cada 5 s (SPEC-20261231-1846)

## Decisões arquiteturais ativas

- **winmm-direto** — No dispositivo padrão, a fala toca de forma assíncrona pelo `PlaySoundW` do WinMM, chamado via ctypes, para poder ser cortada na hora. Dispositivo escolhido pelo usuário usa PortAudio.
- **alto-fora-do-cooldown** — CRITICAL e HIGH ignoram o cooldown global porque as regras disparam esses alertas uma única vez; recusá-los na fila os perderia de vez.
- **toca-enquanto-sintetiza** — A primeira frase toca enquanto as seguintes são sintetizadas em paralelo, para reduzir a espera; o clique de rádio sai só na abertura e no fim da fala inteira.
- **validade-da-fala** — Um item pode ter idade máxima (`max_age_sec`), conferida só ao sair da fila; a dica de curva usa 2,5 s para não falar de uma curva que já passou.
- **portaudio-em-serie** — Abrir e fechar streams e consultar dispositivos passa pelo `PORTAUDIO_LOCK`, dividido entre player e escuta, porque o PortAudio não aceita isso em paralelo no Windows.
- **atalho-sem-duplicata** — Um mesmo aperto pode chegar por XInput, WinMM e Raw Input HID; a captura do atalho fica com um só, nessa ordem de preferência, e usa HID para os botões acima de 32, que o WinMM não enxerga.
- **reserva-local-na-falha** — a reserva da voz online é só a Piper, criada na primeira falha e guardada até o app ficar ocioso; perde-se a voz escolhida por pelo menos 30 s, em troca de o alerta não esperar outro tempo esgotado. (SPEC-20261231-1409)
- **mais-no-texto-do-atalho** — o atalho continua salvo como texto separado por "+", e "key:+" é lido como a própria tecla; não foi preciso converter atalhos já gravados. (SPEC-20261231-1414)
- **queda-so-na-abertura** — a fala só cai para o som padrão quando a saída escolhida falha ao abrir; falha no meio da fala não repete do início. (SPEC-20261231-1522)
- **worker-com-geracao** — o worker do player tem geração; religar com fala em andamento cria um novo e o antigo sai ao terminar a fala. Os avisos retidos são descartados no `stop()`. (SPEC-20261231-1522)
- **instrucao-lida-na-fala** — `GeminiTTSClient.style_instruction` nasce None e `_format_prompt` lê a instrução do estilo do momento; trocar o estilo não recria o cliente de voz. Edge e Piper não têm instrução de estilo: neles o estilo só muda o texto. (SPEC-20261231-1741)
- **normal-e-a-velocidade-de-fabrica** — a velocidade da fala é dita em por cento diante da normal de cada voz (Piper 1.18, Edge +40%), não de 1.00; "velocidade normal" volta a ser dita quando o piloto pede o normal (SPEC-20261231-1810)
- **retorno-pela-fila-com-chave-propria** — os retornos ao piloto ("Não peguei", "Fala, piloto", sem simulador, sem IA) saem por `enqueue_tts` com categoria `ai` e chave `feedback_*` com cooldown próprio (4 s, 5 s, 30 s, 300 s); assim não esperam o cooldown global, mas a mesma fala não se repete. Perde-se: retorno recusado pelo limite fica sem som nenhum, e as chaves `feedback_*` ficam fora do contexto da IA. (SPEC-20261231-1846)
- **descarte-so-como-dado** — áudio sem palavra de chamada fora da janela e do Push-to-Talk não ganha fala, só `last_discard` na escuta (motivo, texto, hora); quem for mostrar no feed (interface-feed-radio) lê dali. Perde-se o aviso sonoro para quem esqueceu a palavra de chamada. (SPEC-20261231-1846)
- **mudo-com-despedida-no-player** — ao silenciar por pedido, o volume já vale zero na tela e no arquivo, e o player toca só a próxima fala de categoria `ai`, nos 10 s seguintes, no volume anterior (`allow_farewell`). Mudo pelo controle da interface não tem despedida. (SPEC-20261231-1846)

## Gotchas

- **comando-ocupa-a-transcricao** — O comando roda na própria thread de transcrição, inclusive a chamada à IA. Até ele terminar, novas falas esperam em uma fila de 6 e o excedente é descartado sem aviso.
- **interrompida-conta-como-tocada** — Fala interrompida também marca o cooldown da chave e o global.
- **volume-no-proximo-trecho** — Volume e mudo só valem no próximo trecho sintetizado. Na Piper, a frase que já está tocando termina no volume antigo.
- **ponto-vira-virgula** — O espeak-ng lê "22.5" como 225 em português. Por isso o texto da Piper passa por `normalize_ptbr_for_tts`, que também repõe acentos e ajusta termos em inglês; a Edge recebe o texto cru.
- **taxa-real-da-piper** — A taxa de amostragem da Piper só é conhecida depois da primeira síntese. O player a lê após o primeiro trecho; ler antes pode tocar na velocidade errada.
- **buffer-do-winmm** — O buffer do WAV precisa existir até o som parar, porque o WinMM lê a memória durante a reprodução assíncrona.
- **alucinacao-no-silencio** — O Whisper devolve "obrigado", "tchau" e parecidos quando recebe silêncio. Essas frases só são descartadas com áudio quase mudo (RMS abaixo de 0,004); com som normal, passam como fala do piloto.
- **apelidos-da-chamada** — Só "apex" e "engenheiro" têm variações aceitas (como "ápice", "alex", "engenheira"); palavra de chamada personalizada exige a transcrição exata.
- **microfone-reserva-fica** — Se a reconexão funcionou no microfone padrão, a escuta segue nele até a próxima falha ou reinício, mesmo que o escolhido volte.
- **esc-cancela-captura** — Esc cancela a captura do atalho; por isso não pode ser escolhido como tecla de Push-to-Talk por ela.
- **ajuda-usa-critical** — Os exemplos da tela de ajuda entram na fila como CRITICAL. Se estiverem esperando, sobrevivem a uma interrupção.
- **folga-do-winmm** — cada chamada ao `PlaySoundW` termina com 80 ms de folga para o dispositivo esvaziar; repartir uma fala em blocos pequenos transforma essa folga em silêncio audível. (SPEC-20261231-1409)
- **escuta-antiga-ainda-viva** — parar a escuta espera só 2 s; uma transcrição mais longa continua na thread antiga, em paralelo com a nova, por isso nada que as duas usam para parar ou receber áudio pode ser compartilhado. (SPEC-20261231-1414)
- **edge-close-espera-a-sintese** — `close()` da voz Edge espera a síntese em curso em vez de cancelar, porque `CancelledError` passaria pelo `except Exception` do player e mataria o worker de áudio. (SPEC-20261231-1522)
- **erro-de-stt-com-escuta-armada** — se a transcrição falha com a escuta "armed", o status fica em "transcribing" até a janela expirar; não foi mexido. (SPEC-20261231-1522)
- **simbolos-so-na-piper** — `normalize_ptbr_for_tts` só roda na Piper e pega também a fala da IA; a barra só vira "de" entre inteiros diferentes ("50/50" e "1,8/1,9" ficam) e a sigla de roda não é trocada antes de palavra com maiúscula ("RR Racing"); "4x" vira "4 vezes" (SPEC-20261231-1810)
- **fala-piloto-cai-em-cima-do-comando** — a resposta à chamada toca enquanto o piloto já começa o comando, e a gravação sai marcada como "durante a fala"; sem a folga de 6 s (`ACK_GRACE_SEC`) esse comando seria descartado por falta da palavra de chamada. O eco dela é reconhecido pelas palavras do texto que a fila aceitou, inclusive com uma palavra só. (SPEC-20261231-1846)
- **nao-peguei-uma-vez-por-chamada** — na janela da chamada o "Não peguei" sai uma vez e reabre 8,5 s; sem esse limite (`_retry_used`), ruído de motor na janela viraria conversa sem fim. (SPEC-20261231-1846)

## Alternativas consideradas e rejeitadas

- **winsound-sincrono** — Só devolve o controle no fim do áudio, e nem `PlaySound(None)` o interrompe; o módulo também não aceita `SND_MEMORY` com `SND_ASYNC`.
- **directsound-como-padrao** — Perdia áudio no dispositivo padrão do Windows; foi trocado pela reprodução nativa.
- **reusar-conexao-da-edge** — A Microsoft encerra as conexões, e reusá-las causava picos de 3 a 7 s por tempo esgotado; cada fala abre uma nova e só o DNS fica em cache por 5 minutos.
- **encurtar-a-folga-do-winmm** — tirar os 80 ms cortaria o fim das frases, porque o WinMM não avisa quando o dispositivo terminou. (SPEC-20261231-1409)
- **tirar-apice-dos-apelidos** — "ápice" é como a transcrição costuma ouvir "Apex"; tirá-lo dos apelidos faria a chamada falhar fora do Push-to-Talk. (SPEC-20261231-1414)
- **ack-no-push-to-talk** — responder "Fala, piloto" a "Apex" dito sozinho no botão quebraria voz/ptt-dispensa-chamada (a frase inteira é o comando); no botão quem responde continua sendo o engenheiro. (SPEC-20261231-1846)
- **adiar-o-zero-do-volume** — zerar o volume só depois de a confirmação tocar deixaria tela, arquivo e fotografia do desfazer com o volume antigo por alguns segundos. (SPEC-20261231-1846)
