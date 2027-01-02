**Programa:** paridade-maira
**Ordem:** 25
**Depende de:** maira-07-grafo-forca

O que é: o som grave que o iRacing gera para transdutores (motor, zebra, impacto) vira força no volante, como mais uma fonte do grafo.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: forca, voz. Porte provável: M.

O que se sabe (apurado em 01/01/2027):
- no iRacing o piloto aponta a saída de "bass shaker" para um cabo de áudio virtual (VB-CABLE), e o MAIRA grava a ponta de saída do cabo.
- o áudio é reduzido a 8 kHz mono, com média de 16 amostras, em blocos de 20 ms, e lido no relógio de 360 Hz.
- o resultado entra no grafo como uma fonte e vai só para o volante.
- o transdutor físico continua recebendo o som pela opção "Escutar este dispositivo" do Windows.
- um cabo virtual é grátis; usar o efeito grave e as legendas do rádio ao mesmo tempo exige dois cabos, e o segundo é pago.

Regras propostas:
- módulo de fonte "efeito grave" na tabela de módulos, com ganho e filtro.
- o piloto escolhe o dispositivo de gravação; dispositivo ausente deixa a fonte em zero e a tela avisa.
- a captura só fica aberta com a fonte em uso num grafo ativo.
- a Ajuda ensina a configurar o cabo no iRacing e no Windows.
- a capacidade é declarada por jogo; no LMU só aparece se o jogo tiver saída equivalente.

Como se prova:
- testes com áudio sintético: redução, alinhamento com o relógio de 360 Hz, dispositivo ausente.
- conferência manual com o cabo instalado, registrada com specctl prove.

Cuidados:
- a captura de áudio divide a trava do PortAudio com a escuta do microfone.
- o app não instala o cabo virtual; só ensina.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
