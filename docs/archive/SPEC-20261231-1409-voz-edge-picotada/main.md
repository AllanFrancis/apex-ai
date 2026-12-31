# SPEC-20261231-1409-voz-edge-picotada: Voz edge picotada

**Porte:** M | **Áreas:** voz | **Branch:** spec/correcoes-do-levantamento | **Base:** main
**Programa:** correcoes-do-levantamento
**Ordem:** 6

## Pedido

> A voz Edge toca com cerca de 80 ms de silêncio a cada 200 ms no dispositivo padrão do Windows. A Edge entrega blocos de 200 ms e `_play_winmm_cancellable` (`src/audio/player.py`) espera 80 ms de folga em cada um, desde o commit 7ab09c6. O Modo Economia usa a Edge. Confirmado lendo; falta ouvir.
>
> A interrupção da fala precisa continuar imediata (`tests/test_interrupcao_fala_windows.py`).
>
> Relacionado: com a Edge e sem internet, a fala se perde, inclusive alerta crítico, sem cair para a Piper. Só lido.

## Contrato

- [x] nova voz/fala-sem-picote: No dispositivo padrão, os blocos de uma fala que já chegaram tocam juntos, sem silêncio entre eles; a fala da Edge toca inteira de uma vez, e interromper continua cortando na hora.
- [x] nova voz/reserva-sem-internet: Se a voz online (Edge ou Gemini) falha ou não devolve áudio antes de começar a tocar, a mesma fala sai numa voz Piper instalada, a escolhida pelo usuário ou a primeira do catálogo em português do Brasil; sem nenhuma instalada, a fala se perde e o erro vai para o log (suposto).
- [x] nova voz/pausa-da-voz-online: Depois de uma falha da voz online, as falas dos 30 s seguintes vão direto para a Piper de reserva, para um alerta não esperar outro tempo esgotado; passado esse prazo, a voz online é tentada de novo (suposto).
- [x] muda voz/modelos-em-espera: Com o simulador desconectado por 45 s (`performance.auto_unload_standby_sec`, mínimo de 5 s), os modelos de voz, inclusive a Piper de reserva, e o cache de falas saem da memória, exceto se o engenheiro estiver falando; ao conectar, eles voltam a ser carregados.
- [x] nova voz/limite-da-voz-gemini: A voz Gemini desiste depois de 10,5 s sem receber dados, em vez de esperar para sempre (suposto).

## Memória

- voz armadilha folga-do-winmm: cada chamada ao `PlaySoundW` termina com 80 ms de folga para o dispositivo esvaziar; repartir uma fala em blocos pequenos transforma essa folga em silêncio audível.
- voz decisão reserva-local-na-falha: a reserva da voz online é só a Piper, criada na primeira falha e guardada até o app ficar ocioso; perde-se a voz escolhida por pelo menos 30 s, em troca de o alerta não esperar outro tempo esgotado.
- voz rejeitado encurtar-a-folga-do-winmm: tirar os 80 ms cortaria o fim das frases, porque o WinMM não avisa quando o dispositivo terminou.

## Fora

- Falha no meio de uma fala que já começou a tocar: o resto da frase continua se perdendo.
- Ouvir a fala no alto-falante: a prova é pela duração do áudio entregue ao Windows.

## Fechamento

2026-12-31 14:11 · branch spec/correcoes-do-levantamento · base 3dffbd802a

- Contrato: 5 de 5 com prova
- Regras que já valiam e ganharam teste: voz/interrupcao-da-fala
- Suíte completa: 665 testes em 47,0 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: voz (+fala-sem-picote, +reserva-sem-internet, +pausa-da-voz-online, ~modelos-em-espera, +limite-da-voz-gemini, armadilha folga-do-winmm, decisão reserva-local-na-falha, rejeitado encurtar-a-folga-do-winmm)
