# SPEC-20261231-2211-interface-legibilidade: Interface legibilidade

**Porte:** M | **Áreas:** interface | **Branch:** spec/interface-legibilidade | **Base:** main
**Programa:** engenheiro-humanizado
**Ordem:** 11

## Pedido

> O que é: o ajuste de tamanho de fonte vale no app inteiro, as telas de corrida têm letra mínima legível e dá para usar por teclado.
>
> Pedido do usuário (31/12/2026): "sugestões de melhorias na comunicação da VOZ do engenheiro, que seja uma fala mais humanizada e fluida. pode colocar girias (sem ofensas) e melhorias em todo o sistema. tanto nas informações mostradas como na usabilidade." Aprovou a lista de 14 SPECs.
>
> Áreas: interface. Porte provável: M.
>
> Hoje (visto em frontend/src):
> - "Tamanho da Fonte" só age em medidas rem (index.css:100-103); usam pixel fixo: Configurações (68 usos), Ajuda (50), IA (40), Overlays (27), Telemetria (25), barra inferior (9).
> - All-in-One com rótulos de 0.52 a 0.58 rem, cerca de 8 a 9 px (views/AllInOneDashboardView.tsx:120-135, :508-582, :942-1137); Pit Wall com 0.6 a 0.65 rem; selos do topo e "IA/OFF" com 9 px.
> - barra lateral só com ícones; o nome aparece ao passar o mouse, não ao focar pelo teclado; o selo "OFF" quer dizer "sem IA" (components/Sidebar.tsx:55-101, :141).
> - nenhum focus-visible nem aria-live; o menu de vozes não fecha com Esc (VoiceOrbDock.tsx:64-73); chaves dos overlays sem estado para leitor de tela (OverlaysObsView.tsx:256).
> - a Ajuda anuncia "Atalho global: F1", que só funciona com a janela em foco, e não há lista de atalhos (HelpView.tsx:258, App.tsx:133-150).
> - botões desativados com 45% de opacidade (contraste não medido).
>
> Regras propostas:
> - todo texto segue a escala de fonte; mínimo de 11 px nas telas de corrida na escala 100.
> - barra lateral com nome visível ou ao focar; "OFF" vira "sem IA".
> - foco visível, Esc fecha menus, estado da voz e última fala anunciados para leitor de tela.
> - lista de atalhos na Ajuda, dizendo quais valem só com a janela em foco.
>
> Cuidados:
> - frontend/dist não é versionado: compilar para conferir.
> - o All-in-One tem temas em views/allInOneThemes.ts; conferir a letra mínima em todos.

## Contrato

- [x] nova interface/texto-segue-escala-de-fonte: Todo texto das telas React é medido em rem e acompanha o "Tamanho da Fonte" (85 a 135%): em `frontend/src` não há `text-[Npx]`, `font-size` nem `fontSize` em pixel fixo, e a única medida de letra em px é a base `calc(16px * var(--font-scale))` do `html`; o texto desenhado em canvas (mapa da pista) multiplica o tamanho da letra e o raio do marcador pela mesma escala
- [x] nova interface/letra-minima-11px: Na escala 100 nenhum texto das telas React fica abaixo de 11 px (0,6875 rem), nas telas de corrida (Pit Wall, Modo Foco, All-in-One, painel do celular, barra do topo, barra inferior, tabela de posições, mapa da pista) e nas demais; o menor tamanho é a classe única `text-min` de `frontend/tailwind.config.js`, e os temas do All-in-One só trocam cores, então o mínimo vale em todos; a escala própria do All-in-One (85 a 135%) multiplica esse mínimo (suposto)
- [x] nova interface/barra-lateral-com-nome: Na barra lateral o nome de cada item, do logo e do botão de tema aparece ao passar o mouse e também ao focar pelo teclado, e todo botão dela tem `aria-label`; o selo da IA diz "IA" ou "SEM IA", nunca "OFF"
- [x] nova interface/foco-visivel: Todo controle focado pelo teclado mostra um contorno de 2 px na cor de destaque, por uma regra global `:focus-visible` em `frontend/src/index.css`; nenhuma tela usa `outline-none` nem `outline: none` fora de `:focus:not(:focus-visible)`
- [x] nova interface/esc-fecha-menus: Esc fecha o menu de vozes da barra inferior e devolve o foco ao botão que o abriu, fecha o pedido de PIN do painel do celular como o "Cancelar", e continua fechando modais, painel de aparência do All-in-One, Modo Foco e All-in-One; todo arquivo com `role="menu"` ou `role="dialog"` trata Esc ou é fechado pelo tratador de `App.tsx`
- [x] nova interface/leitor-de-tela-voz-e-chaves: Em toda rota da tela há duas regiões `aria-live="polite"` fora da vista, uma com a fase da voz no rótulo de `VOICE_PHASE_LABELS` e outra com a última fala do engenheiro ou alerta do feed; as chaves liga/desliga da tela Overlays & OBS têm `role="switch"`, `aria-checked` e nome; as abas das Configurações têm `role="tab"`, `aria-selected`, `aria-controls`, painel `role="tabpanel"` e andam com seta esquerda/direita, Home e End, com só a aba ativa na ordem do Tab
- [x] nova interface/desativado-com-contraste: Botão e campo desativados não são apagados por opacidade: usam o texto `--text-disabled` sobre o fundo `--bg-disabled`, com contraste WCAG de pelo menos 3,0:1 nos temas claro e escuro, e cursor de proibido; nenhuma tela usa `disabled:opacity-*` (suposto)
- [x] nova interface/atalhos-na-ajuda: A Ajuda tem a seção "Atalhos" com a lista de `frontend/src/config/shortcuts.ts`: F1, Esc, Tab, Enter/Espaço e setas das abas valem só com a janela do Apex AI em foco, e o Push-to-Talk vale também com o iRacing em foco; nenhum texto chama o F1 de atalho global nem diz que ele funciona "a qualquer momento"
- [x] entrega tipos-da-interface: os tipos do TypeScript continuam fechando | comando: `frontend/node_modules/.bin/tsc --noEmit -p frontend`

