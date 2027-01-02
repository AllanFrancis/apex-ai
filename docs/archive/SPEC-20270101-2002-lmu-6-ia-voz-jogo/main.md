# SPEC-20270101-2002-lmu-6-ia-voz-jogo: Lmu 6 ia voz jogo

**Porte:** M | **Áreas:** ia, voz, box | **Branch:** spec/lmu-6-ia-voz-jogo | **Base:** main
**Programa:** suporte-ao-lmu
**Ordem:** 6
**Depende de:** lmu-5-alertas-lmu

## Pedido

> O que é: a IA, as respostas sem IA e a transcrição passam a falar do jogo ativo: prompt, contexto e vocabulário do LMU, sem iRating, chat nem reparo rápido, e com conselho de box em litros e em energia virtual, já que no LMU o engenheiro não comanda o box.
>
> Pedido do usuário (01/01/2027): "todas as partes dele (telemetria, box, alertas, IA, voz, overlays e interface) consultam essa mesma informação para se comportar de acordo." Sobre as perguntas do plano: "aceito as recomendações e decida por mim."
>
> Áreas: ia, voz, box. Porte provável: M.
>
> Contexto do programa: docs/programs/suporte-ao-lmu.md.
>
> Hoje (visto no código em 01/01/2027):
> - provedores, chaves, histórico, estilo e gírias são neutros (src/ai/providers.py, slang.py, env_config.py sem menção ao iRacing).
> - o prompt sai de um ponto só, engineer_system_prompt() (src/ai/strategist.py:273, chamado em :1186 e :1351), mas ENGINEER_SYSTEM_PROMPT é constante montada no import. Trechos presos ao iRacing: "no simulador iRacing" (:126), desgaste só no box (:135), SOF (:142), reparo rápido e incidentes (:148-149), macros de chat (:151, :158), composto só "dry|wet" (:152), lista de ações com set_fuel 0..150, tearoff_windshield, fast_repair, send_chat_* (:162-174).
> - o debriefing tem dois textos à parte que dizem "engenheiro de corrida sênior do iRacing" (:1706, :1761) e citam incidentes e Safety Rating (:1712, :1810-1817).
> - o contexto sai de um ponto só, RaceState.to_ai_snapshot() (src/telemetry/state.py:286-563), com iRating, licença, SOF, incidentes, fast_repairs, plano de box e "nota_sdk" (strategist.py:992). Não tem energia virtual, piloto ao volante, FCY nem o jogo.
> - o prompt manda dizer "ainda não está disponível" para dado nulo (strategist.py:132): enviar irating nulo faria a IA falar de iRating no LMU.
> - ALLOWED_ACTIONS é um conjunto fixo de 23 nomes (src/actions/command_router.py:71-95), repetido à mão no prompt; a validação é _validate_raw_action (:1492-1594), com recusa falada por _REFUSED_ACTION_REPLIES. Nove ações são do próprio app e valem em qualquer jogo.
> - respostas sem IA em três arquivos: try_handle_local e try_handle_factual_query (command_router.py:2169), _local_fallback (strategist.py:1514) e src/actions/spoken.py. Só do iRacing: SOF, iRating, ganho de iRating (strategist.py:1536-1549; command_router.py:2044, 2270-2311), incidentes e reparo rápido (strategist.py:1589-1597; spoken.py:178-205).
> - vocabulário de transcrição numa constante fixa, RACING_STT_PROMPT (src/audio/local_stt.py:35-45), com "iRacing", "iRating", "Safety Rating", "SOF", "fast repair", "chat"; os clientes de transcrição são criados sem passar initial_prompt (src/audio/voice_listener.py:139-140, 418). _fix_stt_typos corrige "no e racing" para "no iracing" (command_router.py:159-200).
> - pronúncia para a voz local em _PTBR_PHONETIC_TERMS (src/audio/tts_client.py:612-627).
>
> Regras propostas:
> - o prompt do sistema e os dois textos do debriefing são montados por jogo: dizem o simulador certo e trazem só o conhecimento daquele jogo.
> - o contexto leva o jogo e omite (não envia nulo) as chaves que o jogo não tem: no LMU saem iRating, licença, SOF, incidentes, fast repair, plano de box e a nota sobre desgaste; entram energia virtual, piloto ao volante, estado de FCY, limites de pista e punições, composto e desgaste por roda.
> - a lista de ações no prompt e a validação usam só as ações que o jogo ativo suporta; pedido de ação inexistente no jogo é recusado com fala.
> - no LMU as respostas de box são conselho: quanto abastecer em litros e em energia virtual para o fim da corrida ou do stint, e que pneu usar. O engenheiro diz o número e deixa claro que quem marca no menu é o piloto.
> - respostas sem IA respeitam a capacidade: no LMU, perguntas de iRating, SOF, incidentes e reparo rápido respondem que isso não existe neste jogo; perguntas de energia virtual, punição e piloto ao volante são respondidas do estado.
> - o vocabulário de transcrição tem base comum mais um trecho por jogo; a troca de jogo recria a transcrição com o vocabulário certo.
> - pronúncias novas para a voz local: hypercar, stint, full course yellow, LMP2, LMGT3.
>
> Regras existentes que esta fase toca: ia/acoes-da-lista-permitida, ia/contexto-sob-demanda, ia/debriefing-sempre-sai, ia/fala-o-que-foi-feito, ia/local-por-palavra-inteira, ia/personalidade-no-prompt, ia/sem-ia-avisa-e-segue; box/ia-lista-fechada, box/combustivel-ate-o-fim, box/ate-o-fim-que-nao-cabe; voz/simbolos-lidos-por-extenso, voz/chamada-sozinha-responde.
>
> Como se prova:
> - o contexto montado com o jogo LMU não contém nenhuma chave do iRacing, e o do iRacing é igual ao de hoje.
> - o prompt do LMU não cita iRacing, chat, reparo rápido nem SOF, e lista só as ações válidas.
> - perguntas de exemplo no simulado do LMU: "quanto coloco para o fim", "como está a energia", "qual meu iRating" (recusa clara), "tem punição".
> - a transcrição recebe o vocabulário do jogo ativo (teste do initial_prompt).
>
> Cuidados:
> - catálogo de ações e prompt andam juntos (armadilha catalogo-e-prompt-andam-juntos).
> - tests/test_race_audit_and_fernando_fixes.py e tests/test_voz_helena.py citam RACING_STT_PROMPT.
> - a frase "box e combustível seguem comigo" (ia/sem-ia-avisa-e-segue) não vale no LMU.
> - nada de comando de box no LMU nesta fase.

