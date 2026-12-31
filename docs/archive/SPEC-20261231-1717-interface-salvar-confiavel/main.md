# SPEC-20261231-1717-interface-salvar-confiavel: Interface salvar confiavel

**Porte:** P | **Áreas:** interface | **Branch:** spec/interface-salvar-confiavel | **Base:** main
**Programa:** engenheiro-humanizado
**Ordem:** 7

## Pedido

> O que é: salvar configurações só diz que salvou quando salvou, mostra o que está pendente e avisa quando a rede falha.
>
> Pedido do usuário (31/12/2026): "sugestões de melhorias na comunicação da VOZ do engenheiro, que seja uma fala mais humanizada e fluida. pode colocar girias (sem ofensas) e melhorias em todo o sistema. tanto nas informações mostradas como na usabilidade." Aprovou a lista de 14 SPECs.
>
> Áreas: interface. Porte provável: P ou M.
>
> Hoje (visto no código):
> - "Configurações salvas e aplicadas ao vivo." aparece sem checar res.ok nem ok:false, e as chaves de IA recém-digitadas são apagadas; falha de rede não tem catch (frontend/src/views/SettingsView.tsx:386-402, hooks/useApexBridge.ts:133-140).
> - o texto "Todas as mudanças são salvas e aplicadas imediatamente sem reiniciar." (:414) fica ao lado do botão "Salvar e Aplicar" (:427). Salvam na hora: tema, fonte, economia, Push-to-Talk, rede e celular. Exigem o botão: microfone, voz, volume, alertas, Auto-Fuel, OBS e chaves.
> - não há indicador de alteração pendente, e trocar de aba descarta o rascunho (App.tsx, renderização por activeTab).
> - a carga inicial que falha fica em "Carregando configurações..." para sempre (SettingsView.tsx:251-263, :279-283).
> - também calados: erro ao listar corridas e ao gerar debriefing (TelemetryView.tsx:22-28, :46-61), áudio da Ajuda (HelpView.tsx:122-131), botão "Colar" da chave (AIProvidersCard.tsx:193), e "Não foi possível resetar agora." em verde (OverlaysObsView.tsx:51-56, :128).
>
> Regras propostas:
> - sucesso só com resposta positiva do servidor; recusa mostra o motivo e mantém o que foi digitado.
> - um comportamento só: ou tudo salva na hora, ou tudo pelo botão com marca de pendente e aviso ao sair da tela (decidir na abertura; o mais simples é tudo na hora).
> - toda chamada que falha mostra mensagem e como tentar de novo.
>
> Cuidados:
> - regra projeto/chave-so-no-env: a chave continua indo só para o .env e mascarada na tela.

## Contrato

- [x] muda interface/salvar-so-o-que-mudou: A tela de Configurações não tem botão de salvar: tudo grava sozinho. Caixa, seletor, slider e botão gravam 0,6 s depois da última mudança; campo de texto ou número (inclusive chave de IA) grava ao sair do campo ou no Enter, nunca a cada tecla; sair da tela com mudança pendente envia antes de fechar. Vai só o que foi mudado ali, então o que mudou fora continua como está, e o que não foi editado acompanha o valor do app a cada 5 s. (suposto)
- [x] nova interface/estado-do-salvamento: O cabeçalho de Configurações mostra "Alterações pendentes", "Salvando..." e "Salvo", este só com a confirmação do app. Recusa ou falha de rede mostra o motivo com "Tentar de novo", mantém o que foi digitado (chaves de IA também) e não reenvia sozinha a mesma mudança; valor que o app ajustou ao limite aparece ajustado depois de salvo.
- [x] nova interface/falha-de-chamada-aparece: Chamada ao app que falha fora do salvamento de Configurações mostra mensagem em cor de erro e como tentar de novo: gravação feita por outra tela (tema, fonte, volume, overlays, OBS, boas-vindas) vira aviso no topo com o motivo e "Tentar de novo", que reenvia o mesmo pedido; áudio da Ajuda, botão "Colar" da chave, lista de controles, atalho Push-to-Talk, novo PIN, troca de voz, prévia do OBS, cópia de link e reset de overlays avisam no próprio lugar.
- [x] muda ia/salvar-limpa-esperas: Reconfigurar um provedor ou suas chaves apaga as esperas dele e o último erro de IA; a tela de Configurações só envia a IA quando algo do cartão de IA mudou, e aí envia todos os provedores, então esse salvamento libera todos. (suposto)

## Memória

