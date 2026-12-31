**Programa:** engenheiro-humanizado
**Ordem:** 14

O que é: a Ajuda ensina só o que o app faz, as demonstrações tocam a frase real, e dois defeitos achados no levantamento são corrigidos.

Pedido do usuário (31/12/2026): "sugestões de melhorias na comunicação da VOZ do engenheiro, que seja uma fala mais humanizada e fluida. pode colocar girias (sem ofensas) e melhorias em todo o sistema. tanto nas informações mostradas como na usabilidade." Aprovou a lista de 14 SPECs.

Áreas: interface, box, ia. Porte provável: M.

Hoje (visto no código; CR = src/actions/command_router.py, ST = src/ai/strategist.py, HV = frontend/src/views/HelpView.tsx, HD = src/ui/desktop/help_dialog.py). Tudo abaixo veio de leitura das regras, sem executar: conferir com teste antes de mudar.
- "abrir tela de pneus" (HV:387): não há aba de pneus (CR:49) nem regra (CR:744-813), e a lista da IA também não a tem (ST:151).
- "quero entrar no box e apenas abastecer 50 litros" (HD:660-662) promete macro de chat; o roteador só gera macro com "avisa" ou "chat" (CR:823) e o prompt proíbe o envio automático (ST:127).
- "pneu de chuva + fast repair" (HV:381): sem verbo, a regra de composto não dispara (CR:957-960, :992-1015); só o reparo seria marcado.
- "Apex, quanto combustível até o fim?" (HV:485) responde tanque e autonomia (CR:2228), não se chega ao fim (CR:2193-2202).
- "quanto falta de combustível?" (HD:905) não está na lista local (CR:2228-2238).
- "A resposta exata do engenheiro" (HV:372) difere do real em Rejoin, combustível baixo, chuva com reparo e box exclusivo (src/ui/web_bridge.py:50-128 contra src/rules/engine.py:43, :327 e CR:1808).
- as duas Ajudas se contradizem: interromper a fala (HV:384 contra HD:906; o código aceita, src/audio/voice_listener.py:586-598), 9 ou 11 overlays (HD:601), só Gemini (HD:226, :617-620, :753), 3 vozes citadas de 8 (HV:452, :480).
- aceito e não ensinado: "esquece", "repete", "o que tem no box?", "tenho reparo rápido?", pressão, balanço de freio, "todos os overlays", "voz feminina", "tira do mudo", litros em galões.
- defeito: "diferença pro carro da frente" está na lista de gap (CR:2327-2330), mas "diferenca" está na lista de bloqueio (CR:406), checada antes (CR:2005); a pergunta nunca é respondida localmente.
- defeito: o overlay "Delta Frente & Trás" (gap_rivals) falta na lista do prompt (ST:130, :157) e na mensagem de overlay não encontrado (CR:1780); por comando local funciona (CR:1199-1204).

Regras propostas:
- todo comando de exemplo da Ajuda é atendido como a Ajuda descreve, com teste que percorre os exemplos.
- a demonstração usa o mesmo texto que o engenheiro fala, lido da mesma fonte.
- a Ajuda antiga (PySide) repete a nova ou aponta para ela.
- os comandos aceitos e não ensinados entram na Ajuda.
- "diferença pro carro da frente" é respondida localmente; gap_rivals entra nas duas listas.

Cuidados:
- convém vir por último: as demandas de voz mudam as frases que a Ajuda cita.
- armadilha voz/ajuda-usa-critical: os exemplos entram na fila como CRITICAL.
- armadilha projeto/listas-gemeas para a lista de overlays no prompt.
