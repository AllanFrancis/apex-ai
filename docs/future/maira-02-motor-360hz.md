**Programa:** paridade-maira
**Ordem:** 2
**Depende de:** maira-01-regras-saida-licenca

O que é: o app ganha um motor de força, um processo separado que lê o torque de direção do jogo e marca o tempo a 360 vezes por segundo com atraso estável. Nesta fase ele ainda não escreve no volante: mede, mostra na tela de diagnóstico se o PC aguenta e decide se o laço fica em Python ou precisa de um núcleo nativo.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: telemetria, projeto, interface (área nova: forca). Porte provável: M.

O que se sabe (apurado em 01/01/2027):
- no iRacing o torque vem em SteeringWheelTorque_ST: 6 amostras de 360 Hz entregues juntas a cada quadro de 60 Hz. O canal de "60 Hz" é só a sexta amostra. O Apex hoje não lê nenhuma variável _ST.
- no LMU o torque é mSteeringShaftTorque, com sinal invertido, a 100 Hz; o campo já está declarado em src/telemetry/lmu_shared_memory.py e ninguém o usa. O MAIRA repete a última amostra para preencher os 360 Hz.
- o MAIRA usa duas etapas: a leitura roda o processamento 6 vezes em rajada a cada quadro e publica o bloco; a saída consome o bloco no relógio de 360 Hz, interpola e segura a última amostra se o quadro atrasar.
- o relógio dele é um timer de alta resolução do Windows, de disparo único, rearmado contra prazos absolutos; o modo periódico só aceita milissegundos inteiros. Thread em prioridade alta, coletor de lixo em baixa latência e afinidade que evita os primeiros núcleos físicos.
- o laço de telemetria do Apex é uma thread a 60 Hz com time.sleep, dividindo o processo com voz, IA e interface. Não serve de relógio para força.

Regras propostas:
- o motor de força é um processo próprio, iniciado pelo app e encerrado com ele; se o app principal some, o motor se encerra sozinho.
- ele lê a telemetria por conta própria, só leitura, e só os canais de força e os auxiliares (ângulo e velocidade do volante, velocidade do carro, G, amortecedores). Não escreve no RaceState.
- relógio de 360 Hz por timer de alta resolução, com prazo absoluto, sem acumular atraso.
- o motor mede e publica o atraso do próprio relógio (média, pior caso e percentil 99) e a contagem de quadros perdidos; a tela de diagnóstico mostra esses números.
- critério de saída gravado no fechamento: com o jogo rodando, percentil 99 do atraso abaixo de 0,5 ms e nenhum quadro perdido em 10 minutos. Se o Python não cumprir, a SPEC seguinte começa por um núcleo nativo pequeno e esta decisão fica registrada. (suposto)
- opção de afinidade de CPU do motor: evitar os primeiros núcleos físicos, ligada de fábrica.
- sem jogo, o motor fica parado e não gasta CPU.

Como se prova:
- teste do leitor com quadros gravados: 6 amostras por quadro no iRacing, repetição a 100 Hz no LMU, sinal invertido no LMU.
- teste do relógio com tempo injetado: prazo absoluto não acumula atraso e quadro atrasado segura a última amostra.
- teste de que o motor se encerra quando o processo pai some.
- conferência manual com o jogo aberto, registrada com specctl prove: os números de atraso em 10 minutos de pista.

Cuidados:
- o conftest bloqueia a memória e o processo dos jogos; o leitor do motor precisa ser injetável como os outros.
- nada de instalar driver nem pedir administrador: o instalador do Apex é por usuário.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
