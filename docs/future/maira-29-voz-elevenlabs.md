**Programa:** paridade-maira
**Ordem:** 29

O que é: o piloto pode usar vozes do ElevenLabs para o engenheiro, com a própria chave, e escolher uma voz diferente para o spotter.

Pedido do usuário (01/01/2027): "Analise e ja planeje todas as specs futures para trazer para o apex todas as funcionalidades do MarvinsAIRARefactored".

Áreas: voz, interface, projeto. Porte provável: M.

O que se sabe (apurado em 01/01/2027):
- no MAIRA toda a fala é do ElevenLabs; não há voz local. São 6 papéis de voz (chefe de equipe, spotter, dois narradores, repórter de box e a voz do app), dos quais só spotter e a voz do app falam hoje; os outros estão ocultos e sem frases.
- por papel: voz, estabilidade, estilo, semelhança, reforço de locutor, volume e ligado.
- o áudio gerado fica em cache por papel, voz, idioma, parâmetros e texto. O modelo não entra na chave do cache, então trocar de modelo reaproveita áudio antigo.
- marcas de entonação no texto só valem num dos modelos; nos outros são removidas.
- a chave fica cifrada no perfil do Windows do usuário, separada para fala e para transcrição.
- no Apex: Piper (local), edge-tts e Gemini. Chave de API só no .env. Sem internet a voz local continua.

Regras propostas:
- ElevenLabs entra como mais um motor de voz, opcional; sem chave ele não aparece como disponível.
- a chave é gravada só no .env e aparece mascarada, como as outras.
- o piloto escolhe a voz numa lista lida da conta dele e ajusta estabilidade, estilo e semelhança.
- dois papéis de voz: engenheiro e spotter; o spotter pode usar outra voz ou a mesma. (suposto)
- cache em disco das falas repetidas, com o modelo na chave do cache.
- falha, cota esgotada ou falta de rede caem para a voz local sem silêncio, como manda projeto/funciona-sem-ia.
- o consumo de caracteres do mês aparece na tela quando a API informar.

Como se prova:
- testes com cliente HTTP falso: escolha de voz, cache, queda para a voz local, chave mascarada.
- nenhum teste usa a rede.

Cuidados:
- serviço pago por uso: o spotter fala muito, e o cache é o que evita gastar cota.
- consultar a documentação atual da API antes de escrever o cliente.

Contexto do programa, decisões e fontes: docs/programs/paridade-maira.md.
