**Programa:** suporte-ao-lmu
**Ordem:** 2
**Depende de:** lmu-1-jogo-ativo

O que é: as configurações passam a ser separadas em três grupos, "geral", "iracing" e "lmu", no arquivo e na tela de Configurações; o código continua lendo cada configuração sem saber em que grupo ela está, e o settings.yaml de quem já usa o app é migrado sem perder nenhuma preferência.

Pedido do usuário (01/01/2027), requisito já decidido: "As configurações são separadas por jogo. O que é específico de um jogo fica num grupo próprio dele; o que vale igual para os dois fica num grupo 'geral'. Isso vale para os arquivos de configuração e para a tela de Configurações. [...] O settings.yaml de quem já usa o app precisa ser migrado sem perder nenhuma preferência". Sobre as perguntas do plano: "aceito as recomendações e decida por mim."

Áreas: interface, distribuicao, alertas, box, overlays. Porte provável: G (muda o formato do arquivo do usuário; difícil de desfazer).

Contexto do programa e decisões: docs/programs/suporte-ao-lmu.md.

Hoje (visto no código em 01/01/2027):
- não existe mescla com o padrão: load_settings devolve só o que está no arquivo do usuário (src/telemetry/monitor.py:100-106). O settings.default.yaml cria o arquivo quando falta (monitor.py:84-97), alimenta o "Restaurar padrão" (src/main.py:1279-1287) e as gírias de fábrica (main.py:351-354). Chave ausente vale o padrão embutido no código.
- o dict de configurações é tocado em três arquivos só: src/main.py, src/telemetry/monitor.py e src/audio/tts_client.py. As telas passam por get_public_settings() (main.py:1478) e apply_settings_update() (main.py:1558), em seções planas; a tela nunca vê o formato do YAML.
- toda gravação regrava o arquivo inteiro com yaml.safe_dump(self.settings), em três pontos: main.py:2014, 2050 e 2644. A escrita é atômica, com arquivo temporário e os.replace (main.py:2087-2114).
- migrações que já existem, no formato plano: voz offline por settings_schema_version 1 para 2 (main.py:227-247, gravada em 2640-2645) e índice de dispositivo para nome (main.py:365-377, gravada em 2047-2053).
- quase tudo é copiado para os componentes no __init__ (main.py:404-625). Relidos a cada uso: overlays (646-651), wheel_model (631-637), companion (1456), ui (1480), trechos de audio e saved_before_economy (1863).
- a tela tem seis abas por assunto (frontend/src/config/settingsSections.ts:9-16); o rascunho manda só a diferença por PATCH /api/settings (frontend/src/views/SettingsView.tsx:106-151, config/settingsDraft.ts:21); padrões em GET /api/settings/catalog. A lista de campos restauráveis existe em dois lugares que um teste mantém iguais: src/rules/alert_catalog.py:241-255 e settingsSections.ts:86-106.
- a interface antiga grava direto por app.apply_settings_update (src/ui/desktop/settings_dialog.py:642-701).
- o processo de overlays grava posições por PATCH /api/settings (src/ui/overlay_host.py:405-419).
- divergências entre YAML de fábrica e padrão do código: audio.radio_filter (true no YAML, False em main.py:454), edge_rate (+40% no YAML, +18% em tts_client.py:867), overlays standings/relative/inputs (ligados no YAML, desligados em src/ui/desktop/overlays.py:38-41).
- testes que fixam o formato: tests/test_settings_fora_do_git.py (cópia byte a byte do padrão; load_settings(cfg) == load_settings(DEFAULT), linhas 63-70), tests/test_salvar_confiavel.py, tests/test_configuracoes_organizadas.py (lê o YAML de fábrica cru com raw[section][name], linhas 505-526 e 653-672). 47 arquivos de teste citam settings.default.yaml.

Classificação decidida (por jogo = hoje é uma só e vira uma em "iracing" e outra em "lmu"):
- geral: telemetry.mode (vira fonte real ou simulada), telemetry.capture_hz e rules_hz, alerts.global_cooldown_sec, alerts.chatter, audio.*, voice.* (inclusive voice.ptt_binding), ai.*, overlays.locked, overlays.scale, overlays.opacity, obs.*, companion.*, performance.*, ui.*, a escolha do jogo e o último jogo usado.
- por jogo: telemetry.reconnect_interval_sec, telemetry.fuel_avg_window_laps, mock.*, alerts.low_fuel_laps_warning e low_fuel_laps_critical, alerts.rules.*, coaching.*, hotkeys.*, overlays.standings_rows, overlays.relative_each_side e toda a sub-árvore overlays.<id> (11 overlays: enabled, x, y, w, h, mais radar.opacity, inputs.wheel_model e apex_ai.show_context_cards).
- só iRacing: alerts.incident_warning_delta, alerts.rules.incident_warning, alerts.rules.incident_near_limit, auto_fuel.* (sem comando de box no LMU).
- chaves fora do padrão de fábrica que precisam sobreviver: mock.lap_length_km, overlays.inputs.wheel_model, ui.all_in_one.*.

