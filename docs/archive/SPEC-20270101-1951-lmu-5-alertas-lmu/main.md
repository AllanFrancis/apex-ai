# SPEC-20270101-1951-lmu-5-alertas-lmu: Lmu 5 alertas lmu

**Porte:** M | **Áreas:** alertas, voz, interface | **Branch:** spec/lmu-5-alertas-lmu | **Base:** main
**Programa:** suporte-ao-lmu
**Ordem:** 5
**Depende de:** lmu-3-ler-lmu

## Pedido

> O que é: os alertas falados passam a saber o jogo: os que só existem no iRacing não tocam no LMU, as bandeiras e o combustível usam os dados do LMU, e entram os alertas de endurance (energia virtual, Full Course Yellow, limites de pista e punição).
>
> Pedido do usuário (01/01/2027): "Atenção especial ao que é próprio do endurance: energia virtual dos hipercarros, multiclasse, troca de piloto, compostos de pneu, Full Course Yellow e slow zones." Sobre as perguntas do plano: "aceito as recomendações e decida por mim."
>
> Áreas: alertas, voz. Porte provável: M.
>
> Contexto do programa: docs/programs/suporte-ao-lmu.md.
>
> Hoje (visto no código em 01/01/2027):
> - o motor (src/rules/engine.py) não importa a SDK; lê só o RaceState. O acoplamento é de significado: session_state == 6 (engine.py:202), TrackSurface.ON_TRACK (:209), session_type == "race" (:211), nomes de bandeira do irsdk (:36, :285-305), incidentes e limite (:222-230), níveis de TrackWetness (:232-250), car_idx como identidade (:193-197, :255-283).
> - o motor não tem noção de "alerta só do jogo X": só existem enabled_rules e state.connected; AlertInfo não tem campo de jogo; a regra só se cala por dado ausente.
> - catálogo com 18 alertas (src/rules/alert_catalog.py:56-136); liga e desliga em alerts.rules.<id> (config/settings.default.yaml:21-39), mesclado sobre DEFAULT_ENABLED_RULES (main.py:461-464; engine.py:14-33); id desconhecido vale ligado (engine.py:119).
> - limiares fixos no código: margem de 3 incidentes (engine.py:58), ABS 20 avaliações e 35% (:59-60), limitador mais 2 km/h (:316), 25 km/h (:210), rejoin 65 km/h e 0,7 s (:344-345), desgaste estimado por temperatura da pista (:410-433).
> - o desgaste é estimado porque o iRacing só atualiza o pneu no box (engine.py:74, :396-454); composto só "D" ou "W".
> - regra nova mexe em FIXED_ALERTS, PHRASES (3 estilos, 3 a 4 versões), ALERT_CATALOG, DEFAULT_ENABLED_RULES, settings.default.yaml, src/ui/radio_feed.py:46 e as listas do frontend.
> - frases e textos do iRacing: "O iRacing também avisa." (alert_catalog.py:72,76); incidentes e "Evite off-tracks" (src/audio/alerts.py:53-66, 238-250, 561-570).
> - o nome do piloto vem do carro do jogador em standings ou relative (audio/alerts.py:709-715); com troca de piloto pode ser o do companheiro.
>
> Regras propostas:
> - cada alerta do catálogo declara em que jogos existe; o catálogo público e a emissão filtram pelo jogo ativo. incident_warning e incident_near_limit são só do iRacing.
> - combustível baixo e crítico valem nos dois jogos; no LMU, em carro com energia virtual, o alerta fala do que acaba primeiro.
> - energia virtual baixa e crítica, em voltas, só no LMU e só em carro que a usa; limiares próprios no grupo do LMU.
> - bandeiras no LMU: amarela por setor (mSectorFlag), azul (mFlag), Full Course Yellow e safety car (mGamePhase 6 com mYellowFlagState: box fechado, box aberto, última volta, retomada), bandeirada (mGamePhase 8). Branca e preta não existem no LMU.
> - limites de pista e punição substituem os incidentes no LMU: aviso quando os pontos de limite se aproximam da punição (mTrackLimitsSteps e mTrackLimitsStepsPerPenalty) e quando surge punição pendente (mNumPenalties).
> - limitador de box no LMU: avisa limitador desligado na pit lane, sem comparar com limite de velocidade, que o jogo não informa.
> - desgaste de pneu no LMU usa a leitura real; a estimativa continua só no iRacing.
> - rival no box e o nome do piloto usam o piloto ao volante.
> - chuva e pista molhada usam as faixas de umidade definidas na fase 3.
> - toda frase nova tem os três estilos e as versões, como as demais.
>
> Regras existentes que esta fase toca: alertas/primeira-leitura-calada, silencio-apos-bandeirada, combustivel-baixo-e-critico, combustivel-que-chega-ao-fim, chuva-uma-vez-por-ciclo, pista-molhada-e-secando, rival-no-box, bandeiras-so-pilotando, azul-na-primeira-volta, limitador-de-box, abs-excessivo, rejoin-quando-fala, liga-desliga-por-regra, desgaste-estimado, nome-do-piloto, catalogo-unico, incidentes; interface/alerta-com-quando-e-ouvir, interface/antiga-alertas-do-catalogo, interface/direcao-de-prova-so-bandeira-e-penalidade; voz/chamada-sozinha-responde.
>
> Como se prova:
> - cada alerta tem teste por jogo; alerta só do iRacing nunca é emitido com o jogo LMU, e o inverso.
> - os alertas novos disparam no simulado do LMU nas condições descritas e respeitam cooldown e liga/desliga.
> - a tela de alertas do LMU não lista os alertas de incidentes.
> - os alertas do iRacing seguem iguais.
>
> Cuidados:
> - slow zones não têm campo no SDK do LMU: não há alerta possível por esse caminho.
> - tempo máximo de pilotagem não tem campo; só contando no app. Fica fora, salvo pedido.
> - a azul em multiclasse toca muito mais; conferir o cooldown com sessão real.
> - as listas do catálogo existem em mais de um lugar (armadilha listas-gemeas); a gíria de fábrica ligada a incident_warning (settings.default.yaml:191, 201) não pode quebrar no LMU.

