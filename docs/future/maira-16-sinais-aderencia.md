**Programa:** paridade-maira
**Ordem:** 16

O que é: o app passa a saber, a cada instante, se o carro está saindo de frente, saindo de traseira, escorregando de lado, travando roda ou patinando. Esses cinco sinais alimentam depois o volante, os pedais, os sons, os overlays e os alertas. O piloto calibra cada carro dirigindo, guiado pela tela.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: telemetria, interface. Porte provável: G.

O que se sabe (apurado em 01/01/2027):
- saída de frente e de traseira: o MAIRA compara a guinada dividida pela velocidade com o valor esperado para o ângulo do volante. Abaixo do esperado é saída de frente; acima, de traseira. Limiares mínimo e máximo viram um valor de 0 a 1, com entrada suave de 1 a 20 km/h.
- a curva esperada vem de um arquivo por carro: pares de ângulo do volante e guinada por km/h, interpolados grau a grau de -540 a +540, com média móvel.
- o MAIRA entrega 184 arquivos prontos, só de carros do iRacing, gerados por um robô que pilota o carro sozinho por joystick virtual numa pista circular. Esse robô só existe na compilação de desenvolvimento; o usuário final recebe os arquivos.
- o levantamento achou uma possível inconsistência no código dele entre a fórmula usada para gravar a calibração e a usada ao vivo. Não copiar a fórmula sem validar.
- escorregamento lateral ("seat-of-pants"): três algoritmos, por aceleração lateral, por velocidade lateral e por velocidade lateral dividida pela longitudinal (o padrão).
- travamento e patinagem: o app aprende, por marcha, a relação entre velocidade e giro do motor em condição limpa (embreagem solta, giro acima de 500, acima de 10 mph, sem freio e quase sem deslize lateral) e compara com o valor ao vivo. Sem marcha aprendida, não detecta.
- em outros jogos o MAIRA não detecta saída de frente e de traseira, por falta de calibração.

Regras propostas:
- os cinco sinais entram no RaceState, de 0 a 1, com a indicação de "sem calibração" quando for o caso.
- calibração assistida, sem robô: a tela pede ao piloto que ande devagar e gire o volante de batente a batente, mostra o progresso por faixa de ângulo e grava a curva do carro quando há pontos suficientes. Quem pilota é sempre o piloto. (suposto)
- a calibração vale no iRacing e no LMU, fica na pasta de dados por jogo e carro, e pode ser refeita ou apagada.
- a tela mostra a curva do carro e o ponto ao vivo.
- limiares mínimo e máximo por sinal e o algoritmo do escorregamento lateral são ajustáveis.
- a relação por marcha é aprendida sozinha e guardada por carro; a tela mostra quais marchas já foram aprendidas.
- o Apex não leva arquivos de calibração prontos.

Como se prova:
- testes com telemetria sintética e gravada: cada sinal sobe e desce quando deve, respeita os limiares e fica em zero sem calibração.
- testes da calibração assistida: cobertura por faixa, recusa de pontos com o carro escorregando, gravação e releitura.
- testes do aprendizado por marcha.
- conferência manual em pista, registrada com specctl prove.

Cuidados:
- o robô de calibração fica fora do programa: é pilotagem automática, proibida pela regra projeto/so-sdk-oficial.
- campo novo do RaceState entra nos dois serializadores e no telemetry.ts (fluxo-estado-na-tela).

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
