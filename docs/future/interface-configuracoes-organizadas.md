**Programa:** engenheiro-humanizado
**Ordem:** 9

O que é: a tela de Configurações fica na ordem em que o piloto usa, em linguagem de piloto, e os alertas ganham grupo, descrição e exemplo sonoro.

Pedido do usuário (31/12/2026): "sugestões de melhorias na comunicação da VOZ do engenheiro, que seja uma fala mais humanizada e fluida. pode colocar girias (sem ofensas) e melhorias em todo o sistema. tanto nas informações mostradas como na usabilidade." Aprovou a lista de 14 SPECs.

Áreas: interface, alertas. Porte provável: M.

Hoje (visto em frontend/src/views/SettingsView.tsx):
- página única com 9 blocos, sem índice nem busca (:432-1254): Aparência; Desempenho; Companion; IA; Voz e Microfone; Voz do Engenheiro e Áudio; Auto-Fuel; OBS e Janela; Alertas. Não há "restaurar padrão".
- jargão: "Motor STT (Reconhecimento)", "Whisper (Groq Turbo auto / Local offline)", "Google Speech Online (Legacy)", "Palavras Wake Word (vírgula)", "Motor TTS", "Velocidade Edge (ex: +40%)", "Filtro de rádio de equipe (300–3400 Hz + squelch)" (:876-903, :909, :1067-1092, :1125).
- a voz já define o motor (:1039-1041), mas o motor é trocável à parte; as duas velocidades ficam sempre visíveis e a da Edge é texto livre (:1030-1099).
- 18 caixas de alerta soltas, sem dizer quando disparam nem o que o engenheiro fala (:109-128, :1226-1253).
- área de IA com "Multi-Provedor & Failover", "Cooldown", "Base URL local (loopback)", "Variável no .env" (components/AIProvidersCard.tsx:99, :284, :309, :505, :520) e "bloqueados (403) para dispositivos na LAN" (:720).

Regras propostas:
- voz e microfone vêm primeiro; índice lateral ou abas por assunto.
- opções descritas pelo efeito ("funciona sem internet", "mais rápida"), com o termo técnico só em "avançado".
- escolher a voz esconde o que não vale para ela; velocidade num controle só.
- alertas agrupados (combustível, bandeiras, clima, rivais, pilotagem), cada um com quando dispara e botão para ouvir, mais um nível geral de falação (pouco, normal, muito).
- "restaurar padrão" por seção.

Cuidados:
- armadilha alertas/dois-padroes-de-regras e projeto/listas-gemeas: rótulos repetidos em settings_dialog.py e SettingsView.tsx, padrões em DEFAULT_ENABLED_RULES e settings.default.yaml.
- armadilha alertas/regra-desligada-gasta-o-disparo vale para o nível de falação.
- convém vir depois de interface-salvar-confiavel.
