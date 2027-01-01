# SPEC-20270101-1856-lmu-2-configuracoes-jogo: Lmu 2 configuracoes jogo

**Porte:** G | **Áreas:** interface, distribuicao, alertas, box, overlays | **Branch:** spec/lmu-2-configuracoes-jogo | **Base:** main
**Programa:** suporte-ao-lmu
**Ordem:** 2
**Depende de:** lmu-1-jogo-ativo

## Pedido

> O que é: as configurações passam a ser separadas em três grupos, "geral", "iracing" e "lmu", no arquivo e na tela de Configurações; o código continua lendo cada configuração sem saber em que grupo ela está, e o settings.yaml de quem já usa o app é migrado sem perder nenhuma preferência.
>
> Pedido do usuário (01/01/2027), requisito já decidido: "As configurações são separadas por jogo. O que é específico de um jogo fica num grupo próprio dele; o que vale igual para os dois fica num grupo 'geral'. Isso vale para os arquivos de configuração e para a tela de Configurações. [...] O settings.yaml de quem já usa o app precisa ser migrado sem perder nenhuma preferência". Sobre as perguntas do plano: "aceito as recomendações e decida por mim."
>
> Áreas: interface, distribuicao, alertas, box, overlays. Porte provável: G (muda o formato do arquivo do usuário; difícil de desfazer).
>
> Contexto do programa e decisões: docs/programs/suporte-ao-lmu.md.
>
> Hoje (visto no código em 01/01/2027):
> - não existe mescla com o padrão: load_settings devolve só o que está no arquivo do usuário (src/telemetry/monitor.py:100-106). O settings.default.yaml cria o arquivo quando falta (monitor.py:84-97), alimenta o "Restaurar padrão" (src/main.py:1279-1287) e as gírias de fábrica (main.py:351-354). Chave ausente vale o padrão embutido no código.
> - o dict de configurações é tocado em três arquivos só: src/main.py, src/telemetry/monitor.py e src/audio/tts_client.py. As telas passam por get_public_settings() (main.py:1478) e apply_settings_update() (main.py:1558), em seções planas; a tela nunca vê o formato do YAML.
> - toda gravação regrava o arquivo inteiro com yaml.safe_dump(self.settings), em três pontos: main.py:2014, 2050 e 2644. A escrita é atômica, com arquivo temporário e os.replace (main.py:2087-2114).
> - migrações que já existem, no formato plano: voz offline por settings_schema_version 1 para 2 (main.py:227-247, gravada em 2640-2645) e índice de dispositivo para nome (main.py:365-377, gravada em 2047-2053).
> - quase tudo é copiado para os componentes no __init__ (main.py:404-625). Relidos a cada uso: overlays (646-651), wheel_model (631-637), companion (1456), ui (1480), trechos de audio e saved_before_economy (1863).
> - a tela tem seis abas por assunto (frontend/src/config/settingsSections.ts:9-16); o rascunho manda só a diferença por PATCH /api/settings (frontend/src/views/SettingsView.tsx:106-151, config/settingsDraft.ts:21); padrões em GET /api/settings/catalog. A lista de campos restauráveis existe em dois lugares que um teste mantém iguais: src/rules/alert_catalog.py:241-255 e settingsSections.ts:86-106.
> - a interface antiga grava direto por app.apply_settings_update (src/ui/desktop/settings_dialog.py:642-701).
> - o processo de overlays grava posições por PATCH /api/settings (src/ui/overlay_host.py:405-419).
> - divergências entre YAML de fábrica e padrão do código: audio.radio_filter (true no YAML, False em main.py:454), edge_rate (+40% no YAML, +18% em tts_client.py:867), overlays standings/relative/inputs (ligados no YAML, desligados em src/ui/desktop/overlays.py:38-41).
> - testes que fixam o formato: tests/test_settings_fora_do_git.py (cópia byte a byte do padrão; load_settings(cfg) == load_settings(DEFAULT), linhas 63-70), tests/test_salvar_confiavel.py, tests/test_configuracoes_organizadas.py (lê o YAML de fábrica cru com raw[section][name], linhas 505-526 e 653-672). 47 arquivos de teste citam settings.default.yaml.
>
> Classificação decidida (por jogo = hoje é uma só e vira uma em "iracing" e outra em "lmu"):
> - geral: telemetry.mode (vira fonte real ou simulada), telemetry.capture_hz e rules_hz, alerts.global_cooldown_sec, alerts.chatter, audio.*, voice.* (inclusive voice.ptt_binding), ai.*, overlays.locked, overlays.scale, overlays.opacity, obs.*, companion.*, performance.*, ui.*, a escolha do jogo e o último jogo usado.
> - por jogo: telemetry.reconnect_interval_sec, telemetry.fuel_avg_window_laps, mock.*, alerts.low_fuel_laps_warning e low_fuel_laps_critical, alerts.rules.*, coaching.*, hotkeys.*, overlays.standings_rows, overlays.relative_each_side e toda a sub-árvore overlays.<id> (11 overlays: enabled, x, y, w, h, mais radar.opacity, inputs.wheel_model e apex_ai.show_context_cards).
> - só iRacing: alerts.incident_warning_delta, alerts.rules.incident_warning, alerts.rules.incident_near_limit, auto_fuel.* (sem comando de box no LMU).
> - chaves fora do padrão de fábrica que precisam sobreviver: mock.lap_length_km, overlays.inputs.wheel_model, ui.all_in_one.*.
>
> Regras propostas:
> - o arquivo tem settings_schema_version 3 e três grupos na raiz: geral, iracing, lmu.
> - o código continua lendo um dict plano, no formato de hoje: a visão mesclada de "geral" mais o grupo do jogo ativo, montada num ponto só.
> - uma tabela única "caminho -> grupo" diz o que é por jogo; o que não está nela é geral. A mescla é profunda e a separação é por caminho (alerts e overlays têm chaves dos dois tipos no mesmo dict).
> - toda gravação passa por um serializador só, que separa a visão pela tabela e deixa intacto o grupo do outro jogo.
> - na troca de jogo (fase 1), a visão é remontada e uma função única reaplica o que é por jogo nos componentes que copiam valor na inicialização: regras e limiares de alertas, coach, Auto-Fuel, hotkeys, overlays, cliente de telemetria.
> - a tela ganha um seletor com três grupos, Geral, iRacing e LMU; dentro de cada um, as abas por assunto que têm conteúdo ali. O grupo do jogo ativo vem marcado. Editar o grupo do outro jogo usa um parâmetro de jogo no GET e no PATCH; o contrato continua plano. A tabela de grupos vai em /api/settings/catalog.
> - migração 2 para 3: roda depois das migrações antigas; grava uma cópia settings.v2.bak.yaml uma vez; move cada chave pela tabela (o que é por jogo vai para "iracing"); preserva chave desconhecida (segue a sub-árvore em que está, ou vai para "geral"); telemetry.mode "mock" vira fonte simulada, "iracing" e "auto" viram fonte real com jogo automático (suposto); o grupo "lmu" nasce como cópia do grupo "iracing" sem as chaves só do iRacing e com auto_fuel desligado; gravação atômica; idempotente (arquivo com "geral" não migra de novo); se falhar, o arquivo original fica como está, o app abre com a visão em memória e avisa.
> - não passar a mesclar o padrão de fábrica: por causa das divergências acima, mesclar mudaria instalações existentes.
>
> Regras existentes que esta fase toca: interface/config-ao-vivo, interface/config-que-pede-reinicio, interface/limites-das-configuracoes, interface/entrada-com-tipo-errado, interface/salvar-so-o-que-mudou, interface/restaurar-padrao-por-secao, interface/configuracoes-por-assunto, interface/antiga-salva-a-diferenca, interface/antiga-faixas-dos-campos, alertas/liga-desliga-por-regra, overlays/posicao-salva-ao-soltar, overlays/reset-de-posicoes, distribuicao/pacote-sem-preferencias-do-dev, distribuicao/pasta-de-dados, distribuicao/settings-invalido-nao-trava, distribuicao/settings-nasce-do-padrao, distribuicao/settings-fora-do-git.
>
> Como se prova:
> - migração de um settings.yaml de exemplo no formato 2, com chaves fora do padrão: toda chave e todo valor de antes aparecem depois, no grupo certo; rodar de novo não muda nada.
> - salvar com um jogo ativo não altera o grupo do outro; arraste de overlay cai no grupo do jogo ativo.
> - a visão mesclada de um arquivo migrado é igual ao dict que o app lia antes da migração.
> - arquivo ilegível continua virando .corrompido e o app abre.
> - a tela mostra os três grupos e o "Restaurar padrão" restaura só a seção do grupo em que está.
>
> Cuidados:
> - versão antiga do app lendo o arquivo novo cairia nos padrões e, ao gravar, misturaria seções planas com os grupos; a cópia de segurança é a saída.
> - modo economia: performance.saved_before_economy guarda overlays ligados, que são por jogo; ligar num jogo e desligar no outro não pode restaurar os overlays de um sobre o outro.
> - um arraste de overlay que chegue depois de uma troca de jogo não pode cair no grupo errado.
> - _factory_slang (main.py:353), get_settings_catalog (main.py:1285) e _recover_invalid_settings (monitor.py:67) leem o padrão de fábrica e precisam da visão plana.
> - as gírias têm um campo "alert" que cita id de alerta; um id pode não existir no outro jogo.
> - config/settings.yaml é pessoal e fica fora do Git; os testes usam arquivo de exemplo.

