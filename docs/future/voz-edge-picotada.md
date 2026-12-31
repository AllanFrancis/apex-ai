**Programa:** correcoes-do-levantamento
**Ordem:** 6

A voz Edge toca com cerca de 80 ms de silêncio a cada 200 ms no dispositivo padrão do Windows. A Edge entrega blocos de 200 ms e `_play_winmm_cancellable` (`src/audio/player.py`) espera 80 ms de folga em cada um, desde o commit 7ab09c6. O Modo Economia usa a Edge. Confirmado lendo; falta ouvir.

A interrupção da fala precisa continuar imediata (`tests/test_interrupcao_fala_windows.py`).

Relacionado: com a Edge e sem internet, a fala se perde, inclusive alerta crítico, sem cair para a Piper. Só lido.
