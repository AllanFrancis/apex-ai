**Programa:** engenheiro-humanizado
**Ordem:** 8

O que é: quem abre o app pela primeira vez passa por um assistente de microfone, Push-to-Talk, voz e chave de IA, e as configurações ganham teste de microfone e de voz.

Pedido do usuário (31/12/2026): "sugestões de melhorias na comunicação da VOZ do engenheiro, que seja uma fala mais humanizada e fluida. pode colocar girias (sem ofensas) e melhorias em todo o sistema. tanto nas informações mostradas como na usabilidade." Aprovou a lista de 14 SPECs.

Áreas: interface, voz. Porte provável: M.

Hoje (visto no código):
- os padrões de fábrica abrem o vídeo da v2, o tour "Novidades da v2" e o convite do Discord; nenhum passo configura microfone, Push-to-Talk, voz ou chave (frontend/src/App.tsx:121-130, components/WhatsNewTourModal.tsx:13-80).
- o "Checklist de Primeiro Uso" está na 5ª seção da Ajuda (HelpView.tsx:478).
- o tour diz que a voz padrão é Antônio (WhatsNewTourModal.tsx:51); o padrão é Faber (config/settings.default.yaml, piper_voice).
- não há medidor de nível nem "fale algo e veja o que entendi"; ouvir a voz só trocando de voz ou na Ajuda (SettingsView.tsx:846-1127, HelpView.tsx:317).
- "Sensibilidade (0.015)" é o volume mínimo para captar: subir deixa menos sensível (SettingsView.tsx:919, src/audio/voice_listener.py:429). O diálogo antigo avisava "menor = mais sensível" (src/ui/desktop/settings_dialog.py:235).

Regras propostas:
- assistente no primeiro uso, que pode ser pulado e reaberto pela Ajuda: escolher microfone com medidor, gravar o Push-to-Talk, ouvir a voz, colar a chave de IA (opcional) e fazer um pedido de teste.
- nas configurações: medidor de nível, botão "testar voz" e "fale algo" que mostra a transcrição.
- o controle de sensibilidade passa a subir quando fica mais sensível, convertendo o valor já salvo.

Cuidados:
- regra voz/surdo-sem-simulador: hoje o microfone é descartado sem sessão; o teste precisa de exceção explícita.
- regra projeto/funciona-sem-ia: a chave é opcional e o assistente diz o que funciona sem ela.
- o assistente não baixa modelo de voz sem o usuário pedir (voz/troca-de-voz-na-pista).
