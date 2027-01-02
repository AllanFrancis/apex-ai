**Programa:** paridade-maira
**Ordem:** 40
**Depende de:** maira-39-direcao-joystick-virtual

O que é: o force feedback do Apex passa a funcionar em outros simuladores além do iRacing e do Le Mans Ultimate: RaceRoom, Assetto Corsa, Assetto Corsa Competizione, Assetto Corsa EVO, Assetto Corsa Rally e rFactor 2. Só abre com ok explícito do usuário.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: telemetria, forca, projeto, interface. Porte provável: G. Provavelmente vira mais de uma SPEC ao abrir.

O que se sabe (apurado em 01/01/2027):
- no MAIRA cada jogo tem uma ponte que lê a memória compartilhada e preenche cerca de 80 variáveis com os nomes do iRacing; o resto do app não sabe que é outro jogo. Tudo é declarado experimental.
- RaceRoom: memória nativa do jogo, força de direção a 400 Hz, sem plugin.
- família Assetto Corsa: memória nativa, força final do jogo de -1 a +1 a cerca de 330 Hz. Só o carro do piloto, sem rivais, sem chuva, com esterço fixo em 900 graus. O Rally não informa carro, pista nem voltas.
- rFactor 2: memória publicada por um plugin de terceiros.
- jogos que não deixam desligar a própria força disputam a base com o app; o MAIRA resolve com o repasse de direção pelo joystick virtual.
- o ângulo do volante é reconstruído do eixo real, porque o jogo satura no batente.
- saída de frente e de traseira não funcionam nesses jogos no MAIRA, por falta de calibração; no Apex a calibração assistida da fase 16 resolveria.
- detecção pelo nome do processo, uma vez por segundo, um jogo por vez.
- o MAIRA tem gravadores e leitores de captura de memória para testar as pontes sem o jogo.
- no Apex, "jogo ativo" hoje é iRacing ou LMU, com tabela única de capacidades; o usuário já descartou plugin de terceiros no programa do LMU.

Regras propostas:
- cada jogo novo entra só para a força e os hápticos: sem engenheiro, sem box, sem alertas de corrida, e a tela diz isso.
- RaceRoom primeiro, por ser leitura nativa e não precisar de joystick virtual.
- a família Assetto Corsa só depois da fase 39, e só se ficar confirmado que o jogo não deixa zerar a própria força.
- rFactor 2 fica fora enquanto depender de plugin de terceiros.
- cada jogo tem sua linha na tabela de capacidades e seu gravador de captura para os testes.

Como se prova:
- testes de cada leitor com capturas gravadas pelo projeto; nenhum teste abre o jogo.
- conferência manual por jogo, registrada com specctl prove.

Cuidados:
- projeto/so-sdk-oficial cita só iRacing e LMU: cada jogo novo é mudança de regra.
- as estruturas de memória do MAIRA não são copiadas; partem da documentação de cada jogo.
- conferir as regras de cada jogo e do anticheat dele antes de ler a memória.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
