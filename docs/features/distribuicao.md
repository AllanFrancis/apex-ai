# Feature: distribuicao

**Keywords:** build, instalador, release, assinatura, ed25519, sha-256, atualização, integridade, preflight, instância única, crash, inno setup, portátil, user_data, modelos, coletor de lixo
**Arquivos principais:** scripts/build_release.py, scripts/apex_ai_installer.iss, scripts/fetch_models.py, src/updater/**, src/diagnostics/**, src/version.py, src/preflight.py, src/main.py, abrir_engenheiro.bat, abrir_engenheiro_mock.bat, tests/test_updater_and_integrity.py, tests/test_crash_reporter_and_welcome.py, tests/test_py314_gc_crash_fix.py, tests/test_close_and_single_instance.py
**Resumo:** Como o app é gerado, instalado, atualizado e iniciado, e como ele se protege de falhas.

## Regras vigentes

- **release-exige-chave** — A build oficial só começa com `.signing_keys/apex_ai_release.pem` presente; ela gera instalador, ZIP portátil, `release_manifest.json` assinado e `SHA256SUMS.txt` em `builds/v<versão>/`, e confere assinatura e hashes no fim.
- **build-local-sem-assinatura** — `--local` dispensa a chave e gera só `ApexAI-Setup-<versão>-local.exe`, sem ZIP, manifesto nem `build_integrity.json`; o app instalado por ele se declara "Build não oficial".
- **pacote-sem-preferencias-do-dev** — O pacote leva só `config/settings.default.yaml`; sem ele a build falha antes de empacotar, e o `settings.yaml` da máquina não entra no pacote nem como reserva (SPEC-20261231-1653)
- **frontend-compilado-antes** — A build falha sem `frontend/dist/index.html`; ela não compila a interface nem confere se está em dia com `frontend/src`.
- **modelos-embutidos** — O instalador leva só a voz Piper `pt_BR-faber-medium` e o Whisper `base`, baixados de um commit fixo de cada repositório do Hugging Face (`revision`), nunca de `main`; a build confere o SHA-256 dos seis arquivos de modelo mesmo quando já estão em `models/`, baixa de novo o que falta ou difere e para com erro, sem empacotar, se algum arquivo não tiver o hash esperado. (SPEC-20261231-1803)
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
- **crash-mascarado** — Mensagem, traceback, log e link de issue passam por `sanitize_text`, que troca o usuário em `X:\Users\<nome>`, inclusive nome com espaço, e as chaves nos formatos `AIza`, `AQ.`, `gsk_`, `sk-or-v1-`, `xai-`, `sk-` e em `<PROVEDOR>_API_KEY[_N]=`; provedor novo exige incluir o formato e o nome ali. (SPEC-20261231-1436)
- **crash-repetido** — Erro com o mesmo tipo e local do último avisado, em menos de 6 s, não gera outro aviso na interface, mas o log em `logs/crashes/` e a mensagem no terminal saem todas as vezes.
- **protecao-gc-python-314** — No Python 3.14.0 a 3.14.4, os processos Qt (interface legada e host de overlays) desligam o coletor automático e coletam na thread Qt a cada 10 s e 2,5 s; nas outras versões o coletor fica como está.
- **codigos-do-preflight** — `src.preflight` sai com 1 para Python abaixo de 3.11 e 2 para dependência ausente; o `.bat` usa essa diferença para mandar refazer a `.venv` ou instalar os pacotes, e com `--check-only` ele não cria nem instala nada.
- **atualizar-pela-interface** — Com versão nova assinada na release, o botão da atualização baixa o instalador, mostra o andamento, confere assinatura Ed25519 e SHA-256, abre o instalador e encerra o app para ele reabrir atualizado. Falhou qualquer etapa, nada é instalado, o app continua aberto e o motivo aparece. Release sem instalador ou manifesto só oferece a página do GitHub. (SPEC-20261231-1436)
- **instalar-so-pelo-pc** — A instalação só é aceita da janela do app no próprio PC, uma por vez, e quem decide a versão é o app, não o pedido. (SPEC-20261231-1436)
- **falha-fatal-sai-com-erro** — Falha que impede o app de continuar encerra o processo com código 1, e o `abrir_engenheiro.bat` mostra o aviso e espera; fechar normalmente ou com Ctrl+C sai com 0. (SPEC-20261231-1436)
- **versao-unica** — `pyproject.toml` e `src/version.py` trazem a mesma versão, e o README diz o número real de overlays e de fontes do OBS. (SPEC-20261231-1436)
- **codigo-fonte-nao-instala** — Rodando do código-fonte, a atualização só oferece a página do GitHub, porque o instalador criaria outra cópia do app sem mexer na pasta do projeto (suposto). (SPEC-20261231-1436)
- **fechar-o-dialogo-cancela** — Fechar o diálogo de atualização da interface antiga durante o download cancela: o instalador não é aberto nem o app encerrado. (SPEC-20261231-1522)
- **download-incompleto** — Download que termina com menos bytes que o anunciado é apagado e relatado como "download incompleto, tente de novo", não como falha de segurança; o arquivo é baixado com nome provisório e renomeado no fim; instaladores de outras versões na pasta temporária são apagados antes de um novo download. (SPEC-20261231-1522)
- **tag-fora-do-padrao** — Tag com dois números ("v2.2") vale como "2.2.0"; texto que não começa pela versão ("release-2026.12.31") não é versão e não é oferecido. (SPEC-20261231-1522)
- **settings-invalido-nao-trava** — `settings.yaml` ilegível ou que não é um mapa é guardado como `settings.yaml.corrompido`, o app abre com os padrões e avisa. (SPEC-20261231-1522)
- **settings-fora-do-git** — `config/settings.yaml` não é versionado e está no `.gitignore`; o repositório traz só `config/settings.default.yaml`, e nenhum teste lê o `settings.yaml` da máquina. (SPEC-20261231-1653)
- **settings-nasce-do-padrao** — Faltando o arquivo de configuração, ele nasce como cópia de `config/settings.default.yaml` antes de o app abrir, em código-fonte e empacotado: pelo `abrir_engenheiro.bat` (menos com `--check-only`, que não cria nada), por `python -m src.main` e pelos utilitários `src.telemetry.monitor` e `src.audio.tts_client`; arquivo que já existe nunca é substituído, e o `.bat` trata a falta de `settings.default.yaml` como projeto incompleto. (SPEC-20261231-1653)
- **dependencias-com-teto** — Toda linha de `requirements.txt` e de `requirements-build.txt` tem versão mínima e teto abaixo da próxima versão maior (`>=X,<N`), e o teto nunca exclui a versão instalada e testada na `.venv`; o que só a build usa (PyInstaller, Pillow e huggingface_hub) é declarado em `requirements-build.txt`, que inclui o `requirements.txt` (SPEC-20261231-1803)
- **desinstalar-com-app-aberto** — Todo processo do app empacotado mantém o mutex `ApexAI_Running` enquanto vive, e o desinstalador não começa com ele presente: pede para fechar o app (inclusive na bandeja) e repetir, ou cancelar; em modo silencioso espera até 10 s e desiste sem apagar nada (SPEC-20261231-1803)

## Decisões arquiteturais ativas

- **zip-portatil** — A release oficial traz um ZIP além do instalador, como alternativa para quem não quer rodar um instalador `.exe`.
- **icone-com-hash-no-nome** — O ícone é instalado como `apex_ai_<hash>.ico` e os atalhos apontam para ele. Um caminho novo a cada troca de ícone contorna o cache do Windows Explorer.
- **poda-do-pacote** — Depois do PyInstaller, `_prune_frozen_app` apaga dados e binários sem uso no Windows em pt-BR (pocketsphinx, FLAC de outros sistemas, idiomas do Piper, `opengl32sw.dll`, `hf_xet`), para reduzir o tamanho.
- **saida-por-porta-local** — O pedido de saída entre instâncias vai por uma porta aleatória em 127.0.0.1, com token sorteado a cada abertura e gravado no arquivo de instância. Pedido que chega antes de a janela existir fica guardado e é atendido quando ela registra a função de sair.
- **instalador-antigo-removido** — o instalador antigo em Python saiu do projeto em 31/12/2026 a pedido do usuário; mudança na instalação vai em `apex_ai_installer.iss`. (SPEC-20261231-1436)
- **versao-quem-diz-e-a-release** — o pedido de instalar não leva versão nem endereço; o app consulta a release oficial de novo na hora, ao custo de uma consulta a mais. (SPEC-20261231-1436)
- **erro-de-leitura-nao-e-corrupcao** — só YAML inválido ou que não é mapa troca o `settings.yaml` pelos padrões; arquivo em uso ou sem permissão, e cópia `.corrompido` que não pôde ser guardada, param a abertura sem tocar no arquivo. (SPEC-20261231-1522)
- **limpeza-so-na-pasta-padrao** — instaladores de outras versões só são apagados em `%TEMP%\ApexAI_Update`, e só subpastas diretas; sem `Content-Length` não há conferência de tamanho, quem decide é o hash. (SPEC-20261231-1522)
- **uma-funcao-cria-o-settings** — `ensure_settings_file` em `src/telemetry/monitor.py` atende o `src.main` (fonte e empacotado) e os dois utilitários de terminal; o `.bat` repete a cópia com `copy` só para o caso de o Python ainda não ter rodado, e os dois nunca trocam arquivo existente. (SPEC-20261231-1653)
- **build-falha-sem-o-padrao** — sem `settings.default.yaml` a build para com erro em vez de procurar reserva; perde-se a build a partir de uma árvore sem o arquivo padrão, que não é um estado válido do repositório. (SPEC-20261231-1653)
- **teto-em-vez-de-lockfile** — as dependências ganharam teto abaixo da próxima versão maior em vez de lockfile; versões menores novas ainda entram numa instalação nova, e o que foi testado continua sendo só o que está na `.venv`. (SPEC-20261231-1803)
- **hash-substitui-tamanho-minimo** — o tamanho mínimo dos modelos saiu; quem decide é o SHA-256 da tabela `MODEL_SHA256` em `scripts/fetch_models.py`, conferido antes do download, depois dele e de novo na cópia para o pacote. (SPEC-20261231-1803)
- **mutex-so-no-empacotado** — `ApexAI_Running` é criado só pelo `.exe`, logo no início de `main()` e antes do desvio do host de overlays; rodar pelo código-fonte não bloqueia a desinstalação da cópia instalada. (SPEC-20261231-1803)

## Gotchas

- **atualizacao-vem-do-projeto-original** — `src/version.py` aponta para `ErikPervious/apex-ai`. Uma build `--local` de um fork com versão menor oferece a release de lá, e instalá-la troca a pasta `app\`, com as mudanças do fork.
- **hash-cobre-so-o-exe** — `build_integrity.json` guarda o hash do `ApexAI.exe`; DLLs, interface, modelos e configuração em `_internal\` não são conferidos ao abrir.
- **portatil-atualiza-a-instalada** — O atualizador chama o instalador sem informar pasta. Quem usa o ZIP portátil ganha uma cópia instalada, e a pasta portátil continua na versão antiga.
- **diretorio-atual-trava-app** — Um instalador iniciado com diretório atual dentro de `app\` impede a troca da pasta (WinError 32). Por isso `launch_verified_installer` o abre a partir da pasta do download.
- **parenteses-e-crlf-no-bat** — Um `)` sem escape num `echo` dentro de bloco `if` faz o `cmd` encerrar antes de abrir o app, e os testes exigem quebra de linha CRLF em `abrir_engenheiro.bat`.
- **sem-console-no-empacotado** — O `.exe` não tem stdout nem stderr. O que seria impresso vai para `user_data\logs\apex_ai_runtime.log`, e falha nativa (access violation) para `apex_ai_native_crash.log`, que não passa pela máscara de chaves e usuário.
- **pull-apaga-o-settings** — o commit que tira `config/settings.yaml` do índice faz o git apagar o arquivo do disco de quem atravessa esse commit com `pull`, `merge` ou `checkout` (para o git ele foi removido); o app recria do padrão, mas as preferências antigas só voltam de cópia guardada antes. (SPEC-20261231-1653)
- **settings-relativo-a-pasta-atual** — em código-fonte o caminho padrão `config/settings.yaml` é relativo à pasta de onde o Python foi chamado, e o padrão vem da raiz do repositório; rodar `python -m src.main` de outra pasta cria ali um `config/settings.yaml` novo. (SPEC-20261231-1653)
- **trocar-revisao-do-modelo** — mudar `PIPER_REVISION` ou `WHISPER_REVISION` sem trocar os seis hashes faz a build parar; os valores vêm de `https://huggingface.co/api/models/<repo>/tree/<commit>` (`lfs.oid` nos arquivos grandes) ou do `sha256sum` do arquivo baixado, e os JSON pequenos não têm SHA-256 na API. (SPEC-20261231-1803)
- **versao-antiga-sem-mutex** — desinstalador de versão anterior a esta não confere nada, e o app antigo não cria o mutex; a proteção só vale a partir da primeira versão instalada com os dois lados. (SPEC-20261231-1803)
- **vozes-extras-sem-hash** — as vozes que o app baixa pela interface (área voz) continuam sem revisão fixa nem hash; só os dois modelos embutidos no instalador são conferidos. (SPEC-20261231-1803)

## Alternativas consideradas e rejeitadas

- **instalador-pyinstaller-onefile** — O instalador em PyInstaller `--onefile` com PowerShell causava falso positivo heurístico em antivírus; foi trocado pelo Inno Setup 6.
- **reserva-do-settings-na-build** — manter `git show HEAD:config/settings.yaml` ou o arquivo do disco como reserva; o primeiro deixa de existir no commit e o segundo empacotaria as preferências pessoais de quem gera a build. (SPEC-20261231-1653)
- **criar-com-check-only** — fazer o `.bat` criar o arquivo também com `--check-only`; a regra `distribuicao/codigos-do-preflight` diz que esse modo não cria nada. (SPEC-20261231-1653)
- **appmutex-no-setup** — `AppMutex` no `[Setup]` também valeria na instalação, e na atualização silenciosa (`/SUPPRESSMSGBOXES`) a caixa "app aberto" responde Cancelar: a atualização abortaria se o app ainda estivesse saindo. Ficou `InitializeUninstall` com `CheckForMutexes`, e a instalação segue com `CloseApplications=force`. (SPEC-20261231-1803)
- **encerrar-o-app-na-desinstalacao** — matar `ApexAI.exe` pelo nome da imagem atingiria também a cópia portátil; o desinstalador pede para fechar e, em silêncio, espera 10 s e desiste. (SPEC-20261231-1803)
