**Programa:** engenheiro-humanizado
**Ordem:** 10

O que é: as telas falam português de piloto, sem sigla solta, e a mesma grandeza aparece com o mesmo valor e o mesmo formato em todas.

Pedido do usuário (31/12/2026): "sugestões de melhorias na comunicação da VOZ do engenheiro, que seja uma fala mais humanizada e fluida. pode colocar girias (sem ofensas) e melhorias em todo o sistema. tanto nas informações mostradas como na usabilidade." Aprovou a lista de 14 SPECs.

Áreas: interface, telemetria. Porte provável: M.

Hoje (visto em frontend/src):
- Pit Wall: "Sai #2", "Esq #3", "Dir #4", "Desc #5", "Obrig #6", "Comb.", "Diant.", sem tooltip; "FR" é Fast Repair no botão (:696) e dianteiro direito no painel (:295) (views/PitWallView.tsx:28-33, :661-716).
- o botão vermelho "Box" só envia a macro de chat nº 1, igual ao "Box #1" (PitWallView.tsx:675-685, src/ui/web_bridge.py:992-994).
- pneus "FL/FR/RL/RR" (PitWallView.tsx:269-302, FocusModeView.tsx:510-522, CompanionDashView.tsx:398-401, AllInOneDashboardView.tsx:1305-1308).
- "L12" é volta na tabela e "L" é litro nos painéis; volta também é "V12", "4.2v" e "3 voltas"; pneu seco genérico desenhado como "S", igual ao macio (components/StandingsTable.tsx:62, :178, :180; TopBar.tsx:105).
- "MOCK" e "execute em modo Mock" para o usuário final (TopBar.tsx:67, :96; PitWallView.tsx:569; AllInOneDashboardView.tsx:725; HelpView.tsx:485).
- Telemetria: "online official", "online unofficial", "PB", "Consistência σ", "KPIs", "P:", "R:", "ms"; não há filtro para online não oficial (views/TelemetryView.tsx:96-100, :139, :342-348).
- "--" sem explicação em autonomia, margem, média e delta (PitWallView.tsx:219-240, :326, :419-448).
- botões de box ativos sem simulador, com resposta ok:true e só uma linha no feed (PitWallView.tsx:661-716, web_bridge.py:952).
- desgaste de pneu: Pit Wall e All-in-One usam a estimativa; Foco e celular só a última leitura do box ou "--%" (FocusModeView.tsx:510-522, CompanionDashView.tsx:33, :61).
- margem de combustível: margin_laps no Pit Wall (:438) e fuel_margin_laps no All-in-One (:1341); fora de corrida seguem regras diferentes (src/telemetry/state.py:738-745).
- vento com 0 ou 1 casa, temperatura "Pista / Ar" numa tela e Ar primeiro em outra, "bar" ou "b", gap com 1 ou 2 casas, decimal com ponto (PitWallView.tsx:818, :834; AllInOneDashboardView.tsx:81-82, :958, :1002).

Regras propostas:
- rótulo por extenso ou com tooltip; pneus como DE, DD, TE, TD; "modo demonstração" no lugar de Mock.
- o botão "Box" diz o que faz, ou passa a marcar a parada (decidir com o usuário na abertura).
- uma função de formato por grandeza, usada por todas as telas, com vírgula decimal.
- "--" vem com o motivo ("complete uma volta").
- botão que não pode agir fica desabilitado com o motivo.
- todas as telas leem o mesmo campo para desgaste e para margem.

Cuidados:
- regra alertas/desgaste-estimado: é estimativa e a tela continua dizendo isso.
- decisão projeto/fluxo-estado-na-tela para campo novo no celular e no Foco.
