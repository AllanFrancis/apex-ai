# SPEC-20261231-1810-voz-respostas-naturais: Voz respostas naturais

**Porte:** M | **Áreas:** box, ia, voz | **Branch:** spec/voz-respostas-naturais | **Base:** main
**Programa:** engenheiro-humanizado
**Ordem:** 3

## Pedido

> O que é: as confirmações e as respostas locais (sem IA) deixam de soar como sistema: frases curtas, em português de piloto, com número arredondado e concordância certa.
>
> Pedido do usuário (31/12/2026): "sugestões de melhorias na comunicação da VOZ do engenheiro, que seja uma fala mais humanizada e fluida. pode colocar girias (sem ofensas) e melhorias em todo o sistema. tanto nas informações mostradas como na usabilidade." Aprovou a lista de 14 SPECs. Exemplo aprovado: "Fechado: 40 litros e quatro pneus." / "Tá na mão: ..." no lugar de "Confirmado: 40 litros de combustível, troca dos quatro pneus."
>
> Áreas: box, ia, voz. Porte provável: M.
>
> Hoje (visto em src/actions/command_router.py, salvo indicação):
> - quase tudo é "Confirmado: " + itens + "." (:1830; src/ai/strategist.py:1051).
> - termos de sistema falados: "composto selecionado: pneu de chuva (Wet)", "troca de pneus RF", "ainda não reportada pela SDK" (:2480, :2486), "Chat em cooldown" (:519), "Alertas de motor: temp_agua_alta." (:2152), "velocidade de fala ajustada para 1.33x" (src/main.py:515, :529), "Incidentes: 4/17" (:2160).
> - sem singular: "1 incidentes" (:2441), "faltam 1 voltas" (:2295), "1 minutos" (:2300), "1 voltas neste stint" (:2466).
> - concordância: "barra de delta ativado", "mapa da pista ocultado" (ramo set_overlay).
> - longas demais: lista das 8 vozes (:2097-2099), dos 10 overlays (:1780), voz não baixada (src/main.py:585-586), estado do carro (:2150-2165).
> - sem IA, o tempo de volta sai cru "1:30.512" e pneus "(~65%)" (src/ai/strategist.py:1434, :1452-1455).
> - normalize_ptbr_for_tts (src/audio/tts_client.py:543) não trata "P5", "/", "~", "%", "x", "LF".
> - a mesma situação com dois textos: :1590 e :1615; :2054 e strategist.py:1290.
>
> Regras propostas:
> - resposta local com no máximo 2 frases, como a da IA.
> - rodas por extenso ("dianteiro direito"), "pneu de chuva" e "pneu de pista seca", sem sigla nem parêntese.
> - singular e gênero corretos; combustível e voltas sem casa decimal quando acima de 10.
> - nenhum código interno, sigla de programador ou fração com barra na fala.
> - mensagem de erro diz o que o piloto pode fazer, com exemplo do pedido certo.
>
> Cuidados:
> - decisão projeto/fluxo-comando: o texto que descreve a ação executada decide se o Auto-Fuel pausa; mudar a frase quebra a pausa sem erro. Separar esse sinal do texto antes de mexer.
> - as variações de frase vêm da demanda voz-frases-variacao.

## Contrato

- [x] nova box/pausa-do-auto-fuel-por-sinal: O Auto-Fuel pausa quando o comando do piloto, pelo roteador ou pela IA, marcou, manteve ou desmarcou combustível ou limpou o box; quem diz isso é um sinal que a execução devolve junto do resultado (`pauses_auto_fuel`), e o texto falado não decide nada. Pedido de combustível que não marcou nada (sem média, valor inválido) não pausa (suposto)
- [x] nova box/confirmacao-curta: A confirmação do que foi feito, no roteador e na fala factual da IA, é uma frase só: abertura sorteada no `PHRASE_BOOK` sem repetir a última ("Fechado", "Tá na mão" e outras no parceiro, as próprias do resenha, "Confirmado" no sério), dois-pontos e os itens curtos ligados por vírgula e "e", como "Fechado: 40 litros e quatro pneus."; só a abertura muda com o estilo, o resto vale igual nos três (suposto)
- [x] nova box/fala-de-piloto: Resposta local não leva sigla, parêntese, código interno nem fração com barra: rodas por extenso ("pneu dianteiro direito"), "pneu de chuva" e "pneu de pista seca", alerta de motor pelo nome ("temperatura da água alta"), "4 incidentes de 17", velocidade da fala em por cento mais rápida ou mais lenta e volume em por cento; singular e gênero certos ("1 incidente", "falta 1 volta", "resta 1 minuto", "barra de delta ativada"); combustível, voltas e segundos sem casa decimal acima de 10 e com vírgula até 10
- [x] nova box/resposta-em-duas-frases: Resposta local do roteador, das perguntas factuais, da troca de voz e do modo sem IA tem no máximo 2 frases: a confirmação é uma e os problemas, quando há, cabem juntos na outra; listas de vozes e de overlays não são lidas inteiras e o estado do carro sai resumido (suposto)
- [x] nova box/erro-diz-o-que-fazer: Recusa ou erro falado pelo roteador ou pela troca de voz diz o que o piloto pode fazer e traz um exemplo do pedido certo: sem média de consumo, valor de combustível inválido, pneus ou composto não reconhecidos, overlay ou voz desconhecidos, voz não baixada, chat em intervalo ou sem foco, nada para desfazer, rádio ininteligível
- [x] nova box/mesma-situacao-mesmo-texto: A mesma situação tem um texto só: sem média de consumo, a recusa é a mesma em "até o fim" e em "só abastece"; o plano do box, os incidentes e o gap saem da mesma função no roteador e no modo sem IA
- [x] nova ia/sem-ia-fala-como-gente: Sem IA, o tempo de volta é falado por extenso ("1 minuto e 30 ponto 5") e "ainda não registrada" quando não há volta, o desgaste sai como "perto de 65 por cento", e nenhuma resposta leva parêntese, til, símbolo de por cento ou "SDK"
- [x] nova voz/simbolos-lidos-por-extenso: Antes de a Piper falar, `normalize_ptbr_for_tts` troca "P5" por "pê 5", "4/17" por "4 de 17", "~" por "cerca de", "%" por "por cento", "1,3x" por "1,3 vezes" e LF, RF, LR e RR pela roda por extenso

