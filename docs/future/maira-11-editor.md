**Programa:** paridade-maira
**Ordem:** 11
**Depende de:** maira-10-grafos-prontos-controles-rapidos

O que é: quem quiser ir além dos grafos prontos ganha um editor visual: os módulos aparecem como caixas ligadas por fios, e o piloto acrescenta, remove, liga e ajusta cada um.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: interface, forca. Porte provável: G.

O que se sabe (apurado em 01/01/2027):
- o editor do MAIRA tem fios, arrastar a tela, zoom, grade, organização automática, liga e desliga por nó, nome e descrição por nó e botão de teste por efeito.
- há uma janela para acrescentar módulo, escolhendo numa lista por grupo.
- cada nó guarda a posição na tela dentro do arquivo do grafo.
- a interface do Apex é React em WebView2.

Regras propostas:
- o editor abre sobre um grafo do piloto; grafo pronto abre só para leitura, com a oferta de clonar.
- acrescentar módulo por lista agrupada (fontes, processamento, misturadores, efeitos, vibrações, saída), ligar e desligar fios, apagar nó, desfazer e refazer.
- ligação inválida é recusada na hora, com o motivo: ciclo, tipo de entrada errado, segunda saída.
- arrastar, zoom, encaixe na grade e organização automática; a posição dos nós fica no arquivo.
- cada nó mostra os controles com unidade, o botão de fixar nos controles rápidos e o de mapear.
- efeitos e vibrações têm botão de teste.
- as mudanças valem na hora no volante, com a mesma transição suave da troca de grafo.
- o editor funciona com o jogo fechado.

Como se prova:
- testes de componente do editor: acrescentar, ligar, recusar ligação inválida, desfazer, gravar e reabrir.
- teste de que o que o editor grava o motor carrega.
- tsc sem erros e conferência manual na tela, registrada com specctl prove.

Cuidados:
- consultar a documentação atual da biblioteca de grafo escolhida para o React antes de decidir entre usar uma pronta e desenhar à mão.
- com o carro na pista, mudança de estrutura do grafo só é aplicada com a força em rampa, nunca em degrau.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
