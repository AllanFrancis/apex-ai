# Feature: alertas

**Keywords:** alerta, aviso, voz, regra, combustível, bandeira, box, incidente, chuva, rejoin, limitador, cooldown, prioridade, ABS, spotter
**Arquivos principais:** src/rules/**, src/audio/alerts.py
**Resumo:** Avisos falados que o app dá sozinho durante a pilotagem, por regras fixas e sem IA, com prioridade, cooldown e chave de liga/desliga por regra.

## Regras vigentes

- **primeira-leitura-calada** — A primeira avaliação depois de conectar, desconectar ou trocar de carro, pista, tipo de sessão ou subsessão só guarda a situação inicial e não fala nada; o que já estava acontecendo (bandeira, chuva, rival no box) não é anunciado, exceto combustível baixo, que sai na avaliação seguinte.
- **silencio-apos-bandeirada** — Com a corrida encerrada, a sessão em cool down (estado 6) ou a bandeira quadriculada ativa, nenhuma regra fala, nem as críticas; vale também em treino e classificação.
- **combustivel-baixo-e-critico** — Avisa uma vez com 3,0 voltas de autonomia ou menos e outra com 1,5 ou menos; os dois rearmam quando a autonomia passa de 4,0 voltas (aviso + 1) ou depois de abastecer mais de 0,5 L (suposto), e a conta só roda com o carro na pista, fora do box e sem estar fora do traçado. Com o crítico desligado, a faixa crítica usa o aviso de combustível baixo. (SPEC-20261231-1422)
- **combustivel-que-chega-ao-fim** — Em corrida, não fala de combustível se o tanque chega à bandeirada com folga de 0,15 volta; o aviso não é gasto e sai depois se a conta mudar. Sem dados do fim da corrida, ou fora de corrida, avisa normalmente.
- **incidentes** — Fala a cada subida de pelo menos 1 incidente entre duas avaliações com o piloto no carro; se faltarem 3 ou menos para o limite da sessão, troca a frase comum pela de limite próximo, que é crítica, ou usa a comum se a de limite próximo estiver desligada. Sem limite definido, usa sempre a comum. (SPEC-20261231-1422)
- **melhor-volta-desligada** — O aviso de nova melhor volta vem desligado; ligado, fala quando o tempo melhora mais de 0,005 s, e nunca na primeira volta marcada da sessão.
- **chuva-uma-vez-por-ciclo** — O aviso de garoa sai quando a precipitação cruza 5% ou a pista passa de seca para muito levemente molhada, e só se repete depois que a pista ficou molhada e voltou a secar.
- **pista-molhada-e-secando** — "Pista molhada" sai ao chegar em levemente molhada ou mais; "pista secando" só sai quando ela já voltou a seca ou quase seca. Os avisos de clima valem também com o piloto na garagem.
- **rival-no-box** — Fala só em sessão de corrida, com o piloto fora do box e a 25 km/h ou mais, e só se aquele carro entrou no box naquele momento; assumir como rival um carro que já estava parado no box não dispara.
- **bandeiras-so-pilotando** — Amarela, azul e branca só são faladas fora do box e a 25 km/h ou mais; a preta é falada sempre que o piloto está no carro, mesmo parado ou no box. A amarela que aparece com o piloto no box ou fora do carro (suposto) é falada uma vez quando ele volta à pista, se ainda estiver ativa. (SPEC-20261231-1422)
- **azul-na-primeira-volta** — Em corrida, a azul fica calada até o piloto completar 1 volta; se continuar ativa quando a volta fecha, é anunciada nesse momento.
- **limitador-de-box** — Aviso crítico ao passar mais de 2 km/h do limite no pit lane sem limitador, uma vez por passagem; rearma ao sair do pit lane, ligar o limitador ou parar na vaga. Sem limite de velocidade conhecido, não avisa.
- **abs-excessivo** — Avisa quando o ABS aparece em 35% ou mais das últimas 20 avaliações na pista e recomeça a contagem depois de avisar.
- **rejoin-quando-fala** — O Rejoin fica ativo com o carro fora da pista ou abaixo de 22 km/h, e nunca no box. Em corrida, ele fica inativo enquanto o grid se forma (`SessionState` até 2), e andar devagar ou parado no traçado só conta depois que o carro passou de 22 km/h com a corrida em verde: esperar a largada, a volta de apresentação e arrancar do grid não ativam (suposto: quem trava no grid e nunca arranca também fica sem aviso). Por voz, só começa abaixo de 65 km/h ou depois de 0,7 s seguidos ativo, para não falar ao passar rápido pela zebra. (SPEC-20261231-1324)
- **rejoin-frases** — "Aguarde" (crítica) sai com carro chegando em menos de 2,5 s; "atenção" (alta), de 2,5 a menos de 5 s e só se o Rejoin acabou de ficar ativo; "pista livre" (alta), só ao vir de um desses dois estados. Passar de "aguarde" ou de "livre" para "atenção" não fala.
- **cooldown-global** — Alertas normais e baixos são descartados, e não adiados, se qualquer fala terminou há menos de 4 s (`alerts.global_cooldown_sec`); críticos e altos ignoram esse intervalo.
- **cooldown-por-alerta** — Todo alerta, inclusive crítico, é descartado se a mesma chave já está na fila ou foi tocada dentro do cooldown dela (de 5 a 120 s, em `FIXED_ALERTS`); o tempo conta do fim da fala, mesmo que ela tenha sido interrompida.
- **interrupcao-pelo-piloto** — Quando o piloto aperta o PTT, ou manda um comando enquanto o app fala, a fala em curso é cortada, seja qual for a prioridade, e os alertas na fila são descartados, com duas exceções: os críticos que ainda não começaram a tocar e os que só disparam uma vez (combustível baixo, chuva começando, pista molhada, pista secando, bandeira amarela e última volta). (SPEC-20261231-1422)
- **liga-desliga-por-regra** — Cada aviso tem chave em `alerts.rules`, vale na hora ao salvar as configurações, e `rejoin_voice` liga ou desliga as três frases do Rejoin juntas; regra ausente do arquivo segue `DEFAULT_ENABLED_RULES`, que traz os mesmos valores de `config/settings.default.yaml`, com ABS e bandeira azul ligados (suposto). (SPEC-20261231-1422)
- **economia-mantem-alertas** — O modo economia desliga só o coach de curvas; as regras de alerta continuam rodando.
- **desgaste-estimado** — O nível de pneu soma as voltas do stint, mais 4 com pista a 38 °C ou mais e mais 6 com queda de ritmo de 0,8 s ou mais: a partir de 10 é moderado, a partir de 18 é alto. É estimativa, porque a SDK não informa desgaste ao vivo.
- **combustivel-baixo-diz-a-autonomia** — A frase de combustível baixo diz a autonomia do momento, arredondada para cima ("menos de duas voltas"), e é sintetizada na hora; um áudio gravado em cache só toca se não houver voz configurada. (SPEC-20261231-1422)
- **aviso-unico-volta-depois** — Alerta que só dispara uma vez e estava na fila quando o piloto interrompeu toca 6 s depois da última interrupção (suposto), para não falar por cima dele. (SPEC-20261231-1422)

## Decisões arquiteturais ativas

- **regras-sem-ia** — Os alertas são decididos por código local e usam frases fixas (o Rejoin só encaixa os segundos), sem chamar IA. Trade-off: latência e custo de API zero, mas a frase não se adapta à situação.
- **altos-furam-cooldown-global** — Alertas críticos e altos disparam uma única vez nas regras, então descartá-los no cooldown global os perderia de vez. Trade-off: podem sair colados em outra fala.
- **disparo-por-mudanca** — As regras comparam a leitura com a anterior e falam na mudança, em vez de repetir enquanto a condição dura. Trade-off: aviso perdido ou descartado não volta sozinho.
- **rejoin-cala-na-telemetria** — A trava do grid fica em `read_state` (`_left_the_grid`), não na regra de voz, para o overlay, o OBS e o texto da tela também não mostrarem "aguarde" no grid. Com isso, app aberto com o carro já parado na pista em plena corrida só passa a avisar por lentidão depois de ele andar. (SPEC-20261231-1324)
- **padrao-do-arquivo-vale** — `abs_heavy` e `blue_flag` ficaram ligadas no código porque é o que toda instalação já usa, vindo do arquivo; quem quiser silêncio desliga nas configurações. (SPEC-20261231-1422)
- **adiar-em-vez-de-repetir** — o aviso interrompido espera no player com a chave pendente, e as regras seguem disparando só na mudança; perde-se o aviso que já tinha começado a tocar. (SPEC-20261231-1422)

## Gotchas

- **bandeira-vista-sem-falar** — bandeira que aparece com o piloto na pista abaixo de 25 km/h é dada como vista e não é anunciada quando ele acelera; escapam disso a azul da primeira volta e a amarela que surgiu com ele no box ou fora do carro. (SPEC-20261231-1422)
- **regra-desligada-gasta-o-disparo** — A regra desligada continua acompanhando o estado; religá-la no meio da situação não traz o aviso que já passou.
- **critico-nao-corta-fala** — A prioridade só ordena a fila: um alerta crítico espera terminar a fala que já está tocando.
- **log-nao-prova-fala** — O evento entra no log de controle de corrida assim que a regra dispara, mesmo que o player descarte o áudio por cooldown; para saber o que foi falado, olhe o feed de rádio.
- **janelas-em-avaliacoes** — As regras rodam em `telemetry.rules_hz` (2 por segundo), não na taxa de captura; a janela do ABS é em avaliações (20, cerca de 10 s) e muda de duração se esse valor mudar.
- **dois-padroes-de-regras** — regra nova precisa entrar em `DEFAULT_ENABLED_RULES`, em `config/settings.default.yaml` (um teste compara os dois) e nos rótulos de `settings_dialog.py` e `SettingsView.tsx`. (SPEC-20261231-1422)
- **limites-fora-da-configuracao** — Só os limites de combustível, o delta de incidentes e o cooldown global vêm do arquivo; margem de 3 incidentes, limites do ABS, do Rejoin e do box estão no código.
- **wav-em-cache-vence-o-texto** — Se existir um `.wav` do alerta em `cache/audio` para a voz ativa, ele toca no lugar do texto do catálogo; mudar a frase em `FIXED_ALERTS` não muda esse áudio.
- **primeiro-evaluate-nos-testes** — Todo teste do `RulesEngine` precisa de uma chamada inicial a `evaluate`, porque a primeira nunca devolve evento.
- **verde-com-carro-parado** — Olhar só o `SessionState` não resolve: na largada parada ele vira 4 com o carro ainda a 0 km/h e outro logo atrás. (SPEC-20261231-1324)

## Alternativas consideradas e rejeitadas

- **spotter-por-voz** — Avisos de voz "carro ao lado" e "carro lento à frente" foram implementados e desfeitos em 30/12/2026 a pedido do usuário, que disse só que "não ficou bom"; o código não está no git. O motivo exato não foi informado: pergunte ao usuário antes de tentar de novo.
