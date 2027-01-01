**Programa:** suporte-ao-lmu
**Ordem:** 6
**Depende de:** lmu-5-alertas-lmu

O que é: a IA, as respostas sem IA e a transcrição passam a falar do jogo ativo: prompt, contexto e vocabulário do LMU, sem iRating, chat nem reparo rápido, e com conselho de box em litros e em energia virtual, já que no LMU o engenheiro não comanda o box.

Pedido do usuário (01/01/2027): "todas as partes dele (telemetria, box, alertas, IA, voz, overlays e interface) consultam essa mesma informação para se comportar de acordo." Sobre as perguntas do plano: "aceito as recomendações e decida por mim."

Áreas: ia, voz, box. Porte provável: M.

Contexto do programa: docs/programs/suporte-ao-lmu.md.

Hoje (visto no código em 01/01/2027):
- provedores, chaves, histórico, estilo e gírias são neutros (src/ai/providers.py, slang.py, env_config.py sem menção ao iRacing).
- o prompt sai de um ponto só, engineer_system_prompt() (src/ai/strategist.py:273, chamado em :1186 e :1351), mas ENGINEER_SYSTEM_PROMPT é constante montada no import. Trechos presos ao iRacing: "no simulador iRacing" (:126), desgaste só no box (:135), SOF (:142), reparo rápido e incidentes (:148-149), macros de chat (:151, :158), composto só "dry|wet" (:152), lista de ações com set_fuel 0..150, tearoff_windshield, fast_repair, send_chat_* (:162-174).
- o debriefing tem dois textos à parte que dizem "engenheiro de corrida sênior do iRacing" (:1706, :1761) e citam incidentes e Safety Rating (:1712, :1810-1817).
- o contexto sai de um ponto só, RaceState.to_ai_snapshot() (src/telemetry/state.py:286-563), com iRating, licença, SOF, incidentes, fast_repairs, plano de box e "nota_sdk" (strategist.py:992). Não tem energia virtual, piloto ao volante, FCY nem o jogo.
- o prompt manda dizer "ainda não está disponível" para dado nulo (strategist.py:132): enviar irating nulo faria a IA falar de iRating no LMU.
- ALLOWED_ACTIONS é um conjunto fixo de 23 nomes (src/actions/command_router.py:71-95), repetido à mão no prompt; a validação é _validate_raw_action (:1492-1594), com recusa falada por _REFUSED_ACTION_REPLIES. Nove ações são do próprio app e valem em qualquer jogo.
- respostas sem IA em três arquivos: try_handle_local e try_handle_factual_query (command_router.py:2169), _local_fallback (strategist.py:1514) e src/actions/spoken.py. Só do iRacing: SOF, iRating, ganho de iRating (strategist.py:1536-1549; command_router.py:2044, 2270-2311), incidentes e reparo rápido (strategist.py:1589-1597; spoken.py:178-205).
- vocabulário de transcrição numa constante fixa, RACING_STT_PROMPT (src/audio/local_stt.py:35-45), com "iRacing", "iRating", "Safety Rating", "SOF", "fast repair", "chat"; os clientes de transcrição são criados sem passar initial_prompt (src/audio/voice_listener.py:139-140, 418). _fix_stt_typos corrige "no e racing" para "no iracing" (command_router.py:159-200).
- pronúncia para a voz local em _PTBR_PHONETIC_TERMS (src/audio/tts_client.py:612-627).

Regras propostas:
- o prompt do sistema e os dois textos do debriefing são montados por jogo: dizem o simulador certo e trazem só o conhecimento daquele jogo.
- o contexto leva o jogo e omite (não envia nulo) as chaves que o jogo não tem: no LMU saem iRating, licença, SOF, incidentes, fast repair, plano de box e a nota sobre desgaste; entram energia virtual, piloto ao volante, estado de FCY, limites de pista e punições, composto e desgaste por roda.
- a lista de ações no prompt e a validação usam só as ações que o jogo ativo suporta; pedido de ação inexistente no jogo é recusado com fala.
- no LMU as respostas de box são conselho: quanto abastecer em litros e em energia virtual para o fim da corrida ou do stint, e que pneu usar. O engenheiro diz o número e deixa claro que quem marca no menu é o piloto.
- respostas sem IA respeitam a capacidade: no LMU, perguntas de iRating, SOF, incidentes e reparo rápido respondem que isso não existe neste jogo; perguntas de energia virtual, punição e piloto ao volante são respondidas do estado.
- o vocabulário de transcrição tem base comum mais um trecho por jogo; a troca de jogo recria a transcrição com o vocabulário certo.
- pronúncias novas para a voz local: hypercar, stint, full course yellow, LMP2, LMGT3.

Regras existentes que esta fase toca: ia/acoes-da-lista-permitida, ia/contexto-sob-demanda, ia/debriefing-sempre-sai, ia/fala-o-que-foi-feito, ia/local-por-palavra-inteira, ia/personalidade-no-prompt, ia/sem-ia-avisa-e-segue; box/ia-lista-fechada, box/combustivel-ate-o-fim, box/ate-o-fim-que-nao-cabe; voz/simbolos-lidos-por-extenso, voz/chamada-sozinha-responde.

Como se prova:
- o contexto montado com o jogo LMU não contém nenhuma chave do iRacing, e o do iRacing é igual ao de hoje.
- o prompt do LMU não cita iRacing, chat, reparo rápido nem SOF, e lista só as ações válidas.
- perguntas de exemplo no simulado do LMU: "quanto coloco para o fim", "como está a energia", "qual meu iRating" (recusa clara), "tem punição".
- a transcrição recebe o vocabulário do jogo ativo (teste do initial_prompt).

Cuidados:
- catálogo de ações e prompt andam juntos (armadilha catalogo-e-prompt-andam-juntos).
- tests/test_race_audit_and_fernando_fixes.py e tests/test_voz_helena.py citam RACING_STT_PROMPT.
- a frase "box e combustível seguem comigo" (ia/sem-ia-avisa-e-segue) não vale no LMU.
- nada de comando de box no LMU nesta fase.