## Contrato

- [x] nova distribuicao/configuracao-em-grupos: O arquivo de configurações tem `settings_schema_version: 3` e três grupos na raiz, `geral`, `iracing` e `lmu`; a tabela única `PATH_GROUPS` (`src/settings_store.py`) diz, por caminho, o que é por jogo, e o que não está nela é geral. O resto do código lê um dict plano, `geral` mais o grupo do jogo ativo, e toda gravação passa por um serializador só, que separa a visão pela tabela e deixa intacto o grupo do outro jogo. O padrão de fábrica não é mesclado ao arquivo do usuário: chave ausente segue o padrão do código.
- [x] nova distribuicao/migracao-em-grupos: Arquivo no formato plano é convertido ao abrir, depois das migrações antigas: uma cópia fica em `settings.v2.bak.yaml`, ao lado, feita uma vez só; o que é por jogo vai para `iracing`, chave desconhecida segue a sub-árvore ou vai para `geral`, `telemetry.mode` `mock` continua `mock` e o resto vira `real` com jogo `auto` (suposto), e `lmu` nasce como cópia de `iracing` sem o que só existe no iRacing e com o combustível automático desligado. Arquivo que já tem `geral` não é convertido. Se a cópia ou a gravação falhar, o original fica como está, o app abre com a conversão em memória e avisa o piloto.
- [x] nova interface/configuracoes-por-jogo: A tela de Configurações tem um seletor com Geral, iRacing e Le Mans Ultimate; o grupo do jogo ativo vem aberto e marcado "em uso" (suposto), e cada grupo mostra só as abas que têm conteúdo nele: as regras de alerta e o box são do jogo, o box só onde há comando de box, e o nível de falação é geral. O grupo Geral traz a escolha do jogo (automático ou fixo) quando há mais de um jogo com leitor (suposto). `GET /api/settings?game=` lê e `_game` no `PATCH` grava o grupo de um jogo, no mesmo contrato plano; sem eles vale o jogo ativo; jogo desconhecido e combustível automático em jogo sem comando de box são recusados com 400 sem gravar nada. Editar o grupo de um jogo que não é o ativo grava só no arquivo.
- [x] nova interface/troca-de-jogo-troca-configuracoes: Na troca de jogo, a visão do jogo que sai é guardada, a do que entra é montada e passam a valer na hora, sem reabrir, as regras e os limites de alerta, o coach, o combustível automático, os atalhos do teclado e os overlays dele.
- [x] muda interface/config-ao-vivo: `apply_settings_update` aplica só o que veio no pedido, em memória e na hora, e regrava o `settings.yaml` inteiro, em grupos. Overlays, regras e `ai.providers` são mesclados por chave; sem `_silent`, a mudança também aparece no feed. `_game` no pedido diz de que jogo são as chaves por jogo; sem ele, do jogo ativo.
- [x] muda interface/config-que-pede-reinicio: Só valem ao reabrir o app: `telemetry` (menos `telemetry.game`, que a interface grava e vale assim que o app está desconectado), `audio.sample_rate`, `audio.cache_dir`, `alerts.global_cooldown_sec`, `ai.history_turns` e `ui.start_minimized_to_tray`. `coaching`, `hotkeys` e os limites de `alerts`, editados no arquivo, também só valem ao reabrir, mas os do outro jogo entram na troca de jogo. Com exceção de `ui.start_minimized_to_tray` e de `telemetry.game`, nenhum tem caminho de gravação pela interface.
- [x] muda interface/configuracoes-por-assunto: A tela de Configurações é dividida em abas por assunto, nesta ordem: "Voz e microfone" (a que abre no grupo Geral), "Alertas", "Inteligência artificial", "Box e combustível", "Celular, OBS e janela" e "Aparência e desempenho"; cada grupo (Geral ou um jogo) mostra só as que têm conteúdo nele, e só a aba escolhida aparece. O cabeçalho com o estado do salvamento fica em todas, e trocar de aba não descarta nem segura o que está pendente de gravação; trocar de grupo envia o pendente antes.
- [x] muda interface/restaurar-padrao-por-secao: Cada seção das Configurações tem "Restaurar padrão", que pede confirmação num segundo clique (em até 4 s) e então põe no rascunho da tela os valores de fábrica só daquela seção, do grupo em que ela está, gravados pelo mesmo salvamento automático; o nível de falação e as regras de alerta têm cada um o seu botão. Os valores vêm de `config/settings.default.yaml`, lido uma vez fora do laço do servidor e servido em `defaults_by_game` por `GET /api/settings/catalog`, sem valor de fábrica repetido no TypeScript das seções; sem os padrões carregados o botão fica apagado e diz por quê; restaurar não toca em chave de IA, atalho Push-to-Talk, voz escolhida, PIN do celular, Modo Economia nem nas flags de primeiro uso, e com o Modo Economia ligado o reconhecimento de fala e o coach de curvas ficam como ele deixou.
- [x] muda interface/modo-economia-restaura: Ligar o Modo Economia guarda STT, voz, OBS e Companion, e, para cada jogo, o coach de curvas e a lista de overlays ligados; troca o STT para Google e a voz para Edge (se disponível) e desliga o resto, nos dois jogos. Desligar devolve o que foi guardado, a cada jogo o que era dele, mesmo que o jogo ativo tenha mudado no meio; lista guardada antes dos grupos vale para todos os jogos.
- [x] muda overlays/posicao-salva-ao-soltar: A posição vai para as configurações quando o piloto solta o mouse, no grupo do jogo da janela arrastada, mesmo que o jogo ativo já seja outro quando o pedido chega; sem aviso no feed e sem disparar os callbacks de overlay.
- [x] muda alertas/liga-desliga-por-regra: Cada aviso tem chave em `alerts.rules`, uma por jogo, vale na hora ao salvar as configurações do jogo ativo, e `rejoin_voice` liga ou desliga as três frases do Rejoin juntas; regra ausente do arquivo segue `DEFAULT_ENABLED_RULES`, que traz os mesmos valores de `config/settings.default.yaml`, com ABS e bandeira azul ligados (suposto).

