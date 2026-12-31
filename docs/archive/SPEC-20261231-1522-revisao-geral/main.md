# SPEC-20261231-1522-revisao-geral: Revisao geral

**Porte:** G | **Áreas:** box, voz, overlays, interface, distribuicao, ia | **Branch:** spec/revisao-telemetria | **Base:** main

## Pedido

> Preciso que você faça um code-review desse projeto todo. E caso encontre problemas ja corrija, caso a mudança seja grande crie spec future. não tem necessidade de criar uma branch para fazer esse code review.

## Contrato

- [x] nova box/relato-nao-e-pedido: Frase que só relata combustível não marca abastecimento e segue para a IA: verbo de relato antes do número (tenho, estou com, sobraram, gastando, consumo, faltam), "N litros por volta", ou ação de outro no passado (colocou, botou, abasteceu). "Mais N litros", "N litros a mais" e "aumenta o combustível em N" são pedido relativo: o roteador local não marca N como total e deixa a frase para a IA. "Desliga o auto fuel" ou "abastecimento automático" fala da função, não do serviço, e não desmarca o combustível (suposto).
- [x] vale box/negacao-desmarca: "Tô sem combustível", "vou ficar sem combustível", "fiquei sem gasolina" e "estou sem pneu" são relato de falta e não desmarcam nada.
- [x] nova box/desfazer-e-overlay-com-negacao: O desfazer não age em frase negada ("não desfaz", "não precisa desfazer") nem em pergunta ("dá pra desfazer?", "posso desfazer depois?"). Nos overlays, "não tira o radar" não oculta, "não mostra" e "para de mostrar" não exibem, pergunta (como, por que, onde, ou "?") não age, e mostrar e ocultar na mesma frase valem cada um para o seu trecho.
- [x] vale box/chat-so-com-pedido: Frase negada ("não manda nada no chat") não envia; as macros de esquerda, direita, valeu e desculpa pedem "no chat" ou "macro", então "me avisa quando tiver carro na direita" não envia nada; "chat N" só é macro quando N fecha a frase ou vem com "macro" ou "número"; "coloca" não é verbo de chat; e o texto da mensagem não é lido também como ordem de box.
- [x] vale box/pergunta-nao-age: "O combustível pro final tá ok?", "combustível pra terminar a corrida dá?" e "dá pra trocar os pneus" não mudam o plano do box.
- [x] nova box/rodas-por-trecho: Quando a frase junta eixo e roda avulsa ("os traseiros e o dianteiro esquerdo"), cada trecho é lido sozinho e as rodas se somam. Recusar um eixo com os quatro marcados ("tira os pneus dianteiros") deixa os outros marcados.
- [x] vale box/pneus-sem-dizer-quais: Falar de pressão dos pneus (psi, kPa, pressão, calibragem) não marca troca.
- [x] nova box/volume-relativo: "Aumenta o volume em 20" e "abaixa o volume em 10 por cento" somam ou tiram esse tanto do volume atual; com verbo de ajuste na frase, "alto" e "baixo" não viram alvo; reclamação sem verbo ("o volume tá muito alto") abaixa o volume um passo em vez de pôr 90% (suposto).
- [x] nova box/litros-por-extenso: Litros ditos por extenso, de um a cento e cinquenta, são lidos pelo roteador local, inclusive com outro serviço na mesma frase.
- [x] entrega box-menores: set_fuel recusa NaN e infinito sem exceção; trocar de voz por nome exige a palavra "voz"; a tela de Ajuda só abre com pedido de abrir, não com "me ajuda"; "velocidade da fala em 120%" no fim da frase é atendida | comando: `.venv/Scripts/python.exe -m pytest -q tests/test_revisao_box.py`
- [x] nova voz/transcricao-google-com-prazo: A transcrição pelo Google tem prazo de 8 s; estourou, a fala é descartada e a escuta segue viva.
- [x] nova voz/saida-que-sumiu-cai-no-padrao: Se o dispositivo de saída escolhido falha ao abrir, a fala toca pelo som padrão do Windows e o aviso sai uma vez só.
- [x] vale voz/voz-desligada-fica-desligada: Transcrição que termina depois de a voz ser desligada não muda o status para "armed".
- [x] nova voz/audio-religa-limpo: Parar o player com fala em andamento e ligar de novo deixa o worker vivo; liberar os alertas retidos libera também as chaves pendentes deles; cliente de voz Edge descartado encerra o laço e a thread dele; bloco PCM de tamanho ímpar na voz em streaming guarda o byte que sobra para o bloco seguinte.
- [x] nova voz/ptt-hid-leitura-que-falha: No Push-to-Talk por HID, relatório cujos botões não puderam ser lidos não muda o estado do botão; só leitura bem-sucedida aperta ou solta.
- [x] nova overlays/linhas-em-escala-baixa: Standings e Relative mostram o número de linhas configurado em qualquer escala de 0,75 a 1,5, e no multiclasse a classe do piloto é desenhada antes de qualquer corte.
- [x] vale overlays/gap-frente-e-tras: A tendência do gap recomeça quando o carro mais próximo muda, e carro no pit road ou rebocado não é escolhido.
- [x] vale overlays/destravado-mostra-tudo-ligado: O radar destravado só usa os carros de exemplo quando falta o dado real (desconectado, fora da pista ou sem tráfego).
- [x] nova overlays/cartao-mapa-sem-fora-do-mundo: O mapa do cartão Apex AI não desenha carro fora do mundo nem rebocado.
- [x] vale overlays/reset-de-posicoes: Na interface antiga, "Resetar posições" também volta escala 1,0 e opacidade 0,95.
- [x] vale overlays/margem-de-combustivel: A janela antiga mostra a mesma margem dos overlays, e "--" quando não há.
- [x] vale overlays/obs-some-ao-fechar: Erro ao desenhar um quadro numa página do OBS não para a atualização; a página segue pedindo o estado.
- [x] entrega legada-lista-os-11: menu e Configurações da interface antiga listam os 11 overlays, com gap_rivals e apex_ai | comando: `.venv/Scripts/python.exe -m pytest -q tests/test_revisao_overlays_qt.py`
- [x] nova distribuicao/fechar-o-dialogo-cancela: Fechar o diálogo de atualização da interface antiga durante o download cancela: o instalador não é aberto nem o app encerrado.
- [x] vale interface/tema-all-in-one-separado: Na janela separada do All-in-One vale a escala de fonte dela, não a do painel principal.
- [x] nova interface/falha-de-carga-aparece: Em Configurações e Telemetria, resposta de erro ou falha de rede mostra mensagem com opção de tentar de novo em vez de travar em "Carregando" ou deixar a tela em branco; "salvas" só aparece quando o app confirmou, e as chaves digitadas só são limpas nesse caso. Na Telemetria, detalhe e debriefing que chegam de uma sessão que não é mais a selecionada são descartados.
- [x] vale interface/boas-vindas-em-ordem: Fechar o vídeo ou o tour com Esc vale como fechar pelo botão: marca como visto e chama o próximo.
- [x] entrega frontend-menores: navegar por voz sai do Modo Foco; ligar o Modo Economia não apaga edições não salvas; o campo hexadecimal de cor aceita digitação; sliders de overlays e de volume têm valor local com espera antes de enviar e não voltam durante o arrasto | comando: `frontend/node_modules/.bin/tsc --noEmit -p frontend`
- [x] vale interface/ritmo-do-websocket: Cliente que para de ler é fechado depois de 1 s e não atrasa os outros; erro ao montar o estado é registrado e o servidor segue no ar.
- [x] nova interface/entrada-com-tipo-errado: Corpo ou seção com tipo errado em qualquer rota (`alerts: null`, volume infinito, porta do OBS nula ou fora de 1 a 65535, overlay que não é objeto, corpo que não é objeto) responde 400 e não aplica nada; as páginas locais do OBS só são regravadas depois de o servidor abrir a porta.
- [x] vale interface/companion-desligado-por-padrao: Desligar o Companion derruba também as conexões da rede que já estavam abertas.
- [x] nova interface/gravacoes-em-ordem: Dois salvamentos quase juntos deixam no `settings.yaml` o estado mais novo; a gravação segue a ordem em que as mudanças foram aplicadas.
- [x] nova interface/bandeja-que-falha-mostra-a-janela: Com "iniciar minimizado" ligado, se o ícone da bandeja não pôde ser criado a janela aparece.
- [x] vale distribuicao/instancia-nova-substitui-antiga: Rodando pelo código-fonte numa venv, a instância travada também é reconhecida e encerrada: o arquivo de instância guarda a imagem real do processo.
- [x] vale distribuicao/download-so-do-github-oficial: Cada redirecionamento é conferido contra a lista de domínios e recusado fora dela ou sem https; caminho com ".." é recusado.
- [x] nova distribuicao/download-incompleto: Download que termina com menos bytes que o anunciado é apagado e relatado como "download incompleto, tente de novo", não como falha de segurança; o arquivo é baixado com nome provisório e renomeado no fim; instaladores de outras versões na pasta temporária são apagados antes de um novo download.
- [x] nova distribuicao/tag-fora-do-padrao: Tag com dois números ("v2.2") vale como "2.2.0"; texto que não começa pela versão ("release-2026.12.31") não é versão e não é oferecido.
- [x] nova distribuicao/settings-invalido-nao-trava: `settings.yaml` ilegível ou que não é um mapa é guardado como `settings.yaml.corrompido`, o app abre com os padrões e avisa.
- [x] entrega padroes-e-dependencias: `settings.default.yaml` ganha os padrões que o código lê (auto_fuel, voice.groq_whisper_auto, overlays escala/opacidade/linhas e os 11 ids) e perde `mock.lap_length_km`; `cryptography` entra no requirements.txt e no preflight | comando: `.venv/Scripts/python.exe -m pytest -q tests/test_revisao_distribuicao.py`
- [x] nova ia/chave-com-espaco-e-recusada: Chave de API com espaço, quebra de linha ou caractere de controle no meio é recusada ao salvar, com mensagem, e nunca chega ao provedor, ao log nem ao `.env`.
- [x] vale ia/chave-nunca-sai-inteira: Mensagem de erro de provedor que traga uma chave conhecida sai com ela mascarada no log e na interface.
- [x] nova ia/env-gravado-inteiro: O `.env` é escrito em arquivo temporário e trocado de uma vez; se a gravação dele falha, o erro é avisado e o restante das configurações ainda é salvo.
- [x] nova ia/ollama-endereco-preservado: Atualizar o Ollama sem mandar `base_url` mantém o endereço configurado.
- [x] nova ia/resposta-de-sessao-anterior: Pergunta que começou antes da troca de sessão não grava turno no histórico nem lote no desfazer da sessão nova.
- [x] entrega chat-ignorado-nao-e-enviado: `/chat` em cooldown não registra "ENVIADA" no log de controle | comando: `.venv/Scripts/python.exe -m pytest -q tests/test_revisao_ia_main.py`

