**Programa:** suporte-ao-lmu
**Ordem:** 3
**Depende de:** lmu-2-configuracoes-jogo

O que é: o app passa a ler o Le Mans Ultimate pela memória compartilhada nativa do jogo e a montar o mesmo RaceState que o resto do app já consome; entram o modo simulado do LMU, o histórico separado por jogo e a recusa falada dos comandos de box. É a fase em que o LMU aparece para o piloto.

Pedido do usuário (01/01/2027): "O LMU tem um SDK e eu quero que a integração use esse SDK." e "com o simulador, só a leitura pela SDK oficial e os comandos que ela oferece. Nada de ler a memória do processo, injetar DLL ou automatizar a pilotagem." Sobre as perguntas do plano: "aceito as recomendações e decida por mim."

Áreas: telemetria, box, distribuicao. Porte provável: G (módulo novo).

Contexto do programa, fontes e decisões: docs/programs/suporte-ao-lmu.md.

O SDK (conferido em 01/01/2027 no cabeçalho que vem na instalação do jogo, v1.5.0.2, e em TinyPedal/pyLMUSharedMemory):
- o jogo publica um mapeamento nomeado "LMU_Data", desde a v1.2 (09/12/2025). Cabeçalhos em Support\SharedMemoryInterface\ da instalação: SharedMemoryInterface.hpp, InternalsPlugin.hpp, PluginObjects.hpp.
- eventos "LMU_Data_HoldEvent" e "LMU_Data_DataEvent"; trava em "LMU_SharedMemoryLockData" e "LMU_SharedMemoryLockEvent". A biblioteca Python e espelhos de julho de 2026 citam um evento antigo, "LMU_Data_Event".
- só existe estrutura de saída (SharedMemoryObjectOut: generic, paths, scoring, telemetry); 104 carros; structs internos com pack 4.
- frequência: scoring "approximately five times per second" (InternalsPlugin.hpp:942); telemetria a 100 Hz pelo comentário de "Plugin Mask" no Settings.JSON do jogo.
- exige "Enable Plugins" ligado no jogo (Settings, Gameplay), com efeito depois de reiniciar o jogo (relato de terceiros; a chave "Enable external plugins" existe no Settings.JSON).
- o cabeçalho oficial não pode ser redistribuído ("Redistribution or modification of this header is not permitted"). Decisão: copiar para o repositório as declarações em ctypes de TinyPedal/pyLMUSharedMemory (MIT, "Copyright (c) 2021 Tony Whitley / 2025 Xiang"), com a licença e o crédito. Nenhuma dependência nova de pip: só mmap e ctypes.
- executável do jogo: "Le Mans Ultimate.exe".

Hoje (visto no código):
- contrato do leitor: is_connected, connect(), disconnect(), read_state() (src/telemetry/base.py:8-26). Fora do contrato o app usa raw_sdk (iracing_client.py:220-223) e fuel_history_lookup (iracing_client.py:205, ligado em main.py:442-443).
- os enums de state.py copiam a numeração do irsdk: TrackSurface (state.py:10), TrackWetness (state.py:40), session_state cru com números 2 a 6 usados em auto_fuel.py:153, rules/engine.py:202, lap_analyzer.py:91/282/288, state.py:703/714, overlay_host.py:191, web_bridge.py:568. car_left_right é o enum 0 a 6 do irsdk (state.py:265).
- multiclasse já existe (car_class_id/name/color, class_position: state.py:202-211). Não existem: energia virtual, composto por roda, desgaste e temperatura de pneu ao vivo, piloto ao volante, estado de FCY, limites de pista, danos.
- armadilha: com um cliente que não seja IRacingClient, _send_pit_command cai no ramo simulado, devolve sent_to_sim=False e o roteador confirma "Fechado: 40 litros" assim mesmo (src/actions/pit_controller.py:174-190; command_router só confere o registro no chat livre, :1898).
- histórico: data/sessions/<carro>/<pista>/profile.json e subpastas de ambiente (src/telemetry/session_store.py:61-85, 136-152); mapas em cache/track_maps/<pista>.json (src/telemetry/track_map.py:319, 403-419). A chave é carro + pista, sem jogo; a raiz é escolhida em _root_for (session_store.py:81-82) e injetada em main.py:432-435 e 507.
- o simulado é classe única GT3 em Interlagos, com pista, carro, tempo e consumo como parâmetros e rivais, classe e licenças fixos (src/telemetry/mock_client.py:73-90, 255-257).
- os testes são todos sintéticos: 51 arquivos montam RaceState direto; não há gravação de telemetria em arquivo. tests/conftest.py não bloqueia localhost nem mapeamento nomeado (_is_local, linhas 51-59).

