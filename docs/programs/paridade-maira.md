# Programa: paridade-maira

<!-- sdd:programa: lista refeita pelo specctl; escreva fora das marcas -->

- [ ] maira-01-regras-saida-licenca
  O que é: as regras do projeto passam a dizer, com todas as letras, o que o app pode fazer com o equipamento d…
- [ ] maira-02-motor-360hz · depois de maira-01-regras-saida-licenca
  O que é: o app ganha um motor de força, um processo separado que lê o torque de direção do jogo e marca o tem…
- [ ] maira-03-forca-volante · depois de maira-02-motor-360hz
  O que é: o Apex passa a enviar o force feedback ao volante do piloto, a 360 Hz, no iRacing e no Le Mans Ultim…
- [ ] maira-04-mapeamento-botoes · depois de maira-03-forca-volante
  O que é: qualquer botão do volante, direcional em cruz, tecla ou botão de botoeira pode disparar uma ação do …
- [ ] maira-05-perfis-controle · depois de maira-04-mapeamento-botoes
  O que é: o piloto guarda conjuntos de mapeamento com nome (por exemplo, um por aro ou por carro) e troca entr…
- [ ] maira-06-gravacao-360hz · depois de maira-02-motor-360hz
  O que é: o piloto grava até cinco minutos de pista com todos os canais de força a 360 Hz, para depois ajustar…
- [ ] maira-07-grafo-forca · depois de maira-03-forca-volante
  O que é: o force feedback deixa de ser um sinal fixo e passa a ser montado com módulos ligados entre si, do s…
- [ ] maira-08-dsp-predicao · depois de maira-07-grafo-forca
  O que é: o grafo ganha os módulos que dão caráter ao force feedback: compressor, limitador e compressor de va…
- [ ] maira-09-protecoes-forca-automatica · depois de maira-07-grafo-forca
  O que é: o volante deixa de dar tranco em batida e em zebra, o app avisa quando a força está saturando e o pi…
- [ ] maira-10-grafos-prontos-controles-rapidos · depois de maira-08-dsp-predicao
  O que é: o piloto escolhe um force feedback pronto numa lista e ajusta só os controles principais, sem abrir …
- [ ] maira-11-editor · depois de maira-10-grafos-prontos-controles-rapidos
  O que é: quem quiser ir além dos grafos prontos ganha um editor visual: os módulos aparecem como caixas ligad…
- [ ] maira-12-previa-grafo · depois de maira-11-editor
  O que é: o piloto ajusta o force feedback com o jogo fechado: escolhe uma gravação, o app a passa pelo grafo …
- [ ] maira-13-contexto-carro-pista
  O que é: os ajustes de força, efeitos, pedais e sons passam a poder valer por carro, por pista, por traçado e…
- [ ] maira-14-perfis-afinacao · depois de maira-13-contexto-carro-pista
  O que é: uma tela mostra todos os conjuntos de ajustes que o app guardou por carro, pista e clima, o que cada…
- [ ] maira-15-backups-configuracao
  O que é: o app passa a guardar cópias com data das configurações e, se o arquivo estragar, volta sozinho para…
- [ ] maira-16-sinais-aderencia
  O que é: o app passa a saber, a cada instante, se o carro está saindo de frente, saindo de traseira, escorreg…
- [ ] maira-17-efeitos-direcao-volante · depois de maira-16-sinais-aderencia
  O que é: o volante passa a contar o que o carro está fazendo: fica mais leve ou mais duro quando o carro sai …
- [ ] maira-18-compartilhar-efeitos · depois de maira-16-sinais-aderencia
  O que é: o piloto exporta num arquivo a calibração e os ajustes de efeitos de direção de um carro e importa o…
- [ ] maira-19-overlays-aderencia-sinais · depois de maira-16-sinais-aderencia
  O que é: dois overlays novos. O medidor de aderência mostra, com uma bolinha como a do indicador de derrapage…
- [ ] maira-20-overlays-ajustes
  O que é: os overlays que o Apex já tem ganham o que os do MAIRA fazem a mais: posição e tamanho próprios por …
- [ ] maira-21-mixer-efeitos-sonoros · depois de maira-16-sinais-aderencia
  O que é: o Apex passa a tocar efeitos sonoros contínuos junto com a voz do engenheiro: ABS, roda travando, ro…
