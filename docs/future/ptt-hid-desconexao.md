**Programa:** pendencias-do-code-review
**Ordem:** 1

O que é: o Push-to-Talk por HID (Raw Input) fica preso quando o volante ou a button box desconecta com o botão apertado, e dois dispositivos iguais se atrapalham. Para o piloto que usa botão do volante como PTT.

Achado no code review de 31/12/2026 (pedido: "faça um code-review desse projeto todo... caso a mudança seja grande crie spec future"), só por leitura, sem hardware:
- `src/input/ptt.py` (`_RawHidReader`): registra só `RIDEV_INPUTSINK`, sem `RIDEV_DEVNOTIFY` nem `WM_INPUT_DEVICE_CHANGE`; a remoção do dispositivo nunca limpa `_pressed`. O PTT fica ativo sem prazo, a palavra de chamada para no modo `both`, e ao reconectar até 12 s de ruído vão para a transcrição. Complemento: encerrar o PTT sozinho ao atingir os 12 s (`voz/tamanho-da-gravacao`).
- O estado de botões é indexado só por `vid:pid`: duas button boxes idênticas, ou duas coleções do mesmo dispositivo, sobrescrevem uma à outra e o PTT solta sozinho. Guardar por `hDevice` e publicar a união.
- Atalho combinado entre backends (tecla + botão HID): `all_down` é calculado com o lock, mas os callbacks rodam fora dele e podem inverter aperto e soltura (`voz/atalho-combinado`). Suspeita.
- Interface antiga (Qt): capturar um atalho cria outro `_RawHidReader`; ao terminar, o leitor do monitor pode deixar de receber `WM_INPUT` até reiniciar. A interface nova já para e religa o monitor. Suspeita.

Áreas: voz. Porte provável: M. Precisa de conferência com volante real.
