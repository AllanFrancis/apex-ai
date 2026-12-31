# Feature: telemetria

**Keywords:** telemetria, iracing, sdk, irsdk, racestate, combustível, consumo, volta, recorde, grid, posição, gap, bandeirada, coach, curva, mapa, irating, sof, sessão, histórico, mock, simulado
**Arquivos principais:** src/telemetry/**, tests/test_live_positions_and_gaps.py, tests/test_grid_antes_da_largada.py, tests/test_ultima_volta_recorde_coach_consumo.py, tests/test_irating_and_rejoin.py, tests/test_track_map_and_pit_ghost.py
**Resumo:** Lê a SDK do iRacing (ou o simulador interno), monta o `RaceState` que o resto do app consome e guarda o histórico de voltas por carro, pista e ambiente.

## Regras vigentes

- **consumo-volta-valida** — Só entra na média ao vivo a volta acompanhada desde a linha (até 2% da pista) que gastou entre 0,05 e 25 L, sem nenhum instante de pit road, box ou caution, nem de aquecimento, volta de apresentação, bandeirada ou resfriamento (`SessionState` 2, 3, 5 e 6). Abrir o app ou trocar de sessão no meio da volta descarta o consumo dela. Sair da pista não invalida o consumo. (SPEC-20261231-1400)
- **consumo-media** — A média ao vivo usa as últimas 5 voltas válidas (`fuel_avg_window_laps`); a partir de 3, descarta as que gastaram menos de 72% da mediana.
- **consumo-inicial** — Até a primeira volta válida, vale a média da sessão anterior do mesmo evento; sem ela, a mediana das últimas 5 sessões salvas do carro na pista, do mesmo ambiente se houver, senão de qualquer um. O estado marca essa média como histórica (`avg_is_historical`).
- **combustivel-ate-o-fim** — As voltas restantes vêm do limite de voltas da corrida ou, quando ela é por tempo, do ritmo do líder geral; com os dois limites, vale o que acabar primeiro, e o tempo só entra depois da largada e enquanto for maior que 0. Na corrida por tempo, o piloto que está mais de 1% da pista à frente do líder na fração da volta cruza a linha antes dele e por isso dá uma volta a mais até a bandeirada (suposto). "Chega ao fim" exige 0,15 volta de folga; o reabastecimento soma 0,8 volta (quem chama pode mudar) e não passa do tanque permitido na sessão. (SPEC-20261231-1514)
- **grid-antes-da-largada** — Em corrida, enquanto a posição oficial é 0, a tabela segue o grid de `QualifyResultsInfo`; quem não está nele vem depois, por melhor volta e número do carro. As posições ganhas ou perdidas contam desse grid. Fora de corrida o grid é ignorado.
- **posicao-ao-vivo** — Em corrida, com `SessionState` 4 ou 5, a ordem é calculada pelo progresso na pista, sem esperar a linha; quem já recebeu a bandeirada fica na posição oficial. Carro que já estava fora do mundo quando a bandeirada saiu (abandono, desconexão) não conta como quem terminou e fica atrás de quem ainda corre. Nos outros estados e tipos de sessão vale a posição oficial da SDK. (SPEC-20261231-1514)
- **sinal-do-gap** — `gap_to_player_sec` positivo é carro à frente; negativo, atrás. Em corrida multiclasse, líder, intervalo e rivais da frente e de trás são da mesma classe. Fora de corrida, os gaps da tabela são diferença entre melhores voltas, não distância na pista.
- **ultima-volta-apos-bandeirada** — A bandeirada sai quando o líder cruza, então a volta em andamento segue gravada até o piloto cruzar a linha; a de resfriamento não é gravada. Se houver salto de posição na pista (guincho, box), a volta é descartada. A posição final guarda o último valor acima de 0, e o resultado é regravado quando muda, no máximo a cada 2 s.
- **volta-limpa** — Volta limpa cobre a pista inteira, sem pit, sem saída de pista e sem salto de posição (mais de 2% para trás ou 8% para a frente). Com 2 voltas limpas ou mais, tempo abaixo de 65% da mediana delas também a invalida. Só volta limpa entra em recorde e ritmo médio do histórico.
- **recorde** — O recorde é o menor tempo entre a melhor volta da sessão ao vivo e as sessões salvas do carro naquele traçado, em qualquer ambiente, inclusive as que já saíram da lista das 100 guardadas. O arquivo da sessão em andamento fica fora do "recorde anterior". No modo simulado, sessões salvas não contam. (SPEC-20261231-1405)
- **historico-separado** — O histórico é por carro, pista e traçado, com estatísticas próprias para online oficial, online não oficial e offline. Oficial exige `SubSessionID` maior que 0 e `Official` igual a 1. Sessão simulada vai para `cache/mock_sessions`, nunca para o histórico real. (SPEC-20261231-1405)
- **sessao-nova** — Trocar carro, pista, tipo de sessão ou subsessão começa arquivo e lista de voltas novos, mesmo que o log do rádio seja pedido antes da primeira leitura da sessão nova. A troca de sessão dentro do mesmo evento (`SessionNum`) zera também as voltas recentes, o consumo da última volta e o stint dos rivais. As curvas aprendidas só se perdem ao trocar carro ou pista, ou ao desconectar. (SPEC-20261231-1514)
- **coach-referencia** — O padrão de cada curva é a mediana das últimas 5 passagens sem saída de pista. Ficam fora a volta 1 da corrida e a passagem mais de 35% mais lenta que a melhor da curva.
- **coach-aviso** — O coach só fala com 2 passagens de referência ou mais, a cada 50 s no mínimo e nunca da mesma curva duas vezes seguidas; volta 1, bandeira amarela e caution o calam. Anuncia ganho de 0,30 a 1,5 s (ou desde 0,15 s, se a saída foi 6 km/h mais rápida) e perda de 0,48 a 3 s, exceto perda com o rival da frente a menos de 1 s.
- **sdk-congelada** — `SessionTick` parado por 2 s conta como simulador fechado: desconecta e zera o que foi acumulado na sessão. A nova tentativa de conexão respeita 2 s de intervalo.
- **mapa-da-pista** — O traçado real é gravado ao cobrir 98,5% de uma volta contínua, fica em disco e substitui o desenho pronto; depois disso não é regravado. Mapa antigo, gravado sem saber o traçado, só serve de desenho provisório até a primeira volta completa em cada um. Entrar no pit ou sair do carro descarta a gravação parcial. O modo simulado nunca grava mapa. (SPEC-20261231-1405)
- **perda-no-box** — A projeção de saída do box usa 24 s de perda até medir uma parada real, já descontado o tempo de pista. Só vale medida entre 10 e 90 s, de quem entrou no pit road andando; ela se perde ao fechar o app.
- **modo-economia** — No Modo Economia a leitura cai para no máximo 30 Hz e nenhuma volta é gravada: não há coach, recorde novo nem histórico de consumo. Mapa e perda no box continuam sendo medidos.
- **irating-por-classe** — O ganho ou perda estimado de iRating é calculado dentro de cada classe, pela posição ao vivo, e o SOF é o da classe do piloto. Piloto sem iRating fica fora das duas contas.
- **modo-auto** — `auto` tenta o iRacing uma vez, na abertura; se falhar, fica no modo simulado até fechar o app. O modo `iracing` espera o simulador e nunca cai no simulado.
- **consumo-salvo-sem-caution** — No consumo salvo da sessão também não entra volta com caution, aquecimento ou apresentação, nem a que começou a ser gravada depois de 2% da pista; a volta segue no relatório, sem consumo. A última volta, feita já com a bandeirada, conta. (SPEC-20261231-1400)
- **pista-com-tracado** — O nome da pista leva o traçado, "<pista> · <traçado>" (`TrackDisplayName` e `TrackConfigName`); pista sem traçado fica só com o nome. Recorde, consumo salvo, perda no box e mapa seguem esse nome, então cada traçado tem os seus. (SPEC-20261231-1405)
- **historico-antigo-herdado** — O histórico gravado antes de o app ler o traçado passa inteiro, carro por carro, para o primeiro traçado daquela pista em que o piloto entrar com o carro; o que já foi gravado sabendo o traçado, mesmo em pista sem traçado, nunca é herdado. (SPEC-20261231-1405)
- **leitura-sobrevive-a-erro** — Erro inesperado no ciclo de telemetria não encerra a leitura do simulador. Erro no mapa, na troca de sessão, no Auto-Fuel, no coach ou nos alertas afeta só aquela etapa naquela leitura; erro na própria leitura é tentado de novo em 1 s e, a partir da 3ª falha seguida, vale como simulador desconectado (suposto). (SPEC-20261231-1436)
- **erro-repetido-avisa-pouco** — O mesmo erro da mesma etapa do ciclo de telemetria só é registrado e avisado de novo depois de 5 minutos (suposto). (SPEC-20261231-1436)
- **parada-so-depois-da-pista** — Estar na vaga do box só conta como parada depois de o carro ter estado fora do pit road naquela sessão; entrar no carro na garagem não conta (suposto). (SPEC-20261231-1514)
- **relatorio-gravado-inteiro** — O relatório da sessão é escrito num arquivo temporário e trocado de uma vez, como o `profile.json`; fechar o app no meio da gravação não deixa o arquivo pela metade. (SPEC-20261231-1514)

## Decisões arquiteturais ativas

- **somente-sdk-oficial** — A leitura usa só a memória compartilhada oficial, pelo `pyirsdk`, sem ler memória privada nem injetar no processo.
- **comparacao-pronta-para-ia** — A comparação entre última volta e recorde é calculada em `get_lap_comparison`, e a IA só narra. Comparando sozinha, ela chamou de recorde um tempo mais lento.
- **posicao-calculada-no-app** — A ordem em corrida é calculada porque `CarIdxPosition` e `CarIdxF2Time` ficam congelados até a linha de chegada. Trade-off: exige proteção contra oscilação de um tick na linha (`compute_live_race_progress`).
- **gap-por-tempo-estimado** — Os gaps usam `CarIdxEstTime` e só caem para a distância quando ele falta. Em curva lenta, a distância na pista erra o tempo.
- **marca-de-volta-parcial** — Volta parcial é a vista pela primeira vez depois de 2% da pista (`LAP_START_MAX_PCT`), porque a SDK só entrega alguns ticks junto à linha; o preço é um erro de até 2% no consumo dessa volta. (SPEC-20261231-1400)
- **relogio-so-depois-da-largada** — O tempo restante só encurta corrida com limite de voltas em `SessionState` 4, porque antes disso não se sabe se o relógio conta a espera da largada; errar ali faria o Auto-Fuel largar com pouco combustível. (SPEC-20261231-1400)
- **tracado-no-nome-da-pista** — O traçado entra no próprio `track_name`, separado por " · ", em vez de um campo novo; assim tudo o que já separa por pista separa por traçado, e o preço é um nome mais longo nas telas. (SPEC-20261231-1405)
- **heranca-do-historico** — O usuário escolheu passar o histórico antigo ao primeiro traçado rodado em vez de começar do zero; se ele já misturava dois traçados, a mistura fica nesse primeiro. (SPEC-20261231-1405)
- **mapa-antigo-provisorio** — O mapa antigo não é herdado como o histórico porque nunca seria regravado; ele vale de desenho até a primeira volta completa, que custa só um minuto ao piloto. (SPEC-20261231-1405)
- **ciclo-em-etapas** — `_telemetry_tick` roda mapa, sessão, Auto-Fuel, coach e alertas como etapas isoladas; etapa nova entra por `_run_stage`, e o que vale por sessão, em `_reset_session_memory`. (SPEC-20261231-1436)
- **folga-do-lider** — a volta a mais só entra com o piloto mais de 1% da pista à frente do líder (`LEADER_AHEAD_MIN_PCT`), para o próprio líder não ganhar uma volta por ruído de leitura; quem anda colado à frente do líder perde a conta por esse 1%. (SPEC-20261231-1514)
- **terminou-quem-foi-visto** — carro fora do mundo só conta como quem terminou se foi visto no mundo ou com a bandeirada depois de `SessionState` 5; abrir o app com a corrida já encerrada deixa quem já saiu atrás dos que ainda estão na pista. (SPEC-20261231-1514)

## Gotchas

- **yaml-so-atualiza-se-pedido** — O `pyirsdk` só percebe que uma seção do YAML mudou quando ela é pedida de novo. Por isso `DriverInfo` e o grid são relidos quando `session_info_update` muda; sem isso, grid e pilotos atrasados não aparecem.
- **sessao-muda-sem-driverinfo** — O servidor passa de treino para corrida sem mudar a versão de `DriverInfo`; a troca é detectada por `SessionNum`.
- **relogio-antes-do-contador** — `LapCurrentLapTime` pode zerar 1 ou 2 ticks antes de `Lap` subir, ou continuar com o tempo da volta anterior. Relógio voltando perto da linha não é tratado como reset.
- **volta-travada-em-zero** — Em algumas sessões (ex.: Lone Qualify) a SDK mantém `Lap` em 0; a volta é contada pela passagem de mais de 85% para menos de 15% da pista.
- **posicao-zero-no-fim** — Depois da bandeirada a SDK pode zerar a posição do piloto.
- **pneu-so-apos-o-box** — Temperatura e desgaste de pneu só atualizam depois de uma parada; não são leitura ao vivo.
- **embreagem-invertida** — Na SDK, `Clutch` 1,0 é pedal solto; o `RaceState` inverte, e 1,0 é pressionado.
- **falha-ao-salvar-e-silenciosa** — Erro ao gravar o relatório da sessão ou o mapa é engolido sem log.
- **tempo-esgotado-com-dois-limites** — Quando o tempo chega a 0 numa corrida com os dois limites, a conta volta ao limite de voltas, porque 0 pode ser só ausência de limite de tempo; na última volta a autonomia pode parecer menor que o necessário. (SPEC-20261231-1400)
- **sessoes-salvas-com-caution** — Sessões gravadas antes desta mudança seguem com caution na média salva; elas saem da conta conforme entram cinco sessões novas do mesmo carro e pista. (SPEC-20261231-1400)
- **marca-layout** — A chave `layout` em `profile.json` e no arquivo do mapa, mesmo vazia, diz que ele foi gravado sabendo o traçado; sem ela o app o trata como antigo e o entrega a outro traçado. (SPEC-20261231-1405)
- **tracado-nao-visto-na-sdk** — Os arquivos salvos mostram que `TrackDisplayName` não traz o traçado, mas o texto real de `TrackConfigName` ainda não foi conferido com o simulador aberto. (SPEC-20261231-1405)
- **identidade-da-sessao-num-lugar-so** — `ensure_session_files` e `record_frame` passam por `_sync_session_identity`; gravar carro, pista ou tipo de sessão fora dela esconde a troca e mistura voltas de duas sessões. (SPEC-20261231-1514)

## Alternativas consideradas e rejeitadas

- **bandeirada-por-carro** — exigir a marca 0x0001 de cada carro para considerá-lo terminado foi descartado, porque não se sabe se a SDK mantém a marca depois que o carro sai do mundo. (SPEC-20261231-1514)
