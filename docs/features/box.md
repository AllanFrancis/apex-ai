# Feature: box

**Keywords:** box, pit stop, comando de voz, CommandRouter, combustível, pneus, para-brisa, Fast Repair, Auto-Fuel, chat, macro, desfazer, reverter
**Arquivos principais:** src/actions/**, src/main.py, tests/test_pit_commands.py, tests/test_autofuel_and_advanced_sdk.py
**Resumo:** Transforma a fala ou o texto do piloto em ação no simulador: interpreta a frase, marca os serviços do box, envia chat, calcula combustível e desfaz o último ajuste.

## Regras vigentes

- **local-vence-a-ia** — Se o CommandRouter reconhece ao menos uma ação na frase, executa e responde ali mesmo; a frase não chega à IA, nem a parte que ele não entendeu.
- **ordem-de-precedencia** — Vence o primeiro que casar, e nenhuma outra ação da frase roda: ruído ou frase truncada, desistência ("esquece", "deixa pra lá"), pergunta sobre a programação do box, desfazer. Limpar tudo vem depois e só se soma aos serviços de box pedidos na mesma frase. Sem limpar tudo, todas as ações se somam. (SPEC-20261231-1241)
- **desistencia-nao-age** — "Esquece" em qualquer ponto da frase cancela tudo, inclusive em "coloca 50 litros não esquece"; nunca vira limpar o box.
- **limpar-tudo-com-ressalva** — "Limpa tudo" e "cancela o box" desmarcam todos os serviços e, em seguida, marcam os que a mesma frase pedir ("limpa tudo e abastece 40 litros"). Com ressalva ("menos os pneus", "mantém o combustível"), o serviço citado fica como estava e só os outros são desmarcados, um a um. O que não for serviço de box é ignorado. Não vale se a frase falar de overlay, nem negado ("não limpa tudo"). (SPEC-20261231-1241)
- **servicos-somam** — Pedido de box sem palavra de exclusividade mexe só no serviço citado e preserva os demais; em pneus, a nova seleção substitui a anterior em vez de somar rodas.
- **apenas-limpa-antes** — "Apenas", "somente", "unicamente" ou "nada mais" com um serviço de box a marcar limpa tudo antes de marcar o pedido; se a frase só desmarca ("apenas tira o combustível"), mexe só no serviço citado. "Só" também limpa quando vem antes do serviço, exceto em "só os dianteiros/traseiros/esquerdos/direitos", que troca as rodas e mantém combustível e o resto. (SPEC-20261231-1241)
- **combustivel-uma-acao** — Cada frase gera no máximo uma ação de combustível, nesta ordem: calcular até o fim, quantidade, desmarcar. Pedido vence recusa na mesma frase: "não coloca 30 litros, coloca 40" marca 40. (SPEC-20261231-1241)
- **limite-de-litros** — Por voz ou texto livre, valor acima da capacidade do tanque (ou de 150 L, o que for menor) é reduzido ao teto e o piloto é avisado. Ação da IA fora de 0 a 150 L é descartada. `/pit fuel` e os botões da interface só respeitam o teto de 200 L do PitController.
- **litros-inteiros-para-cima** — A SDK recebe litros inteiros, sempre arredondados para cima; zero ou negativo desmarca o abastecimento.
- **combustivel-ate-o-fim** — O cálculo pedido pelo piloto usa 0,8 volta de margem e se limita ao espaço livre no tanque; sem média de consumo, não envia combustível, avisa o motivo em vez de confirmar, e "apenas abastece pro fim" deixa o box como estava. "Apenas abastece", sem quantidade, tenta o cálculo, depois o valor que já estava marcado e, por último, completar o tanque. (SPEC-20261231-1241)
- **composto-troca-quatro** — Pedir pneu de chuva ou de pista seca seleciona o composto e marca as quatro rodas, mesmo que a frase cite só um eixo ou lado.
- **auto-fuel-so-em-corrida** — O Auto-Fuel vem desligado, só age em sessão de corrida, com o carro na pista e antes da bandeirada, e exige média de consumo. A margem padrão é 0,7 volta, ajustável de 0 a 5.
- **auto-fuel-gatilho** — No modo padrão, envia uma vez, ao entrar no pit road; nascer direto na vaga não dispara. No modo contínuo, recalcula na entrada do pit e a cada volta, e só reenvia se a necessidade mudar 1,5 L ou mais.
- **auto-fuel-cede-ao-piloto** — O Auto-Fuel se cala quando o piloto mexe no combustível ou limpa o box por voz, texto ou botão, e quando o combustível marcado no simulador muda sem ter sido ele, antes ou depois do primeiro envio. Volta ao sair da vaga do box, ao ser religado, ao trocar de sessão ou ao reconectar; passar pelo pit sem parar não o libera. (SPEC-20261231-1418)
- **chat-so-com-pedido** — "Box nesta volta" só confirma e lê a programação; não envia chat nem marca serviço. Macro ou mensagem exige que a frase fale em chat, macro ou avisar. O botão de box da interface é a exceção: ele envia a macro 1.
- **chat-intervalo** — Macros (1 a 15) e texto livre dividem o mesmo intervalo mínimo de 3 s; dentro dele o envio é recusado, não enfileirado.
- **chat-livre-exige-foco** — Texto livre vai em uma linha de até 80 caracteres e só é digitado com a janela do iRacing em foco; fora dela é bloqueado e o piloto é avisado. Macro não depende de foco.
- **ia-lista-fechada** — Ação vinda da IA só roda se estiver em `ALLOWED_ACTIONS` e com parâmetros válidos; a inválida é recusada sem derrubar as outras, e a resposta falada diz que ela não foi feita. (SPEC-20261231-1331)
- **desfazer-por-lote** — Desfazer volta, de uma vez, tudo o que o último comando mudou em box, overlays, tela, volume, velocidade e voz, e mantém o que foi marcado no box depois dele por botão, `/pit` ou Auto-Fuel. Guarda até 10 comandos e zera ao conectar, desconectar ou trocar de sessão. Só entram comandos do roteador ou da IA com ao menos um ajuste bem-sucedido; `/pit`, botões, Auto-Fuel e chat ficam de fora. (SPEC-20261231-1418)
- **overlay-desconhecido** — Alvo de overlay não reconhecido nunca vira "todos"; isso exige plural ou "todos/tudo". "Abre o grid" mexe no overlay; com "no programa", "na tela" ou "aba", troca a tela do app.
- **negacao-desmarca** — Serviço negado na frase ("sem", "não", "nem", "desmarca", "tira", "cancela", "desativa") é desmarcado, nunca marcado, cada um com o próprio comando da SDK: pneus, combustível, para-brisa e reparo rápido. "Desmarca", "tira" e "cancela" valem para a lista inteira; "sem" e "não" valem até a vírgula. Outro verbo de ação, "mas", "só", "com", uma quantidade em litros ou "quatro pneus" também abrem pedido novo. "Não" e "sem" só recusam diante de verbo ou serviço de box: "não deu tempo", "não tenho combustível" e "sem dano" são relato e não desmarcam. "Não" seguido de pausa é correção; dito logo após o serviço, nega esse serviço. "Não tira", "não mexe" e "não quero ficar sem" deixam o serviço como está. "Limpa o para-brisa" marca a limpeza. (SPEC-20261231-1241)
- **pergunta-nao-age** — Pergunta que cita serviço de box não marca nem desmarca nada e segue para a resposta. "Devo", "será que", "quanto", "qual", "vale a pena" e semelhantes bastam, mesmo sem interrogação; "preciso", "posso", "vou" e "quando" só com interrogação. "Pode trocar os pneus?" e "vou trocar os pneus, tá?" são pedidos. Se a frase junta pergunta e ordem direta ("quanto combustível eu tenho e já abastece 30 litros"), só a ordem roda. (SPEC-20261231-1241)
- **pneus-sem-dizer-quais** — Pedir troca de pneus sem dizer eixo, lado ou roda marca os quatro; com exceção ("menos os dianteiros", "os dianteiros não"), marca os demais. Citar pneus sem pedir a troca (desgaste, pressão, "os pneus estão bons") não marca nada. (SPEC-20261231-1241)
- **litros-falados** — Quantidade com decimal vale inteira ("30,5 litros" envia 31) e a resposta fala o valor enviado. Galões são convertidos para litros pelo galão americano, 3,785 L. Número seguido de outra unidade (voltas, minutos, por cento) não é litro. (SPEC-20261231-1241)
- **ate-o-fim-que-nao-cabe** — Por fala ou pela IA, quando o combustível até o fim não cabe no tanque, o app marca o que cabe e diz que não chega até o fim; tanque cheio que não basta não é chamado de suficiente. (SPEC-20261231-1331)
- **auto-fuel-ponto-de-partida** — O valor marcado nos primeiros 2 s na pista, depois de ligar o Auto-Fuel ou de sair da vaga conta como ponto de partida, não como escolha do piloto (suposto); uma diferença só vale como mudança do piloto se durar 0,5 s ou se ainda estiver lá na entrada do pit (suposto). (SPEC-20261231-1418)
- **auto-fuel-e-o-automatico-do-jogo** — Enquanto o abastecimento automático do próprio iRacing está ativo, a mudança de valor feita por ele não cala o Auto-Fuel (suposto). (SPEC-20261231-1418)

## Decisões arquiteturais ativas

- **sdk-oficial** — Box e macros usam só `PitCommand` e `ChatCommand` da SDK do iRacing. O texto livre abre o chat pela SDK e digita por `SendInput`, por isso a trava de foco.
- **interpretacao-local-primeiro** — Comando direto é resolvido por regras de texto antes da IA. Ganho: resposta em milissegundos, sem rede nem tokens. Trade-off: frase fora do padrão precisa de regra nova.
- **desfazer-por-fotografia** — Antes de executar, guarda o estado dos domínios afetados, e desfazer reaplica essa fotografia. No box, limpa tudo e remarca o plano inteiro, não só o item alterado.
- **uma-confirmacao-por-frase** — O roteador silencia o aviso sonoro de cada serviço enquanto executa o lote; a resposta falada confirma todos juntos.
- **leitura-por-governante** — `box_phrases.py` percorre a frase e cada serviço herda o último verbo, negação ou ressalva dito antes dele; só o trecho pedido chega às regras antigas de pneus e litros. Perde-se a simplicidade das listas de frases: verbo novo precisa entrar no grupo certo de `_TOKEN_RE`. (SPEC-20261231-1241)
- **ressalva-desmarca-um-a-um** — "Limpa tudo menos X" envia a desmarcação dos outros serviços em vez de limpar e remarcar X, porque remarcar perderia as rodas e os litros que estavam programados. (SPEC-20261231-1241)
- **ajuste-direto-reescreve-a-fotografia** — botão, `/pit` e Auto-Fuel aplicam seus comandos também sobre as fotografias já guardadas, em vez de virarem itens da pilha; assim desfazer nunca os apaga, mas também não os desfaz. (SPEC-20261231-1418)

## Gotchas

- **unidade-e-litro** — O roteador, a SDK e o Auto-Fuel trabalham só em litros; a conversão de galões acontece apenas na leitura da fala, em `read_liters`. (SPEC-20261231-1241)
- **ordem-das-acoes-importa** — `clear_all` precisa ser a primeira ação do lote. A correção de erros do STT roda antes de tudo, então regra nova deve ser testada com o texto já normalizado, sem acento nem pontuação.
- **aviso-ao-auto-fuel-por-texto** — `handle_command` decide pausar o Auto-Fuel procurando "litro", "abastecimento" ou "serviços de box limpos" na descrição das ações. Mudar essas frases em `execute_actions` quebra a pausa sem erro.
- **enviado-nao-e-aplicado** — `sent_to_sim` só diz que a mensagem saiu com o simulador conectado. A SDK não confirma, e o `PitCommand` só vale com o piloto no carro; o resultado real está em `pit_sv_flags` e `pit_sv_fuel_l`.
- **desfazer-usa-telemetria** — A fotografia do box vem do estado recebido pelo comando, não de um registro próprio. Teste com mock precisa atualizar `_latest_state` entre comandos.
- **composto-medium-igual-a-wet** — Na SDK o composto é um índice: "medium" e "wet" viram 1; "soft" e "dry", 0.
- **listas-duplicadas** — Telas e overlays válidos estão no `command_router.py` e em `main.py` (`request_ui_navigation`, `_ALL_OVERLAY_IDS`); item novo precisa entrar nos dois e no prompt da IA.
- **recusa-ou-relato** — "Não" e "sem" só recusam se `_REFUSAL_AHEAD` achar verbo ou serviço logo adiante. Alargar essa lista faz "não tenho combustível" voltar a desmarcar o abastecimento. (SPEC-20261231-1241)
- **pontuacao-muda-o-sentido** — `box_phrases.py` recebe o texto normalizado ainda com pontuação ("não, troca os pneus" é diferente de "não troca os pneus"), e a transcrição erra vírgulas: teste cada frase nova com e sem elas. (SPEC-20261231-1241)
- **tres-listas-na-execucao** — `execute_actions` separa o que foi feito (`out_executed`), o que falhou (`out_errors`) e o que saiu diferente (`out_changed`); ação nova que possa divergir do pedido precisa entrar em `out_changed`, senão a confirmação da IA volta a ser falsa. (SPEC-20261231-1331)
- **zero-de-passagem** — desfazer limpa o box e remarca tudo, então a telemetria mostra 0 L por instantes; por isso uma diferença só conta como mudança do piloto depois de 0,5 s, ou na entrada do pit. (SPEC-20261231-1418)
- **automatico-do-jogo-nao-visto** — o nome `dpFuelAutoFillActive` veio da lista de variáveis da SDK e não foi conferido no simulador; se vier vazio, o app se comporta como se o automático do jogo estivesse desligado. (SPEC-20261231-1418)

## Alternativas consideradas e rejeitadas

- **macro-automatica-no-box** — "Quero entrar no box" já avisou no chat sozinho; o envio automático foi retirado e um teste impede a volta.
- **negacao-por-lista-de-frases** — Acrescentar "sem X" e "não X" às listas de frases não resolve: a mesma negação vale para um serviço e não para o seguinte. (SPEC-20261231-1241)
