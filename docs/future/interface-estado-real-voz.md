**Programa:** engenheiro-humanizado
**Ordem:** 5

O que é: todas as telas mostram o que a voz está fazendo de verdade: escutando, transcrevendo, pensando, falando, mudo ou microfone com erro.

Pedido do usuário (31/12/2026): "sugestões de melhorias na comunicação da VOZ do engenheiro, que seja uma fala mais humanizada e fluida. pode colocar girias (sem ofensas) e melhorias em todo o sistema. tanto nas informações mostradas como na usabilidade." Aprovou a lista de 14 SPECs.

Áreas: interface, voz. Porte provável: M.

Hoje (visto no código):
- o Python emite error, reconnecting, loading, unavailable, hearing, transcribing, processing e armed (src/audio/voice_listener.py:302, :505-507, :630, :645, :718); barra inferior, Pit Wall e Modo Foco mostram "ESCUTANDO" em todos (frontend/src/components/VoiceOrbDock.tsx:241-249, views/PitWallView.tsx:543-551, views/FocusModeView.tsx:285-295).
- o Modo Foco espera "thinking", que ninguém emite (FocusModeView.tsx:289).
- a mensagem "Erro no microfone: ..." não entra no payload (src/ui/web_bridge.py:651).
- last_heard só aparece durante a gravação do Push-to-Talk, mostrando a frase anterior (VoiceOrbDock.tsx:269-270).
- a dica é sempre "Diga “Apex” ou segure seu PTT", seja qual for o modo, o atalho ou a palavra de chamada (VoiceOrbDock.tsx:274, PitWallView.tsx:568).
- All-in-One e painel do celular não mostram voz nem feed (AllInOneDashboardView.tsx, CompanionDashView.tsx).
- perda de conexão com o app é "RECONECTANDO" em 9 px, e Foco e All-in-One nem recebem wsConnected (TopBar.tsx:84-91).

Regras propostas:
- um estado por fase, com texto em português, igual em todas as telas e no overlay.
- microfone com erro aparece como erro, com o que fazer.
- a última frase ouvida aparece depois de transcrita, junto da resposta.
- a dica segue o modo de ativação, o atalho gravado e a palavra de chamada configurada.
- dado congelado por perda de conexão fica marcado como antigo.

Cuidados:
- decisão projeto/fluxo-estado-na-tela: campo novo entra em web_bridge.py, em src/obs/overlay_server.py, em apply_bridge_messages_to_state e em frontend/src/types/telemetry.ts.
