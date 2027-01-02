# Programa: suporte-ao-lmu

<!-- sdd:programa: lista refeita pelo specctl; escreva fora das marcas -->

- [x] lmu-1-jogo-ativo · SPEC-20270101-1841
  O que é: o app passa a ter sempre um jogo ativo conhecido (iRacing ou Le Mans Ultimate), definido pela escolh…
- [x] lmu-2-configuracoes-jogo · depois de lmu-1-jogo-ativo · SPEC-20270101-1856
  O que é: as configurações passam a ser separadas em três grupos, "geral", "iracing" e "lmu", no arquivo e na …
- [x] lmu-3-ler-lmu · depois de lmu-2-configuracoes-jogo · SPEC-20270101-1911
  O que é: o app passa a ler o Le Mans Ultimate pela memória compartilhada nativa do jogo e a montar o mesmo Ra…
- [x] lmu-4-mostrar-lmu · depois de lmu-3-ler-lmu · SPEC-20270101-1930
  O que é: os overlays e as telas passam a mostrar o LMU sem nenhum elemento que só existe no iRacing, e ganham…
- [x] lmu-5-alertas-lmu · depois de lmu-3-ler-lmu · SPEC-20270101-1951
  O que é: os alertas falados passam a saber o jogo: os que só existem no iRacing não tocam no LMU, as bandeira…
- [x] lmu-6-ia-voz-jogo · depois de lmu-5-alertas-lmu · SPEC-20270101-2002
  O que é: a IA, as respostas sem IA e a transcrição passam a falar do jogo ativo: prompt, contexto e vocabulár…
- [x] lmu-7-ajuda-instalador-textos · depois de lmu-6-ia-voz-jogo · SPEC-20270101-2017
  O que é: a Ajuda, o instalador, o README, os créditos e a regra do projeto sobre o simulador passam a tratar …
