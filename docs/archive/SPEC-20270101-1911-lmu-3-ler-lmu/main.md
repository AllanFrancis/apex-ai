# SPEC-20270101-1911-lmu-3-ler-lmu: Lmu 3 ler lmu

**Porte:** G | **Áreas:** telemetria, box, distribuicao | **Branch:** spec/lmu-3-ler-lmu | **Base:** main
**Programa:** suporte-ao-lmu
**Ordem:** 3
**Depende de:** lmu-2-configuracoes-jogo

## Pedido

> O que é: o app passa a ler o Le Mans Ultimate pela memória compartilhada nativa do jogo e a montar o mesmo RaceState que o resto do app já consome; entram o modo simulado do LMU, o histórico separado por jogo e a recusa falada dos comandos de box. É a fase em que o LMU aparece para o piloto.
>
> Pedido do usuário (01/01/2027): "O LMU tem um SDK e eu quero que a integração use esse SDK." e "com o simulador, só a leitura pela SDK oficial e os comandos que ela oferece. Nada de ler a memória do processo, injetar DLL ou automatizar a pilotagem." Sobre as perguntas do plano: "aceito as recomendações e decida por mim."
>
> Áreas: telemetria, box, distribuicao. Porte provável: G (módulo novo).
>
> Contexto do programa, fontes e decisões: docs/programs/suporte-ao-lmu.md.
>
> O SDK (conferido em 01/01/2027 no cabeçalho que vem na instalação do jogo, v1.5.0.2, e em TinyPedal/pyLMUSharedMemory):
> - o jogo publica um mapeamento nomeado "LMU_Data", desde a v1.2 (09/12/2025). Cabeçalhos em Support\SharedMemoryInterface\ da instalação: SharedMemoryInterface.hpp, InternalsPlugin.hpp, PluginObjects.hpp.
> - eventos "LMU_Data_HoldEvent" e "LMU_Data_DataEvent"; trava em "LMU_SharedMemoryLockData" e "LMU_SharedMemoryLockEvent". A biblioteca Python e espelhos de julho de 2026 citam um evento antigo, "LMU_Data_Event".
> - só existe estrutura de saída (SharedMemoryObjectOut: generic, paths, scoring, telemetry); 104 carros; structs internos com pack 4.
> - frequência: scoring "approximately five times per second" (InternalsPlugin.hpp:942); telemetria a 100 Hz pelo comentário de "Plugin Mask" no Settings.JSON do jogo.
> - exige "Enable Plugins" ligado no jogo (Settings, Gameplay), com efeito depois de reiniciar o jogo (relato de terceiros; a chave "Enable external plugins" existe no Settings.JSON).
> - o cabeçalho oficial não pode ser redistribuído ("Redistribution or modification of this header is not permitted"). Decisão: copiar para o repositório as declarações em ctypes de TinyPedal/pyLMUSharedMemory (MIT, "Copyright (c) 2021 Tony Whitley / 2025 Xiang"), com a licença e o crédito. Nenhuma dependência nova de pip: só mmap e ctypes.
> - executável do jogo: "Le Mans Ultimate.exe".
>
> Hoje (visto no código):
> - contrato do leitor: is_connected, connect(), disconnect(), read_state() (src/telemetry/base.py:8-26). Fora do contrato o app usa raw_sdk (iracing_client.py:220-223) e fuel_history_lookup (iracing_client.py:205, ligado em main.py:442-443).
> - os enums de state.py copiam a numeração do irsdk: TrackSurface (state.py:10), TrackWetness (state.py:40), session_state cru com números 2 a 6 usados em auto_fuel.py:153, rules/engine.py:202, lap_analyzer.py:91/282/288, state.py:703/714, overlay_host.py:191, web_bridge.py:568. car_left_right é o enum 0 a 6 do irsdk (state.py:265).
> - multiclasse já existe (car_class_id/name/color, class_position: state.py:202-211). Não existem: energia virtual, composto por roda, desgaste e temperatura de pneu ao vivo, piloto ao volante, estado de FCY, limites de pista, danos.
> - armadilha: com um cliente que não seja IRacingClient, _send_pit_command cai no ramo simulado, devolve sent_to_sim=False e o roteador confirma "Fechado: 40 litros" assim mesmo (src/actions/pit_controller.py:174-190; command_router só confere o registro no chat livre, :1898).
> - histórico: data/sessions/<carro>/<pista>/profile.json e subpastas de ambiente (src/telemetry/session_store.py:61-85, 136-152); mapas em cache/track_maps/<pista>.json (src/telemetry/track_map.py:319, 403-419). A chave é carro + pista, sem jogo; a raiz é escolhida em _root_for (session_store.py:81-82) e injetada em main.py:432-435 e 507.
> - o simulado é classe única GT3 em Interlagos, com pista, carro, tempo e consumo como parâmetros e rivais, classe e licenças fixos (src/telemetry/mock_client.py:73-90, 255-257).
> - os testes são todos sintéticos: 51 arquivos montam RaceState direto; não há gravação de telemetria em arquivo. tests/conftest.py não bloqueia localhost nem mapeamento nomeado (_is_local, linhas 51-59).
>
> Regras propostas:
> - um leitor do LMU no mesmo contrato do leitor do iRacing, escolhido pelo jogo ativo.
> - abrir o mapeamento só por OpenFileMapping (falha se o jogo não o publicou); nunca por mmap.mmap com nome, que cria o mapeamento. Conectado = mapeamento aberto e gameVersion diferente de zero.
> - ao conectar, conferir a versão do jogo e a sanidade do que foi lido (número de carros até 104, nome de pista legível). Versão não reconhecida: não conecta e avisa que o LMU é mais novo que o Apex.
> - leitura consistente sem segurar a trava do jogo (suposto: copiar e validar, como faz a biblioteca Python); decidir na abertura se vale seguir o protocolo do exemplo oficial.
> - os enums de state.py passam a ser os do Apex, com a numeração atual; o leitor do LMU traduz para eles.
> - conversões no leitor: velocidade de mLocalVel (m/s) para km/h; temperatura de pneu de Kelvin para Celsius; mBrakeTemp tratado como Kelvin na prática (conferir com o jogo); lap_dist_pct = mLapDist dividido pelo comprimento da pista; tempo restante = mEndET menos mCurrentET; mMaxLaps no valor máximo = sem limite de voltas; mSession 0 teste, 1-4 treino, 5-8 qualificação, 9 warmup, 10-13 corrida; mGamePhase 5 verde, 6 FCY ou safety car, 8 sessão encerrada; mSectorFlag 1 = amarela e 11 = limpo; mFlag 6 = azul; umidade da pista por faixas de mAvgPathWetness; chuva = mRaining vezes 100; freio dianteiro = 1 menos mRearBrakeBias.
> - calculados no leitor: posição na classe (por mVehicleClass), cor da classe (tabela fixa), car_left_right (da posição mPos e da orientação mOri dos carros próximos), rejoin (mPathLateral, mTrackEdge, mLapDist), consumo médio e voltas restantes (igual ao iRacing).
> - campos novos e opcionais no RaceState: jogo, energia virtual (nível, média por volta, voltas restantes), composto, desgaste e temperatura por roda ao vivo, piloto ao volante por carro (mDriverName e mSteamID), estado de FCY, pontos de limite de pista e punições (mTrackLimitsSteps, mNumPenalties), danos (mDentSeverity, mDetached).
> - o que não existe no LMU fica vazio e a capacidade diz que não existe: iRating, SOF, licença, país, incidentes e limite, fast repair, autofuel do jogo, plano de box marcado, limite de velocidade do box, reparo restante, bandeiras branca e preta, delta para a volta ótima.
> - com o jogo aberto e sem o mapeamento, a tela diz para ligar "Enable Plugins" e reiniciar o jogo.
> - histórico e mapas com raiz por jogo: o iRacing fica onde está; o LMU ganha raízes próprias (exemplo: data/sessions_lmu, cache/track_maps_lmu). Nada é movido. O relatório e o profile gravam o jogo; ausente = iRacing.
> - o controlador de box passa a ter um backend por jogo no mesmo objeto. No LMU todo comando de box é recusado com fala, pelo caminho de erro que já existe (box/erro-diz-o-que-fazer); nunca mais "Fechado" sem envio.
> - o simulado ganha um perfil do LMU: multiclasse, energia virtual, FCY, composto por roda e troca de piloto.
> - dados de teste: fotografias do LMU_Data montadas a partir das estruturas, e um comando de gravação para capturar sessões reais. Gravações reais só de sessão offline contra IA, com mSteamID e nomes zerados (o repositório é público).
> - tests/conftest.py passa a bloquear também a abertura de "LMU_Data" e a porta 6397.
>
> Regras existentes que esta fase toca: telemetria/recorde e telemetria/perda-no-box (chave passa a incluir o jogo), telemetria/consumo-volta-valida, consumo-inicial, combustivel-ate-o-fim, grid-antes-da-largada, posicao-ao-vivo, ultima-volta-apos-bandeirada, historico-separado, sessao-nova, sdk-congelada, mapa-da-pista, mapa-em-coordenada-de-tela, pista-com-tracado, desgaste-num-campo-so, rejoin-so-carro-no-mundo; box/ia-lista-fechada e as demais de box que dependem de comando (recusa no LMU); distribuicao/codigos-do-preflight.
>
> Como se prova:
> - cada fotografia de teste vira o RaceState esperado, campo a campo, inclusive unidades.
> - leitor com versão desconhecida ou dado sem sanidade não conecta.
> - pedido de box no LMU responde com a recusa e não registra envio.
> - uma volta gravada no LMU não altera recorde, consumo nem mapa do iRacing na mesma pista.
> - sessão real offline no LMU mostra posição, voltas, combustível e energia coerentes com o jogo (conferência manual, specctl prove).
> - o iRacing, real e simulado, segue igual.
>
> Não confirmado, a apurar com o jogo aberto:
> - se combustível e desgaste dos adversários chegam no modo online.
> - unidade de mVirtualEnergy (a biblioteca diz fração) e de mSoC.
> - taxa real da telemetria.
> - número do carro (não vi campo).
> - eixos de mPos e mOri em relação à convenção do mapa (overlays/mapa-mesma-orientacao fixa MAP_FLIP_Y pela convenção do iRacing).
> - vento relatado sempre zero; mInPits impreciso para carros remotos; energia virtual zero em classes que não a usam.
>
> Cuidados:
> - nada de DLL no jogo, plugin de terceiros ou leitura da memória do processo. O plugin rF2 de terceiros está descartado.
> - a API HTTP local do jogo não entra nesta fase (ver lmu-8).
> - o layout das estruturas mudou na v1.3 e na v1.5 e não há constante de versão no cabeçalho.
> - src/ui/overlay_host.py é um segundo produtor de RaceState (remonta do quadro da ponte) e precisa dos campos novos.

