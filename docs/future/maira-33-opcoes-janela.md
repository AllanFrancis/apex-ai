**Programa:** paridade-maira
**Ordem:** 33

O que é: o piloto decide como a janela do Apex se comporta: sempre por cima, abrir junto com o Windows, abrir minimizada, ir para a bandeja ao fechar e lembrar onde estava.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: interface, distribuicao. Porte provável: P.

O que se sabe (apurado em 01/01/2027):
- o MAIRA oferece: sempre no topo, lembrar a posição (e recentralizar se a janela ficou fora da tela), iniciar com o Windows, iniciar minimizado, ícone na bandeja, minimizar ao fechar, tema claro, escala e tela de abertura. Instância única.
- o Apex já tem bandeja, temas claro e escuro e escala de fonte. O que falta desta lista não foi conferido item a item.

Regras propostas:
- no levantamento, conferir cada item da lista contra o que a área interface já garante e implementar só os que faltam.
- candidatos: sempre por cima, iniciar com o Windows, iniciar minimizado, ir para a bandeja ao fechar e recentralizar janela que ficou fora da tela.
- iniciar com o Windows é por usuário, sem administrador, e pode ser desfeito na mesma tela.

Como se prova:
- teste por opção nova e conferência manual na tela.

Cuidados:
- "ir para a bandeja ao fechar" precisa deixar claro como encerrar de verdade.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
