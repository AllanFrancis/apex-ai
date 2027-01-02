**Programa:** paridade-maira
**Ordem:** 14
**Depende de:** maira-13-contexto-carro-pista

O que é: uma tela mostra todos os conjuntos de ajustes que o app guardou por carro, pista e clima, o que cada um muda em relação ao padrão, e deixa reverter, copiar, promover a padrão, excluir e limpar.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: interface. Porte provável: M.

O que se sabe (apurado em 01/01/2027):
- no MAIRA os perfis de afinação são visões calculadas: só aparece o que difere do padrão.
- operações: listar, excluir, reverter uma linha, copiar entre perfis do mesmo formato, promover ao padrão e limpar, com simulação antes de aplicar.
- um mesmo conjunto pode servir a vários perfis, e o excluir trata esse caso.
- outros jogos têm perfis separados.

Regras propostas:
- a tela lista os perfis do jogo ativo por carro, pista, traçado e clima, com a contagem de diferenças.
- abrir um perfil mostra cada ajuste diferente, com o valor do perfil e o do padrão.
- reverter um ajuste, copiar um perfil para outro carro ou pista, promover um perfil a padrão, excluir.
- limpar remove perfis iguais ao padrão e perfis de carros que não aparecem há muito tempo; antes mostra o que vai sair e pede confirmação.
- toda operação destrutiva guarda uma cópia do arquivo antes.
- com o carro na pista, a tela avisa que o perfil em uso vai mudar na hora.

Como se prova:
- testes de cada operação, do conjunto compartilhado por mais de um perfil e da simulação da limpeza.
- testes de componente da tela.

Cuidados:
- copiar entre carros com grafos diferentes: copiar só o que existe nos dois.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
