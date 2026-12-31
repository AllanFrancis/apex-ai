**Programa:** correcoes-do-levantamento
**Ordem:** 10

Defeitos de exibição. Os três primeiros foram confirmados no código; os outros, só pelo levantamento.

- "Tráfego" na saída do box nunca aparece: as telas React e o overlay do mapa leem `in_traffic`, e o Python envia `traffic_status`.
- O overlay "Delta Frente & Trás" (`gap_rivals`) não abre se for o único ligado: falta em `OVERLAY_IDS` (`src/ui/desktop_v2.py`).
- O cartão de clima do OBS mostra sempre "CHUVA 0%", porque `precipitation_pct` não é enviado.
- O reset de posições se repete quando o processo dos overlays reinicia e apaga o que o piloto arrumou.
- O Mini Combustível mostra "CRÍTICO" em corrida por tempo mesmo com combustível para terminar, e o relógio do Standings fica em "--:--": o tempo restante não chega como número ao overlay.
- O Standings do OBS esconde o piloto do 13º lugar para trás em grid de uma classe.
- "Salvar e Aplicar" nas Configurações desfaz volume, voz ou microfone trocados fora daquela tela.
- Fechar a janela principal com a All-in-One aberta deixa o app rodando sem painel.
