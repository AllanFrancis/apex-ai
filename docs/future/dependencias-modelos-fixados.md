**Programa:** pendencias-do-code-review
**Ordem:** 5

O que é: fixar o que entra na instalação e no instalador oficial. Hoje `requirements.txt` só tem `>=`, sem teto nem lock: a primeira instalação pelo `.bat` e a build pegam o que houver de mais novo. `Pillow` (build) e `huggingface_hub` (`scripts/fetch_models.py`) não estão declarados. Os modelos embutidos vêm de `resolve/main` (Piper) e de `snapshot_download` sem `revision` (Whisper), conferidos só pelo tamanho mínimo: o que estiver lá no dia da build entra no instalador assinado.

Achado no code review de 31/12/2026, por leitura. `cryptography` já foi declarada na SPEC-20261231-1522. Falta: teto de versão maior nas dependências centrais (numpy, pywebview, PySide6, google-genai) ou lockfile para a build, e `revision` por commit com SHA-256 dos arquivos de modelo.

Junto, suspeita não testada: `scripts/apex_ai_installer.iss` não tem `AppMutex` nem `InitializeUninstall`; desinstalar com o app na bandeja deixa `app\` pela metade.

Áreas: distribuicao. Porte provável: M.
