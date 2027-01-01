## Onde a mudança entra (nome de overlay; os ids não mudam)
Não há tabela única de nomes: são 9 listas escritas à mão. Ids iguais em src/actions/command_router.py:28 (VALID_OVERLAY_IDS), src/main.py:182 (_ALL_OVERLAY_IDS), src/ui/desktop_v2.py:57 (OVERLAY_IDS), src/ui/desktop/overlays.py:37 (padrões de posição).
1. frontend/src/views/OverlaysObsView.tsx:6 `OVERLAY_LIST: Array<{ id; title; desc }>`: :7 'Standings BO2', :8 'Relative BO2', :9 'Spotter + Rejoin', :10 'Inputs 60 Hz', :11 'Radar Forza', :12 'Pit Lane Bar', :13 'Delta Bar F1', :14 'Delta Frente & Trás', :15 'Mini Combustível', :16 'Mapa da Pista' (desc '... + Pit Exit Ghost'), :17 'Legenda do Rádio'. O title vira aria-label `Overlay ${item.title}`.
2. Mesma tela: :149 'Travados (click-through)' / 'Destravados (arrastar no jogo)'; :169 texto de ajuda "Travados"; :213 'Linhas no Standings'. A lista do OBS nessa tela vem de `state?.obs.specs` (rótulo do Python, item 3), não de OVERLAY_LIST.
3. src/obs/overlay_server.py:37 `OBS_OVERLAY_SPECS: tuple[tuple[str, str, int, int], ...]` (id, rótulo, w, h): :38 "Standings BO2 (Grid + Bandeiras + ±iR)", :39 "Relative BO2 (Cores de volta + SOF)", :42 "Radar de Proximidade (Forza Style)", :43 "Pit Lane Bar (Velocidade + Limite + Reparos)", :44 "Delta Bar F1 (Melhor + Ótimo)", :47 "Mapa da Pista + Pit Exit Ghost". Usam: overlay_server.py:827 (página índice), src/ui/web_bridge.py:532 (manda à tela React), src/ui/desktop/settings_dialog.py:410.
4. src/ui/desktop/settings_dialog.py:46 `LEGACY_OVERLAY_LABELS: tuple[tuple[str, str], ...]`: :47 "Standings BO2 (...)", :52 "Pit Lane Bar (...)", :53 "Delta Bar F1 (...)", :50 e :51 Inputs Telemetry / "Radar de Proximidade (Centro · Forza Style)", :56 "Mapa da Pista + Pit Exit Ghost". Usam: settings_dialog.py:296 e src/ui/desktop/window.py:946 (menu da janela antiga). Também :322 "Linhas no Standings (6–20):" e :335 "(quando travado é click-through)".
5. src/ui/desktop/overlays.py:186-196 títulos das janelas nativas, em maiúsculas: "STANDINGS BO2", "RELATIVE BO2", "SPOTTER / REJOIN", "INPUTS 60HZ", "RADAR PROXIMIDADE", "PIT LANE BAR", "DELTA BAR F1", "DELTA FRENTE & TRÁS", "MINI COMBUSTÍVEL", "MAPA DA PISTA"; só apex_ai usa constante (src/obs/radio_caption.py:15 OVERLAY_TITLE). O título vai para setWindowTitle (overlays.py:82 `Apex AI — {title}`) e para a etiqueta overlays.py:133 `⠿ ARRASTE: {self.overlay_title}`.
6. src/ui/desktop/window.py:974 "🔒 Travar posições (click-through)" e :981 "🔒 Travar Overlays (click-through)".
7. src/ui/desktop/help_dialog.py:601 "9 overlays (Radar Forza, Pit Lane, Delta F1, Mini Comb., Mapa da Pista + Pit Exit Ghost)", :693 ("Standings BO2", ...) e vizinhos "Relative BO2", "Inputs 60 Hz", :711 "trava (click-through)".
8. Ajuda React: frontend/src/views/HelpView.tsx:388 e :504 ("11 overlays (Standings multiclasse, Relative, Delta Frente & Trás, Inputs 60 Hz ...)"). Telas, não overlays, mas mesmo nome: frontend/src/views/GridMapView.tsx:30 'Standings BO2 Completo' / 'Relative ao Redor', :78 'Projeção ao vivo + Pit Exit Ghost'; frontend/src/views/AllInOneDashboardView.tsx:732 'Standings' / 'Relative'.
9. README.md:57 (click-through), :59 e :61 (tabela e alt das imagens), :81 (lista do Monitor 1), :167, :171, :172, :173, :176 (lista do OBS com tamanho).

