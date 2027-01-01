**Programa:** suporte-ao-lmu
**Ordem:** 1

O que é: o app passa a ter sempre um jogo ativo conhecido (iRacing ou Le Mans Ultimate), definido pela escolha do piloto e pela detecção do jogo aberto; todas as partes consultam essa mesma informação e a tela mostra qual é.

Pedido do usuário (01/01/2027): "Quero uma análise completa e um planejamento para o Apex AI suportar um segundo jogo: o Le Mans Ultimate (LMU)." Requisito já decidido por ele: "O Apex sabe qual é o jogo. Em qualquer momento o app tem um jogo ativo conhecido, e todas as partes dele (telemetria, box, alertas, IA, voz, overlays e interface) consultam essa mesma informação para se comportar de acordo." Sobre as perguntas do plano: "aceito as recomendações e decida por mim." Depois: "Quero que você crie todas as SPEC Future ja planejadas para que possa depois dar continuidade em sequencia."

Áreas: telemetria, interface, distribuicao, projeto. Porte provável: M.

Contexto do programa, fatos do SDK e decisões: docs/programs/suporte-ao-lmu.md. Leia antes de abrir.

Hoje (visto no código em 01/01/2027):
- a única pista do jogo é RaceState.source = "iracing" | "mock" | "disconnected" (src/telemetry/state.py:228). Desconectado, ninguém sabe o jogo: o laço troca o estado por RaceState() vazio (src/main.py:2181-2188).
- create_client só conhece auto / iracing / mock (src/telemetry/monitor.py:109-135). Em auto tenta o iRacing uma vez e cai no simulado para sempre (:133-135).
- --mode aceita auto / iracing / mock (src/main.py:2594); o app empacotado força "iracing" (:2622, :2652); abrir_engenheiro.bat:6 tem MODE=iracing e abrir_engenheiro_mock.bat:2 passa --mode mock.
- dois pontos decidem por isinstance(IRacingClient): src/main.py:442-443 (histórico de consumo) e src/actions/pit_controller.py:174-177 (acesso à SDK).
- não existe detecção de processo nem de janela do jogo. src/diagnostics/single_instance.py:49-62 e :122-147 já enumera processos por ctypes (CreateToolhelp32Snapshot), sem psutil nem pywin32.
- o quadro "state" do WebSocket tem "version" no topo (src/ui/web_bridge.py:542-544) e sai também desconectado; o tipo é ApexState (frontend/src/types/telemetry.ts:210-212). src/ui/overlay_host.py:181-183 remonta um RaceState a partir desse quadro e precisa tolerar campo novo.
- a TopBar mostra bolinha, pista ou "Aguardando sessão do iRacing" e a etiqueta DEMONSTRAÇÃO (frontend/src/components/TopBar.tsx:43-71); só testa source === 'mock'.
- textos que citam o iRacing como único jogo: 12 no React (TopBar.tsx:57,61; config/format.ts:94; config/voiceState.ts:140; AllInOneDashboardView.tsx:546,777; FocusModeView.tsx:375,440,737; PitWallView.tsx:593,652,671), 2 no Python (web_bridge.py:159,214), 7 na interface antiga (ui/desktop/window.py:154,295,1349,1404,1438,1592,1640) e o painel de texto (telemetry/monitor.py:147,179-180).
- a troca de sessão usa subsession_id, conceito do iRacing (src/main.py:2260-2264).

Regras propostas:
- o app tem sempre um jogo ativo, "iracing" ou "lmu"; nunca indefinido.
- o jogo ativo vem de uma preferência com três valores: automático (padrão), iRacing ou LMU. Nesta fase a chave fica onde for mais simples; a fase 2 a leva para o grupo geral (suposto).
- em automático, vale o jogo cujo SDK está presente. Nenhum aberto: continua o último usado, e a tela mostra "Aguardando o <jogo>". Os dois abertos: vale o que já está conectado; se nenhum, o último usado, com aviso na tela e como trocar. Primeira execução sem nada aberto: iRacing (suposto).
- a troca de jogo só acontece com o app desconectado, no ramo "desconectado" do laço (src/main.py:2199-2201); nunca no meio de uma sessão.
- "real ou simulado" deixa de concorrer com "qual jogo": a fonte (real ou simulada) e o jogo são duas informações. --mode mock continua valendo; entra --game.
- o jogo ativo é carimbado em todo RaceState, inclusive no vazio, e vive também fora dele para quem consulta sem estado.
- uma tabela única de capacidades por jogo (exemplos: pit.fuel, pit.chat, rating, incidents, virtual_energy, live_tire_wear, pit_plan). Nesta fase o iRacing declara todas as que tem hoje.
- o quadro "state" leva "game" e "capabilities" no topo; a TopBar mostra o jogo numa etiqueta, também na espera.
- os textos de espera dizem o jogo ativo, não "iRacing" fixo.
- o LMU só aparece como escolha para o piloto a partir da fase 3, quando houver leitor; até lá os testes usam um segundo jogo falso (suposto).

Regras existentes que esta fase toca: telemetria/modo-auto, distribuicao/modo-inicial, interface/modo-demonstracao, interface/botao-sem-acao-desabilitado, voz/surdo-sem-simulador (só a redação: "no jogo ativo").

Como se prova:
- testes da definição do jogo com SDK falso: nenhum aberto, só um, os dois, troca pedida com sessão conectada (não troca).
- teste do quadro "state" com game e capabilities, conectado e desconectado.
- com o iRacing real e com o simulado, o app abre e se comporta como hoje.

Cuidados:
- o iRacing não pode mudar de comportamento em nenhum ponto desta fase.
- a detecção do LMU pela presença do SDK chega na fase 3; não use mmap.mmap com nome para sondar (no Windows ele cria o mapeamento quando não existe).
- projeto/so-sdk-oficial só é reescrita na fase 7; aqui nada de comando novo.
