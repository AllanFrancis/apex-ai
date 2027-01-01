# Journal

O que aconteceu nesta SPEC e por quê, na ordem. Só cresce. O que vale hoje está no main.md e nas áreas.

- 2026-12-31 22:11 · **modelo** — Botão vermelho do Pit Wall (suposto): virou "Avisar box" e só diz o que faz (envia a mensagem de chat nº 1 aos outros pilotos); a ação não mudou. Vocabulário: rodas DE, DD, TE, TD; "modo demonstração" no lugar de Mock; rótulos por extenso ou com tooltip; "--" com o motivo. Tempo de volta continua com ponto ("1:23.456"), por ser a notação do iRacing, da fala e dos overlays (suposto; o specctl não listou essa marca porque ficou no meio da linha do contrato). Botões de box sem simulador: ficam desabilitados com o motivo, e o servidor responde recusa em vez de `ok:true`.
- 2026-12-31 22:15 · **decisão** — mínimo de 11 px vale no app inteiro e não só nas telas de corrida, porque uma varredura única sobre frontend/src é mais simples de manter que uma lista de telas; tamanhos menores viram a classe única text-min
- 2026-12-31 22:15 · **decisão** — botão desativado troca opacidade por cores próprias (--text-disabled sobre --bg-disabled) porque opacidade sobre fundos e textos diferentes não tem contraste mensurável; piso 3,0:1 é o do WCAG para componente de interface, já que o WCAG isenta controle inativo
- 2026-12-31 22:31 · **decisão** — a faixa SEM CONEXÃO subiu para 0,9375 e 0,9 rem para a regra antiga dado-antigo-sem-conexao (12 px ou mais) valer também na escala 85%, em vez de afrouxar a regra
