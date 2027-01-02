**Programa:** paridade-maira
**Ordem:** 18
**Depende de:** maira-16-sinais-aderencia

O que é: o piloto exporta num arquivo a calibração e os ajustes de efeitos de direção de um carro e importa os de outro piloto, vendo um resumo antes de aceitar.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: interface, telemetria. Porte provável: P.

O que se sabe (apurado em 01/01/2027):
- o MAIRA exporta um arquivo por carro com os efeitos de direção, mostra um resumo antes de importar e deixa incluir os nós do grafo ligados a esses efeitos.
- a troca entre usuários é só por arquivo; não há nuvem.

Regras propostas:
- exportar gera um arquivo do Apex com jogo, carro, curva de calibração, limiares e, se o piloto marcar, os módulos de efeito do grafo.
- importar mostra de quem é o arquivo, de que carro, o que vai mudar, e só aplica com confirmação.
- arquivo de outro jogo, de outro carro ou de versão desconhecida é recusado com o motivo; o piloto pode forçar a troca de carro.
- o que é substituído fica guardado para desfazer.
- o Apex não lê os arquivos do MAIRA.

Como se prova:
- testes de exportar e importar de volta, das recusas e do desfazer.

Cuidados:
- arquivo vindo de fora é dado não confiável: validar tamanho, tipos e faixas antes de aplicar.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
