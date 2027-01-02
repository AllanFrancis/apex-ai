**Programa:** paridade-maira
**Ordem:** 35
**Depende de:** maira-16-sinais-aderencia

O que é: quem montou o tensionador de cinto do MAIRA (dois servos num Arduino) passa a controlá-lo pelo Apex: o cinto aperta na frenagem, puxa para o lado na curva e vibra com ABS, patinagem e zebra.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: hapticos. Porte provável: G. Só abre com o equipamento em mãos.

O que se sabe (apurado em 01/01/2027):
- equipamento de montagem caseira do autor do MAIRA: Arduino Nano e dois servos de 12 V. Serial a 115200; a posição vai em décimos de grau, e sem comando por 1 s a placa volta ao mínimo.
- calibração: ângulo mínimo, neutro e máximo, velocidade máxima, braços invertidos e varredura de teste.
- três eixos (frenagem e aceleração, lateral, vertical), cada um com modo, subtrair gravidade, G máximo, zona morta, suavização e curva.
- escorregamento lateral com 3 algoritmos; ajuste automático que aprende os picos de G só na pista, acima de 20 mph e sem proteção ativa; vibrações, uma por vez: ABS e travamento, patinagem, zebra.
- roda a 20 Hz.
- uma nota interna do próprio MAIRA desaconselha recomendar o projeto atual: os motores vêm quebrando e há um redesenho sem data.

Regras propostas:
- o Apex conversa com a placa pelo protocolo que ela já fala; não distribui o firmware.
- calibração obrigatória antes de ligar, com limites de ângulo e de velocidade que o app nunca ultrapassa.
- os três eixos, o escorregamento lateral, o ajuste automático e as três vibrações.
- cinto no neutro fora da pista, no replay, com o jogo pausado, na perda de telemetria e ao fechar o app.
- botão de parada que solta o cinto na hora, também como ação mapeável.

Como se prova:
- testes com porta serial falsa: limites, neutro nas paradas, prioridade das vibrações, ajuste automático.
- conferência manual com o equipamento real, registrada com specctl prove.

Cuidados:
- é um equipamento que aperta o corpo do piloto: tratar como a força do volante, com a regra projeto/forca-tem-trava.
- antes de abrir, conferir se o redesenho do equipamento saiu e se o protocolo mudou.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
