**Programa:** paridade-maira
**Ordem:** 22
**Depende de:** maira-16-sinais-aderencia

O que é: o app passa a calcular a vibração de cada pedal (embreagem, freio e acelerador) a partir do que o carro faz: ABS, roda travando, patinagem, troca de marcha, giro de troca, embreagem escorregando e saída de frente ou de traseira. Esta fase entrega o motor dos efeitos e a tela; a saída para o equipamento vem nas duas seguintes.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: telemetria, interface (área nova: hapticos). Porte provável: M.

O que se sabe (apurado em 01/01/2027):
- no MAIRA cada pedal tem 3 posições de efeito, em ordem; toca o primeiro que estiver ativo. Qualquer efeito pode ir em qualquer pedal.
- padrão: embreagem com troca de marcha e embreagem escorregando; freio com ABS, travamento e saída de frente; acelerador com patinagem, giro de troca e saída de traseira.
- efeitos e opções: troca de marcha (engate e neutro, com frequência, amplitude e duração); ABS (com atenuação pelo freio); giro do motor (a partir de uma porcentagem do giro de troca); giro de troca (pulsa a 6 Hz); travamento e patinagem (sensibilidade de 95%); embreagem escorregando (entre 25% e 75% do pedal); saída de frente, de traseira e escorregamento lateral (com curva).
- gerais: frequência mínima e máxima (0 a 50 Hz), amplitude mínima e máxima, curva e um redutor de ruído para pedais de motor linear.
- cada posição tem intensidade, teste de 3 s e estado (ativo, suprimido, parado).
- roda a 20 Hz, só com o carro na pista.

Regras propostas:
- 3 posições por pedal, em ordem de prioridade; o piloto escolhe o efeito de cada uma.
- os efeitos acima, cada um com as opções que tem no MAIRA, lidos de uma tabela só.
- a saída do motor é, por pedal, uma frequência e uma amplitude, 20 vezes por segundo, com zero fora da pista, no replay e com o jogo pausado.
- teste de 3 s por posição e os 9 testes como ações mapeáveis.
- a tela mostra o estado de cada posição ao vivo.
- os ajustes aceitam contexto por carro (fase 13) quando ela existir.
- sem equipamento configurado, o motor não roda.

Como se prova:
- testes por efeito com telemetria sintética; testes da prioridade entre as 3 posições e do zero fora da pista.
- teste das listas gêmeas de efeitos.

Cuidados:
- o levantamento viu controles de frequência que a tela do MAIRA mostra e o cálculo não usa; decidir pelo comportamento útil, não pela tela dele.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
