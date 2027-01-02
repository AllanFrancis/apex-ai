# Áreas do projeto

> Gerado pelo specctl a partir de `docs/features/`. Não edite.

- [alertas](features/alertas.md): Avisos falados que o app dá sozinho durante a pilotagem, por regras fixas e sem IA, com prioridade, cooldown e chave de liga/desliga por regra. · alerta, aviso, voz, regra, combustível, bandeira, box, incidente
- [box](features/box.md): Transforma a fala ou o texto do piloto em ação no simulador: interpreta a frase, marca os serviços do box, envia chat, calcula combustível e desfaz o último ajuste. · box, pit stop, comando de voz, CommandRouter, combustível, pneus, para-brisa, Fast Repair
- [distribuicao](features/distribuicao.md): Como o app é gerado, instalado, atualizado e iniciado, e como ele se protege de falhas. · build, instalador, release, assinatura, ed25519, sha-256, atualização, integridade
- [ia](features/ia.md): Responde ao piloto: tenta resolver no próprio PC, consulta os provedores de IA em ordem de prioridade com troca automática de chave e modelo, e cai numa resposta local quando nenhum atende. · ia, engenheiro, provedor, gemini, groq, openrouter, xai, openai
- [interface](features/interface.md): A janela do app e o caminho entre ela e o Python: servidor local REST e WebSocket, telas React, gravação das configurações, painel no celular pela rede local, bandeja e a interface antiga em PySide6. · interface, janela, WebView2, pywebview, React, frontend, API REST, WebSocket
- [overlays](features/overlays.md): Tudo o que é desenhado sobre o jogo (11 janelas transparentes em processo Qt próprio) ou na transmissão (11 páginas servidas ao OBS por um servidor local). · overlay, sobreposição, monitor 1, click-through, travar, posição, escala, opacidade
- [projeto](features/projeto.md): O que vale em qualquer mudança do Apex AI e os caminhos que cruzam mais de uma área. · geral, arquitetura, fluxo, convenção, racestate, configurações, privacidade
- [telemetria](features/telemetria.md): Lê a SDK do iRacing ou a memória compartilhada do Le Mans Ultimate (ou o simulado de cada um), monta o `RaceState` que o resto do app consome e guarda o histórico de voltas por carro, pista e ambiente. · telemetria, iracing, lmu, sdk, irsdk, racestate, combustível, consumo
- [voz](features/voz.md): Tudo entre o microfone e a caixa de som: escuta por palavra de chamada ou Push-to-Talk, transcrição, síntese da voz do engenheiro e fila de reprodução com prioridade e interrupção. · voz, microfone, escuta, palavra de chamada, wake word, apex, push-to-talk, ptt
