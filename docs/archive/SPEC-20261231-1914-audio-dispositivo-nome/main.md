# SPEC-20261231-1914-audio-dispositivo-nome: Audio dispositivo nome

**Porte:** M | **Áreas:** voz, interface | **Branch:** spec/audio-dispositivo-nome | **Base:** main
**Programa:** pendencias-do-code-review
**Ordem:** 2

## Pedido

> O que é: guardar o microfone e a saída de som pelo nome do dispositivo, não pelo índice do PortAudio. Para o piloto que pluga e tira headset: o índice muda entre execuções e a configuração salva passa a apontar para outro aparelho.
>
> Achado no code review de 31/12/2026, por leitura: `frontend/src/views/SettingsView.tsx` grava `Number(e.target.value)` (o índice); `src/audio/player.py` e `src/audio/voice_listener.py` abrem pelo índice. A queda para o som padrão quando a saída escolhida não abre já foi corrigida na SPEC-20261231-1522; falta a causa.
>
> Junto, do mesmo levantamento: no caminho DirectSound (`player.py`, `sd.play(..., blocking=True)`), o stream abre e fecha fora do `PORTAUDIO_LOCK` e uma interrupção que chega antes de o stream existir não corta a fala (suspeita; decisão `portaudio-em-serie`).
>
> Áreas: voz, interface. Porte provável: M (interface, configurações, escuta e player; migração do valor salvo).

## Contrato

- [x] nova voz/dispositivo-pelo-nome: Microfone e saída escolhidos são guardados pelo nome do dispositivo (texto), e o nome vira índice do PortAudio a cada abertura de stream. O nome é procurado por igualdade nas host APIs na ordem MME, DirectSound, WASAPI e depois as demais, e vale o primeiro dispositivo com canais do tipo pedido; a lista oferecida nas Configurações traz só os dispositivos da primeira host API dessa ordem que tiver algum, um por nome (no MME o nome vem cortado em 31 caracteres e é esse o texto guardado) (suposto)
- [x] nova voz/indice-salvo-vira-nome: Ao abrir o app, número salvo em `voice.mic_device` ou `audio.output_device` é trocado pelo nome do dispositivo daquele índice e o `settings.yaml` é regravado; se o nome vem de outra host API e um dispositivo da lista começa igual (um é o começo do outro, com 31 caracteres ou mais), guarda-se o nome da lista. Índice que não existe, sem canais do tipo, ou lista que não pôde ser consultada vira `null` (padrão do Windows), também regravado, e o app abre normalmente (suposto)
- [x] muda voz/saida-que-sumiu-cai-no-padrao: Se o dispositivo de saída escolhido não está entre os dispositivos ou falha ao abrir, a fala toca pelo som padrão do Windows e o aviso sai uma vez só; o valor salvo não muda.
- [x] nova voz/microfone-salvo-ausente: Microfone salvo cujo nome não está entre os dispositivos não espera as tentativas de reconexão: a escuta abre na hora no microfone padrão do Windows, com um aviso no log por microfone escolhido, e o valor salvo não muda (suposto)
- [x] nova voz/directsound-interrompe-sempre: Em saída DirectSound a fala é entregue por callback num stream que abre, para e fecha dentro do `PORTAUDIO_LOCK`; interrupção ou parada do player corta a fala em até 20 ms, em qualquer momento, inclusive se chegar antes de o stream existir.
- [x] nova interface/dispositivo-pelo-nome: `/api/devices` lista microfones e saídas como `{name, default_samplerate}`, e os seletores da tela React gravam o nome (`null` para o padrão do Windows). Valor salvo que não está na lista aparece selecionado como "<nome> (indisponível)" e continua salvo até o usuário escolher outro. `apply_settings_update` recusa com `ValueError`, antes de aplicar qualquer coisa, `voice.mic_device` ou `audio.output_device` que não seja `null` ou texto não vazio de até 200 caracteres (número incluído).
- [x] muda interface/antiga-dispositivo-indisponivel: Na interface antiga, os seletores de microfone e de saída mostram e guardam o nome do dispositivo; o salvo que não está na lista no momento aparece selecionado como "<nome salvo> (indisponível)" e guarda o valor salvo; só vira "Padrão do Windows" (`None`) se o usuário escolher esse item

## Memória

