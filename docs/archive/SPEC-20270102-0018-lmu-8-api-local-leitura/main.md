# SPEC-20270102-0018-lmu-8-api-local-leitura: Lmu 8 api local leitura

**Porte:** M | **Áreas:** telemetria, box, ia, overlays, interface, projeto | **Branch:** spec/lmu-8-api-local-leitura | **Base:** main
**Programa:** suporte-ao-lmu
**Ordem:** 8
**Depende de:** lmu-7-ajuda-instalador-textos

## Pedido

> O que é: no LMU, o app passa a ler da API HTTP local do próprio jogo o que a memória compartilhada não traz (plano de box marcado, tempo estimado de parada, consumo de energia por volta, condição do carro e previsão do tempo), só leitura e só se ficar provado que isso não toca os servidores online do jogo.
>
> Pedido do usuário (01/01/2027): "Sobre a pergunta 1, vamos pensar sim e ler api local, desde que isso não cause nenhum problema na conta."
>
> Áreas: box, ia, overlays, interface, projeto. Porte provável: M.
>
> Contexto do programa e fontes: docs/programs/suporte-ao-lmu.md.
>
> O que se sabe (apurado em 01/01/2027):
> - a API é a WebUI do próprio jogo: "WebUI port": 6397 e "WebUI bind": "127.0.0.1" no Settings.JSON do jogo (conferido). Não faz parte do SDK e não tem documentação pública.
> - a Studio 397 declarou em 04/11/2026: "LMU does not have a public API" e "we have implemented automatic rate limiting and IP banning for out of normal requests." O texto trata de ferramentas que usam o login ou o token do jogador para ler ranking e resultados dos servidores; não cita telemetria local nem localhost (conferido na página oficial).
> - não confirmado: se algum endereço local, ao ser chamado, faz o jogo consultar os servidores online com a identidade do jogador. Esse é o único caminho pelo qual uma leitura local viraria problema de conta.
> - TinyPedal, CrewChief e Simulator Controller leem estes endereços (visto no código deles): /rest/garage/PitMenu/receivePitMenu, /rest/strategy/pitstop-estimate, /rest/strategy/usage, /rest/sessions/weather, /rest/garage/UIScreen/RepairAndRefuel, /rest/garage/UIScreen/DriverHandOffStintEnd, /rest/garage/getVehicleCondition.
> - relatos de terceiros, não testados: a API já mudou de endereço (junho de 2025) e passou a exigir outro tratamento de localhost (v1.3.3); garage/Pitstop/getPitstopTimes e garage/getVehicleCondition já derrubaram o jogo; ler RepairAndRefuel com frequência faz o menu de box piscar; as respostas vêm como text/plain sem charset; o TinyPedal não consulta mais rápido que 200 ms.
> - o menu de box lido vem como lista de itens com nome, valor atual e opções; categorias vistas: DAMAGE, DRIVER, VIRTUAL ENERGY, FUEL RATIO, FUEL, TIRES, pneu e pressão por roda.
>
> Regras propostas:
> - lista fechada de endereços, só da sessão local: plano de box, estimativa de parada, consumo por volta, condição do carro, previsão do tempo. Nunca perfil, ranking, resultados, multiplayer ou classificação online.
> - só GET. Nenhum POST, PUT ou DELETE.
> - no máximo uma consulta por segundo, e só com o carro na pista ou quando o piloto perguntar.
> - cada endereço só entra na lista depois de uma conferência manual com o jogo aberto: chamado repetidas vezes, o jogo não abre conexão nova com a internet. Endereço que gerar tráfego externo fica de fora. A conferência é registrada com specctl prove.
> - resposta 403 ou 429, ou erro repetido, desliga a leitura até o fim da sessão e avisa na tela.
> - uma chave no grupo do LMU liga e desliga a leitura; a porta vem de configuração, com 6397 de padrão.
> - sem a API, o app segue funcionando só com a memória compartilhada; o plano de box e a estimativa de parada simplesmente não aparecem.
> - com a API, o LMU passa a declarar a capacidade de plano de box: o cartão de box, a fala do plano e o contexto da IA mostram o que está marcado.
> - projeto/so-sdk-oficial ganha a redação: no LMU, leitura também pela lista fechada da API local do jogo; nenhum comando.
>
> Como se prova:
> - cliente HTTP injetável, testado com respostas gravadas em arquivo; nenhum teste fala com localhost:6397 (o conftest bloqueia desde a fase 3).
> - teste de que só endereços da lista e só GET saem do cliente.
> - teste do desligamento por 403, 429 e erro repetido.
> - conferência manual de tráfego por endereço, registrada.
> - sessão real: o plano falado bate com o menu do jogo.
>
> Cuidados:
> - a condição do usuário é a conta dele não sofrer nada. Se a conferência de tráfego reprovar os endereços úteis, a fase não sai e o LMU fica só com o SDK oficial.
> - alterar o menu de box (POST em /rest/garage/PitMenu/loadPitMenu) e enviar chat (/rest/chat/) NÃO foram aprovados. Só com novo ok do usuário, em outra SPEC.
> - não copiar código do Simulator Controller (CC BY-NC-SA); o CrewChief é MIT.
> - endereços que já derrubaram o jogo ficam fora da lista até prova em contrário.