- [ ] maira-22-hapticos-pedal · depois de maira-16-sinais-aderencia
  O que é: o app passa a calcular a vibração de cada pedal (embreagem, freio e acelerador) a partir do que o ca…
- [ ] maira-23-saida-simhub · depois de maira-22-hapticos-pedal
  O que é: o Apex publica seus sinais (força, saturação, proteções, aderência e vibração de cada pedal) num arq…
- [ ] maira-24-pedais-simagic · depois de maira-22-hapticos-pedal
  O que é: os pedais hápticos da Simagic passam a vibrar direto pelo Apex, sem SimHub. Pedido do usuário (01/01…
- [ ] maira-25-lfe-volante · depois de maira-07-grafo-forca
  O que é: o som grave que o iRacing gera para transdutores (motor, zebra, impacto) vira força no volante, como…
- [ ] maira-26-logitech-luzes-trueforce · depois de maira-03-forca-volante
  O que é: nos volantes Logitech com TrueForce (G PRO, RS50 e G923), as luzes de giro do aro acendem com o moto…
- [ ] maira-27-assistente-volante · depois de maira-10-grafos-prontos-controles-rapidos
  O que é: o assistente de primeiro uso ganha os passos do volante: escolher o volante, informar a força da bas…
- [ ] maira-28-spotter-falado-bandeiras
  O que é: o engenheiro passa a avisar por voz quando há carro ao lado (esquerda, direita, os dois lados, livre…
- [ ] maira-29-voz-elevenlabs
  O que é: o piloto pode usar vozes do ElevenLabs para o engenheiro, com a própria chave, e escolher uma voz di…
- [ ] maira-30-legendas-radio
  O que é: o que os outros pilotos falam no rádio do iRacing aparece escrito num overlay, com o número e o nome…
- [ ] maira-31-gerenciador-apps
  O que é: o Apex abre os outros programas de corrida do piloto quando o jogo conecta e os fecha quando descone…
- [ ] maira-32-visualizador-dados
  O que é: uma tela mostra, ao vivo, tudo o que o jogo está publicando: o cabeçalho, as informações da sessão e…
- [ ] maira-33-opcoes-janela
  O que é: o piloto decide como a janela do Apex se comporta: sempre por cima, abrir junto com o Windows, abrir…
- [ ] maira-34-vento · depois de maira-01-regras-saida-licenca
  O que é: quem montou o simulador de vento do MAIRA (duas ventoinhas num Arduino) passa a controlá-lo pelo Ape…
- [ ] maira-35-tensionador-cinto · depois de maira-16-sinais-aderencia
  O que é: quem montou o tensionador de cinto do MAIRA (dois servos num Arduino) passa a controlá-lo pelo Apex:…
- [ ] maira-36-stream-deck · depois de maira-04-mapeamento-botoes
  O que é: as teclas de um Elgato Stream Deck passam a servir de botão para as ações do Apex. Pedido do usuário…
- [ ] maira-37-adminboxx-trophyboxx · depois de maira-04-mapeamento-botoes
  O que é: quem administra corridas de liga no iRacing ganha os comandos de direção de prova no Apex (amarela, …
- [ ] maira-38-trading-paints
  O que é: o Apex baixa as pinturas dos carros da sessão pelo Trading Paints e manda o iRacing recarregá-las, s…
- [ ] maira-39-direcao-joystick-virtual · depois de maira-03-forca-volante
  O que é: para pilotos com movimento limitado nos braços, o Apex remapeia a direção: o volante real gira pouco…
- [ ] maira-40-forca-outros-jogos · depois de maira-39-direcao-joystick-virtual
  O que é: o force feedback do Apex passa a funcionar em outros simuladores além do iRacing e do Le Mans Ultima…
- [ ] maira-41-idiomas
  O que é: a interface do Apex, hoje só em português do Brasil, passa a poder ser usada em outros idiomas. Só a…

<!-- /sdd:programa -->

## Objetivo

Trazer para o Apex AI as funções do MAIRA Refactored (Marvin's Awesome iRacing App): force feedback a 360 Hz montado em grafo, efeitos de direção, hápticos de pedal, sons, mapeamento de botões, ajustes por carro e pista, overlays, legendas do rádio e os equipamentos que ele controla. O Apex continua sendo o engenheiro de corrida; o que entra é o que o piloto sente no volante, nos pedais e no corpo.

Pedido do usuário (01/01/2027): "gostaria que criasse um planejamento para adicionar dentro do apex a mesma funcionalidade do https://github.com/mherbold/MarvinsAIRARefactored. Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

## Como a ordem foi montada

| Bloco | Fases | O que o piloto ganha ao fim |
|---|---|---|
| Base | 1 a 6 | Force feedback cru a 360 Hz no iRacing e no LMU, botão de desligar, mapeamento de botões e gravação |
| Grafo de força | 7 a 12 | Force feedback ajustável: grafos prontos, proteções, predição, editor visual e prévia com o jogo fechado |
| Ajustes | 13 a 15 | Ajustes por carro, pista e clima, perfis de afinação e cópias de segurança |
| Aderência | 16 a 20 | O app sabe quando o carro sai de frente, de traseira, trava ou patina, e mostra isso no volante e nos overlays |
| Som e pedais | 21 a 27 | Efeitos sonoros, vibração nos pedais, saída para o SimHub, efeito grave no volante e luzes Logitech |
| Voz | 28 a 30 | Spotter falado, vozes do ElevenLabs e legendas do rádio |
| App | 31 a 33 | Gerenciador de programas, visualizador de dados e opções de janela |
| Equipamentos | 34 a 37 | Vento, tensionador de cinto, Stream Deck e botoeiras de administrador |
| Só com ok do usuário | 38 a 41 | Trading Paints, direção por joystick virtual, outros jogos e outros idiomas |

As fases 13, 15, 16, 20 e 28 a 33 não dependem do force feedback e podem ser abertas a qualquer momento. O caminho mais curto até o piloto sentir alguma coisa é 1, 2 e 3.

## Decisões tomadas sem o usuário (01/01/2027)

Nenhuma destas foi confirmada. Cada uma está marcada com `(suposto)` na SPEC em que pesa.

1. **Licença.** O MAIRA é GPLv3 e o Apex é MIT, com a LICENSE em nome de ErikPervious (Paddock 47). Traduzir código GPL para Python gera obra derivada e obrigaria o Apex a ser GPLv3. Suposto: o Apex reimplementa pelo comportamento, a partir da documentação pública do MAIRA, e não copia código nem arquivo (calibrações, gravações, sons, frases, grafos prontos, firmware). A alternativa, mudar o Apex para GPLv3 e portar o código, encurta várias fases, mas depende do usuário e de quem consta como titular.
2. **Força no volante não é controle de pilotagem.** A regra `projeto/so-sdk-oficial` proíbe "controle de pilotagem" e não cita force feedback. Suposto: enviar força, vibração e luz ao equipamento do próprio piloto é permitido; entregar direção, freio, acelerador ou marcha ao jogo continua proibido. A fase 1 escreve isso.
3. **Joystick virtual só com ok.** Três funções do MAIRA escrevem direção no jogo por joystick virtual (vJoy): a acessibilidade de direção, o repasse de direção para jogos que não desligam a própria força e o robô de calibração. As duas primeiras estão nas fases 39 e 40, fechadas até o usuário aprovar. O robô fica fora.
4. **Calibração sem robô.** O MAIRA calibra cada carro com um robô que pilota sozinho e entrega 184 arquivos prontos. Suposto: no Apex o piloto calibra dirigindo, guiado pela tela (fase 16). Com isso a saída de frente e de traseira passa a valer também no LMU, o que o MAIRA não tem.
5. **Motor de força em processo próprio.** O laço do Apex é uma thread a 60 Hz dividindo o processo com voz e interface. Suposto: um processo separado, com leitor próprio só de leitura. A fase 2 mede se o Python cumpre o prazo e, se não cumprir, o núcleo vira nativo.
6. **Equipamento só com o equipamento em mãos.** As fases 24, 26 e 34 a 37 precisam do hardware para a conferência manual. Não sei quais deles o usuário tem.
7. **Nada de plugin de terceiros.** Vale o que o usuário decidiu no programa do LMU: o rFactor 2 fica fora enquanto depender de plugin.

## O que o Apex já tem e não virou SPEC

- Overlays de gap ("Frente & Trás") e de delta: já existem; a fase 20 acrescenta só o que o MAIRA faz a mais.
- Spotter e radar na tela: já existem; a fase 28 acrescenta a voz.
- Voz local, fila com prioridade, frases com variações: o MAIRA só fala pelo ElevenLabs, com frases fixas. O "comentário com IA" dele não usa IA generativa.
- Atualização com assinatura conferida: a do Apex é mais rígida. A verificação de versão do MAIRA manda um identificador da máquina ao servidor dele a cada consulta; isso não é trazido.
- Assistente de primeiro uso, bandeja, temas, escala de fonte, registro de erros e instância única.
- Comandos de box e chat por voz, IA, painel no celular e páginas do OBS: o MAIRA não tem.

## O que fica fora, e por quê

- Robô de calibração: pilota o carro sozinho por joystick virtual. No MAIRA só existe na compilação de desenvolvimento.
- Mensagem privada no chat do iRacing a cada ajuste: o MAIRA digita na janela do jogo; no Apex o retorno é na tela e por voz.
- FMOD (biblioteca de áudio proprietária) e a biblioteca de pedais Simagic do autor: o Apex usa o que já tem e fala com o equipamento por conta própria.
- Migração das configurações do MAIRA 2.0, a segunda compilação só para o AdminBoxx, a atualização de firmware das botoeiras e a integração com o Xtreme Scoring.
- Os plugins de SimHub do MAIRA para vento e cinto, que funcionam sem o app dele.
- Papéis de voz ocultos no MAIRA (narradores, repórter de box), sem frases nem eventos.

## Riscos

- **Tempo real em Python.** É a maior incerteza. A fase 2 existe para responder antes de gastar com o resto.
- **Segurança física.** Base de acionamento direto machuca. A regra `projeto/forca-tem-trava` (fase 1) vale para volante e cinto: nasce desligado, teto em Nm, zera sem telemetria.
- **Equipamento sem protocolo público.** Pedais Simagic e volantes Logitech dependem de formato que o MAIRA obteve por conta própria. Sem fonte limpa, essas fases não saem.
- **Sem volante não se prova.** Quase tudo do bloco de força fecha com conferência manual em volante real.
- **Tamanho.** São 41 demandas: 13 de porte G, 20 de porte M e 8 de porte P. O MAIRA tem cerca de 80 mil linhas de C#.

## O que foi apurado (01/01/2027)

- Repositório lido no commit `b9e0984` (31/12/2026): C# 13, .NET 9, WPF, licença GPLv3.
- O force feedback no iRacing e no LMU não usa joystick virtual: lê o torque da telemetria e escreve no volante pelo DirectInput, com um efeito de força constante atualizado a 360 Hz. O piloto desliga o FFB do jogo.
- No LMU o torque vem de `mSteeringShaftTorque`, em `LMU_Data`, a 100 Hz. O Apex já declara o campo e não o usa.
- O grafo tem 37 módulos e 6 grafos prontos. A predição usa filtros adaptativos e, pelo autor, ganha cerca de 11,5 ms.
- Pedais: efeitos a 20 Hz, 3 posições por pedal. Saída nativa só para Simagic; outras marcas, pelo SimHub.
- O instalador do MAIRA não instala driver: o vJoy e o cabo de áudio virtual ficam por conta do usuário.
- Dependências do Apex com licença copyleft, pelos metadados instalados: `piper-tts` é GPL-3.0-or-later, PySide6 e pynput são LGPL. O instalador do Apex embute o Piper; isso merece uma conferência à parte, fora deste programa.
- O que não foi lido por inteiro: `Settings.cs` (20 mil linhas), as pontes de Assetto Corsa, rFactor 2 e RaceRoom, parte do editor de grafo e o código dos plugins de SimHub, que só existem como binário.

## Fontes

- https://github.com/mherbold/MarvinsAIRARefactored (código, `README.md`, `LICENSE` e a documentação do usuário em `Server/Wordpress/Documentation/`)
- https://mairapp.com (documentação publicada; não acessada nesta apuração)
- Código do Apex AI em `src/` e regras em `docs/features/`
