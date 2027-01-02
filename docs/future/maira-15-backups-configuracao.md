**Programa:** paridade-maira
**Ordem:** 15

O que é: o app passa a guardar cópias com data das configurações e, se o arquivo estragar, volta sozinho para a cópia boa mais recente em vez de recomeçar do padrão.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: interface, distribuicao. Porte provável: P.

O que se sabe (apurado em 01/01/2027):
- o MAIRA grava uma cópia a cada gravação e cópias com data: a primeira de cada execução e depois no máximo uma a cada 15 minutos, guardando 50.
- na partida: arquivo, cópia imediata, cópias com data da mais nova para a mais antiga e, por fim, o padrão. Depois roda as migrações.
- se o arquivo está bloqueado (sincronização de nuvem), tenta de novo.
- no Apex: há um único backup, o da migração (settings.v2.bak.yaml). Arquivo inválido vira settings.yaml.corrompido e o app recria do padrão (src/telemetry/monitor.py).

Regras propostas:
- cópia imediata a cada gravação bem-sucedida.
- cópias com data numa pasta própria: a primeira de cada execução e no máximo uma a cada 15 minutos, mantendo as 50 mais recentes.
- na partida, arquivo inválido tenta a cópia imediata, depois as com data, da mais nova para a mais antiga, e só então o padrão. O arquivo ruim continua guardado como .corrompido.
- o app diz na tela de qual cópia recuperou e de quando ela é.
- a tela de Configurações lista as cópias e deixa restaurar uma.
- os arquivos de conjuntos por contexto e de perfis de controle entram no mesmo esquema.
- nenhuma cópia guarda chave de API: elas continuam só no .env.

Como se prova:
- testes da cadeia de recuperação, do limite de 50, do intervalo de 15 minutos e do arquivo bloqueado.
- teste de que a cópia não contém chave.

Cuidados:
- a regra de arquivo corrompido já existe em telemetria ou interface: mudar a regra, não criar outra ao lado.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
