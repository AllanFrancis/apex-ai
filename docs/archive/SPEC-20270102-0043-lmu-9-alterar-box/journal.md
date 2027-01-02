# Journal

O que aconteceu nesta SPEC e por quê, na ordem. Só cresce. O que vale hoje está no main.md e nas áreas.

- 2027-01-02 00:43 · **decisão** — a escrita parte da leitura da hora e devolve a lista inteira, porque outros projetos públicos relatam que corpo fora de lista derruba o jogo
- 2027-01-02 00:43 · **modelo** — Só confirma o que mudou: o Apex lê o menu de novo depois de cada alteração. Fica fora: chat, pressões, asa, troca de piloto e pedir a parada. A IA e o Auto-Fuel também não mexem no box por conta própria; isso foi escolha minha, e você pode mudar. Pneu dianteiro esquerdo: troca a opção por 12 segundos e volta. Uso o formato que funcionou para eles, mas o risco existe.
- 2027-01-02 00:45 · **usuário** — "pronto, estou no carro em treino offline"
- 2027-01-02 00:45 · **decisão** — a linha TIRES: não é escrita pelo app, porque o jogo a recalcula pelas quatro rodas (visto: FL TIRE 0→1 levou TIRES: de 0 para 4)
- 2027-01-02 00:46 · **modelo** — Quando mudei só um pneu, o jogo ajustou sozinho a linha geral "pneus"; por isso, o Apex vai mexer só nas quatro rodas.
- 2027-01-02 00:46 · **usuário** — "sim, mudou e voltou na tela, pode medir"
- 2027-01-02 00:54 · **modelo** — Uma revisão independente está rodando, e quero corrigir o que ela achar antes de o app enviar qualquer coisa. Testes: na suíte completa, só dois testes falharam, e os dois eram antigos e precisavam de ajuste. Corrigi e passaram; a suíte inteira roda de novo no fechamento. Pneus: "troca os quatro pneus", "coloca pneus médios na frente", "coloca pneu de chuva". "Troca os dianteiros" é só os dianteiros: os traseiros são desmarcados, como já é no iRacing.
- 2027-01-02 00:55 · **usuário** — "me passa o roteiro quando a revisão terminar"
- 2027-01-02 00:57 · **aviso automático** — Revisão da SPEC-20270102-0043: 15 achados registrados no `specctl review` (3 bloqueiam, 5 importam, 7 menores). Com macio, médio e duro no menu, "troca os pneus, o carro está duro de guiar" marca quatro duros, e "troca os quatro pneus, os médios acabaram" marca médios. `C:/dev/apex-ai/src/telemetry/lmu_local_api.py:404`: 403 ou 429 na releitura é descartado. Com POST aceito e 429 na releitura, o app faz outro GET 1 s depois, conta uma falha só, não desliga nem avisa, e o pedido seguinte envia de novo. `C:/dev/apex-ai/src/main.py:1326`: se a leitura do menu falha ao desfazer um pedido misto (energia e volume), o volume volta e a entrada é descartada.
- 2027-01-02 00:57 · **modelo** — A revisão achou problemas sérios, e foi bom esperar: frases que não eram ordem, como "ele colocou 60 por cento de energia", mudariam o seu box. Vou corrigir os 15 achados.
- 2027-01-02 01:01 · **decisão** — a ordem de energia tem de ocupar o trecho inteiro da frase, com verbo no imperativo, porque a revisão mostrou relato ("ele colocou 60 por cento") virando comando
- 2027-01-02 01:01 · **modelo** — Ela apontou 15 problemas, 3 deles graves: frases que não eram pedido, como "ele colocou 60 por cento de energia", mudariam o seu box. Na última suíte completa, com mais de 3.100 testes, só um falhou: o que confere um texto do README. Corrigi esse texto e fiz uns ajustes finais nas frases. A resposta pode levar de 1 a 3 segundos, porque ele confere o menu antes de falar. No fim, marque de novo a energia que você quer, porque o passo 7 deixa em 0%.
- 2027-01-02 01:10 · **usuário** — "tudo certo, pode fechar a spec"
- 2027-01-02 01:11 · **modelo** — O fechamento quebra o código de propósito para testar os testes; confiro se a interrupção não deixou uma dessas quebras para trás.
- 2027-01-02 01:11 · **modelo** — O código está intacto: nenhum arquivo mudou depois das minhas últimas edições.
