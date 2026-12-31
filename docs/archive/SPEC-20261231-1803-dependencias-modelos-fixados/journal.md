# Journal

O que aconteceu nesta SPEC e por quê, na ordem. Só cresce. O que vale hoje está no main.md e nas áreas.

- 2026-12-31 18:03 · **modelo** — Nome fora do disco: log, relatório de erro e o registro do rádio em arquivo gravam "piloto" no lugar do nome. A revisão achou e corrigiu um `print` que levava o nome para o log do app instalado. Dois achados da revisão corrigidos só em parte: palavra capitalizada igual ao nome ainda é trocada no arquivo, e conectado sem o carro na lista vale o último nome lido.
- 2026-12-31 18:05 · **decisão** — teto de versão maior em todas as linhas do requirements, em vez de lockfile; é o mais simples, vale também para a instalação pelo .bat e não exige ferramenta nova. Decisão: sem AppMutex no [Setup], porque na atualização silenciosa (/SUPPRESSMSGBOXES) a caixa 'app aberto' responde Cancelar e a instalação abortaria se o app ainda estivesse saindo; a desinstalação usa InitializeUninstall + CheckForMutexes. Suspeita do instalador confirmada por leitura: o app só segura um mutex durante a troca de instância e o .iss não confere nada na desinstalação.
