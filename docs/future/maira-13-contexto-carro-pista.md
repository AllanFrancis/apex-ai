**Programa:** paridade-maira
**Ordem:** 13

O que é: os ajustes de força, efeitos, pedais e sons passam a poder valer por carro, por pista, por traçado e por pista seca ou molhada. O piloto decide, ajuste por ajuste, o que é geral e o que muda com o carro; o app carrega o conjunto certo ao entrar no carro.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: interface, telemetria, projeto. Porte provável: G.

O que se sabe (apurado em 01/01/2027):
- no MAIRA a chave do contexto é jogo + carro + pista + traçado + seco ou molhado. O molhado vem de WeatherDeclaredWet no iRacing.
- cada ajuste tem quatro chaves próprias (por carro, por pista, por traçado, por clima). Pista exige carro, traçado exige pista, clima é independente. De fábrica, 93 ajustes são globais e 58 são por carro.
- não há herança em cascata: cada ajuste aponta para um único conjunto. Conjunto que ainda não existe nasce dos valores em uso naquele momento, não do padrão.
- recarrega ao mudar carro, pista ou clima; sem jogo conectado, grava no padrão.
- os valores dos módulos do grafo acompanham o escopo da escolha do grafo.
- no Apex: settings.yaml tem os grupos geral, iracing e lmu (src/settings_store.py, PATH_GROUPS). Não existe ajuste por carro ou pista; só as sessões gravadas se separam assim. O LMU não informa o traçado da pista do mesmo jeito.

Regras propostas:
- um ajuste declarado "por contexto" tem quatro chaves: por carro, por pista, por traçado, por seco ou molhado; as mesmas dependências do MAIRA.
- a lista de quais ajustes aceitam contexto fica numa tabela só, ao lado da que já diz o grupo de cada chave.
- conjunto novo nasce dos valores em uso; nada muda de repente ao entrar num carro novo.
- a troca acontece ao mudar carro, pista, traçado ou clima, entra no fluxo de troca de sessão e é avisada na tela ("ajustes do carro X carregados").
- sem jogo conectado, a tela edita o padrão e diz isso.
- os conjuntos ficam fora do settings.yaml, em arquivo próprio por jogo, na pasta de dados do usuário.
- os ajustes que já existem no Apex continuam gerais ou por jogo; só entram no contexto os que esta SPEC listar.

Como se prova:
- testes da chave de contexto, das dependências entre as quatro chaves, do nascimento de conjunto e da troca por carro, pista e clima.
- teste de migração: settings.yaml atual abre igual, sem conjunto nenhum.
- teste de que a gravação preserva o outro jogo e os outros conjuntos.

Cuidados:
- o SettingsStore e o fluxo-configuracao-por-jogo mudam: ler as regras de interface e telemetria antes.
- gravação a cada giro de controle com o carro na pista: juntar as mudanças e gravar depois de um intervalo, sem travar o laço.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
