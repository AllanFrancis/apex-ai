**Programa:** paridade-maira
**Ordem:** 37
**Depende de:** maira-04-mapeamento-botoes

O que é: quem administra corridas de liga no iRacing ganha os comandos de direção de prova no Apex (amarela, preta, limpar punição, largada em fila simples ou dupla, passar a volta, fim de fila, desclassificar, remover, voltas de amarela, avançar sessão), por botão, por voz ou pela botoeira AdminBoxx. O TrophyBoxx acende as bandeiras.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: box, controles, hapticos. Porte provável: G. A parte das botoeiras só abre com o equipamento em mãos.

O que se sabe (apurado em 01/01/2027):
- AdminBoxx é uma botoeira dedicada (matriz de 8 por 4 teclas com luz), com site próprio; fala por serial USB com mensagens binárias, e o MAIRA atualiza o firmware dela sozinho.
- os comandos saem pelo chat do iRacing, com teclado numérico para o número do carro, fila de voz, brilho e volume. Sem ser administrador da sessão, só os botões de replay funcionam.
- há integração opcional com o programa Xtreme Scoring, por mensagens de janela.
- o TrophyBoxx usa a mesma placa, só com luzes, e mostra as bandeiras; no MAIRA ele fica escondido atrás de uma opção de desenvolvedor.
- o MAIRA tem uma segunda compilação só para o AdminBoxx.
- no Apex: o chat do iRacing já é usado por macros e texto livre, este só com o jogo em foco.

Regras propostas:
- parte 1, sem equipamento: os comandos de administrador entram no catálogo de ações e na voz, com confirmação falada antes dos que punem um piloto. Só ficam ativos quando o jogo diz que o piloto é administrador da sessão.
- os comandos saem pelo chat oficial, com as mesmas regras de foco que o chat livre já tem.
- parte 2, com equipamento: o Apex detecta a botoeira, lê as teclas e acende as luzes conforme o estado da sessão.
- o TrophyBoxx acende pelas bandeiras.
- o Apex não atualiza o firmware das botoeiras.
- só no iRacing.

Como se prova:
- testes dos comandos com o controlador de box falso: texto certo, recusa sem ser administrador, confirmação.
- testes com porta serial falsa para as botoeiras.
- conferência manual numa sessão hospedada, registrada com specctl prove.

Cuidados:
- comando de administrador errado atrapalha a corrida de todos: confirmação obrigatória nos que punem.
- o uso é de nicho; confirmar com o usuário se vale a parte 2 antes de abrir. A integração com o Xtreme Scoring fica fora até alguém pedir.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