## Contrato

- [x] nova alertas/cada-aviso-no-seu-jogo: Cada regra do `ALERT_CATALOG` diz de que capacidade do jogo depende; no jogo sem ela o aviso não fala, não gera evento e não aparece nas configurações daquele jogo, nem na tela nova nem na antiga. Incidentes, bandeira branca e bandeira preta são só do iRacing; energia virtual, amarela geral, limites de pista e punição pendente, só do Le Mans Ultimate. A gíria ligada a um aviso de incidente fica guardada e só não aparece no LMU
- [x] nova alertas/energia-virtual: No carro com energia virtual, o aviso de autonomia fala do que acaba primeiro, energia ou combustível, uma vez como baixa (3,0 voltas) e outra como crítica (1,5), com limites próprios da energia em `alerts.low_energy_laps_warning` e `low_energy_laps_critical` do grupo do LMU. Os dois compartilham o disparo e o rearme: 1 volta acima do aviso, ou a energia subir mais de 2 pontos (suposto). Em corrida, não fala se a energia chega à bandeirada com folga de 0,15 volta. Com os dois avisos de energia desligados, vale só o combustível
- [x] nova alertas/amarela-geral: No LMU, com o piloto no carro, mesmo parado ou no box, a amarela geral fala na entrada, quando o box fecha, quando abre, na última volta dela e na retomada, cada etapa uma vez (suposto: a etapa em que só quem está na volta do líder pode parar fica calada). Uma chave só, `full_course_yellow`, liga e desliga todas. A amarela que já valia quando o piloto entra no carro é falada na volta à pista
- [x] nova alertas/limites-de-pista-e-punicao: No LMU, avisa a cada subida dos pontos de limite de pista que deixe 1 ponto ou menos para a punição (suposto), e, como aviso crítico, quando aumenta o número de punições a cumprir; valem com o piloto no carro
- [x] muda alertas/bandeiras-so-pilotando: Amarela, azul e branca só são faladas fora do box e a 25 km/h ou mais; a preta é falada sempre que o piloto está no carro, mesmo parado ou no box. A amarela que aparece com o piloto no box ou fora do carro (suposto) é falada uma vez quando ele volta à pista, se ainda estiver ativa. No LMU a amarela é a local, de qualquer setor; a geral tem aviso próprio (alertas/amarela-geral) e só conta como amarela comum se ele estiver desligado
- [x] muda alertas/limitador-de-box: Aviso crítico ao passar mais de 2 km/h do limite no pit lane sem limitador, uma vez por passagem; rearma ao sair do pit lane, ligar o limitador ou parar na vaga. Sem limite de velocidade conhecido, não avisa. No LMU, que não informa limite, avisa ao andar no pit lane a 10 km/h ou mais com o limitador desligado (suposto), uma vez por passagem e de novo ao sair da vaga; quem já ligou o limitador naquela passagem não ouve ao desligá-lo na saída
- [x] muda alertas/desgaste-estimado: O nível de pneu soma as voltas do stint, mais 4 com pista a 38 °C ou mais e mais 6 com queda de ritmo de 0,8 s ou mais: a partir de 10 é moderado, a partir de 18 é alto. É estimativa, porque a SDK do iRacing não informa desgaste ao vivo. No jogo que informa o pneu na pista, vale a roda mais gasta: alto com menos de 40% de borracha, moderado com menos de 70% (suposto), e o resultado sai marcado como medido
- [x] muda alertas/critico-abre-com-palavra-chave: Nos alertas críticos (combustível crítico, energia crítica, limite de incidentes, punição pendente, bandeira preta, limitador de box e o "aguarde" do Rejoin) toda versão dos estilos sorteados abre com a palavra-chave do alerta ("Box", "Tanque" ou "Combustível"; "Box" ou "Energia"; "Incidentes" ou "Limite"; "Punição"; "Bandeira preta"; "Limitador"; "Aguarde", "Segura" ou "Espera") e tem no máximo 8 palavras; o estilo "serio" guarda as frases de antes, que não seguem isso
- [x] muda alertas/interrupcao-pelo-piloto: Quando o piloto aperta o PTT, ou manda um comando enquanto o app fala, a fala em curso é cortada, seja qual for a prioridade, e os alertas na fila são descartados, com duas exceções: os críticos que ainda não começaram a tocar e os que só disparam uma vez (combustível baixo, energia baixa, chuva começando, pista molhada, pista secando, bandeira amarela, entrada da amarela geral e última volta)
- [x] muda alertas/nome-do-piloto: O engenheiro chama o piloto pelo primeiro nome que vem do jogo (o do carro do jogador na telemetria), sem campo para digitar; no LMU, com troca de piloto, é o de quem está ao volante; sem nome (app sem sessão, nome vazio ou só o número do carro) ele diz "piloto"; nas frases fixas dos estilos "parceiro" e "resenha" o nome abre a fala ("Allan, box configurado.") em uma de cada três, em média, nunca em duas seguidas e nunca em alerta crítico; o estilo "serio" não põe nome nas frases fixas
- [x] muda alertas/catalogo-unico: Grupo (combustível, bandeiras, clima, rivais, pilotagem), rótulo, texto de "quando dispara" (com versão própria para o LMU quando muda), prioridade, frase de exemplo e capacidade exigida de cada regra de alerta vêm de uma fonte só, `ALERT_CATALOG` em `src/rules/alert_catalog.py`, que tem exatamente as chaves de `DEFAULT_ENABLED_RULES`; a tela React recebe o catálogo por `GET /api/settings/catalog` e a interface antiga o lê direto, sem lista de rótulos própria em nenhuma das duas
- [x] muda alertas/nivel-de-falacao: `alerts.chatter` escolhe o nível geral de falação entre "pouco", "normal" e "muito", com "normal" de fábrica em `config/settings.default.yaml`, e vale na hora ao salvar; em "pouco" só falam os avisos de prioridade crítica e alta (combustível e energia virtual, baixos e críticos, limite de incidentes, limites de pista, punição pendente, início de chuva, pista molhada, bandeiras amarela, branca e preta, amarela geral, limitador de box e Rejoin) e os de prioridade normal e baixa (aumento de incidentes, pista secando, rival no box, bandeira azul, ABS, melhor volta e coach de curvas) ficam calados mesmo ligados; calar é só a voz: o evento da regra continua saindo e a Direção de Prova segue registrando bandeira, incidente e punição; em "normal" fala tudo o que está ligado, com o intervalo global do arquivo (4 s) e o intervalo do coach do arquivo (50 s); em "muito" fala tudo o que está ligado, com o intervalo global pela metade (2 s) e o intervalo mínimo do coach em 60% (30 s, nunca abaixo de 10 s); nenhum nível cala aviso crítico ou alto nem liga regra desligada; valor fora da lista no pedido é recusado antes de aplicar qualquer parte, e valor inválido ou ausente no arquivo vale como "normal"
- [x] muda interface/antiga-alertas-do-catalogo: A interface antiga mostra os alertas do jogo ativo agrupados e rotulados pelo `ALERT_CATALOG`, com o texto de quando dispara na dica de cada caixa, e um seletor "Nível de falação"; o nível entra no retrato e só é enviado quando muda, então salvar outra coisa não o apaga
- [x] muda interface/direcao-de-prova-so-bandeira-e-penalidade: "Direção de Prova" (`race_control`) guarda só bandeira (amarela, azul, branca, preta e as etapas da amarela geral) e o que leva a penalidade (`incident_warning`, `incident_near_limit`, limites de pista e punição pendente); os demais alertas das regras, o coach, o box, a configuração e o simulador não entram nela

