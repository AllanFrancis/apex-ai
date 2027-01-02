**Programa:** paridade-maira
**Ordem:** 36
**Depende de:** maira-04-mapeamento-botoes

O que é: as teclas de um Elgato Stream Deck passam a servir de botão para as ações do Apex.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: controles. Porte provável: P. Só abre com o equipamento em mãos.

O que se sabe (apurado em 01/01/2027):
- no MAIRA as teclas do Stream Deck são só entradas mapeáveis; o app não desenha nada nelas.
- ele procura o aparelho uma vez ao abrir e não reconecta.
- abrir o aparelho direto por HID costuma exigir que o programa da Elgato esteja fechado; isso não foi conferido.

Regras propostas:
- as teclas do Stream Deck aparecem na captura de botão do mapeamento, como qualquer outro dispositivo.
- o aparelho é detectado ao conectar e ao desconectar, sem reiniciar o app.
- se o aparelho estiver em uso por outro programa, a tela diz isso e sugere o caminho alternativo: tecla de atalho configurada no programa da Elgato.
- desligado de fábrica.

Como se prova:
- testes com dispositivo falso: tecla vira entrada, conexão e desconexão, aparelho ocupado.
- conferência manual com o aparelho real, registrada com specctl prove.

Cuidados:
- consultar a documentação atual da biblioteca escolhida e a licença dela antes de adotar.
- como o mapeamento já aceita teclado, o atalho do programa da Elgato resolve sem esta SPEC; ela só vale se o piloto quiser dispensar o programa.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