## Memória

- box decisão relato-pelo-verbo-colado: relato de combustível só vale com o verbo colado ao número (entre eles cabem "só", "uns", "de"), conferido no texto ainda com pontuação; relato com outra oração no meio volta a ser pedido, e alguma frase de relato mais solta ainda pode marcar litros.
- box decisão relativo-manda-a-frase-inteira-a-ia: "mais N litros" junto de outro serviço faz o roteador local não agir em nada da frase, para a IA somar; "tira 10 litros e troca os pneus" ficou como era (só os pneus) para não mudar resultado antigo.
- box decisão recusa-de-eixo-usa-o-plano: "tira os pneus dianteiros" emite `clear_tires` com `only`, e a execução remarca as rodas que sobram a partir de `pit_sv_flags`; o prompt da IA não conhece esse parâmetro.
- box armadilha interrogacao-manda-overlay-a-ia: "pode tirar o radar?" não age mais localmente e depende da IA; "tira o radar, tá?" segue agindo.
- box armadilha recado-do-chat-fora-do-box: o trecho extraído para o chat é o mesmo que deixa de ser lido como ordem de box; mexer em um sem o outro volta a marcar serviço citado no recado.
- voz decisão queda-so-na-abertura: a fala só cai para o som padrão quando a saída escolhida falha ao abrir; falha no meio da fala não repete do início.
- voz decisão worker-com-geracao: o worker do player tem geração; religar com fala em andamento cria um novo e o antigo sai ao terminar a fala. Os avisos retidos são descartados no `stop()`.
- voz armadilha edge-close-espera-a-sintese: `close()` da voz Edge espera a síntese em curso em vez de cancelar, porque `CancelledError` passaria pelo `except Exception` do player e mataria o worker de áudio.
- voz armadilha erro-de-stt-com-escuta-armada: se a transcrição falha com a escuta "armed", o status fica em "transcribing" até a janela expirar; não foi mexido.
- overlays decisão overlay-flutuante-sem-piso-de-escala: o piso 0,88/0,90 e o modo estreito valem só para o painel compacto da janela antiga; o overlay flutuante encolhe até 0,50. No multiclasse os cabeçalhos de classe consomem linhas, então aparecem menos que o configurado, mas o piloto sempre aparece.
- overlays armadilha obs-html-e-gerado: `OBSOverlayServer.start()` regrava os `obs/*.html` versionados quando roda do código-fonte; teste ou experimento que suba o servidor sem `local_dir` temporário suja o repositório.
- interface decisão um-envio-por-cliente: cada cliente do WebSocket tem a sua tarefa de envio com prazo de 1 s; quem ainda não terminou o envio anterior perde o quadro, quem estoura é abortado.
- interface decisão validar-antes-de-aplicar: `apply_settings_update` confere o pedido inteiro e levanta `ValueError` sem aplicar nada; valor não numérico em campo numérico e seção `null`, antes ignorados em silêncio, são recusados. Quem chama trata o erro (a ponte responde 400, o diálogo antigo mostra a mensagem).
- interface decisão aviso-de-salvamento-parcial: quando o `.env` não grava, a resposta do PATCH traz `warning` e a tela mantém as chaves digitadas; o aviso fica em `app.last_settings_warning`, que é do último salvamento e pode se misturar em dois salvamentos simultâneos.
- interface armadilha companion-na-porta-local: com a porta do Companion igual à porta local (modo dev), desligá-lo não derruba conexão nenhuma, porque não há como distingui-las.
- interface armadilha prova-do-frontend-le-o-fonte: os componentes React não têm teste de renderização; a prova são funções puras em `frontend/src/config/uiGuards.ts` e testes pytest que conferem trechos do `.tsx`, e esses quebram ao renomear o trecho.
- interface armadilha crlf-esconde-a-prova: arquivo de teste gravado com CRLF não é lido pelo `specctl` como prova das regras; os testes do projeto são LF.
- distribuicao decisão erro-de-leitura-nao-e-corrupcao: só YAML inválido ou que não é mapa troca o `settings.yaml` pelos padrões; arquivo em uso ou sem permissão, e cópia `.corrompido` que não pôde ser guardada, param a abertura sem tocar no arquivo.
- distribuicao decisão limpeza-so-na-pasta-padrao: instaladores de outras versões só são apagados em `%TEMP%\ApexAI_Update`, e só subpastas diretas; sem `Content-Length` não há conferência de tamanho, quem decide é o hash.
- ia decisão chave-ruim-recusa-o-pedido: uma chave com espaço ou quebra de linha recusa o salvamento inteiro, inclusive as outras chaves válidas do mesmo pedido; e se o `.env` não grava, a chave também não vale em memória.
- ia armadilha acao-de-sessao-antiga-ainda-executa: pergunta que atravessa a troca de sessão não grava turno nem lote de desfazer, mas as ações dela ainda são executadas.
- projeto decisão fluxo-configuracao: interface → `apply_settings_update` confere tudo → aplica → grava o YAML na ordem numerada; a recusa volta como `ValueError` (400 na ponte) e a falha do `.env` como `warning` na resposta, sem impedir o resto.

