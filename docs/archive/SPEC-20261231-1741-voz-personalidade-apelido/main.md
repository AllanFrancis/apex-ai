# SPEC-20261231-1741-voz-personalidade-apelido: Voz personalidade apelido

**Porte:** M | **Áreas:** voz, ia, alertas, interface | **Branch:** spec/voz-personalidade-apelido | **Base:** main
**Programa:** engenheiro-humanizado
**Ordem:** 2

## Pedido

> O que é: o piloto escolhe o estilo do engenheiro ("Sério", "Parceiro" ou "Resenha"), e o engenheiro passa a chamá-lo pelo primeiro nome que vem do iRacing. Vale para as frases fixas, para o prompt da IA e para a instrução de estilo da voz Gemini.
>
> Pedido do usuário (31/12/2026): "sugestões de melhorias na comunicação da VOZ do engenheiro, que seja uma fala mais humanizada e fluida. pode colocar girias (sem ofensas) e melhorias em todo o sistema. tanto nas informações mostradas como na usabilidade." Aprovou a lista de 14 SPECs. O estilo "Parceiro" (gíria leve) é o de fábrica, aprovado por ele.
>
> Áreas: voz, ia, alertas, interface. Porte provável: M.
>
> Hoje (visto no código):
> - não há campo de apelido nem uso do nome do piloto na fala; o nome existe na telemetria (driver_name, src/telemetry/state.py:189).
> - ENGINEER_SYSTEM_PROMPT (src/ai/strategist.py:102-161) pede "natural, amigável" só para conversa geral; não fala de gíria, humor nem apelido.
> - DEFAULT_STYLE_INSTRUCTION (src/audio/tts_client.py:208-212) fixa "voz firme, ágil, clara e objetiva".
> - tratamento misturado: "você" nas consultas, imperativo nos alertas, "piloto" só em textos parados.
>
> Regras propostas:
> - configuração de estilo com três níveis; "Sério" mantém as frases de hoje, "Parceiro" usa gíria leve, "Resenha" é o mais solto. Nenhum usa palavrão ou ofensa.
> - o engenheiro chama o piloto pelo primeiro nome que vem do iRacing (driver_name); decisão do usuário em 31/12/2026: "a quem vendo do iracing" (o que vem do iRacing). Não há campo para digitar.
> - sem nome na telemetria (app sem sessão, nome vazio), ele diz "piloto" (suposto).
> - o nome aparece em parte das falas, não em todas, e nunca em alerta crítico.
> - o prompt da IA recebe o estilo e o nome; o limite de 2 frases e 35 palavras continua.
>
> Cuidados:
> - configuração nova precisa do padrão em config/settings.default.yaml e do caminho apply_settings_update (projeto, fluxo-configuracao).
> - armadilha listas-gemeas: rótulos repetidos em settings_dialog.py e SettingsView.tsx.
> - o nome é dado pessoal: não vai para log nem para relatório de erro.

## Contrato

