# Feature: box

**Keywords:** box, pit stop, comando de voz, CommandRouter, combustível, pneus, para-brisa, Fast Repair, Auto-Fuel, chat, macro, desfazer, reverter
**Arquivos principais:** src/actions/**, src/main.py, tests/test_pit_commands.py, tests/test_autofuel_and_advanced_sdk.py
**Resumo:** Transforma a fala ou o texto do piloto em ação no simulador: interpreta a frase, marca os serviços do box, envia chat, calcula combustível e desfaz o último ajuste.

## Regras vigentes

- **local-vence-a-ia** — Se o CommandRouter reconhece ao menos uma ação na frase, executa e responde ali mesmo; a frase não chega à IA, nem a parte que ele não entendeu.
- **ordem-de-precedencia** — Vence o primeiro que casar, e nenhuma outra ação da frase roda: ruído ou frase truncada, desistência ("esquece", "deixa pra lá"), pergunta sobre a programação do box, desfazer, limpar tudo. Só depois disso as ações se somam.
- **desistencia-nao-age** — "Esquece" em qualquer ponto da frase cancela tudo, inclusive em "coloca 50 litros não esquece"; nunca vira limpar o box.
- **limpar-tudo-com-ressalva** — "Limpa tudo" e "cancela o box" desmarcam todos os serviços e ignoram o resto da frase, exceto se ela falar de overlay ou citar um serviço junto de "apenas", "somente", "só", "deixa" ou "mantém"; aí a frase segue para a leitura normal dos serviços.
- **servicos-somam** — Pedido de box sem palavra de exclusividade mexe só no serviço citado e preserva os demais; em pneus, a nova seleção substitui a anterior em vez de somar rodas.
- **apenas-limpa-antes** — "Apenas", "somente", "unicamente" ou "nada mais" com um serviço de box limpa tudo antes de marcar o pedido. "Só" também limpa quando vem antes do serviço, exceto em "só os dianteiros/traseiros/esquerdos/direitos", que troca as rodas e mantém combustível e o resto.
- **combustivel-uma-acao** — Cada frase gera no máximo uma ação de combustível, nesta ordem: desmarcar, calcular até o fim, quantidade em litros.
- **limite-de-litros** — Por voz ou texto livre, valor acima da capacidade do tanque (ou de 150 L, o que for menor) é reduzido ao teto e o piloto é avisado. Ação da IA fora de 0 a 150 L é descartada. `/pit fuel` e os botões da interface só respeitam o teto de 200 L do PitController.
- **litros-inteiros-para-cima** — A SDK recebe litros inteiros, sempre arredondados para cima; zero ou negativo desmarca o abastecimento.
- **combustivel-ate-o-fim** — O cálculo pedido pelo piloto usa 0,8 volta de margem e se limita ao espaço livre no tanque; sem média de consumo, não envia combustível. "Apenas abastece", sem quantidade, tenta o cálculo, depois o valor que já estava marcado e, por último, completar o tanque.
- **composto-troca-quatro** — Pedir pneu de chuva ou de pista seca seleciona o composto e marca as quatro rodas, mesmo que a frase cite só um eixo ou lado.
- **auto-fuel-so-em-corrida** — O Auto-Fuel vem desligado, só age em sessão de corrida, com o carro na pista e antes da bandeirada, e exige média de consumo. A margem padrão é 0,7 volta, ajustável de 0 a 5.
- **auto-fuel-gatilho** — No modo padrão, envia uma vez, ao entrar no pit road; nascer direto na vaga não dispara. No modo contínuo, recalcula na entrada do pit e a cada volta, e só reenvia se a necessidade mudar 1,5 L ou mais.
- **auto-fuel-cede-ao-piloto** — O Auto-Fuel se cala quando o piloto mexe no combustível ou limpa o box por voz, texto ou botão, e quando o valor no simulador difere do último que ele enviou há 2 s ou mais. Volta ao sair da vaga do box, ao ser religado, ao trocar de sessão ou ao reconectar; passar pelo pit sem parar não o libera.
- **chat-so-com-pedido** — "Box nesta volta" só confirma e lê a programação; não envia chat nem marca serviço. Macro ou mensagem exige que a frase fale em chat, macro ou avisar. O botão de box da interface é a exceção: ele envia a macro 1.
- **chat-intervalo** — Macros (1 a 15) e texto livre dividem o mesmo intervalo mínimo de 3 s; dentro dele o envio é recusado, não enfileirado.
- **chat-livre-exige-foco** — Texto livre vai em uma linha de até 80 caracteres e só é digitado com a janela do iRacing em foco; fora dela é bloqueado e o piloto é avisado. Macro não depende de foco.
- **ia-lista-fechada** — Ação vinda da IA só roda se estiver em `ALLOWED_ACTIONS` e com parâmetros válidos; a inválida é descartada em silêncio, sem derrubar as outras.
- **desfazer-por-lote** — Desfazer volta, de uma vez, tudo o que o último comando mudou em box, overlays, tela, volume, velocidade e voz. Guarda até 10 comandos e zera ao conectar, desconectar ou trocar de sessão. Só entram comandos do roteador ou da IA com ao menos um ajuste bem-sucedido; `/pit`, botões, Auto-Fuel e chat ficam de fora.
- **overlay-desconhecido** — Alvo de overlay não reconhecido nunca vira "todos"; isso exige plural ou "todos/tudo". "Abre o grid" mexe no overlay; com "no programa", "na tela" ou "aba", troca a tela do app.

## Decisões arquiteturais ativas

- **sdk-oficial** — Box e macros usam só `PitCommand` e `ChatCommand` da SDK do iRacing. O texto livre abre o chat pela SDK e digita por `SendInput`, por isso a trava de foco.
- **interpretacao-local-primeiro** — Comando direto é resolvido por regras de texto antes da IA. Ganho: resposta em milissegundos, sem rede nem tokens. Trade-off: frase fora do padrão precisa de regra nova.
- **desfazer-por-fotografia** — Antes de executar, guarda o estado dos domínios afetados, e desfazer reaplica essa fotografia. No box, limpa tudo e remarca o plano inteiro, não só o item alterado.
- **uma-confirmacao-por-frase** — O roteador silencia o aviso sonoro de cada serviço enquanto executa o lote; a resposta falada confirma todos juntos.

## Gotchas

- **unidade-e-litro** — O roteador, a SDK e o Auto-Fuel trabalham só em litros; não há conversão de galões.
- **ordem-das-acoes-importa** — `clear_all` precisa ser a primeira ação do lote. A correção de erros do STT roda antes de tudo, então regra nova deve ser testada com o texto já normalizado, sem acento nem pontuação.
- **aviso-ao-auto-fuel-por-texto** — `handle_command` decide pausar o Auto-Fuel procurando "litro", "abastecimento" ou "serviços de box limpos" na descrição das ações. Mudar essas frases em `execute_actions` quebra a pausa sem erro.
- **enviado-nao-e-aplicado** — `sent_to_sim` só diz que a mensagem saiu com o simulador conectado. A SDK não confirma, e o `PitCommand` só vale com o piloto no carro; o resultado real está em `pit_sv_flags` e `pit_sv_fuel_l`.
- **desfazer-usa-telemetria** — A fotografia do box vem do estado recebido pelo comando, não de um registro próprio. Teste com mock precisa atualizar `_latest_state` entre comandos.
- **composto-medium-igual-a-wet** — Na SDK o composto é um índice: "medium" e "wet" viram 1; "soft" e "dry", 0.
- **listas-duplicadas** — Telas e overlays válidos estão no `command_router.py` e em `main.py` (`request_ui_navigation`, `_ALL_OVERLAY_IDS`); item novo precisa entrar nos dois e no prompt da IA.

## Alternativas consideradas e rejeitadas

- **macro-automatica-no-box** — "Quero entrar no box" já avisou no chat sozinho; o envio automático foi retirado e um teste impede a volta.
