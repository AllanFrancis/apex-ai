**Programa:** paridade-maira
**Ordem:** 30

O que é: o que os outros pilotos falam no rádio do iRacing aparece escrito num overlay, com o número e o nome de quem falou.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: voz, overlays, interface. Porte provável: M.

O que se sabe (apurado em 01/01/2027):
- no MAIRA o piloto aponta a saída de voz do iRacing para um cabo de áudio virtual e o app grava a outra ponta; a opção "Escutar este dispositivo" do Windows devolve o som ao fone.
- captura em 16 kHz mono, em blocos de 250 ms, enviada só enquanto RadioTransmitCarIdx indica outro carro; a fala do próprio piloto fica de fora.
- a transcrição é do ElevenLabs, em tempo real, paga.
- a janela mostra o texto parcial virando final, com o rótulo "#número nome", e some depois de 10 s.
- no Apex: transcrição local por faster-whisper já existe para a voz do piloto; o overlay "Legenda do Rádio" mostra a conversa com o engenheiro.
- o LMU não tem rádio de voz entre pilotos.

Regras propostas:
- o piloto escolhe o dispositivo de gravação onde chega a voz do jogo; sem ele, a função fica desligada.
- o app só transcreve enquanto outro carro está transmitindo; a fala do próprio piloto nunca é transcrita por este caminho.
- transcrição pelo Whisper local, sem custo; o motor do ElevenLabs fica como opção para quem tem a chave. (suposto)
- a legenda aparece no overlay de legenda com número e nome do piloto e some depois de alguns segundos; entra também na página do OBS.
- as falas dos outros pilotos não viram comando, não vão para a IA e não são gravadas em disco.
- a função só existe no iRacing; no LMU não aparece.
- a Ajuda ensina a configurar o cabo.

Como se prova:
- testes com áudio gravado pelo projeto e leitor de rádio falso: só transcreve com outro carro transmitindo, rótulo certo, sumiço no tempo.
- teste de que o texto não chega a handle_command nem ao contexto da IA.
- conferência manual numa sessão com rádio, registrada com specctl prove.

Cuidados:
- a escuta do microfone e esta captura são dois fluxos de entrada ao mesmo tempo: ler as regras de voz sobre a trava do PortAudio.
- voz de terceiros é dado pessoal: não guardar áudio nem texto além da tela.
- o Whisper local disputa CPU com o jogo: medir antes de ligar de fábrica.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