- [x] nova alertas/estilo-configuravel: `audio.engineer_style` escolhe o estilo do engenheiro entre "serio", "parceiro" e "resenha", com "parceiro" de fábrica em `config/settings.default.yaml`; a escolha vale na hora ao salvar, sem reiniciar, para as frases fixas, o prompt da IA e a instrução de estilo da voz Gemini; valor fora da lista no pedido é recusado antes de aplicar qualquer parte, e valor inválido ou ausente no arquivo vale como "parceiro" (suposto)
- [x] muda alertas/estilo-parceiro-de-fabrica: As versões são guardadas por estilo: "serio" traz a frase única de antes, "parceiro" tem gíria leve e é o de fábrica, e "resenha" é o mais solto; estilo que não tem versões para uma fala usa as do "parceiro" e, na falta delas, a do "serio"
- [x] muda alertas/giria-sem-ofensa: Nenhuma versão de fala, em nenhum estilo, tem palavrão, ofensa ou deboche do piloto; a gíria é leve no "parceiro" ("senta a bota", "segura a onda", "voltaça") e mais solta no "resenha" ("pau na máquina", "tá voando baixo"), que brinca com a corrida e nunca com o piloto
- [x] nova alertas/estilo-resenha-completo: O estilo "resenha" tem versões próprias, de 3 a 4, para todas as falas (alertas fixos, Rejoin e coach), diferentes das do "parceiro"; nos críticos elas seguem a palavra-chave na frente e o máximo de 8 palavras
- [x] nova alertas/nome-do-piloto: O engenheiro chama o piloto pelo primeiro nome que vem do iRacing (o do carro do jogador na telemetria), sem campo para digitar; sem nome (app sem sessão, nome vazio ou só o número do carro) ele diz "piloto"; nas frases fixas dos estilos "parceiro" e "resenha" o nome abre a fala ("Allan, box configurado.") em uma de cada três, em média, nunca em duas seguidas e nunca em alerta crítico; o estilo "serio" não põe nome nas frases fixas (suposto)
- [x] nova ia/estilo-e-nome-no-prompt: O prompt de sistema enviado a todo provedor leva o estilo escolhido e o primeiro nome do piloto (ou a ordem de dizer "piloto", sem inventar nome), pede o nome só em parte das respostas e proíbe palavrão, ofensa e deboche; o limite de 2 frases curtas e 35 palavras e o formato JSON continuam os mesmos nos três estilos
- [x] nova voz/instrucao-de-estilo-gemini: A instrução de estilo enviada à voz Gemini acompanha o estilo do engenheiro no momento de cada fala: "serio" guarda a de antes (firme, ágil, clara e objetiva), "parceiro" pede tom próximo e descontraído e "resenha" tom solto e bem-humorado, sem gritar; instrução passada explicitamente ao cliente continua valendo no lugar delas
- [x] nova interface/seletor-de-estilo: As Configurações têm o seletor "Estilo do engenheiro" com "Sério", "Parceiro" e "Resenha", na tela React (grava sozinho, como os outros seletores) e na interface antiga em PySide6; os rótulos e valores das duas telas vêm da mesma lista do Python e um teste compara as três
- [x] nova alertas/nome-fora-do-disco: O primeiro nome do piloto é dado pessoal e não é gravado pelo app: não aparece em log, o relatório de erro o troca por "piloto" e o registro do rádio em arquivo guarda "piloto" no lugar dele; na tela e na conversa com a IA ele aparece (suposto)

## Memória

