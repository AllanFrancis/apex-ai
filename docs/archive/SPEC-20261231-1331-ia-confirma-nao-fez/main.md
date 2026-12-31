# SPEC-20261231-1331-ia-confirma-nao-fez: Ia confirma nao fez

**Porte:** M | **Áreas:** ia, box | **Branch:** spec/ia-confirma-nao-fez | **Base:** main
**Programa:** correcoes-do-levantamento
**Ordem:** 3

## Pedido

> Quando a ação pedida pela IA é recusada, o piloto ouve a confirmação assim mesmo: "Marquei 200 litros" sem nada marcado (`src/ai/strategist.py`, `ask`). Confirmado lendo e reproduzido no levantamento.
>
> No mesmo trecho:
> - Resposta cortada no limite de tokens é lida em voz alta como JSON cru (`parse_structured_engineer_response`). Reproduzido.
> - Erro ao executar a ação conta como falha do provedor: a fila tenta outro e pode repetir a ação. Reproduzido com ação que lança exceção; não se sabe se alguma real lança.
> - Sem IA, "qual foi meu tempo de volta" responde o clima, porque "temp" casa com "tempo". O mesmo com "sof" em "sofrendo" e "bar" em "barulho". Confirmado lendo.
> - Com o Gemini como única opção e uma só chave, a chamada não tem limite de tempo. Só lido.

## Contrato

- [x] nova ia/fala-o-que-foi-feito: Quando uma ação pedida pela IA é recusada, falha ou sai diferente do pedido (teto do tanque, tanque já suficiente, sem média de consumo, litros com decimal, valor levado ao limite), o piloto não ouve a confirmação da IA: ouve o que foi feito de verdade e o que não foi. Ajuste relativo de volume ou velocidade sempre fala o valor final. Com tudo feito como pedido, vale o texto da IA.
- [x] nova ia/resposta-cortada: Resposta da IA em JSON cortado ou quebrado nunca é lida crua: o piloto ouve só as frases completas, com o aviso de que ela veio cortada e de que nenhum ajuste foi feito; se a parte perdida era uma ação, ouve só que nada foi alterado. (suposto)
- [x] nova ia/erro-na-acao-nao-troca-provedor: Erro ao executar a ação não conta como falha do provedor, não repete a ação em outro e não vira resposta local; o que já tinha sido feito entra na resposta e pode ser desfeito.
- [x] nova ia/tempo-limite-gemini: Toda chamada ao Gemini para responder, fazer o debriefing ou testar a chave tem limite de tempo, também quando ele é a única opção com uma só chave: 10,5 s sem dados na pergunta ao vivo, 30 s no debriefing e 15 s no teste. (suposto)
- [x] nova ia/local-por-palavra-inteira: Na resposta sem IA, "temp", "sof" e "bar" só valem como palavra inteira; pergunta sobre tempo de volta responde a última e a melhor volta, e "tempo" só é clima quando a frase fala do clima. (suposto)
- [x] muda ia/acoes-da-lista-permitida: Ação da IA só roda se estiver em `ALLOWED_ACTIONS`; a fora dela, a sem o valor obrigatório, combustível fora de 0 a 150 L, volume fora de 0 a 100 e macro de chat fora de 1 a 15 são recusados e o piloto fica sabendo, enquanto velocidade da fala e ajustes relativos são levados ao limite; texto de chat é cortado em 80 caracteres.
- [x] muda box/ia-lista-fechada: Ação vinda da IA só roda se estiver em `ALLOWED_ACTIONS` e com parâmetros válidos; a inválida é recusada sem derrubar as outras, e a resposta falada diz que ela não foi feita.
- [x] vale ia/texto-solto-nao-executa: JSON cortado continua sem executar nada; agora o piloto também fica sabendo.
- [x] vale box/limite-de-litros: litros da IA acima do tanque vão ao teto e o piloto ouve o valor enviado.
- [x] vale box/chat-intervalo: envio pela IA dentro dos 3 s é recusado e o piloto ouve a recusa.
- [x] vale box/chat-livre-exige-foco: chat da IA bloqueado por falta de foco não é confirmado.
- [x] nova box/ate-o-fim-que-nao-cabe: Por fala ou pela IA, quando o combustível até o fim não cabe no tanque, o app marca o que cabe e diz que não chega até o fim; tanque cheio que não basta não é chamado de suficiente. (suposto)

## Memória

