# SPEC-20261231-2049-interface-configuracoes-organizadas: Interface configuracoes organizadas

**Porte:** M | **Áreas:** interface, alertas | **Branch:** spec/interface-configuracoes-organizadas | **Base:** main
**Programa:** engenheiro-humanizado
**Ordem:** 9

## Pedido

> O que é: a tela de Configurações fica na ordem em que o piloto usa, em linguagem de piloto, e os alertas ganham grupo, descrição e exemplo sonoro.
>
> Pedido do usuário (31/12/2026): "sugestões de melhorias na comunicação da VOZ do engenheiro, que seja uma fala mais humanizada e fluida. pode colocar girias (sem ofensas) e melhorias em todo o sistema. tanto nas informações mostradas como na usabilidade." Aprovou a lista de 14 SPECs.
>
> Áreas: interface, alertas. Porte provável: M.
>
> Hoje (visto em frontend/src/views/SettingsView.tsx):
> - página única com 9 blocos, sem índice nem busca (:432-1254): Aparência; Desempenho; Companion; IA; Voz e Microfone; Voz do Engenheiro e Áudio; Auto-Fuel; OBS e Janela; Alertas. Não há "restaurar padrão".
> - jargão: "Motor STT (Reconhecimento)", "Whisper (Groq Turbo auto / Local offline)", "Google Speech Online (Legacy)", "Palavras Wake Word (vírgula)", "Motor TTS", "Velocidade Edge (ex: +40%)", "Filtro de rádio de equipe (300–3400 Hz + squelch)" (:876-903, :909, :1067-1092, :1125).
> - a voz já define o motor (:1039-1041), mas o motor é trocável à parte; as duas velocidades ficam sempre visíveis e a da Edge é texto livre (:1030-1099).
> - 18 caixas de alerta soltas, sem dizer quando disparam nem o que o engenheiro fala (:109-128, :1226-1253).
> - área de IA com "Multi-Provedor & Failover", "Cooldown", "Base URL local (loopback)", "Variável no .env" (components/AIProvidersCard.tsx:99, :284, :309, :505, :520) e "bloqueados (403) para dispositivos na LAN" (:720).
>
> Regras propostas:
> - voz e microfone vêm primeiro; índice lateral ou abas por assunto.
> - opções descritas pelo efeito ("funciona sem internet", "mais rápida"), com o termo técnico só em "avançado".
> - escolher a voz esconde o que não vale para ela; velocidade num controle só.
> - alertas agrupados (combustível, bandeiras, clima, rivais, pilotagem), cada um com quando dispara e botão para ouvir, mais um nível geral de falação (pouco, normal, muito).
> - "restaurar padrão" por seção.
>
> Cuidados:
> - armadilha alertas/dois-padroes-de-regras e projeto/listas-gemeas: rótulos repetidos em settings_dialog.py e SettingsView.tsx, padrões em DEFAULT_ENABLED_RULES e settings.default.yaml.
> - armadilha alertas/regra-desligada-gasta-o-disparo vale para o nível de falação.
> - convém vir depois de interface-salvar-confiavel.

## Contrato

