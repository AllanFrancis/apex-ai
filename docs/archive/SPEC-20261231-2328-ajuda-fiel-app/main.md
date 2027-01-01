# SPEC-20261231-2328-ajuda-fiel-app: Ajuda fiel app

**Porte:** M | **Áreas:** interface, box, ia | **Branch:** spec/ajuda-fiel-app | **Base:** main
**Programa:** engenheiro-humanizado
**Ordem:** 14

## Pedido

> O que é: a Ajuda ensina só o que o app faz, as demonstrações tocam a frase real, e dois defeitos achados no levantamento são corrigidos.
>
> Pedido do usuário (31/12/2026): "sugestões de melhorias na comunicação da VOZ do engenheiro, que seja uma fala mais humanizada e fluida. pode colocar girias (sem ofensas) e melhorias em todo o sistema. tanto nas informações mostradas como na usabilidade." Aprovou a lista de 14 SPECs.
>
> Áreas: interface, box, ia. Porte provável: M.
>
> Hoje (visto no código; CR = src/actions/command_router.py, ST = src/ai/strategist.py, HV = frontend/src/views/HelpView.tsx, HD = src/ui/desktop/help_dialog.py). Tudo abaixo veio de leitura das regras, sem executar: conferir com teste antes de mudar.
> - "abrir tela de pneus" (HV:387): não há aba de pneus (CR:49) nem regra (CR:744-813), e a lista da IA também não a tem (ST:151).
> - "quero entrar no box e apenas abastecer 50 litros" (HD:660-662) promete macro de chat; o roteador só gera macro com "avisa" ou "chat" (CR:823) e o prompt proíbe o envio automático (ST:127).
> - "pneu de chuva + fast repair" (HV:381): sem verbo, a regra de composto não dispara (CR:957-960, :992-1015); só o reparo seria marcado.
> - "Apex, quanto combustível até o fim?" (HV:485) responde tanque e autonomia (CR:2228), não se chega ao fim (CR:2193-2202).
> - "quanto falta de combustível?" (HD:905) não está na lista local (CR:2228-2238).
> - "A resposta exata do engenheiro" (HV:372) difere do real em Rejoin, combustível baixo, chuva com reparo e box exclusivo (src/ui/web_bridge.py:50-128 contra src/rules/engine.py:43, :327 e CR:1808).
> - as duas Ajudas se contradizem: interromper a fala (HV:384 contra HD:906; o código aceita, src/audio/voice_listener.py:586-598), 9 ou 11 overlays (HD:601), só Gemini (HD:226, :617-620, :753), 3 vozes citadas de 8 (HV:452, :480).
> - aceito e não ensinado: "esquece", "repete", "o que tem no box?", "tenho reparo rápido?", pressão, balanço de freio, "todos os overlays", "voz feminina", "tira do mudo", litros em galões.
> - defeito: "diferença pro carro da frente" está na lista de gap (CR:2327-2330), mas "diferenca" está na lista de bloqueio (CR:406), checada antes (CR:2005); a pergunta nunca é respondida localmente.
> - defeito: o overlay "Delta Frente & Trás" (gap_rivals) falta na lista do prompt (ST:130, :157) e na mensagem de overlay não encontrado (CR:1780); por comando local funciona (CR:1199-1204).
>
> Regras propostas:
> - todo comando de exemplo da Ajuda é atendido como a Ajuda descreve, com teste que percorre os exemplos.
> - a demonstração usa o mesmo texto que o engenheiro fala, lido da mesma fonte.
> - a Ajuda antiga (PySide) repete a nova ou aponta para ela.
> - os comandos aceitos e não ensinados entram na Ajuda.
> - "diferença pro carro da frente" é respondida localmente; gap_rivals entra nas duas listas.
>
> Cuidados:
> - convém vir por último: as demandas de voz mudam as frases que a Ajuda cita.
> - armadilha voz/ajuda-usa-critical: os exemplos entram na fila como CRITICAL.
> - armadilha projeto/listas-gemeas para a lista de overlays no prompt.

