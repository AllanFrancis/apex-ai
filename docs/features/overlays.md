# Feature: overlays

**Keywords:** overlay, sobreposição, monitor 1, click-through, travar, posição, escala, opacidade, standings, relative, spotter, rejoin, inputs, radar, pit lane, delta, gap, combustível, mapa, orbe, OBS, transmissão, preview
**Arquivos principais:** src/ui/overlay_host.py, src/ui/desktop/overlays.py, src/ui/desktop/extra_overlays.py, src/ui/desktop/bo2_widgets.py, src/ui/desktop/radar_widget.py, src/ui/desktop/inputs_widget.py, src/ui/desktop/track_map_widget.py, src/ui/desktop/flags.py, src/obs/**, obs/**, tests/test_obs_server.py, tests/test_overlays_v2_and_tray.py, tests/test_radar_overlay.py, tests/test_py314_gc_crash_fix.py
**Resumo:** Tudo o que é desenhado sobre o jogo (11 janelas transparentes em processo Qt próprio) ou na transmissão (11 páginas servidas ao OBS por um servidor local).

## Regras vigentes

- **travado-ignora-mouse** — Travado, o overlay deixa o clique passar para o jogo e não pode ser arrastado; destravado, mostra borda e etiqueta e aceita arraste. Nos dois casos fica sempre no topo e não recebe foco.
- **visivel-so-quando-serve** — Travado, overlay ligado só aparece com a telemetria conectada. Standings, Relative e Apex AI aparecem também fora da pista; os outros exigem o piloto na pista, exceto a Pit Lane Bar, que aparece só no pit road ou no box.
- **destravado-mostra-tudo-ligado** — Destravado, todo overlay ligado aparece mesmo sem o jogo, para ser posicionado. Spotter, radar, pit lane, delta, gap, combustível, mapa e Apex AI usam dados de exemplo quando faltam os reais; Standings, Relative e Inputs não têm exemplo.
- **host-sob-demanda** — Na interface v2, o processo dos overlays só existe com algum dos 11 overlays ligado e o jogo conectado, ou com os overlays destravados. Desligar todos o encerra na hora; perder a conexão, depois de 15 s. Se ele cair enquanto é necessário, é relançado em cerca de 1 s. (SPEC-20261231-1427)
- **host-nao-fica-orfao** — O processo dos overlays se encerra se o app principal morrer, se ficar mais de 3 s sem mensagem do WebSocket ou se não conectar em 8 s.
- **posicao-salva-ao-soltar** — A posição vai para as configurações quando o piloto solta o mouse, sem aviso no feed e sem disparar os callbacks de overlay.
- **fora-da-tela-volta-ao-padrao** — Overlay sem posição, ou com menos de 40 × 40 px visíveis em algum monitor, abre na posição padrão do monitor principal. Esse ajuste não é gravado; a posição salva só muda com arraste ou reset.
- **reset-de-posicoes** — O reset devolve os 11 overlays à posição e ao tamanho padrão no monitor principal, com escala 1,0 e opacidade 0,95. Não muda quais estão ligados nem a trava. Cada pedido vale uma vez: reiniciar o processo dos overlays não o repete, e pedido feito com ele fechado é cumprido quando ele abrir. (SPEC-20261231-1427)
- **limites-da-personalizacao** — Escala de 0,75 a 1,50; opacidade de 0,35 a 1,0; Standings de 6 a 20 linhas; Relative de 2 a 6 carros de cada lado. Valor fora disso é puxado para o limite.
- **radar-tem-opacidade-propria** — A opacidade geral vale para todos, exceto o radar, que usa a dele (padrão 0,80, mínimo 0,25).
- **altura-calculada** — A altura de Standings e Relative vem do número de linhas, e a do Apex AI, do cartão aberto (90 px sem cartão); o `h` salvo desses três é ignorado. Nos outros vale o `h` salvo.
- **radar-de-proximidade** — O radar mostra carros a até 1,2 s, no máximo os 4 mais próximos, sem contar quem está no pit ou rebocado: vermelho abaixo de 0,20 s, âmbar até 0,50 s, branco acima. O aviso lateral da SDK tem prioridade e desconta da lista o carro que já está ao lado (até 0,35 s), para não desenhá-lo duas vezes.
- **standings-multiclasse** — Com mais de uma classe, o Standings agrupa por classe e garante, nesta ordem e até o limite de linhas, o piloto, o líder de cada classe e o top 3 das outras. No overlay nativo, o resto é preenchido ao redor do piloto. Com uma classe só, o nativo e o do OBS mostram o top 3 e a janela em volta do piloto. (SPEC-20261231-1427)
- **gap-frente-e-tras** — O gap usa o carro mais próximo na pista, não o da posição. Abaixo de 1 s o cartão fica âmbar. No overlay nativo, a tendência compara os últimos 4 s e só aparece com 0,8 s de histórico e variação de 0,05 s.
- **pit-lane-excesso** — A Pit Lane Bar acusa excesso acima de 2 km/h do limite. Sem limite informado pela pista, assume 60 km/h.
- **cartoes-de-contexto** — O overlay Apex AI abre cartões (grid, combustível, pneus, mapa, clima, box) conforme palavras da conversa só se `show_context_cards` estiver ligado, e os fecha 14 s depois da última fala. No OBS, `?cards=1` ou `?cards=0` na URL vale mais que a configuração.
- **obs-so-local-e-desligado** — O servidor do OBS vem desligado, escuta só em 127.0.0.1 (porta padrão 4747) e responde com CORS liberado. Arquivos fora das pastas de logos, fontes e volantes dão 404.
- **obs-some-ao-fechar** — As páginas do OBS se escondem quando o servidor para ou a telemetria cai e voltam sozinhas quando ele retorna. Ao parar com cliente ativo nos últimos 2 s, o servidor espera 0,28 s respondendo "desconectado" para elas sumirem antes.
- **obs-preview-nao-cobre-o-real** — O preview (`?preview=1` ou o botão do app) troca a telemetria por dados de exemplo só quando o jogo está desconectado; o botão não é gravado nas configurações.
- **modo-economia-desliga-tudo** — O modo economia desliga os 11 overlays e o OBS e guarda o que estava ligado; ao sair dele, restaura esse estado.
- **trafego-na-saida-do-box** — As telas Pit Wall, Grid & Mapa e Foco e o cartão de mapa do Apex AI mostram tráfego quando a projeção de saída do box diz "TRÁFEGO", e ar limpo quando não diz. (SPEC-20261231-1427)
- **obs-chuva-real** — O cartão de clima do OBS mostra a precipitação informada pelo simulador. (SPEC-20261231-1427)
- **margem-de-combustivel** — Em corrida, a margem de combustível dos overlays, do OBS e das telas é a do cálculo de combustível até o fim, que vale também para corrida por tempo; fora de corrida, é a autonomia menos as voltas da sessão, e sem limite de voltas aparece "--" (suposto). (SPEC-20261231-1427)
- **tempo-restante-no-overlay** — O overlay nativo recebe o tempo restante da sessão e os dados da corrida que o cálculo de combustível usa; o relógio do Standings mostra esse tempo. (SPEC-20261231-1427)
- **linhas-em-escala-baixa** — Standings e Relative mostram o número de linhas configurado em qualquer escala de 0,75 a 1,5, e no multiclasse a classe do piloto é desenhada antes de qualquer corte. (SPEC-20261231-1522)
- **cartao-mapa-sem-fora-do-mundo** — O mapa do cartão Apex AI não desenha carro fora do mundo nem rebocado. (SPEC-20261231-1522)

## Decisões arquiteturais ativas

- **overlays-em-processo-qt-separado** — Na interface v2 os overlays são janelas Qt em outro processo, alimentado pelo WebSocket do app e devolvendo posições por `PATCH /api/settings`; ele sobe sob demanda para poupar RAM. Trade-off: só chega ao overlay o que o payload transporta. A interface legada usa o mesmo `OverlayManager` dentro do próprio processo.
- **so-a-thread-qt-mexe-no-estado** — A thread do WebSocket só guarda a última mensagem de cada tipo; um timer de 33 ms na thread Qt a aplica. Um teste impede aplicar o estado na thread de rede. Trade-off: mensagem intermediária se perde.
- **html-do-obs-gerado** — As páginas saem das funções `_html_*` de `src/obs/overlay_server.py` e são gravadas em `obs/` quando o servidor inicia. O OBS usa o arquivo local, que se reconecta sozinho sem atualizar o cache.
- **gc-na-thread-qt** — No CPython 3.14.0 a 3.14.4, o processo dos overlays desliga o GC automático e coleta a cada 2,5 s na thread Qt, porque o GC incremental dessas versões derruba o Qt durante o desenho.
- **obs-com-requisicoes-em-serie** — Cada página espera a resposta antes de pedir de novo, com timeout, em vez de `setInterval`; assim não acumula requisições se o app travar.
- **reset-com-confirmacao** — o app só para de anunciar um reset quando o processo dos overlays confirma as posições novas (`_overlays_reset_done`); se a confirmação se perder, o reset se repete na próxima abertura. (SPEC-20261231-1427)
- **overlay-flutuante-sem-piso-de-escala** — o piso 0,88/0,90 e o modo estreito valem só para o painel compacto da janela antiga; o overlay flutuante encolhe até 0,50. No multiclasse os cabeçalhos de classe consomem linhas, então aparecem menos que o configurado, mas o piloto sempre aparece. (SPEC-20261231-1522)

## Gotchas

- **campo-novo-em-tres-pontos** — Campo novo de `RaceState` não chega ao overlay sozinho: precisa entrar no payload de `src/ui/web_bridge.py` e em `apply_bridge_messages_to_state`. O OBS tem outro serializador, `serialize_obs_state`. Teste que usa o `OverlayManager` direto não percebe a falta.
- **ids-repetidos** — Overlay novo entra em várias listas: `DEFAULT_OVERLAY_CONFIG` e `windows` em `overlays.py`, `_ALL_OVERLAY_IDS` em `main.py`, `OVERLAY_IDS` em `desktop_v2.py`, `command_router.py`, `OverlaysObsView.tsx` e, no OBS, `OBS_OVERLAY_SPECS` e `_OVERLAY_RENDERERS`.
- **spotter-tem-dois-nomes** — O mesmo overlay é `spotter_rejoin` no Monitor 1 e `spotter` no OBS.
- **desenho-duplicado-em-js** — Radar, multiclasse, bandeiras, mapa e detecção de cartão existem em Python e, de novo, no JavaScript do OBS. Mudar um não muda o outro.
- **nao-editar-obs-html** — Editar `obs/*.html` à mão se perde no próximo início do servidor. Rodando do código-fonte, a pasta gravada é a do repositório: porta diferente de 4747 deixa os arquivos versionados modificados.
- **trocar-porta-exige-recarregar** — A porta fica escrita dentro da página local. Trocada a porta, os arquivos são regravados, mas a fonte já aberta no OBS segue na antiga até recarregar.
- **config-comparada-antes-de-aplicar** — O host só reaplica a configuração quando o JSON dela muda. Reaplicar a cada mensagem devolveria à posição salva a janela que está sendo arrastada.
- **padrao-do-yaml-vence** — `config/settings.default.yaml` já traz Standings, Relative e Inputs ligados. As posições do Relative e do Inputs não cabem em tela 1920 × 1080; ali quem os traz de volta é a regra de fora da tela. O `DEFAULT_OVERLAY_CONFIG` só cobre o que falta no YAML.
- **margem-em-um-lugar-so** — a margem mostrada sai de `display_fuel_margin_laps`, em `state.py`, e o OBS recebe o número pronto; o overlay nativo a recalcula e por isso precisa de todos os campos da corrida que o cálculo usa no payload. (SPEC-20261231-1427)
- **obs-html-e-gerado** — `OBSOverlayServer.start()` regrava os `obs/*.html` versionados quando roda do código-fonte; teste ou experimento que suba o servidor sem `local_dir` temporário suja o repositório. (SPEC-20261231-1522)

## Alternativas consideradas e rejeitadas
