**Programa:** suporte-ao-lmu
**Ordem:** 8
**Depende de:** lmu-7-ajuda-instalador-textos

O que é: no LMU, o app passa a ler da API HTTP local do próprio jogo o que a memória compartilhada não traz (plano de box marcado, tempo estimado de parada, consumo de energia por volta, condição do carro e previsão do tempo), só leitura e só se ficar provado que isso não toca os servidores online do jogo.

Pedido do usuário (01/01/2027): "Sobre a pergunta 1, vamos pensar sim e ler api local, desde que isso não cause nenhum problema na conta."

Áreas: box, ia, overlays, interface, projeto. Porte provável: M.

Contexto do programa e fontes: docs/programs/suporte-ao-lmu.md.

O que se sabe (apurado em 01/01/2027):
- a API é a WebUI do próprio jogo: "WebUI port": 6397 e "WebUI bind": "127.0.0.1" no Settings.JSON do jogo (conferido). Não faz parte do SDK e não tem documentação pública.
- a Studio 397 declarou em 04/11/2026: "LMU does not have a public API" e "we have implemented automatic rate limiting and IP banning for out of normal requests." O texto trata de ferramentas que usam o login ou o token do jogador para ler ranking e resultados dos servidores; não cita telemetria local nem localhost (conferido na página oficial).
- não confirmado: se algum endereço local, ao ser chamado, faz o jogo consultar os servidores online com a identidade do jogador. Esse é o único caminho pelo qual uma leitura local viraria problema de conta.
- TinyPedal, CrewChief e Simulator Controller leem estes endereços (visto no código deles): /rest/garage/PitMenu/receivePitMenu, /rest/strategy/pitstop-estimate, /rest/strategy/usage, /rest/sessions/weather, /rest/garage/UIScreen/RepairAndRefuel, /rest/garage/UIScreen/DriverHandOffStintEnd, /rest/garage/getVehicleCondition.
- relatos de terceiros, não testados: a API já mudou de endereço (junho de 2025) e passou a exigir outro tratamento de localhost (v1.3.3); garage/Pitstop/getPitstopTimes e garage/getVehicleCondition já derrubaram o jogo; ler RepairAndRefuel com frequência faz o menu de box piscar; as respostas vêm como text/plain sem charset; o TinyPedal não consulta mais rápido que 200 ms.
- o menu de box lido vem como lista de itens com nome, valor atual e opções; categorias vistas: DAMAGE, DRIVER, VIRTUAL ENERGY, FUEL RATIO, FUEL, TIRES, pneu e pressão por roda.

Regras propostas:
- lista fechada de endereços, só da sessão local: plano de box, estimativa de parada, consumo por volta, condição do carro, previsão do tempo. Nunca perfil, ranking, resultados, multiplayer ou classificação online.
- só GET. Nenhum POST, PUT ou DELETE.
- no máximo uma consulta por segundo, e só com o carro na pista ou quando o piloto perguntar.
- cada endereço só entra na lista depois de uma conferência manual com o jogo aberto: chamado repetidas vezes, o jogo não abre conexão nova com a internet. Endereço que gerar tráfego externo fica de fora. A conferência é registrada com specctl prove.
- resposta 403 ou 429, ou erro repetido, desliga a leitura até o fim da sessão e avisa na tela.
- uma chave no grupo do LMU liga e desliga a leitura; a porta vem de configuração, com 6397 de padrão.
- sem a API, o app segue funcionando só com a memória compartilhada; o plano de box e a estimativa de parada simplesmente não aparecem.
- com a API, o LMU passa a declarar a capacidade de plano de box: o cartão de box, a fala do plano e o contexto da IA mostram o que está marcado.
- projeto/so-sdk-oficial ganha a redação: no LMU, leitura também pela lista fechada da API local do jogo; nenhum comando.

Como se prova:
- cliente HTTP injetável, testado com respostas gravadas em arquivo; nenhum teste fala com localhost:6397 (o conftest bloqueia desde a fase 3).
- teste de que só endereços da lista e só GET saem do cliente.
- teste do desligamento por 403, 429 e erro repetido.
- conferência manual de tráfego por endereço, registrada.
- sessão real: o plano falado bate com o menu do jogo.

Cuidados:
- a condição do usuário é a conta dele não sofrer nada. Se a conferência de tráfego reprovar os endereços úteis, a fase não sai e o LMU fica só com o SDK oficial.
- alterar o menu de box (POST em /rest/garage/PitMenu/loadPitMenu) e enviar chat (/rest/chat/) NÃO foram aprovados. Só com novo ok do usuário, em outra SPEC.
- não copiar código do Simulator Controller (CC BY-NC-SA); o CrewChief é MIT.
- endereços que já derrubaram o jogo ficam fora da lista até prova em contrário.
