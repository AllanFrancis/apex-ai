# Journal

O que aconteceu nesta SPEC e por quê, na ordem. Só cresce. O que vale hoje está no main.md e nas áreas.

- 2026-12-31 18:10 · **modelo** — Dependências: teto abaixo da próxima versão maior em todas as linhas, em vez de lockfile (suposto), e um `requirements-build.txt` novo com PyInstaller, Pillow e huggingface_hub.
- 2026-12-31 18:24 · **decisão** — a pausa do Auto-Fuel passou a vir de um sinal (out_signals em execute_actions -> pauses_auto_fuel em RoutedExecution e StrategyResponse); pedido de combustível que não marcou nada (sem média, valor inválido) deixa de pausar, como já fazia o /pit fuel auto. Antes, 'só abastece' sem média e sem tanque para completar pausava por acaso, porque a recusa tinha a palavra 'litros'.
- 2026-12-31 18:24 · **decisão** — abertura da confirmação é a fala confirm_open do PHRASE_BOOK (pick+mark, sem o nome do piloto); testes antigos que conferem o que foi feito fixam o estilo serio por fixture, os novos aceitam qualquer versão da lista.