## Fora

- PTT por HID que fica preso ao desconectar o volante, estado por dispositivo e ordem do atalho combinado: precisam de hardware para conferir; ficam em docs/future.
- Persistir o dispositivo de áudio pelo nome, `config/settings.yaml` fora do Git, teto de versão das dependências, modelos com hash fixo, desinstalador que fecha o app, erro de porta do OBS na tela, orientação do mapa no cartão, deriva do mapa da pista: ficam em docs/future.
- Falhas de segurança já conhecidas do servidor local (Origin, PIN, CORS): tratadas à parte.

## Desenho

Correções locais, sem módulo nem interface nova. Cada tarefa é dona dos seus arquivos; `src/main.py` é só da T6. Testes novos por tarefa em `tests/test_revisao_<tarefa>.py`. Lógica nova do frontend que precise de prova vai para módulo `.ts` puro em `frontend/src/config/`, testado por node como `tests/test_telas_e_overlays.py` já faz. Risco: frases de box já cobertas por `tests/test_box_frases_comuns.py` não podem mudar de resultado.

## Tarefas

- T1 box | arquivos: src/actions/command_router.py, src/actions/box_phrases.py, src/actions/pit_controller.py, tests/test_revisao_box.py | regras: box/relato-nao-e-pedido, box/negacao-desmarca, box/desfazer-e-overlay-com-negacao, box/chat-so-com-pedido, box/pergunta-nao-age, box/rodas-por-trecho, box/pneus-sem-dizer-quais, box/volume-relativo, box/litros-por-extenso
- T2 voz | arquivos: src/audio/player.py, src/audio/voice_listener.py, src/audio/tts_client.py, src/input/ptt.py, tests/test_revisao_voz.py | regras: voz/transcricao-google-com-prazo, voz/saida-que-sumiu-cai-no-padrao, voz/voz-desligada-fica-desligada, voz/audio-religa-limpo, voz/ptt-hid-leitura-que-falha
- T3 overlays qt | arquivos: src/ui/desktop/overlays.py, src/ui/desktop/bo2_widgets.py, src/ui/desktop/extra_overlays.py, src/ui/desktop/radar_widget.py, src/ui/desktop/window.py, src/ui/desktop/settings_dialog.py, src/ui/desktop/update_dialog.py, tests/test_revisao_overlays_qt.py | regras: overlays/linhas-em-escala-baixa, overlays/gap-frente-e-tras, overlays/destravado-mostra-tudo-ligado, overlays/cartao-mapa-sem-fora-do-mundo, overlays/reset-de-posicoes, overlays/margem-de-combustivel, distribuicao/fechar-o-dialogo-cancela
- T4 frontend | arquivos: frontend/src/App.tsx, frontend/src/views/SettingsView.tsx, frontend/src/views/TelemetryView.tsx, frontend/src/views/AllInOneDashboardView.tsx, frontend/src/views/OverlaysObsView.tsx, frontend/src/components/VoiceOrbDock.tsx, tests/test_revisao_frontend.py | regras: interface/tema-all-in-one-separado, interface/falha-de-carga-aparece, interface/boas-vindas-em-ordem
- T5 distribuicao | arquivos: src/updater/updater.py, src/updater/integrity.py, src/diagnostics/single_instance.py, src/telemetry/monitor.py, src/preflight.py, config/settings.default.yaml, requirements.txt, tests/test_revisao_distribuicao.py | regras: distribuicao/instancia-nova-substitui-antiga, distribuicao/download-so-do-github-oficial, distribuicao/download-incompleto, distribuicao/tag-fora-do-padrao, distribuicao/settings-invalido-nao-trava
- T6 ia e main | arquivos: src/ai/env_config.py, src/ai/providers.py, src/ai/strategist.py, src/main.py, tests/test_revisao_ia_main.py | regras: ia/chave-com-espaco-e-recusada, ia/chave-nunca-sai-inteira, ia/env-gravado-inteiro, ia/ollama-endereco-preservado, ia/resposta-de-sessao-anterior, interface/gravacoes-em-ordem
- T7 servidores | arquivos: src/ui/web_bridge.py, src/ui/desktop_v2.py, src/obs/overlay_server.py, tests/test_revisao_servidores.py | regras: interface/ritmo-do-websocket, interface/entrada-com-tipo-errado, interface/companion-desligado-por-padrao, interface/bandeja-que-falha-mostra-a-janela, overlays/obs-some-ao-fechar