## Contrato

- [x] nova ia/prompt-por-jogo: O prompt de sistema e os dois textos do debriefing dizem o simulador do jogo ativo e trazem só o conhecimento dele. O do iRacing é o de sempre, letra por letra. O do LMU não cita iRacing, iRating, SOF, chat, reparo rápido nem incidentes; lista só as ações do app e manda aconselhar o box com os números de `box_advice`, dizendo que quem marca é o piloto
- [x] nova ia/contexto-por-jogo: O contexto da IA omite, sem enviar nulo, as chaves que o jogo não tem; no LMU saem iRating, licença, SOF, país, sessão oficial, incidentes, reparo rápido, limite do box, plano de box, pressão fria, tempo de reparo e a nota da SDK, e entram o nome do jogo, energia virtual, piloto ao volante, etapa da amarela geral, limites de pista e punições, dano, composto, desgaste e temperatura por roda e o conselho de box. O do iRacing é igual ao de antes, sem o nome do jogo (suposto)
- [x] nova ia/pergunta-por-jogo: Sem IA, pergunta sobre iRating, licença, SOF, incidentes e reparo rápido no LMU responde que isso não existe ou não é informado nele; energia virtual, punição e limites de pista, piloto ao volante, dano e pneu medido são respondidos do estado. No iRacing as respostas não mudam
- [x] muda ia/acoes-da-lista-permitida: Ação da IA só roda se estiver em `ALLOWED_ACTIONS` e existir no jogo ativo; a fora dela, a sem o valor obrigatório, combustível fora de 0 a 150 L, volume fora de 0 a 100 e macro de chat fora de 1 a 15 são recusados e o piloto fica sabendo, enquanto velocidade da fala e ajustes relativos são levados ao limite; texto de chat é cortado em 80 caracteres. No LMU, ação de box e de chat é recusada com a fala do próprio jogo, e a lista do prompt sai da mesma tabela
- [x] muda ia/debriefing-sempre-sai: O debriefing usa o mesmo rodízio e pede 4 bullets em texto; o pedido leva a linha do estilo escolhido e o dicionário cabível no estilo, com no máximo uma expressão no debriefing inteiro, sem o nome do piloto e com a proibição de palavrão, ofensa e deboche; sem provedor ou com todos falhando, monta 4 bullets locais a partir dos KPIs da sessão, iguais em todo estilo. O jogo é o gravado na sessão: a do LMU não leva incidentes nem Safety Rating, e o quarto bullet fala das voltas limpas e da pressão online
- [x] muda ia/sem-ia-avisa-e-segue: Quando nenhum provedor atende e não há resposta local para a pergunta, o piloto ouve que está sem IA e que box e combustível seguem funcionando ("Tô sem IA agora, mas box e combustível seguem comigo."), sem mandar abrir Configurações, tenha ou não chave cadastrada. No LMU, onde o engenheiro não comanda o box, o aviso diz que combustível, pneus e posição seguem com ele. Quando os provedores falham e há resposta local, o mesmo aviso sai antes dela, no máximo uma vez a cada 5 minutos
- [x] nova box/conselho-de-box-no-lmu: No LMU, pergunta de quanto abastecer, de qual pneu usar, do que fazer no box ou se dá até o fim recebe um conselho: litros e, no carro que a usa, energia virtual até o fim da corrida com 0,8 volta de margem. Se não cabe, enche para o stint mais longo que o tanque ou a energia permitem e diz que não chega ao fim. Diz o pneu (chuva ou pista seca quando o montado não serve, novo com desgaste moderado ou alto, suposto) e que quem marca no menu é o piloto
- [x] muda box/ia-lista-fechada: Ação vinda da IA só roda se estiver em `ALLOWED_ACTIONS`, existir no jogo ativo e tiver parâmetros válidos; a inválida é recusada sem derrubar as outras, e a resposta falada diz que ela não foi feita
- [x] nova voz/vocabulario-por-jogo: A transcrição pelo Groq e pelo Whisper local recebe um vocabulário de base comum mais o do jogo ativo; a troca de jogo passa o novo sem recarregar o modelo, e trocar de modelo mantém o do jogo. O do iRacing é o de antes
- [x] muda voz/simbolos-lidos-por-extenso: Antes de a Piper falar, `normalize_ptbr_for_tts` troca "P5" por "pê 5", "4/17" por "4 de 17", "~" por "cerca de", "%" por "por cento", "1,3x" por "1,3 vezes" e LF, RF, LR e RR pela roda por extenso, e escreve como se fala hypercar, stint, full course yellow, LMP2 e LMGT3

