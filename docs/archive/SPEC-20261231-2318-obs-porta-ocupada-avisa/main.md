# SPEC-20261231-2318-obs-porta-ocupada-avisa: Obs porta ocupada avisa

**Porte:** M | **Áreas:** overlays, interface | **Branch:** spec/obs-porta-ocupada-avisa | **Base:** main
**Programa:** pendencias-do-code-review
**Ordem:** 6

## Pedido

> O que é: quando a porta do servidor do OBS (4747) está ocupada, o `start()` devolve `False` e ninguém olha: a tela mostra "Servidor local iniciando na porta 4747..." para sempre e as fontes do OBS ficam em branco. Para quem transmite.
>
> Achado no code review de 31/12/2026 (`src/obs/overlay_server.py`, `src/main.py`, `frontend/src/views/OverlaysObsView.tsx`). Proposta: guardar o erro, expor em `obs.error` no estado (como o Companion faz em `/api/companion/info`) e mostrar na tela, com nova tentativa ao trocar a porta. Campo novo no estado entra nos dois serializadores e em `types/telemetry.ts` (`fluxo-estado-na-tela`).
>
> Áreas: overlays, interface. Porte provável: M.

## Contrato

- [x] nova overlays/obs-erro-guardado: Quando o servidor do OBS não abre, `start()` devolve `False` e guarda em `last_error` uma frase em português com a causa e o que fazer: porta em uso por outro programa, porta recusada pelo Windows, porta fora de 1 a 65535 ou outra falha do sistema. Abrir com sucesso ou desligar o servidor limpa o erro. No Windows o servidor não reaproveita endereço (`allow_reuse_address` desligado), para a porta de outro programa ser recusada em vez de dividida com ele.
- [x] nova overlays/obs-erro-no-estado: O erro do servidor do OBS vai em `obs.error` (texto, ou `null` sem erro) em `get_public_settings`, e dali para `/api/settings`, `/api/state` e o WebSocket, com o tipo em `frontend/src/types/telemetry.ts`. O serializador das páginas do OBS e `apply_bridge_messages_to_state` não levam o campo: as páginas só recebem estado com o servidor no ar, e os overlays nativos não mostram o servidor do OBS (suposto)
- [x] nova overlays/obs-nova-tentativa: Com o OBS ligado e o servidor parado, toda aplicação de configuração que traga a seção `obs` tenta abrir de novo: trocar a porta, desligar e ligar, o botão "Tentar de novo" da tela e a saída do Modo Economia. A tentativa roda fora do `_settings_lock`, como as outras operações lentas. Porta que fica livre depois não é percebida sozinha: o servidor só volta numa dessas tentativas (suposto)
- [x] nova interface/obs-erro-na-tela: Com `obs.error` preenchido, a tela Overlays e OBS troca o "iniciando na porta..." pelo texto do erro, em cor de erro e com `role="alert"`, ao lado do botão "Tentar de novo"; as Configurações mostram o mesmo texto embaixo do campo da porta; a interface antiga o mostra na seção do OBS ao abrir as Configurações. Sem erro, nada disso aparece.
- [x] nova interface/obs-erro-avisado-no-radio: Cada tentativa de abrir o servidor do OBS que falha, inclusive a da abertura do app, põe um aviso de sistema com a etiqueta OBS e o texto do erro na lista de avisos, fora da conversa (suposto)

## Memória

- overlays decisão erro-do-obs-e-uma-frase-do-python: `OBSOverlayServer.last_error` guarda a frase pronta (causa e o que fazer) e as três interfaces só a mostram; perde-se a tela poder redigir por causa, porque não há código de erro separado no estado
- overlays decisão sem-nova-tentativa-automatica: porta que fica livre depois só é reaberta quando chega uma aplicação de configuração com a seção `obs` (trocar a porta, religar, Tentar de novo) ou na saída do Modo Economia; não há temporizador sondando a porta
- overlays armadilha reuseaddr-no-windows-divide-a-porta: com `allow_reuse_address` ligado o Windows deixa abrir a porta que outro programa já escuta e o `start()` devolvia `True` com as fontes em branco; por isso ele fica desligado no Windows, e o teste de porta ocupada usa um socket comum, sem `SO_EXCLUSIVEADDRUSE`
- overlays armadilha porta-em-0-0-0-0-nao-foi-provada: os testes ocupam a porta só em 127.0.0.1; programa escutando a mesma porta em 0.0.0.0 não foi conferido
- overlays armadilha stop-limpa-o-erro: `stop()` zera `last_error` mesmo com o servidor parado, então desligar (inclusive pelo Modo Economia) chama `stop()` sem olhar `is_running`; voltar a condicionar ao `is_running` deixa o erro antigo na tela de quem desligou
- interface decisão erro-do-obs-por-prop-nas-configuracoes: a tela de Configurações recebe `obsError` do estado ao vivo pelo `App.tsx`, e não do rascunho `cfg`, que só é lido ao abrir a tela e ficaria com o erro velho depois de trocar a porta
- interface armadilha antiga-le-o-erro-so-ao-abrir: o diálogo antigo lê `last_error` na construção e salva só a diferença; para tentar de novo ali é preciso trocar a porta ou desligar, salvar, ligar e salvar
- overlays rejeitado erro-no-serializador-do-obs: pôr o campo em `serialize_obs_state` e em `apply_bridge_messages_to_state` daria um campo sempre vazio, porque as páginas só recebem estado com o servidor no ar e os overlays nativos não mostram o servidor
- projeto decisão fluxo-erro-do-obs: overlays (`OBSOverlayServer.last_error`) → main (`get_public_settings` e aviso de sistema OBS em `_start_obs_server`) → web_bridge (`obs.error` no estado) → telas React e diálogo antigo

## Fora

- Tentar de novo sozinho de tempos em tempos, ou escolher outra porta pelo piloto.
- Dizer qual programa ocupa a porta.

## Desenho

O texto do erro nasce inteiro no Python (`OBSOverlayServer.last_error`), já com o que fazer, e as três interfaces só o mostram: uma frase, um lugar.

## Fechamento

2026-12-31 23:27 · branch spec/obs-porta-ocupada-avisa · base a55f19a9ee

- Contrato: 5 de 5 com prova
- Regras que já valiam e ganharam teste: interface/aplicacao-lenta-fora-do-lock, interface/aviso-de-sistema-fora-da-conversa, interface/falha-de-chamada-aparece, overlays/modo-economia-desliga-tudo
- Suíte completa: 2370 testes em 135,1 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: overlays (+obs-erro-guardado, +obs-erro-no-estado, +obs-nova-tentativa, decisão erro-do-obs-e-uma-frase-do-python, decisão sem-nova-tentativa-automatica, armadilha reuseaddr-no-windows-divide-a-porta, armadilha porta-em-0-0-0-0-nao-foi-provada, armadilha stop-limpa-o-erro, rejeitado erro-no-serializador-do-obs); interface (+obs-erro-na-tela, +obs-erro-avisado-no-radio, decisão erro-do-obs-por-prop-nas-configuracoes, armadilha antiga-le-o-erro-so-ao-abrir); projeto (decisão fluxo-erro-do-obs)
- Decidido sem o usuário: overlays/obs-erro-no-estado, overlays/obs-nova-tentativa, interface/obs-erro-avisado-no-radio
