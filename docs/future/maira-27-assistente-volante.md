**Programa:** paridade-maira
**Ordem:** 27
**Depende de:** maira-10-grafos-prontos-controles-rapidos

O que é: o assistente de primeiro uso ganha os passos do volante: escolher o volante, informar a força da base com uma sugestão pronta, mapear os botões de força e escolher entre um force feedback mais suave ou mais detalhado num controle só.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: interface, forca. Porte provável: P.

O que se sabe (apurado em 01/01/2027):
- o assistente do MAIRA tem 7 passos: tema, volante, força máxima (sugerida por uma tabela de bases conhecidas), botões de força, se quer ajuste automático, os botões dele e o estilo, de -3 a +3, que mexe no ganho do grafo principal.
- o Apex já tem um assistente de 6 passos (jogo, microfone, Push-to-Talk, voz, chave de IA, teste) e um catálogo de volantes (src/input/wheel_catalog.py).

Regras propostas:
- passos novos, opcionais e puláveis: volante, força da base, botões de força, ajuste automático e estilo.
- a força da base é sugerida por uma tabela montada pelo projeto a partir das especificações públicas dos fabricantes; o piloto confirma ou corrige.
- o passo do volante termina com o teste de 2 s e o aviso de segurança.
- quem pula sai com a força desligada.
- o assistente pode ser reaberto pelas Configurações.

Como se prova:
- testes dos passos novos, do pular e da tabela de bases.
- conferência manual na tela.

Cuidados:
- a tabela de bases do MAIRA não é copiada; os números vêm dos fabricantes.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
