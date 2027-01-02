**Programa:** paridade-maira
**Ordem:** 20

O que é: os overlays que o Apex já tem ganham o que os do MAIRA fazem a mais: posição e tamanho próprios por carro, opção de aparecer fora da pista e no replay, delta contra a última volta e contra o líder da classe, e a tendência do gap em cor.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: overlays. Porte provável: M.

O que se sabe (apurado em 01/01/2027):
- no MAIRA um overlay aparece quando está ligado e (está em edição, ou o jogo está conectado, o carro está na pista ou a opção "fora da pista" está marcada, e não é replay ou a opção "no replay" está marcada).
- a posição e a escala são por carro, criadas a partir do layout geral; cor e opacidade são globais. Escala de 0,5 a 2.
- o modo de edição mostra dados de exemplo.
- gap: carro à frente e atrás com número, posição, iRating, nome e gap; a cor da posição diz se o carro está uma volta à frente ou atrás; a cor do gap vem da soma das últimas 5 variações. Ignora carro no box, carro de segurança e espectador.
- delta: tempo de volta, diferença para a última volta (não a melhor) e para o líder da classe.
- no Apex: "Frente & Trás" e "Barra de Delta" já existem; a barra compara com a melhor volta e a volta ótima. Posição é por jogo; escala (0,75 a 1,50), trava e opacidade são gerais. Não há tratamento de replay na visibilidade.

Regras propostas:
- opção por overlay: mostrar fora da pista e mostrar no replay. O padrão mantém o comportamento de hoje.
- opção "posição por carro": ligada, o overlay guarda posição e tamanho por carro, nascendo do layout do jogo.
- modo de edição com dados de exemplo, para posicionar sem estar na pista.
- "Barra de Delta" ganha a escolha da referência: melhor volta, volta ótima, última volta ou líder da classe.
- "Frente & Trás" ganha a cor de tendência do gap e a marca de carro com volta a mais ou a menos.
- as páginas do OBS recebem as mesmas opções que fizerem sentido nelas.

Como se prova:
- testes da regra de visibilidade com as duas opções novas, da posição por carro e das referências do delta.
- testes da tendência do gap com sequências conhecidas.
- regravar as páginas do OBS e conferir na tela.

Cuidados:
- a posição por carro usa o mesmo mecanismo da fase 13 se ela já estiver fechada; senão, guarda à parte e migra depois.
- o LMU não tem iRating nem os mesmos campos de classe: consultar a tabela de capacidades.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