## Contrato

- [x] nova telemetria/leitor-lmu: O LMU é lido só pela memória compartilhada nativa `LMU_Data`, aberta por `OpenFileMapping` em modo de leitura e nunca criada pelo app. Conta como conectado quando o jogo publicou o mapeamento, `gameVersion` é diferente de zero e há sessão carregada (pista com nome legível e de 1 a 104 carros). Mapeamento de tamanho diferente do conhecido ou conteúdo sem sentido é layout de outra versão: não conecta e diz que o LMU mudou a memória e que o Apex precisa de atualização (suposto). Cada leitura é uma cópia conferida pelos relógios do jogo, sem segurar a trava dele (suposto)
- [x] nova telemetria/lmu-parado: Relógios do LMU parados por 2 s contam como sessão encerrada e a conexão só volta quando eles andam; jogo em pausa (`mGamePhase` 9) continua conectado enquanto o processo existir, porque o mapeamento pode sobreviver ao jogo (suposto)
- [x] nova telemetria/lmu-plugins-desligados: Com o "Le Mans Ultimate.exe" aberto e sem o mapeamento por mais de 15 s, a tela e um aviso de sistema dizem para ligar "Enable Plugins" nas opções do LMU e reiniciar o jogo (suposto: 15 s, para não avisar durante a abertura do jogo)
- [x] nova telemetria/lmu-conversoes: O leitor do LMU entrega o `RaceState` nas unidades e na numeração do Apex (a mesma do irsdk em superfície, umidade, estado de sessão, bandeiras e carro ao lado): m/s vira km/h, Kelvin de pneu vira Celsius, `mWear` e `mVirtualEnergy` viram porcentagem restante, freio dianteiro é 1 menos `mRearBrakeBias`, chuva é `mRaining` vezes 100, umidade vem por faixas de `mAvgPathWetness`, tempo restante é `mEndET` menos `mCurrentET`, e `mMaxLaps` no máximo é corrida sem limite de voltas. Posição na volta e posição no mapa usam só a pista e os eixos do jogo convertidos num lugar só, as funções de conversão de `src/telemetry/lmu_convert.py`
- [x] nova telemetria/lmu-calculados: O que o LMU não dá pronto o leitor calcula: posição e cor da classe (carro de segurança fora da conta), diferença para líder e piloto pelo progresso na volta, carro ao lado (até 5 m à frente ou atrás e de 1 a 5,5 m para o lado, suposto), fora da pista quando passa 1 m da borda do lado em que está (suposto), Rejoin, e consumo e voltas restantes com as mesmas regras do iRacing. Entre duas pontuações (cerca de 5 por segundo) a posição na volta avança pela velocidade, por até 0,5 s, sem cruzar a linha antes do jogo (suposto)
- [x] nova telemetria/lmu-dados-proprios: O `RaceState` tem campos opcionais para o que só o LMU informa: energia virtual (nível, média por volta e voltas restantes), composto, desgaste e temperatura de cada roda na pista, trocas de piloto por carro e se é o dono da sessão que está ao volante, estado da amarela geral, pontos de limite de pista com o total que gera punição, punições pendentes e danos. A ponte os leva às telas e ao processo dos overlays; no iRacing ficam vazios. O que o LMU não tem (iRating, licença, incidentes, plano de box) também fica vazio. Energia que nunca passou de zero é carro que não a usa
- [x] nova telemetria/simulado-do-lmu: O modo simulado com o LMU ativo é multiclasse (Hypercar, LMP2 e LMGT3, com o piloto no LMGT3), em Le Mans, com energia virtual, composto por roda, trecho de amarela geral e troca de piloto num rival, e sem iRating, licença, incidentes nem plano de box
- [x] nova telemetria/historico-por-jogo: Histórico, recorde, consumo salvo, mapa e perda no box são por jogo: o iRacing fica onde sempre esteve e o LMU usa `data/sessions_lmu`, `cache/mock_sessions_lmu` e `cache/track_maps_lmu`. Relatório e `profile.json` gravam `game`; arquivo sem ele é do iRacing. Nada antigo é movido
- [x] nova telemetria/fotografia-do-lmu: `python -m src.telemetry.lmu_recorder` grava fotografias do `LMU_Data` para virarem dado de teste, com SteamID, IP e porta zerados, caminhos e texto de resultados apagados e nomes de pessoas e do servidor trocados, antes de ir ao disco
- [x] nova box/lmu-recusa-com-fala: No LMU nenhum comando de box ou de chat é enviado nem registrado como enviado, por voz, IA, texto, botão, `/pit`, `/chat`, desfazer ou Auto-Fuel: o engenheiro recusa com fala, diz para marcar no menu do próprio jogo e dá um exemplo do que pode pedir. Num pedido misto, o que não é de box é feito. `PitController` também recusa na última porta, com erro, para nenhum caminho novo escapar
- [x] muda telemetria/jogo-ativo: O app tem sempre um jogo ativo, `iracing` ou `lmu`, nunca indefinido. Ele vem da preferência `telemetry.game` (`auto`, `iracing` ou `lmu`; `--game` vale só para a abertura). Em `auto`, vale o único jogo aberto: o iRacing pela memória da SDK, o LMU pelo processo "Le Mans Ultimate.exe" (suposto: assim o app já está no LMU quando falta ligar os plugins, e memória que sobrou de outro programa não conta); nenhum aberto, o último usado (`telemetry.last_game`), e sem ele o iRacing (suposto); os dois abertos, o último usado, com um aviso de sistema que diz como trocar. Jogo sem leitor não é detectado nem oferecido, e pedir um assim vale como `auto`.
- [x] muda telemetria/desgaste-num-campo-so: O desgaste de cada roda que as telas mostram sai de uma conta só, `display_tire_wear` em `src/telemetry/state.py`: a leitura ao vivo, no jogo que a informa; sem ela, a última leitura do box, ou a estimativa do stint quando não há leitura ou quando a leitura ainda é a de pneu novo (99,5% ou mais) com 1 volta ou mais de stint e estimativa abaixo de 99. A ponte manda em cada roda `wear_pct` e `wear_estimated`; Pit Wall, Modo Foco, painel do celular e All-in-One leem só esses dois campos e marcam a estimativa com "~" e "est." ou com `title`
- [x] muda projeto/so-sdk-oficial: O app só usa a SDK oficial de cada jogo. No iRacing, lê a memória compartilhada e envia `PitCommand` e `ChatCommand`; a única entrada simulada é a digitação do chat livre, com o jogo em foco. No Le Mans Ultimate, só lê `LMU_Data`, e não envia nada. Nos dois: nada de memória privada do processo, DLL injetada, plugin de terceiros ou controle de pilotagem.
- [x] muda projeto/teste-sem-chave-nem-rede: Teste não usa o `.env` do usuário, a rede externa nem um jogo aberto; `tests/conftest.py` bloqueia os três: as chaves, a rede (e a porta 6397, da API local do LMU) e a memória e o processo dos jogos.

