# Journal

O que aconteceu nesta SPEC e por quê, na ordem. Só cresce. O que vale hoje está no main.md e nas áreas.

- 2027-01-01 19:17 · **decisão** — layout do LMU reconhecido pelo tamanho publicado do mapeamento mais a sanidade do conteúdo, porque o cabeçalho não traz constante de versão e o formato de gameVersion não é conhecido; o valor vai para o log
- 2027-01-01 19:17 · **decisão** — LMU detectado pelo processo, não pela memória: sem Enable Plugins ela não existe, e outro programa pode segurá-la depois que o jogo fecha
- 2027-01-01 19:17 · **decisão** — docstrings da biblioteca MIT ficaram de fora porque repetem de perto os comentários do cabeçalho oficial, que não pode ser redistribuído
- 2027-01-01 19:23 · **aviso automático** — Revisão da SPEC lmu-3-ler-lmu: 10 achados, nenhum bloqueia, 7 importam e 3 são menores. `lap_fuel.py` bate linha a linha com o que saiu de `iracing_client.py`, e as recusas só valem para jogo sem `pit.commands` ou `pit.chat`. Falta não deixar a posição recuar entre pontuações. `lmu_client.py:447`: sem telemetria do próprio carro (`own` None), `car_name` troca de identidade. O app trata como troca de carro: apaga voltas e referências do coach, abre outro relatório e zera alertas e conversa.
- 2027-01-01 19:24 · **modelo** — Dez achados do revisor corrigidos, com teste para cada um; 132 testes passam.
