# SPEC-20270101-1605-personalidade-engenheiro-prompt-ia-dicionario-gi: Personalidade do engenheiro no prompt da IA com dicionario de girias editavel

**Porte:** M | **Áreas:** ia, interface | **Branch:** spec/personalidade-engenheiro-prompt-ia-dicionario-gi | **Base:** main

## Pedido

> ok use o prompt, vamos implementar, vamos adicionar os estilos e definir eles em configurações.
>
> <pasted_content id="31a5">
> ESTILO SÉRIO: tom profissional, direto e objetivo. Não use o dicionário nem piada; a emoção aparece só na firmeza da frase.
>
> ESTILO PARCEIRO: tom próximo e descontraído, de parceiro de equipe. Gíria leve, de preferência em português; expressão em inglês só em momento forte (ultrapassagem, melhor volta, últimas voltas, resultado).
>
> ESTILO RESENHA: tom bem solto e bem-humorado, de amigo no rádio. Pode usar o dicionário com mais frequência e brincar com a corrida, nunca com o piloto; a informação pedida vem primeiro e continua exata.
> </pasted_content id="31a5">
>
> pode iniciar vamos seguir suas recomendações e deixar esse projeto irado.

## Contrato

- [x] nova ia/personalidade-no-prompt: O prompt de sistema de todo pedido à IA leva, depois de `ENGINEER_SYSTEM_PROMPT`, o bloco de personalidade: o dado pedido vem primeiro e a emoção depois, no máximo uma expressão do dicionário por resposta e nunca uma já usada no histórico recente, elogio, cobrança ou comemoração só com o dado da telemetria que os sustente, tom por momento (treino, classificação, corrida, disputa com `gap_sec` abaixo de 1 segundo, risco, erro contado pelo piloto, resultado), inglês só o que está no dicionário e três exemplos em JSON que não usam expressão do dicionário; o bloco vale só para o texto de "reply" e não muda o formato JSON, as ações nem o limite de 2 frases curtas e 35 palavras (suposto)
- [x] nova ia/estilo-decide-o-dicionario: O estilo "serio" manda não usar dicionário nem piada e não recebe nenhuma expressão; o "parceiro" pede gíria leve, de preferência em português, com inglês só em momento forte, e recebe só as expressões marcadas como "parceiro"; o "resenha" pode usar o dicionário com mais frequência, brinca com a corrida e nunca com o piloto, e recebe todas
- [x] nova ia/dicionario-no-prompt: O prompt leva as expressões ligadas do dicionário que cabem no estilo, uma por linha no formato "expressão | quando usar", lidas de novo a cada pedido; sem nenhuma (lista vazia, todas desligadas ou estilo "serio") ele diz que o dicionário está vazio e proíbe frase de efeito e expressão em inglês
- [x] nova ia/dicionario-de-fabrica: `audio.engineer_slang` em `config/settings.default.yaml` traz 24 expressões, 4 delas em inglês ("Mega lap!", "Push, push!", "Send it!", "Let's go!"), cada uma com `text`, `when`, `style` ("parceiro" ou "resenha") e `enabled`; `settings.yaml` sem a chave usa a lista de fábrica, e linha inválida escrita à mão no arquivo é descartada sem derrubar as outras (suposto)
- [x] nova interface/dicionario-validado: O dicionário enviado em `audio.engineer_slang` é recusado inteiro, antes de aplicar qualquer parte do pedido, se não for lista, tiver mais de 40 expressões, item que não é objeto, expressão vazia ou com mais de 40 caracteres, "quando usar" vazio ou com mais de 80, quebra de linha ou barra vertical em qualquer dos dois, estilo fora de "parceiro" e "resenha", `enabled` que não é booleano ou expressão repetida sem contar maiúsculas; aceito, vale na pergunta seguinte, sem reiniciar, é gravado no `settings.yaml` e volta em `get_public_settings` (suposto)
- [x] nova interface/dicionario-na-tela: A seção "Voz do engenheiro" das Configurações (tela React) tem o bloco "Gírias do engenheiro": cada expressão com caixa de ligar, texto, quando usar, estilo a partir do qual vale e botão de remover; uma linha para adicionar, cujo botão só acende com expressão e "quando usar" preenchidos e apaga ao chegar em 40; tudo grava pelo salvamento automático de sempre, o "Restaurar padrão" da seção devolve a lista de fábrica e, com o estilo "Sério" escolhido, a tela avisa que as gírias não são usadas; os limites 40, 40 e 80 da tela são os mesmos do Python e um teste os compara
- [x] entrega interface-compilada: `frontend/dist` gerado com o bloco novo | comando: `npm --prefix frontend run build`

