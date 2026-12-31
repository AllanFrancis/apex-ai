**Programa:** correcoes-do-levantamento
**Ordem:** 3

Quando a ação pedida pela IA é recusada, o piloto ouve a confirmação assim mesmo: "Marquei 200 litros" sem nada marcado (`src/ai/strategist.py`, `ask`). Confirmado lendo e reproduzido no levantamento.

No mesmo trecho:
- Resposta cortada no limite de tokens é lida em voz alta como JSON cru (`parse_structured_engineer_response`). Reproduzido.
- Erro ao executar a ação conta como falha do provedor: a fila tenta outro e pode repetir a ação. Reproduzido com ação que lança exceção; não se sabe se alguma real lança.
- Sem IA, "qual foi meu tempo de volta" responde o clima, porque "temp" casa com "tempo". O mesmo com "sof" em "sofrendo" e "bar" em "barulho". Confirmado lendo.
- Com o Gemini como única opção e uma só chave, a chamada não tem limite de tempo. Só lido.
