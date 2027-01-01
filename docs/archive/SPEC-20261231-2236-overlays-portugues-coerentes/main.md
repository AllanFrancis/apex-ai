# SPEC-20261231-2236-overlays-portugues-coerentes: Overlays portugues coerentes

**Porte:** M | **Áreas:** overlays | **Branch:** spec/overlays-portugues-coerentes | **Base:** main
**Programa:** engenheiro-humanizado
**Ordem:** 13

## Pedido

> O que é: os overlays usam português, o mesmo marcador de vazio, as mesmas cores e o mesmo formato entre si, e o piloto descobre como mover e travar.
>
> Pedido do usuário (31/12/2026): "sugestões de melhorias na comunicação da VOZ do engenheiro, que seja uma fala mais humanizada e fluida. pode colocar girias (sem ofensas) e melhorias em todo o sistema. tanto nas informações mostradas como na usabilidade." Aprovou a lista de 14 SPECs.
>
> Áreas: overlays. Porte provável: M ou G (são 11 nativos e 11 do OBS).
>
> Hoje (visto no código; BO2 = src/ui/desktop/bo2_widgets.py, EX = src/ui/desktop/extra_overlays.py, OV = src/ui/desktop/overlays.py, OBS = src/obs/overlay_server.py):
> - inglês e siglas: "Lap 5/~20", "BEST", "LAST", "GAP", "STINT", "TOW", "PIT", "OUT", "Class {id}" (BO2:159, :214, :252-258, :479-489); "HOLD", "Caution", "Clear" com número sem unidade (BO2:743-753, OBS:788); "LIMITADOR ON/OFF", "OBR 12s", "OPC 14s", "PIT ROAD", "STOP 6.4s", "LIM 60" (EX:169-234); "BOX: SEM FUEL", "L/v", "6.5v" (EX:423, :444, :447); "FUEL BOX" (OBS:1366); incidentes "×4/17" sem rótulo (BO2:546-547).
> - "L12" é volta do líder (BO2:459) e voltas do stint (BO2:493); em outros overlays "L" é litro.
> - oito marcadores de vazio diferentes ("--:--", "-:--.---", "--.---", "—", "--", "-.-k", "---", "9.9+"), nenhum com motivo; desgaste desconhecido "--%" sai em verde (EX:813); o Pit Lane assume 60 km/h sem avisar (EX:116).
> - gap com 1 casa no Relative e no Standings (BO2:461, :664) e 2 em Frente & Trás (EX:1195); sinal diferente em cada um (EX:743).
> - cores contraditórias: em Frente & Trás, à frente é verde e atrás vermelho (EX:1211-1212); no card de grid, atrás é verde e à frente amarelo (EX:744).
> - margem: verde a partir de +0,5 no mini overlay (EX:390) e a partir de 0 no card (EX:765).
> - "▲ -0.12s" vale tanto para o carro da frente quanto para o de trás (EX:1200-1204).
> - cor como único sinal: volta a mais ou a menos no Relative (BO2:601-605, OBS:551), distância no radar (src/ui/desktop/radar_widget.py:311-319), rival a menos de 1 s (EX:1194, :1207, :1218).
> - card "PNEUS" do OBS mostra combustível, limite e reparo, sem pneu (OBS:1361-1369).
> - mover só destravado, com a etiqueta "ARRASTE" que não diz como travar de novo (OV:113-149); escala e opacidade gerais, de 0,75 a 1,50 (OV:216, :347-352); o botão mostra "Travados (click-through)" (frontend/src/views/OverlaysObsView.tsx:123).
> - posições de fábrica: Pit Lane em y=190 e Frente & Trás em y=186, centralizados (OV:241-246); suposição: se cobrem no pit.
> - nomes: "Standings BO2", "Radar Forza", "Delta Bar F1", "Pit Exit Ghost" (OverlaysObsView.tsx:6-16).
>
> Regras propostas:
> - rótulos em português, com as mesmas abreviações da demanda interface-vocabulario-numeros.
> - um marcador de vazio só, em cor neutra, com motivo onde couber.
> - gap, margem e tendência com o mesmo formato, o mesmo sinal e a mesma cor em todos.
> - onde a cor é o único sinal, entra um símbolo ou texto curto.
> - destravado, o overlay mostra como travar; posições de fábrica sem sobreposição.
>
> Fora (pode virar demanda própria): escala e opacidade por overlay.
>
> Cuidados:
> - cada overlay tem versão nativa e versão OBS; mudar uma só deixa as duas diferentes.
> - posição já salva pelo usuário em config/settings.yaml não é movida.

