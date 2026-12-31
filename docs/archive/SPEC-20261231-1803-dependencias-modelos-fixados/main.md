# SPEC-20261231-1803-dependencias-modelos-fixados: Dependencias modelos fixados

**Porte:** M | **Áreas:** distribuicao | **Branch:** spec/dependencias-modelos-fixados | **Base:** main
**Programa:** pendencias-do-code-review
**Ordem:** 5

## Pedido

> O que é: fixar o que entra na instalação e no instalador oficial. Hoje `requirements.txt` só tem `>=`, sem teto nem lock: a primeira instalação pelo `.bat` e a build pegam o que houver de mais novo. `Pillow` (build) e `huggingface_hub` (`scripts/fetch_models.py`) não estão declarados. Os modelos embutidos vêm de `resolve/main` (Piper) e de `snapshot_download` sem `revision` (Whisper), conferidos só pelo tamanho mínimo: o que estiver lá no dia da build entra no instalador assinado.
>
> Achado no code review de 31/12/2026, por leitura. `cryptography` já foi declarada na SPEC-20261231-1522. Falta: teto de versão maior nas dependências centrais (numpy, pywebview, PySide6, google-genai) ou lockfile para a build, e `revision` por commit com SHA-256 dos arquivos de modelo.
>
> Junto, suspeita não testada: `scripts/apex_ai_installer.iss` não tem `AppMutex` nem `InitializeUninstall`; desinstalar com o app na bandeja deixa `app\` pela metade.
>
> Áreas: distribuicao. Porte provável: M.

## Contrato

- [x] muda distribuicao/modelos-embutidos: O instalador leva só a voz Piper `pt_BR-faber-medium` e o Whisper `base`, baixados de um commit fixo de cada repositório do Hugging Face (`revision`), nunca de `main`; a build confere o SHA-256 dos seis arquivos de modelo mesmo quando já estão em `models/`, baixa de novo o que falta ou difere e para com erro, sem empacotar, se algum arquivo não tiver o hash esperado.
- [x] nova distribuicao/dependencias-com-teto: Toda linha de `requirements.txt` e de `requirements-build.txt` tem versão mínima e teto abaixo da próxima versão maior (`>=X,<N`), e o teto nunca exclui a versão instalada e testada na `.venv`; o que só a build usa (PyInstaller, Pillow e huggingface_hub) é declarado em `requirements-build.txt`, que inclui o `requirements.txt` (suposto)
- [x] nova distribuicao/desinstalar-com-app-aberto: Todo processo do app empacotado mantém o mutex `ApexAI_Running` enquanto vive, e o desinstalador não começa com ele presente: pede para fechar o app (inclusive na bandeja) e repetir, ou cancelar; em modo silencioso espera até 10 s e desiste sem apagar nada (suposto)

## Memória

- distribuicao decisão teto-em-vez-de-lockfile: as dependências ganharam teto abaixo da próxima versão maior em vez de lockfile; versões menores novas ainda entram numa instalação nova, e o que foi testado continua sendo só o que está na `.venv`.
- distribuicao decisão hash-substitui-tamanho-minimo: o tamanho mínimo dos modelos saiu; quem decide é o SHA-256 da tabela `MODEL_SHA256` em `scripts/fetch_models.py`, conferido antes do download, depois dele e de novo na cópia para o pacote.
- distribuicao decisão mutex-so-no-empacotado: `ApexAI_Running` é criado só pelo `.exe`, logo no início de `main()` e antes do desvio do host de overlays; rodar pelo código-fonte não bloqueia a desinstalação da cópia instalada.
- distribuicao armadilha trocar-revisao-do-modelo: mudar `PIPER_REVISION` ou `WHISPER_REVISION` sem trocar os seis hashes faz a build parar; os valores vêm de `https://huggingface.co/api/models/<repo>/tree/<commit>` (`lfs.oid` nos arquivos grandes) ou do `sha256sum` do arquivo baixado, e os JSON pequenos não têm SHA-256 na API.
- distribuicao armadilha versao-antiga-sem-mutex: desinstalador de versão anterior a esta não confere nada, e o app antigo não cria o mutex; a proteção só vale a partir da primeira versão instalada com os dois lados.
- distribuicao armadilha vozes-extras-sem-hash: as vozes que o app baixa pela interface (área voz) continuam sem revisão fixa nem hash; só os dois modelos embutidos no instalador são conferidos.
- distribuicao rejeitado appmutex-no-setup: `AppMutex` no `[Setup]` também valeria na instalação, e na atualização silenciosa (`/SUPPRESSMSGBOXES`) a caixa "app aberto" responde Cancelar: a atualização abortaria se o app ainda estivesse saindo. Ficou `InitializeUninstall` com `CheckForMutexes`, e a instalação segue com `CloseApplications=force`.
- distribuicao rejeitado encerrar-o-app-na-desinstalacao: matar `ApexAI.exe` pelo nome da imagem atingiria também a cópia portátil; o desinstalador pede para fechar e, em silêncio, espera 10 s e desiste.

## Fora

- Vozes Piper extras que o app baixa pela interface (área voz): continuam como estão.
- `AppMutex` na instalação: a troca de versão continua fechando o app por `CloseApplications=force`.
- Conferir ao abrir o app os modelos já instalados (armadilha hash-cobre-so-o-exe).

## Desenho

- Tabela única de hashes em `scripts/fetch_models.py`; a build chama a mesma conferência antes e depois de copiar os modelos para a área de empacotamento.
- O mutex é criado em `src/diagnostics/single_instance.py` e o nome é lido pelo teste nos dois lados (Python e `.iss`).

## Fechamento

2026-12-31 18:09 · branch spec/dependencias-modelos-fixados · base 4acbeab64f

- Contrato: 3 de 3 com prova
- Suíte completa: 1576 testes em 98,5 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: distribuicao (~modelos-embutidos, +dependencias-com-teto, +desinstalar-com-app-aberto, decisão teto-em-vez-de-lockfile, decisão hash-substitui-tamanho-minimo, decisão mutex-so-no-empacotado, armadilha trocar-revisao-do-modelo, armadilha versao-antiga-sem-mutex, armadilha vozes-extras-sem-hash, rejeitado appmutex-no-setup, rejeitado encerrar-o-app-na-desinstalacao)
- Decidido sem o usuário: distribuicao/dependencias-com-teto, distribuicao/desinstalar-com-app-aberto
