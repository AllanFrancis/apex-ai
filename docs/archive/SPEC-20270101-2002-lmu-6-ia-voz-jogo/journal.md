# Journal

O que aconteceu nesta SPEC e por quê, na ordem. Só cresce. O que vale hoje está no main.md e nas áreas.

- 2027-01-01 20:11 · **aviso automático** — Revisão da SPEC lmu-6-ia-voz-jogo: 9 achados (1 bloqueia, 5 importam, 3 menores), todos só no LMU e já registrados com `specctl review -`. [bloqueia] `c:\dev\apex-ai\src\actions\game_answers.py:63`: `box_advice` ignora a energia em silêncio quando ela é conhecida mas ainda não tem média (`avg_per_lap_pct` None) e a média de combustível já veio do histórico. [importa] `c:\dev\apex-ai\src\ai\strategist.py:1613`: sem IA, "quantos off-tracks eu tenho", "qual é o limite" e "estou no limite" caem em `spoken.incidents_reply`: "Você está com 0 incidentes, sem reparos pendentes.
- 2027-01-01 20:12 · **modelo** — Os 9 achados estão corrigidos, com teste para cada um.