## Contrato

- [x] nova interface/ajuda-exemplos-atendidos: Todo comando que a Ajuda ensina, na tela React e no diálogo antigo, está em `HELP_GROUPS` e `HELP_DEMOS` de `src/ui/help_content.py`, com a rota prometida (ação local, pergunta respondida sem IA, ou só com IA), as ações e os pedaços da resposta; um teste manda cada um pelo roteador local, sem IA e sem rede, e confere rota, ações, efeito e resposta, e nenhuma das duas Ajudas escreve frase de comando fora dessa fonte
- [x] nova interface/ajuda-demonstracao-fala-real: O texto mostrado e o áudio tocado em cada demonstração da Ajuda são o mesmo e saem de onde o engenheiro tira a fala, no estilo escolhido em `audio.engineer_style`: frase de teste de `PHRASES`, frase de exemplo de `ALERT_CATALOG` (combustível baixo e retorno à pista) ou a resposta do roteador local ao comando do exemplo; o áudio é sintetizado na hora na voz ativa, não existe MP3 gravado em `assets/audio/help_demos`, e sem voz configurada o botão fica indisponível; as respostas de IA são exemplo escrito e vão marcadas como "Exemplo de resposta", porque o texto real muda com a corrida (suposto)
- [x] nova interface/ajuda-antiga-mesma-fonte: A Ajuda antiga (PySide) desenha os mesmos grupos de comandos e as mesmas demonstrações de `help_content.py` que a tela React, cita provedores, vozes e overlays pelas listas do app e não fala em "só Gemini"; o "Ouvir" dela põe a frase real na fila em prioridade HIGH com a chave de teste, fora do feed e do contexto da IA (suposto)
- [x] nova interface/ajuda-numeros-da-lista: A Ajuda não escreve quantidade nem lista fixa de overlays, provedores de IA ou vozes: a contagem e os nomes vêm de `VALID_OVERLAY_IDS` com `OVERLAY_NAMES`, de `PROVIDER_CATALOG` e de `VOICE_CATALOG`, entregues em `facts` por `/api/help/demos`
- [x] nova interface/ajuda-ensina-aceitos: A Ajuda ensina os comandos aceitos "esquece", "repete", "o que tem no box?", "tenho reparo rápido?", "qual a pressão dos pneus?", "qual o balanço de freio?", "esconde todos os overlays", "troca para voz feminina", "tira do mudo" e "coloca 10 galões", e diz que "repete" por voz reformula a última resposta (sem IA, repete a última fala) enquanto o botão "ouvir de novo" repete o texto exato, e que dizer "Apex" por cima da fala ou apertar o Push-to-Talk a interrompe
- [x] nova interface/vocabulario-fora-do-react: Fora das telas React o vocabulário é o mesmo: o comando digitado `/pit fr` responde "Reparo rápido marcado.", a interface antiga mostra "DEMONSTRAÇÃO" no lugar de "MOCK DATA", e a tela Grid & Mapa chama as listas de "Classificação" e "Relativo" e o fantasma de "saída do box"
- [x] nova box/diferenca-para-o-carro: "Qual a diferença pro (para o) carro da frente (de trás)?" é respondida sem IA com a distância em segundos; "diferença" em qualquer outra pergunta continua indo à IA
- [x] nova box/all-in-one-com-hifen: "Abrir painel All-in-One", escrito com hífen ou com espaços, abre o Painel All-in-One
- [x] nova ia/overlays-do-prompt-da-lista: As listas de overlays do prompt da IA (o que ela pode ligar e o alvo de `set_overlay`) e do `overlays_status` do contexto são montadas de `VALID_OVERLAY_IDS`, com os 11 ids, inclusive `gap_rivals` (Frente & Trás)

## Memória

