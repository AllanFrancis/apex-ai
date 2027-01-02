**Programa:** paridade-maira
**Ordem:** 4
**Depende de:** maira-03-forca-volante

O que é: qualquer botão do volante, direcional em cruz, tecla ou botão de botoeira pode disparar uma ação do Apex ou aumentar e diminuir um ajuste, com combinação de segurar um botão e clicar outro. Hoje só o Push-to-Talk aceita botão de volante.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: voz, interface (área nova: controles). Porte provável: G.

O que se sabe (apurado em 01/01/2027):
- no MAIRA são mapeáveis: botões 0 a 127, até 4 direcionais em cruz (16 botões virtuais), teclado e Stream Deck. Eixo analógico não é mapeável; o "knob" é encoder, que gera botões.
- várias entradas por ação, combinação segurar + clicar, disparo ao pressionar.
- tipos de ação: gatilhos (ligar, testar e reiniciar a força, travar e limpar a força automática, próximo grafo, gravar, testes de pedal, mostrar e ocultar janela) e pares de mais e menos com passo editável (volante, efeitos de direção, pedais, vento, sons). Controles de módulos do grafo também são mapeáveis e ficam salvos com o grafo.
- um som de clique confirma a ação; o MAIRA também manda uma mensagem privada no chat do iRacing com o novo valor.
- detecção de conexão e remoção de dispositivo com espera de 2 s; a nova varredura é adiada enquanto se dirige com força ligada.
- no Apex: src/input/ptt.py lê WinMM, XInput e Raw Input; HotkeyManager mapeia só teclado para um comando de texto e vem desligado. O Windows entrega o Raw Input de uma classe a uma só janela por processo (armadilha registrada em voz): um segundo leitor no mesmo processo quebra o Push-to-Talk.

Regras propostas:
- um único leitor de entradas serve o Push-to-Talk e o mapeamento; o Push-to-Talk continua funcionando igual.
- catálogo de ações do Apex numa lista só, lida pela tela e pelo leitor: as ações de força e, já nesta SPEC, as que o Apex tem hoje (mostrar e ocultar overlays, repetir a última fala, volume, comandos de box por atalho).
- cada ação aceita várias entradas; cada entrada pode exigir um botão segurado.
- pares de mais e menos têm passo editável e repetem enquanto o botão fica pressionado.
- a tela captura o botão ao pressionar, mostra conflito quando a mesma entrada já serve outra ação e deixa limpar.
- o retorno do ajuste é na tela e por uma fala curta opcional. A mensagem privada no chat do jogo fica fora: no Apex o chat livre exige o jogo em foco. (suposto)
- mapeamento é por jogo, como os atalhos atuais.
- dispositivo removido ou trocado não apaga o mapeamento; a tela mostra o que ficou sem dispositivo.

Como se prova:
- testes do leitor com eventos simulados: botão, direcional, tecla, segurar + clicar, repetição, conflito.
- teste de que o Push-to-Talk segue funcionando com o mapeamento ligado.
- teste das listas gêmeas: ação nova aparece no catálogo, na tela e no leitor.
- conferência manual com volante real, registrada com specctl prove.

Cuidados:
- o mapeamento nunca envia tecla nem botão ao jogo; só dispara ação dentro do Apex.
- eixos analógicos ficam fora, como no MAIRA.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
