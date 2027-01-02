**Programa:** paridade-maira
**Ordem:** 38

O que é: o Apex baixa as pinturas dos carros da sessão pelo Trading Paints e manda o iRacing recarregá-las, sem o programa do Trading Paints aberto. Só abre com ok explícito do usuário.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: telemetria, box, projeto, distribuicao. Porte provável: M.

O que se sabe (apurado em 01/01/2027):
- o MAIRA envia ao servidor do Trading Paints a lista de pilotos da sessão (identificador, carro, equipe, número), a série, a liga e o identificador do usuário, e recebe os endereços das pinturas. Não usa chave nem login.
- baixa em sequência, com limite de banda e recuo quando o servidor recusa; grava na pasta de pinturas do iRacing e manda o jogo recarregar as texturas de cada carro.
- limpeza opcional ao fechar o jogo, poupando as pinturas do próprio piloto. O levantamento viu divergência entre a documentação e o código nesse ponto.
- o repositório do MAIRA só traz um aviso de não afiliação; não há termo de uso.

Regras propostas:
- antes de qualquer código: ler os termos de uso do Trading Paints e registrar se permitem um cliente de terceiros. Se não permitirem, a SPEC é descartada.
- a função nasce desligada e avisa, ao ligar, que a lista de pilotos da sessão é enviada a um servidor de terceiros.
- download com limite de banda, recuo em recusa e sem repetir o que já está em disco.
- o app só grava dentro da pasta de pinturas do iRacing e nunca apaga arquivo que não baixou.
- projeto/so-sdk-oficial ganha o comando oficial de recarregar texturas na lista do que o app envia ao iRacing.
- só no iRacing.

Como se prova:
- testes com servidor falso e pasta temporária: nomes de arquivo, descompressão, limite, recuo, limpeza que poupa o que não é do app.
- nenhum teste usa a rede.

Cuidados:
- arquivo baixado é dado de terceiros: validar tamanho e tipo, e nunca sair da pasta de destino.
- envia dados de outros pilotos a um serviço externo; por isso depende do ok do usuário e dos termos do serviço.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
