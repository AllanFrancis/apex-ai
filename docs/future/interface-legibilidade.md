**Programa:** engenheiro-humanizado
**Ordem:** 11

O que é: o ajuste de tamanho de fonte vale no app inteiro, as telas de corrida têm letra mínima legível e dá para usar por teclado.

Pedido do usuário (31/12/2026): "sugestões de melhorias na comunicação da VOZ do engenheiro, que seja uma fala mais humanizada e fluida. pode colocar girias (sem ofensas) e melhorias em todo o sistema. tanto nas informações mostradas como na usabilidade." Aprovou a lista de 14 SPECs.

Áreas: interface. Porte provável: M.

Hoje (visto em frontend/src):
- "Tamanho da Fonte" só age em medidas rem (index.css:100-103); usam pixel fixo: Configurações (68 usos), Ajuda (50), IA (40), Overlays (27), Telemetria (25), barra inferior (9).
- All-in-One com rótulos de 0.52 a 0.58 rem, cerca de 8 a 9 px (views/AllInOneDashboardView.tsx:120-135, :508-582, :942-1137); Pit Wall com 0.6 a 0.65 rem; selos do topo e "IA/OFF" com 9 px.
- barra lateral só com ícones; o nome aparece ao passar o mouse, não ao focar pelo teclado; o selo "OFF" quer dizer "sem IA" (components/Sidebar.tsx:55-101, :141).
- nenhum focus-visible nem aria-live; o menu de vozes não fecha com Esc (VoiceOrbDock.tsx:64-73); chaves dos overlays sem estado para leitor de tela (OverlaysObsView.tsx:256).
- a Ajuda anuncia "Atalho global: F1", que só funciona com a janela em foco, e não há lista de atalhos (HelpView.tsx:258, App.tsx:133-150).
- botões desativados com 45% de opacidade (contraste não medido).

Regras propostas:
- todo texto segue a escala de fonte; mínimo de 11 px nas telas de corrida na escala 100.
- barra lateral com nome visível ou ao focar; "OFF" vira "sem IA".
- foco visível, Esc fecha menus, estado da voz e última fala anunciados para leitor de tela.
- lista de atalhos na Ajuda, dizendo quais valem só com a janela em foco.

Cuidados:
- frontend/dist não é versionado: compilar para conferir.
- o All-in-One tem temas em views/allInOneThemes.ts; conferir a letra mínima em todos.