## Memória

- interface decisão minimo-no-app-inteiro: o piso de 11 px vale em todo frontend/src e não só nas telas de corrida, com a classe única text-min; perde-se a hierarquia entre os rótulos que tinham de 8 a 10,5 px, que ficaram todos do mesmo tamanho
- interface decisão desativado-por-cor: botão e campo desativados usam --text-disabled sobre --bg-disabled com !important, em vez de opacidade; perde-se a cor própria do botão (azul, verde) enquanto ele está desativado
- interface decisão faixa-sem-conexao-maior: a faixa SEM CONEXÃO ficou em 0,9375 e 0,9 rem para dar 12 px também com o Tamanho da Fonte em 85%; na escala 100 ela é maior que antes (15 e 14,4 px)
- interface decisão celular-no-tema-escuro: o painel do celular leva data-theme="dark" na raiz e o CSS aceita [data-theme='dark'] em qualquer elemento, porque o painel é escuro fixo e o tema claro salvo deixava as variáveis claras sobre fundo escuro
- interface armadilha layout-nao-conferido-na-tela: os rótulos do All-in-One e do Pit Wall subiram de 8 a 10 px para 11 px e os marcadores do mapa cresceram (raio 10,5 e 12) sem conferência na tela renderizada; texto cortado ou marcador sobreposto em grid cheio só aparece abrindo o app
- interface armadilha contorno-cortado-por-overflow: o contorno de foco fica 2 px fora do controle; filho direto de .overflow-hidden recebe o contorno para dentro, mas controle mais fundo num contêiner que corta perde o contorno
- interface armadilha canvas-nao-herda-rem: texto de canvas não segue rem; o mapa lê --font-scale do estilo do :root a cada quadro e passa por canvasFont; canvas novo com fillText precisa fazer o mesmo, e o teste lista quem escreve texto em canvas
- interface armadilha aria-live-texto-igual: região aria-live só anuncia quando o texto muda; a última fala ganha um espaço invisível no fim conforme o número da mensagem é par ou ímpar, senão o mesmo alerta duas vezes fica mudo
- interface armadilha painel-das-abas-sem-recuo: o div role="tabpanel" das Configurações envolve as seções sem mudar o recuo delas, porque as provas de configuracoes-por-assunto leem as seções com seis espaços
- interface armadilha edicao-por-script-e-crlf: os arquivos de frontend/src estão em CRLF na pasta de trabalho; troca por regex que casa o \n e escreve \r\n deixa \r\r\n, e o Git passa a tratar o arquivo como binário
- interface rejeitado opacidade-maior-no-desativado: subir a opacidade de 45% não dá contraste mensurável, porque o resultado depende do texto e do fundo de cada botão; com o texto secundário do tema claro só 80% chegaria a 3:1, e aí o botão não parece desativado
- interface rejeitado max-com-px-na-faixa: text-[max(0.75rem,12px)] manteria os 12 px da faixa em qualquer escala, mas traz de volta o pixel fixo que texto-segue-escala-de-fonte proíbe

## Fora

- interface antiga em PySide6 (`src/ui/desktop/`): não segue a escala nem ganha as regras de teclado
- overlays nativos e páginas do OBS: têm letra e cor próprias (área overlays)
- contraste do texto normal e das cores de destaque dos temas: só o do controle desativado é medido
- prender o foco dentro dos modais (focus trap) e navegação por setas dentro do menu de vozes
- atalhos globais de `hotkeys` do YAML: desligados por padrão e sem tela

## Fechamento

2026-12-31 22:35 · branch spec/interface-legibilidade · base b48af72026