- interface decisão ajuda-fonte-no-python: os comandos e as demonstrações da Ajuda moram em src/ui/help_content.py e chegam à tela React por /api/help/demos (demos, groups, facts); perde-se a Ajuda com texto completo quando a rota falha, caso em que a tela mostra o aviso com Tentar de novo e frases genéricas sem número
- interface decisão demonstracao-roda-o-roteador: o texto das demonstrações de comando é a resposta do roteador de verdade contra um MockTelemetryClient descartável, dentro de PHRASE_BOOK.untouched() e com o log do box calado, para não contar como fala dita nem escrever [MOCK PIT] no log
- interface decisão texto-da-demonstracao-por-estilo: a ponte guarda o texto listado de cada demonstração enquanto o estilo não muda, e o áudio fala esse texto; trocar o estilo sorteia de novo na próxima lista
- interface decisão ia-na-ajuda-e-exemplo: as quatro respostas de IA da Ajuda continuam escritas à mão e vão marcadas como Exemplo de resposta, porque não existe fonte determinística para elas
- interface armadilha ajuda-sem-voz-fica-muda: sem MP3 gravado, com a voz não configurada todos os Ouvir da Ajuda ficam indisponíveis (available falso e 503 no áudio)
- interface armadilha testes-antigos-liam-o-jsx-da-ajuda: testes de overlays e legenda procuravam nomes e "11 overlays" no HelpView.tsx; agora o texto vem de facts e quem quiser provar nome na Ajuda confere help_facts()
- interface armadilha antiga-so-guarda-gemini: as Configurações da interface antiga só cadastram a chave do Gemini; a Ajuda antiga diz isso e manda os outros provedores para a interface nova
- interface rejeitado ajuda-react-pela-fila-do-player: tocar a demonstração da tela React pela fila do rádio tiraria o botão Parar e o aviso de falha de áudio que já existiam; ficou a síntese na hora pela rota de áudio
- interface rejeitado exemplos-em-typescript: guardar os exemplos em frontend/src/config obrigaria o teste a ler TypeScript para mandar ao roteador Python e deixaria a Ajuda antiga com outra cópia
- box decisão diferenca-so-a-pergunta-pura: "diferença pro carro da frente" só é local quando o resto da frase é enchimento (qual, a, é, agora, em segundos); com qualquer outra palavra segue para a IA, inclusive pergunta composta com SOF ou combustível
- box armadilha diferenca-com-outra-preposicao: "diferença pra o carro da frente", "pro carro à frente" e "pro carro atrás" continuam bloqueadas e vão à IA
- box rejeitado atender-frases-sem-verbo: fazer "pneu de chuva + fast repair" e "abrir tela de pneus" funcionarem pediria regra nova de composto sem verbo e uma aba que não existe; a Ajuda passou a ensinar as frases que já funcionam
- ia decisão overlays-do-prompt-por-replace: ENGINEER_SYSTEM_PROMPT leva os marcadores <<OVERLAY_IDS_QUOTED>> e <<OVERLAY_IDS_PIPED>>, trocados logo depois da constante pela lista do roteador; o texto que explica cada id continua escrito à mão
- voz esquecer ajuda-usa-critical: a Ajuda antiga passou a tocar em HIGH com a chave de teste (speak_help_demo) e a tela React nunca usou a fila
- alertas esquecer ajuda-cita-frases-que-o-app-nao-diz: as demonstrações leem PHRASES e ALERT_CATALOG e os MP3 saíram do repositório

## Fora

- "abrir tela de pneus", "pneu de chuva + fast repair" sem verbo, "quanto combustível até o fim?" e "quanto falta de combustível?" não passam a ser atendidos: saem da Ajuda, que ensina no lugar "abrir telemetria", "coloca pneu de chuva e ativa reparo rápido", "o combustível dá até o fim?" e "quanto combustível eu tenho?" (suposto)
- "quero entrar no box e apenas abastecer 50 litros" não envia macro de chat (box/chat-so-com-pedido): a Ajuda deixa de prometer a macro
- a mensagem de overlay não encontrado não lista os overlays (box/resposta-em-duas-frases manda não ler a lista): fica com os dois exemplos, e o Frente & Trás nunca cai nela
- "voz feminina" sem verbo continua indo à IA; a Ajuda ensina "troca para voz feminina"

