# SPEC-20270101-1841-lmu-1-jogo-ativo: Lmu 1 jogo ativo

**Porte:** M | **Áreas:** telemetria, interface, distribuicao, projeto | **Branch:** spec/lmu-1-jogo-ativo | **Base:** main
**Programa:** suporte-ao-lmu
**Ordem:** 1

## Pedido

> O que é: o app passa a ter sempre um jogo ativo conhecido (iRacing ou Le Mans Ultimate), definido pela escolha do piloto e pela detecção do jogo aberto; todas as partes consultam essa mesma informação e a tela mostra qual é.
>
> Pedido do usuário (01/01/2027): "Quero uma análise completa e um planejamento para o Apex AI suportar um segundo jogo: o Le Mans Ultimate (LMU)." Requisito já decidido por ele: "O Apex sabe qual é o jogo. Em qualquer momento o app tem um jogo ativo conhecido, e todas as partes dele (telemetria, box, alertas, IA, voz, overlays e interface) consultam essa mesma informação para se comportar de acordo." Sobre as perguntas do plano: "aceito as recomendações e decida por mim." Depois: "Quero que você crie todas as SPEC Future ja planejadas para que possa depois dar continuidade em sequencia."
>
> Áreas: telemetria, interface, distribuicao, projeto. Porte provável: M.
>
> Contexto do programa, fatos do SDK e decisões: docs/programs/suporte-ao-lmu.md. Leia antes de abrir.
>
> Hoje (visto no código em 01/01/2027):
> - a única pista do jogo é RaceState.source = "iracing" | "mock" | "disconnected" (src/telemetry/state.py:228). Desconectado, ninguém sabe o jogo: o laço troca o estado por RaceState() vazio (src/main.py:2181-2188).
> - create_client só conhece auto / iracing / mock (src/telemetry/monitor.py:109-135). Em auto tenta o iRacing uma vez e cai no simulado para sempre (:133-135).
> - --mode aceita auto / iracing / mock (src/main.py:2594); o app empacotado força "iracing" (:2622, :2652); abrir_engenheiro.bat:6 tem MODE=iracing e abrir_engenheiro_mock.bat:2 passa --mode mock.
> - dois pontos decidem por isinstance(IRacingClient): src/main.py:442-443 (histórico de consumo) e src/actions/pit_controller.py:174-177 (acesso à SDK).
> - não existe detecção de processo nem de janela do jogo. src/diagnostics/single_instance.py:49-62 e :122-147 já enumera processos por ctypes (CreateToolhelp32Snapshot), sem psutil nem pywin32.
> - o quadro "state" do WebSocket tem "version" no topo (src/ui/web_bridge.py:542-544) e sai também desconectado; o tipo é ApexState (frontend/src/types/telemetry.ts:210-212). src/ui/overlay_host.py:181-183 remonta um RaceState a partir desse quadro e precisa tolerar campo novo.
> - a TopBar mostra bolinha, pista ou "Aguardando sessão do iRacing" e a etiqueta DEMONSTRAÇÃO (frontend/src/components/TopBar.tsx:43-71); só testa source === 'mock'.
> - textos que citam o iRacing como único jogo: 12 no React (TopBar.tsx:57,61; config/format.ts:94; config/voiceState.ts:140; AllInOneDashboardView.tsx:546,777; FocusModeView.tsx:375,440,737; PitWallView.tsx:593,652,671), 2 no Python (web_bridge.py:159,214), 7 na interface antiga (ui/desktop/window.py:154,295,1349,1404,1438,1592,1640) e o painel de texto (telemetry/monitor.py:147,179-180).
> - a troca de sessão usa subsession_id, conceito do iRacing (src/main.py:2260-2264).
>
> Regras propostas:
> - o app tem sempre um jogo ativo, "iracing" ou "lmu"; nunca indefinido.
> - o jogo ativo vem de uma preferência com três valores: automático (padrão), iRacing ou LMU. Nesta fase a chave fica onde for mais simples; a fase 2 a leva para o grupo geral (suposto).
> - em automático, vale o jogo cujo SDK está presente. Nenhum aberto: continua o último usado, e a tela mostra "Aguardando o <jogo>". Os dois abertos: vale o que já está conectado; se nenhum, o último usado, com aviso na tela e como trocar. Primeira execução sem nada aberto: iRacing (suposto).
> - a troca de jogo só acontece com o app desconectado, no ramo "desconectado" do laço (src/main.py:2199-2201); nunca no meio de uma sessão.
> - "real ou simulado" deixa de concorrer com "qual jogo": a fonte (real ou simulada) e o jogo são duas informações. --mode mock continua valendo; entra --game.
> - o jogo ativo é carimbado em todo RaceState, inclusive no vazio, e vive também fora dele para quem consulta sem estado.
> - uma tabela única de capacidades por jogo (exemplos: pit.fuel, pit.chat, rating, incidents, virtual_energy, live_tire_wear, pit_plan). Nesta fase o iRacing declara todas as que tem hoje.
> - o quadro "state" leva "game" e "capabilities" no topo; a TopBar mostra o jogo numa etiqueta, também na espera.
> - os textos de espera dizem o jogo ativo, não "iRacing" fixo.
> - o LMU só aparece como escolha para o piloto a partir da fase 3, quando houver leitor; até lá os testes usam um segundo jogo falso (suposto).
>
> Regras existentes que esta fase toca: telemetria/modo-auto, distribuicao/modo-inicial, interface/modo-demonstracao, interface/botao-sem-acao-desabilitado, voz/surdo-sem-simulador (só a redação: "no jogo ativo").
>
> Como se prova:
> - testes da definição do jogo com SDK falso: nenhum aberto, só um, os dois, troca pedida com sessão conectada (não troca).
> - teste do quadro "state" com game e capabilities, conectado e desconectado.
> - com o iRacing real e com o simulado, o app abre e se comporta como hoje.
>
> Cuidados:
> - o iRacing não pode mudar de comportamento em nenhum ponto desta fase.
> - a detecção do LMU pela presença do SDK chega na fase 3; não use mmap.mmap com nome para sondar (no Windows ele cria o mapeamento quando não existe).
> - projeto/so-sdk-oficial só é reescrita na fase 7; aqui nada de comando novo.