- interface decisão tudo-salva-na-hora: Configurações não tem botão; o pedido é sempre a diferença entre a tela e o último valor do app, gravada 0,6 s depois da mudança ou ao sair do campo de texto. Perde-se o "desistir sem salvar": remover uma chave de IA ou trocar a porta vale na hora, sem confirmação.
- interface decisão ponte-nunca-rejeita: `patchSettings` devolve sempre uma resposta, e recusa ou falha de rede vira `{ ok: false, error }`. Sem `quiet`, a falha vai para o aviso do topo, que guarda o pedido para o "Tentar de novo"; a tela de Configurações usa `quiet` e mostra a sua no cabeçalho.
- interface decisão recusa-bloqueia-o-reenvio: a mudança que o app recusou (ou que voltou com aviso de salvamento parcial) fica na tela e não é reenviada sozinha; só nova edição ou "Tentar de novo" destrava. Sem isso o mesmo erro voltaria a cada 0,6 s.
- interface armadilha rascunho-contra-o-que-foi-enviado: depois de salvar, a tela adota o valor do app comparando com o que foi ENVIADO, não com a base antiga; comparar com a base deixaria o valor ajustado ao limite (margem 9 que vira 5) pendente para sempre, em laço de gravação.
- interface armadilha campo-novo-de-texto-segura-a-gravacao: quem decide se um campo espera o foco sair é `isTypedField` (pelo tipo do input) e o atributo `data-hold-save` (linha inteira, como a da chave nova); campo de texto fora desses dois grava a cada tecla depois de 0,6 s.
- interface armadilha configuracoes-grava-em-silencio: o salvamento automático vai com `_silent: true` e não deixa mais a linha "CONFIG" no feed nem no Race Control; antes havia uma por clique em "Salvar e Aplicar".
- interface rejeitado botao-com-marca-de-pendente: manter o botão, marcar o que está pendente e avisar ao sair da tela foi descartado por ser a opção mais cara das duas que a demanda deixou, e metade da tela (tema, fonte, economia, Companion, atalho) já gravava na hora.
- interface rejeitado debounce-em-campo-de-texto: gravar texto e número com espera, como os sliders, foi descartado porque o app ajusta ao limite um número digitado pela metade (porta "47" vira 1024) e troca o campo debaixo do cursor.

## Fora

- confirmação antes de remover chave de IA: "Remover" vale na hora, como o resto da tela, e a chave pode ser colada de novo
- interface antiga em PySide6 (settings_dialog.py), que continua com o botão próprio
- reorganizar as seções de Configurações (demanda interface-configuracoes-organizadas)

## Fechamento

2026-12-31 17:41 · branch spec/interface-salvar-confiavel · base f44fca9c5e