## Contrato

- [x] nova telemetria/lmu-api-local: Com a leitura ligada, o LMU conectado e o carro na pista, o app consulta a API local do jogo em 127.0.0.1, só com GET, sem seguir redirecionamento, fora do ciclo de telemetria, no máximo uma vez por segundo e só em quatro endereços: plano de box (a cada 3 s), estimativa de parada (5 s), consumo por volta e previsão do tempo (30 s) (suposto: os intervalos). Plano com mais de 10 s some (suposto). Resposta 403 ou 429, ou 3 falhas seguidas (sem resposta, outro código, conteúdo que não se entende ou acima de 2 MB) (suposto), desligam a leitura até a sessão acabar e viram aviso de sistema; o resto segue pela memória compartilhada.
- [x] nova telemetria/lmu-api-dados: Da API local o app usa só o do próprio piloto: energia, litros, taxa de combustível, pneu por roda, reparo e troca de freios marcados no box, o tempo estimado de parada, a previsão da sessão atual em cinco momentos (0, 25, 50, 75 e 100% dela) e o consumo por volta, que só entra enquanto o app não tem média medida nesta sessão, pelas 5 últimas quedas sem parada no box (suposto). Nome de outro piloto não sai do leitor.
- [x] nova interface/lmu-api-local-chave: O grupo Le Mans Ultimate das Configurações tem a chave "Ler o plano de box do jogo", desligada de fábrica (suposto: a conferência de tráfego foi feita só em treino offline), e a porta, 6397 de fábrica e inteira de 1 a 65535; ligar e desligar vale na hora, e valor de outro tipo é recusado sem gravar nada.
- [x] nova box/lmu-plano-lido: Com o plano lido, perguntar o que está marcado no box no LMU responde energia, litros ou taxa de combustível, pneus, reparo e freios marcados e o tempo estimado de parada; o mesmo aparece no cartão Plano de Box do Modo Foco, no do overlay Legenda do Rádio (nativo e OBS) e no resumo do Pit Wall. Sem o plano, a resposta continua sendo que não dá para ver, e nenhum cartão aparece. Pedir para marcar algo continua recusado com fala.
- [x] nova ia/lmu-previsao-do-tempo: Com a previsão lida, "vai chover?" e as outras perguntas de clima sem IA dizem, além da pista agora, a maior chance de chuva do que falta da sessão e em que momento dela; sem previsão, a resposta é a de sempre.
- [x] muda ia/contexto-por-jogo: O contexto da IA omite, sem enviar nulo, as chaves que o jogo não tem; no LMU saem iRating, licença, SOF, país, sessão oficial, incidentes, reparo rápido, limite do box, pressão fria, tempo de reparo e a nota da SDK, e entram o nome do jogo, energia virtual, piloto ao volante, etapa da amarela geral, limites de pista e punições, dano, composto, desgaste e temperatura por roda e o conselho de box; o plano de box marcado e a previsão do tempo entram só quando foram lidos da API local. O do iRacing é igual ao de antes, sem o nome do jogo
- [x] muda projeto/so-sdk-oficial: O app só usa a interface oficial de cada jogo. No iRacing, lê a memória compartilhada e envia `PitCommand` e `ChatCommand`; a única entrada simulada é a digitação do chat livre, com o jogo em foco. No Le Mans Ultimate, lê `LMU_Data` e, se o piloto ligar, a lista fechada de quatro endereços da API local do jogo, só com GET; não envia comando nenhum. Nos dois: nada de memória privada do processo, DLL injetada, plugin de terceiros ou controle de pilotagem.
- [x] entrega trafego-por-endereco: cada endereço da lista foi chamado com o jogo aberto e não fez o jogo procurar a internet | manual: registrar o tráfego do jogo pelo Windows, alternando fases parado e chamando
- [x] entrega plano-bate-com-o-jogo: o plano falado pelo Apex é o do menu de box | manual: com o LMU aberto e a leitura ligada, perguntar "o que está marcado no box" e comparar com o menu