## Contrato

- [x] nova telemetria/jogo-ativo: O app tem sempre um jogo ativo, `iracing` ou `lmu`, nunca indefinido. Ele vem da preferência `telemetry.game` (`auto`, `iracing` ou `lmu`; `--game` vale só para a abertura). Em `auto`, vale o único jogo cujo SDK está presente; nenhum aberto, o último usado (`telemetry.last_game`), e sem ele o iRacing (suposto); os dois abertos, o último usado, com um aviso de sistema que diz como trocar. Jogo sem leitor não é detectado nem oferecido, e pedir um assim vale como `auto`.
- [x] nova telemetria/troca-de-jogo-so-desconectado: O jogo ativo só muda com o app desconectado: escolha feita ou segundo jogo aberto durante uma sessão espera a sessão acabar. A troca refaz o leitor e o entrega ao controlador de box, e o último jogo usado é gravado quando um jogo real conecta e é outro.
- [x] nova telemetria/jogo-carimbado-no-estado: Todo `RaceState`, inclusive o vazio, traz o jogo em `game`; `state.supports(<capacidade>)` consulta a tabela única de capacidades por jogo (`src/telemetry/game.py`), e quem não tem estado lê `app.active_game`. A fonte real ou simulada é outra informação: `state.simulated`.
- [x] muda telemetria/modo-auto: A fonte é `auto`, `real` ou `mock`, e vale para o jogo ativo. `auto` tenta o jogo ativo uma vez, na abertura; se falhar, fica no simulado até fechar o app. `real` espera o simulador e nunca cai no simulado; `iracing` é o nome antigo de `real` e não fixa o jogo (suposto).
- [x] muda distribuicao/modo-inicial: Sem `--mode`, o app empacotado e o `abrir_engenheiro.bat` usam `real` (o simulador de verdade, no jogo ativo); `python -m src.main` direto usa `telemetry.mode` da configuração. `--game auto|iracing|lmu` escolhe o jogo só daquela abertura.
- [x] nova interface/jogo-ativo-na-tela: O quadro `state` leva no topo `game`, `game_name` e `capabilities`, também desconectado; a barra do topo mostra o jogo numa etiqueta, também na espera, e todo texto de espera ou de falta de simulador (React, ponte, interface antiga e painel de texto) diz o nome do jogo ativo.
- [x] muda interface/config-que-pede-reinicio: Só valem ao reabrir o app: `telemetry` (menos `telemetry.game`, que a interface grava e vale assim que o app está desconectado), `coaching`, `hotkeys`, os limites e o cooldown de `alerts`, `audio.sample_rate`, `audio.cache_dir`, `ai.history_turns` e `ui.start_minimized_to_tray`. Com exceção do último e de `telemetry.game`, nenhum tem caminho de gravação pela interface.
- [x] muda voz/surdo-sem-simulador: Sem sessão conectada no jogo ativo, o áudio do microfone é descartado e o Push-to-Talk não grava, mesmo com a voz ligada; o aperto do Push-to-Talk sem sessão, com a voz ligada, ganha um aviso falado de simulador desconectado, no máximo um a cada 30 s (suposto), e a escuta contínua segue calada. A única exceção é o teste de microfone pedido pela janela do PC (`voz/teste-de-microfone`), que não executa comando

