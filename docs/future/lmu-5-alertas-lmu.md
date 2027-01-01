**Programa:** suporte-ao-lmu
**Ordem:** 5
**Depende de:** lmu-3-ler-lmu

O que é: os alertas falados passam a saber o jogo: os que só existem no iRacing não tocam no LMU, as bandeiras e o combustível usam os dados do LMU, e entram os alertas de endurance (energia virtual, Full Course Yellow, limites de pista e punição).

Pedido do usuário (01/01/2027): "Atenção especial ao que é próprio do endurance: energia virtual dos hipercarros, multiclasse, troca de piloto, compostos de pneu, Full Course Yellow e slow zones." Sobre as perguntas do plano: "aceito as recomendações e decida por mim."

Áreas: alertas, voz. Porte provável: M.

Contexto do programa: docs/programs/suporte-ao-lmu.md.

Hoje (visto no código em 01/01/2027):
- o motor (src/rules/engine.py) não importa a SDK; lê só o RaceState. O acoplamento é de significado: session_state == 6 (engine.py:202), TrackSurface.ON_TRACK (:209), session_type == "race" (:211), nomes de bandeira do irsdk (:36, :285-305), incidentes e limite (:222-230), níveis de TrackWetness (:232-250), car_idx como identidade (:193-197, :255-283).
- o motor não tem noção de "alerta só do jogo X": só existem enabled_rules e state.connected; AlertInfo não tem campo de jogo; a regra só se cala por dado ausente.
- catálogo com 18 alertas (src/rules/alert_catalog.py:56-136); liga e desliga em alerts.rules.<id> (config/settings.default.yaml:21-39), mesclado sobre DEFAULT_ENABLED_RULES (main.py:461-464; engine.py:14-33); id desconhecido vale ligado (engine.py:119).
- limiares fixos no código: margem de 3 incidentes (engine.py:58), ABS 20 avaliações e 35% (:59-60), limitador mais 2 km/h (:316), 25 km/h (:210), rejoin 65 km/h e 0,7 s (:344-345), desgaste estimado por temperatura da pista (:410-433).
- o desgaste é estimado porque o iRacing só atualiza o pneu no box (engine.py:74, :396-454); composto só "D" ou "W".
- regra nova mexe em FIXED_ALERTS, PHRASES (3 estilos, 3 a 4 versões), ALERT_CATALOG, DEFAULT_ENABLED_RULES, settings.default.yaml, src/ui/radio_feed.py:46 e as listas do frontend.
- frases e textos do iRacing: "O iRacing também avisa." (alert_catalog.py:72,76); incidentes e "Evite off-tracks" (src/audio/alerts.py:53-66, 238-250, 561-570).
- o nome do piloto vem do carro do jogador em standings ou relative (audio/alerts.py:709-715); com troca de piloto pode ser o do companheiro.

Regras propostas:
- cada alerta do catálogo declara em que jogos existe; o catálogo público e a emissão filtram pelo jogo ativo. incident_warning e incident_near_limit são só do iRacing.
- combustível baixo e crítico valem nos dois jogos; no LMU, em carro com energia virtual, o alerta fala do que acaba primeiro.
- energia virtual baixa e crítica, em voltas, só no LMU e só em carro que a usa; limiares próprios no grupo do LMU.
- bandeiras no LMU: amarela por setor (mSectorFlag), azul (mFlag), Full Course Yellow e safety car (mGamePhase 6 com mYellowFlagState: box fechado, box aberto, última volta, retomada), bandeirada (mGamePhase 8). Branca e preta não existem no LMU.
- limites de pista e punição substituem os incidentes no LMU: aviso quando os pontos de limite se aproximam da punição (mTrackLimitsSteps e mTrackLimitsStepsPerPenalty) e quando surge punição pendente (mNumPenalties).
- limitador de box no LMU: avisa limitador desligado na pit lane, sem comparar com limite de velocidade, que o jogo não informa.
- desgaste de pneu no LMU usa a leitura real; a estimativa continua só no iRacing.
- rival no box e o nome do piloto usam o piloto ao volante.
- chuva e pista molhada usam as faixas de umidade definidas na fase 3.
- toda frase nova tem os três estilos e as versões, como as demais.

Regras existentes que esta fase toca: alertas/primeira-leitura-calada, silencio-apos-bandeirada, combustivel-baixo-e-critico, combustivel-que-chega-ao-fim, chuva-uma-vez-por-ciclo, pista-molhada-e-secando, rival-no-box, bandeiras-so-pilotando, azul-na-primeira-volta, limitador-de-box, abs-excessivo, rejoin-quando-fala, liga-desliga-por-regra, desgaste-estimado, nome-do-piloto, catalogo-unico, incidentes; interface/alerta-com-quando-e-ouvir, interface/antiga-alertas-do-catalogo, interface/direcao-de-prova-so-bandeira-e-penalidade; voz/chamada-sozinha-responde.

Como se prova:
- cada alerta tem teste por jogo; alerta só do iRacing nunca é emitido com o jogo LMU, e o inverso.
- os alertas novos disparam no simulado do LMU nas condições descritas e respeitam cooldown e liga/desliga.
- a tela de alertas do LMU não lista os alertas de incidentes.
- os alertas do iRacing seguem iguais.

Cuidados:
- slow zones não têm campo no SDK do LMU: não há alerta possível por esse caminho.
- tempo máximo de pilotagem não tem campo; só contando no app. Fica fora, salvo pedido.
- a azul em multiclasse toca muito mais; conferir o cooldown com sessão real.
- as listas do catálogo existem em mais de um lugar (armadilha listas-gemeas); a gíria de fábrica ligada a incident_warning (settings.default.yaml:191, 201) não pode quebrar no LMU.
