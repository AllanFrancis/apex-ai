# Journal

O que aconteceu nesta SPEC e por quê, na ordem. Só cresce. O que vale hoje está no main.md e nas áreas.

- 2027-01-02 00:18 · **modelo** — A "condição do carro" fica fora pela regra da própria demanda, porque há relatos de que esse endereço já derrubou o jogo.
- 2027-01-02 00:19 · **modelo** — Escrevo o leitor primeiro: lista fechada, só GET, com os limites e o desligamento num lugar só.
- 2027-01-02 00:27 · **decisão** — a leitura nasce desligada, porque o tráfego só foi medido em treino offline
- 2027-01-02 00:27 · **modelo** — A recusa vem do controlador de box do jogo, e o meu teste passou `None`. O erro está no teste, não no app.
- 2027-01-02 00:30 · **modelo** — Pedir "coloca 40 litros" continua sendo recusado no LMU. Desliga sozinho: a leitura para e avisa se o jogo bloquear as consultas.
- 2027-01-02 00:32 · **aviso automático** — Revisão da SPEC-20270102-0018: nada bloqueia. Cenário: o cartão Plano de Box está aberto no overlay nativo e o plano some (403, 3 falhas, chave desligada, mais de 10 s sem leitura ou volta à garagem). O OBS confere a cada quadro e não tem o problema. Cenário: o piloto troca a porta, esquece o 6397 e não tem como voltar. Regra quebrada: interface/restaurar-padrao-por-secao.
- 2027-01-02 00:36 · **modelo** — Corrigi os sete achados da revisão, com testes, e a suíte passou inteira de novo (3.098). Agora regero as páginas do OBS e confiro o que falta para fechar.
- 2027-01-02 00:36 · **decisão** — o último ponto da previsão que já passou continua contando, porque nada confirma que a chuva dele acaba antes do próximo ponto
- 2027-01-02 00:36 · **modelo** — A revisão independente terminou: nada impedia o fechamento, mas apontou sete problemas. Corrigi todos, e os 3.098 testes passaram. Para fechar a SPEC, só falta a sua conferência com o jogo.
- 2027-01-02 00:36 · **usuário** — "<ide_opened_file>The user opened the file c:\dev\apex-ai\abrir_engenheiro.bat in the IDE. This may or may not be related to the current task.</ide_opened_file> o plano bateu com o menu, pode fechar a spec"
