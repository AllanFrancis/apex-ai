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
- **salvar-limpa-esperas** — Reconfigurar um provedor ou suas chaves apaga as esperas dele e o último erro de IA; a tela de Configurações envia todos os provedores a cada salvamento, então salvar libera todos.
- **erro-fatal-visivel** — O aviso de erro de API na interface só aparece quando todas as falhas da pergunta foram fatais (chave, crédito, permissão ou modelo); limite de requisições e instabilidade não o acendem, e qualquer sucesso o apaga.
- **chaves-so-no-env** — Chave de API é gravada só no `.env`, nunca em `settings.yaml`: a primeira em `VAR`, as demais em `VAR_2`, `VAR_3` e assim por diante, renumeradas a cada gravação e sem mexer nas outras linhas do arquivo.
- **chave-nunca-sai-inteira** — A interface recebe a chave mascarada (4 primeiros e 4 últimos caracteres, ou só pontos se tiver até 8) e um id derivado de SHA-256, usado para remover ou testar; os logs citam a posição da chave, não o valor.
- **placeholder-nao-e-chave** — Valores de exemplo como `sua_chave_aqui` e `your_..._key_here` contam como ausência de chave.
- **ollama-so-loopback** — O endereço do Ollama só aceita `http` em `127.0.0.1` ou `localhost`; qualquer outro volta ao padrão `http://127.0.0.1:11434/v1`, sem erro.
- **modelo-descontinuado-migra** — Modelos antigos conhecidos do Groq e do OpenRouter são trocados pelo equivalente ativo ao carregar, configurar e testar; modelo fora da lista sugerida é aceito como está.
- **texto-solto-nao-executa** — Só um objeto JSON válido com `actions` em lista de objetos pode executar ações; texto solto, JSON quebrado ou `actions` malformado nunca executam nada.
- **acoes-da-lista-permitida** — Ação da IA só roda se estiver em `ALLOWED_ACTIONS`, e as fora dela somem em silêncio; combustível fora de 0 a 150 L, volume fora de 0 a 100 e macro de chat fora de 1 a 15 são descartados, enquanto velocidade da fala e ajustes relativos são levados ao limite; texto de chat é cortado em 80 caracteres.
- **contexto-sob-demanda** — A telemetria e a comparação de tempos vão em toda pergunta; estado dos overlays, análise de curvas e histórico de carreira só entram quando a pergunta ou o último turno citam o assunto.
- **historico-do-radio** — O histórico guarda 6 turnos (`ai.history_turns`) por 300 s, inclusive os respondidos sem IA, e o prompt leva só os 4 últimos; o último aviso automático do rádio entra se for mais novo que o último turno. Tudo é apagado ao conectar, desconectar ou trocar de sessão.
- **debriefing-sempre-sai** — O debriefing usa o mesmo rodízio e pede 4 bullets em texto; sem provedor ou com todos falhando, monta 4 bullets locais a partir dos KPIs da sessão.

## Decisões arquiteturais ativas

- **cota-separada-por-modelo** — O Groq reveza os modelos sugeridos porque o limite dele é por modelo; o OpenRouter bloqueia por inteiro porque o limite é da conta. São as marcas `rotates_models` e `shared_rate_limit` do catálogo.
- **timeout-pula-o-provedor** — Sem resposta da rede, a fila passa direto ao próximo provedor, porque insistir com outra chave só atrasa a resposta ao piloto.
- **codigo-http-decide-o-erro** — A classificação usa o código HTTP e só recorre ao texto para desempatar, porque o corpo traz números e termos sem relação com a causa.
- **conta-pronta-no-contexto** — Combustível até o fim e comparação com o recorde vão calculados no contexto, e o prompt proíbe refazer a conta; sozinha, a IA chamava de recorde um tempo mais lento.
- **ollama-restrito-contra-ssrf** — O endereço do Ollama é limitado ao próprio PC para o servidor do app não ser usado para alcançar outros endereços.

## Gotchas

- **429-do-gemini-cita-billing** — A mensagem de limite temporário do Gemini fala em "plan and billing details"; "billing" em 429 não significa falta de crédito, mas `insufficient_quota` significa.
- **cota-diaria-do-gemini** — O Gemini informa poucos segundos de espera mesmo quando a cota estourada é a diária; por isso `perday` no erro força os 900 s.
- **variavel-do-sistema-vence-env** — O `.env` é lido sem sobrescrever o ambiente: uma variável de mesmo nome no Windows vence a chave gravada pela tela quando o app reinicia.
- **get-provider-key-e-so-a-primeira** — `get_provider_key` devolve uma chave só, a primeira, porque a voz via Groq espera um texto; a lista completa vem de `get_provider_keys`.
- **catalogo-e-prompt-andam-juntos** — A lista de ações existe no prompt e em `ALLOWED_ACTIONS` (`src/actions/command_router.py`); ação nova só no prompt é descartada sem aviso.
- **conftest-isola-chaves-e-rede** — Os testes ignoram o `.env` do projeto e bloqueiam rede externa; sem isso, `RaceStrategist()` lê as chaves reais e gasta cota.
- **reasoning-recusado-com-400** — Alguns modelos recusam `reasoning` ou `response_format` com 400; o cliente tira o campo e repete até 2 vezes antes de contar como falha.

## Alternativas consideradas e rejeitadas

