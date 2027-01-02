**Programa:** paridade-maira
**Ordem:** 17
**Depende de:** maira-16-sinais-aderencia

O que é: o volante passa a contar o que o carro está fazendo: fica mais leve ou mais duro quando o carro sai de frente ou de traseira e vibra com ABS, troca de marcha, giro de troca, motor, textura da pista e derrapagem.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: forca. Porte provável: M.

O que se sabe (apurado em 01/01/2027):
- forças no barramento principal: saída de frente, saída de traseira e escorregamento lateral, cada uma com modo aliviar, endurecer ou nenhum.
- vibrações, no barramento próprio e sem fios: saída de frente, de traseira e escorregamento lateral (5 formas de onda), ABS, troca de marcha, giro de troca, giro do motor, textura de pista e textura de derrapagem.
- as vibrações somam depois da curva de saída, para não serem comprimidas junto com a força.
- depende também do grafo de força (fase 7).

Regras propostas:
- 3 módulos de força e 9 de vibração entram na tabela de módulos, com botão de teste.
- cada vibração tem intensidade, frequência e, onde couber, forma de onda.
- a soma das vibrações tem teto próprio, separado do teto da força.
- sem calibração do carro, os módulos de saída de frente e de traseira ficam inativos e a tela diz por quê.
- os grafos prontos ganham esses módulos desligados de fábrica, para o piloto ligar um a um.
- as capacidades por jogo dizem o que o LMU não entrega (por exemplo, ABS ativo ou textura de pista), e o módulo aparece como indisponível naquele jogo.

Como se prova:
- teste por módulo com sinais sintéticos e gravações; teste do teto das vibrações.
- teste de que módulo sem dado no jogo ativo não gera força.
- conferência manual em volante real, registrada com specctl prove.

Cuidados:
- vibração forte em base de acionamento direto cansa e pode machucar: padrões conservadores.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
