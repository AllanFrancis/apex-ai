**Programa:** pendencias-do-code-review
**Ordem:** 6

O que é: quando a porta do servidor do OBS (4747) está ocupada, o `start()` devolve `False` e ninguém olha: a tela mostra "Servidor local iniciando na porta 4747..." para sempre e as fontes do OBS ficam em branco. Para quem transmite.

Achado no code review de 31/12/2026 (`src/obs/overlay_server.py`, `src/main.py`, `frontend/src/views/OverlaysObsView.tsx`). Proposta: guardar o erro, expor em `obs.error` no estado (como o Companion faz em `/api/companion/info`) e mostrar na tela, com nova tentativa ao trocar a porta. Campo novo no estado entra nos dois serializadores e em `types/telemetry.ts` (`fluxo-estado-na-tela`).

Áreas: overlays, interface. Porte provável: M.
