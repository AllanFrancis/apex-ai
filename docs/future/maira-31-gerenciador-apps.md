**Programa:** paridade-maira
**Ordem:** 31

O que é: o Apex abre os outros programas de corrida do piloto quando o jogo conecta e os fecha quando desconecta, na ordem e com o atraso que ele escolher, com prioridade e núcleos de CPU por programa.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: distribuicao, interface. Porte provável: M.

O que se sabe (apurado em 01/01/2027):
- no MAIRA, ao conectar: encerra à força pelo nome do processo, com a árvore, e depois abre a lista em ordem. Por programa: argumentos, atraso, prioridade, estilo de janela e "evitar as CPUs lógicas 0 e 1".
- ao desconectar: cancela a fila, encerra e reabre os marcados. Não duplica o que já está rodando.
- o encerramento atinge qualquer processo com aquele nome, mesmo o que o piloto abriu à mão.
- um seletor lista os programas em execução para o piloto escolher.
- o Apex não gerencia outros programas hoje.

Regras propostas:
- lista de programas por jogo: caminho, argumentos, atraso, janela normal ou minimizada, prioridade e a opção de evitar os primeiros núcleos.
- ao conectar, abre os que ainda não estão rodando, na ordem, respeitando os atrasos.
- ao desconectar, fecha só os que o próprio Apex abriu, pedindo o fechamento normal antes de encerrar à força. Programa que o piloto abriu à mão não é fechado. (suposto)
- opção por programa: manter aberto ao desconectar.
- o Apex nunca abre programa com privilégio maior que o dele e nunca pede administrador.
- a tela deixa escolher um programa em execução ou procurar o executável, e tem um botão de testar a sequência.
- falha ao abrir um programa é avisada e não interrompe os outros.

Como se prova:
- testes com lançador de processo falso: ordem, atraso, não duplicar, fechar só os próprios, falha isolada.
- conferência manual com dois programas reais, registrada com specctl prove.

Cuidados:
- caminho de executável vem do piloto e é gravado nas configurações: o app não executa nada vindo de arquivo importado.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
