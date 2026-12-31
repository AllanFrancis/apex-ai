**Programa:** pendencias-do-code-review
**Ordem:** 9

O que é: o laço asyncio do servidor da interface (`src/ui/web_bridge.py`) para de enviar estado enquanto `apply_settings_update` segura o `_settings_lock` em operações lentas: `voice.stop()` (dois `join` de até 2 s), `obs_server.stop()` e a criação do TTS. Cada `build_state_payload` pega esse lock várias vezes. Passando de 3 s sem mensagem, o processo dos overlays se encerra e é relançado. Também rodam no laço a leitura dos arquivos de sessão e, a cada 15 s, a enumeração de controles (`detect_connected_wheel`).

Achado no code review de 31/12/2026: bloqueio lido no código; a pausa passar de 3 s é suspeita, não medida. Os handlers que chamavam `apply_settings_update` direto no laço foram ajustados na SPEC-20261231-1522; falta tirar as operações lentas de dentro do lock (aplicar fora, com o estado já decidido) e mover as leituras de disco para o executor (`interface/ritmo-do-websocket`).

Áreas: interface. Porte provável: M.