- Contrato: 4 de 4 com prova
- Regras que já valiam e ganharam teste: ia/env-gravado-inteiro, interface/limites-das-configuracoes, projeto/chave-so-no-env
- Suíte completa: 1463 testes em 99,3 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: interface (~salvar-so-o-que-mudou, +estado-do-salvamento, +falha-de-chamada-aparece, decisão tudo-salva-na-hora, decisão ponte-nunca-rejeita, decisão recusa-bloqueia-o-reenvio, armadilha rascunho-contra-o-que-foi-enviado, armadilha campo-novo-de-texto-segura-a-gravacao, armadilha configuracoes-grava-em-silencio, rejeitado botao-com-marca-de-pendente, rejeitado debounce-em-campo-de-texto); ia (~salvar-limpa-esperas)
- Revisão: 14 achados
  - [bloqueia] frontend/src/views/SettingsView.tsx:389: com o foco passando de um campo de texto/número direto para outro (Tab, ou clique no campo seguinte: porta do OBS -> wake words, chave do Groq -> chave do Gemini), o onFocus do segundo (linha 547) religa `typing` antes dos 0,6 s e o cleanup do efeito cancela o timer; o primeiro campo só grava quando nenhum campo digitável tiver foco, e fechar o app nesse estado perde os dois. O contrato (interface/salvar-so-o-que-mudou) pede "grava ao sair do campo ou no Enter". Conferido: autosaveStep(key, typing=true, ...) devolve 'wait' e não há outro caminho de gravação além do timer e da saída da tela. → corrigido em frontend/src/views/SettingsView.tsx (leaveField: sair do campo grava na hora, sem depender de `typing`; teste em tests/test_salvar_confiavel.py)
  - [importa] frontend/src/views/SettingsView.tsx:338: o salvamento automático vai sem `_silent`, e cada um gera "CONFIG · Configurações atualizadas e salvas." no feed e "CONFIGURAÇÕES ATUALIZADAS" no Race Control (src/main.py:1644-1646). Com um pedido por mudança, marcar os alertas um a um ou ajustar sliders com pausas enche os 20 itens de Race Control e boa parte dos 40 do feed que a tela recebe (src/ui/web_bridge.py:694-695), expulsando as mensagens de corrida; também vira a "última ação" do overlay Apex AI. Antes era uma linha por clique em Salvar, e Companion e PTT gravavam com `_silent: true`. O mesmo vale para o envio da saída da tela (linha 400). → corrigido em frontend/src/views/SettingsView.tsx (o salvamento automático e o envio da saída da tela vão com `_silent: true`)
  - [importa] frontend/src/views/SettingsView.tsx:359: "Testar" numa chave nova não mostra mais o resultado. O clique no botão tira o foco do campo, a chave é gravada 0,6 s depois, `withoutSentKeys` remove a linha `pid:new-i` e `setAiSaveSeq` (linha 362) zera `testResults` (AIProvidersCard.tsx:168-172); a resposta do teste chega depois e é guardada numa linha que não existe mais. A chave vai para o .env antes de o teste dizer se ela presta, e o resultado antigo reaparece ao lado do campo vazio no próximo "Adicionar chave" (AIProvidersCard.tsx:643, 669). O mesmo gatilho vale para o botão de mostrar/ocultar (AIProvidersCard.tsx:630): conferir a chave digitada pela metade já a grava. → corrigido em frontend/src/components/AIProvidersCard.tsx e SettingsView.tsx (a linha da chave nova tem `data-hold-save`: mostrar, colar e testar não gravam; só sair da linha grava)
  - [importa] frontend/src/views/SettingsView.tsx:1127: falha ao gravar o atalho Push-to-Talk (resposta de erro na linha 469, falha de rede na 490) aparece em `var(--accent-warn)`; o contrato (interface/falha-de-chamada-aparece) pede cor de erro e cita o atalho Push-to-Talk. Só "Nenhum botão detectado em 10s" é aviso de fato; as duas falhas de chamada usam o mesmo `ok: false`. → corrigido em frontend/src/views/SettingsView.tsx (as duas falhas do atalho usam `failed: true` e cor de erro)
  - [menor] frontend/src/views/SettingsView.tsx:242: `toggleEconomyMode` limpa `saveError` com uma mudança recusada ainda bloqueada; o cabeçalho passa a "Alterações pendentes" sem motivo nem "Tentar de novo" (o botão só existe em status 'error') e nada é reenviado até outra edição. Conferido: saveStatusOf(key, false, '', false) = 'pending' com autosaveStep(key, false, false, key) = 'wait'.
  - [menor] frontend/src/views/SettingsView.tsx:400: sair da tela com o mesmo pedido em voo não reenvia; se esse pedido falhar, o erro vai para o componente desmontado e, por ser `quiet`, não vira aviso do topo: falha sem mensagem.
  - [menor] frontend/src/views/SettingsView.tsx:400: a saída da tela reenvia também a mudança que o app recusou (só confere `inFlightKey`, não `blockedKey`), contra "não reenvia sozinha a mesma mudança"; o aviso do topo fica com um "Tentar de novo" que repete um pedido que será recusado de novo, e o que foi digitado some com a tela.
  - [menor] frontend/src/views/SettingsView.tsx:397: não há envio ao fechar a janela (nenhum pagehide/beforeunload no frontend); fechar o app dentro dos 0,6 s ou com o cursor num campo de texto perde a mudança, com o cabeçalho dizendo "Tudo é salvo sozinho".
  - [menor] frontend/src/views/SettingsView.tsx:360: `setAiRemovedKeyIds({})` apaga também a remoção marcada durante o envio (as chaves novas têm `withoutSentKeys` para isso; as remoções não); o clique em "Remover" feito nesse intervalo some sem efeito.
  - [menor] frontend/src/views/SettingsView.tsx:573: desfeita à mão a edição recusada, `changesKey` zera, o motivo da recusa continua no cabeçalho sem botão nem como fechar, até o próximo salvamento.
  - [menor] frontend/src/views/SettingsView.tsx:211: com atalho PTT capturado e salvamento pendente ou recusado por mais de 5 s, o `mergeCfg` do acompanhamento regrava `pttFormatted` com o atalho antigo do app, e a tela mostra o antigo enquanto o rascunho leva o novo.
  - [menor] frontend/src/config/uiGuards.ts:110: sucesso em outro campo da mesma seção apaga o aviso do topo (tema falha, fonte grava: aviso some e o tema não foi salvo; conferido com nextSaveFailure). Na linha 107, falha nova substitui a anterior e o primeiro pedido perde o "Tentar de novo"; e, como gravação `quiet` de Configurações nunca limpa o aviso, um "Tentar de novo" antigo (volume 50) pode sobrescrever o valor mais novo gravado por lá.
  - [menor] frontend/src/views/HelpView.tsx:152: `renderDemoCards` é chamado para as duas categorias, então o erro de carga dos exemplos e o "Tentar de novo" aparecem duas vezes.
  - [menor] frontend/src/App.tsx:191: `/api/open-url` continua com `.catch(() => {})` e sem conferir a resposta; link recusado (400) ou app sem resposta não mostra nada. Fica fora da lista do contrato, mas dentro da frase geral "chamada ao app que falha ... mostra mensagem".
- Decidido sem o usuário: interface/salvar-so-o-que-mudou, ia/salvar-limpa-esperas