## Voz (src/actions/spoken.py não tem nada de overlay: li as assinaturas, nenhuma serve aqui)
- Nome falado: command_router.py:41 `OVERLAY_LABELS` ("overlay de grid", "overlay de relative", "overlay de spotter e rejoin", "overlay de inputs", "radar de proximidade", "overlay de pit lane", "barra de delta", "delta frente e trás", "mini overlay de combustível", "mapa da pista", "legenda do rádio", "todos os overlays").
- Gênero: command_router.py:580 `_FEMININE_OVERLAYS = frozenset({"delta_bar", "apex_ai"})`; a frase sai em :1707-1709 (rótulo + "ativad"/"ocultad" + o/a/os). Nome novo feminino ("tabela de posições", "barra do box") tem de entrar aqui.
- Reconhecimento por palavra solta em `norm` (sem acento), command_router.py:1362-1407: standings = grid|standing|standings|classificacao|tabela; relative = relative|relativo(s); inputs = inputs|input|pedais|pedal; radar = radar|proximidade; pit_lane = "pit lane"|pitlane|"barra de pit"|"barra do pit"|limitador; delta_bar = "barra de delta"|"delta bar"|delta; mini_fuel = "mini combustivel"|"overlay de combustivel"|"mini fuel"; track_map = "mapa da pista"|"track map".
- Como a legenda aceitou nome novo sem perder os antigos: uma alternativa a mais no mesmo `if`, command_router.py:1404 (`\blegendas?\b`, comentário "o nome novo; os antigos seguem valendo"); e a palavra entra na lista de guarda contra falso positivo em :1410-1447. Repetir isso para cada nome novo.
- Resposta de erro cita nomes: command_router.py:604.
- Prompt da IA: src/ai/strategist.py:151 e :178 listam só ids; :151 traz a glosa '"apex_ai" é a legenda do rádio'. Abrir depois se o nome novo precisar de glosa.
- Vocabulário do STT: src/audio/local_stt.py:37 ("overlay, grid, relative, radar") e :42 ("inputs, 60 Hz, Apex AI ao vivo, legenda do rádio"); constante RACING_STT_PROMPT usada em :175 e :285. Nome novo em português entra aqui.

## Formatadores de frontend/src/config/format.ts (saída exata)
- :13 NO_DATA '--'; :14 NO_LAP_TIME '-:--.---'; :36 UNITS (laps 'v', lap_number 'V', liters 'L', seconds 's'); :48 DIGITS (gap 1, delta 3, laps 1, liters 1, percent 0).
- :102 `fmtNumber(v: Num, digits = 0): string` vírgula decimal, ausente "--", nunca "-0"; :110 `fmtSigned` põe "+" só se o arredondado for positivo.
- Gap: :188 `fmtGap(v, signed = false)` "1,2" / "+1,2" / "-0,8" sem unidade; :193 `fmtGapToLeader(v)` "+1,2" ou "--" (zero e negativo viram "--"); :198 `fmtGapSeconds(v)` "+1,2 s"; :206 `standingsGapCell(row: {pos, lap, gap_leader, gap_player}, mode: 'standings' | 'relative'): { text; title: string | null }` (líder mostra "V12", title 'sem diferença medida ainda' quando "--").
- Delta: :222 `fmtDelta(v)` "+0,123 s". Margem: :144 `fmtLapsSigned(v)` (voltas com sinal) e :127 `fmtLitersSigned`.
- Tempo de volta: :251 `fmtLapTime(sec)` "1:23.456" (única grandeza com ponto), ausente ou <= 0 vira "-:--.---"; :259 `fmtLapClock(sec)` "1:23.45", ausente "--:--" (segundo e terceiro marcadores de vazio, dentro do próprio módulo).
- "--" com motivo: :90-92 REASON_NO_SIM 'sem simulador conectado', REASON_NO_LAP 'complete uma volta', REASON_NO_LAP_LIMIT 'sessão sem limite de voltas'; :315 `fuelMissingReason(field: FuelField, ctx: {connected, avg, range, margin}): string | null`; :332 `fuelMissingHint(ctx, fields?)` "Sem autonomia, margem: complete uma volta"; :347 `lapMissingReason(value, connected)`; :353 `deltaMissingReason(value, connected)` (zero é valor).
- Tendência: NÃO existe formatador (procurei tend|trend em format.ts, nada). Cor de gap/margem também não está no módulo.