- alertas decisão phrase-book-guarda-estilo-e-nome: `PHRASE_BOOK` (src/audio/alerts.py) é a única fonte em memória do estilo e do primeiro nome; a configuração escreve `style`, a leitura da telemetria escreve `driver_name`, e frases fixas, prompt da IA e voz Gemini leem dali a cada fala, sem cópia própria. Perde-se o isolamento: é estado global, e `tests/conftest.py` o devolve ao que era depois de cada teste.
- alertas decisão nome-so-com-piloto-informado: `driver_name` None desliga o tratamento nas frases fixas (testes e ferramentas que criam um `PhraseBook` solto); o app sempre informa, com "" quando não há nome, e aí vale "piloto".
- alertas decisão chance-um-meio-da-um-terco: a chance por fala é 1/2 porque o nome nunca sai em duas seguidas; a média fica em p/(1+p) = 1/3. Quem mudar `NAME_CHANCE` para 1/3 passa a ter 1 em 4.
- alertas decisão nome-conta-so-se-a-fila-aceitou: `address` só decide; quem entrega a fala avisa em `mark(..., named=)`. Fala recusada pela fila não gasta nem libera a vez do nome. No coach o callout conta como dito ao ser sorteado, como já valia para as versões.
- alertas decisão limpa-todo-nome-ja-visto: `scrub_driver_name` troca todos os nomes já informados no processo, com a grafia exata: a fala pode ser gravada depois de a sessão cair, e a caixa exata evita trocar o `max(a, b)` de um traceback quando o piloto é "Max". Nome igual a palavra capitalizada no meio de um texto ainda é trocado no arquivo.
- alertas armadilha saida-padrao-e-log-no-instalado: no app instalado (`--windowed`) o `print` vai para `logs/apex_ai_runtime.log`; todo `print` de fala ou resposta da IA em src/main.py passa por `scrub_driver_name`. `print` novo com texto falado sem isso grava o nome do piloto.
- alertas armadilha versao-nao-abre-com-nome-proprio: o nome entra na frente e a primeira letra da frase vai para minúscula (sigla como "ABS" fica); versão nova que abra com nome próprio sai errada ("Allan, são Pedro...").
- alertas armadilha nome-e-o-do-carro: o nome vem do carro do jogador em `standings` ou `relative`; quando ele some por instantes (garagem no começo da corrida) vale o último lido enquanto conectado. Em prova de equipe o nome do carro pode ser o do companheiro ao volante: não conferido com a SDK real.
- alertas armadilha address-sem-trava: `_named_last` é lido e escrito sem trava pela telemetria e pelas threads de comando; duas falas no mesmo instante podem sair as duas com nome. Aceito: não corrompe nada.
- ia decisão prompt-montado-a-cada-pedido: `engineer_system_prompt()` acrescenta estilo e nome ao fim de `ENGINEER_SYSTEM_PROMPT`, que fica intacto (os testes antigos o leem); os dois caminhos, OpenAI-compatível e Gemini, chamam a função a cada pedido. Respostas locais do roteador e o debriefing não levam estilo nem nome.
- voz decisão instrucao-lida-na-fala: `GeminiTTSClient.style_instruction` nasce None e `_format_prompt` lê a instrução do estilo do momento; trocar o estilo não recria o cliente de voz. Edge e Piper não têm instrução de estilo: neles o estilo só muda o texto.
- interface decisão estilo-em-audio: a chave é `audio.engineer_style` (seção que a tela de voz já grava), e não uma seção nova; a lista de rótulos é `ENGINEER_STYLE_LABELS` no Python, usada direto pela PySide6, com cópia em `ENGINEER_STYLES` de `frontend/src/config/settingsDraft.ts` conferida por teste.
- alertas rejeitado nome-no-estilo-serio: o "Sério" mantém as frases de hoje, então não recebe nome nas frases fixas; só a IA o usa nesse estilo.
- alertas rejeitado filtro-no-logging: um filtro de `logging` para tirar o nome não foi preciso; nenhum `logger` recebe texto falado, e o que ia para arquivo era `print`, registro do rádio e relatório de erro.

## Fora

- campo para digitar apelido: decisão do usuário, o nome vem do iRacing
- reescrever as frases do estilo "serio", inclusive as críticas: ficam as de hoje
- nome nas respostas locais do roteador (sem IA) e no debriefing

## Desenho

- `PHRASE_BOOK` (src/audio/alerts.py) é a única fonte em memória do estilo e do nome: a configuração escreve `PHRASE_BOOK.style`, a leitura da telemetria escreve `PHRASE_BOOK.driver_name`, e IA e voz Gemini leem dali na hora de cada pedido.
- `driver_name` None (ninguém informou o piloto: testes, ferramentas) desliga o tratamento nas frases fixas; o app sempre informa, com "" quando não há nome, e aí vale "piloto".

## Fechamento

2026-12-31 18:02 · branch spec/voz-personalidade-apelido · base 39804a8a95