## Memória

- distribuicao decisão visao-plana-por-jogo: o código continua lendo um dict plano e só settings_store.py conhece os grupos; perde-se ver, no ponto de leitura, se a chave é geral ou do jogo
- distribuicao decisão fabrica-com-fonte-real: o padrão de fábrica traz telemetry.mode real; quem rodava python -m src.main sem o jogo e caía sozinho no simulado agora precisa de --mode mock
- distribuicao armadilha copia-so-uma-vez: settings.v2.bak.yaml nunca é trocada, nem se uma versão antiga do app regravar o arquivo no formato plano; para voltar, feche o app e renomeie a cópia para settings.yaml
- interface armadilha escrita-fora-da-fila: a gravação em disco tem de ficar fora de _settings_apply_lock; segurar a fila durante ela faz uma gravação lenta travar todas as outras
- interface armadilha patch-responde-settings: PATCH /api/settings responde {ok, settings}, e GET /api/settings responde a configuração direto; quem lê os dois do mesmo jeito acusa falha no que gravou
- interface rejeitado grupos-na-tela-inteira: um rascunho com os três grupos ao mesmo tempo; triplicaria o salvamento automático, e remontar a tela por grupo reaproveita o envio que já existe ao sair
- projeto decisão fluxo-configuracao-por-jogo: telemetria (jogo ativo) → SettingsStore.view → regras, coach, Auto-Fuel, atalhos e overlays; gravação: visão → absorb → settings.yaml em grupos

