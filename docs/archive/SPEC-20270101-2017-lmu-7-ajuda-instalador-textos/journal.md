# Journal

O que aconteceu nesta SPEC e por quê, na ordem. Só cresce. O que vale hoje está no main.md e nas áreas.

- 2027-01-01 20:21 · **decisão** — sem a pyirsdk o preflight sai com 0 e avisa como instalar, em vez de um código novo que o .bat trataria; a demanda pede só que não barre
- 2027-01-01 20:22 · **modelo** — Os testes vizinhos passam, com uma exceção: `test_fatal_failure_exits_with_code_one` falhou de novo na rodada paralela. Ele já tinha falhado assim na SPEC 6, mas passou sozinho e na suíte completa do `close`. Essa falha instável vai para o relatório final.
- 2027-01-01 20:25 · **aviso automático** — Revisão da lmu-7 concluída: nada bloqueia, 1 achado importa e 6 são menores. Só o subtítulo foi trocado. Entrada: na interface antiga, clicar em "Ouvir exemplo" e o jogo trocar em menos de 2,2 s. Entrada: abrir e fechar a Ajuda antiga várias vezes, depois trocar de jogo. Entrada: pedir o áudio de um cartão do outro jogo logo após a troca.
- 2027-01-01 20:25 · **modelo** — A revisão trouxe 7 achados, nenhum bloqueante. Vou corrigir todos, incluindo o da `pyirsdk`: o `.bat` volta a instalá-la sozinho, e assim o iRacing não perde nada.
- 2027-01-01 20:26 · **contrato** — mudou "muda distribuicao/codigos-do-preflight: …o iRacing fica indisponível e sai com 0, e o app abre no Le Mans Ultimate e no modo simulado (suposto)" para "muda distribuicao/codigos-do-preflight: …o iRacing fica indisponível e sai com 0; o `.bat` tenta instalá-la e, se não conseguir, o app abre assim mesmo no Le Mans Ultimate e no modo simulado (suposto)". Motivo: a revisão mostrou que sem isto quem usa o iRacing perderia a reinstalação automática da pyirsdk
- 2027-01-01 20:31 · **modelo** — Deixo a lista como era e guardo as descrições sem o recurso numa tabela ao lado, em vez de mexer no teste antigo.
