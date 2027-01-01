# Feature: ia

**Keywords:** ia, engenheiro, provedor, gemini, groq, openrouter, xai, openai, ollama, chave de api, failover, cooldown, rodízio, prompt, debriefing, fallback local, offline
**Arquivos principais:** src/ai/**, tests/test_ai_multi_provider.py, tests/test_rodizio_chaves_ia.py
**Resumo:** Responde ao piloto: tenta resolver no próprio PC, consulta os provedores de IA em ordem de prioridade com troca automática de chave e modelo, e cai numa resposta local quando nenhum atende.

## Regras vigentes

- **local-antes-da-ia** — Toda fala passa primeiro pelo comando local e depois pela pergunta factual local; só o que nenhum dos dois resolve monta contexto e gasta cota de IA.
- **prioridade-padrao** — A ordem padrão é Groq, Gemini, OpenRouter, xAI, OpenAI e Ollama; id desconhecido ou repetido na lista do usuário é descartado, e provedor que faltar entra no fim.
- **provedor-utilizavel** — Um provedor só participa se estiver ligado e tiver chave, exceto o Ollama, que não usa chave e vem desligado por padrão; o Gemini exige também o pacote `google-genai`.
- **ordem-do-rodizio** — Dentro do provedor, tenta todos os modelos da primeira chave, depois os da segunda, e só então o próximo provedor; apenas o Groq troca de modelo, os outros usam só o escolhido.
- **prioridade-relida-a-cada-falha** — Depois de cada falha a fila é relida desde o primeiro provedor, então um que saiu da espera volta antes de seguir para o próximo; cada combinação de chave e modelo é tentada no máximo 2 vezes por pergunta.
- **alcance-do-bloqueio** — 429 bloqueia só a chave com aquele modelo, exceto no OpenRouter, onde bloqueia o provedor inteiro; 401, 402 e 403 bloqueiam a chave; 404 de modelo, 5xx e outros erros bloqueiam o modelo em todas as chaves; timeout ou queda de conexão sem código HTTP bloqueia o provedor.
- **tempo-de-espera** — Chave recusada, sem crédito ou sem permissão espera 300 s; modelo inexistente, 120 s; 5xx e timeout, 20 s; outros erros, 15 s. O 429 espera o que o provedor pedir, entre 1 s e 3600 s, ou 60 s se ele não disser; cota diária do Gemini espera pelo menos 900 s.
- **tudo-em-espera** — Com todas as combinações em espera, a pergunta ainda arrisca uma única tentativa na que libera primeiro, exceto as bloqueadas por erro fatal; se todas forem fatais, responde local sem usar a rede.
- **salvar-limpa-esperas** — Reconfigurar um provedor ou suas chaves apaga as esperas dele e o último erro de IA; a tela de Configurações só envia a IA quando algo do cartão de IA mudou, e aí envia todos os provedores, então esse salvamento libera todos. (SPEC-20261231-1717)
- **erro-fatal-visivel** — O aviso de erro de API na interface só aparece quando todas as falhas da pergunta foram fatais (chave, crédito, permissão ou modelo); limite de requisições e instabilidade não o acendem, e qualquer sucesso o apaga.
- **chaves-so-no-env** — Chave de API é gravada só no `.env`, nunca em `settings.yaml`: a primeira em `VAR`, as demais em `VAR_2`, `VAR_3` e assim por diante, renumeradas a cada gravação e sem mexer nas outras linhas do arquivo.
- **chave-nunca-sai-inteira** — A interface recebe a chave mascarada (4 primeiros e 4 últimos caracteres, ou só pontos se tiver até 8) e um id derivado de SHA-256, usado para remover ou testar; os logs citam a posição da chave, não o valor.
- **placeholder-nao-e-chave** — Valores de exemplo como `sua_chave_aqui` e `your_..._key_here` contam como ausência de chave.
- **ollama-so-loopback** — O endereço do Ollama só aceita `http` em `127.0.0.1` ou `localhost`; qualquer outro volta ao padrão `http://127.0.0.1:11434/v1`, sem erro.
- **modelo-descontinuado-migra** — Modelos antigos conhecidos do Groq e do OpenRouter são trocados pelo equivalente ativo ao carregar, configurar e testar; modelo fora da lista sugerida é aceito como está.
- **texto-solto-nao-executa** — Só um objeto JSON válido com `actions` em lista de objetos pode executar ações; texto solto, JSON quebrado ou `actions` malformado nunca executam nada.
- **acoes-da-lista-permitida** — Ação da IA só roda se estiver em `ALLOWED_ACTIONS`; a fora dela, a sem o valor obrigatório, combustível fora de 0 a 150 L, volume fora de 0 a 100 e macro de chat fora de 1 a 15 são recusados e o piloto fica sabendo, enquanto velocidade da fala e ajustes relativos são levados ao limite; texto de chat é cortado em 80 caracteres. (SPEC-20261231-1331)
- **contexto-sob-demanda** — A telemetria e a comparação de tempos vão em toda pergunta; estado dos overlays, análise de curvas e histórico de carreira só entram quando a pergunta ou o último turno citam o assunto.
- **historico-do-radio** — O histórico guarda 6 turnos (`ai.history_turns`) por 300 s, inclusive os respondidos sem IA, e o prompt leva só os 4 últimos; o último aviso automático do rádio entra se for mais novo que o último turno. Tudo é apagado ao conectar, desconectar ou trocar de sessão.
- **debriefing-sempre-sai** — O debriefing usa o mesmo rodízio e pede 4 bullets em texto; sem provedor ou com todos falhando, monta 4 bullets locais a partir dos KPIs da sessão.
- **fala-o-que-foi-feito** — Quando uma ação pedida pela IA é recusada, falha ou sai diferente do pedido (teto do tanque, tanque já suficiente, sem média de consumo, litros com decimal, valor levado ao limite), o piloto não ouve a confirmação da IA: ouve o que foi feito de verdade e o que não foi. Ajuste relativo de volume ou velocidade sempre fala o valor final. Com tudo feito como pedido, vale o texto da IA. (SPEC-20261231-1331)
- **resposta-cortada** — Resposta da IA em JSON cortado ou quebrado nunca é lida crua: o piloto ouve só as frases completas, com o aviso de que ela veio cortada e de que nenhum ajuste foi feito; se a parte perdida era uma ação, ouve só que nada foi alterado. (SPEC-20261231-1331)
- **erro-na-acao-nao-troca-provedor** — Erro ao executar a ação não conta como falha do provedor, não repete a ação em outro e não vira resposta local; o que já tinha sido feito entra na resposta e pode ser desfeito. (SPEC-20261231-1331)
- **tempo-limite-gemini** — Toda chamada ao Gemini para responder, fazer o debriefing ou testar a chave tem limite de tempo, também quando ele é a única opção com uma só chave: 10,5 s sem dados na pergunta ao vivo, 30 s no debriefing e 15 s no teste. (SPEC-20261231-1331)
- **local-por-palavra-inteira** — Na resposta sem IA, "temp", "sof" e "bar" só valem como palavra inteira; pergunta sobre tempo de volta responde a última e a melhor volta, e "tempo" só é clima quando a frase fala do clima. (SPEC-20261231-1331)
- **chave-com-espaco-e-recusada** — Chave de API com espaço, quebra de linha ou caractere de controle no meio é recusada ao salvar, com mensagem, e nunca chega ao provedor, ao log nem ao `.env`. (SPEC-20261231-1522)
- **env-gravado-inteiro** — O `.env` é escrito em arquivo temporário e trocado de uma vez; se a gravação dele falha, o erro é avisado e o restante das configurações ainda é salvo. (SPEC-20261231-1522)
- **ollama-endereco-preservado** — Atualizar o Ollama sem mandar `base_url` mantém o endereço configurado. (SPEC-20261231-1522)
- **resposta-de-sessao-anterior** — Pergunta que começou antes da troca de sessão não grava turno no histórico nem lote no desfazer da sessão nova. (SPEC-20261231-1522)
- **estilo-e-nome-no-prompt** — O prompt de sistema enviado a todo provedor leva o estilo escolhido e o primeiro nome do piloto (ou a ordem de dizer "piloto", sem inventar nome), pede o nome só em parte das respostas e proíbe palavrão, ofensa e deboche; o limite de 2 frases curtas e 35 palavras e o formato JSON continuam os mesmos nos três estilos (SPEC-20261231-1741)
- **sem-ia-fala-como-gente** — Sem IA, o tempo de volta é falado por extenso ("1 minuto e 30 ponto 5") e "ainda não registrada" quando não há volta, o desgaste sai como "perto de 65 por cento", e nenhuma resposta leva parêntese, til, símbolo de por cento ou "SDK" (SPEC-20261231-1810)
- **sem-ia-avisa-e-segue** — Quando nenhum provedor atende e não há resposta local para a pergunta, o piloto ouve que está sem IA e que box e combustível seguem funcionando ("Tô sem IA agora, mas box e combustível seguem comigo."), sem mandar abrir Configurações, tenha ou não chave cadastrada. Quando os provedores falham e há resposta local, o mesmo aviso sai antes dela, no máximo uma vez a cada 5 minutos (SPEC-20261231-1846)
- **erro-no-pedido-diz-o-que-ficou** — Se a execução de um pedido da IA quebra no meio, a fala diz numa frase só o que ficou feito antes do erro ("Deu erro no meio do pedido e parei: ficou só 40 litros.") ou que nada foi feito, e com as recusas continua em no máximo 2 frases. (SPEC-20261231-1846)
- **overlays-do-prompt-da-lista** — As listas de overlays do prompt da IA (o que ela pode ligar e o alvo de `set_overlay`) e do `overlays_status` do contexto são montadas de `VALID_OVERLAY_IDS`, com os 11 ids, inclusive `gap_rivals` (Frente & Trás) (SPEC-20261231-2328)

## Decisões arquiteturais ativas

- **cota-separada-por-modelo** — O Groq reveza os modelos sugeridos porque o limite dele é por modelo; o OpenRouter bloqueia por inteiro porque o limite é da conta. São as marcas `rotates_models` e `shared_rate_limit` do catálogo.
- **timeout-pula-o-provedor** — Sem resposta da rede, a fila passa direto ao próximo provedor, porque insistir com outra chave só atrasa a resposta ao piloto.
- **codigo-http-decide-o-erro** — A classificação usa o código HTTP e só recorre ao texto para desempatar, porque o corpo traz números e termos sem relação com a causa.
- **conta-pronta-no-contexto** — Combustível até o fim e comparação com o recorde vão calculados no contexto, e o prompt proíbe refazer a conta; sozinha, a IA chamava de recorde um tempo mais lento.
- **ollama-restrito-contra-ssrf** — O endereço do Ollama é limitado ao próprio PC para o servidor do app não ser usado para alcançar outros endereços.
- **acao-fora-do-rodizio** — A ação roda depois do laço de provedores, não dentro dele; assim um erro nela não bloqueia chave nem repete a ação, e em troca a pergunta não é refeita em outro provedor. (SPEC-20261231-1331)
- **fala-factual-no-lugar-da-ia** — Se algo saiu diferente do pedido, a fala da IA inteira é trocada pelos fatos, mesmo que trouxesse informação útil junto; misturar as duas deixaria confirmação e recusa na mesma resposta. (SPEC-20261231-1331)
- **chave-ruim-recusa-o-pedido** — uma chave com espaço ou quebra de linha recusa o salvamento inteiro, inclusive as outras chaves válidas do mesmo pedido; e se o `.env` não grava, a chave também não vale em memória. (SPEC-20261231-1522)
- **prompt-montado-a-cada-pedido** — `engineer_system_prompt()` acrescenta estilo e nome ao fim de `ENGINEER_SYSTEM_PROMPT`, que fica intacto (os testes antigos o leem); os dois caminhos, OpenAI-compatível e Gemini, chamam a função a cada pedido. Respostas locais do roteador e o debriefing não levam estilo nem nome. (SPEC-20261231-1741)
- **aviso-sem-ia-separado-da-resposta** — quando os provedores falham e há resposta local, o aviso de "sem IA" é uma fala à parte, antes da resposta, no máximo a cada 5 minutos; quando não há resposta local, o aviso é a própria resposta e não sai duas vezes. Com os provedores em espera e nenhum tentado, não há aviso novo. (SPEC-20261231-1846)
- **overlays-do-prompt-por-replace** — ENGINEER_SYSTEM_PROMPT leva os marcadores <<OVERLAY_IDS_QUOTED>> e <<OVERLAY_IDS_PIPED>>, trocados logo depois da constante pela lista do roteador; o texto que explica cada id continua escrito à mão (SPEC-20261231-2328)

## Gotchas

- **429-do-gemini-cita-billing** — A mensagem de limite temporário do Gemini fala em "plan and billing details"; "billing" em 429 não significa falta de crédito, mas `insufficient_quota` significa.
- **cota-diaria-do-gemini** — O Gemini informa poucos segundos de espera mesmo quando a cota estourada é a diária; por isso `perday` no erro força os 900 s.
- **variavel-do-sistema-vence-env** — O `.env` é lido sem sobrescrever o ambiente: uma variável de mesmo nome no Windows vence a chave gravada pela tela quando o app reinicia.
- **get-provider-key-e-so-a-primeira** — `get_provider_key` devolve uma chave só, a primeira, porque a voz via Groq espera um texto; a lista completa vem de `get_provider_keys`.
- **catalogo-e-prompt-andam-juntos** — A lista de ações existe no prompt e em `ALLOWED_ACTIONS` (`src/actions/command_router.py`); ação nova só no prompt é descartada sem aviso.
- **conftest-isola-chaves-e-rede** — Os testes ignoram o `.env` do projeto e bloqueiam rede externa; sem isso, `RaceStrategist()` lê as chaves reais e gasta cota.
- **reasoning-recusado-com-400** — Alguns modelos recusam `reasoning` ou `response_format` com 400; o cliente tira o campo e repete até 2 vezes antes de contar como falha.
- **confirmacao-sem-acao** — Se a IA disser que marcou algo e mandar `actions` vazia, o piloto ainda ouve a confirmação; só pelo texto não dá para distinguir de uma resposta informativa. (SPEC-20261231-1331)
- **tempo-e-clima-ou-volta** — "tempo" é volta, clima ou duração; a ordem no `_local_fallback` é temperatura, meu tempo, clima e só então volta, e mudar a ordem quebra frases de um dos lados. (SPEC-20261231-1331)
- **acao-de-sessao-antiga-ainda-executa** — pergunta que atravessa a troca de sessão não grava turno nem lote de desfazer, mas as ações dela ainda são executadas. (SPEC-20261231-1522)
- **posicao-p-e-gatilho** — `_local_fallback_with_history` reconhece a resposta genérica por começar com "Posição P" ou "Não consegui conectar"; mudar o começo dessas frases desliga o uso do histórico sem erro (SPEC-20261231-1810)
- **sem-ia-reconhecido-pelo-texto** — `_local_fallback_with_history` e `ask` sabem que a resposta é o aviso de "sem IA" comparando com as versões do catálogo (`spoken.is_ai_offline`); versão nova fora de `PHRASES["ai_offline"]` deixa de ser reconhecida. (SPEC-20261231-1846)

## Alternativas consideradas e rejeitadas

- **outro-provedor-quando-corta** — Tentar outro provedor quando a resposta vem cortada foi descartado, porque o limite de tokens é parecido em todos e a espera dobraria. (SPEC-20261231-1331)
