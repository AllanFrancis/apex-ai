# SPEC-20270101-0005-mapa-orientacao-emenda: Mapa orientacao emenda

**Porte:** M | **Áreas:** telemetria, overlays | **Branch:** spec/mapa-orientacao-emenda | **Base:** main
**Programa:** pendencias-do-code-review
**Ordem:** 7

## Pedido

> O que é: três defeitos do desenho da pista, achados no code review de 31/12/2026 por leitura.
> - O cartão "mapa" do overlay Apex AI (`src/ui/desktop/extra_overlays.py`, `_map_pt`) inverte o eixo Y; o overlay Mapa (`track_map_widget.py`) e o OBS não invertem; o React (`TrackMapCanvas.tsx`) inverte. O mesmo traçado sai espelhado entre telas. Falta decidir a orientação certa, com o simulador aberto, e alinhar as quatro (armadilha `desenho-duplicado-em-js`).
> - `src/telemetry/track_map.py`: as amostras são giradas para começar na linha de chegada antes de fechar o contorno, então a correção de deriva é distribuída entre dois pontos vizinhos e a emenda real (fim e começo da gravação) fica sem correção; gravação que começa na saída do box deixa um degrau no desenho, e o mapa salvo não é regravado. Não foi medido.
> - `src/telemetry/session_store.py`: a herança do histórico antigo só é tentada se a pasta do traçado não existe; se o `os.replace` falhar uma vez (arquivo em uso), a pasta nova é criada e a herança nunca mais acontece (`telemetria/historico-antigo-herdado`). Suspeita.
>
> Áreas: telemetria, overlays. Porte provável: M.

## Contrato

- [x] nova overlays/mapa-mesma-orientacao: O overlay Mapa da Pista, o cartão "mapa" do Apex AI, a página do OBS e o mapa das telas React desenham o traçado pela mesma orientação: o mesmo ponto cai do mesmo lado nas quatro. O valor fica num lugar só por lado, `MAP_FLIP_Y` com `map_y` em `src/telemetry/track_map.py` (o HTML do OBS recebe o valor do Python) e `MAP_FLIP_Y` com `mapY` em `frontend/src/config/mapOrientation.ts`, iguais por teste; nenhuma tela inverte o eixo por conta própria. `MAP_FLIP_Y` é falso: o ponto guardado já está em coordenada de tela e é desenhado sem inverter, como o overlay Mapa da Pista e o OBS já faziam (suposto)
- [x] nova telemetria/mapa-em-coordenada-de-tela: Os pontos do mapa, gravado ou desenho pronto, ficam em [0..1] com y crescendo para baixo, como a tela. Na gravação o +Y da SDK (yaw anti-horário, VelocityY para a esquerda) é invertido, então pista de curvas à direita sai no sentido horário. O desenho pronto foi escrito com y para cima e é convertido na construção, de modo que aparece igual com qualquer valor de `MAP_FLIP_Y`: Interlagos sai anti-horário, com a reta dos boxes em cima e o Lago embaixo (suposto)
- [x] nova telemetria/mapa-emenda-sem-degrau: O contorno gravado é fechado na ordem da gravação: a deriva (posição final menos a inicial, descontado o trecho de até 1,5% da volta que falta percorrer, estimado em linha reta na direção do começo) é distribuída por igual entre a primeira e a última amostra, e só depois as amostras são giradas para começar na linha de chegada. Gravação que começa fora da linha, como na saída do box, não deixa degrau: numa volta de 300 m de raio com 40 m de deriva o desenho foge no máximo 2% do raio e não tem quina acima de 10 graus (antes, 7,5% e 42 graus) (suposto)
- [x] muda telemetria/mapa-da-pista: O traçado real é gravado ao cobrir 98,5% de uma volta contínua, fica em disco com a marca `version` 2 e substitui o desenho pronto; depois disso não é regravado. Mapa antigo, gravado sem saber o traçado ou sem a marca da versão 2 (de antes da emenda corrigida, pode ter degrau), só serve de desenho provisório até a primeira volta completa, que o regrava uma vez. Entrar no pit ou sair do carro descarta a gravação parcial. O modo simulado nunca grava mapa (suposto)
- [x] muda telemetria/historico-antigo-herdado: O histórico gravado antes de o app ler o traçado passa inteiro, carro por carro, para o primeiro traçado daquela pista em que o piloto entrar com o carro; o que já foi gravado sabendo o traçado, mesmo em pista sem traçado, nunca é herdado. A herança é tentada enquanto a pasta do traçado não tiver `profile.json`: se a troca de pasta for recusada (arquivo em uso), a tentativa seguinte leva arquivo por arquivo para a pasta que a sessão já criou, e o `profile.json` antigo vai por último, só quando nada ficou para trás. Traçado que fechou uma sessão sem conseguir herdar fica com o histórico próprio, e o antigo segue inteiro na pasta dele (suposto)
- [x] entrega orientacao-conferida-no-simulador: com o iRacing aberto, o mapa gravado aparece com as curvas do lado certo nas quatro telas | manual: 1) iRacing, Test Drive em Lime Rock Park (traçado Grand Prix, pista de sentido horário, quase só curvas à direita), qualquer carro. 2) Abra o Apex AI, ligue os overlays Mapa da Pista e Legenda do Rádio com cartões de contexto, e o OBS se usar. 3) Saia do box e dê uma volta inteira sem entrar no pit (o mapa regrava uma vez mesmo se já existia). 4) Na volta seguinte olhe o ponto do seu carro em: overlay Mapa da Pista; cartão "mapa" da Legenda do Rádio (peça "mostra o mapa da pista"); tela Grid e Mapa do app; página track_map do OBS. Certo: nas quatro o ponto gira no sentido horário (como ponteiro de relógio) e a primeira curva depois da linha de chegada (Big Bend) dobra para o mesmo lado em todas. 5) Se girar no anti-horário (espelhado), troque `MAP_FLIP_Y` para True em src/telemetry/track_map.py e para true em frontend/src/config/mapOrientation.ts, rode os testes de tests/test_mapa_orientacao_emenda.py e compile a interface. 6) Sem simulador, em abrir_engenheiro_mock.bat: Interlagos aparece anti-horário, com a reta dos boxes em cima e o Lago embaixo, nas quatro telas