## Memória

- ia decisão prompt-por-troca-de-linha: o prompt do LMU sai do prompt do iRacing, trocando e retirando linhas pelo começo delas em `src/ai/game_prompts.py`; linha da base que muda de começo falha na importação, e em troca não há dois prompts para manter
- ia decisão conselho-pronto-no-contexto: no LMU a IA recebe a conta feita em `box_advice`, e os números de abastecer saem de `fuel`, para não haver duas contas; enquanto falta o consumo, a chave não vai
- ia armadilha acao-nova-precisa-de-capacidade: ação nova em `ALLOWED_ACTIONS` que dependa do jogo precisa entrar em `_ACTION_NEEDS`, senão a validação a aceita no LMU
- ia armadilha gemini-recebe-o-jogo-por-thread: o jogo chega ao Gemini por `_gemini_call.game`, e não por parâmetro, porque os testes trocam a função por outra de dois argumentos
- ia rejeitado chave-nula-no-contexto: mandar nulo o que o jogo não tem; a IA lê nulo como "ainda não disponível" e promete o dado para depois
- box armadilha da-sem-acento: a pergunta chega sem acento, e a preposição "da" fica igual ao verbo "dá"; padrão novo do conselho precisa exigir o que vem depois do verbo
- voz decisão vocabulario-sem-recarregar: a troca de jogo troca só o texto do vocabulário na escuta; recriar o modelo custaria segundos no meio da pista
- projeto decisão fluxo-jogo-na-ia: jogo do `RaceState` → prompt, contexto e ações aceitas → resposta; sem IA, `game_answers` responde antes do caminho comum; a transcrição recebe o jogo por `set_game`, em `_switch_game`

## Fora

- nenhum comando de box ou de chat no LMU: o engenheiro só aconselha, como a demanda pede
- se os litros e a energia aconselhados batem com o menu de box do jogo: conferência com o jogo aberto, pendente do usuário

## Fechamento

2027-01-01 20:17 · branch spec/lmu-6-ia-voz-jogo · base e385130681

