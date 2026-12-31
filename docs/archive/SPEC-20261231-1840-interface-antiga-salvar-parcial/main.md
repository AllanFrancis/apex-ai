# SPEC-20261231-1840-interface-antiga-salvar-parcial: Interface antiga salvar parcial

**Porte:** M | **Áreas:** interface | **Branch:** spec/interface-antiga-salvar-parcial | **Base:** main
**Programa:** pendencias-do-code-review
**Ordem:** 8

## Pedido

> O que é: na interface antiga em PySide6 (`--ui legacy` ou sem `frontend/dist`), "Salvar e Aplicar" regrava todos os campos lidos na abertura do diálogo e altera o que o usuário não tocou: microfone ou saída ausentes no momento viram `None`; `piper_speed` fora de 0,80–1,60 e `energy_threshold` fora de 0,004–0,08 são truncados pelo spinbox (as regras permitem 0,6–2,0 e mínimo 0,002); overlay ligado por voz com o diálogo aberto é revertido.
>
> Achado no code review de 31/12/2026 em `src/ui/desktop/settings_dialog.py` (regras `interface/salvar-so-o-que-mudou` e `interface/limites-das-configuracoes`). Proposta: guardar o retrato inicial e enviar só as chaves diferentes; item "(indisponível)" para dispositivo ausente; faixas iguais às da regra. Vale decidir antes se a interface antiga ainda merece manutenção.
>
> Áreas: interface. Porte provável: M.

## Contrato

- [x] nova interface/antiga-salva-a-diferenca: Na interface antiga (PySide6), "Salvar e Aplicar" envia a `apply_settings_update` só os campos cujo valor na tela difere do retrato tirado dos próprios campos na abertura do diálogo, chave por chave (cada overlay, cada regra de alerta e o estilo do engenheiro inclusive); o que mudou fora com o diálogo aberto, como um overlay ligado por voz, continua como está, e sem nenhuma diferença nada é enviado nem gravado. A interface antiga continua existindo e recebe a correção (suposto)
- [x] nova interface/antiga-dispositivo-indisponivel: Na interface antiga, microfone ou saída de áudio salvos que não estão na lista de dispositivos no momento aparecem selecionados como "<valor salvo> (indisponível)" e guardam o valor salvo; só vira "Padrão do Windows" (`None`) se o usuário escolher esse item
- [x] nova interface/antiga-faixas-dos-campos: Os campos numéricos da interface antiga aceitam a mesma faixa que o app: `piper_speed` 0,60 a 2,00, sensibilidade do microfone 0,002 a 1,000, margem do combustível automático 0 a 5 voltas, porta do OBS 1 a 65535, escala dos overlays 0,75 a 1,50, opacidade 0,35 a 1,00, linhas do Standings 6 a 20 e carros por lado no Relative 2 a 6; as faixas ficam numa tabela só (`FIELD_RANGES`) e um teste as compara com o que `apply_settings_update` e o gerenciador de overlays aceitam (suposto)
- [x] vale interface/limites-das-configuracoes: o diálogo antigo não estreita a faixa da regra: `piper_speed` 0,6 e 2,0 e sensibilidade 0,002 salvos aparecem sem truncar e voltam iguais ao salvar outro campo

## Memória

- interface decisão retrato-vem-dos-campos: o diálogo antigo compara o que está nos campos ao salvar com o que estava nos mesmos campos na abertura (`_read_fields`), e não com o `get_public_settings`; assim o arredondamento do spinbox e o seletor cujo valor salvo não está na lista (TTS "gemini", STT "groq") não viram diferença. Perde-se a gravação "de tudo" que servia de conserto: salvar sem mexer não envia nem regrava nada.
- interface decisão interface-antiga-mantida: a PySide6 continua existindo e foi corrigida em vez de removida, por ser o caminho mais simples (decisão do lote, sem o usuário).
- interface armadilha campo-novo-no-dialogo-antigo: campo novo em `settings_dialog.py` entra em `_read_fields`, senão nunca é enviado; campo numérico novo entra também em `FIELD_RANGES` de `settings_diff.py`, e o teste que confere a lista de spinboxes quebra se faltar.
- interface armadilha indisponivel-so-nos-dispositivos: só microfone e saída ganham o item "(indisponível)"; nos outros seletores o valor salvo fora da lista é preservado pela diferença, mas a tela mostra o primeiro item como se fosse o atual.
- interface armadilha teto-da-sensibilidade: o teto de 1,000 da sensibilidade do microfone existe só no spinbox do diálogo antigo; o app aplica apenas o mínimo de 0,002.
- interface rejeitado marcar-campo-tocado: guardar quais campos o usuário tocou (sinais de cada widget) foi descartado: são dezenas de ligações e mexer e voltar ao valor original contaria como mudança; a comparação com o retrato dá o mesmo resultado com uma função.

## Fora

- Remover a interface antiga ou trocar o botão "Salvar e Aplicar" por gravação automática.
- Item "(indisponível)" para os outros seletores (motor de voz, STT, modo): valor salvo fora da lista não é enviado por causa da diferença, mas a tela mostra o primeiro item.
- Identificar dispositivo por nome em vez de índice (demanda `audio-dispositivo-nome`).

## Desenho

`src/ui/desktop/settings_diff.py`, sem Qt: `FIELD_RANGES`, `device_items(devices, saved)` e `diff_settings(before, after)`. O diálogo lê os campos com `_read_fields()` na abertura (retrato) e no salvar, e envia `diff_settings` dos dois. O retrato vem dos campos, não do `get_public_settings`, para o arredondamento do spinbox não virar diferença. Teto de 1,000 na sensibilidade: a regra só dá o mínimo, e o RMS do áudio normalizado não passa de 1.

## Fechamento

2026-12-31 18:46 · branch spec/interface-antiga-salvar-parcial · base a8cd40d840

- Contrato: 4 de 4 com prova
- Regras que já valiam e ganharam teste: interface/entrada-com-tipo-errado, overlays/limites-da-personalizacao
- Suíte completa: 1697 testes em 101,9 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: interface (+antiga-salva-a-diferenca, +antiga-dispositivo-indisponivel, +antiga-faixas-dos-campos, decisão retrato-vem-dos-campos, decisão interface-antiga-mantida, armadilha campo-novo-no-dialogo-antigo, armadilha indisponivel-so-nos-dispositivos, armadilha teto-da-sensibilidade, rejeitado marcar-campo-tocado)
- Desafio: 20 de 20 quebras de propósito percebidas pelos testes
- Decidido sem o usuário: interface/antiga-salva-a-diferenca, interface/antiga-faixas-dos-campos
