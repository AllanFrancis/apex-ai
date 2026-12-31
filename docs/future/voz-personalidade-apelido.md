**Programa:** engenheiro-humanizado
**Ordem:** 2

O que é: o piloto escolhe o estilo do engenheiro ("Sério", "Parceiro" ou "Resenha"), e o engenheiro passa a chamá-lo pelo primeiro nome que vem do iRacing. Vale para as frases fixas, para o prompt da IA e para a instrução de estilo da voz Gemini.

Pedido do usuário (31/12/2026): "sugestões de melhorias na comunicação da VOZ do engenheiro, que seja uma fala mais humanizada e fluida. pode colocar girias (sem ofensas) e melhorias em todo o sistema. tanto nas informações mostradas como na usabilidade." Aprovou a lista de 14 SPECs. O estilo "Parceiro" (gíria leve) é o de fábrica, aprovado por ele.

Áreas: voz, ia, alertas, interface. Porte provável: M.

Hoje (visto no código):
- não há campo de apelido nem uso do nome do piloto na fala; o nome existe na telemetria (driver_name, src/telemetry/state.py:189).
- ENGINEER_SYSTEM_PROMPT (src/ai/strategist.py:102-161) pede "natural, amigável" só para conversa geral; não fala de gíria, humor nem apelido.
- DEFAULT_STYLE_INSTRUCTION (src/audio/tts_client.py:208-212) fixa "voz firme, ágil, clara e objetiva".
- tratamento misturado: "você" nas consultas, imperativo nos alertas, "piloto" só em textos parados.

Regras propostas:
- configuração de estilo com três níveis; "Sério" mantém as frases de hoje, "Parceiro" usa gíria leve, "Resenha" é o mais solto. Nenhum usa palavrão ou ofensa.
- o engenheiro chama o piloto pelo primeiro nome que vem do iRacing (driver_name); decisão do usuário em 31/12/2026: "a quem vendo do iracing" (o que vem do iRacing). Não há campo para digitar.
- sem nome na telemetria (app sem sessão, nome vazio), ele diz "piloto" (suposto).
- o nome aparece em parte das falas, não em todas, e nunca em alerta crítico.
- o prompt da IA recebe o estilo e o nome; o limite de 2 frases e 35 palavras continua.

Cuidados:
- configuração nova precisa do padrão em config/settings.default.yaml e do caminho apply_settings_update (projeto, fluxo-configuracao).
- armadilha listas-gemeas: rótulos repetidos em settings_dialog.py e SettingsView.tsx.
- o nome é dado pessoal: não vai para log nem para relatório de erro.