## Memória

- box decisão pausa-por-sinal: `execute_actions` devolve em `out_signals` o que o lote mudou (combustível, box limpo) e `handle_command` pausa o Auto-Fuel por `pauses_auto_fuel`; pedido de combustível que não marcou nada deixou de pausar, o que antes acontecia por acaso quando a recusa tinha a palavra "litros"
- box esquecer aviso-ao-auto-fuel-por-texto: a pausa não lê mais a descrição das ações; as frases de `execute_actions` podem mudar sem efeito no Auto-Fuel
- box decisão textos-em-spoken: os textos falados que não dependem do roteador ficam em `src/actions/spoken.py` (quantidade, rodas, composto, confirmação, plano do box, incidentes, gap, pressão), e o modo sem IA e o `main.py` chamam as mesmas funções; perde-se ter a frase ao lado da ação que a gera
- box decisão problemas-numa-frase: depois da confirmação, todos os problemas vão juntos numa frase separada por ponto e vírgula, para caber em duas frases sem esconder recusa; por isso cada recusa é escrita como uma frase só, com dois-pontos no lugar do ponto
- box armadilha item-com-virgula: descrição que já tem vírgula ("100 litros, o máximo que cabe no tanque") faz a lista inteira ser ligada por ponto e vírgula em vez de "e"; descrição nova com vírgula muda a pontuação da confirmação toda
- box armadilha abertura-marca-o-phrase-book: `spoken.confirmation` chama `PHRASE_BOOK.mark`, que zera o "a última fala levou o nome"; teste que confere texto de confirmação fixa o estilo "serio" por fixture ou aceita qualquer abertura de `phrase_versions("confirm_open", estilo)`
- box armadilha box-limpo-e-constante: o "só X, o resto do box desmarcado" depende do sinal de box limpo e de a primeira descrição ser `_BOX_CLEARED_DESC`; trocar o texto é livre, mas pela constante
- box rejeitado cortar-na-segunda-frase: cortar a resposta depois de duas frases esconderia recusas, e `ia/fala-o-que-foi-feito` manda dizer o que não foi feito
- voz decisão normal-e-a-velocidade-de-fabrica: a velocidade da fala é dita em por cento diante da normal de cada voz (Piper 1.18, Edge +40%), não de 1.00; "velocidade normal" volta a ser dita quando o piloto pede o normal
- voz armadilha simbolos-so-na-piper: `normalize_ptbr_for_tts` só roda na Piper e pega também a fala da IA; a barra só vira "de" entre inteiros diferentes ("50/50" e "1,8/1,9" ficam) e a sigla de roda não é trocada antes de palavra com maiúscula ("RR Racing"); "4x" vira "4 vezes"
- ia armadilha posicao-p-e-gatilho: `_local_fallback_with_history` reconhece a resposta genérica por começar com "Posição P" ou "Não consegui conectar"; mudar o começo dessas frases desliga o uso do histórico sem erro
- projeto decisão fluxo-comando: voz → ia → box → voz. A frase transcrita entra em `handle_command`, passa por `strategist.ask`, que tenta o roteador local antes dos provedores, vira comando da SDK e volta como fala. A execução devolve junto um sinal (`pauses_auto_fuel`) e é ele que pausa o Auto-Fuel; o texto falado só é falado

## Fora

- nome do piloto nas respostas locais do roteador
- retorno quando nada acontece, IA fora do ar, Auto-Fuel falar os litros, "áudio silenciado" e "Deu erro no pedido e parei nele" (demanda voz-nunca-muda)
- textos das telas, dos overlays e do `/pit` digitado: `decode_pit_service_plan` continua igual para a interface
- a Edge e a voz Gemini continuam recebendo o texto cru; para elas vale o texto já escrito sem símbolo

## Desenho