## Fechamento

2026-12-31 15:58 · branch spec/revisao-telemetria · base 81c045c3b3

- Contrato: 45 de 45 com prova
- Regras que já valiam e ganharam teste: distribuicao/comparacao-de-versao, distribuicao/instalador-verificado-antes-de-abrir, overlays/standings-multiclasse, projeto/chave-so-no-env
- Suíte completa: 1328 testes em 92,5 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: box (+relato-nao-e-pedido, +desfazer-e-overlay-com-negacao, +rodas-por-trecho, +volume-relativo, +litros-por-extenso, decisão relato-pelo-verbo-colado, decisão relativo-manda-a-frase-inteira-a-ia, decisão recusa-de-eixo-usa-o-plano, armadilha interrogacao-manda-overlay-a-ia, armadilha recado-do-chat-fora-do-box); voz (+transcricao-google-com-prazo, +saida-que-sumiu-cai-no-padrao, +audio-religa-limpo, +ptt-hid-leitura-que-falha, decisão queda-so-na-abertura, decisão worker-com-geracao, armadilha edge-close-espera-a-sintese, armadilha erro-de-stt-com-escuta-armada); overlays (+linhas-em-escala-baixa, +cartao-mapa-sem-fora-do-mundo, decisão overlay-flutuante-sem-piso-de-escala, armadilha obs-html-e-gerado); distribuicao (+fechar-o-dialogo-cancela, +download-incompleto, +tag-fora-do-padrao, +settings-invalido-nao-trava, decisão erro-de-leitura-nao-e-corrupcao, decisão limpeza-so-na-pasta-padrao); interface (+falha-de-carga-aparece, +entrada-com-tipo-errado, +gravacoes-em-ordem, +bandeja-que-falha-mostra-a-janela, decisão um-envio-por-cliente, decisão validar-antes-de-aplicar, decisão aviso-de-salvamento-parcial, armadilha companion-na-porta-local, armadilha prova-do-frontend-le-o-fonte, armadilha crlf-esconde-a-prova); ia (+chave-com-espaco-e-recusada, +env-gravado-inteiro, +ollama-endereco-preservado, +resposta-de-sessao-anterior, decisão chave-ruim-recusa-o-pedido, armadilha acao-de-sessao-antiga-ainda-executa); projeto (decisão fluxo-configuracao)
- Revisão: 14 achados
  - [importa] src/actions/box_phrases.py:138: "aumenta o combustível para 50 litros", "reduz o combustível para 30 litros", "diminui para 20 litros" e "aumenta pra 60 litros" marcavam N e agora não fazem nada (viram "relative"); com outro serviço na frase ("reduz pra 30 litros e troca os pneus") só os pneus saem e a frase nem chega à IA. O contrato só trata como relativo "aumenta o combustível em N"; "para/pra N" é valor absoluto. → corrigido em src/actions/box_phrases.py ("para/pra N litros" volta a marcar o total; teste em tests/test_revisao_box.py)
  - [importa] src/actions/box_phrases.py:137: "troca os pneus e coloca mais 5 litros" executa só os pneus; como o roteador local agiu, a frase não vai para a IA (box/local-vence-a-ia) e o pedido de combustível some sem aviso. box/relato-nao-e-pedido pede que o pedido relativo fique para a IA. → corrigido em src/actions/box_phrases.py (pedido relativo com outro serviço manda a frase inteira à IA)
  - [importa] src/actions/box_phrases.py:459: o relato engole até 3 palavras entre o verbo e o número e atravessa a vírgula (o trecho chega sem pontuação): "tem pouco combustível, 30 litros", "falta combustível, 40 litros", "sobrou pouco, 50 litros", "faltam dez voltas, 30 litros", "tô com pouco combustível, quero 30 litros" e "coloca o mesmo que o líder colocou, 40 litros" marcavam N e agora não fazem nada. → corrigido em src/actions/box_phrases.py (relato conferido com a pontuação; só palavras de ligação entre verbo e número)
  - [importa] src/actions/box_phrases.py:487: "trinta vírgula cinco litros" (e "coloca trinta vírgula cinco litros") marca 5 litros: só "cinco litros" casa e vira "trinta virgula 5 litros". Antes a frase ia para a IA. Falta barrar número por extenso precedido de "vírgula"/"ponto" (e de outro número por extenso que não casou, como em "quinhentos e vinte e cinco litros", que também marca 5). → corrigido em src/actions/box_phrases.py (por extenso depois de "vírgula", "ponto" ou outro número não é convertido)
  - [importa] src/actions/command_router.py:955: _without_chat_message corta do primeiro verbo de chat até "no chat", mesmo com a ordem de box no meio: "manda 40 litros e avisa no chat que vou parar", "pede pra trocar os quatro pneus e manda desculpa no chat" e "fala pro time trocar os pneus e manda valeu no chat" perdem o combustível ou os pneus que antes eram marcados (e a mensagem enviada continua sendo o texto da ordem). → corrigido em src/actions/command_router.py (o corte cobre só o recado; a ordem de box antes dele vale)
  - [importa] src/telemetry/monitor.py:40: OSError na leitura (arquivo em uso por outro programa, trava passageira) é tratado como settings.yaml corrompido. Se a trava passa logo, o arquivo válido do usuário vira .corrompido e o app sobe com os padrões; se o rename e a regravação também falham, só há log (que ainda diz "guardada como settings.yaml.corrompido"), o app segue com padrões em memória e o primeiro apply_settings_update regrava o settings.yaml real sem cópia. Antes o app parava no erro sem tocar no arquivo. → corrigido em src/telemetry/monitor.py (erro de leitura sobe; sem a cópia guardada nada é recriado; testes em tests/test_revisao_integracao.py)
  - [importa] src/telemetry/monitor.py:69: o "avisa" de distribuicao/settings-invalido-nao-trava é só logger.warning; src/ não configura nenhum handler de log e a build é --windowed, então no app instalado o piloto abre com tudo nos padrões e não vê aviso nenhum. → corrigido em src/main.py (`announce_settings_recovery` põe o aviso no feed e no log de corrida ao abrir)
  - [importa] src/ai/env_config.py:71: o temporário do .env (".env.<pid>.<hex>.tmp") leva as chaves reais e não é ignorado pelo Git (.gitignore:6 só tem ".env"; git check-ignore confirma). Se o processo morre entre gravar e trocar, o arquivo fica na raiz do repositório público como não rastreado e entra num "git add -A". Fere projeto/chave-so-no-env. → corrigido em .gitignore (`.env.*.tmp`)
  - [importa] src/main.py:1518: quando o .env não grava, apply_settings_update devolve ok com as configurações; a tela (frontend/src/views/SettingsView.tsx:445-452) mostra "Configurações salvas e aplicadas ao vivo" e apaga as chaves digitadas, embora nenhuma tenha sido salva. O erro só aparece no feed de outra aba. interface/falha-de-carga-aparece pede que as chaves digitadas só sejam limpas quando o app confirmou. → corrigido em src/main.py, src/ui/web_bridge.py e frontend/src/views/SettingsView.tsx (resposta com `warning`; a tela mantém as chaves e mostra o erro)
  - [menor] src/actions/box_phrases.py:142: "vamos ficar sem pneus nessa parada" e "essa parada vai ficar sem combustível" são decisão do piloto e desmarcavam o serviço; agora são lidas como relato de falta. O contrato só lista "vou ficar sem" e "fiquei sem". → corrigido em src/actions/box_phrases.py (relato de falta só em primeira pessoa; "vamos ficar sem pneus nessa parada" desmarca)
  - [menor] src/actions/command_router.py:515: negação dentro do recado bloqueia o envio: "manda no chat que eu não vou pedir desculpa" não envia mais nada. → corrigido em src/actions/command_router.py (só a negação antes do verbo de chat cancela)
  - [menor] src/actions/command_router.py:537: "quando", "onde" e "qual" no começo da frase valem como pergunta mesmo em ordem: "quando eu entrar no box mostra o radar" não exibe mais. → corrigido em src/actions/command_router.py ("quando" não é pergunta; imperativo de overlay depois vale como ordem)
  - [menor] src/main.py:1588: a mensagem do feed leva o texto cru do OSError, com o caminho completo do .env (C:\Users\<nome>\...), sem passar por sanitize_text. → corrigido em src/main.py (o feed leva só o tipo do erro, sem o caminho do .env)
  - [menor] frontend/src/views/TelemetryView.tsx:74: com o debriefing da sessão A em andamento, trocar para B mostra o "carregando" de A em B e o pedido de B é ignorado em silêncio; quando A volta, é descartado e B fica sem nada. → corrigido em frontend/src/views/TelemetryView.tsx (o debriefing em curso é por sessão; trocar de sessão libera o pedido)
