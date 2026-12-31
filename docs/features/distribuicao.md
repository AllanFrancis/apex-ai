# Feature: distribuicao

**Keywords:** build, instalador, release, assinatura, ed25519, sha-256, atualização, integridade, preflight, instância única, crash, inno setup, portátil, user_data, modelos, coletor de lixo
**Arquivos principais:** scripts/build_release.py, scripts/apex_ai_installer.iss, scripts/fetch_models.py, scripts/installer_gui.py, src/updater/**, src/diagnostics/**, src/version.py, src/preflight.py, src/main.py, abrir_engenheiro.bat, abrir_engenheiro_mock.bat, tests/test_updater_and_integrity.py, tests/test_crash_reporter_and_welcome.py, tests/test_py314_gc_crash_fix.py, tests/test_close_and_single_instance.py
**Resumo:** Como o app é gerado, instalado, atualizado e iniciado, e como ele se protege de falhas.

## Regras vigentes

- **release-exige-chave** — A build oficial só começa com `.signing_keys/apex_ai_release.pem` presente; ela gera instalador, ZIP portátil, `release_manifest.json` assinado e `SHA256SUMS.txt` em `builds/v<versão>/`, e confere assinatura e hashes no fim.
- **build-local-sem-assinatura** — `--local` dispensa a chave e gera só `ApexAI-Setup-<versão>-local.exe`, sem ZIP, manifesto nem `build_integrity.json`; o app instalado por ele se declara "Build não oficial".
- **pacote-sem-preferencias-do-dev** — O pacote leva `config/settings.default.yaml`, não o `config/settings.yaml` da máquina, exceto quando o arquivo padrão não existe: aí a build usa o `settings.yaml` do último commit e, se o git falhar, o do disco.
- **frontend-compilado-antes** — A build falha sem `frontend/dist/index.html`; ela não compila a interface nem confere se está em dia com `frontend/src`.
- **modelos-embutidos** — O instalador leva só a voz Piper `pt_BR-faber-medium` e o Whisper `base`; se faltar um dos dois modelos, a build os baixa antes, e download menor que o mínimo (50 MB no `.onnx` da voz, 100 MB no `model.bin`) é recusado.
- **download-so-do-github-oficial** — O atualizador só baixa por HTTPS de `github.com/<repositório de src/version.py>/releases/` ou dos três domínios de arquivos do GitHub listados em `integrity.py`; outra URL é recusada antes da conexão.
- **instalador-verificado-antes-de-abrir** — O instalador baixado só é liberado se o manifesto tiver assinatura Ed25519 válida, a mesma versão da release e o SHA-256 do arquivo; release sem manifesto é bloqueada, e instalador com hash errado é apagado.
- **comparacao-de-versao** — Só os três números da versão contam: sufixo como `-beta` é ignorado, e release com os mesmos números não é oferecida; resposta 404 do GitHub vale como "sem atualização", sem erro.
- **integridade-avisa-nao-bloqueia** — Ao abrir, o app empacotado confere a assinatura de `build_integrity.json` e o SHA-256 do próprio `.exe`; se falhar, mostra o alerta e continua funcionando, e em código-fonte o resultado é sempre "verificado".
- **instalacao-por-usuario** — O instalador não pede administrador, usa `%LOCALAPPDATA%\ApexAI` por padrão e apaga a pasta `app\` inteira antes de copiar a versão nova; `user_data\` fica intacta na atualização e na desinstalação.
- **reabrir-apos-atualizar** — Em instalação silenciosa o app só reabre com `/RELAUNCH` (ou `--relaunch`); o instalador também aceita `--silent`, usado pelo atualizador das versões 1.2.0 e 2.0.0.
- **pasta-de-dados** — Empacotado, configuração, `.env`, logs, cache e sessões ficam em `%LOCALAPPDATA%\ApexAI\user_data`, mesmo se o app foi instalado em outra pasta; em código-fonte, ficam na raiz do repositório. Na primeira abertura empacotada, `settings.yaml` nasce do padrão do pacote e depois não é substituído.
- **modo-inicial** — Sem `--mode`, o app empacotado e o `abrir_engenheiro.bat` usam `iracing`; `python -m src.main` direto usa `telemetry.mode` da configuração.
- **instancia-nova-substitui-antiga** — Abrir o app pede à instância anterior que saia e espera até 3,5 s; depois só a encerra à força se o executável do processo for o mesmo gravado em `apex_ai.instance.json`, para não matar outro programa que herdou o PID.
- **copias-do-mesmo-exe** — Só no app empacotado, a instância nova também encerra todo processo que rode o mesmo `.exe`, inclusive o host de overlays órfão, exceto ela mesma e o processo pai.
- **instancia-unica-excecoes** — `--ask`, `--overlay-host` e `APEX_AI_ALLOW_MULTI_INSTANCE=1` não encerram a instância aberta nem gravam o arquivo de instância.
- **crash-mascarado** — Mensagem, traceback, log e link de issue passam por `sanitize_text`, que troca o usuário em `X:\Users\<nome>` e as chaves nos formatos `AIza`, `AQ.`, `gsk_`, `sk-or-v1-`, `xai-`, `sk-` e em `<PROVEDOR>_API_KEY[_N]=`; provedor novo exige incluir o formato e o nome ali.
- **crash-repetido** — Erro com o mesmo tipo e local do último avisado, em menos de 6 s, não gera outro aviso na interface, mas o log em `logs/crashes/` e a mensagem no terminal saem todas as vezes.
- **protecao-gc-python-314** — No Python 3.14.0 a 3.14.4, os processos Qt (interface legada e host de overlays) desligam o coletor automático e coletam na thread Qt a cada 10 s e 2,5 s; nas outras versões o coletor fica como está.
- **codigos-do-preflight** — `src.preflight` sai com 1 para Python abaixo de 3.11 e 2 para dependência ausente; o `.bat` usa essa diferença para mandar refazer a `.venv` ou instalar os pacotes, e com `--check-only` ele não cria nem instala nada.

## Decisões arquiteturais ativas

- **zip-portatil** — A release oficial traz um ZIP além do instalador, como alternativa para quem não quer rodar um instalador `.exe`.
- **icone-com-hash-no-nome** — O ícone é instalado como `apex_ai_<hash>.ico` e os atalhos apontam para ele. Um caminho novo a cada troca de ícone contorna o cache do Windows Explorer.
- **poda-do-pacote** — Depois do PyInstaller, `_prune_frozen_app` apaga dados e binários sem uso no Windows em pt-BR (pocketsphinx, FLAC de outros sistemas, idiomas do Piper, `opengl32sw.dll`, `hf_xet`), para reduzir o tamanho.
- **saida-por-porta-local** — O pedido de saída entre instâncias vai por uma porta aleatória em 127.0.0.1, com token sorteado a cada abertura e gravado no arquivo de instância. Pedido que chega antes de a janela existir fica guardado e é atendido quando ela registra a função de sair.

## Gotchas

- **interface-v2-nao-baixa-atualizacao** — O download verificado e a instalação silenciosa só são chamados pela interface legada (`UpdateDialog`). Na v2, que é a padrão, a verificação é manual e o botão abre a página da release no navegador.
- **atualizacao-vem-do-projeto-original** — `src/version.py` aponta para `ErikPervious/apex-ai`. Uma build `--local` de um fork com versão menor oferece a release de lá, e instalá-la troca a pasta `app\`, com as mudanças do fork.
- **hash-cobre-so-o-exe** — `build_integrity.json` guarda o hash do `ApexAI.exe`; DLLs, interface, modelos e configuração em `_internal\` não são conferidos ao abrir.
- **portatil-atualiza-a-instalada** — O atualizador chama o instalador sem informar pasta. Quem usa o ZIP portátil ganha uma cópia instalada, e a pasta portátil continua na versão antiga.
- **installer-gui-fora-da-build** — `scripts/installer_gui.py` é o instalador antigo. `build_release.py` não o usa; mudança na instalação vai em `apex_ai_installer.iss`, embora dois testes ainda exercitem o antigo.
- **diretorio-atual-trava-app** — Um instalador iniciado com diretório atual dentro de `app\` impede a troca da pasta (WinError 32). Por isso `launch_verified_installer` o abre a partir da pasta do download.
- **parenteses-e-crlf-no-bat** — Um `)` sem escape num `echo` dentro de bloco `if` faz o `cmd` encerrar antes de abrir o app, e os testes exigem quebra de linha CRLF em `abrir_engenheiro.bat`.
- **sem-console-no-empacotado** — O `.exe` não tem stdout nem stderr. O que seria impresso vai para `user_data\logs\apex_ai_runtime.log`, e falha nativa (access violation) para `apex_ai_native_crash.log`, que não passa pela máscara de chaves e usuário.

## Alternativas consideradas e rejeitadas

- **instalador-pyinstaller-onefile** — O instalador em PyInstaller `--onefile` com PowerShell causava falso positivo heurístico em antivírus; foi trocado pelo Inno Setup 6.
