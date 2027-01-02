# SPEC-20270101-2017-lmu-7-ajuda-instalador-textos: Lmu 7 ajuda instalador textos

**Porte:** M | **Áreas:** distribuicao, interface, projeto | **Branch:** spec/lmu-7-ajuda-instalador-textos | **Base:** main
**Programa:** suporte-ao-lmu
**Ordem:** 7
**Depende de:** lmu-6-ia-voz-jogo

## Pedido

> O que é: a Ajuda, o instalador, o README, os créditos e a regra do projeto sobre o simulador passam a tratar dos dois jogos; quem só usa o LMU consegue instalar e abrir o app.
>
> Pedido do usuário (01/01/2027): "Há cerca de 80 menções a iRacing em 25 arquivos de src/, entre eles [...] preflight.py e as telas de ajuda e configurações." Sobre as perguntas do plano: "aceito as recomendações e decida por mim."
>
> Áreas: distribuicao, interface, projeto. Porte provável: P ou M.
>
> Contexto do programa: docs/programs/suporte-ao-lmu.md.
>
> Hoje (visto no código em 01/01/2027):
> - pyirsdk é obrigatória no preflight: ("irsdk","pyirsdk") em src/preflight.py:9; sem ela sai com 2 e o .bat não abre o app. requirements.txt:1 tem pyirsdk>=1.3.5,<2. O build usa --hidden-import irsdk (scripts/build_release.py:318-319).
> - textos do instalador e do pacote: FileDescription "Engenheiro de Corrida para iRacing" (build_release.py:94); "(iRacing)" e "Modo Mock sem iRacing" (scripts/apex_ai_installer.iss:59, 69, 81-85); description do pyproject.toml:4.
> - README.md: banner, resumo, seção "Conformidade com o iRacing Sporting Code / EAC", modos e .bat (linhas 2, 7, 57, 67-70, 81, 110, 121-122, 157-163).
> - créditos: "Piloto iRacing", "limitação da SDK oficial do iRacing", cartão "Telemetria iRacing / pyirsdk" (frontend/src/views/CreditsView.tsx:48, 183, 298-299); README.md:196-204.
> - Ajuda React: HelpView.tsx:319,400,493,521,570; config/shortcuts.ts:7; OverlaysObsView.tsx:7,120. Ajuda em Python: src/ui/help_content.py:83,158-159,245,328-330. Interface antiga: help_dialog.py (9 linhas), settings_dialog.py:292,408,449, analytics_dialog.py:459,473, dialogs.py:265.
> - o assistente de primeiro uso não cita o iRacing; fala só "simulador" (frontend/src/components/FirstRunWizard.tsx:262).
> - a regra projeto/so-sdk-oficial cita "Com o iRacing", PitCommand, ChatCommand e o chat livre; o CLAUDE.md repete isso em "O projeto" e "Cuidados".
> - não há regra sobre licença de terceiros; na raiz só existe LICENSE (MIT).
>
> Regras propostas:
> - a Ajuda mostra os exemplos e atalhos do jogo ativo; o que só existe num jogo (chat, reparo rápido, iRating, SOF) aparece só na ajuda daquele jogo. A Ajuda do LMU ensina a ligar "Enable Plugins" e explica que o engenheiro aconselha o box e o piloto marca no menu.
> - o assistente de primeiro uso ganha o passo de escolher o jogo ou deixar em automático (suposto).
> - instalador, executável, pyproject e README descrevem o app como engenheiro para iRacing e Le Mans Ultimate; o README ganha a conformidade com o LMU (leitura pela memória compartilhada oficial, sem DLL no jogo).
> - créditos: cartão do LMU com o SDK da Studio 397 e TinyPedal/pyLMUSharedMemory (MIT).
> - o preflight não barra quem não tem o iRacing: a dependência do iRacing continua instalada, mas a falta dela só impede o jogo iRacing (suposto).
> - projeto/so-sdk-oficial passa a ter redação por jogo: no iRacing, a SDK oficial e os comandos dela; no LMU, a leitura pela memória compartilhada nativa e nenhum comando. Em nenhum dos dois: ler a memória do processo, DLL no jogo ou automatizar a pilotagem. O CLAUDE.md acompanha.
>
> Regras existentes que esta fase toca: projeto/so-sdk-oficial; distribuicao/modo-inicial, distribuicao/codigos-do-preflight; interface/assistente-de-primeiro-uso, interface/atalhos-na-ajuda, interface/ajuda-exemplos-atendidos, interface/ajuda-ensina-aceitos, interface/ajuda-antiga-mesma-fonte, interface/vocabulario-fora-do-react; a descrição da área em docs/features/telemetria.md.
>
> Como se prova:
> - testes da Ajuda (tests/test_ajuda_fiel_app.py) com os dois jogos: exemplo que o jogo não atende não aparece.
> - testes de distribuição: preflight sem pyirsdk não impede abrir no LMU; textos do instalador.
> - instalador local (scripts/build_release.py --local) abre com o simulado dos dois jogos.
>
> Cuidados:
> - o repositório é público: nada de cabeçalho da Studio 397 nem de chave no texto.
> - a Ajuda tem três fontes (React, Python, interface antiga) que precisam dizer o mesmo.
> - se a fase lmu-8 for feita, ela completa a redação de projeto/so-sdk-oficial com a leitura da API local.

