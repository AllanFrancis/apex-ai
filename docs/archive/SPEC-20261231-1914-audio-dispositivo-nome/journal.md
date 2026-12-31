# Journal

O que aconteceu nesta SPEC e por quê, na ordem. Só cresce. O que vale hoje está no main.md e nas áreas.

- 2026-12-31 19:14 · **modelo** — `servidor-sem-bloqueio-laco` está mergeada na `main` local (`3df985c`) e `audio-dispositivo-nome` (10 de 23) está em execução.
- 2026-12-31 19:17 · **decisão** — o nome identifica um dispositivo pela ordem de host API MME > DirectSound > WASAPI > demais, e a lista mostra só a primeira com dispositivos; MME é a que converte taxa de amostragem na entrada (a escuta abre a 16 kHz) e é o caminho de saída já testado; custo: nome cortado em 31 caracteres
- 2026-12-31 19:21 · **descoberta** — a suspeita do DirectSound procede. interrupt_speech so chamava sd.stop() com _directsound_active ligado, e o sinal era ligado antes de sd.play() criar o stream: a interrupcao nesse intervalo parava nada e a fala tocava inteira; alem disso sd.play abria e fechava fora do PORTAUDIO_LOCK. Trocado por stream de callback proprio, aberto e fechado no lock, que confere o cancelamento a cada 20 ms