Regras propostas:
- o arquivo tem settings_schema_version 3 e três grupos na raiz: geral, iracing, lmu.
- o código continua lendo um dict plano, no formato de hoje: a visão mesclada de "geral" mais o grupo do jogo ativo, montada num ponto só.
- uma tabela única "caminho -> grupo" diz o que é por jogo; o que não está nela é geral. A mescla é profunda e a separação é por caminho (alerts e overlays têm chaves dos dois tipos no mesmo dict).
- toda gravação passa por um serializador só, que separa a visão pela tabela e deixa intacto o grupo do outro jogo.
- na troca de jogo (fase 1), a visão é remontada e uma função única reaplica o que é por jogo nos componentes que copiam valor na inicialização: regras e limiares de alertas, coach, Auto-Fuel, hotkeys, overlays, cliente de telemetria.
- a tela ganha um seletor com três grupos, Geral, iRacing e LMU; dentro de cada um, as abas por assunto que têm conteúdo ali. O grupo do jogo ativo vem marcado. Editar o grupo do outro jogo usa um parâmetro de jogo no GET e no PATCH; o contrato continua plano. A tabela de grupos vai em /api/settings/catalog.
- migração 2 para 3: roda depois das migrações antigas; grava uma cópia settings.v2.bak.yaml uma vez; move cada chave pela tabela (o que é por jogo vai para "iracing"); preserva chave desconhecida (segue a sub-árvore em que está, ou vai para "geral"); telemetry.mode "mock" vira fonte simulada, "iracing" e "auto" viram fonte real com jogo automático (suposto); o grupo "lmu" nasce como cópia do grupo "iracing" sem as chaves só do iRacing e com auto_fuel desligado; gravação atômica; idempotente (arquivo com "geral" não migra de novo); se falhar, o arquivo original fica como está, o app abre com a visão em memória e avisa.
- não passar a mesclar o padrão de fábrica: por causa das divergências acima, mesclar mudaria instalações existentes.

Regras existentes que esta fase toca: interface/config-ao-vivo, interface/config-que-pede-reinicio, interface/limites-das-configuracoes, interface/entrada-com-tipo-errado, interface/salvar-so-o-que-mudou, interface/restaurar-padrao-por-secao, interface/configuracoes-por-assunto, interface/antiga-salva-a-diferenca, interface/antiga-faixas-dos-campos, alertas/liga-desliga-por-regra, overlays/posicao-salva-ao-soltar, overlays/reset-de-posicoes, distribuicao/pacote-sem-preferencias-do-dev, distribuicao/pasta-de-dados, distribuicao/settings-invalido-nao-trava, distribuicao/settings-nasce-do-padrao, distribuicao/settings-fora-do-git.

Como se prova:
- migração de um settings.yaml de exemplo no formato 2, com chaves fora do padrão: toda chave e todo valor de antes aparecem depois, no grupo certo; rodar de novo não muda nada.
- salvar com um jogo ativo não altera o grupo do outro; arraste de overlay cai no grupo do jogo ativo.
- a visão mesclada de um arquivo migrado é igual ao dict que o app lia antes da migração.
- arquivo ilegível continua virando .corrompido e o app abre.
- a tela mostra os três grupos e o "Restaurar padrão" restaura só a seção do grupo em que está.

Cuidados:
- versão antiga do app lendo o arquivo novo cairia nos padrões e, ao gravar, misturaria seções planas com os grupos; a cópia de segurança é a saída.
- modo economia: performance.saved_before_economy guarda overlays ligados, que são por jogo; ligar num jogo e desligar no outro não pode restaurar os overlays de um sobre o outro.
- um arraste de overlay que chegue depois de uma troca de jogo não pode cair no grupo errado.
- _factory_slang (main.py:353), get_settings_catalog (main.py:1285) e _recover_invalid_settings (monitor.py:67) leem o padrão de fábrica e precisam da visão plana.
- as gírias têm um campo "alert" que cita id de alerta; um id pode não existir no outro jogo.
- config/settings.yaml é pessoal e fica fora do Git; os testes usam arquivo de exemplo.
