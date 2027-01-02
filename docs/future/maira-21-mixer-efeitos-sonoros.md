**Programa:** paridade-maira
**Ordem:** 21
**Depende de:** maira-16-sinais-aderencia

O que é: o Apex passa a tocar efeitos sonoros contínuos junto com a voz do engenheiro: ABS, roda travando, roda patinando, pressão de freio, saída de frente e de traseira, freio e acelerador juntos e força saturando. Cada som tem volume e tom, e o piloto pode trocar por um arquivo dele.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: voz, alertas, interface. Porte provável: G.

O que se sabe (apurado em 01/01/2027):
- o MAIRA tem 12 sons: clique de ação mapeada, ABS, roda travando, roda patinando, pressão de freio (volume e tom sobem com o pedal), saída de frente, saída de traseira, escorregamento lateral, freio e acelerador juntos (fora do box e acima de 10 m/s), força saturando, gravação iniciada e gravação encerrada.
- por som: liga e desliga, volume, tom de -75% a +100%, início e fim do trecho em laço, botão de teste. Geral: volume mestre e "permitir no replay". De fábrica só o clique e os de gravação vêm ligados.
- arquivo próprio do piloto substitui o som embutido e é recarregado sem reiniciar.
- o dispositivo de saída é fechado depois de 10 s de silêncio sem jogo, para o PC poder dormir, e reaberto 2 s depois de o jogo conectar, para não travar o áudio do iRacing.
- no Apex: a fila de áudio tem um único trabalhador e toca um item por vez, sem mistura (src/audio/player.py). Há escolha do dispositivo de saída. Abrir e fechar fluxos passa por uma trava compartilhada com a escuta.

Regras propostas:
- um misturador toca vários sons em laço ao mesmo tempo que a voz; a voz nunca é cortada por efeito sonoro, e os efeitos baixam enquanto o engenheiro fala.
- os 12 sons, feitos ou licenciados pelo próprio projeto; nenhum arquivo do MAIRA.
- por som: liga e desliga, volume, tom e teste; volume mestre dos efeitos separado do volume da voz; opção de permitir no replay.
- de fábrica todos os sons contínuos vêm desligados.
- o piloto troca um som por um arquivo WAV dele, numa pasta de dados; a troca vale sem reiniciar.
- dispositivo de saída dos efeitos escolhido à parte do da voz, com o padrão "o mesmo".
- o dispositivo é liberado no silêncio prolongado sem jogo.
- os efeitos não entram no feed do rádio nem no contexto da IA.

Como se prova:
- testes do misturador com saída falsa: soma sem estouro, voz com prioridade, laço, tom, troca de arquivo.
- testes das condições de cada som com telemetria sintética.
- conferência manual de áudio, registrada com specctl prove.

Cuidados:
- a trava do PortAudio e a fila com prioridade têm regras em voz: ler antes de mexer.
- ABS em excesso já é um alerta falado; os dois não devem tocar ao mesmo tempo sem o piloto querer.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
