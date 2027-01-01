# SPEC-20261231-2357-ptt-hid-desconexao: Ptt hid desconexao

**Porte:** M | **Áreas:** voz | **Branch:** spec/ptt-hid-desconexao | **Base:** main
**Programa:** pendencias-do-code-review
**Ordem:** 1

## Pedido

> O que é: o Push-to-Talk por HID (Raw Input) fica preso quando o volante ou a button box desconecta com o botão apertado, e dois dispositivos iguais se atrapalham. Para o piloto que usa botão do volante como PTT.
>
> Achado no code review de 31/12/2026 (pedido: "faça um code-review desse projeto todo... caso a mudança seja grande crie spec future"), só por leitura, sem hardware:
> - `src/input/ptt.py` (`_RawHidReader`): registra só `RIDEV_INPUTSINK`, sem `RIDEV_DEVNOTIFY` nem `WM_INPUT_DEVICE_CHANGE`; a remoção do dispositivo nunca limpa `_pressed`. O PTT fica ativo sem prazo, a palavra de chamada para no modo `both`, e ao reconectar até 12 s de ruído vão para a transcrição. Complemento: encerrar o PTT sozinho ao atingir os 12 s (`voz/tamanho-da-gravacao`).
> - O estado de botões é indexado só por `vid:pid`: duas button boxes idênticas, ou duas coleções do mesmo dispositivo, sobrescrevem uma à outra e o PTT solta sozinho. Guardar por `hDevice` e publicar a união.
> - Atalho combinado entre backends (tecla + botão HID): `all_down` é calculado com o lock, mas os callbacks rodam fora dele e podem inverter aperto e soltura (`voz/atalho-combinado`). Suspeita.
> - Interface antiga (Qt): capturar um atalho cria outro `_RawHidReader`; ao terminar, o leitor do monitor pode deixar de receber `WM_INPUT` até reiniciar. A interface nova já para e religa o monitor. Suspeita.
>
> Áreas: voz. Porte provável: M. Precisa de conferência com volante real.

## Contrato

- [x] nova voz/ptt-hid-dispositivo-removido: No Push-to-Talk por HID, quando o Windows avisa que o volante ou a button box foi removido (`WM_INPUT_DEVICE_CHANGE` com `GIDC_REMOVAL`, pedido no registro com `RIDEV_DEVNOTIFY`), os botões e o D-Pad daquele dispositivo saem do estado e o Push-to-Talk solta como se o piloto tivesse soltado o botão: a gravação termina pelo caminho normal (transcreve o que foi dito até ali, ou descarta se tiver menos de 0,2 s), sem fala de erro; ao reconectar, o botão só volta a valer num aperto novo (suposto)
- [x] muda voz/tamanho-da-gravacao: A gravação para em 12 s, ou em 4,5 s quando fala por cima do engenheiro; o Push-to-Talk inclui até 0,56 s anteriores ao aperto, descarta, sem transcrever e sem fala, o aperto com menos de 0,2 s de áudio captado depois dele (os 0,56 s anteriores entram na gravação aceita e não contam nesse mínimo) e, ao chegar aos 12 s com o botão ainda apertado, termina sozinho e envia o que gravou; outro Push-to-Talk só começa num aperto novo.
- [x] nova voz/ptt-hid-estado-por-dispositivo: No Push-to-Talk por HID, os botões e o D-Pad são guardados por dispositivo do Windows (`hDevice`) e o que vale para o atalho, identificado por `vid:pid`, é a união deles: com duas button boxes iguais, ou duas coleções do mesmo aparelho, o botão conta como apertado enquanto estiver apertado em qualquer uma, e o relatório de uma não solta o botão da outra.
- [x] muda voz/atalho-combinado: No Push-to-Talk com vários botões, a gravação começa com todos apertados e termina ao soltar qualquer um; o monitor só funciona com a voz ligada, atalho definido e modo `ptt` ou `both`. Apertos e solturas que chegam de origens diferentes (teclado, WinMM, XInput, HID) são aplicados um de cada vez, e os avisos de começo e de fim saem na ordem em que aconteceram: o aviso de fim nunca passa na frente do de começo e o estado final é o dos botões.
- [x] nova voz/captura-pausa-o-monitor: Capturar um atalho de Push-to-Talk, na interface nova e na antiga, para o monitor antes de começar e o religa ao terminar (com ou sem atalho capturado) se ele estava ligado e ainda há atalho: o Windows entrega o Raw Input de uma classe de dispositivo a uma só janela por processo, a do último registro, e sem religar o monitor deixaria de receber os botões HID.
- [x] entrega conferencia-volante-real: conferência, com volante ou button box de verdade, do que foi achado só por leitura | manual: Preparo: abrir o app com o iRacing numa sessão (ou `abrir_engenheiro_mock.bat`), voz ligada, modo Push-to-Talk, atalho gravado num botão do volante que apareça como HID (no texto do atalho: "HID"). 1) Desconexão: segurar o botão, falar "quanto combustível eu tenho" e, ainda segurando, tirar o cabo USB do volante; esperado: em até 1 s o estado sai de "PTT ativo" para reconhecendo/pronto e a frase dita é atendida, sem esperar 12 s e sem fala de erro. 2) Reconexão: recolocar o cabo, sem apertar nada; esperado: o PTT não grava sozinho; apertar e falar de novo funciona sem reiniciar o app. 3) Limite de 12 s: segurar o botão por 15 s falando; esperado: aos 12 s a gravação termina sozinha e a frase é atendida; soltar e apertar de novo grava normalmente. 4) Duas iguais (só se tiver duas button boxes do mesmo modelo): atalho num botão de uma delas; segurar esse botão e mexer nos botões da outra; esperado: o PTT não solta enquanto o botão segue apertado. 5) Tecla + botão: gravar um atalho combinado de tecla do teclado + botão do volante; apertar e soltar os dois 20 vezes, alternando qual solta primeiro e soltando os dois quase juntos; esperado: o PTT nunca fica preso em "PTT ativo" com um dos dois solto. 6) Interface antiga: abrir as Configurações da interface antiga (Qt), clicar em "Gravar Botão / Combo", apertar e soltar o mesmo botão, salvar; esperado: sem reiniciar o app, o PTT pelo botão do volante continua funcionando; repetir cancelando a captura com Esc.

