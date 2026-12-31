# SPEC-20261231-1701-voz-frases-variacao: Voz frases variacao

**Porte:** M | **Áreas:** alertas, voz | **Branch:** spec/voz-frases-variacao | **Base:** main
**Programa:** engenheiro-humanizado
**Ordem:** 1

## Pedido

> O que é: os alertas e as confirmações do engenheiro passam a ter 3 ou 4 versões cada, sorteadas sem repetir a última, com gíria leve e sem ofensa. Para o piloto, que hoje ouve sempre a mesma frase e só os números mudam.
>
> Pedido do usuário (31/12/2026): "sugestões de melhorias na comunicação da VOZ do engenheiro, que seja uma fala mais humanizada e fluida. pode colocar girias (sem ofensas)". Aprovou a lista de 14 SPECs e o estilo "Parceiro" de fábrica.
>
> Áreas: alertas, voz. Porte provável: M.
>
> Hoje (visto no código):
> - `FIXED_ALERTS` em src/audio/alerts.py:26-159 tem um texto só por alerta; não há `random.choice` nem mecanismo de variação em `src/`.
> - Combustível baixo e Rejoin são montados em src/rules/engine.py:43 e :327-339; coach de curvas em src/telemetry/lap_analyzer.py:808-821.
>
> Exemplos aprovados pelo usuário:
> - combustível crítico: "Tanque no osso! Box nesta volta."
> - rival da frente no box: "O da frente foi pro box. Pista limpa, senta a bota!"
> - melhor volta: "Voltaça! Melhor volta sua." / "Aí sim, tá voando!"
> - incidente: "Mais um incidente. Segura a onda aí."
> - última volta: "Última volta! Traz esse carro pra casa."
> - limitador: "Limitador! Tira o pé!"
>
> Regras propostas:
> - cada alerta tem lista de versões; a sorteada nunca repete a anterior do mesmo alerta.
> - nos críticos a palavra-chave abre a frase ("Box", "Limitador", "Bandeira preta") e a frase fica curta.
> - gíria sem palavrão, sem ofensa e sem deboche do piloto.
> - as versões seguem o estilo escolhido na demanda voz-personalidade-apelido; sem ela, vale o estilo "Parceiro".
>
> Cuidados:
> - armadilha alertas/wav-em-cache-vence-o-texto: um .wav em cache/audio toca no lugar do texto; texto alternativo força síntese na hora (src/audio/player.py:312-357). Decidir: sintetizar as versões na hora ou gravar cache por versão.
> - as demonstrações da Ajuda citam frases exatas (src/ui/web_bridge.py:50-128, frontend/src/views/HelpView.tsx:34-50).
> - testes que comparam o texto do alerta precisam aceitar qualquer versão da lista.
> - fora: spotter por voz ("carro ao lado"), desfeito pelo usuário em 30/12/2026 (alertas, já rejeitado).

## Contrato