## Memória

- alertas decisão aviso-por-capacidade: cada aviso do catálogo diz de que capacidade do jogo depende (`needs`), e o motor, as telas e o settings filtram por ela; perde-se poder ligar num jogo um aviso que ele não tem
- alertas decisão energia-e-combustivel-um-disparo: os dois dividem o mesmo disparo, e quem rearma é a autonomia de quem disparou; perde-se o segundo aviso quando os dois acabam quase juntos
- alertas decisão limitador-sem-limite: o LMU não informa o limite do pit lane, então o aviso olha só o limitador desligado a 10 km/h ou mais, e quem já o ligou na passagem não ouve ao desligar na saída
- alertas armadilha pausa-nao-e-verde: a pausa do LMU troca a fase do jogo e apaga a amarela geral; etapa e bandeiras guardam o valor de antes da pausa, e campo novo que saia da fase precisa do mesmo
- alertas armadilha caution-e-da-geral: a bandeira `caution` só conta como amarela comum no LMU com o aviso da geral desligado; no iRacing conta sempre
- alertas rejeitado volta-do-lider-falada: a etapa em que só a volta do líder pode parar fica calada, porque o app não sabe dizer com certeza se o piloto está nela

## Fora

- cooldown da bandeira azul com multiclasse, unidade dos pontos de limite de pista e ordem das etapas da amarela geral: conferência com o jogo aberto, pendente do usuário
- slow zones e tempo máximo de pilotagem: o SDK do LMU não tem campo para eles, e a demanda já os deixa fora

