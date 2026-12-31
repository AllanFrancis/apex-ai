# Feature: interface

**Keywords:** interface, janela, WebView2, pywebview, React, frontend, API REST, WebSocket, configurações, settings.yaml, Companion Dash, LAN, PIN, modo foco, All-in-One, bandeja, minimizar, fechar, tema, boas-vindas, PySide6, legacy
**Arquivos principais:** src/ui/desktop_v2.py, src/ui/web_bridge.py, src/ui/desktop/window.py, src/ui/desktop/settings_dialog.py, src/ui/desktop/dialogs.py, src/ui/desktop/help_dialog.py, src/ui/desktop/analytics_dialog.py, frontend/src/**, src/main.py, config/settings.default.yaml, tests/test_web_bridge_v2.py, tests/test_all_in_one_dashboard.py, tests/test_desktop_v2_tray.py, tests/test_onboarding_and_api_key.py
**Resumo:** A janela do app e o caminho entre ela e o Python: servidor local REST e WebSocket, telas React, gravação das configurações, painel no celular pela rede local, bandeja e a interface antiga em PySide6.

## Regras vigentes

- **escolha-da-interface** — Sem `--ui`, o app abre a interface React só se `frontend/dist/index.html` existir (ou houver `--ui-dev`) e o `webview` puder ser importado; se não, abre a PySide6. `--ui v2` e `--ui legacy` forçam a escolha.
- **servidor-so-local** — O servidor da interface escuta em `127.0.0.1`, numa porta livre sorteada a cada abertura, exceto com `--ui-dev`, que usa a 4780. A rede local só entra por um segundo listener, em `0.0.0.0`, aberto quando o Companion está ligado.
- **companion-desligado-por-padrao** — O Companion nasce desligado e somente leitura, na porta 4780. Ligar, desligar ou trocar a porta vale na hora; porta ocupada não derruba o app, só preenche o campo `error` de `/api/companion/info`.
- **lan-sem-administracao** — Quem não vem de loopback recebe 403, mesmo com PIN, nas rotas administrativas: ler e gravar configurações, abrir URL, gravar atalho PTT, trocar voz, prévia do OBS, resetar overlays, gerar PIN, abrir a janela All-in-One e testar IA.
- **lan-comanda-com-pin** — Pela rede local, `/api/pit`, `/api/command` e `/api/mic/toggle` exigem `allow_controls` ligado e o PIN de 4 dígitos, no cabeçalho `X-Apex-Pin` ou no campo `pin` do corpo. Com `allow_controls` desligado, nem o PIN certo passa. Loopback não precisa de PIN.
- **pin-automatico** — Salvar o Companion com `allow_controls` ligado e sem PIN válido gera um PIN de 4 dígitos. PIN fora do formato é ignorado e o anterior continua valendo.
- **pin-fora-da-rede** — O PIN só aparece em `/api/settings` e, para loopback, em `/api/companion/info` e `/api/companion/regenerate-pin`. O estado enviado pelo WebSocket e por `/api/state` nunca o inclui.
- **url-externa-permitida** — `/api/open-url` só abre os endereços da lista fixa, páginas do repositório do projeto no GitHub e vídeos do YouTube (`watch?v=` ou `youtu.be`); o resto recebe 400. Link novo na interface exige entrada nessa lista.
- **ritmo-do-websocket** — Conectado ao simulador, o quadro `fast` sai a cada 33 ms e o `state` completo a cada 6 quadros. No Modo Economia, `fast` a cada 100 ms e `state` a cada 5 quadros. Desconectado, os dois a cada 500 ms.
- **reconexao-da-tela** — A tela tenta reabrir o WebSocket 1 s depois de cada queda. Ao conectar, o servidor manda logo um `state` e um `fast`, sem esperar o próximo ciclo.
- **config-ao-vivo** — `apply_settings_update` aplica só o que veio no pedido, em memória e na hora, e regrava o `settings.yaml` inteiro. Overlays, regras e `ai.providers` são mesclados por chave; sem `_silent`, a mudança também aparece no feed.
- **config-que-pede-reinicio** — Só valem ao reabrir o app: `telemetry`, `coaching`, `hotkeys`, os limites e o cooldown de `alerts`, `audio.sample_rate`, `audio.cache_dir`, `ai.history_turns` e `ui.start_minimized_to_tray`. Com exceção do último, nenhum tem caminho de gravação pela interface.
- **limites-das-configuracoes** — Valor fora da faixa é ajustado ao limite: volume 0 a 100, fonte 85 a 135%, `piper_speed` 0,6 a 2,0, pausa da fala 0,5 a 2,5 s, sensibilidade do microfone no mínimo 0,002, margem do combustível automático 0 a 5 voltas, porta do Companion 1024 a 65535, descarga em espera no mínimo 5 s. A porta do OBS e a seção `overlays` são gravadas sem limite.
- **gravacao-atomica** — O `settings.yaml` é gravado num temporário e trocado com `os.replace`, em até 4 tentativas. Se todas falharem, o arquivo antigo fica, o valor segue só em memória e a API responde `ok` mesmo assim.
- **modo-economia-restaura** — Ligar o Modo Economia guarda STT, voz, OBS, Companion, coach de curvas e a lista de overlays ligados; troca o STT para Google e a voz para Edge (se disponível) e desliga o resto. Desligar devolve o que foi guardado.
- **fechar-encerra-o-app** — O X encerra o app, exceto quando `minimize_to_tray` está ligado (o padrão é desligado) e o ícone da bandeja existe: aí a janela só se esconde. "Sair do Apex AI" na bandeja e o pedido de uma nova instância encerram sempre.
- **boas-vindas-em-ordem** — Na abertura aparece um único modal: vídeo da versão se não foi visto, senão o tour se não foi concluído, senão o convite do Discord. Fechar um chama o próximo pendente, e o Discord só para de aparecer com "não mostrar de novo". As rotas `/dash`, `/focus` e `/allinone` não mostram nenhum.
- **tema-all-in-one-separado** — O painel All-in-One tem tema, fonte, densidade e cores próprios em `ui.all_in_one`, sem mexer no tema principal. Cor só em `#rrggbb` e nas chaves conhecidas; o resto é descartado, e `colors: {}` limpa as personalizadas.
- **salvar-so-o-que-mudou** — "Salvar e Aplicar" envia só o que foi mudado naquela tela, então volume, voz ou microfone trocados fora dela continuam como estão; o que não foi editado ali acompanha o valor atual do app a cada 5 s. (SPEC-20261231-1427)
- **fechar-principal-fecha-tudo** — Fechar a janela principal, quando ela não vai para a bandeja, fecha também a All-in-One e encerra o app. (SPEC-20261231-1427)
- **aviso-de-erro-inesperado** — Erro inesperado aparece como aviso no painel principal, com o resumo, o botão de abrir a issue preenchida no GitHub e o de fechar; os detalhes só são servidos ao próprio PC. (SPEC-20261231-1436)
- **falha-de-carga-aparece** — Em Configurações e Telemetria, resposta de erro ou falha de rede mostra mensagem com opção de tentar de novo em vez de travar em "Carregando" ou deixar a tela em branco; "salvas" só aparece quando o app confirmou, e as chaves digitadas só são limpas nesse caso. Na Telemetria, detalhe e debriefing que chegam de uma sessão que não é mais a selecionada são descartados. (SPEC-20261231-1522)
- **entrada-com-tipo-errado** — Corpo ou seção com tipo errado em qualquer rota (`alerts: null`, volume infinito, porta do OBS nula ou fora de 1 a 65535, overlay que não é objeto, corpo que não é objeto) responde 400 e não aplica nada; as páginas locais do OBS só são regravadas depois de o servidor abrir a porta. (SPEC-20261231-1522)
- **gravacoes-em-ordem** — Dois salvamentos quase juntos deixam no `settings.yaml` o estado mais novo; a gravação segue a ordem em que as mudanças foram aplicadas. (SPEC-20261231-1522)
- **bandeja-que-falha-mostra-a-janela** — Com "iniciar minimizado" ligado, se o ícone da bandeja não pôde ser criado a janela aparece. (SPEC-20261231-1522)

## Decisões arquiteturais ativas

- **quadro-rapido-fora-do-react** — Os quadros `fast` ficam num `ref` com assinantes, e não no estado do React, para gastar pouca CPU e manter os canvas fluidos. Trade-off: quem precisa do valor ao vivo chama `subscribeFast` e escreve direto no DOM ou no canvas.
- **bandeja-winforms** — A interface React usa um `NotifyIcon` do WinForms, preso à janela do pywebview, e a antiga usa `QSystemTrayIcon`. Mudança na bandeja ou no fechamento precisa ser feita nas duas.
- **rascunho-contra-o-valor-do-app** — a tela de Configurações compara o que mostra com o último valor recebido do app; campo não editado segue o app, e campo editado vence no salvar mesmo que tenha mudado fora. (SPEC-20261231-1427)
- **aviso-de-erro-em-duas-partes** — o estado ao vivo leva só um número, porque também chega ao celular na rede local; o texto do erro vem de uma rota que só atende o próprio PC, um erro por vez, até cinco guardados. (SPEC-20261231-1436)
- **um-envio-por-cliente** — cada cliente do WebSocket tem a sua tarefa de envio com prazo de 1 s; quem ainda não terminou o envio anterior perde o quadro, quem estoura é abortado. (SPEC-20261231-1522)
- **validar-antes-de-aplicar** — `apply_settings_update` confere o pedido inteiro e levanta `ValueError` sem aplicar nada; valor não numérico em campo numérico e seção `null`, antes ignorados em silêncio, são recusados. Quem chama trata o erro (a ponte responde 400, o diálogo antigo mostra a mensagem). (SPEC-20261231-1522)
- **aviso-de-salvamento-parcial** — quando o `.env` não grava, a resposta do PATCH traz `warning` e a tela mantém as chaves digitadas; o aviso fica em `app.last_settings_warning`, que é do último salvamento e pode se misturar em dois salvamentos simultâneos. (SPEC-20261231-1522)

## Gotchas

- **rota-nova-na-lista** — A proteção da rede local compara método e caminho exatos com `_LAN_ADMIN_ROUTES` e `_LAN_CONTROL_ROUTES`. Toda rota nova precisa ser classificada ali, com um teste que confira a recusa pela rede.
- **settings-yaml-editado-a-mao** — O app não relê o `settings.yaml` depois de aberto: qualquer gravação pela interface sobrescreve o que foi editado à mão no arquivo e apaga os comentários.
- **estado-publico-tem-efeito** — O histórico de combustível e o cronômetro do último pit são calculados dentro de `build_state_payload`. Sem ninguém conectado ao WebSocket nem lendo o estado, eles não andam.
- **parametro-window-do-evento** — O pywebview decide o que passar ao ouvinte pelo nome do parâmetro. `setup_on_ui_thread` precisa receber `window`; com outro nome, a bandeja não é criada.
- **esconder-com-begininvoke** — Ao fechar para a bandeja, a janela é escondida com `BeginInvoke`, depois que o `on_closing` já devolveu `False`, e não dentro do próprio evento.
- **foco-nao-pede-pin** — Só `/dash` tem a janela de digitar o PIN. `/focus` usa o que estiver no `sessionStorage` da mesma aba; aberto direto pelo QR Code, o comando falha com 403 até o PIN ser digitado no `/dash`.
- **ia-incompleta-no-websocket** — `ai.providers`, `ai.provider_priority` e `voice.silence_timeout_sec` estão no tipo `ApexState`, mas só chegam por `/api/settings`. No `state` do WebSocket eles vêm `undefined`.
- **dist-define-o-que-abre** — Mudança em `frontend/src` só aparece no app depois de compilar o `frontend/dist`; os testes que leem os `.tsx` passam mesmo com o `dist` velho.
- **campo-novo-na-tela** — campo novo editável nas Configurações precisa entrar em `buildSettingsPayload`, senão a edição não é enviada. (SPEC-20261231-1427)
- **companion-na-porta-local** — com a porta do Companion igual à porta local (modo dev), desligá-lo não derruba conexão nenhuma, porque não há como distingui-las. (SPEC-20261231-1522)
- **prova-do-frontend-le-o-fonte** — os componentes React não têm teste de renderização; a prova são funções puras em `frontend/src/config/uiGuards.ts` e testes pytest que conferem trechos do `.tsx`, e esses quebram ao renomear o trecho. (SPEC-20261231-1522)
- **crlf-esconde-a-prova** — arquivo de teste gravado com CRLF não é lido pelo `specctl` como prova das regras; os testes do projeto são LF. (SPEC-20261231-1522)

## Alternativas consideradas e rejeitadas
