# SPEC-20261231-1436-falhas-atualizacao: Falhas atualizacao

**Porte:** M | **Áreas:** distribuicao, telemetria, interface | **Branch:** spec/correcoes-do-levantamento | **Base:** main
**Programa:** correcoes-do-levantamento
**Ordem:** 11

## Pedido

> Robustez e distribuição:
>
> - Exceção no `_telemetry_loop` (`src/main.py`) encerra a leitura do simulador até reabrir o app. Confirmado lendo; sem caso real conhecido.
> - A interface v2 não mostra erros inesperados: `src/ui/desktop_v2.py` descarta o `crash_manager`. Confirmado lendo.
> - A atualização automática que o README anuncia só existe na interface antiga; na v2 o botão abre a página da release. Confirmado lendo.
> - Falha fatal encerra com código 0, e o `.bat` não avisa. Só lido.
> - `scripts/installer_gui.py` não mostra o erro quando a instalação falha; o arquivo não entra mais na build. Decidir se sai do projeto.
> - Versão divergente: `pyproject.toml` diz 2.0.1 e `src/version.py`, 2.1.0. README diz 9 overlays e 10 fontes do OBS; são 11 e 11.

## Contrato

- [x] nova telemetria/leitura-sobrevive-a-erro: Erro inesperado no ciclo de telemetria não encerra a leitura do simulador. Erro no mapa, na troca de sessão, no Auto-Fuel, no coach ou nos alertas afeta só aquela etapa naquela leitura; erro na própria leitura é tentado de novo em 1 s e, a partir da 3ª falha seguida, vale como simulador desconectado (suposto).
- [x] nova telemetria/erro-repetido-avisa-pouco: O mesmo erro da mesma etapa do ciclo de telemetria só é registrado e avisado de novo depois de 5 minutos (suposto).
- [x] nova interface/aviso-de-erro-inesperado: Erro inesperado aparece como aviso no painel principal, com o resumo, o botão de abrir a issue preenchida no GitHub e o de fechar; os detalhes só são servidos ao próprio PC.
- [x] nova distribuicao/atualizar-pela-interface: Com versão nova assinada na release, o botão da atualização baixa o instalador, mostra o andamento, confere assinatura Ed25519 e SHA-256, abre o instalador e encerra o app para ele reabrir atualizado. Falhou qualquer etapa, nada é instalado, o app continua aberto e o motivo aparece. Release sem instalador ou manifesto só oferece a página do GitHub.
- [x] nova distribuicao/instalar-so-pelo-pc: A instalação só é aceita da janela do app no próprio PC, uma por vez, e quem decide a versão é o app, não o pedido.
- [x] nova distribuicao/falha-fatal-sai-com-erro: Falha que impede o app de continuar encerra o processo com código 1, e o `abrir_engenheiro.bat` mostra o aviso e espera; fechar normalmente ou com Ctrl+C sai com 0.
- [x] muda distribuicao/crash-mascarado: Mensagem, traceback, log e link de issue passam por `sanitize_text`, que troca o usuário em `X:\Users\<nome>`, inclusive nome com espaço, e as chaves nos formatos `AIza`, `AQ.`, `gsk_`, `sk-or-v1-`, `xai-`, `sk-` e em `<PROVEDOR>_API_KEY[_N]=`; provedor novo exige incluir o formato e o nome ali.
- [x] nova distribuicao/versao-unica: `pyproject.toml` e `src/version.py` trazem a mesma versão, e o README diz o número real de overlays e de fontes do OBS.
- [x] entrega avisos: aviso de erro e janela de atualização vistos no navegador | manual: provocar um erro no app simulado, abrir a janela de atualização e simular falha
- [x] entrega instalador-antigo: `scripts/installer_gui.py` e os testes que só o exercitavam saem do projeto | manual: procurar o nome no repositório
- [x] nova distribuicao/codigo-fonte-nao-instala: Rodando do código-fonte, a atualização só oferece a página do GitHub, porque o instalador criaria outra cópia do app sem mexer na pasta do projeto (suposto).

## Memória

- distribuicao decisão instalador-antigo-removido: o instalador antigo em Python saiu do projeto em 31/12/2026 a pedido do usuário; mudança na instalação vai em `apex_ai_installer.iss`.
- distribuicao decisão versao-quem-diz-e-a-release: o pedido de instalar não leva versão nem endereço; o app consulta a release oficial de novo na hora, ao custo de uma consulta a mais.
- telemetria decisão ciclo-em-etapas: `_telemetry_tick` roda mapa, sessão, Auto-Fuel, coach e alertas como etapas isoladas; etapa nova entra por `_run_stage`, e o que vale por sessão, em `_reset_session_memory`.
- interface decisão aviso-de-erro-em-duas-partes: o estado ao vivo leva só um número, porque também chega ao celular na rede local; o texto do erro vem de uma rota que só atende o próprio PC, um erro por vez, até cinco guardados.
- projeto decisão fluxo-ciclo-da-telemetria: telemetria → box → voz → alertas. A cada leitura, nesta ordem: mapa e estado, troca de sessão, Auto-Fuel, coach de curvas e, 2 vezes por segundo, as regras de alerta. Cada etapa é isolada: erro numa delas é avisado e não para as outras nem a leitura.
- distribuicao esquecer installer-gui-fora-da-build: o arquivo saiu do projeto.
- distribuicao esquecer interface-v2-nao-baixa-atualizacao: a v2 agora baixa, confere e abre o instalador.

## Fora

