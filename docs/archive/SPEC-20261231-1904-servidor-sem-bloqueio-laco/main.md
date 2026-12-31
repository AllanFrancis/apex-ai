# SPEC-20261231-1904-servidor-sem-bloqueio-laco: Servidor sem bloqueio laco

**Porte:** M | **Áreas:** interface | **Branch:** spec/servidor-sem-bloqueio-laco | **Base:** main
**Programa:** pendencias-do-code-review
**Ordem:** 9

## Pedido

> O que é: o laço asyncio do servidor da interface (`src/ui/web_bridge.py`) para de enviar estado enquanto `apply_settings_update` segura o `_settings_lock` em operações lentas: `voice.stop()` (dois `join` de até 2 s), `obs_server.stop()` e a criação do TTS. Cada `build_state_payload` pega esse lock várias vezes. Passando de 3 s sem mensagem, o processo dos overlays se encerra e é relançado. Também rodam no laço a leitura dos arquivos de sessão e, a cada 15 s, a enumeração de controles (`detect_connected_wheel`).
>
> Achado no code review de 31/12/2026: bloqueio lido no código; a pausa passar de 3 s é suspeita, não medida. Os handlers que chamavam `apply_settings_update` direto no laço foram ajustados na SPEC-20261231-1522; falta tirar as operações lentas de dentro do lock (aplicar fora, com o estado já decidido) e mover as leituras de disco para o executor (`interface/ritmo-do-websocket`).
>
> Áreas: interface. Porte provável: M.

## Contrato

- [x] nova interface/aplicacao-lenta-fora-do-lock: `apply_settings_update` roda as operações lentas (ligar e parar a escuta de voz e o Push-to-Talk, abrir e parar o servidor do OBS, criar e descarregar o TTS, descarregar os modelos de voz no Modo Economia) sem segurar o `_settings_lock`; enquanto elas rodam, `get_public_settings` e `build_state_payload` respondem e o servidor da interface continua enviando `state` e `fast` no ritmo de `interface/ritmo-do-websocket`. A ordem não muda: confere tudo (recusa com `ValueError` sem aplicar nada), aplica, numera e grava o YAML; falha do `.env` segue como `warning`.
- [x] nova interface/aplicacoes-em-fila: duas chamadas simultâneas de `apply_settings_update` não se cruzam: a segunda só começa a aplicar quando a primeira terminou, inclusive as operações lentas dela, e o `settings.yaml` fica com as duas mudanças, na ordem em que foram aplicadas. A fila é um lock próprio (`_settings_apply_lock`), pego antes do `_settings_lock` e nunca o contrário (suposto)
- [x] nova interface/disco-fora-do-laco: o laço asyncio do servidor da interface não lê arquivo de sessão nem enumera controles: detalhe e debriefing de sessão leem telemetria e rádio no executor, e `wheel_info` do estado usa o último volante conhecido, renovado no executor a cada 15 s; até a primeira leitura terminar vem o volante genérico com `detected: false`. Fora do laço (chamada direta de `build_state_payload`), a detecção é feita na hora (suposto)

## Memória

- interface decisão dois-locks-na-configuracao: `_settings_apply_lock` é a fila das aplicações e fica preso a aplicação inteira; `_settings_lock` protege `self.settings` e é solto só em volta de cada operação lenta (`_settings_lock_released`, `_swap_tts_unlocked`), no ponto em que ela já rodava. Perde-se o retrato atômico: quem lê no meio de uma aplicação lenta pode ver a configuração dela pela metade até o próximo `state`.
- interface armadilha ordem-dos-locks-da-configuracao: a ordem é sempre fila e depois `_settings_lock`; chamar `apply_settings_update` segurando o `_settings_lock` inverte a ordem e pode travar com outra aplicação em curso. Operação lenta nova dentro da aplicação entra num `with self._settings_lock_released()`, senão volta a segurar o envio de estado.
- interface armadilha volante-generico-no-primeiro-estado: no laço do servidor o `wheel_info` vem de `_wheel_now`, que devolve o último volante conhecido; o primeiro `state` depois de abrir traz o genérico com `detected: false` e o seguinte já traz o detectado. `_active_wheel_model` repete a regra de `resolve_wheel_model` para não enumerar controles no laço: mudou uma, mude a outra.
- interface rejeitado aplicar-em-fases: reescrever `apply_settings_update` em decidir, aplicar e gravar, adiando as operações lentas para depois do lock, foi descartado: o Modo Economia lê o TTS, o OBS e o STT já trocados pelo mesmo pedido, e adiar mudaria o que ele guarda para restaurar.
- interface armadilha pausa-de-3s-nao-medida: a queda do processo dos overlays por 3 s sem mensagem durante um salvamento nunca foi medida no app real; a prova é o teste com operação lenta simulada, que sem a correção fica sem nenhum quadro enviado.

## Fora

- Gravação do `.env` e `strategist.configure_providers` continuam dentro do `_settings_lock`: são rápidas (arquivo pequeno, sem rede) e a demanda não as lista.
- Demais rotas que ainda fazem trabalho leve no laço (lista de vozes, demos da Ajuda, relatório de erro) não mudam.
- Medir no app real a pausa de 3 s que derruba o processo dos overlays: a prova é o teste com operação lenta simulada.

## Desenho

Dois locks. `_settings_apply_lock` dá a fila das aplicações e fica preso durante toda a aplicação; `_settings_lock` protege `self.settings` e é solto só em volta de cada operação lenta (`_settings_lock_released`), no mesmo ponto do código em que ela já rodava. Assim a sequência dentro de uma aplicação continua idêntica (o Modo Economia ainda enxerga o TTS e o OBS já trocados pelo mesmo pedido) e quem só lê não espera. Leitor que cai no meio de uma aplicação lenta pode ver a configuração dela pela metade por alguns instantes; o próximo `state` corrige.

## Fechamento

2026-12-31 19:13 · branch spec/servidor-sem-bloqueio-laco · base f4a803ad19

- Contrato: 3 de 3 com prova
- Regras que já valiam e ganharam teste: interface/gravacoes-em-ordem, interface/ritmo-do-websocket, overlays/host-nao-fica-orfao
- Suíte completa: 1764 testes em 135,1 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: interface (+aplicacao-lenta-fora-do-lock, +aplicacoes-em-fila, +disco-fora-do-laco, decisão dois-locks-na-configuracao, armadilha ordem-dos-locks-da-configuracao, armadilha volante-generico-no-primeiro-estado, rejeitado aplicar-em-fases, armadilha pausa-de-3s-nao-medida)
- Decidido sem o usuário: interface/aplicacoes-em-fila, interface/disco-fora-do-laco
