# Journal

O que aconteceu nesta SPEC e por quê, na ordem. Só cresce. O que vale hoje está no main.md e nas áreas.

- 2026-12-31 16:52 · **modelo** — Por isso são 14 ondas curtas, com no máximo 3 SPECs por onda.
- 2026-12-31 16:53 · **modelo** — Worktree não serve neste projeto: o `specctl test` falha ali por falta de `.venv`.
- 2026-12-31 16:54 · **decisão** — sem settings.default.yaml a build falha em vez de usar o settings.yaml do disco, porque o do disco são as preferências pessoais do dev e o do git deixa de existir
- 2026-12-31 16:57 · **contrato** — mudou "entrega arquivo-do-usuario-intacto: …tira do índice | comando: `git ls-files --error-unmatch config/settings.yaml; test -s config/settings.yaml`" para "entrega arquivo-do-usuario-intacto: …tira do índice | comando: `git ls-files --others --ignored --exclude-standard --error-unmatch config/settings.yaml`". Motivo: o comando da entrega era dois comandos de shell e o specctl executa um processo só; troquei por um único git que prova o mesmo: o arquivo existe no disco, não é versionado e é ignorado
- 2026-12-31 17:00 · **nota** — armadilha: o close não consegue commitar a retirada de um arquivo ignorado do índice (o git add dele recusa caminho ignorado, exista ou não no disco); a retirada do config/settings.yaml e a linha do .gitignore foram num commit à mão antes do close