## Memória

- telemetria decisão lmu-conversao-num-lugar-so: tudo o que só o jogo aberto confirma (eixos, unidades, faixas de umidade, número do carro pelo "#" do nome) fica em funções puras de src/telemetry/lmu_convert.py; corrigir depois é mudar uma função, e os testes dela
- telemetria decisão lmu-layout-pelo-tamanho: o LMU não publica versão do layout; o leitor compara o tamanho publicado (em páginas) e a sanidade do conteúdo, então uma mudança que caiba na mesma página só é pega se o conteúdo ficar sem sentido
- telemetria decisão lap-fuel-compartilhado: volta, consumo e stint moram em src/telemetry/lap_fuel.py, herdado pelos dois leitores; mexer ali muda o iRacing também
- telemetria armadilha lmu-memoria-sobrevive: o LMU_Data existe enquanto alguém o mantiver aberto; o leitor o solta no menu, ao desconectar e com relógio parado, senão o jogo fechado parece vivo
- telemetria armadilha lmu-posicao-entre-pontuacoes: a pontuação vem umas 5 vezes por segundo; todos os carros avançam juntos pela velocidade e nunca recuam, porque estimar só o piloto faz o Relativo oscilar e qualquer recuo apaga a gravação do mapa
- telemetria armadilha lmu-volta-de-apresentacao: todos cruzam a linha antes da largada sem completar volta; o progresso recomeça no verde, senão a diferença pula uma volta
- telemetria rejeitado lmu-detectar-pela-memoria: sem "Enable Plugins" a memória não existe, e outro programa pode segurá-la depois de o jogo fechar; a detecção é pelo processo
- telemetria rejeitado docstrings-da-biblioteca: os comentários de campo da pyLMUSharedMemory repetem de perto o cabeçalho oficial, que não pode ser redistribuído; só as declarações vieram
- box armadilha lmu-plano-desconhecido: o LMU não informa o que está marcado; sem a capacidade pit.plan, a resposta é que não dá para ver, e nunca "nada marcado"
- projeto decisão fluxo-aviso-do-leitor: o leitor preenche RaceState.notice → aviso de sistema, uma vez por motivo, e faixa na tela e nos overlays; sem ele a tela só diz que espera a sessão