- textos puros num módulo novo, `src/actions/spoken.py`, usado pelo roteador, pelo modo sem IA e pelo `main.py`
- `execute_actions` ganha `out_signals`; `RoutedExecution` e `StrategyResponse` ganham `pauses_auto_fuel`

## Fechamento

2026-12-31 18:39 · branch spec/voz-respostas-naturais · base 6bb03f82de

- Contrato: 8 de 8 com prova
- Regras que já valiam e ganharam teste: box/auto-fuel-cede-ao-piloto, box/litros-falados, ia/fala-o-que-foi-feito, ia/local-por-palavra-inteira, voz/troca-de-voz-na-pista
- Suíte completa: 1680 testes em 99,4 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: box (+pausa-do-auto-fuel-por-sinal, +confirmacao-curta, +fala-de-piloto, +resposta-em-duas-frases, +erro-diz-o-que-fazer, +mesma-situacao-mesmo-texto, decisão pausa-por-sinal, esquecer, decisão textos-em-spoken, decisão problemas-numa-frase, armadilha item-com-virgula, armadilha abertura-marca-o-phrase-book, armadilha box-limpo-e-constante, rejeitado cortar-na-segunda-frase); ia (+sem-ia-fala-como-gente, armadilha posicao-p-e-gatilho); voz (+simbolos-lidos-por-extenso, decisão normal-e-a-velocidade-de-fabrica, armadilha simbolos-so-na-piper); projeto (decisão fluxo-comando)
- Revisão: 6 achados
  - [bloqueia] src/actions/command_router.py:602: chat em intervalo responde "Acabei de mandar uma mensagem no chat: espere uns segundos e peça de novo" e chat sem foco (:1880) responde 'Não enviei "oi" no chat: clique na janela do iRacing e peça de novo'; nenhuma das duas traz exemplo do pedido certo, e box/erro-diz-o-que-fazer lista "chat em intervalo ou sem foco" entre as recusas que devem trazer. O teste (tests/test_respostas_naturais.py:479) só exige "de novo" na de intervalo e não olha a de sem foco → corrigido em src/actions/command_router.py (as duas recusas de chat trazem exemplo) e provado em tests/test_respostas_naturais.py::test_chat_refusals_bring_an_example
  - [importa] tests/test_respostas_naturais.py:84: box/pausa-do-auto-fuel-por-sinal só é provada para set_fuel, clear_fuel, clear_all e "completar o tanque". Numa cópia fora do repositório, com `pass` no lugar de `signals.add(SIGNAL_FUEL)` em src/actions/command_router.py:1771, :1780, :1789 e :1797 ("abastece até o fim" com média em set_fuel_auto e set_fuel_only, e os dois "litros mantidos"), os 570 testes de test_respostas_naturais, test_box_frases_comuns, test_revisao_box e test_ia_confirma_o_que_fez passam: "abastece até o fim" pode deixar de pausar o Auto-Fuel sem teste acusar, e o "manteve" do contrato não tem prova → corrigido em tests/test_respostas_naturais.py (test_fuel_to_the_finish_with_average_pauses e test_kept_liters_without_average_also_pause cobrem "até o fim" com média e os dois "litros mantidos")
  - [menor] src/actions/spoken.py:85: "velocidade normal da fala" grava 1.18 (command_router.py:844) e a confirmação sai "fala 18 por cento mais rápida" (main.py:631); "fala na velocidade normal" só sai em 1.00x, que não é o normal do app → corrigido em src/main.py e src/actions/spoken.py (por cento diante da velocidade de fábrica da voz; 1.18 diz "fala na velocidade normal")
  - [menor] src/actions/command_router.py:1756: item com vírgula entra na lista ligada por "e": "coloca 500 litros e troca os quatro pneus" responde "Confirmado: 100 litros, o máximo que cabe no tanque e quatro pneus."; o mesmo com "N litros, o que cabe no tanque, mas não chega até o fim" (:633) → corrigido em src/actions/spoken.py (item com vírgula liga a lista por ponto e vírgula)
  - [menor] src/audio/tts_client.py:596: as trocas valem para toda fala da Piper, inclusive a da IA e nomes: "50/50" vira "50 de 50", "pressões 1.8/1.9 bar" vira "1,8 de 1,9 bar", "4x" de incidente vira "4 vezes" (:600) e "RR Racing" vira "traseiro direito Racing" (:601-604) → corrigido em src/audio/tts_client.py (barra só entre inteiros diferentes, sigla de roda não antes de maiúscula); "4x" como "4 vezes" foi mantido
  - [menor] src/ai/strategist.py:1482: a resposta de pressão fria continua escrita duas vezes (aqui e em command_router.py:2533-2537), e a troca de ponto por vírgula é refeita inline aqui e em :1400 em vez de reusar `_decimal` do roteador; os dois textos coincidem só por cópia → corrigido em src/actions/spoken.py (`pressure_reply` e `decimal` usados pelo roteador e pelo modo sem IA)
- Decidido sem o usuário: box/pausa-do-auto-fuel-por-sinal, box/confirmacao-curta, box/resposta-em-duas-frases
