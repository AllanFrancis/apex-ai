**Programa:** engenheiro-humanizado
**Ordem:** 4

O que é: o engenheiro sempre dá um retorno curto quando o piloto fala e nada acontece, e o Auto-Fuel diz o que marcou.

Pedido do usuário (31/12/2026): "sugestões de melhorias na comunicação da VOZ do engenheiro, que seja uma fala mais humanizada e fluida. pode colocar girias (sem ofensas) e melhorias em todo o sistema. tanto nas informações mostradas como na usabilidade." Aprovou a lista de 14 SPECs. Exemplos aprovados: "Não peguei, repete?" e "Tô sem IA agora, mas box e combustível seguem comigo."

Áreas: voz, ia, box. Porte provável: M.

Hoje (visto no código):
- sem simulador, comando de voz e Push-to-Talk retornam sem falar (src/main.py:874-876, :881-883).
- transcrição vazia ou sem palavra de chamada volta ao repouso sem aviso (src/audio/voice_listener.py:617, :686-690, :709-710).
- falha dos provedores de IA só vai para o log (src/ai/strategist.py:954-955, :993-994); a fala de IA indisponível manda abrir Configurações no meio da corrida e sai até quando não há chave cadastrada (:1479, :1000-1002).
- chamar só "Apex" não tem resposta falada; "Sim, piloto? Pode falar o comando..." é só texto de status (voice_listener.py:597, :609).
- na entrada do pit o Auto-Fuel toca "Configuração de box confirmada." sem dizer os litros (src/actions/auto_fuel.py:215-217, src/actions/pit_controller.py:227); o valor só vai para o feed (src/main.py:1694).
- "Confirmado: áudio silenciado." é enviado depois de zerar o volume (suposição do levantamento: o piloto não ouve).
- "Deu erro no pedido e parei nele. Confira o que ficou marcado." não diz o que ficou marcado (strategist.py:1046).

Regras propostas:
- fala curta para: não entendi, simulador desconectado no Push-to-Talk, IA fora do ar (dizendo que box e combustível seguem funcionando) e erro no meio de um pedido (dizendo o que ficou marcado).
- chamar só a palavra de chamada responde "Fala, piloto" ou um bipe curto.
- o Auto-Fuel fala os litros marcados.

Cuidados:
- regra voz/surdo-sem-simulador: sem sessão o microfone é descartado; o retorno vale para o aperto do Push-to-Talk, não para escuta contínua.
- regra voz/chamada-durante-a-fala e a armadilha alucinacao-no-silencio: não responder a eco nem a ruído.
- respeitar o cooldown para não virar tagarelice; ver alertas/cooldown-global.