- Contrato: 10 de 10 com prova
- Regras que já valiam e ganharam teste: box/ate-o-fim-que-nao-cabe, box/combustivel-ate-o-fim, box/lmu-recusa-com-fala, box/resposta-em-duas-frases, ia/contexto-sob-demanda, ia/fala-o-que-foi-feito, ia/local-antes-da-ia, ia/local-por-palavra-inteira, ia/personalidade-no-prompt, ia/sem-ia-fala-como-gente
- Suíte completa: 2999 testes em 172,5 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: ia (+prompt-por-jogo, +contexto-por-jogo, +pergunta-por-jogo, ~acoes-da-lista-permitida, ~debriefing-sempre-sai, ~sem-ia-avisa-e-segue, decisão prompt-por-troca-de-linha, decisão conselho-pronto-no-contexto, armadilha acao-nova-precisa-de-capacidade, armadilha gemini-recebe-o-jogo-por-thread, rejeitado chave-nula-no-contexto); box (+conselho-de-box-no-lmu, ~ia-lista-fechada, armadilha da-sem-acento); voz (+vocabulario-por-jogo, ~simbolos-lidos-por-extenso, decisão vocabulario-sem-recarregar); projeto (decisão fluxo-jogo-na-ia)
- Revisão: 9 achados
  - [bloqueia] src/actions/game_answers.py:63: com a energia conhecida mas sem média (`energy.avg_per_lap_pct` None) e a média de combustível já vinda do histórico, `box_advice` ignora a energia em silêncio. Acontece em toda sessão do LMU com histórico do carro, até fechar a primeira volta válida. Medido: 60 L, energia em 40 por cento sem média, 10 voltas: "Dá até o fim sem abastecer, com cerca de 2 voltas de margem"; com 20 L: "Marque 34 litros... chega ao fim", sem citar energia. O mesmo `box_advice` vai à IA com `can_finish_without_pit` true. O contrato pede a energia virtual no carro que a usa → corrigido, com energia lida e sem média o conselho (e o `box_advice` da IA) espera o consumo em vez de contar só os litros
  - [importa] src/actions/game_answers.py:37: `_ADVICE_RE` aceita "quanto... preciso" sem exigir assunto de box e responde antes da IA. Medido no LMU: "quanto tempo eu preciso tirar do líder" e "quantas posições preciso ganhar para o pódio" recebem "Marque você no menu do box 34 litros..." → corrigido, "quanto preciso" só é pergunta de box se citar combustível, energia, litros, tanque ou abastecer
  - [importa] src/actions/game_answers.py:39: sem acento, a preposição "da" casa com o verbo "dá", e o trecho até "o fim" aceita qualquer assunto. Medido no LMU: "quantas voltas da corrida faltam até o fim", "dá pra passar o carro da frente até o fim" e "o pneu dá até o fim" recebem "Sem parar não chega. Marque você no menu do box 34 litros...", e não chegam à IA → corrigido, o verbo "dá" só vale antes de "até", "pra" ou "sem", e tempo, posição, outro carro e pneu saem do conselho
  - [importa] src/actions/game_answers.py:39: o padrão só aceita "o fim" e "o final", não "ao fim" nem "ao final". Sem IA no LMU, "dá pra chegar ao fim" recebe "Estou sem IA no momento" e "consigo chegar ao final da corrida" recebe o resumo de posição; o contrato pede o conselho para "se dá até o fim" → corrigido, "ao fim", "ao final" e "dá pra terminar" recebem o conselho
  - [importa] src/ai/strategist.py:1620: sem IA no LMU, "quantos off-tracks eu tenho", "qual é o limite" e "estou no limite" não casam em `game_answers` e caem em `spoken.incidents_reply`: "Você está com 0 incidentes, sem reparos pendentes. Nenhum reparo rápido disponível.". O contrato pede dizer que isso não existe no jogo → corrigido, off-track e limite respondem como o LMU, e a resposta de incidentes só existe no jogo que os conta
  - [importa] src/ai/strategist.py:1571: sem IA no LMU, "qual meu rating" não casa em `_RATING_RE` e recebe "Dados de iRating ainda não disponíveis nesta sessão.", como se fosse chegar; "qual o soft estimado" (o SOF transcrito errado) recebe o mesmo já pelo roteador, com ou sem IA. O contrato pede dizer que não existe no jogo → corrigido, "rating" e "soft estimado" dizem que não existe, e a resposta de iRating só existe no jogo que o tem
  - [menor] src/actions/game_answers.py:34: no LMU, "qual a pressão dos pneus" recebe composto e desgaste, sem dizer que a pressão não é informada → corrigido, a pressão é dita como não recebida, seguida do desgaste
  - [menor] src/actions/game_answers.py:257: punição e pneu de outro carro são respondidos com os do piloto: "o rival tem punição" recebe "Nenhuma punição a cumprir", e, sem IA, "qual pneu o líder está usando" recebe o pneu do piloto → corrigido, pergunta sobre outro carro vai para a IA e, sem IA, o engenheiro diz que só responde do carro do piloto
  - [menor] src/actions/command_router.py:2236: `advice_answer` vem antes do filtro de pergunta composta: "qual pneu colocar e qual minha posição" perde a segunda metade no LMU, e no iRacing vai para a IA → corrigido, o conselho respeita o filtro de pergunta composta
- Decidido sem o usuário: ia/contexto-por-jogo
