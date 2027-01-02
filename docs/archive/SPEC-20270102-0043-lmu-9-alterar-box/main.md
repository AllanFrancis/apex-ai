# SPEC-20270102-0043-lmu-9-alterar-box: Lmu 9 alterar box

**Porte:** M | **Áreas:** box, telemetria, interface, projeto | **Branch:** spec/lmu-9-alterar-box | **Base:** main
**Programa:** suporte-ao-lmu

## Pedido

> sim, pode preparar a spec para alterar o box" e, em seguida, "termine de fehcar essa e depois inicie

## Contrato

- [x] nova telemetria/lmu-escrita-do-box: Com a chave de alterar o box ligada, o LMU conectado e o piloto ao volante, o app altera o menu de box por um único endereço da API local do jogo (POST em /rest/garage/PitMenu/loadPitMenu, em 127.0.0.1): lê o menu na hora, muda só a posição escolhida das linhas pedidas, sempre para uma opção que o próprio jogo ofereceu, devolve a lista inteira no formato em que veio e lê de novo para conferir; não repete o envio sozinho, não envia se a leitura falhar ou vier em formato desconhecido, e recusa 403 ou 429, ou três falhas seguidas, desliga a alteração até o fim da sessão, com aviso
- [x] nova box/lmu-altera-o-menu: No LMU com a chave ligada, o pedido do piloto por fala ou texto, reconhecido sem IA, marca energia virtual em por cento, litros (só em carro com essa linha no menu), pneus por roda, eixo, lado ou todos, composto, e limpa pneus ou abastecimento; a resposta só diz que marcou depois de reler o menu e diz o que não mudou; litros em carro de energia virtual, composto que o jogo não oferece e serviço que o LMU não tem são recusados com fala, sem mudar nada (suposto)
- [x] nova box/lmu-desfazer-menu: No LMU com a chave ligada, desfazer devolve às linhas mudadas pelo último pedido o valor que tinham antes dele, e deixa como está a linha que o piloto mudou depois no menu do jogo (suposto)
- [x] muda box/lmu-recusa-com-fala: No LMU, com a alteração do box desligada, e sempre para o chat, nenhum comando é enviado nem registrado como enviado, por voz, IA, texto, botão, `/pit`, `/chat`, desfazer ou Auto-Fuel: o engenheiro recusa com fala, diz para marcar no menu do próprio jogo e dá um exemplo do que pode pedir. Com a alteração ligada, só o pedido de box por fala ou texto do piloto passa; IA, Auto-Fuel e chat seguem sem comando. Num pedido misto, o que não é de box é feito. `PitController` também recusa na última porta, com erro, para nenhum caminho novo escapar
- [x] nova interface/lmu-alterar-box-chave: O grupo Le Mans Ultimate das Configurações tem a chave "Deixar o engenheiro alterar o box", desligada de fábrica, que só funciona com a leitura do plano de box ligada, diz que usa uma interface do jogo sem documentação pública e vale na hora; valor de outro tipo é recusado sem gravar nada
- [x] muda projeto/so-sdk-oficial: O app só usa a interface oficial de cada jogo. No iRacing, lê a memória compartilhada e envia `PitCommand` e `ChatCommand`; a única entrada simulada é a digitação do chat livre, com o jogo em foco. No Le Mans Ultimate, lê `LMU_Data` e, se o piloto ligar, a lista fechada de quatro endereços da API local do jogo, só com GET; o único comando é alterar o menu de box por um endereço dessa API, com outra chave que o piloto liga, a pedido dele. Nos dois: nada de memória privada do processo, DLL injetada, plugin de terceiros ou controle de pilotagem.
- [x] entrega devolver-sem-mudar: devolver ao jogo o menu exatamente como foi lido não muda nada e não derruba o jogo | manual: treino offline, usuário presente, menu lido antes e depois
- [x] entrega mudar-e-voltar: mudar uma linha por vez e voltar ao valor original funciona, com o valor visto pelo usuário no menu | manual: treino offline, energia e um pneu
- [x] entrega trafego-da-escrita: alterar o menu não faz o jogo procurar a internet além da rotina dele | manual: registrar o tráfego do jogo pelo Windows, em fases alternadas, como na leitura
- [x] entrega pedido-falado-no-jogo: o pedido falado muda o menu do jogo e o desfazer volta | manual: treino offline, com o app aberto pelo usuário