- Contrato: 9 de 9 com prova
- Regras que já valiam e ganharam teste: interface/botao-sem-acao-desabilitado, interface/configuracoes-por-assunto, interface/fase-da-voz-em-toda-tela
- Suíte completa: 2316 testes em 130,8 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: interface (+texto-segue-escala-de-fonte, +letra-minima-11px, +barra-lateral-com-nome, +foco-visivel, +esc-fecha-menus, +leitor-de-tela-voz-e-chaves, +desativado-com-contraste, +atalhos-na-ajuda, decisão minimo-no-app-inteiro, decisão desativado-por-cor, decisão faixa-sem-conexao-maior, decisão celular-no-tema-escuro, armadilha layout-nao-conferido-na-tela, armadilha contorno-cortado-por-overflow, armadilha canvas-nao-herda-rem, armadilha aria-live-texto-igual, armadilha painel-das-abas-sem-recuo, armadilha edicao-por-script-e-crlf, rejeitado opacidade-maior-no-desativado, rejeitado max-com-px-na-faixa)
- Revisão: 7 achados
  - [importa] frontend/src/App.tsx:306: as linhas 306, 322, 344, 360, 376 e 497 terminam em CR CR LF (um CR solto antes de cada `{voiceAnnouncer}` inserido); com `core.autocrlf=true` o Git passa a tratar o arquivo como nao-texto (`git ls-files --eol` mostra `w/-text`) e deixa de normalizar o fim de linha, entao `git diff --numstat` da 522 inseridas e 513 removidas para uma mudanca real de 15 e 6: o commit do close regrava o arquivo inteiro em CRLF, perde o blame e faz qualquer outra SPEC do lote que toque o App.tsx conflitar em todas as linhas → corrigido em frontend/src/App.tsx (os seis \r\r\n voltaram a \r\n; o diff do arquivo tem 11 linhas)
  - [importa] frontend/src/components/TopBar.tsx:132: os botoes A- e A+ ocupam toda a altura de um contêiner `overflow-hidden`, e o contorno global de `:focus-visible` tem `outline-offset: 2px`, desenhado fora do botao e cortado pelo contêiner em cima, embaixo e na borda externa; o mesmo nos seletores Standings/Relative e Classes/Minha Classe/Todos do All-in-One (views/AllInOneDashboardView.tsx:719 e :738); interface/foco-visivel pede contorno em todo controle focado pelo teclado, e justamente o controle do Tamanho da Fonte fica sem ele → corrigido em frontend/src/index.css (.overflow-hidden > :focus-visible com outline-offset -2px) e provado em tests/test_interface_legibilidade.py
  - [importa] frontend/src/components/StaleDataBanner.tsx:44: a faixa SEM CONEXAO passou de 13/12 px fixos para 0.8125/0.75 rem; com Tamanho da Fonte 85% (ou escala 85% do All-in-One) o detalhe fica com 10,2 px e o titulo com 11,05 px, abaixo dos 12 px que interface/dado-antigo-sem-conexao garante; o contrato nao tem linha `muda` para essa regra e a prova dela foi afrouxada para medir so a escala 100 (tests/test_estado_real_voz.py:719) → corrigido em frontend/src/components/StaleDataBanner.tsx (0,9375 e 0,9 rem: 12 px ou mais também na escala 85%) e a prova em tests/test_estado_real_voz.py voltou a exigir os 12 px na menor escala
  - [importa] tests/test_interface_legibilidade.py:148: a varredura do minimo so le `text-[Nrem]` e `font-size: Nrem` de CSS; `style={{ fontSize: '0.5rem' }}` passa em `_small_sizes` e em `PX_INLINE` (conferido com as mesmas expressoes fora do repositorio), entao interface/letra-minima-11px pode ser quebrada por estilo em linha com a prova verde → corrigido em tests/test_interface_legibilidade.py (fontSize em rem de estilo em linha entra na varredura do mínimo, e outra unidade é recusada)
  - [menor] frontend/src/components/VoiceStatus.tsx:91: a regiao aria-live recebe so o texto da ultima fala; duas falas seguidas com o mesmo texto (o mesmo alerta de bandeira duas vezes, ou "Ouvir de novo") nao mudam o conteudo e o leitor de tela nao anuncia a segunda → corrigido em frontend/src/config/radioFeed.ts (lastSpokenAnnouncement alterna um espaço invisível pelo número da mensagem) e frontend/src/components/VoiceStatus.tsx
  - [menor] frontend/src/App.tsx:166: a lista de atalhos diz "F1 Abre a Ajuda", mas o tratador so faz `setFocusModeDesktop(false)` e `setActiveTab('help')`; com o All-in-One aberto dentro do painel (`allInOneDesktop`) a Ajuda abre por tras e nada muda na tela → corrigido em frontend/src/App.tsx (o F1 também fecha o All-in-One aberto no painel)
  - [menor] frontend/src/index.css:277: `button:disabled` forca as cores do tema com `!important` tambem no painel do celular, que e escuro fixo (`bg-[#0d121a]`); com o tema claro salvo e o simulador desconectado, os botoes de box desativados viram blocos claros (#e8edf2) mais chamativos que os ativos → corrigido em frontend/src/views/CompanionDashView.tsx (data-theme="dark" na raiz) e frontend/src/index.css ([data-theme='dark'] em qualquer elemento)
- Decidido sem o usuário: interface/letra-minima-11px, interface/desativado-com-contraste