## Memória

- telemetria decisão lmu-api-desligada-de-fabrica: a leitura da API local do LMU nasce desligada, porque o tráfego do jogo com a internet só foi medido em treino offline; quem não ligar a chave fica sem plano de box nem previsão
- telemetria rejeitado lmu-api-condicao-do-carro: getVehicleCondition e getPitstopTimes ficam fora da lista, porque há relatos de que já derrubaram o jogo
- telemetria armadilha lmu-trafego-de-rotina: o LMU troca dados com os servidores dele mesmo parado; medir o efeito de um endereço pede fases alternadas, com e sem chamada, e não uma medição só
- telemetria armadilha lmu-menu-idioma-misto: no menu de box da API o nome da linha vem em inglês e o texto da opção vem no idioma do jogo; casar pela linha e pela posição, nunca pelo texto da opção
- ia decisão lmu-previsao-ponto-passado: o último ponto da previsão que já passou continua contando, porque não se confirmou se a chuva dele acaba antes do ponto seguinte; a fala pode citar uma chance que já diminuiu
- overlays armadilha cartao-aberto-sem-capacidade: a capacidade pit.plan do LMU muda durante a sessão; conferir só ao abrir o cartão deixava o do iRacing aparecer quando o plano sumia
- box rejeitado lmu-marcar-box-pela-api: a mesma API aceita alterar o menu de box, mas o usuário escolheu manter só o conselho

## Fora

- condição do carro (getVehicleCondition) e getPitstopTimes: há relatos de que já derrubaram o jogo.
- alterar o menu de box e enviar chat: não aprovados pelo usuário.
- consumo e energia dos adversários, que a API também traz.
- plano de box no modo simulado do LMU.

## Fechamento

2027-01-02 00:42 · branch spec/lmu-8-api-local-leitura · base 59fe50bf10

