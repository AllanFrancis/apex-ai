**Programa:** paridade-maira
**Ordem:** 23
**Depende de:** maira-22-hapticos-pedal

O que é: o Apex publica seus sinais (força, saturação, proteções, aderência e vibração de cada pedal) num arquivo mapeado em memória, com formato documentado, para o SimHub e outros programas usarem. É por aí que pedais hápticos e transdutores de qualquer marca passam a funcionar.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: hapticos, telemetria, distribuicao. Porte provável: M.

O que se sabe (apurado em 01/01/2027):
- o MAIRA publica um mapa de memória com versão, três cópias rotativas e um índice da cópia válida, escrito a cada quadro (60 Hz). Leva torque de entrada e de saída, saturação, proteções, efeitos de direção, frequência e amplitude dos três pedais, sons de travamento e patinagem e até 50 controles fixados do grafo.
- quem lê é um plugin dele para o SimHub, distribuído só como binário, junto com um painel do medidor de aderência. O instalador fecha o SimHub, copia o plugin e o reabre.
- se outro processo segura um mapa antigo de tamanho menor, ele tenta de novo a cada 5 s.
- o Apex já publica dados para o OBS por HTTP local e para o celular pela rede local; não publica memória compartilhada.

Regras propostas:
- mapa de memória com nome e formato próprios do Apex, com número de versão, descrito num documento do repositório.
- escrita sem trava: cópias rotativas e um índice, de modo que quem lê nunca pega um quadro pela metade.
- conteúdo: os sinais de força, as proteções, os cinco sinais de aderência, frequência e amplitude por pedal, jogo, carro e os controles rápidos do grafo.
- a publicação vem desligada de fábrica e tem uma chave nas Configurações.
- um plugin do SimHub escrito pelo projeto lê o mapa e expõe as propriedades; o código fica no repositório e o instalador só o copia se o piloto pedir, sem fechar o SimHub à força. (suposto)
- a Ajuda ensina a ligar pedais e transdutores pelo SimHub.

Como se prova:
- testes do escritor e de um leitor de referência: formato, versão, troca de cópia sem quadro rasgado, mapa antigo preso.
- conferência manual com o SimHub aberto, registrada com specctl prove.

Cuidados:
- não usar o nome nem o formato do mapa do MAIRA para aproveitar o plugin dele: é binário de terceiros, de formato que muda sem aviso.
- plugin do SimHub é C#, outra linguagem e outra compilação no projeto: decidir no levantamento se ele vive neste repositório.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