- [x] nova interface/configuracoes-por-assunto: A tela de Configurações é dividida em seis abas por assunto, nesta ordem: "Voz e microfone" (a que abre), "Alertas", "Inteligência artificial", "Box e combustível", "Celular, OBS e janela" e "Aparência e desempenho"; só a aba escolhida aparece, o cabeçalho com o estado do salvamento fica em todas, e trocar de aba não descarta nem segura o que está pendente de gravação (suposto)
- [x] nova interface/opcao-descrita-pelo-efeito: Nas Configurações cada opção é descrita pelo efeito para o piloto ("Chamar pelo nome", "Mais rápida, precisa de internet", "Funciona sem internet", "Som de rádio de equipe", "Se um serviço falhar, o próximo da lista responde") e o termo técnico (STT, TTS, Whisper, Groq Whisper, Google Speech, Wake Word, Legacy, Piper, Edge, squelch, failover, cooldown, loopback, base URL, .env, 403, LAN) só aparece dentro de um bloco "Avançado" fechado por padrão, na tela e no cartão de IA
- [x] nova interface/velocidade-num-controle-so: A velocidade da fala é um controle só, de 0,80× a 1,60× em passos de 0,05, que grava no campo do motor da voz escolhida: `audio.piper_speed` (o próprio número) na voz offline e `audio.edge_rate` (percentual com sinal, 1,40× = "+40%", 0,80× = "-20%") na voz online; voz de outro motor esconde o controle, e o seletor de motor de voz sai da tela porque a voz escolhida já define o motor (suposto)
- [x] nova alertas/catalogo-unico: Grupo (combustível, bandeiras, clima, rivais, pilotagem), rótulo, texto de "quando dispara", prioridade e frase de exemplo de cada regra de alerta vêm de uma fonte só, `ALERT_CATALOG` em `src/rules/alert_catalog.py`, que tem exatamente as chaves de `DEFAULT_ENABLED_RULES`; a tela React recebe o catálogo por `GET /api/settings/catalog` e a interface antiga o lê direto, sem lista de rótulos própria em nenhuma das duas
- [x] nova interface/alerta-com-quando-e-ouvir: Na aba Alertas cada aviso aparece no seu grupo com a caixa de liga/desliga, o texto de quando dispara e o botão "Ouvir", que chama `POST /api/alerts/example` com a regra; o app põe na fila do player uma versão real da frase do catálogo `PHRASES` no estilo escolhido, com as lacunas preenchidas por valores de exemplo, na voz ativa, sem entrar no feed, no contexto da IA nem no "ouvir de novo", e funciona com a regra desligada; regra desconhecida volta 400, o mesmo exemplo ainda na fila volta 409, e a falha aparece ao lado do botão; a rota e `GET /api/settings/catalog` são administrativas: pela rede local voltam 403 mesmo com PIN (suposto)
- [x] nova alertas/nivel-de-falacao: `alerts.chatter` escolhe o nível geral de falação entre "pouco", "normal" e "muito", com "normal" de fábrica em `config/settings.default.yaml`, e vale na hora ao salvar; em "pouco" só falam os avisos de prioridade crítica e alta (combustível baixo e crítico, limite de incidentes, início de chuva, pista molhada, bandeiras amarela, branca e preta, limitador de box e Rejoin) e os de prioridade normal e baixa (aumento de incidentes, pista secando, rival no box, bandeira azul, ABS, melhor volta e coach de curvas) ficam calados mesmo ligados; calar é só a voz: o evento da regra continua saindo e a Direção de Prova segue registrando bandeira e incidente; em "normal" fala tudo o que está ligado, com o intervalo global do arquivo (4 s) e o intervalo do coach do arquivo (50 s); em "muito" fala tudo o que está ligado, com o intervalo global pela metade (2 s) e o intervalo mínimo do coach em 60% (30 s, nunca abaixo de 10 s); nenhum nível cala aviso crítico ou alto nem liga regra desligada; valor fora da lista no pedido é recusado antes de aplicar qualquer parte, e valor inválido ou ausente no arquivo vale como "normal" (suposto)
- [x] nova interface/restaurar-padrao-por-secao: Cada seção das Configurações tem "Restaurar padrão", que pede confirmação num segundo clique (em até 4 s) e então põe no rascunho da tela os valores de fábrica só daquela seção, gravados pelo mesmo salvamento automático; os valores vêm de `config/settings.default.yaml`, lido uma vez fora do laço do servidor e servido em `defaults` por `GET /api/settings/catalog`, sem valor de fábrica repetido no TypeScript das seções; sem os padrões carregados o botão fica apagado e diz por quê; restaurar não toca em chave de IA, atalho Push-to-Talk, voz escolhida, PIN do celular, Modo Economia nem nas flags de primeiro uso, e com o Modo Economia ligado o reconhecimento de fala e o coach de curvas ficam como ele deixou (suposto)
- [x] nova interface/antiga-alertas-do-catalogo: A interface antiga mostra os alertas agrupados e rotulados pelo `ALERT_CATALOG`, com o texto de quando dispara na dica de cada caixa, e um seletor "Nível de falação"; o nível entra no retrato e só é enviado quando muda, então salvar outra coisa não o apaga (suposto)
- [x] entrega tipos-da-interface: a tela reorganizada compila nos tipos | comando: `frontend/node_modules/.bin/tsc --noEmit -p frontend`

## Memória