## Memória

- ia decisão dicionario-ao-lado-do-estilo: o dicionário mora em `audio.engineer_slang` e o estado em uso em `SLANG_BOOK` (`src/ai/slang.py`), como o estilo em `PHRASE_BOOK`; reaproveita validação, gravação e "Restaurar padrão", e perde-se um arquivo próprio que o usuário pudesse trocar com outros pilotos
- ia decisão exemplos-sem-giria: os três exemplos do prompt e o bloco de personalidade não citam expressão do dicionário nem nome de estilo; um exemplo com "Push, push!" ensinaria a expressão mesmo depois de o piloto desligá-la, e um teste confere isso contra a lista de fábrica
- ia decisão leitura-tolerante-e-pedido-estrito: o arquivo é lido por `normalize_slang`, que descarta a linha ruim, e o pedido da tela passa antes por `slang_problem`, que recusa tudo; as duas usam o mesmo `_parse_entry`, então o que sobra do arquivo sempre pode voltar da tela
- ia armadilha dicionario-global-vazio-sem-app: `SLANG_BOOK` começa vazio e só o `RaceEngineerApp` o preenche; prompt montado em teste sem app sai com "DICIONÁRIO DE EXPRESSÕES: vazio", e teste que cria app muda o dicionário dos seguintes se não devolver
- ia armadilha ingles-nao-ouvido-na-voz: as quatro expressões em inglês de fábrica não foram ouvidas na voz sintetizada; se alguma sair torta, o conserto é uma linha em `_PTBR_PHONETIC_TERMS` de `tts_client.py`, não no prompt
- ia armadilha barra-vertical-separa-a-linha: a linha do prompt é "expressão | quando usar", por isso barra vertical e quebra de linha são recusadas nos dois campos; aceitar qualquer uma deixaria o texto do usuário abrir linha nova no prompt
- interface decisão linha-nova-fora-do-rascunho: a linha de adicionar tem estado próprio no componente e só entra em `cfg` completa; linha incompleta dentro do rascunho sumiria no primeiro salvamento, porque `refreshDraft` adota o valor do app quando o rascunho é igual ao que foi enviado
- interface decisão lista-rolavel-por-dentro: as 24 linhas ocupavam 1146 px e empurravam o "Avançado" para fora da aba; a lista rola dentro de 21 rem, com folga de 4 px para não cortar o contorno de foco
- interface armadilha lista-e-folha-no-pedido: `onlyChanges` trata a lista como folha e manda as 40 linhas a cada mudança; apagar o texto de uma expressão existente não a remove, o app recusa com "a gíria N precisa de uma expressão" e a edição fica bloqueada no cabeçalho até ser corrigida
- interface armadilha campo-de-texto-sem-altura: `.input-field` sozinho não dá altura nem recuo a `input` de texto (só o `select` tem); sem `h-9 px-3` o campo sai com 16 px de altura
- interface rejeitado filtrar-linha-incompleta-no-pedido: mandar só as linhas completas foi descartado porque apagar o texto de uma expressão viraria remoção silenciosa ao sair do campo

## Fora

- interface antiga em PySide6 não edita o dicionário (ela grava só a diferença dos próprios campos e não o apaga)
- frases fixas dos alertas, respostas locais sem IA e debriefing não usam a personalidade nem o dicionário
- pronúncia das expressões em inglês na voz sintetizada e botão "Ouvir" por expressão
- campos intensidade, emoção, idioma, significado e exemplo do rascunho original: "quando usar" e o estilo cobrem o que o modelo precisa
- filtro de palavrão no texto que o usuário digita no dicionário; o prompt continua proibindo palavrão, ofensa e deboche

## Desenho

- O dicionário mora em `audio.engineer_slang`, ao lado de `audio.engineer_style`: reaproveita validação, gravação atômica, rascunho da tela e "Restaurar padrão" sem rota nova. A lista vai inteira no pedido (é folha no `onlyChanges`).
- Estado em uso fica em `SLANG_BOOK` (`src/ai/slang.py`), como `PHRASE_BOOK` para o estilo; `engineer_system_prompt()` lê dali a cada pedido.
- Linha nova nasce num formulário à parte, fora do rascunho: assim nunca existe linha incompleta no que é enviado, e `refreshDraft` não precisa de regra especial.
- Os exemplos do prompt não usam expressão do dicionário, para não ensinar uma que o piloto desligou.

