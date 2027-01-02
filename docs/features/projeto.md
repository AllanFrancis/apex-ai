# Feature: projeto

**Keywords:** geral, arquitetura, fluxo, convenção, racestate, configurações, privacidade
**Arquivos principais:** src/main.py, src/telemetry/state.py, config/settings.default.yaml, tests/conftest.py
**Resumo:** O que vale em qualquer mudança do Apex AI e os caminhos que cruzam mais de uma área.

## Regras vigentes

- **so-sdk-oficial** — O app só usa a interface oficial de cada jogo. No iRacing, lê a memória compartilhada e envia `PitCommand` e `ChatCommand`; a única entrada simulada é a digitação do chat livre, com o jogo em foco. No Le Mans Ultimate, lê `LMU_Data` e, se o piloto ligar, a lista fechada de quatro endereços da API local do jogo, só com GET; o único comando é alterar o menu de box por um endereço dessa API, com outra chave que o piloto liga, a pedido dele. Nos dois: nada de memória privada do processo, DLL injetada, plugin de terceiros ou controle de pilotagem. (SPEC-20270102-0043)
- **chave-so-no-env** — Chave de API é gravada só no `.env` e aparece mascarada na interface e nos relatórios de erro; nunca em `config/`, `docs/`, teste ou log. O repositório é público.
- **funciona-sem-ia** — Sem chave, sem cota ou sem internet, box, alertas, overlays, telemetria e voz local continuam funcionando, e o piloto recebe uma resposta local.
- **dados-na-pasta-do-usuario** — Tudo o que o app grava parte de `get_user_data_dir()`, que é a raiz do repositório em desenvolvimento e `%LOCALAPPDATA%\ApexAI\user_data` no app instalado; escrever ao lado do executável se perde na atualização.
- **estado-lido-por-copia-unica** — Só o `_telemetry_loop` lê o simulador; as outras partes usam `app.latest_state`, que pode ser trocado a qualquer momento: guarde a referência no começo da operação em vez de lê-lo várias vezes.
- **teste-sem-chave-nem-rede** — Teste não usa o `.env` do usuário, a rede externa nem um jogo aberto; `tests/conftest.py` bloqueia os três: as chaves, a rede (e a porta 6397, da API local do LMU) e a memória e o processo dos jogos. (SPEC-20270101-1911)

## Decisões arquiteturais ativas

