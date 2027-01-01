# Journal

O que aconteceu nesta SPEC e por quê, na ordem. Só cresce. O que vale hoje está no main.md e nas áreas.

- 2026-12-31 20:20 · **modelo** — Descarte da escuta (suposto): só o último, por 30 s, com o motivo; não vai para o disco. A revisão pegou um vazamento: o texto ouvido e descartado sairia sem PIN para a rede local. Com o Companion ligado, o texto agora sai vazio e a linha mostra só o motivo. Perguntas novas: manter o texto descartado oculto com o Companion ligado, ou mandar só para a janela do PC; e se o "ouvir de novo" deve repetir também os retornos curtos ou só respostas da IA.
- 2026-12-31 20:23 · **decisão** — sensibilidade invertida só na apresentação (0-100% <-> energy_threshold 0,080-0,004); o YAML segue guardando o volume mínimo, sem migração, porque migrar mudaria o que a escuta e a interface antiga leem
- 2026-12-31 20:23 · **decisão** — o assistente abre sozinho na primeira abertura e vídeo, tour e Discord ficam para a abertura seguinte; encadear quatro modais no primeiro uso era o que a demanda queria evitar
- 2026-12-31 20:23 · **decisão** — pedido de teste do assistente não vai à IA nem vira comando; o engenheiro responde com frase fixa local, para funcionar sem chave e sem simulador (projeto/funciona-sem-ia)
- 2026-12-31 20:23 · **decisão** — interface antiga fica de fora da inversão da sensibilidade (antiga-faixas-dos-campos exige o número cru sem truncar); só o rótulo muda
- 2026-12-31 20:45 · **decisão** — após a revisão, o medidor das Configurações só abre o microfone quando o usuário clica em 'Medir nível' (no assistente ele fica sempre ligado no passo 1), e as frases de teste usam a chave voice_sample_test_*, fora do feed e do ouvir de novo
