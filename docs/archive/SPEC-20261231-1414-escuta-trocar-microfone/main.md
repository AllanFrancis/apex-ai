# SPEC-20261231-1414-escuta-trocar-microfone: Escuta trocar microfone

**Porte:** M | **Áreas:** voz | **Branch:** spec/correcoes-do-levantamento | **Base:** main
**Programa:** correcoes-do-levantamento
**Ordem:** 7

## Pedido

> Trocar de microfone, ou desligar e religar a voz, durante uma transcrição deixa a escuta morta: a nova thread lê o `None` que era da antiga e encerra, e `is_running` continua verdadeiro (`src/audio/voice_listener.py`). Desligar e religar a voz depois recupera. Reproduzido no levantamento.
>
> Relacionados, no mesmo arquivo:
> - "Qual o ápice da curva 3?" pelo Push-to-Talk vira "da curva 3", porque "ápice" conta como palavra de chamada.
> - A tecla "+" é aceita na captura do Push-to-Talk e não funciona (`src/input/ptt.py`).

## Contrato

- [x] nova voz/escuta-reinicia-inteira: Trocar de microfone, ou desligar e religar a voz, durante uma transcrição deixa a escuta funcionando no microfone atual; a fala que já estava sendo transcrita ainda é atendida, e as que esperavam na fila são descartadas (suposto).
- [x] nova voz/voz-desligada-fica-desligada: Transcrição que termina depois de a voz ser desligada não volta a mostrar a escuta como ativa.
- [x] muda voz/ptt-dispensa-chamada: No Push-to-Talk a frase inteira vira comando, exceto quando ela abre com a palavra de chamada (aceita "ei", "oi", "olá", "ok" ou "fala" antes) seguida de texto: aí vale só o que vem depois dela. "Ápice" ou "Apex" no meio da frase, ou no começo e seguido de "da curva" e afins, é o ponto da curva, não a chamada (suposto); apertar o botão já interrompe o engenheiro.
- [x] muda voz/palavra-de-chamada: Fora do Push-to-Talk, só vale o que vem depois da palavra de chamada, em qualquer ponto da frase; havendo mais de uma, conta a primeira dita, e as variações de som ("ápice", "alex") só contam se nenhuma palavra exata aparecer (suposto); dita sozinha, ela abre 8,5 s para falar o comando sem repeti-la.
- [x] nova voz/tecla-mais-no-atalho: A tecla "+" funciona como Push-to-Talk, sozinha ou num atalho combinado, e a gravação termina ao soltá-la mesmo que o Shift tenha sido solto antes.

## Memória

- voz armadilha escuta-antiga-ainda-viva: parar a escuta espera só 2 s; uma transcrição mais longa continua na thread antiga, em paralelo com a nova, por isso nada que as duas usam para parar ou receber áudio pode ser compartilhado.
- voz decisão mais-no-texto-do-atalho: o atalho continua salvo como texto separado por "+", e "key:+" é lido como a própria tecla; não foi preciso converter atalhos já gravados.
- voz rejeitado tirar-apice-dos-apelidos: "ápice" é como a transcrição costuma ouvir "Apex"; tirá-lo dos apelidos faria a chamada falhar fora do Push-to-Talk.

## Fora

- Testar com um microfone de verdade trocando no meio da corrida: a prova usa microfone falso.

## Fechamento

2026-12-31 14:17 · branch spec/correcoes-do-levantamento · base a3e563691a

- Contrato: 5 de 5 com prova
- Suíte completa: 684 testes em 54,2 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: voz (+escuta-reinicia-inteira, +voz-desligada-fica-desligada, ~ptt-dispensa-chamada, ~palavra-de-chamada, +tecla-mais-no-atalho, armadilha escuta-antiga-ainda-viva, decisão mais-no-texto-do-atalho, rejeitado tirar-apice-dos-apelidos)
