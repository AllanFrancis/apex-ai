**Programa:** paridade-maira
**Ordem:** 32

O que é: uma tela mostra, ao vivo, tudo o que o jogo está publicando: o cabeçalho, as informações da sessão e cada variável de telemetria com nome, valor, unidade e descrição. Serve para o piloto curioso e para diagnosticar problema.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: interface, telemetria. Porte provável: P.

O que se sabe (apurado em 01/01/2027):
- o MAIRA tem três visualizadores: cabeçalho, informações da sessão em árvore e telemetria (posição, nome, índice, valor, unidade, descrição).
- o Apex tem a tela Telemetria, com os dados já interpretados, e um diagnóstico.

Regras propostas:
- tela "Dados do jogo" com três abas: cabeçalho, sessão e variáveis.
- busca por nome e filtro por "só as que mudam".
- atualização a poucas vezes por segundo, só com a tela aberta; fechada, não custa nada.
- no LMU mostra os campos de LMU_Data já lidos pelo app.
- botão de copiar um retrato dos dados para anexar a um pedido de ajuda, sem nome do piloto nem identificador de conta.

Como se prova:
- testes da rota que serve os dados e do retrato sem dados pessoais.
- testes de componente da tela.

Cuidados:
- a leitura continua sendo a do laço de telemetria; a tela não abre leitor novo.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