## Memória

- overlays decisão orientacao-e-valor-de-desenho: a orientação do mapa é um valor de desenho (MAP_FLIP_Y em track_map.py e em mapOrientation.ts), não uma conversão dos pontos; mapa já gravado no disco do piloto muda junto, e o preço é o valor existir dos dois lados, iguais só por teste
- overlays decisão orientacao-sem-inverter-conferida: MAP_FLIP_Y falso veio da leitura do código (yaw anti-horário, VelocityY para a esquerda) e foi conferido pelo usuário no iRacing em 01/01/2027, seguindo o roteiro da entrega
- overlays armadilha obs-le-o-valor-na-importacao: a página do OBS recebe MAP_FLIP_Y quando o HTML é gerado; os obs/*.html versionados ficam com o valor antigo até o servidor subir, e não foram regravados aqui porque a regravação mexe nos 11 arquivos
- telemetria decisão preset-convertido-na-construcao: os desenhos prontos foram escritos com y para cima e o mapa gravado sai com y para baixo; o preset é guardado como map_y(1 - y), então aparece igual com qualquer MAP_FLIP_Y e o valor só decide o mapa gravado
- telemetria decisão mapas-antigos-regravados-pela-versao: mapa salvo não diz se tem degrau, então todo arquivo sem version 2 vira provisório e é regravado uma vez; perde-se um mapa bom por pista, que volta em uma volta
- telemetria decisão trecho-que-falta-em-linha-reta: o fim da gravação é esperado 1,5% da volta antes do começo, na direção das primeiras amostras; se a emenda cai em curva, toda a curvatura do trecho fica na junta do fim (quina de até 8 graus num círculo de 300 m)
- telemetria armadilha heranca-para-ao-ter-profile: a herança só é tentada enquanto a pasta do traçado não tem profile.json; recusa que dura até a sessão fechar deixa o antigo na pasta dele, e ele vai para o próximo traçado em que o piloto entrar
- telemetria rejeitado juntar-dois-profiles: juntar o profile antigo ao do traçado que já fechou sessão pediria refazer médias e recordes por ambiente; ficou fora
- overlays rejeitado inverter-na-gravacao: trocar o sinal na gravação não alcança os mapas já salvos

## Fora

- Girar o mapa para o norte ficar em cima: a gravação não sabe onde é o norte de forma conferida; só o espelhamento entra aqui
- Redesenhar os desenhos prontos das pistas (são estilizados; 13 de 18 saem no sentido real da pista)
- Juntar dois `profile.json` quando o traçado já fechou sessão própria antes de conseguir herdar

## Desenho

- A orientação é um valor de desenho (`MAP_FLIP_Y`), não uma conversão dos pontos: mapa já gravado no disco do piloto muda junto, sem regravar
- O desenho pronto é guardado como `map_y(1 - y)`, por isso não muda de lado quando o valor é trocado
- Mapa salvo antes desta SPEC não tem como dizer se tem degrau; todos são regravados uma vez, pela marca `version`

## Fechamento

2027-01-01 02:34 · branch spec/mapa-orientacao-emenda · base 188c5bbbf9

- Contrato: 6 de 6 com prova
- Suíte completa: 2516 testes em 140,8 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: overlays (+mapa-mesma-orientacao, decisão orientacao-e-valor-de-desenho, decisão orientacao-sem-inverter-conferida, armadilha obs-le-o-valor-na-importacao, rejeitado inverter-na-gravacao); telemetria (+mapa-em-coordenada-de-tela, +mapa-emenda-sem-degrau, ~mapa-da-pista, ~historico-antigo-herdado, decisão preset-convertido-na-construcao, decisão mapas-antigos-regravados-pela-versao, decisão trecho-que-falta-em-linha-reta, armadilha heranca-para-ao-ter-profile, rejeitado juntar-dois-profiles)
- Conferido à mão, orientacao-conferida-no-simulador: Conferência feita pelo usuário no iRacing em 01/01/2027, seguindo o roteiro da entrega, com MAP_FLIP_Y falso; perguntado se fez os roteiros, respondeu: "Fiz as duas, deu certo". Ele não detalhou tela a tela.
- Decidido sem o usuário: overlays/mapa-mesma-orientacao, telemetria/mapa-em-coordenada-de-tela, telemetria/mapa-emenda-sem-degrau, telemetria/mapa-da-pista, telemetria/historico-antigo-herdado
