**Programa:** engenheiro-humanizado
**Ordem:** 3

O que é: as confirmações e as respostas locais (sem IA) deixam de soar como sistema: frases curtas, em português de piloto, com número arredondado e concordância certa.

Pedido do usuário (31/12/2026): "sugestões de melhorias na comunicação da VOZ do engenheiro, que seja uma fala mais humanizada e fluida. pode colocar girias (sem ofensas) e melhorias em todo o sistema. tanto nas informações mostradas como na usabilidade." Aprovou a lista de 14 SPECs. Exemplo aprovado: "Fechado: 40 litros e quatro pneus." / "Tá na mão: ..." no lugar de "Confirmado: 40 litros de combustível, troca dos quatro pneus."

Áreas: box, ia, voz. Porte provável: M.

Hoje (visto em src/actions/command_router.py, salvo indicação):
- quase tudo é "Confirmado: " + itens + "." (:1830; src/ai/strategist.py:1051).
- termos de sistema falados: "composto selecionado: pneu de chuva (Wet)", "troca de pneus RF", "ainda não reportada pela SDK" (:2480, :2486), "Chat em cooldown" (:519), "Alertas de motor: temp_agua_alta." (:2152), "velocidade de fala ajustada para 1.33x" (src/main.py:515, :529), "Incidentes: 4/17" (:2160).
- sem singular: "1 incidentes" (:2441), "faltam 1 voltas" (:2295), "1 minutos" (:2300), "1 voltas neste stint" (:2466).
- concordância: "barra de delta ativado", "mapa da pista ocultado" (ramo set_overlay).
- longas demais: lista das 8 vozes (:2097-2099), dos 10 overlays (:1780), voz não baixada (src/main.py:585-586), estado do carro (:2150-2165).
- sem IA, o tempo de volta sai cru "1:30.512" e pneus "(~65%)" (src/ai/strategist.py:1434, :1452-1455).
- normalize_ptbr_for_tts (src/audio/tts_client.py:543) não trata "P5", "/", "~", "%", "x", "LF".
- a mesma situação com dois textos: :1590 e :1615; :2054 e strategist.py:1290.

Regras propostas:
- resposta local com no máximo 2 frases, como a da IA.
- rodas por extenso ("dianteiro direito"), "pneu de chuva" e "pneu de pista seca", sem sigla nem parêntese.
- singular e gênero corretos; combustível e voltas sem casa decimal quando acima de 10.
- nenhum código interno, sigla de programador ou fração com barra na fala.
- mensagem de erro diz o que o piloto pode fazer, com exemplo do pedido certo.

Cuidados:
- decisão projeto/fluxo-comando: o texto que descreve a ação executada decide se o Auto-Fuel pausa; mudar a frase quebra a pausa sem erro. Separar esse sinal do texto antes de mexer.
- as variações de frase vêm da demanda voz-frases-variacao.