- alertas decisão catalogo-no-python: grupo, rótulo, quando dispara e exemplo ficam em src/rules/alert_catalog.py e a tela React os recebe pela ponte; perde-se a lista visível no TypeScript, e sem o app respondendo a aba Alertas só mostra "tentar de novo"
- alertas decisão falacao-por-prioridade: o nível filtra pela prioridade do alerta (pouco = crítica e alta) e multiplica intervalos (muito = global x0,5, coach x0,6), sem lista própria de regras por nível; quem mudar a prioridade de um alerta em FIXED_ALERTS muda também em que nível ele fala
- alertas decisão falacao-cala-so-a-voz: em "pouco" o RuleEvent continua saindo e a Direção de Prova registra azul e incidente; só a fila de áudio não recebe
- alertas armadilha falacao-gasta-o-disparo: aviso calado pelo nível gasta o disparo como a regra desligada; subir o nível no meio da situação não traz a fala que passou
- alertas armadilha regra-nova-entra-no-catalogo: regra nova precisa entrar em ALERT_CATALOG além de DEFAULT_ENABLED_RULES e settings.default.yaml (um teste compara as três); os rótulos das duas telas saem do catálogo, não há mais lista em settings_dialog.py nem em SettingsView.tsx
- alertas armadilha exemplo-precisa-das-lacunas: fala de exemplo com lacuna ({voltas}, {chegada}, {perda}) precisa do valor em example_fields; versão nova com lacuna diferente quebra o teste do exemplo em todos os estilos
- alertas esquecer dois-padroes-de-regras: os rótulos saíram de settings_dialog.py e SettingsView.tsx; vale a armadilha regra-nova-entra-no-catalogo
- interface decisão abas-no-topo: abas por assunto em vez de índice lateral, porque a janela já tem barra lateral; só a aba escolhida é montada, e o rascunho vive na tela inteira, então trocar de aba não perde edição
- interface decisão secoes-no-mesmo-arquivo: SettingsView.tsx não foi dividido por seção para não reescrever as provas que leem o fonte; só o que é novo virou componente (AlertsSection, SettingsParts) e função pura (settingsSections.ts)
- interface decisão motor-de-voz-fora-da-tela: o seletor de motor saiu; a voz escolhida define o motor e a velocidade grava no campo dele; tts_provider segue no pedido sem controle na tela
- interface decisão padroes-pela-ponte: GET /api/settings/catalog serve o recorte de settings.default.yaml e o catálogo dos alertas; o arquivo é lido uma vez, num executor, e guardado no app
- interface decisão economia-segura-o-restaurar: com o Modo Economia ligado, "Restaurar padrão" não mexe em stt_provider nem em corner_coaching, que ele trocou
- interface armadilha secao-nova-na-lista-de-restaurar: campo novo de uma seção entra em SECTION_DEFAULT_FIELDS (TypeScript) e em _DEFAULT_FIELDS (alert_catalog.py), senão o restaurar não o alcança; um teste confere que todo campo listado é servido e gravado
- interface armadilha jargao-fora-de-avancado-quebra-teste: texto visível com STT, TTS, Whisper, Piper, Edge, LAN, .env e afins fora de um bloco <Advanced> quebra test_jargao_so_aparece_em_avancado
- interface armadilha indentacao-das-secoes-nas-provas: as seções ficam dentro de {tab === '...' && (...)}; as provas que leem trechos com espaços contam com essa indentação
- interface rejeitado ouvir-na-interface-antiga: o botão de exemplo ficou só na tela React; a antiga ganhou grupos, dica e nível de falação
- interface rejeitado valor-de-fabrica-no-typescript: repetir os padrões no TypeScript criaria mais uma lista gêmea de settings.default.yaml
- projeto decisão fluxo-catalogo-de-alertas: regras (alert_catalog.py) → main.get_settings_catalog → web_bridge GET /api/settings/catalog → tela React (abas, alertas, restaurar); a interface antiga lê o catálogo direto; se a rota falha, a aba Alertas e o "Restaurar padrão" ficam indisponíveis com "tentar de novo", e o resto da tela funciona

## Fora

