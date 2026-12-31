**Programa:** correcoes-do-levantamento
**Ordem:** 11

Robustez e distribuição:

- Exceção no `_telemetry_loop` (`src/main.py`) encerra a leitura do simulador até reabrir o app. Confirmado lendo; sem caso real conhecido.
- A interface v2 não mostra erros inesperados: `src/ui/desktop_v2.py` descarta o `crash_manager`. Confirmado lendo.
- A atualização automática que o README anuncia só existe na interface antiga; na v2 o botão abre a página da release. Confirmado lendo.
- Falha fatal encerra com código 0, e o `.bat` não avisa. Só lido.
- `scripts/installer_gui.py` não mostra o erro quando a instalação falha; o arquivo não entra mais na build. Decidir se sai do projeto.
- Versão divergente: `pyproject.toml` diz 2.0.1 e `src/version.py`, 2.1.0. README diz 9 overlays e 10 fontes do OBS; são 11 e 11.
