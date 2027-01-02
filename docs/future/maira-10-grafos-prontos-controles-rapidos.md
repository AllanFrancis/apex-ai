**Programa:** paridade-maira
**Ordem:** 10
**Depende de:** maira-08-dsp-predicao

O que é: o piloto escolhe um force feedback pronto numa lista e ajusta só os controles principais, sem abrir editor nenhum. Pode copiar um grafo pronto, guardar os próprios, exportar, importar e trocar de grafo por botão.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: forca, interface. Porte provável: M.

O que se sabe (apurado em 01/01/2027):
- o MAIRA traz 6 grafos prontos: sinal cru de 60 Hz, sinal cru de 360 Hz, realce de detalhe de baixa latência em 60 e em 360 Hz, compressão total de 360 Hz e um híbrido com vários ajustes. Têm de 30 a 39 módulos.
- grafo pronto tem a estrutura travada e os controles editáveis, e se atualiza sozinho quando o app traz versão nova.
- grafos próprios: novo, clonar, renomear, excluir, descrever, exportar e importar.
- importar um grafo que já existe oferece 5 destinos: contexto atual, padrão, os dois, todos os contextos ou cópia.
- controles rápidos: o piloto fixa os controles que quer ver, reordena, e a escolha viaja no arquivo.
- "próximo grafo" é mapeável, com lista de ciclo configurável e transição de 250 ms.

Regras propostas:
- o Apex traz grafos prontos escritos pelo próprio projeto, com os mesmos seis papéis; nenhum é cópia dos arquivos do MAIRA.
- grafo pronto não pode ter a estrutura alterada; o piloto muda os controles e pode restaurar o padrão. Versão nova do app atualiza a estrutura e preserva os valores do piloto quando o controle ainda existe.
- grafos do piloto: novo a partir de um pronto, clonar, renomear, excluir com confirmação, descrever.
- exportar e importar em arquivo do Apex; na importação de um nome que já existe o piloto escolhe substituir ou criar cópia. Os destinos por contexto entram depois da fase 13.
- controles rápidos: fixar, soltar e reordenar; a tela do volante mostra só eles.
- "próximo grafo" na tela e como ação mapeável, com a lista de ciclo escolhida pelo piloto e troca suave.
- todo controle de módulo pode ser mapeado a botão (mais, menos, liga e desliga).

Como se prova:
- teste de cada grafo pronto sobre as gravações: sai força, não satura com a intensidade padrão, cabe no orçamento de tempo.
- testes de clonar, renomear, excluir, exportar, importar e atualizar um grafo pronto preservando valores.
- teste das listas gêmeas dos grafos prontos.
- conferência manual dos seis grafos em volante real, registrada com specctl prove.

Cuidados:
- afinar os grafos prontos exige volante real e tempo de pista; é a parte que o usuário precisa acompanhar.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