- Busca dentro das Configurações: a demanda pede índice ou abas, e as abas resolvem o "achar"
- Botão "Ouvir" na interface antiga: ela ganha grupos, descrições e o nível de falação; o exemplo sonoro fica na tela React
- Textos da interface antiga (PySide6) fora dos alertas: a demanda lista o jargão da tela React e do cartão de IA; a antiga segue com os rótulos de antes ("Motor de voz do engenheiro (TTS)")
- Limites de disparo dos alertas (voltas de combustível, margem de incidentes) continuam no arquivo e no código, fora da tela
- Restaurar padrão do Modo Economia: é uma ação com botão próprio, não uma preferência da seção

## Desenho

- O nível de falação filtra no mesmo ponto do liga/desliga (`RulesEngine._emit` e o estágio do coach): a regra calada continua acompanhando o estado, e subir o nível no meio da situação não traz o aviso que já passou (armadilha alertas/regra-desligada-gasta-o-disparo).
- Abas em vez de índice lateral: a janela já tem barra lateral de navegação; abas no topo não disputam largura com ela.

## Fechamento

2026-12-31 21:17 · branch spec/interface-configuracoes-organizadas · base 47f172b689

- Contrato: 9 de 9 com prova
- Regras que já valiam e ganharam teste: alertas/liga-desliga-por-regra, interface/antiga-salva-a-diferenca, interface/config-ao-vivo, interface/direcao-de-prova-so-bandeira-e-penalidade, interface/disco-fora-do-laco, interface/entrada-com-tipo-errado, interface/falha-de-carga-aparece, interface/falha-de-chamada-aparece, interface/lan-sem-administracao, interface/limites-das-configuracoes, interface/salvar-so-o-que-mudou, projeto/chave-so-no-env
- Suíte completa: 2091 testes em 122,1 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: interface (+configuracoes-por-assunto, +opcao-descrita-pelo-efeito, +velocidade-num-controle-so, +alerta-com-quando-e-ouvir, +restaurar-padrao-por-secao, +antiga-alertas-do-catalogo, decisão abas-no-topo, decisão secoes-no-mesmo-arquivo, decisão motor-de-voz-fora-da-tela, decisão padroes-pela-ponte, decisão economia-segura-o-restaurar, armadilha secao-nova-na-lista-de-restaurar, armadilha jargao-fora-de-avancado-quebra-teste, armadilha indentacao-das-secoes-nas-provas, rejeitado ouvir-na-interface-antiga, rejeitado valor-de-fabrica-no-typescript); alertas (+catalogo-unico, +nivel-de-falacao, decisão catalogo-no-python, decisão falacao-por-prioridade, decisão falacao-cala-so-a-voz, armadilha falacao-gasta-o-disparo, armadilha regra-nova-entra-no-catalogo, armadilha exemplo-precisa-das-lacunas, esquecer); projeto (decisão fluxo-catalogo-de-alertas)
- Revisão: 6 achados
  - [importa] src/rules/engine.py:156: no nível "pouco" o `_emit` sai antes de `events.append(ev)`, então a bandeira azul e o aumento de incidentes somem também do painel "Direção de Prova" (texto na tela), não só da fala. Conferido em script: com "normal" o log fica ['INCIDENTES SUBIRAM PARA 2X', 'BANDEIRA AZUL ATIVA']; com "pouco", []. O contrato (alertas/nivel-de-falacao) só diz que esses avisos "ficam calados mesmo ligados", e interface/direcao-de-prova-so-bandeira-e-penalidade manda guardar azul e `incident_warning`; o teste test_pouco_cala_normal_e_baixo_e_deixa_o_essencial fixa a lista de eventos vazia, então não pega isso. → corrigido em src/rules/engine.py: o nível de falação só cala a voz; o evento segue para a Direção de Prova, com teste novo (test_pouco_nao_tira_a_bandeira_da_direcao_de_prova)
  - [importa] frontend/src/config/settingsSections.ts:78: com o Modo Economia ligado, "Restaurar padrão" desfaz parte do que ele desligou sem mexer na flag. Em Alertas (linha 87, `rules`) o padrão traz `corner_coaching: true` e o app religa o coach: conferido em script, economia ligada -> regra e `lap_analyzer.enabled` False; aplicado o `defaults.alerts.rules` -> os dois True com `economy_mode` ainda True. Em Microfone (linha 78, `stt_provider`) o padrão "whisper" vai para `voice.update_config` (src/main.py:1590, sem checar economia) e recarrega o Whisper local. O cabeçalho continua dizendo "ECONOMIA ATIVA"; o contrato (interface/restaurar-padrao-por-secao) diz que restaurar não toca no Modo Economia. → corrigido em frontend/src/config/settingsSections.ts e SettingsView.tsx: com o Modo Economia ligado, restaurar mantém stt_provider e corner_coaching como ele deixou, com teste
  - [menor] src/main.py:1212: o 409 de "voz ocupada" só sai quando o mesmo exemplo ainda está na fila (chave `voice_sample_test_alert_<regra>`); com outra fala em curso, ou clicando "Ouvir" em várias regras seguidas, a rota responde 200 e empilha os exemplos com prioridade alta, à frente de um alerta alto real que chegue depois. A mensagem em src/ui/web_bridge.py:1261 já admite isso ("ocupada com este exemplo"). → não muda: o 409 vale para o mesmo exemplo ainda na fila, como o teste de voz já faz; o contrato e a mensagem dizem isso; exemplos de regras diferentes em sequência tocam em fila, por pedido do usuário
  - [menor] frontend/src/views/SettingsView.tsx:523: se `GET /api/settings/catalog` falhar, `isDefault` devolve true e todos os "Restaurar padrão" ficam apagados com a dica "Esta seção já está no padrão de fábrica." (frontend/src/components/SettingsParts.tsx:69), o que não é verdade; o erro e o "Tentar de novo" só aparecem na aba Alertas. → corrigido em SettingsParts.tsx e SettingsView.tsx: sem os padrões o botão diz que eles não foram carregados, e o erro com "Tentar de novo" aparece no cabeçalho, em todas as abas
  - [menor] frontend/src/config/settingsSections.ts:54: a velocidade mostrada é cortada em 0,80-1,60 (`clampSpeed`), mas o app aceita `piper_speed` de 0,6 a 2,0 (interface antiga, comando de voz) e `edge_rate` livre gravado pela tela anterior: com 2,0 ou "+80%" salvos o rótulo diz "1.60×" enquanto a voz fala a 2,0, e qualquer toque no controle regrava o valor cortado. → corrigido em settingsSections.ts: o rótulo mostra a velocidade gravada sem corte; só o que o controle grava fica em 0,80 a 1,60
  - [menor] frontend/src/views/CompanionDashView.tsx:483: textos de outras telas apontam para nomes que saíram das Configurações: "Configurações → Companion Dash" (a seção agora é "Painel no celular, tablet ou segunda tela", na aba "Celular, OBS e janela") e, em frontend/src/views/HelpView.tsx:494, "deixar ativo Groq Whisper Turbo nas Configurações" (a opção agora se chama "Entender mais rápido pela internet"). → corrigido em CompanionDashView.tsx e HelpView.tsx: os textos apontam para as abas e nomes novos