## Fora

- migração do settings.yaml de verdade do usuário: conferência com o app aberto, pendente do usuário
- mesclar o padrão de fábrica ao arquivo de quem já usa o app
- voltar sozinho ao formato antigo: a saída é a cópia settings.v2.bak.yaml

## Desenho

- `src/settings_store.py` (novo): `PATH_GROUPS`, `split_settings(view) -> (geral, jogo)`, `merge_settings`, `SettingsStore.from_raw/view(game)/absorb(view, game)/update_game(game, patch)/to_yaml()`, `backup_flat_file(path)`.
- `monitor.py`: `read_settings_raw(path)` devolve o arquivo como está; `load_settings(path, game=None)` continua devolvendo o dict plano, então os utilitários não mudam.
- `main.py`: `open_settings_store` converte e grava na abertura; `RaceEngineerApp(store=...)`; `_settings_yaml()` é o único serializador; `_switch_game` absorve, remonta e chama `_apply_game_settings()`. Ordem de locks: fila das aplicações, depois `_settings_lock`.
- Rotas: `GET /api/settings?game=`, `PATCH` com `_game`, catálogo com `defaults_by_game`, `groups` e `games`. O quadro leva `settings_game`.
- React: `SettingsScreen` guarda o grupo e remonta `SettingsView` por grupo (o desmonte já envia o pendente).
- Dados: arquivo v2 → v3 com cópia. Voltar atrás: fechar o app e renomear a cópia para `settings.yaml`.
- Riscos: versão antiga do app lendo o arquivo novo cai nos padrões e mistura seções; a cópia é a saída.
- Perdeu: dois arquivos, um por jogo (a parte geral ficaria duplicada); ler os grupos direto em cada ponto do código (dezenas de leituras mudariam).