- Contrato: 9 de 9 com prova
- Regras que já valiam e ganharam teste: interface/restaurar-padrao-por-secao
- Suíte completa: 3098 testes em 243,5 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: telemetria (+lmu-api-local, +lmu-api-dados, decisão lmu-api-desligada-de-fabrica, rejeitado lmu-api-condicao-do-carro, armadilha lmu-trafego-de-rotina, armadilha lmu-menu-idioma-misto); interface (+lmu-api-local-chave); box (+lmu-plano-lido, rejeitado lmu-marcar-box-pela-api); ia (+lmu-previsao-do-tempo, ~contexto-por-jogo, decisão lmu-previsao-ponto-passado); projeto (~so-sdk-oficial); overlays (armadilha cartao-aberto-sem-capacidade)
- Revisão: 7 achados
  - [importa] src/ui/desktop/extra_overlays.py:980: com o cartão Plano de Box já aberto no overlay nativo, se o plano some (403, 3 falhas, chave desligada, mais de 10 s sem leitura ou volta à garagem), o cartão continua por até 14 s e passa a desenhar o do iRacing (Combustível, Pneus, Para-brisa, Reparo rápido, tudo "não"). O contrato pede nenhum cartão sem o plano; o `supports("pit.plan")` só é conferido ao abrir (linha 617). Confirmado em script: sem pit_menu, `_active_card` segue "pit" e decode_pit_service_plan é chamado. O OBS não tem o problema. → corrigido em src/ui/desktop/extra_overlays.py
  - [importa] frontend/src/views/SettingsView.tsx:1102: a seção nova "Plano de box e previsão do tempo" não tem "Restaurar padrão", e o botão de Alertas, na mesma aba, não cobre `local_api` (settingsSections.ts:120). Quem trocar a porta e não lembrar de 6397 não tem como voltar. Quebra interface/restaurar-padrao-por-secao ("cada seção"); a armadilha secao-nova-na-lista-de-restaurar manda pôr o campo em SECTION_DEFAULT_FIELDS e em _DEFAULT_FIELDS (alert_catalog.py). → corrigido em frontend/src/config/settingsSections.ts
  - [importa] src/actions/spoken.py:163: o ponto da previsão sai da conta assim que passa. Com 26% da sessão e chuva 0/80/0/0/0, a resposta é "Sem chuva na previsão até o fim da sessão", logo depois do ponto de 80% (confirmado em script). Se cada ponto vale até o seguinte (não confirmado no jogo), o trecho de 25 a 50% ainda faz parte do que falta. O teste atual fixa esse comportamento; confira o sentido dos pontos ou mantenha o último ponto já passado. → corrigido em src/actions/spoken.py
  - [menor] src/actions/spoken.py:163: sessão sem fim por tempo (mEndET fora da faixa, como corrida por voltas) deixa session_elapsed_pct em None, e entram todos os pontos, até os passados: na última volta a fala pode ser "até 90 por cento de chance de chuva, no começo da sessão". O contrato pede só o que falta. → corrigido em src/telemetry/lmu_client.py
  - [menor] src/ui/desktop/extra_overlays.py:1014 e src/obs/overlay_server.py:1610: o corte em 6 linhas esconde a última. Energia, taxa, dois compostos, reparo e freios somam 7 com a parada, e o tempo estimado some do cartão nativo e do OBS, embora apareça na fala e no Modo Foco. → corrigido em src/obs/overlay_server.py
  - [menor] src/telemetry/state.py:600: o plano vai para a IA com nulos (`energy_pct: null` no carro sem energia virtual, `fuel_l: null` no que usa energia). O prompt manda tratar null como dado indisponível, então a IA pode dizer que não tem a energia de um carro que não a usa. ia/contexto-por-jogo pede omitir em vez de enviar nulo. → corrigido em src/telemetry/state.py
  - [menor] src/telemetry/lmu_local_api.py:289: o except não cobre RecursionError (JSON aninhado demais) nem OverflowError (inteiro gigante em `total`). A thread morre, a falha não conta e o próximo ciclo cria outra: com todas as respostas aninhadas assim, o script fez 9 pedidos com 0 falhas e sem desligar. O contrato conta "conteúdo que não se entende" como falha. → corrigido em src/telemetry/lmu_local_api.py
- Conferido à mão, trafego-por-endereco: 02/01/2027, treino offline, registro de rede do Windows filtrado pelo processo do jogo: previsão do tempo 9 chamadas e nenhum tráfego externo; estimativa de parada 9 chamadas e 29 bytes sem conexão nova; plano de box 24 chamadas e consumo por volta 15, em fases alternadas com o jogo parado, e as trocas vistas repetem as que o jogo faz sozinho, com os mesmos servidores e tamanhos. Não medido em sessão online.
- Conferido à mão, plano-bate-com-o-jogo: o usuário conferiu com o LMU aberto, em 02/01/2027, e respondeu: "o plano bateu com o menu"