## Fora

- sessão real no LMU com posição, voltas, combustível, energia e bandeiras coerentes: conferência com o jogo aberto, pendente do usuário
- combustível e desgaste dos adversários no online, unidade de `mVirtualEnergy`, `mSoC` e `mBrakeTemp`, taxa real da telemetria, número do carro, eixos de `mPos` e `mOri`, vento, `mInPits` de carro remoto: conferência com o jogo aberto, pendente do usuário
- telas e overlays que mostram os dados próprios do LMU: lmu-4
- alertas: lmu-5; prompt e respostas da IA: lmu-6; ajuda, créditos e textos: lmu-7
- API HTTP local do jogo: lmu-8

## Desenho

- `src/telemetry/lmu_shared_memory.py`: estruturas ctypes copiadas de TinyPedal/pyLMUSharedMemory (MIT), com licença e commit, sem a parte que abre a memória.
- `src/telemetry/lmu_convert.py`: funções puras de conversão, sem estado. Tudo o que está "não confirmado" mora aqui, uma função por dúvida.
- `src/telemetry/lmu_client.py`: `LMUClient(TelemetryClient)`, com a fonte de bytes injetável (`LMUMemory.open() -> leitura | None`) para o teste montar fotografias.
- `src/telemetry/lap_fuel.py`: `LapFuelTracker`, as contas de volta, consumo e stint que estavam no cliente do iRacing, movidas sem mudança e herdadas pelos dois clientes.
- `src/telemetry/lmu_mock.py`: `LMUMockClient(MockTelemetryClient)`; `src/telemetry/lmu_recorder.py`: gravador.
- `TelemetryClient.game` e `.problem`; `RaceState.notice`, `energy`, `fcy`, `track_limits`, `damage`, `player_at_wheel`; `RivalInfo.driver_swaps`; `TireCornerState.live_*`.
- Risco: o iRacing mudar de comportamento. Mitigação: o que é movido sai igual, e os testes existentes dele não mudam.