## Contrato

- [x] nova overlays/texto-em-portugues: Todo texto dos 11 overlays, no nativo e no OBS, sai em português de uma tabela só (`LABELS` e as funções de `src/obs/overlay_text.py`, que o nativo chama e o OBS recebe como `OV` e espelho em JavaScript de `shared_js`), com as abreviações e casas de interface/vocabulario-de-piloto e vírgula decimal: "Volta 5/~20", MELHOR, ÚLTIMA, DIF, selos REBOQUE, BOX e SAIU, "Classe", ESPERE, ATENÇÃO e LIVRE com "2,4 s", LIMITADOR LIGADO e DESLIGADO, "REPARO OBRIG. 12 s", "REPARO OPC. 14 s", "PARADA 6,4 s", NA VIA DO BOX, "LIMITE 60", "BOX: SEM COMBUSTÍVEL", "2,85 L por volta", "INC 4/17", tipo de sessão traduzido (Corrida, Treino, Classificação), rodas DE DD TE TD e pedais A F E; "V12" é só o número da volta (líder) e "12 v" é quantidade de voltas (stint), e "L" é só litro; o mesmo dado sai com o mesmo texto no nativo e no OBS (suposto)
- [x] nova overlays/vazio-unico: O único marcador de vazio dos overlays é "--", em cor neutra (#94a3b8), inclusive para tempo de volta, relógio da sessão, SOF, delta, gap, margem, autonomia e desgaste (que sem leitura nunca sai verde); onde cabe, o motivo vai escrito ao lado: "-- (complete uma volta)" na média de consumo, "sem volta de referência" no rodapé da barra de delta e "Sem tráfego" em Frente & Trás (suposto)
- [x] nova overlays/gap-margem-tendencia: Gap tem 1 casa e o sinal de telemetria/sinal-do-gap em todo overlay ("+" carro à frente, "-" atrás): "+1,2" no Relativo, "+0,7 s" em Frente & Trás, no cartão de grid e no mapa, e "+1,2" para o líder na Classificação, onde o líder mostra "V12"; a cor do gap não diz o lado: é neutra sem dado, âmbar abaixo de 1 s e branca no resto, e o cartão de grid mostra só o gap para o piloto; a margem de combustível é "+1,5 v", verde a partir de +0,5 v, âmbar de 0 a +0,5 v e vermelha abaixo de 0, igual no mini overlay e no cartão; a tendência do overlay nativo é a variação do gap em módulo, "fecha 0,12 s" ou "abre 0,12 s" para os dois lados, verde quando é bom para o piloto (fechar no da frente, abrir do de trás) e âmbar no contrário (suposto)
- [x] nova overlays/cor-com-sinal: Onde a cor era o único sinal entra um texto curto: no Relativo, "+1V" no carro uma volta à frente e "-1V" no retardatário, num selo ao lado do nome; no radar, "!!" sobre o carro a menos de 0,20 s e "!" até 0,50 s; em Frente & Trás, "· PERTO" no rótulo do rival a menos de 1 s (suposto)
- [x] nova overlays/cartao-pneus-mostra-pneu: O cartão PNEUS do OBS mostra o desgaste das quatro rodas (DE, DD, TE, TD) lido de `wear_pct` e `wear_estimated` (telemetria/desgaste-num-campo-so), com "~" na estimativa, as voltas do stint e o composto; o plano de box (ABASTECER, LIMITE DO BOX, REPARO) fica só no cartão PLANO DE BOX; o cartão nativo lê os mesmos dois campos
- [x] nova overlays/destravado-ensina-a-travar: Destravado, cada overlay mostra uma etiqueta de duas linhas: "ARRASTE: <nome>" e 'Travar: botão no app ou diga "travar overlays"'; na tela Overlays & OBS o botão diz "Travados (o clique passa para o jogo)" ou "Destravados (clique aqui para travar)" e, destravado, um aviso repete como travar; a expressão "click-through" não aparece em tela, menu, Ajuda nem README (suposto)
- [x] nova overlays/posicoes-de-fabrica-sem-sobreposicao: Nas posições de fábrica, os overlays da coluna central (Spotter e Retorno, Barra de Delta e Frente & Trás, nesta ordem de cima para baixo) são empilhados pela altura de quem vem antes, com 8 px de folga, e não se cobrem em nenhuma escala de 0,75 a 1,50 (na escala 1,0: y 18, 104 e 186); a Barra do Box fica na base, 8 px acima de Pedais e Volante, e os dois não se cobrem em nenhuma escala; de 0,75 a 1,25, em 1920 × 1080 e em 1920 × 1032 (com barra de tarefas), nem a coluna central nem a Barra do Box cobrem o Radar de Proximidade, e na escala 1,0 em 1920 × 1080 nenhum dos 11 cobre outro; posição já salva não é movida (suposto)
- [x] nova overlays/nomes-em-portugues: Os overlays chamam-se Classificação, Relativo, Spotter e Retorno, Pedais e Volante, Radar de Proximidade, Barra do Box, Barra de Delta, Frente & Trás, Mini Combustível, Mapa da Pista e Legenda do Rádio em todas as listas (tabela `OVERLAY_NAMES`, título da janela nativa, lista do OBS, Configurações da interface antiga, tela Overlays & OBS, Ajuda, README e o que o engenheiro fala, com o gênero certo: "classificação ocultada", "barra do box ativada"); os ids não mudam e o comando de voz aceita os nomes novos e os antigos ("overlay de grid", "standings", "pit lane", "barra de delta") (suposto)
- [x] muda overlays/pit-lane-excesso: A Barra do Box acusa excesso acima de 2 km/h do limite. Sem limite informado pela pista, assume 60 km/h e avisa que é suposto: "/ ~60 km/h" ao lado da velocidade e "LIMITE ~60 (suposto: pista não informou)" no rodapé, no nativo e no OBS
- [x] entrega espelho-dos-formatos: `src/ui/vocabulary.py` ganha os formatadores de `format.ts` que os overlays usam (sinal, litros, voltas, gap, delta, porcentagem) e um teste confere a igualdade com o TypeScript | comando: `.venv/Scripts/python.exe -m pytest -q tests/test_overlays_portugues.py`

## Memória

- overlays decisão tabela-unica-de-texto: rótulos, cores, limiares e formatos dos overlays moram em `src/obs/overlay_text.py`; o nativo importa o módulo e o OBS recebe `shared_js()` (tabela `OV` e funções `ov*`) dentro de `_shared_js_helpers`; rótulo ou formato novo entra ali e no espelho JavaScript, e `tests/test_overlays_portugues.py` roda o JavaScript no node contra o Python
- overlays decisão margem-em-tres-faixas: verde a partir de +0,5 v, âmbar de 0 a +0,5 v e vermelho abaixo de 0, decidido pelo número escrito; o mini overlay deixava âmbar até -1,0 e o cartão era verde a partir de 0; as telas React continuam com duas faixas (verde a partir de 0)
- overlays decisão gap-sem-cor-de-lado: a cor do gap só diz perto (âmbar abaixo de 1 s); o lado é do sinal, "+" à frente; perde-se o verde e vermelho de Frente & Trás
- overlays decisão barra-do-box-na-base: a posição de fábrica da Barra do Box é acima de Pedais e Volante, não mais no centro em y 190; na escala 1,50 em 1080p a coluna central e o radar ainda se cobrem, porque não cabem na altura
- overlays armadilha vocabulario-fora-de-src-ui: `src/obs` não pode importar `src/ui` (o `__init__` de `src/ui` importa a janela, que importa `src/obs`); por isso o vocabulário mora em `src/vocabulary.py` e `src/ui/vocabulary.py` só o reexporta, com a lista de nomes escrita à mão
- overlays armadilha builditems-roda-sozinha: `aroundPlayer` e `buildItems` do Standings do OBS são extraídas por teste e rodadas sem o resto da página: não podem chamar `ovT`, e o "Classe" ali é literal
- overlays armadilha etiqueta-do-feed-nao-e-rotulo: "PIT", "AUTO-FUEL" e "CHAT" no feed e na prévia do OBS são etiquetas que decidem a ação da legenda, não rótulos de overlay: não traduzir
- overlays rejeitado tendencia-no-obs: o OBS nunca mostrou tendência e calculá-la pede histórico no JavaScript; ficou fora
- overlays rejeitado empilhar-barra-do-box-no-centro: abaixo de Frente & Trás ela cobria o radar acima da escala 1,0 e em 1080p com barra de tarefas
- interface armadilha nomes-de-tela-antigos: `GridMapView.tsx` ainda diz "Standings BO2 Completo", "Relative ao Redor" e "Pit Exit Ghost", e o README ainda fala em ajuste individual de escala e opacidade, que é geral

## Fora

- escala e opacidade por overlay (a demanda já deixa de fora)
- tendência do gap no OBS: o OBS nunca a teve, e calculá-la pede histórico no JavaScript
- nomes das telas do app que repetem os antigos (GridMapView "Standings BO2 Completo", "Pit Exit Ghost"): são da área interface
- cores de melhor volta (roxo e verde) na Classificação

## Desenho

`src/obs/overlay_text.py` é a tabela única (nomes, rótulos, cores, limiares e funções de formato). O nativo importa o módulo; o OBS injeta `shared_js()` em `_shared_js_helpers`, e um teste roda esse JavaScript no node contra as funções do Python.

## Fechamento

2026-12-31 23:17 · branch spec/overlays-portugues-coerentes · base 766e6cb13f

- Contrato: 10 de 10 com prova
- Regras que já valiam e ganharam teste: interface/formato-unico-por-grandeza, overlays/fora-da-tela-volta-ao-padrao, overlays/gap-frente-e-tras, overlays/margem-de-combustivel, overlays/radar-de-proximidade, overlays/travado-ignora-mouse, telemetria/desgaste-num-campo-so, telemetria/sinal-do-gap
- Suíte completa: 2351 testes em 130,7 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: overlays (+texto-em-portugues, +vazio-unico, +gap-margem-tendencia, +cor-com-sinal, +cartao-pneus-mostra-pneu, +destravado-ensina-a-travar, +posicoes-de-fabrica-sem-sobreposicao, +nomes-em-portugues, ~pit-lane-excesso, decisão tabela-unica-de-texto, decisão margem-em-tres-faixas, decisão gap-sem-cor-de-lado, decisão barra-do-box-na-base, armadilha vocabulario-fora-de-src-ui, armadilha builditems-roda-sozinha, armadilha etiqueta-do-feed-nao-e-rotulo, rejeitado tendencia-no-obs, rejeitado empilhar-barra-do-box-no-centro); interface (armadilha nomes-de-tela-antigos)
- Revisão: 12 achados
  - [bloqueia] src/actions/command_router.py:1412: "oculta a classificação" e "mostra a classificação" devolvem lista vazia em parse_local_actions (rodado): "classificacao" está nos alvos (:1363) mas falta na lista de guarda (:1412-1452), então o nome novo só vale com a palavra "overlay". O engenheiro fala "classificação ocultada" e o contrato (overlays/nomes-em-portugues) diz que o comando de voz aceita os nomes novos; sem IA o pedido fica sem efeito. Os outros 10 nomes passam. O teste (tests/test_overlays_portugues.py:701) só cobre "overlay de classificação". → corrigido: "classificacao" entrou na lista de guarda do roteador, e "mostra a classificação" e "oculta a classificação" valem sem a palavra overlay (teste de voz cobre)
  - [bloqueia] src/ui/desktop/bo2_widgets.py:516: overlays/vazio-unico pede "--" em #94a3b8 "inclusive para tempo de volta, relógio da sessão, SOF", e só o gap ficou neutro. Medido na Classificação nativa sem voltas: relógio #f8fafc (:298), SOF #f1f5f9 (:363-369), MELHOR #e2e8f0 (:516-525), ÚLTIMA #cbd5e1 (:528-536); no Relativo, "SOF --" #f8fafc (:617), ÚLTIMA #cbd5e1 (:737-739) e relógio #f8fafc (:758). No OBS o mesmo: src/obs/overlay_server.py:465-466, :534, :538, :556, :582, :610, :613. O teste (tests/test_overlays_portugues.py:303-304) só exige que algum "--" seja neutro e passa com a regra quebrada. → corrigido: todo "--" da Classificação e do Relativo (relógio, SOF, melhor, última, gap) sai em #94a3b8 no nativo (`_pen`/`empty_color`) e no OBS (`ovDim`); o teste exige que todos os vazios desenhados sejam neutros
  - [bloqueia] src/ui/desktop/flags.py:23: o selo de pneu da Classificação e do Relativo escreve "S" para o composto "D" e "W" para chuva (nativo flags.py:18-24; OBS src/obs/overlay_server.py:355-357). O leitor dá "D" a quase todo carro (src/telemetry/iracing_client.py:695-697), então o overlay mostra "S" (macio) onde a tabela do app mostra "SC". O contrato (overlays/texto-em-portugues) manda usar as abreviações de interface/vocabulario-de-piloto, que diz: seco genérico é "SC" e macio é "S"; essas duas tabelas de letras ficaram fora da tabela única. → corrigido: o selo de pneu lê a letra de `TIRE_COMPOUNDS` ("SC" para o seco genérico, "CH" para chuva) no nativo e no OBS
  - [importa] src/ui/desktop/overlays.py:246: a pilha da coluna central leva a Barra do Box para cima do Radar de Proximidade. Medido nas posições de fábrica em 1920x1080 com barra de tarefas (1032 px úteis): cobre 273x16 px na escala 1,05, 325x109 px em 1,25 e 390x132 px em 1,50; Frente & Trás cobre o radar de 1,30 em diante (390x85 px em 1,50); em 1536x824 (1080p a 125%) a Barra do Box já cobre 260x88 px na escala 1,0. Antes (y fixo 190 e 186) só encostava em 1,50. O contrato só promete 1,0 em 1920x1080 e a coluna entre si, mas a troca criou sobreposição nova em escala permitida; o teste (:627-630) não olha o radar fora de 1,0. → corrigido com emenda do contrato: a Barra do Box saiu da pilha do centro e fica na base, 8 px acima de Pedais e Volante; teste cobre o radar livre de 0,75 a 1,25 em 1080 e 1032 px de altura
  - [importa] src/ui/desktop/extra_overlays.py:821: na interface antiga (PySide6, src/ui/desktop/window.py:194) o cartão PNEUS nativo nunca recebe `wear_pct` nem `wear_estimated`: só o processo dos overlays os preenche (src/ui/overlay_host.py:247-248). O cartão cai em `last_pit_wear_pct`: sem leitura de box mostra "--" nas 4 rodas enquanto o OBS mostra "~88%"; com leitura de pneu novo e 10 voltas de stint, nativo "100%" e OBS "~74%". O teste (:416-418) preenche os dois campos à mão e não vê esse caminho. → corrigido: o cartão PNEUS nativo calcula o desgaste com a mesma função do OBS (`tire_wear_by_corner`) quando `wear_pct` não veio preenchido
  - [importa] src/obs/overlay_server.py:1108: mini combustível com margem ausente e autonomia até 1,5 v (treino sem voltas de sessão): o nativo escreve "CRÍTICO" em vermelho (src/ui/desktop/extra_overlays.py:414-415) e o OBS "--" neutro; o contrato pede o mesmo texto para o mesmo dado. Do mesmo tipo: cartão de grid nativo "SOF 2.412" (extra_overlays.py:708) contra "SOF 2.4k" no OBS (overlay_server.py:1399), e Relativo sem gap, que no nativo não escreve nada (bo2_widgets.py:743) e no OBS escreve "--" (overlay_server.py:604). → corrigido: CRÍTICO sai de `fuel_margin_critical` nos dois lados (campo `fuel_critical` no OBS), o SOF do cartão de grid nativo usa o mesmo formato "2,4k" e o Relativo nativo escreve "--" quando falta o gap
  - [importa] src/ui/desktop/bo2_widgets.py:744: no Relativo o gap sai na cor da linha (branco, vermelho de quem está uma volta à frente, azul do retardatário), no nativo e no OBS (overlay_server.py:603, :610). O mesmo rival a 0,7 s aparece âmbar em Frente & Trás e no cartão de grid e branco no Relativo; overlays/gap-margem-tendencia diz "em todo overlay", neutra sem dado, âmbar abaixo de 1 s e branca no resto. → corrigido: o gap do Relativo usa a cor comum (âmbar abaixo de 1 s, branca no resto, neutra sem dado) no nativo e no OBS; a volta a mais fica no selo e na cor do nome
  - [menor] src/obs/overlay_text.py:305: a cor da margem decide pelo valor cru e o texto pelo arredondado: 0,47 escreve "+0,5 v" em âmbar e -0,04 escreve "0,0 v" em vermelho. → corrigido: a cor da margem decide pelo número escrito (arredondado a 1 casa), no Python e no JavaScript
  - [menor] src/obs/overlay_text.py:183: a etiqueta ensina 'diga "travar overlays"', mas destravar sem o jogo é uso previsto (overlays/destravado-mostra-tudo-ligado) e sem sessão o microfone é descartado (voz/surdo-sem-simulador); fora do Push-to-Talk ainda falta a palavra de chamada. → não mudei: a etiqueta dá dois caminhos e o botão do app vale sempre; a voz só vale com o simulador conectado, como qualquer comando, e o texto não cabe maior na etiqueta
  - [menor] src/obs/overlay_text.py:203: "Unknown", o padrão do leitor enquanto a sessão não foi lida (src/telemetry/iracing_client.py:441), e qualquer tipo fora da tabela saem em inglês no cabeçalho da Classificação e no rodapé do Relativo. → corrigido: "Unknown" vira "Sessão"; tipo fora da tabela continua saindo como a SDK manda
  - [menor] src/ui/desktop/bo2_widgets.py:560: na escala 0,75 o selo "REBOQUE" mede 34 px num retângulo de 32 px com a letra já no mínimo de 7 px e sai cortado; no OBS a coluna de 46 px (overlay_server.py:467) tem o mesmo aperto, sem medir. → corrigido: o selo REBOQUE encolhe até 6 px e cabe na escala 0,75
  - [menor] src/telemetry/irating_calc.py:227: SOF e iRating seguem com ponto ("2.4k") nos overlays; o contrato pede vírgula decimal e o código declara o tempo de volta como a única grandeza com ponto. → corrigido: SOF e iRating saem com vírgula ("2,4k") nos overlays nativos e do OBS
- Decidido sem o usuário: overlays/texto-em-portugues, overlays/vazio-unico, overlays/gap-margem-tendencia, overlays/cor-com-sinal, overlays/destravado-ensina-a-travar, overlays/posicoes-de-fabrica-sem-sobreposicao, overlays/nomes-em-portugues
- Contrato emendado, overlays/posicoes-de-fabrica-sem-sobreposicao: a revisão independente mediu que empilhar a Barra do Box abaixo de Frente & Trás a põe sobre o Radar de Proximidade em escalas acima de 1,0 e em telas de 1080p com barra de tarefas; ela vai para a base, acima de Pedais e Volante (era: "nova overlays/posicoes-de-fabrica-sem-sobreposicao: Nas posições de fábrica, os overlays da coluna central (Spotter e R…")
