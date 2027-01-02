**Programa:** paridade-maira
**Ordem:** 41

O que é: a interface do Apex, hoje só em português do Brasil, passa a poder ser usada em outros idiomas. Só abre se o usuário quiser o app fora do Brasil.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: interface, voz, ia, overlays, distribuicao. Porte provável: G.

O que se sabe (apurado em 01/01/2027):
- o MAIRA tem inglês e mais 35 traduções, com cerca de mil textos, troca em execução, retorno ao inglês quando falta um texto e suporte a idiomas escritos da direita para a esquerda.
- as frases faladas dele existem em 36 idiomas, com variantes.
- o Apex é pt-BR em tudo: telas, overlays, páginas do OBS, alertas, frases com variações e estilos, vocabulário de voz, reconhecimento de comandos e Ajuda. Não tem camada de tradução.

Regras propostas:
- primeiro passo: separar os textos das telas, dos overlays e das páginas do OBS em tabelas por idioma, com pt-BR como origem e retorno quando faltar.
- segundo idioma: inglês, só nas telas; voz, alertas e comandos continuam em português até outra SPEC. (suposto)
- troca de idioma sem reiniciar.
- texto novo sem tradução não quebra a tela: aparece em português.

Como se prova:
- teste que falha se uma tela tiver texto fixo fora da tabela.
- testes de troca de idioma e de retorno.

Cuidados:
- a voz em outro idioma é outro trabalho: comandos, vocabulário, frases e modelos de fala e de transcrição.
- as traduções do MAIRA não são copiadas.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
