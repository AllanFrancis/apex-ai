**Programa:** paridade-maira
**Ordem:** 26
**Depende de:** maira-03-forca-volante

O que é: nos volantes Logitech com TrueForce (G PRO, RS50 e G923), as luzes de giro do aro acendem com o motor e piscam no ponto de troca, e a força do Apex chega pelo canal que não briga com as luzes.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: forca. Porte provável: M. Só abre com o equipamento em mãos.

O que se sabe (apurado em 01/01/2027):
- o MAIRA reconhece seis identificadores de produto: G PRO (2), RS50, G923 de Xbox (2) e G923 de PlayStation.
- as luzes vão por HID, sem SDK oficial. Luzes e força pelo DirectInput disputam o mesmo canal, então a força é enviada pelo canal TrueForce, em pacotes de 64 bytes, um por passo.
- a sequência de abertura desse canal (68 pacotes) foi capturada do programa da Logitech e veio de um projeto de driver para Linux; o arquivo do MAIRA não cita a licença.
- só o G PRO de Xbox foi verificado pelo autor; o G923 de PlayStation nunca foi executado.
- no iRacing é preciso loadTrueForceAPI=0 no app.ini.

Regras propostas:
- o Apex reconhece os volantes suportados e oferece as luzes de giro: acendem por faixa de giro e piscam no ponto de troca do carro.
- com as luzes ligadas, a força sai pelo canal que não conflita; com elas desligadas, nada muda em relação à fase 3.
- volante não verificado aparece como "experimental" e vem desligado.
- ao fechar o app, as luzes apagam e o volante volta ao estado normal.

Como se prova:
- testes com dispositivo HID falso: faixas de giro, piscar, troca de canal, encerramento.
- conferência manual com o volante real, registrada com specctl prove.

Cuidados:
- a sequência de abertura não pode ser copiada do MAIRA. Conferir a licença do projeto de origem antes de usar, ou capturar do próprio equipamento do usuário.
- comando errado por HID pode travar o volante até religar: testar com a força da base baixa.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
