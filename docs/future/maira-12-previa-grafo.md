**Programa:** paridade-maira
**Ordem:** 12
**Depende de:** maira-11-editor

O que é: o piloto ajusta o force feedback com o jogo fechado: escolhe uma gravação, o app a passa pelo grafo e mostra a entrada e a saída de qualquer módulo num gráfico com zoom, mapa da pista e os trechos em que a força saturou ou a proteção entrou.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: interface, forca. Porte provável: M.

O que se sabe (apurado em 01/01/2027):
- a prévia do MAIRA roda a gravação por uma segunda cópia do grafo e mostra entradas e saída do nó escolhido.
- tem lupa com os valores de telemetria no ponto, zoom, rolagem e um mapa da pista desenhado a partir da velocidade e da guinada da gravação.
- o fundo do gráfico muda de cor onde houve saturação, proteção de batida ou de zebra.

Regras propostas:
- a prévia usa uma cópia do grafo, separada da que está mandando força ao volante.
- o piloto escolhe a gravação e o módulo; o gráfico mostra as entradas e a saída dele.
- zoom, rolagem e um cartão com os valores no ponto sob o cursor.
- mapa da pista da gravação, com o ponto atual marcado; o Apex já tem mapa de pista e o reaproveita quando existir para aquela pista.
- marcas de saturação e das duas proteções ao longo do tempo.
- mudar um controle refaz a prévia sem travar a tela.
- sem gravação, a tela explica como gravar.

Como se prova:
- teste de que a prévia dá o mesmo resultado que o motor para a mesma gravação e o mesmo grafo.
- testes de componente do gráfico e conferência manual na tela.

Cuidados:
- a prévia roda no processo da interface ou num auxiliar, nunca no motor que está com o volante.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
