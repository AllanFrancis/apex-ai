**Programa:** paridade-maira
**Ordem:** 24
**Depende de:** maira-22-hapticos-pedal

O que é: os pedais hápticos da Simagic passam a vibrar direto pelo Apex, sem SimHub.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: hapticos. Porte provável: M. Só abre com o equipamento em mãos.

O que se sabe (apurado em 01/01/2027):
- o MAIRA fala com os reatores P-HPR, GT e NEO em pedais P500, P700 e P1000 e na caixa P2000.
- a comunicação é por relatórios de recurso HID, feita por uma biblioteca do próprio autor do MAIRA (SimagicHPR.dll), sem código no repositório e sem licença declarada. O formato dos relatórios não foi apurado.
- o motor reenvia o estado a cada 1 s.

Regras propostas:
- o Apex detecta os pedais Simagic suportados e mostra o modelo; sem pedal, a opção não aparece.
- a frequência e a amplitude de cada pedal, calculadas na fase 22, vão ao equipamento a 20 Hz, com reenvio periódico.
- ao fechar o app, sair da pista ou perder a telemetria, a vibração para.
- a saída direta e a saída pelo SimHub não ficam ligadas ao mesmo tempo para o mesmo pedal.

Como se prova:
- testes com dispositivo HID falso: detecção, envio, parada, reenvio.
- conferência manual com o pedal real, registrada com specctl prove.

Cuidados:
- a biblioteca do MAIRA não pode ser distribuída nem desmontada para o Apex. O formato dos comandos precisa vir de documentação da Simagic ou da observação do próprio equipamento do usuário; sem uma das duas, a SPEC não sai e os pedais ficam pelo SimHub.
- o Raw Input do Push-to-Talk e a escrita HID usam o mesmo tipo de dispositivo: conferir que não se atrapalham.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