## Fechamento

2026-12-31 23:56 · branch spec/ajuda-fiel-app · base d926dccdf1

- Contrato: 9 de 9 com prova
- Regras que já valiam e ganharam teste: alertas/catalogo-unico, box/chat-so-com-pedido, box/litros-inteiros-para-cima, box/overlay-desconhecido, interface/botao-sem-acao-desabilitado, overlays/nomes-em-portugues
- Suíte completa: 2446 testes em 135,2 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: interface (+ajuda-exemplos-atendidos, +ajuda-demonstracao-fala-real, +ajuda-antiga-mesma-fonte, +ajuda-numeros-da-lista, +ajuda-ensina-aceitos, +vocabulario-fora-do-react, decisão ajuda-fonte-no-python, decisão demonstracao-roda-o-roteador, decisão texto-da-demonstracao-por-estilo, decisão ia-na-ajuda-e-exemplo, armadilha ajuda-sem-voz-fica-muda, armadilha testes-antigos-liam-o-jsx-da-ajuda, armadilha antiga-so-guarda-gemini, rejeitado ajuda-react-pela-fila-do-player, rejeitado exemplos-em-typescript); box (+diferenca-para-o-carro, +all-in-one-com-hifen, decisão diferenca-so-a-pergunta-pura, armadilha diferenca-com-outra-preposicao, rejeitado atender-frases-sem-verbo); ia (+overlays-do-prompt-da-lista, decisão overlays-do-prompt-por-replace); voz (esquecer); alertas (esquecer)
- Revisão: 11 achados
  - [importa] src/actions/command_router.py:2090: as quatro frases de _GAP_DIFFERENCE_PHRASES entraram na lista que responde o gap (2440) mas não na lista de gap de _count_factual_domains (2086-2099). "qual a diferença pro carro da frente e qual o SOF?" responde só o SOF e "...e quanto combustível eu tenho?" responde só o tanque, sem a distância; com "distância" no lugar de "diferença" a mesma pergunta conta 2 domínios e vai à IA, e antes desta SPEC ia à IA por causa do bloqueio. Rodado contra o MockTelemetryClient. → corrigido em src/actions/command_router.py (_is_gap_difference_question): pergunta composta tem palavra fora do enchimento e volta a ir à IA; provado em tests/test_ajuda_fiel_app.py
  - [importa] src/actions/command_router.py:2168: a exceção libera qualquer frase que contenha "diferenca pro/para o carro da frente/de tras" sem outro marcador, e mais abaixo "carro da frente" basta para o gap. "a diferença pro carro da frente tá aumentando?", "quantas voltas pra tirar a diferença pro carro da frente?", "a diferença pro carro da frente é grande, ataco?" e "qual a diferença pro carro da frente em tempo de volta?" passaram a receber só "Carro da frente em P3 está a 1,5 segundos." (antes iam à IA). O contrato box/diferenca-para-o-carro diz que "diferença" em qualquer outra pergunta continua indo à IA. Rodado. → corrigido em src/actions/command_router.py: a exceção só vale quando o resto da frase é enchimento; as quatro frases do achado viraram casos de teste
  - [importa] tests/test_ajuda_fiel_app.py:458: test_diferenca_em_outra_pergunta_continua_indo_a_ia só tem casos que outro marcador já bloqueia ("ritmo", "vale a pena") ou que não contêm a frase liberada; nenhum caso com a frase liberada seguida de outra pergunta, por isso os dois achados acima passam. → corrigido em tests/test_ajuda_fiel_app.py: seis casos novos com a frase liberada seguida de outra pergunta
  - [importa] tests/test_ajuda_fiel_app.py:54: o box do MockTelemetryClient nasce em 0x2f (quatro pneus e para-brisa), então `flags & wanted == wanted` passa mesmo que o comando não mexa nos pneus; "trocar pneu dianteiro direito" promete "Marca só o pneu dianteiro direito" e o teste não confere que os outros três saíram (só confere com clear_all). Hoje o efeito está certo (0x2f vira 0x22); a prova é que é vazia. `flags & TIRES == wanted` vale para todos os exemplos atuais. → corrigido em tests/test_ajuda_fiel_app.py: a prova dos pneus passou a ser flags & TIRES == wanted em todos os exemplos
  - [menor] src/ui/help_content.py:407: demo_text roda o roteador de verdade e spoken.confirmation marca confirm_open no PHRASE_BOOK global: cada abertura da Ajuda (lista da tela React ou diálogo antigo) troca a "última abertura dita" e zera _named_last sem nenhuma fala, então a próxima confirmação real pode repetir a abertura que o piloto acabou de ouvir (box/confirmacao-curta) e o nome pode sair em duas falas seguidas. Medido: _named_last True vira False depois de public_demos(). → corrigido em src/audio/alerts.py (PhraseBook.untouched) e src/ui/help_content.py, com teste
  - [menor] src/ui/help_content.py:399: o parâmetro `book` de demo_text/public_demos vale só para frase e alerta; nos KIND_COMMAND o texto sai sempre do PHRASE_BOOK global (spoken.confirmation), então public_demos(book=outro) devolve estilos misturados. Hoje ninguém passa `book`. → corrigido em src/ui/help_content.py: o parâmetro book saiu
  - [menor] src/ui/web_bridge.py:1403: _help_demo_texts é um só para o servidor e cada lista sorteia de novo (duas listas seguidas no estilo parceiro diferiram em 4 de 11 textos); uma segunda lista vinda de outra aba, do celular ou do efeito dobrado do modo dev faz o "Ouvir" da primeira tela falar texto diferente do mostrado. Na janela única do app não acontece. → corrigido em src/ui/web_bridge.py: o texto listado vale enquanto o estilo não muda, com teste em tests/test_web_bridge_v2.py
  - [menor] frontend/src/views/HelpView.tsx:351: com a lista ainda carregando ou com /api/help/demos em erro, `intro` é undefined e o botão "Ouvir o teste do rádio" fica desabilitado com o title "Sem voz configurada...", que não é o motivo; e o aviso de erro com "Tentar de novo" só aparece nas seções Sem IA e Com IA, não na Visão Geral (a que abre), em Voz nem no Guia Rápido, que caem nos textos genéricos em silêncio. → corrigido em frontend/src/views/HelpView.tsx: aviso de falha também na Visão Geral e motivo próprio no botão enquanto a lista não chegou
  - [menor] src/ui/desktop/help_dialog.py:589: "entende perguntas de continuação ('e eles aguentam até o fim?')" é frase de exemplo escrita fora de help_content (a fonte tem "E eles aguentam até o fim do stint?"); o teste da linha 171 só procura `pilot_says="` e `engineer_reply="` e não pega. → corrigido em src/ui/desktop/help_dialog.py: a frase solta saiu
  - [menor] src/actions/pit_controller.py:190: cada abertura da Ajuda grava umas 13 linhas INFO "[MOCK PIT] pit_command(fuel, 50)..." no log do app, inclusive numa sessão real do iRacing, onde parecem comandos de box que ninguém pediu. → corrigido em src/ui/help_content.py: o log do box fica em WARNING durante o exemplo, com teste
  - [menor] src/actions/command_router.py:433: "diferença pra o carro da frente", "pro carro à frente" e "pro carro atrás" seguem bloqueadas e vão à IA, enquanto a lista de gap aceita "carro a frente" e "carro atras" em outras frases; sem resposta errada, só sem resposta local. → aceito como está: as variações com outra preposição seguem para a IA, registrado como armadilha de box
- Decidido sem o usuário: interface/ajuda-demonstracao-fala-real, interface/ajuda-antiga-mesma-fonte
