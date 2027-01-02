**Programa:** paridade-maira
**Ordem:** 9
**Depende de:** maira-07-grafo-forca

O que é: o volante deixa de dar tranco em batida e em zebra, o app avisa quando a força está saturando e o piloto acerta a intensidade com um botão, a partir da força que o carro realmente fez na pista.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: forca, alertas, interface. Porte provável: M.

O que se sabe (apurado em 01/01/2027):
- proteção de batida: dispara por G longitudinal ou lateral; reduz a força na hora, segura por um tempo que se renova e volta em rampa.
- proteção de zebra: dispara pela velocidade dos amortecedores.
- um salto de mais de 10 m em um quadro (teleporte, reset) bloqueia as proteções por 60 quadros.
- ganho por velocidade, ganho por ângulo, amortecimento dinâmico (pesa conforme o torque empurra a favor ou contra o movimento) e ruído de torque (dither), que substituiu o antigo "mínimo de saída".
- força automática: pico suavizado, medido só no asfalto; força máxima = pico vezes força da base dividido pelo alvo. Botões Travar e Limpar; Travar só libera depois de 8 s de curva.
- o MAIRA fala "proteção de batida" e "proteção de zebra" e toca um som quando a força satura.

Regras propostas:
- módulos novos na tabela: proteção de batida, proteção de zebra, ganho por velocidade, ganho por ângulo, amortecimento dinâmico e ruído de torque.
- as duas proteções têm limiar, redução, tempo de retenção e tempo de retorno; ficam ligadas de fábrica nos grafos prontos.
- salto de posição bloqueia as proteções por um segundo.
- a tela mostra a força atual, o pico medido e um indicador de saturação.
- força automática com alvo em porcentagem, Travar e Limpar na tela e como ações mapeáveis; Travar só aceita depois de tempo suficiente de curva.
- alertas novos, com liga e desliga por regra: "proteção de batida", "proteção de zebra" e "força saturando", este com intervalo mínimo entre avisos.

Como se prova:
- testes das proteções com gravações de batida e de zebra e com sinal sintético: disparo, retenção renovada, retorno, bloqueio por salto.
- teste da força automática: só mede no asfalto, recusa Travar cedo demais.
- testes das regras de alerta com a chave area/nome no título.

Cuidados:
- proteção é segurança: falha de leitura dos canais auxiliares (G, amortecedor) não pode desligá-la em silêncio; a tela avisa.
- o LMU não tem os mesmos canais de amortecedor a 360 Hz: conferir o que existe em LMU_Data e declarar a capacidade por jogo.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