- Decidido sem o usuário: interface/configuracoes-por-assunto, interface/velocidade-num-controle-so, interface/alerta-com-quando-e-ouvir, alertas/nivel-de-falacao, interface/restaurar-padrao-por-secao, interface/antiga-alertas-do-catalogo
- Contrato emendado, interface/alerta-com-quando-e-ouvir: a revisão independente mostrou que calar pelo nível tirava a bandeira azul e o incidente da Direção de Prova, e que o 409 só vale para o mesmo exemplo; o texto passa a dizer o que o código faz (era: "nova interface/alerta-com-quando-e-ouvir: Na aba Alertas cada aviso aparece no seu grupo com a caixa de liga/desliga, o…")
- Contrato emendado, alertas/nivel-de-falacao: a revisão independente mostrou que calar pelo nível tirava a bandeira azul e o incidente da Direção de Prova, e que o 409 só vale para o mesmo exemplo; o texto passa a dizer o que o código faz (era: "nova alertas/nivel-de-falacao: `alerts.chatter` escolhe o nível geral de falação entre "pouco", "normal" e "muito", com…")
- Contrato emendado, interface/restaurar-padrao-por-secao: a revisão independente mostrou que calar pelo nível tirava a bandeira azul e o incidente da Direção de Prova, e que o 409 só vale para o mesmo exemplo; o texto passa a dizer o que o código faz (era: "nova interface/restaurar-padrao-por-secao: Cada seção das Configurações tem "Restaurar padrão", que pede confirmação nu…")