## Memória

- voz decisão uniao-por-vid-pid: o estado HID é guardado por hDevice e publicado como união por vid:pid; o atalho não distingue duas button boxes iguais (apertar o botão em qualquer uma vale), em troca de não mudar o texto dos atalhos já gravados
- voz decisão despacho-do-ptt-em-fila: PushToTalkMonitor calcula o estado e chama on_press/on_release dentro de um RLock de despacho; callback lento segura as threads de leitura dos outros backends até terminar
- voz decisão remocao-solta-sem-fala: volante removido com o botão apertado só solta o PTT; não há fala nem aviso na tela de que o dispositivo saiu (confirmado pelo usuário em 01/01/2027)
- voz armadilha raw-input-uma-janela-por-processo: RegisterRawInputDevices vale para o processo inteiro, a última janela registrada fica com os botões HID; todo segundo _RawHidReader (captura de atalho) tem de passar por capture_ptt_binding_paused, que para e religa o monitor
- voz armadilha remocao-so-de-quem-ja-mandou-relatorio: o aviso de remoção traz só o hDevice, e o vid:pid vem do que o leitor guardou; no GIDC_REMOVAL o GetRawInputDeviceInfo já não responde
- voz armadilha lparam-com-sinal: o hDevice chega sem sinal no WM_INPUT e como lParam com sinal no WM_INPUT_DEVICE_CHANGE; os dois passam por _HANDLE_MASK antes de virar chave
- voz armadilha doze-segundos-com-botao-apertado: depois do fim automático aos 12 s o monitor segue com is_held verdadeiro até a soltura; a soltura atrasada cai em end_ptt sem gravação ativa e não descarta nem fala
- voz rejeitado callback-fora-do-lock: manter os callbacks do monitor fora de qualquer lock deixava a soltura de uma origem passar na frente do aperto de outra (o teste de ordem forçada falhava no código antigo)

## Fora

- Fala nova avisando que o volante desconectou: o Push-to-Talk só solta, e o que foi dito segue o caminho normal.
- Botões lidos por WinMM e XInput: o laço de leitura deles já trata o dispositivo que some como botão solto.
- Distinguir duas button boxes iguais no atalho (escolher "a da esquerda"): o atalho continua identificado por `vid:pid`.

## Desenho

- `_RawHidReader` guarda `(vid:pid, botões)` por `hDevice`; `_pressed`/`_povs` continuam por `vid:pid`, com a união, para a captura e o monitor não mudarem.
- `PushToTalkMonitor` ganha um lock de despacho (reentrante) que cobre calcular o estado e chamar o callback.
- Interface antiga e nova usam `capture_ptt_binding_paused(monitor, ...)` de `src/input/ptt.py`.

## Fechamento

2027-01-01 02:30 · branch spec/ptt-hid-desconexao · base 593566ceb8

- Contrato: 6 de 6 com prova
- Regras que já valiam e ganharam teste: voz/ptt-hid-leitura-que-falha
- Suíte completa: 2491 testes em 138,0 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: voz (+ptt-hid-dispositivo-removido, ~tamanho-da-gravacao, +ptt-hid-estado-por-dispositivo, ~atalho-combinado, +captura-pausa-o-monitor, decisão uniao-por-vid-pid, decisão despacho-do-ptt-em-fila, decisão remocao-solta-sem-fala, armadilha raw-input-uma-janela-por-processo, armadilha remocao-so-de-quem-ja-mandou-relatorio, armadilha lparam-com-sinal, armadilha doze-segundos-com-botao-apertado, rejeitado callback-fora-do-lock)
- Conferido à mão, conferencia-volante-real: Conferência feita pelo usuário com o volante em 01/01/2027, seguindo o roteiro da entrega; perguntado se fez os roteiros, respondeu: "Fiz as duas, deu certo". Ele não detalhou passo a passo.
- Decidido sem o usuário: voz/ptt-hid-dispositivo-removido
- Contrato emendado, voz/tamanho-da-gravacao: a SPEC-20270101-0017 (ptt-toque-curto) fechou antes e mudou a mesma regra: junta o mínimo de 0,2 s contado depois do aperto com o encerramento aos 12 s; nada do pedido saiu (era: "muda voz/tamanho-da-gravacao: A gravação para em 12 s, ou em 4,5 s quando fala por cima do engenheiro; o Push-to-Talk i…")
