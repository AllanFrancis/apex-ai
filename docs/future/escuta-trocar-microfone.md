**Programa:** correcoes-do-levantamento
**Ordem:** 7

Trocar de microfone, ou desligar e religar a voz, durante uma transcrição deixa a escuta morta: a nova thread lê o `None` que era da antiga e encerra, e `is_running` continua verdadeiro (`src/audio/voice_listener.py`). Desligar e religar a voz depois recupera. Reproduzido no levantamento.

Relacionados, no mesmo arquivo:
- "Qual o ápice da curva 3?" pelo Push-to-Talk vira "da curva 3", porque "ápice" conta como palavra de chamada.
- A tecla "+" é aceita na captura do Push-to-Talk e não funciona (`src/input/ptt.py`).
