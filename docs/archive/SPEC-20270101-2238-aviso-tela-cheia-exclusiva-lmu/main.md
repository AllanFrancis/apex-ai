# SPEC-20270101-2238-aviso-tela-cheia-exclusiva-lmu: Aviso de tela cheia exclusiva no LMU

**Porte:** P | **Áreas:** overlays | **Branch:** spec/aviso-tela-cheia-exclusiva-lmu | **Base:** main

## Pedido

> faça o aviso de tela cheia e mantenha só o conselho por enquanto.

## Contrato

- [x] nova overlays/aviso-de-tela-cheia-exclusiva: No Le Mans Ultimate conectado, com algum overlay ligado e o jogo em foco em tela cheia exclusiva por 5 s (suposto), o app avisa que os overlays ficam atrás do jogo e manda trocar para Borderless nas opções de vídeo dele: faixa de aviso no topo da tela do app enquanto durar, abaixo das bandeiras, do box e do combustível, e, uma vez por abertura do app (suposto), a mesma orientação por voz e como aviso de sistema. Se a voz está ocupada, tenta de novo. O modo vem do Windows, sem abrir o processo nem ler arquivo do jogo, conferido a cada 2 s (suposto). No iRacing nada é conferido nem dito.

## Memória

- overlays decisão modo-de-tela-pelo-windows: o modo vem de `SHQueryUserNotificationState` (3 = tela cheia exclusiva; janela sem borda dá 2) e o dono, do processo da janela em foco comparado com a lista de processos; não se lê o `Config_DX11.ini` do jogo, porque o combinado é ler só `LMU_Data`. Perde-se o aviso com o jogo fora de foco
- overlays decisão tela-cheia-fala-uma-vez: voz e aviso de sistema saem uma vez por abertura do app, porque alt-tab sai e volta da tela cheia e repetiria a fala; quem voltar ao modo exclusivo depois só vê a faixa
- overlays armadilha notice-com-jogo-conectado: `RaceState.notice` também vale conectado, só para a tela cheia, e a faixa junta a ele o texto fixo de Borderless; outro aviso conectado precisa levar o próprio complemento

## Fora

- desenhar por cima da tela cheia exclusiva: exigiria injetar código no jogo.
- alterar o box no LMU: o usuário manteve só o conselho por enquanto.
- o modo de tela do jogo real reconhecido pelo Windows: conferência com o jogo aberto, pendente do usuário.

## Fechamento

2027-01-01 22:44 · branch spec/aviso-tela-cheia-exclusiva-lmu · base f6ea22f76b

- Contrato: 1 de 1 com prova
- Suíte completa: 3059 testes em 181,3 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: overlays (+aviso-de-tela-cheia-exclusiva, decisão modo-de-tela-pelo-windows, decisão tela-cheia-fala-uma-vez, armadilha notice-com-jogo-conectado)
