# SPEC-20261231-1846-voz-nunca-muda: Voz nunca muda

**Porte:** M | **Áreas:** voz, ia, box | **Branch:** spec/voz-nunca-muda | **Base:** main
**Programa:** engenheiro-humanizado
**Ordem:** 4

## Pedido

> O que é: o engenheiro sempre dá um retorno curto quando o piloto fala e nada acontece, e o Auto-Fuel diz o que marcou.
>
> Pedido do usuário (31/12/2026): "sugestões de melhorias na comunicação da VOZ do engenheiro, que seja uma fala mais humanizada e fluida. pode colocar girias (sem ofensas) e melhorias em todo o sistema. tanto nas informações mostradas como na usabilidade." Aprovou a lista de 14 SPECs. Exemplos aprovados: "Não peguei, repete?" e "Tô sem IA agora, mas box e combustível seguem comigo."
>
> Áreas: voz, ia, box. Porte provável: M.
>
> Hoje (visto no código):
> - sem simulador, comando de voz e Push-to-Talk retornam sem falar (src/main.py:874-876, :881-883).
> - transcrição vazia ou sem palavra de chamada volta ao repouso sem aviso (src/audio/voice_listener.py:617, :686-690, :709-710).
> - falha dos provedores de IA só vai para o log (src/ai/strategist.py:954-955, :993-994); a fala de IA indisponível manda abrir Configurações no meio da corrida e sai até quando não há chave cadastrada (:1479, :1000-1002).
> - chamar só "Apex" não tem resposta falada; "Sim, piloto? Pode falar o comando..." é só texto de status (voice_listener.py:597, :609).
> - na entrada do pit o Auto-Fuel toca "Configuração de box confirmada." sem dizer os litros (src/actions/auto_fuel.py:215-217, src/actions/pit_controller.py:227); o valor só vai para o feed (src/main.py:1694).
> - "Confirmado: áudio silenciado." é enviado depois de zerar o volume (suposição do levantamento: o piloto não ouve).
> - "Deu erro no pedido e parei nele. Confira o que ficou marcado." não diz o que ficou marcado (strategist.py:1046).
>
> Regras propostas:
> - fala curta para: não entendi, simulador desconectado no Push-to-Talk, IA fora do ar (dizendo que box e combustível seguem funcionando) e erro no meio de um pedido (dizendo o que ficou marcado).
> - chamar só a palavra de chamada responde "Fala, piloto" ou um bipe curto.
> - o Auto-Fuel fala os litros marcados.
>
> Cuidados:
> - regra voz/surdo-sem-simulador: sem sessão o microfone é descartado; o retorno vale para o aperto do Push-to-Talk, não para escuta contínua.
> - regra voz/chamada-durante-a-fala e a armadilha alucinacao-no-silencio: não responder a eco nem a ruído.
> - respeitar o cooldown para não virar tagarelice; ver alertas/cooldown-global.

## Contrato