- voz decisão nome-pela-ordem-de-host-api: o nome salvo identifica um dispositivo pela ordem MME, DirectSound, WASAPI, demais, e a lista das Configurações mostra só a primeira com dispositivos; o MME converte a taxa de amostragem (a escuta abre a 16 kHz) e é o caminho de saída já usado, mas corta o nome em 31 caracteres: dois aparelhos iguais nos primeiros 31 caracteres não se distinguem.
- voz decisão indice-direto-so-por-codigo: player e escuta ainda aceitam inteiro como índice direto do PortAudio, para testes e uso programático; pelo arquivo (migração ao abrir) e pela interface (`_check_settings_patch`) só entra nome ou `null`.
- voz decisão directsound-por-callback: a saída DirectSound usa stream próprio com callback, aberto e fechado no `PORTAUDIO_LOCK`, e o laço confere o cancelamento a cada 20 ms; `sd.play`/`sd.stop` e o sinal `_directsound_active` saíram, porque a interrupção entre ligar o sinal e o stream existir se perdia e a fala tocava inteira.
- voz armadilha lista-do-portaudio-e-da-abertura: o PortAudio só relê os dispositivos ao reiniciar; headset plugado com o app aberto não entra na lista, e o nome salvo dele segue caindo no padrão do Windows até reabrir o app.
- voz armadilha nome-de-outra-host-api-parece-ausente: nome salvo que só existe fora da host API listada (WDM-KS, ou nome inteiro escrito à mão no YAML) abre normalmente, mas as telas o mostram como "(indisponível)", porque a comparação com a lista é por igualdade.
- voz armadilha devices-recebe-o-sd-de-quem-chama: as funções de `src/audio/devices.py` recebem o módulo `sounddevice` como argumento e pegam o `PORTAUDIO_LOCK` sozinhas; chamar uma delas já segurando o lock trava (ele não é reentrante), e teste troca `player_mod.sd` ou `vl_mod.sd`, não o de `devices`.
- voz rejeitado igualdade-por-prefixo-na-abertura: aceitar nome cortado por prefixo ao abrir o stream faria a tela e a abertura discordarem sobre o que está presente; o prefixo de 31 caracteres vale só na migração do índice, para gravar o nome da lista.
- voz rejeitado guardar-nome-mais-host-api: gravar "nome, host API" manteria a escolha de WASAPI de quem tinha índice antigo, mas exigiria mostrar o mesmo aparelho três vezes na lista; ficou uma host API só.
- interface decisão indice-recusado-na-configuracao: `voice.mic_device` e `audio.output_device` numéricos são recusados com 400 em vez de convertidos; um `frontend/dist` antigo, que ainda manda o índice, recebe a recusa até ser recompilado.
- interface armadilha migracao-grava-no-construtor: `RaceEngineerApp.__init__` regrava o `settings.yaml` quando encontra índice salvo; teste que constrói o app com número em `mic_device` ou `output_device` precisa de `config_path` temporário.

## Fora

- Perceber dispositivo plugado com o app aberto: o PortAudio só relê a lista de dispositivos ao reiniciar; headset plugado depois de abrir o app continua pedindo reabrir.
- Conferência com headset real (plugar e tirar): fica para o usuário; aqui a prova é com lista de dispositivos falsa.
- Escolher a host API na tela (WASAPI, WDM-KS): a lista mostra uma só.

## Desenho

- `src/audio/devices.py` (sem estado) guarda o `PORTAUDIO_LOCK`, a lista por nome, a resolução nome -> índice e a migração; player e escuta chamam com o próprio `sd`.
- Player e escuta ainda aceitam inteiro (índice direto) para uso programático e testes; pela interface e pelo arquivo só entra nome.

## Fechamento

2026-12-31 19:25 · branch spec/audio-dispositivo-nome · base 3df985cc01

- Contrato: 7 de 7 com prova
- Suíte completa: 1812 testes em 110,7 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: voz (+dispositivo-pelo-nome, +indice-salvo-vira-nome, ~saida-que-sumiu-cai-no-padrao, +microfone-salvo-ausente, +directsound-interrompe-sempre, decisão nome-pela-ordem-de-host-api, decisão indice-direto-so-por-codigo, decisão directsound-por-callback, armadilha lista-do-portaudio-e-da-abertura, armadilha nome-de-outra-host-api-parece-ausente, armadilha devices-recebe-o-sd-de-quem-chama, rejeitado igualdade-por-prefixo-na-abertura, rejeitado guardar-nome-mais-host-api); interface (+dispositivo-pelo-nome, ~antiga-dispositivo-indisponivel, decisão indice-recusado-na-configuracao, armadilha migracao-grava-no-construtor)
- Decidido sem o usuário: voz/dispositivo-pelo-nome, voz/indice-salvo-vira-nome, voz/microfone-salvo-ausente