- [x] nova alertas/frases-com-versoes: Cada alerta fixo, cada frase do Rejoin e cada frase do coach de curvas tem de 3 a 4 versões em cada estilo sorteado (todos menos o "serio", que guarda a frase única de antes); a sorteada nunca repete a última versão daquela mesma fala que entrou na fila do player (no coach, a última sorteada), e é a versão sorteada que vai para o feed e para o contexto da IA.
- [x] nova alertas/critico-abre-com-palavra-chave: Nos alertas críticos (combustível crítico, limite de incidentes, bandeira preta, limitador de box e o "aguarde" do Rejoin) toda versão dos estilos sorteados abre com a palavra-chave do alerta ("Box", "Tanque" ou "Combustível"; "Incidentes" ou "Limite"; "Bandeira preta"; "Limitador"; "Aguarde", "Segura" ou "Espera") e tem no máximo 8 palavras; o estilo "serio" guarda as frases de antes, que não seguem isso (suposto)
- [x] nova alertas/giria-sem-ofensa: Nenhuma versão de fala tem palavrão, ofensa ou deboche do piloto; a gíria é leve ("senta a bota", "segura a onda", "voltaça").
- [x] nova alertas/estilo-parceiro-de-fabrica: As versões são guardadas por estilo: "serio" traz a frase única de antes e "parceiro", com gíria leve, é o de fábrica enquanto não houver configuração de estilo; estilo que não tem versões para uma fala usa as do "parceiro" e, na falta delas, a do "serio" (suposto)
- [x] nova alertas/versao-sorteada-sintetizada-na-hora: Com voz configurada, todo alerta é sintetizado na hora com a versão sorteada, e o `.wav` de `cache/audio` não toca; sem voz configurada toca o `.wav`, e o feed mostra a frase do estilo "serio", que é a que ele diz (suposto)
- [x] muda alertas/combustivel-baixo-diz-a-autonomia: Toda versão da frase de combustível baixo diz a autonomia do momento, arredondada para cima ("menos de duas voltas"), e é sintetizada na hora; um áudio gravado em cache só toca se não houver voz configurada.
- [x] nova alertas/rejoin-sem-medida-diz-perto: Sem a medida do carro que vem, as frases "aguarde" e "atenção" do Rejoin e o registro delas no controle de corrida dizem "perto" no lugar do tempo (suposto)

## Memória

- alertas esquecer wav-em-cache-vence-o-texto: com voz configurada o .wav de cache/audio não toca mais; a frase vem da versão sorteada.
- alertas decisão sintetiza-em-vez-de-cache-por-versao: as versões são sintetizadas na hora e o .wav só toca sem voz configurada; perde-se a fala instantânea e offline do cache gerado por `tts_client --generate-cache`, que nenhuma parte do app gera sozinha.
- alertas armadilha sem-internet-e-sem-piper-cala-o-alerta: com voz online configurada, sem internet e sem voz Piper instalada, o alerta fixo não cai no .wav de cache: a síntese falha e a fala se perde, como em voz/reserva-sem-internet.
- alertas armadilha versao-nova-entra-em-phrases: a frase dita vem de `PHRASES` em src/audio/alerts.py, não de `FixedAlert.text`, que é só o estilo "serio", o rótulo do .wav e a reserva quando falta o dado da lacuna; mudar `text` não muda o que o piloto ouve.
- alertas armadilha estilo-novo-precisa-de-todas-as-falas: estilo acrescentado em `PHRASES` só numa parte das falas usa as versões do "parceiro" nas outras, sem erro; os testes de 3 a 4 versões e dos críticos percorrem todo estilo que aparece em `PHRASES`, menos o "serio".
- alertas armadilha coach-marca-ao-sortear: a frase do coach é dada como dita quando o callout é criado, antes de a fila aceitar; se o player recusar, a versão seguinte ainda evita aquela.
- alertas armadilha ajuda-cita-frases-que-o-app-nao-diz: as demonstrações da Ajuda (HELP_DEMO_ITEMS e DEMO_DETAILS) têm texto e mp3 próprios ("Atenção, combustível baixo. Três voltas restantes.", "Segure! Tráfego se aproximando na pista.") que não saem de `PHRASES`; já divergiam antes das versões.
- alertas rejeitado cache-de-wav-por-versao: gravar um .wav por versão e por voz pedia pré-geração e invalidação por texto que o app não tem; a voz Edge já guarda em memória o que sintetizou.
- alertas rejeitado recusar-alerta-sem-o-dado-da-lacuna: levantar erro em `enqueue_alert` sem `fields` quebrava chamadas antigas de teste com "fuel_low"; ficou a frase do catálogo.

## Fora

- configuração e interface de estilo ("Sério", "Parceiro", "Resenha") e o nome do piloto na fala: SPEC voz-personalidade-apelido
- textos e áudios gravados das demonstrações da Ajuda: SPEC ajuda-fiel-app
- respostas a comandos ("Confirmado: 40 litros...") e falas da IA: SPEC voz-respostas-naturais
- spotter por voz ("carro ao lado"), já rejeitado

