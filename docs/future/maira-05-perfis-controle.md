**Programa:** paridade-maira
**Ordem:** 5
**Depende de:** maira-04-mapeamento-botoes

O que é: o piloto guarda conjuntos de mapeamento com nome (por exemplo, um por aro ou por carro) e troca entre eles na tela ou por botão.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: controles, interface. Porte provável: P.

O que se sabe (apurado em 01/01/2027):
- no MAIRA: criar (com cópia do atual), renomear, excluir, buscar e trocar à mão. Não há troca automática por aro, porque o identificador da base não muda quando se troca o aro.
- os perfis ficam junto das configurações.

Regras propostas:
- perfil de controle tem nome único; criar copia o perfil em uso.
- renomear, excluir (com confirmação; o último não pode ser excluído) e trocar.
- a troca vale na hora, sem reiniciar, e entra no catálogo de ações mapeáveis ("próximo perfil").
- o perfil em uso é guardado por jogo.
- o Push-to-Talk continua fora do perfil: é geral, como já decidido no programa do LMU.

Como se prova:
- testes de criar, copiar, renomear, excluir, trocar e gravar; teste de que o Push-to-Talk não muda ao trocar de perfil.

Cuidados:
- arquivo de configuração antigo, sem perfis, vira um perfil "Padrão" sem perder mapeamento.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
