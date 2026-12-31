# SPEC-20261231-1427-telas-overlays: Telas overlays

**Porte:** M | **Áreas:** overlays, interface | **Branch:** spec/correcoes-do-levantamento | **Base:** main
**Programa:** correcoes-do-levantamento
**Ordem:** 10

## Pedido

> Defeitos de exibição. Os três primeiros foram confirmados no código; os outros, só pelo levantamento.
>
> - "Tráfego" na saída do box nunca aparece: as telas React e o overlay do mapa leem `in_traffic`, e o Python envia `traffic_status`.
> - O overlay "Delta Frente & Trás" (`gap_rivals`) não abre se for o único ligado: falta em `OVERLAY_IDS` (`src/ui/desktop_v2.py`).
> - O cartão de clima do OBS mostra sempre "CHUVA 0%", porque `precipitation_pct` não é enviado.
> - O reset de posições se repete quando o processo dos overlays reinicia e apaga o que o piloto arrumou.
> - O Mini Combustível mostra "CRÍTICO" em corrida por tempo mesmo com combustível para terminar, e o relógio do Standings fica em "--:--": o tempo restante não chega como número ao overlay.
> - O Standings do OBS esconde o piloto do 13º lugar para trás em grid de uma classe.
> - "Salvar e Aplicar" nas Configurações desfaz volume, voz ou microfone trocados fora daquela tela.
> - Fechar a janela principal com a All-in-One aberta deixa o app rodando sem painel.

## Contrato

- [x] nova overlays/trafego-na-saida-do-box: As telas Pit Wall, Grid & Mapa e Foco e o cartão de mapa do Apex AI mostram tráfego quando a projeção de saída do box diz "TRÁFEGO", e ar limpo quando não diz.
- [x] muda overlays/host-sob-demanda: Na interface v2, o processo dos overlays só existe com algum dos 11 overlays ligado e o jogo conectado, ou com os overlays destravados. Desligar todos o encerra na hora; perder a conexão, depois de 15 s. Se ele cair enquanto é necessário, é relançado em cerca de 1 s.
- [x] muda overlays/reset-de-posicoes: O reset devolve os 11 overlays à posição e ao tamanho padrão no monitor principal, com escala 1,0 e opacidade 0,95. Não muda quais estão ligados nem a trava. Cada pedido vale uma vez: reiniciar o processo dos overlays não o repete, e pedido feito com ele fechado é cumprido quando ele abrir.
- [x] nova overlays/obs-chuva-real: O cartão de clima do OBS mostra a precipitação informada pelo simulador.
- [x] nova overlays/margem-de-combustivel: Em corrida, a margem de combustível dos overlays, do OBS e das telas é a do cálculo de combustível até o fim, que vale também para corrida por tempo; fora de corrida, é a autonomia menos as voltas da sessão, e sem limite de voltas aparece "--" (suposto).
- [x] nova overlays/tempo-restante-no-overlay: O overlay nativo recebe o tempo restante da sessão e os dados da corrida que o cálculo de combustível usa; o relógio do Standings mostra esse tempo.
- [x] muda overlays/standings-multiclasse: Com mais de uma classe, o Standings agrupa por classe e garante, nesta ordem e até o limite de linhas, o piloto, o líder de cada classe e o top 3 das outras. No overlay nativo, o resto é preenchido ao redor do piloto. Com uma classe só, o nativo e o do OBS mostram o top 3 e a janela em volta do piloto.
- [x] nova interface/salvar-so-o-que-mudou: "Salvar e Aplicar" envia só o que foi mudado naquela tela, então volume, voz ou microfone trocados fora dela continuam como estão; o que não foi editado ali acompanha o valor atual do app a cada 5 s.
- [x] nova interface/fechar-principal-fecha-tudo: Fechar a janela principal, quando ela não vai para a bandeja, fecha também a All-in-One e encerra o app.
- [x] entrega telas: Configurações, Pit Wall e Grid & Mapa abertas no navegador com telemetria simulada | manual: abrir as três telas, trocar volume fora das Configurações e salvar

## Memória

- overlays decisão reset-com-confirmacao: o app só para de anunciar um reset quando o processo dos overlays confirma as posições novas (`_overlays_reset_done`); se a confirmação se perder, o reset se repete na próxima abertura.
- overlays armadilha margem-em-um-lugar-so: a margem mostrada sai de `display_fuel_margin_laps`, em `state.py`, e o OBS recebe o número pronto; o overlay nativo a recalcula e por isso precisa de todos os campos da corrida que o cálculo usa no payload.
- interface decisão rascunho-contra-o-valor-do-app: a tela de Configurações compara o que mostra com o último valor recebido do app; campo não editado segue o app, e campo editado vence no salvar mesmo que tenha mudado fora.
- interface armadilha campo-novo-na-tela: campo novo editável nas Configurações precisa entrar em `buildSettingsPayload`, senão a edição não é enviada.

## Fora

- Conferir dentro do iRacing e do OBS: a prova usa telemetria simulada.
- Rascunhos de provedores e chaves de IA continuam sendo enviados inteiros ao salvar.

## Fechamento

2026-12-31 14:34 · branch spec/correcoes-do-levantamento · base 9984635e0e

- Contrato: 10 de 10 com prova
- Suíte completa: 738 testes em 56,1 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: overlays (+trafego-na-saida-do-box, ~host-sob-demanda, ~reset-de-posicoes, +obs-chuva-real, +margem-de-combustivel, +tempo-restante-no-overlay, ~standings-multiclasse, decisão reset-com-confirmacao, armadilha margem-em-um-lugar-so); interface (+salvar-so-o-que-mudou, +fechar-principal-fecha-tudo, decisão rascunho-contra-o-valor-do-app, armadilha campo-novo-na-tela)
- Conferido à mão, telas: 1280 e 375 px no Edge sem janela, telemetria simulada: Pit Wall, Grid & Mapa e Configuracoes abrem sem erro no console e sem rolagem lateral; volume mudado fora de 100 para 40, salvar sem editar enviou so tema e fonte e o volume ficou 40; mudado para 55, a tela acompanhou em 5 s; desmarcar o filtro de radio enviou so esse campo
