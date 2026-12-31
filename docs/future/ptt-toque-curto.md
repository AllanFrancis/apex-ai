**Programa:** pendencias-do-code-review
**Ordem:** 3

O que é: decidir o que os 0,2 s mínimos do Push-to-Talk medem. O pré-buffer de até 0,56 s entra na gravação no primeiro bloco e conta no tamanho mínimo, então um toque acidental de 50 ms gera cerca de 0,64 s de áudio ambiente que vai para a transcrição; com ruído de motor, a alucinação ("obrigado") vira comando para a IA.

Achado no code review de 31/12/2026 em `src/audio/voice_listener.py` (linhas ~246 e ~403). A regra `voz/tamanho-da-gravacao` não diz se os 0,2 s contam o pré-buffer; por isso é decisão do usuário. Proposta: medir os 0,2 s só sobre o que foi captado depois do aperto.

Áreas: voz. Porte provável: P.