## Memória

- telemetria decisão fonte-e-jogo-separados: `--mode iracing` virou apelido de `real` e não fixa o jogo, porque o `.bat` e o app empacotado sempre passavam esse modo; quem quer fixar usa `--game`.
- telemetria decisão sonda-so-com-dois-jogos: com um jogo só disponível nada é sondado, para o iRacing continuar conectando pelo caminho de sempre.
- telemetria armadilha mmap-cria-o-mapeamento: `mmap.mmap` com nome cria a memória compartilhada quando o jogo não a publicou; sondar só por `named_mapping.py`, que usa `OpenFileMapping`.
- telemetria armadilha simulado-nunca-desconecta: a troca de jogo só roda no ramo desconectado, então no modo simulado a escolha nova só vale na próxima abertura.
- projeto decisão fluxo-jogo-ativo: preferência e sondas (`GameSelector`) → `_game_stage` no ramo desconectado → leitor novo e `pit.set_client` → `RaceState.game` → quadro `state` → telas e overlays. Sem `game` no quadro, quem lê assume iRacing.

## Fora

- O seletor de jogo na tela: o LMU só aparece como escolha quando houver leitor (fase 3); até lá há um jogo só.
- Ler o LMU e detectar o jogo pelo SDK dele: fase 3.
- Conferência com o jogo aberto, pendente do usuário: iRacing real abre, conecta e desconecta como antes.

## Desenho

`src/telemetry/game.py` tem a tabela de jogos e capacidades e o `GameSelector` (decide sem efeito, com sondas injetáveis). `src/telemetry/named_mapping.py` abre mapeamento nomeado só por `OpenFileMapping`. `monitor.create_client(mode, settings, game)` escolhe o leitor por jogo. A troca acontece numa etapa do ramo desconectado do `_telemetry_tick`.

## Fechamento

2027-01-01 18:56 · branch spec/lmu-1-jogo-ativo · base 2132464c45

- Contrato: 8 de 8 com prova
- Regras que já valiam e ganharam teste: interface/entrada-com-tipo-errado
- Suíte completa: 2701 testes em 157,2 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: telemetria (+jogo-ativo, +troca-de-jogo-so-desconectado, +jogo-carimbado-no-estado, ~modo-auto, decisão fonte-e-jogo-separados, decisão sonda-so-com-dois-jogos, armadilha mmap-cria-o-mapeamento, armadilha simulado-nunca-desconecta); distribuicao (~modo-inicial); interface (+jogo-ativo-na-tela, ~config-que-pede-reinicio); voz (~surdo-sem-simulador); projeto (decisão fluxo-jogo-ativo)
- Revisão: 4 achados
  - [importa] src/main.py:1634: `apply_settings_update({"telemetry": {"game": ...}})` grava a preferência pela interface e a aplica sem reabrir o app, mas a regra em vigor interface/config-que-pede-reinicio (docs/features/interface.md:20) diz que `telemetry` só vale ao reabrir e não tem caminho de gravação pela interface. O contrato não traz "muda" para ela: fechando assim, doc e código se contradizem e a fase 2, que parte dessa regra, lê o comportamento errado → corrigido, com a linha muda interface/config-que-pede-reinicio no contrato e teste em tests/test_jogo_ativo.py
  - [menor] src/telemetry/monitor.py:304: o painel de texto avulso (`python -m src.telemetry.monitor`) escolhe o jogo mas não o carimba no estado lido; só o `_telemetry_tick` do app carimba. Com um segundo leitor falso que, como o dos testes, não preenche `game`, a saída foi "[LMU] Aguardando conexao com o iRacing...". Hoje não aparece (só o iRacing tem leitor); aparece na fase 3 se o leitor não carimbar sozinho, e também no simulado com jogo ativo LMU → corrigido em src/telemetry/monitor.py, que carimba o jogo no estado lido
  - [menor] src/telemetry/monitor.py:270: `--game lmu` no painel avulso sai com erro do argparse ("invalid choice"), enquanto `src.main` aceita; o contrato diz que pedir jogo sem leitor vale como `auto` → corrigido em src/telemetry/monitor.py, --game aceita todo jogo conhecido
  - [menor] src/telemetry/game.py:80 e :109: `telemetry.game` ou `telemetry.last_game` com lista ou mapa no settings.yaml editado à mão (`game: [lmu]`) levanta TypeError (unhashable) no construtor do GameSelector e o app não abre; o esperado é valer `auto` / iRacing. O teste só cobre texto, None e número → corrigido em src/telemetry/game.py, com caso de lista e mapa no teste
