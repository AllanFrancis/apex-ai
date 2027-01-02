**Programa:** paridade-maira
**Ordem:** 34
**Depende de:** maira-01-regras-saida-licenca

O que é: quem montou o simulador de vento do MAIRA (duas ventoinhas num Arduino) passa a controlá-lo pelo Apex: o vento acompanha a velocidade do carro e pende para o lado da curva.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: hapticos. Porte provável: M. Só abre com o equipamento em mãos.

O que se sabe (apurado em 01/01/2027):
- o equipamento é um projeto de montagem caseira do autor do MAIRA: Arduino Nano com duas ventoinhas e leitura de rotação.
- o app acha a placa listando as portas seriais, pergunta quem ela é e espera a resposta que identifica o vento. Fala a 115200.
- manda a potência de cada lado e recebe a rotação de cada lado; a placa zera sozinha depois de 2 s sem comando.
- ajustes: potência mestre, velocidade mínima, curvatura para a esquerda e para a direita, curva de 10 pontos, prévia ao arrastar, teste por lado, leitura de porcentagem e rotação.
- usa velocidade do carro e guinada, 5 vezes por segundo.
- o firmware da placa é do MAIRA, em GPLv3.

Regras propostas:
- o Apex conversa com a placa pelo protocolo serial que ela já fala; não distribui nem altera o firmware, e a Ajuda aponta para o projeto original.
- detecção da placa, estado na tela e reconexão.
- os ajustes acima, com teste por lado.
- vento em zero fora da pista, no replay, com o jogo pausado e ao fechar o app.
- funciona no iRacing e no LMU.

Como se prova:
- testes com porta serial falsa: detecção, comandos, zero fora da pista, reconexão.
- conferência manual com a placa real, registrada com specctl prove.

Cuidados:
- o MAIRA também distribui um plugin de SimHub que controla o vento sem o app dele; quem já usa isso não precisa desta SPEC.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