- [x] nova voz/retorno-quando-nao-entende: Quando o piloto fala e a transcrição vem vazia ou falha, o engenheiro responde curto, no estilo escolhido ("Não peguei, repete?"): sempre que o Push-to-Talk gravou, e na janela de 8,5 s aberta pela palavra de chamada, uma vez por chamada, reabrindo a janela. Fora do Push-to-Talk e da janela, áudio sem palavra de chamada, eco e ruído não ganham fala: o motivo do descarte e o texto ouvido ficam como dado em `last_discard` da escuta (`sem_palavra_de_chamada`, `audio_curto`, `transcricao_vazia`, `eco`). O mesmo retorno sai no máximo uma vez a cada 4 s (suposto)
- [x] nova voz/chamada-sozinha-responde: Dita sozinha, a palavra de chamada ganha resposta falada com o primeiro nome do piloto ou "piloto" ("Fala, piloto."), no máximo uma a cada 5 s (suposto)
- [x] muda voz/chamada-durante-a-fala: Enquanto o engenheiro fala, só a palavra de chamada o interrompe, mesmo dentro da janela de 8,5 s; a exceção são os 6 s seguintes à resposta à chamada ("Fala, piloto."), em que o comando dito por cima dela vale e o que só repete palavras dela é eco (suposto); transcrição de duas ou mais palavras contida no texto que ele está falando é tratada como eco e ignorada.
- [x] muda voz/surdo-sem-simulador: Sem sessão conectada no iRacing, o áudio do microfone é descartado e o Push-to-Talk não grava, mesmo com a voz ligada; o aperto do Push-to-Talk sem sessão, com a voz ligada, ganha um aviso falado de simulador desconectado, no máximo um a cada 30 s (suposto), e a escuta contínua segue calada.
- [x] muda voz/volume-e-mudo: O volume vai de 0 a 100 e fica salvo; reativar o som volta ao último volume diferente de zero, nunca abaixo de 10%, e com volume zero as falas saem da fila sem som, menos a confirmação do pedido que silenciou: a primeira resposta ao piloto nos 10 s seguintes toca no volume anterior (suposto).
- [x] nova ia/sem-ia-avisa-e-segue: Quando nenhum provedor atende e não há resposta local para a pergunta, o piloto ouve que está sem IA e que box e combustível seguem funcionando ("Tô sem IA agora, mas box e combustível seguem comigo."), sem mandar abrir Configurações, tenha ou não chave cadastrada. Quando os provedores falham e há resposta local, o mesmo aviso sai antes dela, no máximo uma vez a cada 5 minutos (suposto)
- [x] nova ia/erro-no-pedido-diz-o-que-ficou: Se a execução de um pedido da IA quebra no meio, a fala diz numa frase só o que ficou feito antes do erro ("Deu erro no meio do pedido e parei: ficou só 40 litros.") ou que nada foi feito, e com as recusas continua em no máximo 2 frases.
- [x] nova box/auto-fuel-fala-os-litros: Quando o Auto-Fuel marca o combustível com aviso (entrada do pit, ou qualquer envio fora do modo contínuo), a fala diz os litros marcados ("Marquei 42 litros pro box."), ou que não precisa abastecer quando o valor é zero; no modo contínuo, fora do pit, ele segue calado.

## Memória

- voz decisão retorno-pela-fila-com-chave-propria: os retornos ao piloto ("Não peguei", "Fala, piloto", sem simulador, sem IA) saem por `enqueue_tts` com categoria `ai` e chave `feedback_*` com cooldown próprio (4 s, 5 s, 30 s, 300 s); assim não esperam o cooldown global, mas a mesma fala não se repete. Perde-se: retorno recusado pelo limite fica sem som nenhum, e as chaves `feedback_*` ficam fora do contexto da IA.
- voz decisão descarte-so-como-dado: áudio sem palavra de chamada fora da janela e do Push-to-Talk não ganha fala, só `last_discard` na escuta (motivo, texto, hora); quem for mostrar no feed (interface-feed-radio) lê dali. Perde-se o aviso sonoro para quem esqueceu a palavra de chamada.
- voz decisão mudo-com-despedida-no-player: ao silenciar por pedido, o volume já vale zero na tela e no arquivo, e o player toca só a próxima fala de categoria `ai`, nos 10 s seguintes, no volume anterior (`allow_farewell`). Mudo pelo controle da interface não tem despedida.
- voz armadilha fala-piloto-cai-em-cima-do-comando: a resposta à chamada toca enquanto o piloto já começa o comando, e a gravação sai marcada como "durante a fala"; sem a folga de 6 s (`ACK_GRACE_SEC`) esse comando seria descartado por falta da palavra de chamada. O eco dela é reconhecido pelas palavras do texto que a fila aceitou, inclusive com uma palavra só.
- voz armadilha nao-peguei-uma-vez-por-chamada: na janela da chamada o "Não peguei" sai uma vez e reabre 8,5 s; sem esse limite (`_retry_used`), ruído de motor na janela viraria conversa sem fim.
- voz rejeitado ack-no-push-to-talk: responder "Fala, piloto" a "Apex" dito sozinho no botão quebraria voz/ptt-dispensa-chamada (a frase inteira é o comando); no botão quem responde continua sendo o engenheiro.
- voz rejeitado adiar-o-zero-do-volume: zerar o volume só depois de a confirmação tocar deixaria tela, arquivo e fotografia do desfazer com o volume antigo por alguns segundos.
- ia decisão aviso-sem-ia-separado-da-resposta: quando os provedores falham e há resposta local, o aviso de "sem IA" é uma fala à parte, antes da resposta, no máximo a cada 5 minutos; quando não há resposta local, o aviso é a própria resposta e não sai duas vezes. Com os provedores em espera e nenhum tentado, não há aviso novo.
- ia armadilha sem-ia-reconhecido-pelo-texto: `_local_fallback_with_history` e `ask` sabem que a resposta é o aviso de "sem IA" comparando com as versões do catálogo (`spoken.is_ai_offline`); versão nova fora de `PHRASES["ai_offline"]` deixa de ser reconhecida.
- box decisão auto-fuel-fala-por-alerta-proprio: o Auto-Fuel chama `set_fuel(..., say_liters=True)` e o controlador enfileira `auto_fuel_set` (com {litros}) ou `auto_fuel_none`; pedido do piloto segue com `pit_confirmed`. O cooldown de 5 s da chave vale: dois envios colados falam só o primeiro valor.
- box armadilha erro-no-pedido-numa-frase: o erro no meio do pedido leva o que ficou feito dentro da própria frase e dispensa a confirmação à parte; voltar a usar `spoken.reply(done, ...)` aqui devolve as 3 frases.