## Contrato

- [x] nova interface/ajuda-por-jogo: A Ajuda, na tela React e na antiga, mostra os exemplos, as demonstrações, os atalhos e os textos do jogo ativo, e acompanha a troca de jogo sem reabrir a tela. No iRacing é a de sempre. No Le Mans Ultimate não aparecem comando de box, chat, reparo rápido, iRating nem SOF; no lugar entram as perguntas de conselho de box, energia virtual e punição, com a explicação de que o engenheiro aconselha e o piloto marca no menu do jogo, e o passo de ligar "Enable Plugins".
- [x] muda interface/ajuda-exemplos-atendidos: Todo comando que a Ajuda ensina, na tela React e no diálogo antigo, está em `src/ui/help_content.py`, por jogo, com a rota prometida (ação local, pergunta respondida sem IA, ou só com IA), as ações e os pedaços da resposta; um teste manda cada um pelo roteador local contra a telemetria simulada do jogo dele, sem IA e sem rede, e confere rota, ações, efeito e resposta, e nenhuma das duas Ajudas escreve frase de comando fora dessa fonte.
- [x] muda interface/atalhos-na-ajuda: A Ajuda tem a seção "Atalhos" com a lista de `frontend/src/config/shortcuts.ts`: F1, Esc, Tab, Enter/Espaço e setas das abas valem só com a janela do Apex AI em foco, e o Push-to-Talk vale também com o jogo ativo em foco, dito pelo nome; nenhum texto chama o F1 de atalho global nem diz que ele funciona "a qualquer momento".
- [x] muda interface/assistente-de-primeiro-uso: Com `ui.first_run_wizard_seen` falso (padrão de fábrica em `config/settings.default.yaml`), a janela principal abre o assistente de primeiro uso, de seis passos: escolher o jogo (automático, iRacing ou Le Mans Ultimate; automático é o padrão), escolher o microfone vendo o medidor de nível, gravar o Push-to-Talk, ouvir a voz do engenheiro, colar a chave de IA (opcional, com o aviso de que sem ela box, combustível, alertas, overlays, telemetria e voz local continuam funcionando) e fazer um pedido de teste. "Pular", Esc e "Concluir" gravam a flag como verdadeira; o botão "Configuração inicial" da Ajuda reabre o assistente a qualquer hora. O passo da voz só toca a voz ativa e não baixa modelo; a chave vai pelo `PATCH /api/settings` (só no `.env`), em campo de senha, e aparece mascarada depois de salva. Arquivo de configuração sem a flag conta como visto se o vídeo ou o tour da v2 já foram vistos (suposto)
- [x] muda distribuicao/codigos-do-preflight: `src.preflight` sai com 1 para Python abaixo de 3.11 e 2 para dependência ausente; o `.bat` usa essa diferença para mandar refazer a `.venv` ou instalar os pacotes, e com `--check-only` ele não cria nem instala nada. Só a falta da `pyirsdk` não barra: o preflight avisa que o iRacing fica indisponível e sai com 0; o `.bat` tenta instalá-la e, se não conseguir, o app abre assim mesmo no Le Mans Ultimate e no modo simulado (suposto)
- [x] nova distribuicao/textos-dos-dois-jogos: Instalador, descrição do executável, `pyproject.toml` e README apresentam o app como engenheiro de corrida para iRacing e Le Mans Ultimate; o README diz o que o app lê e envia em cada jogo, e no LMU só lê a memória compartilhada oficial, sem DLL e sem comando.
- [x] nova distribuicao/creditos-de-terceiros: A tela Créditos e o README citam o SDK de cada jogo (pyirsdk; memória compartilhada da Studio 397) e o TinyPedal/pyLMUSharedMemory, com a licença MIT.

## Memória

- interface decisão ajuda-do-lmu-deriva-da-do-iracing: os grupos e demonstrações do LMU saem dos do iRacing por `replace`, trocando só box, perguntas, desfazer e chat; comando novo que os dois aceitam aparece nos dois sozinho, e o que só um aceita precisa ser tirado em `_lmu_group`
- interface decisão notas-do-jogo-em-um-lugar: o aviso do "Enable Plugins" e o de que o engenheiro só aconselha saem de `game_notes`, e as duas Ajudas os desenham; só o assistente repete o do "Enable Plugins", porque abre antes de a Ajuda ser lida
- interface armadilha demonstracao-com-mesmo-id: `intro` e as que valem nos dois jogos têm o mesmo id e mudam só no campo `game`; procure por `find_demo`, com o jogo ativo, e não na lista do iRacing
- distribuicao decisão preflight-com-pergunta-separada: o código do preflight continua 0, 1 ou 2, e `--iracing` é a pergunta à parte que o `.bat` faz; um código novo mudaria o sentido para quem já o lê
- distribuicao rejeitado tirar-a-pyirsdk-do-requirements: torná-la opcional na instalação deixaria o iRacing sem telemetria numa instalação nova; ela continua instalada para todos
- projeto decisão fluxo-jogo-na-ajuda: `active_game` → `help_content` (grupos, demonstrações e notas do jogo) → `/api/help/demos` e Ajuda antiga; a tela React pede de novo quando o nome do jogo muda no `state`