- Exceções aceitas (os skipif sao por plataforma (imagem do processo e NotifyIcon so existem no Windows) ou por node ausente, e os type: ignore estao em dubles de teste e em duas assinaturas herdadas do urllib):
  - src/updater/updater.py:146: aviso do verificador silenciado
  - src/updater/updater.py:152: aviso do verificador silenciado
  - tests/test_revisao_distribuicao.py:49: teste desligado
  - tests/test_revisao_distribuicao.py:60: teste desligado
  - tests/test_revisao_distribuicao.py:118: aviso do verificador silenciado
  - tests/test_revisao_distribuicao.py:159: aviso do verificador silenciado
  - tests/test_revisao_distribuicao.py:435: aviso do verificador silenciado
  - tests/test_revisao_distribuicao.py:641: aviso do verificador silenciado
  - tests/test_revisao_ia_main.py:259: aviso do verificador silenciado
  - tests/test_revisao_ia_main.py:489: aviso do verificador silenciado
  - tests/test_revisao_overlays_qt.py:158: aviso do verificador silenciado
  - tests/test_revisao_overlays_qt.py:330: aviso do verificador silenciado
  - tests/test_revisao_servidores.py:100: aviso do verificador silenciado
  - tests/test_revisao_servidores.py:101: aviso do verificador silenciado
  - tests/test_revisao_servidores.py:102: aviso do verificador silenciado
  - tests/test_revisao_servidores.py:148: aviso do verificador silenciado
  - tests/test_revisao_servidores.py:195: aviso do verificador silenciado
  - tests/test_revisao_servidores.py:201: aviso do verificador silenciado
  - tests/test_revisao_servidores.py:202: aviso do verificador silenciado
  - tests/test_revisao_servidores.py:203: aviso do verificador silenciado
  - tests/test_revisao_servidores.py:204: aviso do verificador silenciado
  - tests/test_revisao_servidores.py:206: aviso do verificador silenciado
  - tests/test_revisao_servidores.py:207: aviso do verificador silenciado
  - tests/test_revisao_servidores.py:226: aviso do verificador silenciado
  - tests/test_revisao_servidores.py:246: aviso do verificador silenciado
  - tests/test_revisao_servidores.py:410: aviso do verificador silenciado
  - tests/test_revisao_servidores.py:521: aviso do verificador silenciado
  - tests/test_revisao_servidores.py:581: aviso do verificador silenciado
  - tests/test_revisao_servidores.py:595: aviso do verificador silenciado
  - tests/test_revisao_servidores.py:604: teste desligado
  - tests/test_revisao_servidores.py:609: aviso do verificador silenciado