- Baixar e instalar uma release de verdade: a prova usa release e chave falsas.

## Fechamento

2026-12-31 14:46 · branch spec/correcoes-do-levantamento · base 169c4eb4d7

- Contrato: 11 de 11 com prova
- Regras que já valiam e ganharam teste: interface/fechar-principal-fecha-tudo
- Suíte completa: 771 testes em 56,7 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: telemetria (+leitura-sobrevive-a-erro, +erro-repetido-avisa-pouco, decisão ciclo-em-etapas); interface (+aviso-de-erro-inesperado, decisão aviso-de-erro-em-duas-partes); distribuicao (+atualizar-pela-interface, +instalar-so-pelo-pc, +falha-fatal-sai-com-erro, ~crash-mascarado, +versao-unica, +codigo-fonte-nao-instala, decisão instalador-antigo-removido, decisão versao-quem-diz-e-a-release, esquecer, esquecer); projeto (decisão fluxo-ciclo-da-telemetria)
- Revisão: 9 achados
  - [bloqueia] src/diagnostics/crash_reporter.py:22: nome com espaço só é mascarado quando há barra depois dele. PermissionError em 'C:\Users\Joao Silva' vira 'C:\Users\<USER> Silva', e o sobrenome vai para o título e o link da issue (executado). Nome com apóstrofo (Joao D'Avila\x) também sobra, mesmo com barra. O contrato pede "inclusive nome com espaço" e os testes só cobrem o caminho com barra depois do nome → corrigido em src/diagnostics/crash_reporter.py, com o nome real da máquina, aspas e apóstrofo cobertos em teste
  - [importa] tests/test_telas_e_overlays.py:274: nenhum teste prova que a atualização encerra o app de verdade. Numa cópia sem a linha bridge.set_quit_callback(tray_ctrl.request_quit) de src/ui/desktop_v2.py:568, test_falhas_e_atualizacao, test_telas_e_overlays e test_desktop_v2_tray passam (53). O contrato pede que o app encerre depois de abrir o instalador → corrigido em tests/test_telas_e_overlays.py, que agora fecha o app pelo caminho da atualização
  - [importa] src/main.py:1631: _report_background_error roda dentro do except, sem proteção; se o próprio aviso falhar, a thread TelemetryLoop morre. Executado com stderr que recusa escrita (saída ligada a um programa que já fechou): o print de handle_exception lança OSError e a leitura para até reabrir o app. Caso raro, mas é o defeito que a regra leitura-sobrevive-a-erro quer eliminar → corrigido em src/main.py, o aviso que falha não derruba mais a leitura
  - [menor] src/main.py:1603: na 3ª falha de leitura só o estado do app vira desconectado; o cliente da SDK segue conectado e não zera o que acumulou, ao contrário de telemetria/sdk-congelada. Se a leitura volta na mesma volta, um trecho de box ou caution não visto pode entrar na média de consumo (só lido) → corrigido em src/main.py, a terceira falha também desconecta o cliente da SDK
  - [menor] src/ui/web_bridge.py:311: só o último erro fica guardado; duas etapas que falham na mesma leitura deixam o piloto ver apenas a segunda, e o log da primeira é sobrescrito, porque o nome do arquivo vai só até o segundo (crash_reporter.py:132) (só lido) → corrigido em src/ui/web_bridge.py e no nome do log, os erros esperam a vez
  - [menor] src/ui/web_bridge.py:1275: fechar o aviso apaga o erro atual sem conferir o seq; se outro erro chegar entre o último estado enviado e o clique, ele some sem ter sido visto (só lido) → corrigido em src/ui/web_bridge.py, fechar confere qual aviso estava na tela
  - [menor] frontend/src/components/UpdateModal.tsx:151: andamento e motivo da falha só aparecem se a última consulta ao GitHub deu certo. Fechar e reabrir a janela durante o download refaz a consulta; sem internet, a janela mostra só o erro da consulta e esconde o andamento ou o motivo da falha (só lido) → corrigido em frontend/src/components/UpdateModal.tsx
  - [menor] tests/test_falhas_e_atualizacao.py:197: o teste da ligação do crash_manager só procura o texto no arquivo; se a ligação for parar depois de webview.start, ele passa e nenhum aviso aparece (só lido) → corrigido em tests/test_telas_e_overlays.py, que confere a ligação com a janela aberta
  - [menor] docs/features/distribuicao.md:43: a regra installer-gui-fora-da-build e a lista de arquivos da linha 4 ainda tratam scripts/installer_gui.py como existente; a memória nova tem outro nome e não substitui a antiga, então confira no fechamento → corrigido no fechamento, as anotações antigas saem da área
- Conferido à mão, avisos: 1280 e 375 px no Edge sem janela, app simulado com alerta que sempre falha: o aviso aparece com resumo mascarado e botao da issue, a telemetria segue andando, e fechar o tira da tela; atualizacao falsa mostra andamento em 40% e, com assinatura recusada, 'Nada foi instalado' com o motivo e 'Tentar de novo'; sem erro no console nem rolagem lateral
- Conferido à mão, instalador-antigo: git grep installer_gui em src, scripts e README nao acha nada; os dois testes que o exercitavam sairam de tests/test_updater_and_integrity.py
- Exceções aceitas (as 25 verificacoes a menos em tests/test_updater_and_integrity.py eram dos dois testes que so exercitavam scripts/installer_gui.py, removido a pedido do usuario):
  - tests/test_updater_and_integrity.py: ficou com 25 verificações a menos