- [x] lmu-8-api-local-leitura · depois de lmu-7-ajuda-instalador-textos · SPEC-20270102-0018
  O que é: no LMU, o app passa a ler da API HTTP local do próprio jogo o que a memória compartilhada não traz (…
- [x] lmu-9-alterar-box · SPEC-20270102-0043
  Lmu 9 alterar box

<!-- /sdd:programa -->

## Objetivo

O Apex AI passa a funcionar com um segundo jogo, o Le Mans Ultimate (LMU), sem quebrar o iRacing em nenhuma fase. O app sabe sempre qual é o jogo ativo, as configurações são separadas em "geral", "iracing" e "lmu", e o LMU é lido só pelo SDK oficial do jogo.

A ordem deixa o app utilizável com o LMU o mais cedo possível: saber o jogo e separar as configurações (1, 2), ler (3), mostrar (4), falar (5, 6), textos e instalador (7), e a leitura da API local (8). O LMU aparece para o piloto na fase 3.

## Decisões do usuário (01/01/2027)

Ele escreveu "aceito as recomendações e decida por mim" para as perguntas do plano. Ficou assim:

- Leitura do LMU pela memória compartilhada nativa `LMU_Data`. Plugin de terceiros herdado do rFactor 2 e plugin DLL próprio estão descartados: são DLL dentro do jogo.
- API HTTP local do jogo (porta 6397): ler, sim, "desde que isso não cause nenhum problema na conta". Alterar o menu de box e enviar chat por ela não foram aprovados.
- Comandar o box no LMU fica fora do programa. Só o SDK oficial, que não tem comando para app externo; o engenheiro aconselha e o piloto marca no menu. Só volta com novo ok do usuário, em outra SPEC.
- Estruturas em Python: copiar `TinyPedal/pyLMUSharedMemory` (MIT) com a licença e o crédito. O cabeçalho oficial não entra no repositório.
- O grupo "lmu" das configurações nasce como cópia do grupo "iracing", sem as chaves só do iRacing.
- Por jogo: posições de overlay, atalhos de teclado e limiares do coach. Geral: o botão de falar.
- Jogo ativo: detecção automática com opção de fixar; troca só com o app desconectado; com os dois abertos vale o último usado, com aviso.
- As gravações de teste não dependem do usuário para começar: a fase 3 parte de dados montados pelas estruturas e traz um comando de gravação.
- Alterar o box no LMU (02/01/2027): "sim, pode preparar a spec para alterar o box". Resposta à proposta de uma função desligada de fábrica, começando por um teste em treino offline com o usuário presente. Chat continua fora.

## O SDK do LMU (apurado em 01/01/2027, jogo na v1.5.0.2)

Conferido no cabeçalho que vem na instalação do jogo (`Support\SharedMemoryInterface\`) e no `Settings.JSON` do jogo:

- Mapeamento nomeado `LMU_Data`, publicado pelo jogo desde a v1.2 (09/12/2025). Só tem estrutura de saída: telemetria e scoring de até 104 carros.
- Eventos `LMU_Data_HoldEvent` e `LMU_Data_DataEvent`; trava em `LMU_SharedMemoryLockData`.
- Scoring a cerca de 5 Hz; telemetria a 100 Hz pelo comentário da configuração do jogo.
- Depende de "Enable Plugins" ligado no jogo.
- Termos do cabeçalho: "may be used solely for the purpose of developing plugins or extensions for supported Studio 397 products. Redistribution or modification of this header is not permitted."
- O mesmo SDK tem uma interface de plugin DLL (`CheckHWControl`, `AccessPitMenu`) que alcança o menu de box, mas é código carregado dentro do jogo.
- WebUI do jogo em `127.0.0.1:6397`, sem documentação pública. A Studio 397 declarou em 04/11/2026 que o LMU "does not have a public API" e que limita e bloqueia por IP requisições fora do normal; o texto trata de ferramentas que leem ranking e resultados dos servidores com o login do jogador.
- Executável: `Le Mans Ultimate.exe`. O jogo usa Easy Anti-Cheat desde a v1.2.

O que o LMU não tem: iRating, SOF, licença, incidentes "x", reparo rápido, chat de comandos, limite de velocidade do box, slow zones e bandeiras branca e preta como campos, e o aviso lateral pronto (o leitor calcula pela posição dos carros).

O que o LMU tem a mais: energia virtual, desgaste, temperatura e composto de pneu ao vivo por roda, danos por painel, posição dos carros em metros, limites de pista e punições pendentes.

Fontes:

- https://lemansultimate.com/community-update-november-2026/
- https://lemansultimate.com/le-mans-ultimate-releases-v1-2-update-with-huge-feature-list-and-latest-elms-content/
- https://lemansultimate.com/le-mans-ultimate-releases-v1-3-update-with-final-elms-content-performance-updates/
- https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/?appid=2399420
- https://github.com/TinyPedal/pyLMUSharedMemory (MIT; último commit visto em 11/12/2026)
- https://github.com/TinyPedal/TinyPedal
- https://gitlab.com/mr_belowski/CrewChiefV4
- https://github.com/Swizzjack/lmu-pitwall

Não lidas: `guide.lemansultimate.com`, a matéria do Traxion sobre as ferramentas de estatística e a página de banimentos do RaceControl (as três recusaram a leitura), e o texto integral da EULA.

## Arquitetura

- Por jogo existem três peças: o leitor (mesmo contrato de `src/telemetry/base.py`), o backend do controlador de box e uma tabela de capacidades. O resto do app continua consumindo o `RaceState`.
- O `RaceState` continua um só. Os enums de `src/telemetry/state.py` passam a ser os do Apex, com a numeração atual; o leitor do LMU traduz para eles. Os campos do LMU entram como opcionais; os do iRacing ficam vazios no LMU e a capacidade diz se aparecem.
- O jogo ativo (jogo, fonte real ou simulada, capacidades) vive no app, é carimbado em todo `RaceState` e vai no topo do quadro de estado para as telas e os overlays.
- As configurações continuam um dict plano para o código: a visão mesclada de "geral" mais o grupo do jogo ativo. Uma tabela "caminho -> grupo" separa na hora de gravar.
- Histórico de voltas e mapas de pista ganham raiz por jogo; nada do iRacing é movido.

Descartado: um `RaceState` por jogo (51 arquivos de teste o constroem direto), framework de plugins de simulador, um arquivo de configuração por jogo, código lendo `settings["iracing"][...]`, um nível `<jogo>/` dentro de `data/sessions`, e troca de jogo no meio da sessão.

## Não confirmado

- Se combustível e desgaste dos adversários chegam no modo online.
- A unidade de `mVirtualEnergy` e de `mSoC` (a biblioteca Python diz fração e percentual).
- A taxa real da telemetria.
- Os eixos de posição e orientação do LMU em relação à convenção do mapa de pista.
- Se algum endereço da API local faz o jogo consultar os servidores online (decide a fase 8).
- O LMU em tela cheia exclusiva com os overlays sempre no topo.

