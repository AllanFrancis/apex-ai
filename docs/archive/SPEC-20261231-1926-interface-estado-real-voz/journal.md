# Journal

O que aconteceu nesta SPEC e por quê, na ordem. Só cresce. O que vale hoje está no main.md e nas áreas.

- 2026-12-31 19:26 · **modelo** — Pergunta nova: manter a lista só com MME, ou preferir WASAPI/DirectSound para ter o nome inteiro, com risco de a escuta a 16 kHz não abrir.
- 2026-12-31 19:29 · **decisão** — a fase da voz é calculada no Python (voice_state.py) a partir do status da escuta, do player e do app, e as telas só traduzem; evita cinco cascatas de if diferentes no React
