**Programa:** correcoes-do-levantamento
**Ordem:** 1

Os comandos de box falados erram com frases comuns de corrida. Achado no levantamento de 31/12/2026 e reproduzido chamando `CommandRouter.parse_local_actions` (`src/actions/command_router.py`).

- Negação ativa o serviço: "sem reparo rápido" marca o reparo; "desmarca o para-brisa" marca; "sem trocar pneu" e "não quero trocar os quatro pneus" marcam os 4; "não coloca 30 litros" marca 30. Os comandos de desmarcar para-brisa e Fast Repair da SDK (`clear_ws`, `clear_fr`) nunca são usados.
- Pergunta vira ação: "devo trocar os quatro pneus?" marca os 4; "quantas voltas dá com 20 litros?" marca 20 L.
- "Troca os pneus" não é reconhecido; "troca os pneus e abastece 30 litros" marca só o combustível; "apenas troca os pneus, sem combustível" esvazia o box e responde confirmado.
- "Limpa tudo e abastece 40 litros" só limpa.
- "30,5 litros" vira 5 L; "10 galões" vira 10 L.
- "Apenas tira o combustível" limpa também pneus e para-brisa.
- Só lido: "apenas abastece pro fim" sem média de consumo limpa tudo, não põe combustível e responde confirmado.