## Desenho

`src/audio/alerts.py` ganha `PHRASES` (fala -> estilo -> versões), `phrase_versions(key, style)` e a classe `PhraseBook` (`pick`, `mark`, `say`), com a instância única `PHRASE_BOOK`, cujo `style` a próxima SPEC troca. `FixedAlert.text` continua sendo a frase do estilo "serio". `AudioPlayer.enqueue_alert` sorteia quando não recebe `text` e aceita `fields` para versões com lacuna (autonomia). Rejoin (`src/rules/engine.py`) e coach (`src/telemetry/lap_analyzer.py`) sorteiam pelo mesmo `PHRASE_BOOK`.

## Fechamento

2026-12-31 17:17 · branch spec/voz-frases-variacao · base de5c0d3568

- Contrato: 7 de 7 com prova
- Regras que já valiam e ganharam teste: alertas/cooldown-por-alerta, alertas/rejoin-frases, telemetria/coach-aviso
- Suíte completa: 1422 testes em 97,3 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: alertas (+frases-com-versoes, +critico-abre-com-palavra-chave, +giria-sem-ofensa, +estilo-parceiro-de-fabrica, +versao-sorteada-sintetizada-na-hora, ~combustivel-baixo-diz-a-autonomia, +rejoin-sem-medida-diz-perto, esquecer, decisão sintetiza-em-vez-de-cache-por-versao, armadilha sem-internet-e-sem-piper-cala-o-alerta, armadilha versao-nova-entra-em-phrases, armadilha estilo-novo-precisa-de-todas-as-falas, armadilha coach-marca-ao-sortear, armadilha ajuda-cita-frases-que-o-app-nao-diz, rejeitado cache-de-wav-por-versao, rejeitado recusar-alerta-sem-o-dado-da-lacuna)
- Revisão: 7 achados
  - [importa] src/audio/alerts.py:313: o contrato diz que nos críticos "toda versão" abre com a palavra-chave e tem no máximo 8 palavras, e que cada fala tem "de 3 a 4 versões por estilo"; o estilo "serio", que existe no código, descumpre os dois: 4 dos 5 críticos saem da regra (rejoin_hold 10 palavras; incident_near_limit 10 palavras e abre com "Atenção"; black_flag e pit_limiter_off abrem com "Atenção") e toda fala tem 1 versão só. Os testes só olham o estilo de fábrica (tests/test_frases_com_versoes.py:76 e :202 usam phrase_versions(key) sem estilo), então passam com a regra quebrada em qualquer outro estilo, e o :209 chega a afirmar as 10 palavras. Hoje o "serio" só é falado sem voz configurada (.wav); a SPEC voz-personalidade-apelido vai expô-lo. Ou o contrato passa a dizer que as duas regras valem para o estilo "parceiro" (decisão do usuário, regra 1), ou o "serio" dos críticos muda; e o teste precisa percorrer todos os estilos de PHRASES. → corrigido no contrato e nos testes: as linhas frases-com-versoes e critico-abre-com-palavra-chave dizem que valem para os estilos sorteados e que o "serio" guarda a frase única de antes (como já dizia a linha estilo-parceiro-de-fabrica e como a demanda voz-personalidade-apelido pede: "Sério mantém as frases de hoje"); os testes percorrem todos os estilos de PHRASES menos o "serio". Vai ao usuário no relatório.
  - [menor] tests/test_frases_com_versoes.py:209: a docstring fala em 9 palavras e o assert confere 10 (CRITICAL_MAX_WORDS + 2); a segunda linha ('not "Pista livre".startswith(...)') é verdadeira por construção. O teste não prova nada da regra critico-abre-com-palavra-chave. → corrigido: o teste que não provava nada saiu de tests/test_frases_com_versoes.py.
  - [menor] src/audio/alerts.py:259: "Tá marcado no box." é sorteada para pit_confirmed também quando o comando desmarca: PitController.set_fuel(0) chama clear_fuel() e anuncia pit_confirmed (src/actions/pit_controller.py:230-234). O piloto tira o combustível e ouve que está marcado; a frase antiga ("Configuração de box confirmada.") era neutra. → corrigido em src/audio/alerts.py: "Tá marcado no box." virou "Box ajustado.", neutra para quando o comando desmarca.
  - [menor] src/audio/alerts.py:215: "Incidentes no limite!" sai quando ainda faltam até 3 incidentes (alertas/incidentes); dito assim, o piloto entende que já está no último. As outras duas versões dizem "perto do limite" e "chegando". → corrigido em src/audio/alerts.py: "Incidentes no limite!" virou "Incidentes quase no limite! Segura na pista."
  - [menor] src/audio/player.py:379: com voz configurada o .wav nunca mais toca, então `--generate-cache` e `pregenerate_cache` (src/audio/tts_client.py:250 e :838) viram trabalho perdido, e a armadilha alertas/wav-em-cache-vence-o-texto de docs/features/alertas.md:51 passa a dizer o contrário do código: precisa sair ou ser reescrita no close. Quem usa a Edge Antonio com cache gerado pela linha de comando, sem internet e sem Piper instalada, ouvia os alertas fixos pelo .wav e agora fica em silêncio (_start_speech levanta e o item é só logado). → procede e é a decisão do contrato (versao-sorteada-sintetizada-na-hora): a armadilha antiga sai da área e entra a nova, que conta o silêncio de quem dependia do .wav sem internet e sem Piper; vai ao usuário no relatório.
  - [menor] src/rules/engine.py:342: a fala do Rejoin sem medida foi consertada ("chegando perto"), mas o log de controle de corrida segue com "tráfego em perto" (:342) e "carro em aproximando" (:346); e a mudança de comportamento está só no journal, sem linha `(suposto)` no contrato (regra 4). → corrigido em src/rules/engine.py: o registro do controle de corrida usa a mesma lacuna da fala ("tráfego perto", "carro perto"), com a linha alertas/rejoin-sem-medida-diz-perto (suposto) no contrato e teste.
  - [menor] src/audio/player.py:437: sem `fields`, a versão com lacuna cai em `alert.text` e o fuel_low sai "Atenção, combustível baixo." sem autonomia, o que alertas/combustivel-baixo-diz-a-autonomia proíbe; tests/test_frases_com_versoes.py:117 fixa esse comportamento. Nenhum chamador de `src/` omite `fields` hoje, e o parâmetro `text` de enqueue_alert ficou sem chamador em `src/` (só testes). → não procede como defeito novo: enqueue_alert("fuel_low") sem dados já dizia "Atenção, combustível baixo." antes desta SPEC e vários testes antigos chamam assim; a regra de combustível, único chamador em src/, sempre manda a autonomia, e há teste disso.
- Decidido sem o usuário: alertas/critico-abre-com-palavra-chave, alertas/estilo-parceiro-de-fabrica, alertas/versao-sorteada-sintetizada-na-hora, alertas/rejoin-sem-medida-diz-perto
- Contrato emendado, alertas/frases-com-versoes: a revisão mostrou que 'por estilo' e 'toda versão' contradiziam a linha estilo-parceiro-de-fabrica do próprio contrato e a demanda seguinte ('Sério mantém as frases de hoje'): o estilo serio guarda a frase única de antes; nada do pedido sai (era: "nova alertas/frases-com-versoes: Cada alerta fixo, cada frase do Rejoin e cada frase do coach de curvas tem de 3 a 4 ve…")
- Contrato emendado, alertas/critico-abre-com-palavra-chave: a revisão mostrou que 'por estilo' e 'toda versão' contradiziam a linha estilo-parceiro-de-fabrica do próprio contrato e a demanda seguinte ('Sério mantém as frases de hoje'): o estilo serio guarda a frase única de antes; nada do pedido sai (era: "nova alertas/critico-abre-com-palavra-chave: Nos alertas críticos (combustível crítico, limite de incidentes, bandeira …")