## O que src/ui/vocabulary.py já espelha
- :10 NO_DATA, :13 TIRE_CORNERS, :21 TIRE_COMPOUNDS, :30 UNITS, :42 DIGITS, :57 ENVIRONMENT_LABELS, :65 SDK_WHEELS, :67 DEMO_MODE_LABEL, :70 `format_number(value: float | None, digits: int = 0) -> str`.
- NÃO espelha: fmtSigned, fmtGap*, fmtDelta, fmtLapTime, fmtLapClock, NO_LAP_TIME, REASON_*, *MissingReason. Overlay nativo e OBS que quiser o mesmo formato precisa deles aqui, com teste de igualdade.
- Teste de igualdade: tests/test_vocabulario_numeros.py:103 roda o format.ts de verdade com node (`_ts`, :55, `--input-type=module-typescript`) e compara por `==` as tabelas inteiras (:109-114); :205 SDK_WHEELS; :398-409 compara `format_number` com `fmtNumber` amostra a amostra. Tabela nova espelhada entra nessa expressão.

## Testes que prendem nomes
- tests/test_legenda_radio.py:527-548 é o modelo de "mesmo nome em todas as listas": confere OVERLAY_TITLE, OBS_OVERLAY_SPECS, LEGACY_OVERLAY_LABELS, OVERLAY_LABELS, _FEMININE_OVERLAYS, README, a linha exata de OverlaysObsView.tsx, HelpView ("Mini Combustível e Legenda do Rádio)"), o prompt e o <title> do OBS.
- tests/test_interface_legibilidade.py:381-393: exatamente 2 chaves em OverlaysObsView.tsx, com role="switch", `aria-label={`Overlay ${item.title}`}` nos primeiros 500 caracteres do card e 'aria-label="Cards dinâmicos na Legenda do Rádio"'.
- Nome falado preso: tests/test_respostas_naturais.py:301-304 ("barra de delta ativada", "radar de proximidade ativado"), tests/test_overlay_voice_and_fixes.py:58 ("overlay de grid ocultado"), tests/test_oval_audit_and_v2_polish.py:180, tests/test_overlays_v2_and_tray.py:66-67 (frases reconhecidas).
- Contagem e ids: tests/test_falhas_e_atualizacao.py:452-461, tests/test_telas_e_overlays.py:82, tests/test_revisao_overlays_qt.py:380-388 (ids de LEGACY_OVERLAY_LABELS e rótulo não vazio).
- Nenhum teste cita "Standings BO2", "Radar Forza", "Delta Bar F1", "Pit Lane Bar" nem "ARRASTE": renomear não quebra teste, e também nada prova a igualdade hoje.

## O que a varredura proíbe em TSX (tests/test_interface_legibilidade.py)
- :118 letra em px: `text-[Npx]`, `fontSize: N` ou 'Npx' em linha, `.font = '...px'` de canvas, e `text-[N em|pt|%|vw|vh|ch]` (regex em :43-47).
- :170 tamanho abaixo de 0,6875 rem (11 px) em qualquer .ts/.tsx/.css; nomes do Tailwind só de text-min a text-7xl.
- :252 `outline-none`, `outline: none`, `outline-0`; :480 `disabled:opacity-` (desativado não usa opacidade); :381 chave desenhada sem role switch.
- tests/test_vocabulario_numeros.py:371 proíbe `toFixed(` nas telas de NUMBER_SCREENS (:33); OverlaysObsView.tsx não está nessa lista.

## Armadilhas
- O id do OBS é "spotter" (overlay_server.py:41) e o nativo é "spotter_rejoin" (command_router.py:31): não casar listas por id sem tratar esse par.
- O prompt da IA (strategist.py:151 e :178) não lista "gap_rivals", que existe em VALID_OVERLAY_IDS (command_router.py:36).
- "tabela" e "classificacao" já ativam standings (command_router.py:1362) e "delta" sozinho ativa delta_bar (:1385): nome novo com "delta" ou "barra" pode cair no overlay errado; gap_rivals é testado antes justamente por isso (:1376-1382).
- O rótulo do OBS e o da tela antiga têm parênteses descritivos diferentes entre si (overlay_server.py:46 x settings_dialog.py:55); o teste da legenda só confere o começo (`startswith`).
- docs/archive/SPEC-20261231-2144-interface-vocabulario-numeros/main.md:67-72 deixou overlays nativos e OBS fora do formato único; é esta SPEC que os traz.
