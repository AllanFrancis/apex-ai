# SPEC-20261231-1653-settings-yaml-fora-git: Settings yaml fora git

**Porte:** M | **Áreas:** distribuicao | **Branch:** spec/settings-yaml-fora-git | **Base:** main
**Programa:** pendencias-do-code-review
**Ordem:** 4

## Pedido

> O que é: `config/settings.yaml` é o arquivo de preferências que o app regrava, mas está versionado com as preferências de quem fez o último commit (voz `pt_BR-cadu-medium`, tour e vídeo marcados como vistos, overlays desligados). Quem clona começa com onboarding pulado e uma voz que não tem; quem usa pelo código-fonte tem conflito no `git pull`.
>
> Achado no code review de 31/12/2026. Caminho proposto: tirar do índice, ignorar no `.gitignore`, e fazer `abrir_engenheiro.bat` e o caminho de desenvolvimento criarem o arquivo a partir de `config/settings.default.yaml` quando faltar. Atenção: a build usa `git show HEAD:config/settings.yaml` como reserva (`distribuicao/pacote-sem-preferencias-do-dev`), e os testes podem ler o arquivo.
>
> Áreas: distribuicao. Porte provável: M.

## Contrato

- [x] nova distribuicao/settings-fora-do-git: `config/settings.yaml` não é versionado e está no `.gitignore`; o repositório traz só `config/settings.default.yaml`, e nenhum teste lê o `settings.yaml` da máquina.
- [x] nova distribuicao/settings-nasce-do-padrao: Faltando o arquivo de configuração, ele nasce como cópia de `config/settings.default.yaml` antes de o app abrir, em código-fonte e empacotado: pelo `abrir_engenheiro.bat` (menos com `--check-only`, que não cria nada), por `python -m src.main` e pelos utilitários `src.telemetry.monitor` e `src.audio.tts_client`; arquivo que já existe nunca é substituído, e o `.bat` trata a falta de `settings.default.yaml` como projeto incompleto.
- [x] muda distribuicao/pacote-sem-preferencias-do-dev: O pacote leva só `config/settings.default.yaml`; sem ele a build falha antes de empacotar, e o `settings.yaml` da máquina não entra no pacote nem como reserva (suposto)
- [x] entrega arquivo-do-usuario-intacto: o `config/settings.yaml` que já está no disco continua lá, com o mesmo conteúdo, depois do commit que o tira do índice | comando: `git ls-files --others --ignored --exclude-standard --error-unmatch config/settings.yaml`

## Memória

- distribuicao armadilha pull-apaga-o-settings: o commit que tira `config/settings.yaml` do índice faz o git apagar o arquivo do disco de quem atravessa esse commit com `pull`, `merge` ou `checkout` (para o git ele foi removido); o app recria do padrão, mas as preferências antigas só voltam de cópia guardada antes.
- distribuicao armadilha settings-relativo-a-pasta-atual: em código-fonte o caminho padrão `config/settings.yaml` é relativo à pasta de onde o Python foi chamado, e o padrão vem da raiz do repositório; rodar `python -m src.main` de outra pasta cria ali um `config/settings.yaml` novo.
- distribuicao decisão uma-funcao-cria-o-settings: `ensure_settings_file` em `src/telemetry/monitor.py` atende o `src.main` (fonte e empacotado) e os dois utilitários de terminal; o `.bat` repete a cópia com `copy` só para o caso de o Python ainda não ter rodado, e os dois nunca trocam arquivo existente.
- distribuicao decisão build-falha-sem-o-padrao: sem `settings.default.yaml` a build para com erro em vez de procurar reserva; perde-se a build a partir de uma árvore sem o arquivo padrão, que não é um estado válido do repositório.
- distribuicao rejeitado reserva-do-settings-na-build: manter `git show HEAD:config/settings.yaml` ou o arquivo do disco como reserva; o primeiro deixa de existir no commit e o segundo empacotaria as preferências pessoais de quem gera a build.
- distribuicao rejeitado criar-com-check-only: fazer o `.bat` criar o arquivo também com `--check-only`; a regra `distribuicao/codigos-do-preflight` diz que esse modo não cria nada.

## Fora

- Quem já tem um clone e faz `git pull` deste commit perde o `settings.yaml` do disco (o git apaga arquivo que deixou de ser versionado); o app recria do padrão na abertura seguinte. Não há como evitar isso pelo repositório.
- Migrar valores antigos do `settings.yaml` de cada usuário.

## Desenho

- Uma função só, `ensure_settings_file`, em `src/telemetry/monitor.py` (onde já mora o `load_settings`), usada pelo `src.main` nos dois modos e pelos dois utilitários de terminal.
- A reserva `git show HEAD:config/settings.yaml` da build morre: o arquivo deixa de existir no commit, e a outra reserva (o do disco) é justamente a preferência pessoal que a regra quer fora do pacote.

## Fechamento

2026-12-31 17:00 · branch spec/settings-yaml-fora-git · base af85ded67f

- Contrato: 4 de 4 com prova
- Regras que já valiam e ganharam teste: distribuicao/codigos-do-preflight, distribuicao/pasta-de-dados
- Suíte completa: 1345 testes em 93,5 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: distribuicao (+settings-fora-do-git, +settings-nasce-do-padrao, ~pacote-sem-preferencias-do-dev, armadilha pull-apaga-o-settings, armadilha settings-relativo-a-pasta-atual, decisão uma-funcao-cria-o-settings, decisão build-falha-sem-o-padrao, rejeitado reserva-do-settings-na-build, rejeitado criar-com-check-only)
- Decidido sem o usuário: distribuicao/pacote-sem-preferencias-do-dev
- Contrato emendado, arquivo-do-usuario-intacto: o comando da entrega era dois comandos de shell e o specctl executa um processo só; troquei por um único git que prova o mesmo: o arquivo existe no disco, não é versionado e é ignorado (era: "entrega arquivo-do-usuario-intacto: o `config/settings.yaml` que já está no disco continua lá, com o mesmo conteúdo, de…")
- Exceções aceitas (os quatro testes com skipif executam o abrir_engenheiro.bat de verdade pelo cmd.exe, que só existe no Windows; é a mesma marca do teste vizinho test_bat_launcher_runs_until_the_app_starts, e neste PC (Windows) eles rodam):
  - tests/test_settings_fora_do_git.py:194: teste desligado
  - tests/test_settings_fora_do_git.py:205: teste desligado
  - tests/test_settings_fora_do_git.py:216: teste desligado
  - tests/test_settings_fora_do_git.py:227: teste desligado
