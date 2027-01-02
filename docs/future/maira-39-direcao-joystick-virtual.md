**Programa:** paridade-maira
**Ordem:** 39
**Depende de:** maira-03-forca-volante

O que é: para pilotos com movimento limitado nos braços, o Apex remapeia a direção: o volante real gira pouco e o jogo recebe o giro completo, com faixas e curvas separadas para cada lado, suavização de tremor e sensibilidade que cai com a velocidade. Só abre com ok explícito do usuário, porque o app passa a entregar a direção ao jogo.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: forca, controles, projeto, distribuicao. Porte provável: G.

O que se sabe (apurado em 01/01/2027):
- no MAIRA o app lê o eixo do volante real e escreve o eixo de direção de um joystick virtual (vJoy) a 360 Hz; o jogo é configurado para usar esse eixo. Só a direção é alterada; freio, acelerador e marchas passam sem mudança.
- ordem do cálculo: suavização, deslocamento do centro, zona morta, faixa do lado, curva, fator de velocidade, batente do carro.
- opções: rotação da base, deslocamento do centro, zona morta, suavização de tremor, faixa e curva de cada lado, sensibilidade em alta velocidade e a velocidade em que ela vale por inteiro, força de cada lado e ajuda de centragem.
- calibração no jogo por botões na tela, que movem só o eixo virtual: esquerda, 90 graus, centro e varredura.
- a força segue o volante real: o batente cai nos limites escolhidos, com força diferente por lado.
- o mesmo repasse de direção serve aos jogos que não deixam desligar a própria força.
- o vJoy é um driver que o usuário instala à parte; o instalador do MAIRA não o instala.

Regras propostas:
- esta SPEC muda a regra projeto/so-sdk-oficial, que hoje proíbe entregar direção ao jogo. A nova redação precisa ser escrita pelo usuário ou aprovada por ele, com a frase registrada.
- só a direção passa pelo eixo virtual, e ela é sempre função do volante que o piloto está segurando; o app nunca gera direção sozinho, fora dos botões de calibração com o carro parado.
- as opções acima, com um gráfico ao vivo do remapeamento.
- desligado de fábrica; sem o driver instalado, a tela explica e não oferece a função.
- se o motor de força parar, o eixo virtual segue o volante real sem remapeamento, para o piloto não perder o carro.

Como se prova:
- testes do cálculo em cada etapa e da queda segura.
- teste de que freio, acelerador e marcha nunca são escritos.
- conferência manual no jogo, registrada com specctl prove.

Cuidados:
- antes de abrir: conferir as regras do iRacing e do LMU sobre joystick virtual e registrar a fonte.
- o robô de calibração do MAIRA, que pilota sozinho, continua fora mesmo com esta SPEC aprovada.
- instalar driver exige administrador; o instalador do Apex é por usuário.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
