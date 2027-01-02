**Programa:** paridade-maira
**Ordem:** 1

O que é: as regras do projeto passam a dizer, com todas as letras, o que o app pode fazer com o equipamento do piloto: enviar força e vibração para volante, pedais, ventoinha e cinto é permitido; escrever volante, freio, acelerador ou marcha como entrada do jogo continua proibido. Entra também a regra de que nada do MAIRA (código ou arquivo) é copiado para o repositório, e a trava de segurança que vale para toda saída de força.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: projeto, distribuicao. Porte provável: P.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.

O que se sabe (apurado em 01/01/2027):
- projeto/so-sdk-oficial hoje diz: "nada de memória privada do processo, DLL injetada, plugin de terceiros ou controle de pilotagem" e "a única entrada simulada é a digitação do chat livre". Não cita força no volante nem hápticos.
- projeto/estado-lido-por-copia-unica diz que só o _telemetry_loop lê o simulador. O motor de força precisa ler por conta própria, em outro processo.
- o MAIRA é GPLv3 e o Apex AI é MIT (LICENSE em nome de ErikPervious, Paddock 47). Traduzir código GPL para Python gera obra derivada.
- o force feedback do MAIRA no iRacing e no LMU não usa joystick virtual: lê o torque pela telemetria e escreve só no volante do piloto, pelo DirectInput.

Regras propostas:
- projeto/so-sdk-oficial ganha a redação: o app pode enviar força, vibração e luz para o equipamento do próprio piloto (volante, pedais, ventoinha, cinto, botoeira); isso não é entrada do jogo. Continua proibido entregar ao jogo direção, freio, acelerador ou marcha por joystick virtual ou por qualquer outro meio. (suposto)
- projeto/estado-lido-por-copia-unica ganha a exceção: o motor de força lê sozinho, só para leitura, os canais de que precisa, e não escreve no RaceState.
- regra nova projeto/sem-codigo-do-maira: nenhuma linha de código, arquivo de calibração, gravação, som, frase, grafo pronto ou firmware do MAIRA entra no repositório nem no instalador. O Apex reimplementa pelo comportamento descrito na documentação pública do MAIRA e escreve os próprios dados. (suposto)
- regra nova projeto/forca-tem-trava: toda saída de força nasce desligada, tem teto em Nm escolhido pelo piloto, zera quando a telemetria para, quando o jogo pausa e quando o processo principal some, e tem um botão de desligar que funciona sempre.
- o README, na seção de conformidade, passa a separar "o que o app envia ao jogo" de "o que o app envia ao seu equipamento".
- os créditos citam o MAIRA Refactored como a referência das funções, com o link.

Como se prova:
- teste que varre src/ e falha se aparecer joystick virtual (vJoy, ViGEm) ou SendInput fora de src/actions/pit_controller.py.
- teste que varre o repositório e falha se houver arquivo com as extensões do MAIRA (.mairagraph, .mairasteering) ou o cabeçalho "MAIRA Recording".
- leitura do README e dos créditos na revisão.

Cuidados:
- esta SPEC não libera joystick virtual. Acessibilidade de direção, repasse de direção e jogos que dependem dele ficam em maira-39 e maira-40, que só abrem com ok explícito do usuário.
- se o usuário preferir mudar a licença do Apex para GPLv3 e portar o código do MAIRA, a regra sem-codigo-do-maira cai e as demais SPECs ficam mais curtas; quem decide é ele, junto com quem consta como titular na LICENSE.
