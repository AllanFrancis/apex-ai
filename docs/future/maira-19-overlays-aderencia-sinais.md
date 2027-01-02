**Programa:** paridade-maira
**Ordem:** 19
**Depende de:** maira-16-sinais-aderencia

O que é: dois overlays novos. O medidor de aderência mostra, com uma bolinha como a do indicador de derrapagem dos aviões, se o carro está saindo de frente, de traseira ou escorregando. O gráfico de sinais mostra os últimos segundos da força que entra, da que sai e da vibração dos pedais, para o piloto ver o que está sentindo.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: overlays, interface. Porte provável: M.

O que se sabe (apurado em 01/01/2027):
- Grip-O-Meter do MAIRA: uma bolinha para saída de frente e de traseira e outra para o escorregamento lateral; o fundo avermelha; exige a calibração do carro.
- gráfico do MAIRA: 3 segundos a 360 Hz, 8 camadas: torque de entrada em 360 e em 60 Hz, torque de saída, efeito de baixa frequência, háptica dos três pedais e atraso do relógio. Fundo vermelho na saturação, laranja na proteção de batida, amarelo na de zebra.
- o Apex tem 11 overlays nativos em PySide6, em processo próprio, e 11 páginas para o OBS. Os overlays nativos atualizam a cerca de 30 Hz, e os dados chegam pelo WebSocket da ponte.
- o gráfico depende também da força no volante (fase 3); a camada dos pedais, da fase 22.

Regras propostas:
- overlay "Aderência": as duas bolinhas, fundo que avermelha, e o texto "sem calibração" quando faltar.
- overlay "Sinais": janela de 3 segundos, camadas escolhidas pelo piloto, cores de fundo para saturação e proteções. Camada sem dado no jogo ativo não aparece.
- os dois entram nas listas de overlays, ganham página para o OBS e seguem as regras de posição, escala, trava e opacidade que já existem.
- o gráfico recebe os sinais do motor de força em blocos, sem passar pelo quadro de 30 Hz da ponte.

Como se prova:
- testes das listas gêmeas (Python, páginas do OBS, TypeScript) e das capacidades por jogo.
- testes de desenho com dados fixos e conferência manual na tela e no OBS.

Cuidados:
- 360 pontos por segundo em 8 camadas: desenhar por bloco, sem redesenhar a janela inteira a cada amostra.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