## Fora

- Conferência com o jogo aberto, pendente do usuário: o caminho de menu do "Enable Plugins" na versão atual do jogo.
- API HTTP local do LMU (lmu-8).

## Fechamento

2027-01-01 20:34 · branch spec/lmu-7-ajuda-instalador-textos · base 0952dfef1a

- Contrato: 7 de 7 com prova
- Regras que já valiam e ganharam teste: interface/ajuda-antiga-mesma-fonte, interface/ajuda-demonstracao-fala-real, interface/so-mostra-o-que-o-jogo-tem
- Suíte completa: 3047 testes em 174,2 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: interface (+ajuda-por-jogo, ~ajuda-exemplos-atendidos, ~atalhos-na-ajuda, ~assistente-de-primeiro-uso, decisão ajuda-do-lmu-deriva-da-do-iracing, decisão notas-do-jogo-em-um-lugar, armadilha demonstracao-com-mesmo-id); distribuicao (~codigos-do-preflight, +textos-dos-dois-jogos, +creditos-de-terceiros, decisão preflight-com-pergunta-separada, rejeitado tirar-a-pyirsdk-do-requirements); projeto (decisão fluxo-jogo-na-ajuda)
- Revisão: 7 achados
  - [importa] frontend/src/views/OverlaysObsView.tsx:8: com o Le Mans Ultimate ativo, a tela Overlays e OBS descreve a Classificação com "±iRating" (e, nas linhas 13 e 14, a Barra do Box com "tempo de reparo" e a Barra de Delta com "ótima volta"), que o LMU não tem; a demanda cita esta lista (OverlaysObsView.tsx:7) e a regra interface/so-mostra-o-que-o-jogo-tem pede esconder; só o subtítulo da tela foi trocado → corrigido, as descrições dos três overlays trocam quando o jogo não tem o recurso
  - [menor] src/ui/desktop/help_dialog.py:546: interface antiga, clicar em "Ouvir exemplo" e o jogo trocar em menos de 2,2 s: sync_game apaga o botão e o QTimer.singleShot chama setText nele; RuntimeError "Internal C++ object already deleted" chega ao excepthook e vira aviso de erro inesperado (reproduzido) → corrigido, o temporizador do botão é filho dele e morre junto na troca de jogo
  - [menor] src/ui/desktop/help_dialog.py:223: cada Ajuda antiga fechada continua viva (filha da janela, sem ser apagada) e o _game_timer de 1 s dela não para; com 5 aberturas sobram 5 timers e, na troca de jogo, as 5 fechadas redesenham as páginas na thread da interface (0,88 s medidos, sobe a cada abertura) → corrigido, fechar a Ajuda antiga para o temporizador que olha o jogo
  - [menor] src/ui/web_bridge.py:1480: pedir o áudio de um cartão do outro jogo logo após a troca acrescenta o texto dele em _help_demo_texts; o tamanho deixa de bater com o da lista e a próxima listagem sorteia as frases de novo: outra tela já aberta mostra uma frase e o áudio toca outra (reproduzido: mudaram intro, offline_fuel_low e offline_energy_low), contra interface/ajuda-demonstracao-fala-real → corrigido, a lista guardada vale enquanto tem todas as frases do jogo, e um texto a mais não sorteia de novo
  - [menor] src/preflight.py:57: quem usa o iRacing e tem a .venv só sem a pyirsdk perde a instalação automática que o .bat fazia com o código 2; agora o app abre e fica esperando o iRacing para sempre, com o motivo só no console. O contrato declara a saída 0, mas o .bat ou a tela poderiam tratar o aviso → corrigido, o `.bat` volta a instalar a pyirsdk quando só ela falta, e abre o app mesmo se não conseguir
  - [menor] src/ui/desktop/settings_dialog.py:294: no LMU a interface antiga ainda titula a seção "OVERLAYS TRANSPARENTES — MONITOR 1 (IRACING EM BORDERLESS WINDOWED)"; a demanda cita esta linha (292) e as outras duas do arquivo foram trocadas → corrigido, o título da seção diz "JOGO EM BORDERLESS WINDOWED"
  - [menor] frontend/src/config/firstRun.ts:98: quem escolhe Le Mans Ultimate no primeiro passo do assistente lê, no passo da chave, que "comandos de box" continuam funcionando sem IA; no LMU não há comando de box → corrigido, o texto diz "box" em vez de "comandos de box"; a afirmação sem fonte sobre o spotter do LMU também saiu
- Decidido sem o usuário: interface/assistente-de-primeiro-uso, distribuicao/codigos-do-preflight
- Contrato emendado, distribuicao/codigos-do-preflight: a revisão mostrou que sem isto quem usa o iRacing perderia a reinstalação automática da pyirsdk (era: "muda distribuicao/codigos-do-preflight: `src.preflight` sai com 1 para Python abaixo de 3.11 e 2 para dependência ausen…")