## Fechamento

2027-01-01 19:10 · branch spec/lmu-2-configuracoes-jogo · base 439797f761

- Contrato: 11 de 11 com prova
- Regras que já valiam e ganharam teste: overlays/modo-economia-desliga-tudo
- Suíte completa: 2731 testes em 165,2 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: distribuicao (+configuracao-em-grupos, +migracao-em-grupos, decisão visao-plana-por-jogo, decisão fabrica-com-fonte-real, armadilha copia-so-uma-vez); interface (+configuracoes-por-jogo, +troca-de-jogo-troca-configuracoes, ~config-ao-vivo, ~config-que-pede-reinicio, ~configuracoes-por-assunto, ~restaurar-padrao-por-secao, ~modo-economia-restaura, armadilha escrita-fora-da-fila, armadilha patch-responde-settings, rejeitado grupos-na-tela-inteira); overlays (~posicao-salva-ao-soltar); alertas (~liga-desliga-por-regra); projeto (decisão fluxo-configuracao-por-jogo)
- Revisão: 9 achados
  - [importa] src/main.py:2231: PATCH com `_game` de um jogo que nao e o ativo grava sem filtro qualquer chave por jogo (`coaching`, `hotkeys`, `mock`, limites de `alerts`), que o caminho do jogo ativo ignora; `interface/config-que-pede-reinicio` diz que elas nao tem gravacao pela interface. Rodado: `{"_game":"lmu","alerts":{"low_fuel_laps_warning":null}}` foi para o arquivo e, dali em diante, o PATCH e `get_public_settings("lmu")` falham com TypeError, e a troca para o LMU tambem. Falta aceitar so `alerts.rules`, `overlays` e `auto_fuel` → corrigido, o pedido para outro jogo só aproveita alerts.rules, overlays e auto_fuel; teste test_pedido_de_outro_jogo_so_grava_o_que_a_interface_grava
  - [importa] frontend/src/components/AlertsSection.tsx:134: o grupo LMU mostra "Aumento de incidentes" e "Perto do limite de incidentes", que so existem no iRacing; desligar responde ok, mas `_without_iracing_only` (src/settings_store.py:48) apaga a chave e a caixa volta a ligada com "Salvo" na tela. Rodado: PATCH lmu com `incident_warning: false` devolve `true` → corrigido, get_public_settings não devolve regra que o jogo não tem e a tela só mostra regra devolvida
  - [importa] frontend/src/views/SettingsScreen.tsx:78: `chooseGame` le `result.telemetry`, mas o PATCH responde `{ok, settings}`; com dois jogos com leitor, toda escolha de jogo que gravou mostra "Nao foi possivel trocar o jogo" e o seletor volta ao valor antigo. Hoje o seletor fica escondido, porque o LMU nao tem leitor → corrigido, a tela lê result.settings; o teste da tela confere
  - [importa] frontend/src/config/uiGuards.ts:155: falha de gravacao com `_game` diferente da anterior substitui o pedido guardado, e o "Tentar de novo" perde a primeira mudanca (box do iRacing falha ao sair do grupo, depois o tema falha: so o tema e reenviado). Na linha 159, `covers` ignora `_game`: gravar `fuel_low` no LMU apaga o aviso da falha de `fuel_low` no iRacing. Rodados os dois casos → corrigido, a falha guarda um pedido por jogo (campo more), o "Tentar de novo" envia todos e só o mesmo jogo apaga o aviso
  - [importa] src/settings_store.py:111: arquivo com `geral:` vazio (nulo) conta como formato plano e e convertido de novo: `iracing` e `lmu` vao parar dentro de `geral`, o grupo `iracing` fica `{}` e o app abre com os padroes do codigo. O contrato diz que arquivo que ja tem `geral` nao e convertido. Rodado em memoria → corrigido, a presença da chave geral, mesmo vazia, já é o formato novo
  - [menor] src/main.py:726: `_switch_game` muda `_game` e a visao antes de reaplicar e de criar o leitor; se um valor do outro grupo for invalido (numero nulo, atalho malformado), a excecao deixa o jogo novo ativo com o leitor do antigo, e `_game_stage` nao tenta de novo porque `decision.game == self._game` → corrigido, o leitor é criado antes, e valor inválido no grupo novo desfaz a troca inteira
  - [menor] src/main.py:1991: ao ligar o Modo Economia, overlays e coach sao desligados antes das operacoes lentas (STT, TTS, OBS); se uma delas lancar, o modo fica desligado com os overlays apagados, e a nova tentativa guarda a lista vazia. Antes o desligamento vinha depois delas → corrigido, o retrato é tirado antes e overlays e coach só são desligados depois das operações lentas
  - [menor] src/main.py:1285: o desfazer guarda os overlays ligados sem o jogo; "desfaz" depois de uma troca de jogo aplica no grupo do novo os overlays do anterior → corrigido, a troca de jogo limpa a pilha do "desfaz"
  - [menor] frontend/src/views/SettingsView.tsx:473: mudanca cujo salvamento falhou (bloqueada) nao e reenviada nem avisada ao trocar de grupo, e some com a desmontagem; o contrato diz que trocar de grupo envia o pendente antes → não procede como defeito desta SPEC: trocar de grupo é sair da tela, e a mudança que o app já recusou, com o motivo mostrado no cabeçalho, não é repetida ao sair (interface/salvar-so-o-que-mudou)
