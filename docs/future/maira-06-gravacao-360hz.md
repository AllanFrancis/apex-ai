**Programa:** paridade-maira
**Ordem:** 6
**Depende de:** maira-02-motor-360hz

O que é: o piloto grava até cinco minutos de pista com todos os canais de força a 360 Hz, para depois ajustar o force feedback com o jogo fechado. As gravações também viram o material de teste das fases seguintes.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: forca, telemetria, interface. Porte provável: M.

O que se sabe (apurado em 01/01/2027):
- o MAIRA grava a 360 Hz em CSV com 36 colunas e para sozinho ao completar a volta, ao sair da pista ou em 5 minutos. Versão diferente do arquivo é rejeitada.
- ele traz 6 gravações prontas (4 do iRacing e 2 do LMU, cerca de 109 MB). Esses arquivos não podem entrar no Apex.
- sons avisam início e fim da gravação.
- o Apex já grava o LMU para teste (src/telemetry/lmu_recorder.py) e guarda sessões por carro e pista em data/sessions.

Regras propostas:
- gravar por botão na tela ou por ação mapeada; começa na próxima passagem pela linha ou na hora, à escolha.
- para sozinha ao completar a volta, ao sair da pista ou em 5 minutos, o que vier primeiro.
- formato próprio do Apex, com versão, jogo, carro, pista e os canais: torque em 360 e 60 Hz, ângulo e velocidade do volante, velocidade do carro, G, guinada, amortecedores, pedais, marcha, giro, ABS e posição na pista.
- as gravações ficam em data/, por jogo, carro e pista; a tela lista, renomeia e apaga.
- arquivo de versão desconhecida é recusado com mensagem clara.
- um aviso na tela e uma fala curta marcam início e fim.
- o instalador não leva gravações prontas; o repositório guarda só trechos curtos, gravados pelo próprio projeto, para os testes.

Como se prova:
- testes de gravar e ler de volta sem perda, das três condições de parada e da recusa de versão.
- teste de que o arquivo não carrega nada fora de data/.

Cuidados:
- cinco minutos a 360 Hz com dezenas de canais é um arquivo grande: gravar em formato compacto e medir o tamanho.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