- ia decisão acao-fora-do-rodizio: A ação roda depois do laço de provedores, não dentro dele; assim um erro nela não bloqueia chave nem repete a ação, e em troca a pergunta não é refeita em outro provedor.
- ia decisão fala-factual-no-lugar-da-ia: Se algo saiu diferente do pedido, a fala da IA inteira é trocada pelos fatos, mesmo que trouxesse informação útil junto; misturar as duas deixaria confirmação e recusa na mesma resposta.
- ia armadilha confirmacao-sem-acao: Se a IA disser que marcou algo e mandar `actions` vazia, o piloto ainda ouve a confirmação; só pelo texto não dá para distinguir de uma resposta informativa.
- ia armadilha tempo-e-clima-ou-volta: "tempo" é volta, clima ou duração; a ordem no `_local_fallback` é temperatura, meu tempo, clima e só então volta, e mudar a ordem quebra frases de um dos lados.
- ia rejeitado outro-provedor-quando-corta: Tentar outro provedor quando a resposta vem cortada foi descartado, porque o limite de tokens é parecido em todos e a espera dobraria.
- box armadilha tres-listas-na-execucao: `execute_actions` separa o que foi feito (`out_executed`), o que falhou (`out_errors`) e o que saiu diferente (`out_changed`); ação nova que possa divergir do pedido precisa entrar em `out_changed`, senão a confirmação da IA volta a ser falsa.
- projeto decisão fluxo-resposta-da-ia: resposta do provedor → validação no roteador, que lista as recusas → execução fora do rodízio → fala da IA só se tudo saiu como pedido, senão os fatos.

## Fora

- A IA dizer que fez algo sem pedir ação nenhuma no JSON: só o texto dela não permite saber com segurança.

## Fechamento

2026-12-31 13:40 · branch spec/ia-confirma-nao-fez · base 1dc90d6409

