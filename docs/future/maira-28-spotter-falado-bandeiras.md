**Programa:** paridade-maira
**Ordem:** 28

O que é: o engenheiro passa a avisar por voz quando há carro ao lado (esquerda, direita, os dois lados, livre) e a falar as bandeiras que ainda não fala: preparar para a largada, uma volta para a verde, verde, detritos, quadriculada, desclassificação e reparo obrigatório.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: alertas, voz. Porte provável: M.

O que se sabe (apurado em 01/01/2027):
- no MAIRA as chamadas de proximidade vêm de CarLeftRight: carro à esquerda, carro à direita, três lado a lado (você no meio, à esquerda ou à direita) e livre. Exigem estar na pista, fora do box e fora do replay. Avaliadas 10 vezes por segundo.
- lembrete de 1 a 20 s (padrão 3): sorteia entre "ainda aí" e repetir a chamada, sem interromper fala em curso. Uma chamada nova de proximidade corta a fala atual.
- bandeiras, na subida do sinal: preparar largada, uma volta para verde, verde, amarela, bandeira de cautela, detritos, azul, branca, quadriculada; só do piloto: preta, desclassificação e reparo.
- proximidade e bandeiras têm liga e desliga separados para treino, classificação e corrida; fica mudo em teste e em tomada de tempo.
- o MAIRA corrige duas bandeiras falsas do iRacing: "uma volta para a verde" depois da quadriculada e azul junto da largada.
- o levantamento achou um possível defeito no lembrete dele quando o sinal de proximidade está desligado; não copiar a lógica.
- no Apex: o carro ao lado já existe na tela (overlay Spotter e Retorno, radar), mas não é falado. Já fala amarela, azul, branca e preta, e amarela geral e punição no LMU. As frases têm variações sorteadas e estilos de engenheiro. No LMU o lado do carro é calculado pelo leitor.

Regras propostas:
- regras de alerta novas, cada uma com chave e liga e desliga: carro à esquerda, carro à direita, três lado a lado e livre.
- chamada de proximidade tem prioridade alta e corta fala comum; não corta alerta crítico.
- lembrete com intervalo ajustável enquanto o carro continua ao lado.
- regras novas de bandeira: preparar largada, uma volta para verde, verde, detritos, quadriculada, desclassificação e reparo obrigatório, com as duas correções de bandeira falsa.
- chaves por tipo de sessão (treino, classificação, corrida) para proximidade e para bandeiras.
- as frases entram no sistema de variações e estilos do Apex, escritas pelo projeto.
- cada regra consulta a tabela de capacidades: o que o jogo ativo não tem não toca.

Como se prova:
- testes de cada regra com a chave no título: disparo, lembrete, corte, silêncio por tipo de sessão, bandeiras falsas.
- teste das listas gêmeas do catálogo de alertas.
- teste no LMU com o lado calculado.

Cuidados:
- spotter falado em excesso irrita: o intervalo mínimo entre chamadas e o padrão do lembrete merecem sessão real antes de fechar.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