- Contrato: 9 de 9 com prova
- Regras que já valiam e ganharam teste: alertas/critico-abre-com-palavra-chave, alertas/frases-com-versoes, interface/config-ao-vivo, interface/entrada-com-tipo-errado
- Suíte completa: 1558 testes em 98,1 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: alertas (+estilo-configuravel, ~estilo-parceiro-de-fabrica, ~giria-sem-ofensa, +estilo-resenha-completo, +nome-do-piloto, +nome-fora-do-disco, decisão phrase-book-guarda-estilo-e-nome, decisão nome-so-com-piloto-informado, decisão chance-um-meio-da-um-terco, decisão nome-conta-so-se-a-fila-aceitou, decisão limpa-todo-nome-ja-visto, armadilha saida-padrao-e-log-no-instalado, armadilha versao-nao-abre-com-nome-proprio, armadilha nome-e-o-do-carro, armadilha address-sem-trava, rejeitado nome-no-estilo-serio, rejeitado filtro-no-logging); ia (+estilo-e-nome-no-prompt, decisão prompt-montado-a-cada-pedido); voz (+instrucao-de-estilo-gemini, decisão instrucao-lida-na-fala); interface (+seletor-de-estilo, decisão estilo-em-audio)
- Revisão: 8 achados
  - [bloqueia] src/main.py:830: no .exe (--windowed) o stdout vai para logs/apex_ai_runtime.log e o print "[RADIO] (key) text" grava "Allan, box configurado." (idem a resposta da IA em :2001); alertas/nome-fora-do-disco pede o nome fora do log, e o teste da linha 464 só olha o logging no enfileiramento → corrigido em src/main.py (os dois `print` passam por `scrub_driver_name`), com teste que lê a saída padrão em tests/test_estilo_e_nome_do_piloto.py
  - [importa] src/audio/alerts.py:651: scrub_driver_name usa o nome do instante da gravação; se o nome virou "" (desconexão) entre a fala e a escrita, o radio.jsonl e o relatório de erro ficam com o nome → corrigido em src/audio/alerts.py (`known_names`: limpa todo nome já visto, não só o atual), com teste da gravação depois da desconexão
  - [importa] src/audio/alerts.py:632: _named_last muda antes de a fila aceitar; fala sem nome descartada por cooldown (ou callout do coach não tocado) entre duas com nome faz o piloto ouvir duas seguidas com o nome → corrigido em src/audio/alerts.py e src/audio/player.py (`mark(..., named=)` só quando a fila aceita), com teste de fala recusada no meio
  - [menor] src/audio/alerts.py:651: nome igual a palavra comum é trocado fora de contexto ("Max": max(a, b) vira piloto(a, b) no traceback; "Pedro": "São piloto abriu a torneira") → corrigido em parte em src/audio/alerts.py: a troca usa a grafia exata, então `max(a, b)` fica; palavra capitalizada igual ao nome ainda é trocada no arquivo, registrado como decisão
  - [menor] src/audio/alerts.py:628: address lê e escreve _named_last sem trava, chamado da thread da telemetria e das de comando; duas falas simultâneas podem sair as duas com nome → aceito sem mudança: pior caso são duas falas simultâneas com nome, sem corrupção; registrado como armadilha
  - [menor] src/audio/alerts.py:579: _lower_first baixa nome próprio ("Allan, são Pedro abriu a torneira."); first_name com capitalize() devolve "Jean-luc" e "O'neil" para nomes em maiúsculas (:562) → corrigido em src/audio/alerts.py (frase do "São Pedro" reescrita; `first_name` capitaliza cada parte: "Jean-Luc", "O'Neil"), com testes
  - [menor] src/audio/alerts.py:565: sem o carro do jogador em standings/relative (garagem no começo da corrida) o nome vira "piloto"; em prova de equipe tende a ser o do companheiro ao volante (não conferido na SDK) → corrigido em parte em src/main.py (conectado e sem o carro na lista, vale o último nome lido); prova de equipe fica registrada como armadilha, não conferida com a SDK real
  - [menor] tests/test_estilo_e_nome_do_piloto.py:369: o prompt do Gemini é provado por texto do fonte, não por chamada → aceito sem mudança: chamar o caminho do Gemini exigiria a SDK, que os testes não usam; o teste confere que o fonte chama a mesma função
- Decidido sem o usuário: alertas/estilo-configuravel, alertas/nome-do-piloto, alertas/nome-fora-do-disco