- Contrato: 12 de 12 com prova
- Regras que já valiam e ganharam teste: box/litros-falados
- Suíte completa: 603 testes em 69,8 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: ia (+fala-o-que-foi-feito, +resposta-cortada, +erro-na-acao-nao-troca-provedor, +tempo-limite-gemini, +local-por-palavra-inteira, ~acoes-da-lista-permitida, decisão acao-fora-do-rodizio, decisão fala-factual-no-lugar-da-ia, armadilha confirmacao-sem-acao, armadilha tempo-e-clima-ou-volta, rejeitado outro-provedor-quando-corta); box (~ia-lista-fechada, +ate-o-fim-que-nao-cabe, armadilha tres-listas-na-execucao); projeto (decisão fluxo-resposta-da-ia)
- Revisão: 14 achados
  - [bloqueia] src/actions/command_router.py:1267: ação da IA sem "name"/"action" não conta como recusa, e a confirmação falsa volta. Com {"type":"set_fuel","liters":40}, {"set_fuel":{"liters":40}} ou {"params":{"liters":40}}, nada é enviado ao box, nada é avisado e o piloto ouve o texto da IA ("Marquei 40 litros"). ia/fala-o-que-foi-feito e ia/acoes-da-lista-permitida pedem que ele saiba. Só item vazio ou nome explícito de "nenhuma" deveria passar calado. → corrigido, item sem nome mas com conteúdo conta como pedido recusado; só item vazio ou nome de "nenhuma" passa calado.
  - [bloqueia] src/ai/providers.py:364: JSON cortado ainda é lido cru quando há texto antes dele e o corte vem antes de "reply":". 'Claro: {"actions":[{"name":"clear_all"' e 'Ok\n```json\n{"actions":[{"na' voltam inteiros para a voz. ia/resposta-cortada diz "nunca é lida crua"; o teste só cobre prefixo quando "reply" já chegou. → corrigido, começo de objeto JSON é reconhecido em qualquer ponto do texto, mesmo antes de "reply" chegar.
  - [bloqueia] src/ai/strategist.py:1192: test_provider("gemini") cria o Client sem http_options (timeout medido: None; o httpx do SDK também vem com timeout=None). Conexão presa no botão de testar chave nunca volta. ia/tempo-limite-gemini diz "toda chamada ao Gemini tem limite de tempo". → corrigido, o teste de chave tem limite de 15 s; a voz do Gemini é da área voz e será levada ao usuário.
  - [importa] src/ai/strategist.py:171: "como está meu tempo de volta?", "como tá meu tempo?" e "como vai meu tempo de volta" respondem o clima, porque "como está ... tempo" vence antes da checagem de volta. É o mesmo defeito do pedido e contraria ia/local-por-palavra-inteira. → corrigido, "meu", "melhor", "último" e "fiz" junto de "tempo" vencem o padrão de clima.
  - [importa] src/ai/strategist.py:171: perguntas de clima que antes acertavam agora respondem desgaste de pneu: "o tempo vai mudar?", "o tempo vai melhorar?", "que tempo está fazendo?", "o tempo está nublado?" e "o tempo está bom?" dão "Volta 0 do stint, desgaste estimado baixo...". Regressão. → corrigido, as frases de clima com "o tempo vai/está..." voltaram a responder o clima e estão no teste.
  - [importa] src/actions/command_router.py:1543 (e 1562): "até o fim" limitado pelo tanque não entra em out_changed. Com 20 L no tanque de 100 L e 182 L necessários, envia 80 L, a corrida não fecha e o piloto ouve a confirmação da IA sem aviso. O contrato cita o teto do tanque. → corrigido, o que cabe no tanque sem chegar ao fim é dito assim, por fala e pela IA.
  - [importa] src/actions/command_router.py:1540 (e 1559): com o tanque cheio (100 de 100 L) e 182 L necessários, o espaço livre é zero e o piloto ouve "tanque já suficiente até o fim", que é falso (can_finish_without_pit=False). A frase já existia, mas agora substitui a fala da IA. → corrigido, tanque cheio que não basta é dito como cheio, não como suficiente.
  - [importa] src/actions/command_router.py:1334: velocidade de fala levada ao limite não entra em out_changed. A IA pede 3, aplica 1.65x e o piloto ouve o texto da IA ("velocidade em 3x"). Saiu diferente do pedido e contraria ia/fala-o-que-foi-feito; o mesmo com adjust_volume +20 quando já está em 100%. → corrigido, valor levado ao limite e todo ajuste relativo falam o valor aplicado.
  - [menor] src/actions/command_router.py:1319: set_volume com percent=-1 é aceito, mas o contrato recusa fora de 0 a 100; no app, -1 com som ligado não muda nada e o texto da IA é confirmado. → corrigido, a IA não pode mais mandar -1; o "volta o som" local não passa por essa validação.
  - [menor] src/actions/command_router.py:1533: litros quebrados da IA (37.4) enviam 38 e o piloto ouve o texto da IA com 37,4; box/litros-falados pede o valor enviado. → corrigido, litros com decimal falam o valor enviado.
  - [menor] src/ai/providers.py:324: '{"reply":"Marquei 40 litros.","act' vira "Marquei 40 litros. A resposta veio cortada e não alterei nada.": a fala se contradiz. → corrigido, o aviso virou "se era um ajuste, não foi feito", que não contradiz a frase anterior.
  - [menor] src/ai/providers.py:352: '{"reply":"Tudo certo.","actions":"none"}' ou "actions":[null] descarta uma resposta boa e diz que o pedido chegou incompleto, embora nenhuma ação tenha sido pedida. → corrigido, "none" e lista só com nulos contam como nenhuma ação.
  - [menor] src/ai/providers.py:331: resposta cortada dentro de <think> (sem o fechamento) é lida em voz alta como veio, com a tag; já era assim antes. → corrigido, raciocínio cortado sem fechamento não é mais lido.
  - [menor] src/actions/command_router.py:1381: se change_tires der erro depois do primeiro comando de roda, o que já foi enviado não entra em reversible_succeeded: não aparece na resposta nem pode ser desfeito. Só lido. → não procede como mudança: a resposta já diz que deu erro e manda conferir o que ficou marcado; não há sinal de que a SDK real falhe entre rodas.
- Decidido sem o usuário: ia/resposta-cortada, ia/tempo-limite-gemini, ia/local-por-palavra-inteira, box/ate-o-fim-que-nao-cabe
- Contrato emendado, ia/fala-o-que-foi-feito: a revisão independente mostrou casos que as linhas não cobriam (era: "nova ia/fala-o-que-foi-feito: Quando uma ação pedida pela IA é recusada, falha ou sai diferente do pedido (teto do tanq…")
- Contrato emendado, ia/resposta-cortada: a revisão independente mostrou casos que as linhas não cobriam (era: "nova ia/resposta-cortada: Resposta da IA em JSON cortado ou quebrado nunca é lida crua: o piloto ouve só as frases comp…")
- Contrato emendado, ia/tempo-limite-gemini: a revisão independente mostrou casos que as linhas não cobriam (era: "nova ia/tempo-limite-gemini: Toda chamada ao Gemini tem limite de tempo, também quando ele é a única opção com uma só c…")
- Contrato emendado, box/ate-o-fim-que-nao-cabe: o botão da interface e o /pit fuel têm texto próprio e não fazem parte desta demanda (era: "nova box/ate-o-fim-que-nao-cabe: Quando o combustível até o fim não cabe no tanque, o app marca o que cabe e diz que nã…")
