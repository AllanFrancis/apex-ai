**Programa:** paridade-maira
**Ordem:** 8
**Depende de:** maira-07-grafo-forca

O que é: o grafo ganha os módulos que dão caráter ao force feedback: compressor, limitador e compressor de variação, suavizador adaptativo, realçador de transientes e a predição, que compensa em milissegundos o atraso da telemetria.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: forca. Porte provável: G.

O que se sabe (apurado em 01/01/2027):
- compressor: joelho suave; acima do limiar aplica a razão.
- limitador de variação: teto para o quanto a força muda por passo.
- compressor de variação: a curva do compressor aplicada à diferença entre a entrada e a saída anterior; atrasa sem perder, e um modo de pico acompanha a descida em proporção.
- suavizador adaptativo: filtro do tipo One Euro, em que o corte sobe com a velocidade do sinal.
- realçador de transientes: amplifica só os desvios que crescem; na queda, desce em proporção.
- "detail booster" não é um módulo: é passa-baixas somado a ganho vezes passa-altas; ganho acima de 1 realça, abaixo de 1 limita.
- predição de 360 Hz: filtros lineares adaptativos, um por profundidade, ancorados na sexta amostra já conhecida do quadro; entram 24 amostras de torque, 6 quadros de ângulo, velocidade do volante, velocidade lateral e aceleração de arfagem. Aprende em segundos. O autor mede cerca de 11,5 ms de ganho. A de 60 Hz usa um filtro só e ganha cerca de 8 ms.
- o MAIRA tem uma bancada fora do app para testar a predição com gravações, e o cabeçalho dela registra caminhos que não deram certo.

Regras propostas:
- os 7 módulos entram na tabela de módulos com os mesmos cuidados da fase 7: faixa, padrão e unidade por controle.
- a predição tem ajuste em milissegundos e intensidade; a correção que ela aplica tem teto em Nm.
- a predição nunca piora o sinal além de um limite: se o erro dela passar do erro de "não prever", ela se desliga sozinha até reaprender. (suposto)
- o estado aprendido não é gravado em disco; reaprende a cada sessão.
- um comando de bancada roda a predição sobre uma gravação e imprime o erro com e sem ela.

Como se prova:
- teste por módulo com sinal sintético (degrau, rampa, senoide, ruído) e com gravações.
- teste de que a predição reduz o erro num sinal previsível e se desliga num sinal aleatório.
- teste de orçamento de tempo com a predição ligada.
- conferência manual em volante real, registrada com specctl prove.

Cuidados:
- a predição é o ponto de maior custo por passo; medir antes de ligar de fábrica.
- nada de copiar coeficientes ou a estrutura dos filtros do código do MAIRA: partir da técnica, que é de domínio público, e afinar com as gravações do projeto.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