## Fechamento

2027-01-01 20:02 · branch spec/lmu-5-alertas-lmu · base 6c5968b3d3

- Contrato: 14 de 14 com prova
- Regras que já valiam e ganharam teste: alertas/frases-com-versoes, alertas/liga-desliga-por-regra, alertas/rival-no-box, alertas/silencio-apos-bandeirada
- Suíte completa: 2963 testes em 173,2 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: alertas (+cada-aviso-no-seu-jogo, +energia-virtual, +amarela-geral, +limites-de-pista-e-punicao, ~bandeiras-so-pilotando, ~limitador-de-box, ~desgaste-estimado, ~critico-abre-com-palavra-chave, ~interrupcao-pelo-piloto, ~nome-do-piloto, ~catalogo-unico, ~nivel-de-falacao, decisão aviso-por-capacidade, decisão energia-e-combustivel-um-disparo, decisão limitador-sem-limite, armadilha pausa-nao-e-verde, armadilha caution-e-da-geral, rejeitado volta-do-lider-falada); interface (~antiga-alertas-do-catalogo, ~direcao-de-prova-so-bandeira-e-penalidade)
- Revisão: 8 achados
  - [importa] src/rules/engine.py:411: verde falsa e atrasada. `_last_fcy` só anda com o piloto no carro; se ele ouve "box fechado", sai do carro (garagem ou troca de piloto), a amarela acaba e ele volta muito depois, o app diz "Verde! Acabou a amarela geral". Também sai ao reiniciar a corrida no LMU durante a amarela, porque a chave de sessão do main não muda e o motor não zera. Confirmado em script, os dois casos → corrigido. Com o piloto fora do carro ou com a corrida reiniciada, o fim da amarela só atualiza o estado, sem fala (`test_verde_que_o_piloto_nao_viu_nao_e_anunciada`)
  - [importa] src/telemetry/lmu_convert.py:128: a pausa foi tratada em `fcy_state`, mas não em `session_flags`. Com amarela geral e um setor em amarelo, a fase 9 troca `caution` por `yellow`: a cada pausa sai "bandeira amarela" com o aviso da geral ligado, e com ele desligado sai de novo ao despausar. O contrato diz que a geral só conta como comum com o aviso desligado. Confirmado com o leitor e quadro falso, carro a 25 km/h ou mais → corrigido. `session_flags` guarda os bits de antes na pausa, como `fcy_state` já fazia; o teste pausa com a geral e um setor em amarelo
  - [importa] src/audio/alerts.py:325: quando a geral é ouvida primeiro já em `pits_closed` ou `pits_open` (piloto volta ao carro no meio dela, ou o jogo pula a etapa pendente), a entrada não é anunciada e várias versões não dizem que há amarela (linhas 325, 330, 332, 705, 709, 711: "O box tá fechado...", "Box aberto! Se for parar..."). O piloto entra na pista sem saber da amarela geral. Além disso essa primeira fala não é `one_shot`: um PTT na hora a descarta, e o contrato protege a entrada → corrigido. A entrada é sempre dita, com a fala que sobrevive à interrupção, e a etapa vem depois dela
  - [menor] src/rules/engine.py:248: app aberto com o piloto fora do carro e sem telemetria própria guarda 0 pontos; ao entrar com 4 de 5 pontos antigos, fala "limites de pista" sem infração nova (motor confirmado com estado montado; falta ver se o jogo chega assim) → corrigido. A primeira leitura de pontos com o piloto no carro só serve de base
  - [menor] src/rules/engine.py:423: se os pontos chegam ao total junto com a punição (5 de 5), saem os dois avisos, e o de limites pode dizer "Mais um limite de pista e vem punição" depois de a punição já ter vindo → corrigido. Ponto que chega junto com a punição não gera o aviso de limites
  - [menor] src/rules/engine.py:414: se o jogo zerar `mYellowFlagState` antes de a fase sair de 6, a sequência resume, active, none fala "Verde", depois "Amarela geral" e "Verde" de novo; e `race_halt` vindo direto de none é anunciado como amarela geral → corrigido. "active" depois de "resume" é ignorado, e corrida parada não conta como etapa da amarela
  - [menor] src/rules/engine.py:484: com limites próprios diferentes (ex.: combustível 6, energia 3), a troca de quem limita rearma o disparo compartilhado: avisa combustível a 5,5, a energia passa a limitar a 5,4 (acima de 3+1) e o combustível volta a avisar quando retoma a frente, sem reabastecer → corrigido. O rearme olha a autonomia de quem disparou, e não a de quem limita agora
  - [menor] src/actions/command_router.py:2560: `measured` não é lido por ninguém; no LMU a resposta por voz segue "Desgaste estimado" para o valor medido na roda → corrigido na resposta de desgaste: diz "medido" quando o jogo mede