Regras propostas:
- um leitor do LMU no mesmo contrato do leitor do iRacing, escolhido pelo jogo ativo.
- abrir o mapeamento só por OpenFileMapping (falha se o jogo não o publicou); nunca por mmap.mmap com nome, que cria o mapeamento. Conectado = mapeamento aberto e gameVersion diferente de zero.
- ao conectar, conferir a versão do jogo e a sanidade do que foi lido (número de carros até 104, nome de pista legível). Versão não reconhecida: não conecta e avisa que o LMU é mais novo que o Apex.
- leitura consistente sem segurar a trava do jogo (suposto: copiar e validar, como faz a biblioteca Python); decidir na abertura se vale seguir o protocolo do exemplo oficial.
- os enums de state.py passam a ser os do Apex, com a numeração atual; o leitor do LMU traduz para eles.
- conversões no leitor: velocidade de mLocalVel (m/s) para km/h; temperatura de pneu de Kelvin para Celsius; mBrakeTemp tratado como Kelvin na prática (conferir com o jogo); lap_dist_pct = mLapDist dividido pelo comprimento da pista; tempo restante = mEndET menos mCurrentET; mMaxLaps no valor máximo = sem limite de voltas; mSession 0 teste, 1-4 treino, 5-8 qualificação, 9 warmup, 10-13 corrida; mGamePhase 5 verde, 6 FCY ou safety car, 8 sessão encerrada; mSectorFlag 1 = amarela e 11 = limpo; mFlag 6 = azul; umidade da pista por faixas de mAvgPathWetness; chuva = mRaining vezes 100; freio dianteiro = 1 menos mRearBrakeBias.
- calculados no leitor: posição na classe (por mVehicleClass), cor da classe (tabela fixa), car_left_right (da posição mPos e da orientação mOri dos carros próximos), rejoin (mPathLateral, mTrackEdge, mLapDist), consumo médio e voltas restantes (igual ao iRacing).
- campos novos e opcionais no RaceState: jogo, energia virtual (nível, média por volta, voltas restantes), composto, desgaste e temperatura por roda ao vivo, piloto ao volante por carro (mDriverName e mSteamID), estado de FCY, pontos de limite de pista e punições (mTrackLimitsSteps, mNumPenalties), danos (mDentSeverity, mDetached).
- o que não existe no LMU fica vazio e a capacidade diz que não existe: iRating, SOF, licença, país, incidentes e limite, fast repair, autofuel do jogo, plano de box marcado, limite de velocidade do box, reparo restante, bandeiras branca e preta, delta para a volta ótima.
- com o jogo aberto e sem o mapeamento, a tela diz para ligar "Enable Plugins" e reiniciar o jogo.
- histórico e mapas com raiz por jogo: o iRacing fica onde está; o LMU ganha raízes próprias (exemplo: data/sessions_lmu, cache/track_maps_lmu). Nada é movido. O relatório e o profile gravam o jogo; ausente = iRacing.
- o controlador de box passa a ter um backend por jogo no mesmo objeto. No LMU todo comando de box é recusado com fala, pelo caminho de erro que já existe (box/erro-diz-o-que-fazer); nunca mais "Fechado" sem envio.
- o simulado ganha um perfil do LMU: multiclasse, energia virtual, FCY, composto por roda e troca de piloto.
- dados de teste: fotografias do LMU_Data montadas a partir das estruturas, e um comando de gravação para capturar sessões reais. Gravações reais só de sessão offline contra IA, com mSteamID e nomes zerados (o repositório é público).
- tests/conftest.py passa a bloquear também a abertura de "LMU_Data" e a porta 6397.

Regras existentes que esta fase toca: telemetria/recorde e telemetria/perda-no-box (chave passa a incluir o jogo), telemetria/consumo-volta-valida, consumo-inicial, combustivel-ate-o-fim, grid-antes-da-largada, posicao-ao-vivo, ultima-volta-apos-bandeirada, historico-separado, sessao-nova, sdk-congelada, mapa-da-pista, mapa-em-coordenada-de-tela, pista-com-tracado, desgaste-num-campo-so, rejoin-so-carro-no-mundo; box/ia-lista-fechada e as demais de box que dependem de comando (recusa no LMU); distribuicao/codigos-do-preflight.

Como se prova:
- cada fotografia de teste vira o RaceState esperado, campo a campo, inclusive unidades.
- leitor com versão desconhecida ou dado sem sanidade não conecta.
- pedido de box no LMU responde com a recusa e não registra envio.
- uma volta gravada no LMU não altera recorde, consumo nem mapa do iRacing na mesma pista.
- sessão real offline no LMU mostra posição, voltas, combustível e energia coerentes com o jogo (conferência manual, specctl prove).
- o iRacing, real e simulado, segue igual.

Não confirmado, a apurar com o jogo aberto:
- se combustível e desgaste dos adversários chegam no modo online.
- unidade de mVirtualEnergy (a biblioteca diz fração) e de mSoC.
- taxa real da telemetria.
- número do carro (não vi campo).
- eixos de mPos e mOri em relação à convenção do mapa (overlays/mapa-mesma-orientacao fixa MAP_FLIP_Y pela convenção do iRacing).
- vento relatado sempre zero; mInPits impreciso para carros remotos; energia virtual zero em classes que não a usam.

Cuidados:
- nada de DLL no jogo, plugin de terceiros ou leitura da memória do processo. O plugin rF2 de terceiros está descartado.
- a API HTTP local do jogo não entra nesta fase (ver lmu-8).
- o layout das estruturas mudou na v1.3 e na v1.5 e não há constante de versão no cabeçalho.
- src/ui/overlay_host.py é um segundo produtor de RaceState (remonta do quadro da ponte) e precisa dos campos novos.
