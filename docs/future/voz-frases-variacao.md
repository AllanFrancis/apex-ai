**Programa:** engenheiro-humanizado
**Ordem:** 1

O que é: os alertas e as confirmações do engenheiro passam a ter 3 ou 4 versões cada, sorteadas sem repetir a última, com gíria leve e sem ofensa. Para o piloto, que hoje ouve sempre a mesma frase e só os números mudam.

Pedido do usuário (31/12/2026): "sugestões de melhorias na comunicação da VOZ do engenheiro, que seja uma fala mais humanizada e fluida. pode colocar girias (sem ofensas)". Aprovou a lista de 14 SPECs e o estilo "Parceiro" de fábrica.

Áreas: alertas, voz. Porte provável: M.

Hoje (visto no código):
- `FIXED_ALERTS` em src/audio/alerts.py:26-159 tem um texto só por alerta; não há `random.choice` nem mecanismo de variação em `src/`.
- Combustível baixo e Rejoin são montados em src/rules/engine.py:43 e :327-339; coach de curvas em src/telemetry/lap_analyzer.py:808-821.

Exemplos aprovados pelo usuário:
- combustível crítico: "Tanque no osso! Box nesta volta."
- rival da frente no box: "O da frente foi pro box. Pista limpa, senta a bota!"
- melhor volta: "Voltaça! Melhor volta sua." / "Aí sim, tá voando!"
- incidente: "Mais um incidente. Segura a onda aí."
- última volta: "Última volta! Traz esse carro pra casa."
- limitador: "Limitador! Tira o pé!"

Regras propostas:
- cada alerta tem lista de versões; a sorteada nunca repete a anterior do mesmo alerta.
- nos críticos a palavra-chave abre a frase ("Box", "Limitador", "Bandeira preta") e a frase fica curta.
- gíria sem palavrão, sem ofensa e sem deboche do piloto.
- as versões seguem o estilo escolhido na demanda voz-personalidade-apelido; sem ela, vale o estilo "Parceiro".

Cuidados:
- armadilha alertas/wav-em-cache-vence-o-texto: um .wav em cache/audio toca no lugar do texto; texto alternativo força síntese na hora (src/audio/player.py:312-357). Decidir: sintetizar as versões na hora ou gravar cache por versão.
- as demonstrações da Ajuda citam frases exatas (src/ui/web_bridge.py:50-128, frontend/src/views/HelpView.tsx:34-50).
- testes que comparam o texto do alerta precisam aceitar qualquer versão da lista.
- fora: spotter por voz ("carro ao lado"), desfeito pelo usuário em 30/12/2026 (alertas, já rejeitado).