## Memória

- box esquecer lmu-marcar-box-pela-api: o usuário pediu a alteração do box em 02/01/2027, e ela existe com chave própria
- box decisão lmu-pedido-tudo-ou-nada: um item que o menu do LMU não atende derruba o pedido de box inteiro; o piloto repete a frase, mas nunca entra no box com metade do que pediu
- box decisão lmu-energia-so-ordem-inteira: a ordem de energia ocupa o trecho inteiro da frase, com verbo no imperativo; frase mais solta cai na IA em vez de arriscar mudar o box por um relato
- box armadilha lmu-linha-tires: o jogo recalcula a linha TIRES: pelas quatro rodas; o app escreve só as quatro linhas de roda
- telemetria armadilha lmu-menu-so-em-lista: o endereço que altera o menu espera a lista inteira como foi lida; outros projetos relatam que um objeto no lugar dela derruba o jogo
- telemetria decisão lmu-escrita-so-medida-offline: o tráfego da alteração foi medido só em treino offline, por isso a chave nasce desligada e a tela diz isso
- projeto decisão fluxo-box-do-lmu: fala do piloto → try_handle_local → LmuBoxEditor → LMULocalApi.change → menu do jogo → releitura → resposta e pilha do desfazer; a IA usa execute_actions sem o editor e é recusada

## Fora

- IA e Auto-Fuel alterando o box no LMU: só o pedido direto do piloto, reconhecido sem IA (suposto)
- Chat no LMU
- Pressão, asa, grade, duto de freio e troca de piloto: mudam o acerto do carro ou a equipe (suposto)
- Pedir a parada no box: o app marca o serviço, quem chama o box é o piloto
- Sessão online: a conferência é em treino offline, e a chave nasce desligada

## Fechamento

2027-01-02 01:16 · branch spec/lmu-9-alterar-box · base 99a7994166

