**Programa:** paridade-maira
**Ordem:** 3
**Depende de:** maira-02-motor-360hz

O que é: o Apex passa a enviar o force feedback ao volante do piloto, a 360 Hz, no iRacing e no Le Mans Ultimate. O piloto escolhe o volante, informa a força da base em Nm, liga, testa e desliga. É o sinal cru do jogo, sem filtros ainda.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: forca (nova), interface, projeto. Porte provável: G.

O que se sabe (apurado em 01/01/2027):
- o MAIRA abre o volante pelo DirectInput em modo exclusivo e em segundo plano, cria um único efeito de força constante de duração infinita e, a cada passo, só muda a intensidade (de -10000 a +10000). Valor repetido não é reenviado, salvo a cada 250 ms. Batente e vibrações saem por essa mesma força.
- três números ligados: força da base em Nm, intensidade em porcentagem e força máxima (base dividida pela intensidade). A força é tratada em Nm até a saída.
- o app não desliga o FFB do jogo: lê SteeringFFBEnabled e se suspende enquanto o FFB do iRacing estiver ligado. O piloto desliga o do jogo. Volantes Logitech pedem loadTrueForceAPI=0 no app.ini do iRacing.
- entrada suave em 2 s ao entrar no carro e saída em 0,75 s; pausa detectada em 100 ms; força some quando a telemetria para por 0,25 s.
- perda do volante: nova tentativa com espera de 1 s até 15 s.
- o sentido da telemetria é o oposto do eixo do DirectInput.
- o Apex não tem nenhuma saída para dispositivo e não usa DirectInput; lê botões por WinMM, XInput e Raw Input.

Regras propostas:
- a força nasce desligada. Ao ligar pela primeira vez o app mostra um aviso de risco de lesão com bases fortes e pede confirmação.
- o piloto escolhe o volante numa lista e informa a força da base em Nm; a intensidade define a força máxima. Nenhuma saída passa da força máxima.
- botões Ligar/Desligar, Testar (2 s) e Reiniciar; a tela diz em texto o motivo quando a força está parada (FFB do jogo ligado, fora do carro, volante ausente, telemetria parada).
- atalho de teclado fixo para desligar a força, que funciona com o jogo em foco.
- o motor suspende a força enquanto o FFB do próprio jogo estiver ligado, com opção de manter mesmo assim.
- entrada suave ao entrar no carro, saída suave ao sair, e força zero com telemetria parada, jogo pausado, replay ou processo principal ausente.
- volante desconectado: a força para, a tela avisa e o motor tenta de novo com espera crescente.
- a Ajuda ensina a desligar o FFB no jogo e os ajustes do app.ini.
- o motor não usa joystick virtual em nenhum caso.

Como se prova:
- testes com dispositivo falso: teto em Nm, sinal, reenvio, fades, suspensão por FFB do jogo, parada por telemetria ausente, reconexão.
- teste de que a força zera quando o processo principal some.
- conferência manual em volante real no iRacing e no LMU, registrada com specctl prove.

Cuidados:
- decisão técnica em aberto, a fechar no levantamento desta SPEC: chamar o DirectInput direto do Python ou por uma biblioteca já existente; consultar a documentação atual antes de escolher.
- a leitura de botões do Push-to-Talk e a saída de força abrem o mesmo volante: conferir que não disputam o dispositivo.
- o piloto pode ter mais de um app mandando força (SimHub, software da base): avisar quando o modo exclusivo for recusado.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