## Fechamento

2027-01-01 19:29 · branch spec/lmu-3-ler-lmu · base a9b0c81fcb

- Contrato: 14 de 14 com prova
- Regras que já valiam e ganharam teste: box/resposta-em-duas-frases
- Suíte completa: 2863 testes em 164,0 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: telemetria (+leitor-lmu, +lmu-parado, +lmu-plugins-desligados, +lmu-conversoes, +lmu-calculados, +lmu-dados-proprios, +simulado-do-lmu, +historico-por-jogo, +fotografia-do-lmu, ~jogo-ativo, ~desgaste-num-campo-so, decisão lmu-conversao-num-lugar-so, decisão lmu-layout-pelo-tamanho, decisão lap-fuel-compartilhado, armadilha lmu-memoria-sobrevive, armadilha lmu-posicao-entre-pontuacoes, armadilha lmu-volta-de-apresentacao, rejeitado lmu-detectar-pela-memoria, rejeitado docstrings-da-biblioteca); box (+lmu-recusa-com-fala, armadilha lmu-plano-desconhecido); projeto (~so-sdk-oficial, ~teste-sem-chave-nem-rede, decisão fluxo-aviso-do-leitor)
- Revisão: 10 achados
  - [importa] src/telemetry/lmu_client.py:373: a posição extrapolada anda para trás quando chega a pontuação seguinte, se o carro percorre mais metros que o eixo da pista (lado de fora de grampo), e o TrackMapBuilder (track_map.py:524) reinicia a gravação em qualquer passo para trás; com dois grampos a 15 m/s e eixo = 0,9 da distância do carro, deu 54 recuos e o mapa nunca foi gravado (com 0,95 ou 1,0 grava). Falta não deixar a posição recuar entre pontuações → corrigido em src/telemetry/lmu_client.py, a posição não recua entre pontuações
  - [importa] src/telemetry/lmu_client.py:385: só o piloto é extrapolado, os rivais ficam na última pontuação; com dois carros lado a lado a 70 m/s o Relativo vai de 0 a -0,24 s e volta a 0, 5 vezes por segundo (linha 489), e o mesmo ocorre em gap_to_player_sec de carro de outra classe (linha 470). Carro 0,1 s à frente aparece atrás, e radar e Relativo oscilam → corrigido em src/telemetry/lmu_client.py, todos os carros avançam pela mesma estimativa
  - [importa] src/telemetry/lmu_client.py:405: se o jogo não conta a volta de apresentação (mTotalLaps segue 0), o progresso ganha +1 ao cruzar a linha e o perde em 15% da volta, um carro de cada vez; com o rival 140 m à frente, entre ele e o piloto passarem dos 15% o carro da frente aparece a -118 s, a diferença para o líder vira 0 e lap_rel vira -1. O cliente do iRacing passa prev_progress sempre e não tem o degrau → corrigido em src/telemetry/lmu_client.py, o progresso recomeça na largada
  - [importa] src/telemetry/lmu_client.py:447: sem telemetria do próprio carro (own None: fora do carro, outro piloto ao volante), car_name troca de mVehicleModel para o nome da inscrição ("Porsche 911 GT3 R" vira "Equipe #90:WEC") e volta depois; o app trata como troca de carro: apaga voltas e referências do coach, abre outro relatório, zera alertas e histórico da conversa, e separa recorde e consumo em duas pastas → corrigido em src/telemetry/lmu_client.py, o modelo só vem da telemetria e vale até desconectar
  - [importa] src/telemetry/lmu_client.py:487: carro na garagem entra em state.relative com a distância da vaga (rejoin e carro ao lado já o excluem); em treino com o pelotão na garagem, passar pela reta dos boxes enche o Relativo de carros parados com gap perto de 0 e empurra para fora os que estão na pista. No iRacing quem está fora do mundo não entra → corrigido em src/telemetry/lmu_client.py, garagem fora do Relativo
  - [importa] src/actions/command_router.py:1979: no LMU, "box nesta volta" responde "Entendido, box nesta volta. Nada marcado no box agora.", mesmo com serviços marcados no menu do jogo, porque o plano não é lido (o LMU não tem pit.plan); é informação falsa na hora da parada → corrigido em src/actions/spoken.py, diz que o LMU não informa o plano
  - [importa] src/actions/spoken.py:34: a recusa já tem 2 frases; "coloca 30 litros e abre o radar" responde com 3 e, com chat no mesmo pedido, com 4, contra box/resposta-em-duas-frases (máximo 2: confirmação e problemas) → corrigido em src/actions/spoken.py, cada recusa é uma frase
  - [menor] src/telemetry/lmu_client.py:372: pontuação atrasada mais de 0,5 s desliga a extrapolação em vez de limitá-la; a 70 m/s a posição volta 34 m de uma vez (0,49 s dá 3034 m, 0,52 s dá 3000 m). O contrato pede avançar por até 0,5 s → corrigido em src/telemetry/lmu_client.py, a estimativa é limitada a 0,5 s
  - [menor] src/telemetry/lmu_client.py:209: depois de cair por relógio parado, connect() reabre a memória e a mantém aberta enquanto a fotografia for a mesma; se o jogo fechar nesse estado, o Apex segura o LMU_Data vivo, e reabrir o jogo sem "Enable Plugins" nunca mostra o aviso. No menu (linha 236) ela já é solta → corrigido em src/telemetry/lmu_client.py, a fotografia parada é solta
  - [menor] src/telemetry/lmu_client.py:421: nome do piloto vazio por uma leitura e de volta ao mesmo nome conta uma troca de piloto (A, "", A dá driver_swaps 1), porque track.driver guarda o nome vazio → corrigido em src/telemetry/lmu_client.py, nome vazio não conta
- Decidido sem o usuário: telemetria/leitor-lmu, telemetria/lmu-parado, telemetria/lmu-calculados
