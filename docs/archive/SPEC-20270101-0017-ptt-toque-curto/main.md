# SPEC-20270101-0017-ptt-toque-curto: Ptt toque curto

**Porte:** P | **Áreas:** voz | **Branch:** spec/ptt-toque-curto | **Base:** main
**Programa:** pendencias-do-code-review
**Ordem:** 3

## Pedido

> O que é: decidir o que os 0,2 s mínimos do Push-to-Talk medem. O pré-buffer de até 0,56 s entra na gravação no primeiro bloco e conta no tamanho mínimo, então um toque acidental de 50 ms gera cerca de 0,64 s de áudio ambiente que vai para a transcrição; com ruído de motor, a alucinação ("obrigado") vira comando para a IA.
>
> Achado no code review de 31/12/2026 em `src/audio/voice_listener.py` (linhas ~246 e ~403). A regra `voz/tamanho-da-gravacao` não diz se os 0,2 s contam o pré-buffer; por isso é decisão do usuário. Proposta: medir os 0,2 s só sobre o que foi captado depois do aperto.
>
> Áreas: voz. Porte provável: P.

## Contrato

- [x] muda voz/tamanho-da-gravacao: A gravação para em 12 s, ou em 4,5 s quando fala por cima do engenheiro; o Push-to-Talk inclui até 0,56 s anteriores ao aperto e descarta, sem transcrever e sem fala, o aperto com menos de 0,2 s de áudio captado depois dele: os 0,56 s anteriores entram na gravação aceita e não contam nesse mínimo

## Memória

- voz decisão minimo-do-ptt-em-bytes-depois-do-aperto: o mínimo é contado em bytes captados com o botão apertado (_ptt_pre_bytes separa o pré-buffer), sem relógio; como o laço lê blocos de 0,08 s, na prática aceita a partir de 0,24 s apertado, e um aperto real mais curto é descartado em silêncio. Confirmado pelo usuário em 01/01/2027.
- voz armadilha pre-buffer-nao-conta-no-minimo: quem mexer em end_ptt ou no pré-buffer precisa manter _ptt_pre_bytes em dia, senão toque acidental volta a ir para a transcrição (eram 0,64 s de som ambiente).
- voz rejeitado minimo-contando-o-pre-buffer: medir os 0,2 s sobre a gravação inteira, como era; com o pré-buffer cheio qualquer toque passava do mínimo.

## Fora

- o encerramento sozinho do Push-to-Talk aos 12 s com o botão apertado: é da SPEC ptt-hid-desconexao, que muda a mesma regra; a segunda das duas a fechar junta os dois textos
- mudar o tamanho do pré-buffer (0,56 s) ou o mínimo (0,2 s)
- filtro de alucinação da transcrição com ruído de motor (armadilha alucinacao-no-silencio)

## Fechamento

2027-01-01 00:58 · branch spec/ptt-toque-curto · base 43e16134a5

- Contrato: 1 de 1 com prova
- Regras que já valiam e ganharam teste: voz/ptt-dispensa-chamada, voz/retorno-quando-nao-entende
- Suíte completa: 2459 testes em 169,5 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: voz (~tamanho-da-gravacao, decisão minimo-do-ptt-em-bytes-depois-do-aperto, armadilha pre-buffer-nao-conta-no-minimo, rejeitado minimo-contando-o-pre-buffer)
- Contrato emendado, voz/tamanho-da-gravacao: usuário confirmou em 01/01/2027, diante das opções do relatório (recomendada: os 0,2 s contam só o áudio captado depois do aperto): "aceito as recomendações para a perguntas" (era: "muda voz/tamanho-da-gravacao: A gravação para em 12 s, ou em 4,5 s quando fala por cima do engenheiro; o Push-to-Talk i…")
