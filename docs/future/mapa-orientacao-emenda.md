**Programa:** pendencias-do-code-review
**Ordem:** 7

O que é: três defeitos do desenho da pista, achados no code review de 31/12/2026 por leitura.
- O cartão "mapa" do overlay Apex AI (`src/ui/desktop/extra_overlays.py`, `_map_pt`) inverte o eixo Y; o overlay Mapa (`track_map_widget.py`) e o OBS não invertem; o React (`TrackMapCanvas.tsx`) inverte. O mesmo traçado sai espelhado entre telas. Falta decidir a orientação certa, com o simulador aberto, e alinhar as quatro (armadilha `desenho-duplicado-em-js`).
- `src/telemetry/track_map.py`: as amostras são giradas para começar na linha de chegada antes de fechar o contorno, então a correção de deriva é distribuída entre dois pontos vizinhos e a emenda real (fim e começo da gravação) fica sem correção; gravação que começa na saída do box deixa um degrau no desenho, e o mapa salvo não é regravado. Não foi medido.
- `src/telemetry/session_store.py`: a herança do histórico antigo só é tentada se a pasta do traçado não existe; se o `os.replace` falhar uma vez (arquivo em uso), a pasta nova é criada e a herança nunca mais acontece (`telemetria/historico-antigo-herdado`). Suspeita.

Áreas: telemetria, overlays. Porte provável: M.
