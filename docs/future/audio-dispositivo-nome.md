**Programa:** pendencias-do-code-review
**Ordem:** 2

O que é: guardar o microfone e a saída de som pelo nome do dispositivo, não pelo índice do PortAudio. Para o piloto que pluga e tira headset: o índice muda entre execuções e a configuração salva passa a apontar para outro aparelho.

Achado no code review de 31/12/2026, por leitura: `frontend/src/views/SettingsView.tsx` grava `Number(e.target.value)` (o índice); `src/audio/player.py` e `src/audio/voice_listener.py` abrem pelo índice. A queda para o som padrão quando a saída escolhida não abre já foi corrigida na SPEC-20261231-1522; falta a causa.

Junto, do mesmo levantamento: no caminho DirectSound (`player.py`, `sd.play(..., blocking=True)`), o stream abre e fecha fora do `PORTAUDIO_LOCK` e uma interrupção que chega antes de o stream existir não corta a fala (suspeita; decisão `portaudio-em-serie`).

Áreas: voz, interface. Porte provável: M (interface, configurações, escuta e player; migração do valor salvo).