## Fora

- Mostrar no feed o que foi ouvido e descartado: é da SPEC interface-feed-radio; aqui o motivo só fica disponível como dado.
- Responder por voz, na escuta contínua, a áudio sem palavra de chamada fora da janela: seria responder a conversa, eco e ruído (voz/chamada-durante-a-fala, armadilha alucinacao-no-silencio).

## Desenho

- As falas novas entram em `PHRASES` (alerts.py) com versões por estilo; os retornos saem pela fila com categoria `ai` (não esperam o cooldown global, por serem resposta ao piloto) e cooldown próprio por chave `feedback_*`, que é o limite de repetição.
- O mudo com confirmação audível fica no player: o volume já vale zero (tela e arquivo), e só a próxima fala de categoria `ai` toca no volume anterior.

## Fechamento

2026-12-31 19:03 · branch spec/voz-nunca-muda · base da66333203

- Contrato: 8 de 8 com prova
- Regras que já valiam e ganharam teste: alertas/cooldown-global, alertas/nome-do-piloto, alertas/nome-fora-do-disco, box/confirmacao-curta, box/litros-inteiros-para-cima, box/resposta-em-duas-frases, projeto/funciona-sem-ia, voz/palavra-de-chamada, voz/ptt-dispensa-chamada, voz/tamanho-da-gravacao
- Suíte completa: 1750 testes em 125,1 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: voz (+retorno-quando-nao-entende, +chamada-sozinha-responde, ~chamada-durante-a-fala, ~surdo-sem-simulador, ~volume-e-mudo, decisão retorno-pela-fila-com-chave-propria, decisão descarte-so-como-dado, decisão mudo-com-despedida-no-player, armadilha fala-piloto-cai-em-cima-do-comando, armadilha nao-peguei-uma-vez-por-chamada, rejeitado ack-no-push-to-talk, rejeitado adiar-o-zero-do-volume); ia (+sem-ia-avisa-e-segue, +erro-no-pedido-diz-o-que-ficou, decisão aviso-sem-ia-separado-da-resposta, armadilha sem-ia-reconhecido-pelo-texto); box (+auto-fuel-fala-os-litros, decisão auto-fuel-fala-por-alerta-proprio, armadilha erro-no-pedido-numa-frase)
- Decidido sem o usuário: voz/retorno-quando-nao-entende, voz/chamada-sozinha-responde, ia/sem-ia-avisa-e-segue
