**Programa:** suporte-ao-lmu
**Ordem:** 7
**Depende de:** lmu-6-ia-voz-jogo

O que é: a Ajuda, o instalador, o README, os créditos e a regra do projeto sobre o simulador passam a tratar dos dois jogos; quem só usa o LMU consegue instalar e abrir o app.

Pedido do usuário (01/01/2027): "Há cerca de 80 menções a iRacing em 25 arquivos de src/, entre eles [...] preflight.py e as telas de ajuda e configurações." Sobre as perguntas do plano: "aceito as recomendações e decida por mim."

Áreas: distribuicao, interface, projeto. Porte provável: P ou M.

Contexto do programa: docs/programs/suporte-ao-lmu.md.

Hoje (visto no código em 01/01/2027):
- pyirsdk é obrigatória no preflight: ("irsdk","pyirsdk") em src/preflight.py:9; sem ela sai com 2 e o .bat não abre o app. requirements.txt:1 tem pyirsdk>=1.3.5,<2. O build usa --hidden-import irsdk (scripts/build_release.py:318-319).
- textos do instalador e do pacote: FileDescription "Engenheiro de Corrida para iRacing" (build_release.py:94); "(iRacing)" e "Modo Mock sem iRacing" (scripts/apex_ai_installer.iss:59, 69, 81-85); description do pyproject.toml:4.
- README.md: banner, resumo, seção "Conformidade com o iRacing Sporting Code / EAC", modos e .bat (linhas 2, 7, 57, 67-70, 81, 110, 121-122, 157-163).
- créditos: "Piloto iRacing", "limitação da SDK oficial do iRacing", cartão "Telemetria iRacing / pyirsdk" (frontend/src/views/CreditsView.tsx:48, 183, 298-299); README.md:196-204.
- Ajuda React: HelpView.tsx:319,400,493,521,570; config/shortcuts.ts:7; OverlaysObsView.tsx:7,120. Ajuda em Python: src/ui/help_content.py:83,158-159,245,328-330. Interface antiga: help_dialog.py (9 linhas), settings_dialog.py:292,408,449, analytics_dialog.py:459,473, dialogs.py:265.
- o assistente de primeiro uso não cita o iRacing; fala só "simulador" (frontend/src/components/FirstRunWizard.tsx:262).
- a regra projeto/so-sdk-oficial cita "Com o iRacing", PitCommand, ChatCommand e o chat livre; o CLAUDE.md repete isso em "O projeto" e "Cuidados".
- não há regra sobre licença de terceiros; na raiz só existe LICENSE (MIT).

Regras propostas:
- a Ajuda mostra os exemplos e atalhos do jogo ativo; o que só existe num jogo (chat, reparo rápido, iRating, SOF) aparece só na ajuda daquele jogo. A Ajuda do LMU ensina a ligar "Enable Plugins" e explica que o engenheiro aconselha o box e o piloto marca no menu.
- o assistente de primeiro uso ganha o passo de escolher o jogo ou deixar em automático (suposto).
- instalador, executável, pyproject e README descrevem o app como engenheiro para iRacing e Le Mans Ultimate; o README ganha a conformidade com o LMU (leitura pela memória compartilhada oficial, sem DLL no jogo).
- créditos: cartão do LMU com o SDK da Studio 397 e TinyPedal/pyLMUSharedMemory (MIT).
- o preflight não barra quem não tem o iRacing: a dependência do iRacing continua instalada, mas a falta dela só impede o jogo iRacing (suposto).
- projeto/so-sdk-oficial passa a ter redação por jogo: no iRacing, a SDK oficial e os comandos dela; no LMU, a leitura pela memória compartilhada nativa e nenhum comando. Em nenhum dos dois: ler a memória do processo, DLL no jogo ou automatizar a pilotagem. O CLAUDE.md acompanha.

Regras existentes que esta fase toca: projeto/so-sdk-oficial; distribuicao/modo-inicial, distribuicao/codigos-do-preflight; interface/assistente-de-primeiro-uso, interface/atalhos-na-ajuda, interface/ajuda-exemplos-atendidos, interface/ajuda-ensina-aceitos, interface/ajuda-antiga-mesma-fonte, interface/vocabulario-fora-do-react; a descrição da área em docs/features/telemetria.md.

Como se prova:
- testes da Ajuda (tests/test_ajuda_fiel_app.py) com os dois jogos: exemplo que o jogo não atende não aparece.
- testes de distribuição: preflight sem pyirsdk não impede abrir no LMU; textos do instalador.
- instalador local (scripts/build_release.py --local) abre com o simulado dos dois jogos.

Cuidados:
- o repositório é público: nada de cabeçalho da Studio 397 nem de chave no texto.
- a Ajuda tem três fontes (React, Python, interface antiga) que precisam dizer o mesmo.
- se a fase lmu-8 for feita, ela completa a redação de projeto/so-sdk-oficial com a leitura da API local.