- **fluxo-comando** — voz → ia → box → voz. A frase transcrita entra em `handle_command`, passa por `strategist.ask`, que tenta o roteador local antes dos provedores, vira comando da SDK e volta como fala. A execução devolve junto um sinal (`pauses_auto_fuel`) e é ele que pausa o Auto-Fuel; o texto falado só é falado (SPEC-20261231-1810)
- **fluxo-ciclo-da-telemetria** — telemetria → box → voz → alertas. A cada leitura, nesta ordem: mapa e estado, troca de sessão, Auto-Fuel, coach de curvas e, 2 vezes por segundo, as regras de alerta. Cada etapa é isolada: erro numa delas é avisado e não para as outras nem a leitura. (SPEC-20261231-1436)
- **fluxo-alerta** — telemetria → alertas → voz → ia. A regra põe a fala na fila do player; ao tocar, ela entra no feed da interface e no contexto da IA, para o piloto poder perguntar sobre o que ouviu. Alerta recusado na fila não chega a nenhum dos dois.
- **fluxo-troca-de-sessao** — telemetria → alertas, box, ia. Conectar, desconectar ou mudar carro, pista, tipo de sessão ou subsessão zera regras, Auto-Fuel, gravação do mapa, histórico da conversa e pilha de desfazer. Estado novo que valha por sessão precisa entrar nesses três pontos do `_telemetry_loop`.
- **fluxo-consumo** — telemetria → box, alertas, ia, interface, overlays. A média das sessões salvas alimenta o consumo até a primeira volta válida, e dela saem Auto-Fuel, alerta de combustível, resposta da IA e avisos na tela. Erro na média aparece em todos de uma vez.
- **fluxo-estado-na-tela** — telemetria → interface → overlays. `web_bridge.py` monta o JSON do `RaceState`; as telas React e o processo dos overlays só enxergam o que está nele. O OBS tem outro serializador, em `src/obs/overlay_server.py`. Campo novo precisa entrar nos dois, em `apply_bridge_messages_to_state` e em `frontend/src/types/telemetry.ts`.
- **fluxo-configuracao** — interface → `apply_settings_update` confere tudo → aplica → grava o YAML na ordem numerada; a recusa volta como `ValueError` (400 na ponte) e a falha do `.env` como `warning` na resposta, sem impedir o resto. (SPEC-20261231-1522)
- **fluxo-resposta-da-ia** — resposta do provedor → validação no roteador, que lista as recusas → execução fora do rodízio → fala da IA só se tudo saiu como pedido, senão os fatos. (SPEC-20261231-1331)
- **fluxo-fase-da-voz** — voz → interface → overlays. `voice_view` → `voice.phase`/`voice.problem` no `state` e `voice_phase` no `fast` (`web_bridge.py`) → `apply_bridge_voice_phase` no processo dos overlays; o OBS recebe `voice_phase` e `voice_problem` pelo `apex_live` de `get_apex_live_snapshot`. Fase nova entra em `VOICE_PHASE_LABELS` do Python e do `voiceState.ts`, senão a tela mostra MICROFONE DESLIGADO. (SPEC-20261231-1926)
- **fluxo-feed-de-radio** — voz, alertas e box → _add_feed (tipo, etiqueta, id, turno) → web_bridge separa feed e system_notices → telas React; overlay_host junta os dois de novo para a última ação e o OBS lê get_apex_live_snapshot. Campo novo da mensagem entra em _add_feed, em _pick do snapshot e em FeedItem do telemetry.ts (SPEC-20261231-1953)
- **fluxo-teste-de-microfone** — interface → voz → interface. A tela pede a janela (`/api/mic/test/meter`) ou a gravação (`/api/mic/test/listen`); `MicTest` recebe os blocos do laço da escuta ou do stream próprio; o nível volta no `voice_rms` do `fast` e a transcrição só na resposta HTTP, sem passar por `handle_command`, IA nem feed. Microfone que não abre volta como erro 503/409 com o motivo (SPEC-20261231-2020)
- **fluxo-catalogo-de-alertas** — regras (alert_catalog.py) → main.get_settings_catalog → web_bridge GET /api/settings/catalog → tela React (abas, alertas, restaurar); a interface antiga lê o catálogo direto; se a rota falha, a aba Alertas e o "Restaurar padrão" ficam indisponíveis com "tentar de novo", e o resto da tela funciona (SPEC-20261231-2049)
- **fluxo-legenda-do-radio** — voz, alertas e box → _add_feed (com `ts`) → CaptionTracker → `caption` no `apex_live` → overlay nativo e OBS; no processo dos overlays o tracker roda de novo sobre o feed e a fase da ponte (`apex_live_view`). Se o feed não chega, a legenda some e sobram a orbe e o estado (SPEC-20261231-2117)
- **fluxo-erro-do-obs** — overlays (`OBSOverlayServer.last_error`) → main (`get_public_settings` e aviso de sistema OBS em `_start_obs_server`) → web_bridge (`obs.error` no estado) → telas React e diálogo antigo (SPEC-20261231-2318)
- **fluxo-jogo-ativo** — preferência e sondas (`GameSelector`) → `_game_stage` no ramo desconectado → leitor novo e `pit.set_client` → `RaceState.game` → quadro `state` → telas e overlays. Sem `game` no quadro, quem lê assume iRacing. (SPEC-20270101-1841)
- **fluxo-configuracao-por-jogo** — telemetria (jogo ativo) → SettingsStore.view → regras, coach, Auto-Fuel, atalhos e overlays; gravação: visão → absorb → settings.yaml em grupos (SPEC-20270101-1856)
- **fluxo-aviso-do-leitor** — o leitor preenche RaceState.notice → aviso de sistema, uma vez por motivo, e faixa na tela e nos overlays; sem ele a tela só diz que espera a sessão (SPEC-20270101-1911)
- **fluxo-capacidade-na-tela** — tabela GAMES (game.py) → RaceState.supports no Qt, caps no estado do OBS e capabilities no quadro da ponte → hasCap nas telas e ovHas nas páginas; elemento de um jogo só consulta aí (SPEC-20270101-1930)
- **fluxo-jogo-na-ia** — jogo do `RaceState` → prompt, contexto e ações aceitas → resposta; sem IA, `game_answers` responde antes do caminho comum; a transcrição recebe o jogo por `set_game`, em `_switch_game` (SPEC-20270101-2002)
- **fluxo-jogo-na-ajuda** — `active_game` → `help_content` (grupos, demonstrações e notas do jogo) → `/api/help/demos` e Ajuda antiga; a tela React pede de novo quando o nome do jogo muda no `state` (SPEC-20270101-2017)
- **fluxo-box-do-lmu** — fala do piloto → try_handle_local → LmuBoxEditor → LMULocalApi.change → menu do jogo → releitura → resposta e pilha do desfazer; a IA usa execute_actions sem o editor e é recusada (SPEC-20270102-0043)

## Gotchas

- **main-py-e-de-todos** — `src/main.py` liga todas as áreas e aparece em várias delas; mudança ali pede olhar as regras de quem é afetado, não só as da área da demanda.
- **listas-gemeas** — Overlays, telas, regras de alerta e ações da IA têm listas repetidas em Python, no prompt e no TypeScript. Item novo em uma só some sem erro.

## Alternativas consideradas e rejeitadas