- Contrato: 10 de 10 com prova
- Regras que já valiam e ganharam teste: box/apenas-limpa-antes, box/limpar-tudo-com-ressalva, box/pergunta-nao-age
- Suíte completa: 3183 testes em 235,8 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: telemetria (+lmu-escrita-do-box, armadilha lmu-menu-so-em-lista, decisão lmu-escrita-so-medida-offline); box (+lmu-altera-o-menu, +lmu-desfazer-menu, ~lmu-recusa-com-fala, esquecer, decisão lmu-pedido-tudo-ou-nada, decisão lmu-energia-so-ordem-inteira, armadilha lmu-linha-tires); interface (+lmu-alterar-box-chave); projeto (~so-sdk-oficial, decisão fluxo-box-do-lmu)
- Revisão: 15 achados
  - [bloqueia] src/actions/lmu_box.py:45: relato vira ordem e é enviado ao jogo. Com o dublê: "por volta gasto 4 por cento de energia" marca 4%; "ele colocou 60 por cento de energia" marca 60%; "quero terminar com 5 por cento de energia" marca 5%; "quero saber quando chegar a 20 por cento de energia" marca 20%. Causas: _ORDER_RE aceita "por" (de "por volta", "por favor"), "coloc\w+", "marc\w+" e "quero" solto, e não há filtro de relato nem de terceiro; viola box/relato-nao-e-pedido e "só o pedido do piloto" → corrigido em src/actions/lmu_box.py
  - [bloqueia] src/actions/lmu_box.py:44: "tira o pé pra economizar energia" (e "pra poupar energia") zera a energia virtual no menu: _ENERGY_ZERO_RE aceita qualquer coisa entre o verbo e "energia" → corrigido em src/actions/lmu_box.py
  - [bloqueia] src/actions/lmu_box.py:139: "limpa tudo menos a energia" e "limpa tudo, mantém a energia" zeram a energia que o piloto mandou manter; "limpa o box mas mantém a energia" zera só a energia e deixa os pneus marcados (read_energy, linha 67). Viola box/limpar-tudo-com-ressalva → corrigido em src/actions/lmu_box.py
  - [importa] src/actions/command_router.py:1431: "apenas coloca 60 por cento de energia" com os quatro pneus já marcados deixa os pneus marcados (menu 1,1,1,1) e não avisa; com litros a mesma frase desmarca. Viola box/apenas-limpa-antes, porque a energia é tirada da frase antes de o interpretador ver o "apenas" → corrigido em src/actions/command_router.py
  - [importa] src/actions/lmu_box.py:49: palavra solta vira composto: num menu com macio, médio e duro, "troca os pneus, o carro está duro de guiar" marca os quatro duros e "troca os quatro pneus, os médios acabaram" marca médios, quando o certo é perguntar o composto → corrigido em src/actions/lmu_box.py
  - [importa] src/actions/lmu_box.py:73: só o primeiro composto da frase é lido: "coloca pneus médios na frente e duros atrás" marca os quatro médios e responde como feito, sem dizer que o pedido de trás não foi atendido → corrigido em src/actions/lmu_box.py
  - [importa] src/telemetry/lmu_local_api.py:404: 403 ou 429 na releitura é descartado. Com o dublê, POST aceito e 429 na releitura: o app faz outro GET 1 s depois, conta só 1 falha, não desliga nem avisa, e o pedido seguinte envia de novo; o contrato manda desligar até o fim da sessão → corrigido em src/telemetry/lmu_local_api.py
  - [importa] README.md:24: o README segue dizendo que no LMU quem marca o box é o piloto, e a seção de conformidade não cita o POST; distribuicao/textos-dos-dois-jogos pede que ele diga o que o app lê e envia em cada jogo → corrigido em README.md
  - [menor] src/main.py:1326: pedido misto ("60 por cento de energia e volume em 30") cujo desfazer falha na leitura do menu volta o volume e descarta a entrada; o próximo "desfaz" não devolve a energia e desfaz um pedido mais antigo → corrigido em src/main.py
  - [menor] src/main.py:1324: com a chave desligada depois de um pedido de box, a entrada volta ao topo da pilha a cada "desfaz" e impede desfazer os ajustes anteriores de volume, tela ou overlay → corrigido em src/main.py
  - [menor] src/actions/lmu_box.py:198: "coloca 200 litros" é recusado; box/limite-de-litros diz reduzir ao teto e avisar → corrigido em src/actions/lmu_box.py
  - [menor] src/actions/command_router.py:1429: "coloca 60 por cento de energia e troca os freios" (ou "repara a asa") marca só a energia e não diz que freio e asa ficaram de fora → corrigido em src/actions/lmu_box.py
  - [menor] src/telemetry/lmu_client.py:391: sem mPlayerName, player_at_wheel é None e conta como piloto ao volante, então o envio passa sem essa confirmação → corrigido em src/telemetry/lmu_client.py
  - [menor] src/telemetry/lmu_local_api.py:327: leitura do plano pela thread iniciada antes do POST e concluída depois da releitura regrava o plano antigo; telas e resposta mostram o valor velho por até 3 s → corrigido em src/telemetry/lmu_local_api.py
  - [menor] src/actions/spoken.py:37: com a chave ligada, pedido de box que cai na IA ainda ouve "eu não mexo no box", o contrário do que o piloto acabou de configurar → corrigido em src/actions/pit_controller.py
- Conferido à mão, devolver-sem-mudar: 02/01/2027 00:45, treino offline, usuário no carro: menu devolvido byte a byte, resposta 200, três leituras seguintes sem diferença e o jogo seguiu aberto
- Conferido à mão, mudar-e-voltar: 02/01/2027, treino offline: energia 100→90→100 e pneu dianteiro esquerdo sem alteração→novo→sem alteração; releitura confirmou e o usuário disse: "sim, mudou e voltou na tela"
- Conferido à mão, trafego-da-escrita: 02/01/2027, treino offline, registro de rede do Windows, 5 fases alterando (25 envios) entre 6 paradas: 4 fases alterando sem tráfego externo algum; na outra, a troca veio de uma conexão que o jogo já renovava na fase parada anterior; houve tráfego também em fase parada
- Conferido à mão, pedido-falado-no-jogo: 02/01/2027, treino offline, o usuário seguiu o roteiro de 7 passos por voz (energia 60%, quatro pneus, desfazer, dianteiros, litros recusados, pergunta, limpar) e respondeu: "tudo certo"
- Decidido sem o usuário: box/lmu-altera-o-menu, box/lmu-desfazer-menu