## Fechamento

2027-01-01 16:32 · branch spec/personalidade-engenheiro-prompt-ia-dicionario-gi · base f216541484

- Contrato: 7 de 7 com prova
- Regras que já valiam e ganharam teste: alertas/giria-sem-ofensa, ia/estilo-e-nome-no-prompt, interface/config-ao-vivo, interface/entrada-com-tipo-errado, interface/opcao-descrita-pelo-efeito, interface/restaurar-padrao-por-secao, interface/salvar-so-o-que-mudou
- Suíte completa: 2577 testes em 218,2 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: ia (+personalidade-no-prompt, +estilo-decide-o-dicionario, +dicionario-no-prompt, +dicionario-de-fabrica, decisão dicionario-ao-lado-do-estilo, decisão exemplos-sem-giria, decisão leitura-tolerante-e-pedido-estrito, armadilha dicionario-global-vazio-sem-app, armadilha ingles-nao-ouvido-na-voz, armadilha barra-vertical-separa-a-linha); interface (+dicionario-validado, +dicionario-na-tela, decisão linha-nova-fora-do-rascunho, decisão lista-rolavel-por-dentro, armadilha lista-e-folha-no-pedido, armadilha campo-de-texto-sem-altura, rejeitado filtrar-linha-incompleta-no-pedido)
- Revisão: 6 achados
  - [menor] src/ai/strategist.py:275: o prompt de sistema de toda pergunta à IA passa de 11.179 para 15.828 caracteres no "parceiro" de fábrica (+42%) e para 19.700 com o dicionário cheio (40 expressões de 40 e "quando usar" de 80, +76%); o pedido inteiro vai de ~13,6 mil para ~18,2 mil caracteres. Medido num script fora do repositório. Não confirmei efeito em provedor: em plano gratuito com limite de tokens por minuto o 429 chega mais cedo, e no Ollama (chamado pelo /v1, sem num_ctx) o pedido passa da janela padrão e o começo do prompt (formato JSON e ações) é cortado
  - [menor] src/ai/strategist.py:213: os exemplos terminam em frase de efeito ("Ritmo forte, mantém assim!", "Dá pra buscar!") e vão em todo estilo; no "serio", e em qualquer estilo com o dicionário vazio, o mesmo prompt manda "Não use frase de efeito" (linha 252) e "a emoção aparece só na firmeza da frase", e o modelo tende a seguir o exemplo
  - [menor] src/ai/strategist.py:281: "- NUNCA use palavrão, ofensa nem deboche do piloto" ficou como quarto item da lista de EXEMPLOS ("mostram o formato; não copie as frases"), longe de "ESTILO DE FALA E TRATAMENTO", onde estava; tests/test_personalidade_e_girias.py:137 fixa essa ordem
  - [menor] frontend/src/components/SlangSection.tsx:67: editar uma linha que já existe não tem conferência na tela: expressão ou "quando usar" apagados, repetida ou com "|" só são recusados pelo app ao sair do campo, e enquanto a linha estiver assim nenhuma outra mudança das Configurações grava (o pedido é recusado inteiro); a mensagem diz "a gíria N", mas as linhas não mostram número. A linha de adicionar também aceita "|" (frontend/src/config/settingsDraft.ts:70) e compara repetida só com trim, enquanto o Python junta espaços ("Bora  lá" passa na tela e é recusada no app)
  - [menor] frontend/src/components/SlangSection.tsx:16: o que foi digitado na linha de adicionar e não recebeu clique em "Adicionar" some sem aviso ao trocar de aba ou de tela, com o cabeçalho sem nada pendente; e o Enter nessa linha tira o foco do campo (frontend/src/views/SettingsView.tsx:671), então cada expressão nova pede outro clique no campo
  - [menor] src/ai/slang.py:37: texto só com caractere invisível (U+200B) passa como expressão ou "quando usar" de 1 caractere: vira linha em branco na lista da tela e " | quando" no prompt. Conferido num script fora do repositório
- Decidido sem o usuário: ia/personalidade-no-prompt, ia/dicionario-de-fabrica, interface/dicionario-validado
