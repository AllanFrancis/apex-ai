**Programa:** pendencias-do-code-review
**Ordem:** 4

O que é: `config/settings.yaml` é o arquivo de preferências que o app regrava, mas está versionado com as preferências de quem fez o último commit (voz `pt_BR-cadu-medium`, tour e vídeo marcados como vistos, overlays desligados). Quem clona começa com onboarding pulado e uma voz que não tem; quem usa pelo código-fonte tem conflito no `git pull`.

Achado no code review de 31/12/2026. Caminho proposto: tirar do índice, ignorar no `.gitignore`, e fazer `abrir_engenheiro.bat` e o caminho de desenvolvimento criarem o arquivo a partir de `config/settings.default.yaml` quando faltar. Atenção: a build usa `git show HEAD:config/settings.yaml` como reserva (`distribuicao/pacote-sem-preferencias-do-dev`), e os testes podem ler o arquivo.

Áreas: distribuicao. Porte provável: M.
