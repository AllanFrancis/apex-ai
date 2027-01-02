**Programa:** paridade-maira
**Ordem:** 7
**Depende de:** maira-03-forca-volante

O que é: o force feedback deixa de ser um sinal fixo e passa a ser montado com módulos ligados entre si, do sinal do jogo até o volante. Esta fase entrega o motor do grafo, o formato do arquivo e os módulos básicos: fontes, misturadores, ganho, filtros e saída.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: forca. Porte provável: G.

O que se sabe (apurado em 01/01/2027):
- no MAIRA tudo o que mexe na força é um módulo de um grafo; a ordem da lista é a ordem de execução. São 37 módulos.
- dois barramentos: o principal em Nm, que só o módulo de saída divide pela força máxima, e o de vibração, normalizado, somado depois da curva de saída.
- fontes: torque de 60 Hz, torque de 360 Hz, batente no esterço real do carro, velocidade do volante (amortecimento), fricção seca e centragem. A fricção usa um ponto de aderência arrastado pelo volante, com mola sobre o ângulo adiantado em 50 ms; sem o adiantamento, oscila.
- misturadores: somar, subtrair, mistura, chave A/B e mistura adaptativa (segue o detalhe de 360 Hz puxado para a âncora de 60 Hz).
- básicos de processamento: ganho, passa-baixas, passa-altas e interpolador de 60 para 360.
- saída: curva de resposta e limitador suave, que comprime a chegada ao máximo em vez de cortar.
- a leitura roda o grafo 6 vezes em rajada por quadro.

Regras propostas:
- grafo em arquivo próprio do Apex, em JSON com versão: nós com tipo, entradas, valores e ligado ou desligado. Arquivo inválido é recusado inteiro, com o motivo.
- ciclo no grafo, entrada solta e tipo desconhecido são recusados ao carregar.
- a força é em Nm em todo o barramento principal; só a saída conhece a força máxima do piloto.
- os módulos desta fase: as 6 fontes, os 5 misturadores, ganho, passa-baixas, passa-altas, interpolador e saída com curva e limitador suave.
- cada módulo tem uma descrição única (nome, entradas, controles com faixa, padrão e unidade) numa tabela só, que a tela e o motor leem.
- nó desligado deixa o sinal passar sem alteração.
- o grafo em uso pode ser trocado com o carro na pista, com transição suave.
- o custo do grafo por passo é medido e mostrado no diagnóstico.

Como se prova:
- teste por módulo com sinal sintético e com as gravações do projeto: resposta esperada, limites dos controles, entrada inválida.
- testes de carregar, recusar e trocar grafo.
- teste de orçamento de tempo: um grafo com todos os módulos roda dentro do passo de 360 Hz com folga.
- conferência manual em volante real, registrada com specctl prove.

Cuidados:
- escrever os módulos a partir da descrição de comportamento, sem traduzir o código do MAIRA (regra projeto/sem-codigo-do-maira).
- se a fase 2 concluiu por um núcleo nativo, os módulos nascem nele.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
