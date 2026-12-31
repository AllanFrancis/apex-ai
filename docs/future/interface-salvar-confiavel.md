**Programa:** engenheiro-humanizado
**Ordem:** 7

O que é: salvar configurações só diz que salvou quando salvou, mostra o que está pendente e avisa quando a rede falha.

Pedido do usuário (31/12/2026): "sugestões de melhorias na comunicação da VOZ do engenheiro, que seja uma fala mais humanizada e fluida. pode colocar girias (sem ofensas) e melhorias em todo o sistema. tanto nas informações mostradas como na usabilidade." Aprovou a lista de 14 SPECs.

Áreas: interface. Porte provável: P ou M.

Hoje (visto no código):
- "Configurações salvas e aplicadas ao vivo." aparece sem checar res.ok nem ok:false, e as chaves de IA recém-digitadas são apagadas; falha de rede não tem catch (frontend/src/views/SettingsView.tsx:386-402, hooks/useApexBridge.ts:133-140).
- o texto "Todas as mudanças são salvas e aplicadas imediatamente sem reiniciar." (:414) fica ao lado do botão "Salvar e Aplicar" (:427). Salvam na hora: tema, fonte, economia, Push-to-Talk, rede e celular. Exigem o botão: microfone, voz, volume, alertas, Auto-Fuel, OBS e chaves.
- não há indicador de alteração pendente, e trocar de aba descarta o rascunho (App.tsx, renderização por activeTab).
- a carga inicial que falha fica em "Carregando configurações..." para sempre (SettingsView.tsx:251-263, :279-283).
- também calados: erro ao listar corridas e ao gerar debriefing (TelemetryView.tsx:22-28, :46-61), áudio da Ajuda (HelpView.tsx:122-131), botão "Colar" da chave (AIProvidersCard.tsx:193), e "Não foi possível resetar agora." em verde (OverlaysObsView.tsx:51-56, :128).

Regras propostas:
- sucesso só com resposta positiva do servidor; recusa mostra o motivo e mantém o que foi digitado.
- um comportamento só: ou tudo salva na hora, ou tudo pelo botão com marca de pendente e aviso ao sair da tela (decidir na abertura; o mais simples é tudo na hora).
- toda chamada que falha mostra mensagem e como tentar de novo.

Cuidados:
- regra projeto/chave-so-no-env: a chave continua indo só para o .env e mascarada na tela.
