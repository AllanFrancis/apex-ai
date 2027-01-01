# SPEC-20270101-1742-voz-feminina-offline-helena: Voz feminina offline Helena

**Porte:** M | **Áreas:** voz, ia, interface | **Branch:** spec/personalidade-engenheiro-prompt-ia-dicionario-gi | **Base:** main

## Pedido

> sim, pode adicionar a Helena

## Contrato

- [x] nova voz/voz-helena-offline: O catálogo de vozes tem a Helena ("Helena (Feminina Local)", `piper:pt_BR-helena-medium`), feminina, em português do Brasil, offline no motor Piper, modelo médio de 63 MB, como quinta voz offline, depois de Faber, Cadu, Jeff e Edresson; ela aparece em tudo o que lê o catálogo (seletor de voz, Ajuda e a resposta local sobre quantas vozes existem), o prompt da IA diz 9 vozes, 5 delas offline, e o comando de troca aceita "Helena" pelo nome, inclusive transcrito como "Elena"
- [x] muda voz/troca-de-voz-na-pista: Trocar de voz por comando só aceita voz já instalada e nunca baixa modelo; pela interface o app baixa, um download por vez e só das cinco vozes Piper da lista do app: as quatro do repositório oficial do Piper e a Helena, que vem do repositório do autor no Hugging Face num endereço preso a um commit e só é gravada se o SHA-256 do modelo e o da configuração conferem; arquivo que não confere é apagado e o download falha com o motivo
- [x] nova voz/voz-feminina-prefere-local: O pedido de "voz feminina" troca para a Helena quando ela está instalada e, sem ela, para a Francisca (online); como em toda troca por comando, a Helena que não foi baixada não é baixada pelo pedido (suposto)

## Memória

- voz decisão helena-de-repositorio-de-autor: o repositório oficial do Piper só tem vozes masculinas em pt-BR; a Helena vem de `brunodbarros/piper-tts-pt_BR-helena-medium` (licença MIT), no mesmo formato das outras (médio, 22.050 Hz, fonemas pt-br do espeak), e por ser conta pessoal o endereço é preso ao commit `6788f423` e os dois arquivos só são gravados se o SHA-256 confere; atualizar a voz exige trocar commit e hashes juntos em `model_paths.py`
- voz rejeitado voz-dii-da-openvoiceos: a outra feminina pt-BR para Piper (`OpenVoiceOS/pipertts_pt-BR_dii`) tem licença CC BY-NC-ND 4.0, que proíbe uso comercial e modificação, e ficou de fora de um app distribuído
- voz armadilha hash-so-na-helena: `PIPER_VOICE_SHA256` só tem a Helena; as quatro oficiais continuam em `resolve/main` sem conferência, e arquivo que já existe no disco com tamanho maior que zero não é baixado nem conferido de novo
- voz armadilha elena-so-depois-de-voz: a correção de "Elena" para "Helena" em `_fix_stt_typos` só vale logo depois de "voz" (com "para a", "pra", "da"); solta na frase ela trocaria o nome de um piloto chamado Elena
- voz decisão feminina-local-antes-da-online: "voz feminina" escolhe a feminina offline instalada e só então a Francisca; antes a Francisca vencia sempre, e quem baixou a Helena continuaria caindo na voz online
- ia armadilha prompt-conta-as-vozes-a-mao: a linha do prompt que diz "9 vozes (5 offline: ...)" é texto escrito à mão em `ENGINEER_SYSTEM_PROMPT`, enquanto a Ajuda e a resposta local contam pelo `VOICE_CATALOG`; voz nova pede editar o prompt, a lista `voice_names` do roteador e `RACING_STT_PROMPT`

## Fora

- Helena dentro do instalador: ela é baixada pela interface, como Cadu, Jeff e Edresson
- voz de fábrica continua sendo a Faber, e a voz de reserva sem internet continua a escolhida ou a primeira do catálogo
- avaliação da pronúncia e da naturalidade da Helena: o usuário ouve e decide

## Desenho

- O endereço da Helena usa `resolve/<commit>` em vez de `resolve/main`: o repositório é de uma conta pessoal, e sem o commit e o hash uma troca do arquivo lá chegaria a todo usuário. As quatro vozes oficiais continuam como estavam, sem hash.

## Fechamento

2027-01-01 17:52 · branch spec/personalidade-engenheiro-prompt-ia-dicionario-gi · base 19920a0f1b

- Contrato: 3 de 3 com prova
- Regras que já valiam e ganharam teste: interface/ajuda-numeros-da-lista, voz/reserva-sem-internet
- Suíte completa: 2667 testes em 164,6 s (`.venv/Scripts/python.exe -m pytest -q`)
- Memória: voz (+voz-helena-offline, ~troca-de-voz-na-pista, +voz-feminina-prefere-local, decisão helena-de-repositorio-de-autor, rejeitado voz-dii-da-openvoiceos, armadilha hash-so-na-helena, armadilha elena-so-depois-de-voz, decisão feminina-local-antes-da-online); ia (armadilha prompt-conta-as-vozes-a-mao)
- Decidido sem o usuário: voz/voz-feminina-prefere-local
