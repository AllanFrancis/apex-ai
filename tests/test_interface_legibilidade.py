"""Legibilidade e teclado das telas React: letra em rem com minimo de 11 px, foco visivel, Esc,
leitor de tela, controle desativado com contraste medido e lista de atalhos na Ajuda.

As telas nao sao renderizadas nos testes: as provas varrem `frontend/src` inteiro, para o problema
nao voltar num arquivo novo, e avaliam as funcoes puras pelo node."""
from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
SRC = FRONTEND / "src"

MIN_REM = 0.6875  # 11 px na escala 100 (16 px por rem)

# Telas de corrida: onde o piloto le com o carro andando
RACE_SCREENS = (
    "views/PitWallView.tsx",
    "views/FocusModeView.tsx",
    "views/AllInOneDashboardView.tsx",
    "views/CompanionDashView.tsx",
    "views/GridMapView.tsx",
    "components/TopBar.tsx",
    "components/VoiceOrbDock.tsx",
    "components/StandingsTable.tsx",
    "components/TrackMapCanvas.tsx",
    "components/VoiceStatus.tsx",
    "components/StaleDataBanner.tsx",
    "components/RadioFeedExtras.tsx",
    "components/InputsCanvas.tsx",
    "components/FlagBadge.tsx",
    "components/Sidebar.tsx",
)

# Letra em pixel fixo: classe do Tailwind, CSS, estilo em linha e fonte de canvas
PX_CLASS = re.compile(r"text-\[\d*\.?\d+px\]")
PX_CSS = re.compile(r"font-size\s*:[^;\n]*\d\s*px")
PX_INLINE = re.compile(r"fontSize\s*[:=]\s*\{?\s*(?:\d|['\"`]\s*\d*\.?\d+\s*px)")
PX_CANVAS = re.compile(r"\.font\s*=\s*['\"`][^'\"`\n]*\d\s*px")
OTHER_UNIT_CLASS = re.compile(r"text-\[\d*\.?\d+(?:em|pt|%|vw|vh|ch)\]")
REM_CLASS = re.compile(r"text-\[(\d*\.?\d+)rem\]")
REM_CSS = re.compile(r"font-size\s*:\s*(\d*\.?\d+)rem")
REM_INLINE = re.compile(r"fontSize\s*[:=]\s*\{?\s*['\"`](\d*\.?\d+)rem")
# Estilo em linha so pode medir a letra em rem (ou na porcentagem da escala do All-in-One)
INLINE_OTHER_UNIT = re.compile(r"fontSize\s*[:=]\s*\{?\s*['\"`]\d*\.?\d+(?:em|pt|vw|vh|ch)\b")
# A unica medida de letra em px: a base que o "Tamanho da Fonte" multiplica
ROOT_FONT_RULE = "font-size: calc(16px * var(--font-scale, 1));"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8").replace("\r\n", "\n")


def _source(rel: str) -> str:
    return _read(SRC / rel)


def _files(*suffixes: str) -> list[Path]:
    found = sorted(p for p in SRC.rglob("*") if p.is_file() and p.suffix in suffixes)
    assert len(found) > 20 or suffixes == (".css",), "a varredura nao achou as telas"
    return found


def _rel(path: Path) -> str:
    return path.relative_to(SRC).as_posix()


def _hits(pattern: re.Pattern[str], suffixes: tuple[str, ...], allow: str = "") -> list[str]:
    hits = []
    for path in _files(*suffixes):
        for n, line in enumerate(_read(path).split("\n"), 1):
            if pattern.search(line) and not (allow and allow in line):
                hits.append(f"{_rel(path)}:{n}: {line.strip()[:120]}")
    return hits


def _ts(module: str, expr: str) -> Any:
    """Avalia `expr` com as exportacoes de `frontend/src/<module>` em `m`."""
    node = shutil.which("node")
    assert node, "node e necessario para conferir as funcoes puras da interface"
    script = f"import * as m from './frontend/src/{module}';console.log(JSON.stringify({expr}))"
    out = subprocess.run(
        [node, "--no-warnings", "--input-type=module-typescript", "-e", script],
        capture_output=True, text=True, encoding="utf-8", cwd=ROOT, timeout=30,
    )
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


# --- interface/texto-segue-escala-de-fonte


@pytest.mark.parametrize(
    ("pattern", "bad", "good"),
    [
        (PX_CLASS, 'className="text-[11.5px] font-bold"', 'className="text-[0.75rem] px-[2px]"'),
        (PX_CSS, "  font-size: 12px;", "  font-size: 0.72rem;"),
        (PX_INLINE, "style={{ fontSize: 12 }}", "fontSize: `${fontScale}%`,"),
        (PX_INLINE, "style={{ fontSize: '9px' }}", "style={{ fontSize: '0.75rem' }}"),
        (PX_INLINE, "<text fontSize={10}>", "<text fontSize=\"0.7rem\">"),
        (PX_CANVAS, "ctx.font = 'bold 9.5px \"Google Sans\", sans-serif';", "ctx.font = canvasFont('bold', 0.75, fs);"),
        (OTHER_UNIT_CLASS, 'className="text-[0.6em]"', 'className="text-[0.75rem]"'),
    ],
)
def test_a_varredura_reconhece_pixel_fixo(pattern: re.Pattern[str], bad: str, good: str) -> None:
    """interface/texto-segue-escala-de-fonte: a varredura pega cada forma de letra em px e deixa passar a medida em rem."""
    assert pattern.search(bad)
    assert not pattern.search(good)


def test_nenhum_texto_em_pixel_fixo() -> None:
    """interface/texto-segue-escala-de-fonte: em frontend/src nao ha letra em px, fora a base do html."""
    code = (".ts", ".tsx")
    assert _hits(PX_CLASS, code) == []
    assert _hits(PX_INLINE, code) == []
    assert _hits(PX_CANVAS, code) == []
    assert _hits(OTHER_UNIT_CLASS, code) == []
    assert _hits(PX_CSS, (".css",), allow=ROOT_FONT_RULE) == []
    # a excecao e uma linha so, e e ela que faz o rem seguir o "Tamanho da Fonte"
    css = _source("index.css")
    assert css.count(ROOT_FONT_RULE) == 1
    assert re.search(r"html \{\n    " + re.escape(ROOT_FONT_RULE), css)
    assert "document.documentElement.style.setProperty('--font-scale', String(fontScale / 100));" in _source("App.tsx")


def test_canvas_do_mapa_segue_a_escala() -> None:
    """interface/texto-segue-escala-de-fonte: letra e raio do marcador do mapa multiplicam a escala do :root."""
    canvas = _source("components/TrackMapCanvas.tsx")
    assert "document.documentElement.style.getPropertyValue('--font-scale')" in canvas
    assert 'return `${weight} ${rem * 16 * scale}px "Google Sans", sans-serif`;' in canvas
    assert "const fs = rootFontScale();" in canvas
    fonts = re.findall(r"ctx\.font = (.+);", canvas)
    assert len(fonts) == 4 and all(f.startswith("canvasFont(") and f.endswith(", fs)") for f in fonts)
    # o marcador cresce com a letra que vai dentro dele
    assert "(showNums ? 10.5 : 4.5) * fs" in canvas and "(showNums ? 12 : 6.4) * fs" in canvas
    # nenhum outro canvas escreve texto
    writers = [_rel(p) for p in _files(".ts", ".tsx") if "fillText(" in _read(p)]
    assert writers == ["components/TrackMapCanvas.tsx"]


# --- interface/letra-minima-11px


def _small_sizes(text: str) -> list[float]:
    found = REM_CLASS.findall(text) + REM_CSS.findall(text) + REM_INLINE.findall(text)
    return [float(v) for v in found if float(v) < MIN_REM]


def test_limite_de_11_px_dos_dois_lados() -> None:
    """interface/letra-minima-11px: 0,6875 rem e 11 px na escala 100; logo abaixo a varredura acusa."""
    assert MIN_REM * 16 == 11
    assert _small_sizes('class="text-[0.6875rem] text-[0.75rem]"') == []
    assert _small_sizes('class="text-[0.68rem]"') == [0.68]
    assert _small_sizes("font-size: 0.55rem;") == [0.55]
    # estilo em linha tambem conta
    assert _small_sizes("style={{ fontSize: '0.5rem' }}") == [0.5]
    assert _small_sizes('<text fontSize="0.6rem">') == [0.6]
    assert _small_sizes("style={{ fontSize: '0.75rem' }}") == []
    assert INLINE_OTHER_UNIT.search("style={{ fontSize: '0.6em' }}")
    assert not INLINE_OTHER_UNIT.search("style={{ fontSize: '0.75rem' }}")


def test_nenhum_texto_abaixo_de_11_px() -> None:
    """interface/letra-minima-11px: nenhum tamanho abaixo de 0,6875 rem em tela nenhuma, e o menor e a classe text-min."""
    small = {_rel(p): _small_sizes(_read(p)) for p in _files(".ts", ".tsx", ".css")}
    assert {k: v for k, v in small.items() if v} == {}
    assert _hits(INLINE_OTHER_UNIT, (".ts", ".tsx")) == []
    config = _read(FRONTEND / "tailwind.config.js")
    assert re.search(r"fontSize: \{\n\s+min: '0\.6875rem',\n\s+\},", config)
    # os nomes de tamanho do Tailwind em uso comecam em text-xs (0,75 rem)
    named = set()
    for path in _files(".ts", ".tsx"):
        named |= set(re.findall(r"(?<![\w-])text-(min|xs|sm|base|lg|xl|[2-9]xl)\b", _read(path)))
    assert "min" in named and named <= {"min", "xs", "sm", "base", "lg", "xl", "2xl", "3xl", "4xl", "5xl", "6xl", "7xl"}
    # o canvas do mapa usa o mesmo piso
    canvas = _source("components/TrackMapCanvas.tsx")
    assert "const MAP_LABEL_REM = 0.6875;" in canvas
    literal = [float(v) for v in re.findall(r"canvasFont\('[^']+', (\d*\.?\d+), fs\)", canvas)]
    assert literal == [0.75]


@pytest.mark.parametrize("screen", RACE_SCREENS)
def test_tela_de_corrida_sem_letra_miuda(screen: str) -> None:
    """interface/letra-minima-11px: cada tela de corrida, uma a uma, sem px fixo e sem texto abaixo de 11 px."""
    text = _source(screen)
    assert _small_sizes(text) == []
    assert not PX_CLASS.search(text) and not PX_INLINE.search(text) and not PX_CANVAS.search(text)


def test_temas_do_all_in_one_so_trocam_cores() -> None:
    """interface/letra-minima-11px: nenhum tema do All-in-One muda o tamanho da letra, e a escala propria vai de 85 a 135."""
    fields = set(_ts("views/allInOneThemes.ts", "m.ALL_IN_ONE_COLOR_FIELDS.map((f) => f.key)"))
    presets = _ts("views/allInOneThemes.ts", "m.ALL_IN_ONE_PRESETS.map((p) => [p.id, p.palette])")
    assert len(presets) >= 6
    for preset_id, palette in presets:
        assert set(palette) == fields, preset_id
        assert all(re.fullmatch(r"#[0-9a-fA-F]{6}", str(v)) for v in palette.values()), preset_id
        resolved = _ts("views/allInOneThemes.ts", f"m.resolveAllInOnePalette({{preset: {json.dumps(preset_id)}}})")
        assert resolved["fontScale"] == 100 and resolved["density"] == "normal", preset_id
    scales = _ts(
        "views/allInOneThemes.ts",
        "[50, 85, 100, 135, 400, 'x'].map((s) => m.resolveAllInOnePalette({font_scale: s}).fontScale)",
    )
    assert scales == [85, 85, 100, 135, 135, 100]
    # o arquivo de temas nao fala de tamanho de letra
    themes = _source("views/allInOneThemes.ts")
    assert not re.search(r"\d\s*rem\b|\dpx|fontSize|font-size|text-\[", themes)


# --- interface/barra-lateral-com-nome


def test_barra_lateral_mostra_o_nome_ao_focar() -> None:
    """interface/barra-lateral-com-nome: nome ao passar o mouse e ao focar pelo teclado; o selo diz SEM IA, nunca OFF."""
    side = _source("components/Sidebar.tsx")
    assert "const FOCUS_TIP = 'group-focus-visible:opacity-100 group-focus-visible:translate-x-0';" in side
    # logo, itens da navegacao e botao de tema: os tres rotulos aparecem com o foco
    assert side.count("${FOCUS_TIP}") == 3
    assert side.count("group-hover:opacity-100") == 3
    assert side.count("<button") == 3 and side.count("aria-label=") == 3
    assert "{aiConfigured ? 'IA' : 'SEM IA'}" in side
    assert "OFF" not in side and "offline" not in side.lower()
    # o rotulo do logo nao e cortado pelo proprio botao
    logo = side[side.index('title="Apex AI — Pit Wall"'):side.index("<nav")]
    assert "overflow-hidden" not in logo and "Pit Wall\n        </span>" in logo


# --- interface/foco-visivel


def test_foco_visivel_global() -> None:
    """interface/foco-visivel: contorno de 2 px na cor de destaque para quem anda pelo teclado, e nada o apaga."""
    css = _source("index.css")
    assert re.search(
        r"\n:focus-visible \{\n  outline: 2px solid var\(--accent-sky\);\n  outline-offset: 2px;\n\}", css
    )
    # grupo que corta o que sai dele (A- e A+ do topo, seletores do All-in-One): o contorno vai para dentro
    assert re.search(r"\n\.overflow-hidden > :focus-visible \{\n  outline-offset: -2px;\n\}", css)
    top = _source("components/TopBar.tsx")
    group = top[top.index('title="Ajustar tamanho da fonte (85% a 135%)"') - 120:][:120]
    assert "overflow-hidden" in group
    # o unico `outline: none` e o do clique do mouse
    removed = re.findall(r"([^{}\n]+) \{[^{}]*outline:\s*(?:none|0)\b[^{}]*\}", css)
    assert [sel.strip() for sel in removed] == [":focus:not(:focus-visible)"]
    assert _hits(re.compile(r"outline-none|outline:\s*['\"]?none|outline-0\b"), (".ts", ".tsx")) == []


# --- interface/esc-fecha-menus

# Modais que o tratador de teclado do App fecha, e por qual chamada
CLOSED_BY_APP = {
    "components/UpdateModal.tsx": "setUpdateOpen(false);",
    "components/DiscordWelcomeModal.tsx": "setDiscordOpen(false);",
    "components/FirstRunWizard.tsx": "escapeWelcomeRef.current();",
    "components/ReleaseVideoModal.tsx": "escapeWelcomeRef.current();",
    "components/WhatsNewTourModal.tsx": "escapeWelcomeRef.current();",
}


def test_todo_menu_e_dialogo_fecha_com_esc() -> None:
    """interface/esc-fecha-menus: arquivo com role menu ou dialog trata Esc, ou e fechado pelo tratador do App."""
    app = _source("App.tsx")
    handler = app[app.index("} else if (e.key === 'Escape') {"):app.index("window.addEventListener('keydown', onKey);")]
    layered = [p for p in _files(".tsx") if re.search(r'role="(?:menu|dialog)"', _read(p))]
    assert len(layered) >= 7
    for path in layered:
        rel = _rel(path)
        if rel in CLOSED_BY_APP:
            assert CLOSED_BY_APP[rel] in handler, rel
        else:
            assert "e.key === 'Escape'" in _read(path) or "e.key !== 'Escape'" in _read(path), rel
    # o mesmo Esc continua saindo do Modo Foco e do All-in-One
    assert "setFocusModeDesktop(false);" in handler and "setAllInOneDesktop(false);" in handler
    assert _ts("config/uiGuards.ts", "[m.escapeWelcomeAction(false,false,true), m.escapeWelcomeAction(true,false), m.escapeWelcomeAction(false,true), m.escapeWelcomeAction(false,false)]") == [
        "wizard", "video", "tour", None,
    ]
    aio = _source("views/AllInOneDashboardView.tsx")
    assert "if (e.key === 'Escape' && drawerOpen) {" in aio


def test_esc_fecha_o_menu_de_vozes_e_devolve_o_foco() -> None:
    """interface/esc-fecha-menus: o menu de vozes fecha com Esc e o foco volta ao botao que o abriu."""
    dock = _source("components/VoiceOrbDock.tsx")
    effect = dock[dock.index("if (!menuOpen) return;"):dock.index("}, [menuOpen]);")]
    assert re.search(
        r"if \(e\.key !== 'Escape'\) return;\n\s+setMenuOpen\(false\);\n\s+menuButtonRef\.current\?\.focus\(\);", effect
    )
    assert "document.addEventListener('keydown', onKey);" in effect
    assert "document.removeEventListener('keydown', onKey);" in effect
    button = dock[dock.index("ref={menuButtonRef}"):][:200]
    assert 'aria-haspopup="menu"' in button and "aria-expanded={menuOpen}" in button


def test_esc_cancela_o_pedido_de_pin_do_celular() -> None:
    """interface/esc-fecha-menus: no painel do celular o Esc faz o mesmo que o Cancelar, e so com o pedido aberto."""
    dash = _source("views/CompanionDashView.tsx")
    assert re.search(r"const cancelPin = \(\) => \{\n\s+setPinModalOpen\(false\);\n\s+setPendingAction\(null\);\n\s+\};", dash)
    effect = dash[dash.index("if (!pinModalOpen) return;"):dash.index("}, [pinModalOpen]);")]
    assert "if (e.key === 'Escape') cancelPin();" in effect and "removeEventListener('keydown', onKey)" in effect
    assert "onClick={cancelPin}" in dash


# --- interface/leitor-de-tela-voz-e-chaves


def test_voz_anunciada_em_toda_rota() -> None:
    """interface/leitor-de-tela-voz-e-chaves + interface/fase-da-voz-em-toda-tela: fase e ultima fala em regioes aria-live, em toda rota."""
    status = _source("components/VoiceStatus.tsx")
    announcer = status[status.index("export const VoiceAnnouncer"):]
    assert announcer.count('aria-live="polite"') == 2 and announcer.count('aria-atomic="true"') == 2
    assert 'className="visually-hidden"' in announcer
    # o texto anunciado e o rotulo unico da fase, o mesmo que as telas mostram
    assert "{voicePhaseLabel(voice)}" in announcer and "{lastSpokenAnnouncement(feed)}" in announcer
    css = _source("index.css")
    hidden = css[css.index(".visually-hidden {"):][:260]
    assert "position: absolute;" in hidden and "clip: rect(0, 0, 0, 0);" in hidden and "display: none" not in hidden
    app = _source("App.tsx")
    assert "const voiceAnnouncer = <VoiceAnnouncer voice={state?.voice} feed={state?.feed} />;" in app
    # painel do celular, Foco avulso, All-in-One (janela e dentro do painel), Foco do painel e painel principal
    assert app.count("{voiceAnnouncer}") == 6 == app.count("{staleBanner}")
    assert _ts("config/voiceState.ts", "[m.voicePhaseLabel({phase: 'hearing'}), m.voicePhaseLabel(null)]") == [
        _ts("config/voiceState.ts", "m.VOICE_PHASE_LABELS.hearing"), "MICROFONE DESLIGADO",
    ]


@pytest.mark.parametrize(
    ("feed", "expected"),
    [
        (None, ""),
        ([], ""),
        ([{"type": "pilot", "kind": "pilot", "text": "quanto falta"}], ""),
        ([{"type": "engineer", "text": " Faltam 12 voltas. "}], "Faltam 12 voltas."),
        ([{"type": "alert", "text": "Bandeira amarela no setor 2"}], "Bandeira amarela no setor 2"),
        # a fala do piloto e o aviso de sistema que vieram depois nao apagam a ultima fala
        ([{"type": "engineer", "text": "Box nesta volta"}, {"type": "pilot", "text": "ok"}, {"type": "system", "text": "IA sem cota"}],
         "Box nesta volta"),
        ([{"type": "engineer", "text": "primeira"}, {"type": "alert", "text": "segunda"}], "segunda"),
        ([{"type": "engineer", "text": "primeira"}, {"type": "engineer", "text": "   "}], "primeira"),
        # registro antigo, sem tipo: a fala vem pela chave da fila
        ([{"kind": "radio", "key": "ai_reply_3", "text": "antiga"}], "antiga"),
        ([{"kind": "pit", "text": "combustivel ajustado"}], ""),
    ],
)
def test_ultima_fala_para_o_leitor_de_tela(feed: Any, expected: str) -> None:
    """interface/leitor-de-tela-voz-e-chaves: a ultima fala do engenheiro ou alerta; piloto e sistema nao contam."""
    assert _ts("config/radioFeed.ts", f"m.lastSpokenText({json.dumps(feed)})") == expected


@pytest.mark.parametrize(
    ("feed", "expected"),
    [
        (None, ""),
        ([{"type": "pilot", "id": 3, "text": "ok"}], ""),
        ([{"type": "engineer", "id": 4, "text": "Box nesta volta"}], "Box nesta volta"),
        ([{"type": "engineer", "id": 5, "text": "Box nesta volta"}], "Box nesta volta\u00a0"),
        # sem numero, ou numero que nao e inteiro: o texto puro
        ([{"type": "alert", "text": "Bandeira amarela"}], "Bandeira amarela"),
        ([{"type": "alert", "id": "x", "text": "Bandeira amarela"}], "Bandeira amarela"),
        ([{"type": "alert", "id": 2.5, "text": "Bandeira amarela"}], "Bandeira amarela"),
        ([{"type": "engineer", "id": 7, "text": "fala"}, {"type": "pilot", "id": 8, "text": "ok"}], "fala\u00a0"),
    ],
)
def test_mesma_fala_repetida_e_anunciada_de_novo(feed: Any, expected: str) -> None:
    """interface/leitor-de-tela-voz-e-chaves: a mesma frase em mensagens seguidas muda o texto da regiao e e anunciada."""
    assert _ts("config/radioFeed.ts", f"m.lastSpokenAnnouncement({json.dumps(feed)})") == expected
    # duas mensagens seguidas, com numeros vizinhos e o mesmo texto, nunca dao o mesmo anuncio
    twice = [
        _ts("config/radioFeed.ts", f"m.lastSpokenAnnouncement({json.dumps([{'type': 'alert', 'id': n, 'text': 'Bandeira amarela'}])})")
        for n in (10, 11, 12)
    ]
    assert twice[0] != twice[1] != twice[2] and all(t.strip() == "Bandeira amarela" for t in twice)


def test_chaves_dos_overlays_com_estado() -> None:
    """interface/leitor-de-tela-voz-e-chaves: toda chave liga/desliga desenhada tem role switch, aria-checked e nome."""
    thumb = "rounded-full bg-white shadow"
    drawn = {_rel(p): _read(p).count(thumb) for p in _files(".tsx") if thumb in _read(p)}
    assert drawn == {"views/OverlaysObsView.tsx": 2}
    for rel, count in drawn.items():
        text = _source(rel)
        assert text.count('role="switch"') == count, rel
        assert text.count("aria-checked={") == count, rel
        assert "aria-pressed" not in text, rel
    obs = _source("views/OverlaysObsView.tsx")
    card = obs[obs.index("{OVERLAY_LIST.map((item) => {"):][:500]
    assert "aria-checked={enabled}" in card and "aria-label={`Overlay ${item.title}`}" in card
    assert 'aria-label="Cards dinâmicos na Legenda do Rádio"' in obs


def test_abas_das_configuracoes_pelo_teclado() -> None:
    """interface/leitor-de-tela-voz-e-chaves + interface/configuracoes-por-assunto: papel de aba, painel ligado e setas."""
    parts = _source("components/SettingsParts.tsx")
    tabs = parts[parts.index('role="tablist"'):parts.index("RestoreDefaultsButton")]
    for piece in (
        'role="tab"', "id={settingsTabDomId(tab.id)}", "aria-selected={active === tab.id}",
        "aria-controls={SETTINGS_PANEL_ID}", "tabIndex={active === tab.id ? 0 : -1}",
        "const target = tabKeyTarget(index, e.key, tabs.length);",
        "onChange(tabs[target].id);",
        "document.getElementById(settingsTabDomId(tabs[target].id))?.focus();",
    ):
        assert piece in tabs, piece
    view = _source("views/SettingsView.tsx")
    assert '<div role="tabpanel" id={SETTINGS_PANEL_ID} aria-labelledby={settingsTabDomId(tab)} className="space-y-3.5">' in view
    # o painel abre depois das abas e fecha no fim da tela: todas as secoes ficam dentro dele
    panel_at = view.index('role="tabpanel"')
    assert view.index("<SettingsTabs tabs={tabs} active={tab}") < panel_at < view.index("{tab === 'voz' && (")
    assert view.rstrip().endswith("      )}\n      </div>\n    </div>\n  );\n};")
    ids = _ts("config/settingsSections.ts", "[m.SETTINGS_PANEL_ID, ...m.SETTINGS_TABS.map((t) => m.settingsTabDomId(t.id))]")
    assert len(ids) == len(set(ids)) == 7


@pytest.mark.parametrize(
    ("index", "key", "count", "expected"),
    [
        (0, "ArrowRight", 6, 1),
        (5, "ArrowRight", 6, 0),   # da ultima volta para a primeira
        (0, "ArrowLeft", 6, 5),    # da primeira volta para a ultima
        (3, "ArrowLeft", 6, 2),
        (4, "Home", 6, 0),
        (1, "End", 6, 5),
        (2, "Enter", 6, None),
        (2, "Tab", 6, None),
        (2, "ArrowDown", 6, None),
        (0, "ArrowRight", 1, 0),
        (0, "ArrowRight", 0, None),
    ],
)
def test_setas_das_abas(index: int, key: str, count: int, expected: int | None) -> None:
    """interface/leitor-de-tela-voz-e-chaves: seta esquerda/direita, Home e End escolhem a aba; outra tecla nao mexe."""
    assert _ts("config/uiGuards.ts", f"m.tabKeyTarget({index}, {json.dumps(key)}, {count})") == expected


# --- interface/desativado-com-contraste


def _theme_vars(theme: str) -> dict[str, str]:
    css = _source("index.css")
    block = css[css.index(f":root[data-theme='{theme}'] {{"):]
    block = block[:block.index("\n}")]
    return dict(re.findall(r"(--[\w-]+):\s*([^;]+);", block))


def test_contraste_wcag_por_funcao_pura() -> None:
    """interface/desativado-com-contraste: a formula do WCAG, nos extremos e num valor conhecido."""
    def ratio(a: Any, b: Any) -> Any:
        return _ts("config/uiGuards.ts", f"m.contrastRatio({json.dumps(a)}, {json.dumps(b)})")

    assert ratio("#000000", "#ffffff") == pytest.approx(21.0)
    assert ratio("#ffffff", "#000000") == pytest.approx(21.0)
    assert ratio("#336699", "#336699") == pytest.approx(1.0)
    assert ratio("#777777", "#ffffff") == pytest.approx(4.48, abs=0.01)
    assert ratio("#767676", "#FFFFFF") == pytest.approx(4.54, abs=0.01)
    for bad in ("#fff", "ffffff", "rgba(0,0,0,0.5)", "", None, 12):
        assert ratio(bad, "#ffffff") is None and ratio("#ffffff", bad) is None


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_desativado_tem_contraste_minimo(theme: str) -> None:
    """interface/desativado-com-contraste: texto do controle desativado sobre o fundo dele, pelo menos 3,0:1 em cada tema."""
    minimum = _ts("config/uiGuards.ts", "m.DISABLED_MIN_CONTRAST")
    assert minimum == 3
    colors = _theme_vars(theme)
    text, back = colors["--text-disabled"], colors["--bg-disabled"]
    ratio = _ts("config/uiGuards.ts", f"m.contrastRatio({json.dumps(text)}, {json.dumps(back)})")
    assert ratio is not None and ratio >= minimum, (theme, text, back, ratio)
    # continua parecendo desativado: mais apagado que o texto comum do mesmo tema
    normal = _ts("config/uiGuards.ts", f"m.contrastRatio({json.dumps(colors['--text-primary'])}, {json.dumps(back)})")
    assert ratio < normal


def test_desativado_sem_opacidade() -> None:
    """interface/desativado-com-contraste + interface/botao-sem-acao-desabilitado: cores proprias, nunca opacidade."""
    assert _hits(re.compile(r"disabled:opacity-|:disabled\s*\{[^}]*opacity"), (".ts", ".tsx", ".css")) == []
    css = _source("index.css")
    rule = css[css.index("button:disabled,\n.input-field:disabled {"):]
    rule = rule[:rule.index("}")]
    for line in (
        "background: var(--bg-disabled) !important;", "color: var(--text-disabled) !important;",
        "border-color: var(--border-app) !important;", "cursor: not-allowed;",
    ):
        assert line in rule, line
    assert "opacity" not in rule
    # o texto de dentro do botao nao escapa com cor propria
    assert re.search(r"button:disabled \* \{\n  color: inherit !important;\n\}", css)
    # o painel do celular e escuro fixo: o trecho dele usa as cores do tema escuro, qualquer que seja o tema salvo
    assert "[data-theme='dark'],\n:root,\n:root[data-theme='dark'] {" in css
    assert '<div data-theme="dark" className="relative mobile-app-shell bg-[#06080c]' in _source("views/CompanionDashView.tsx")
    # os dois temas definem as duas cores
    root_dark = css[css.index(":root,\n:root[data-theme='dark'] {"):css.index(":root[data-theme='light'] {")]
    assert "--text-disabled:" in root_dark and "--bg-disabled:" in root_dark
    assert set(_theme_vars("light")) >= {"--text-disabled", "--bg-disabled"}


# --- interface/atalhos-na-ajuda


def test_lista_de_atalhos_diz_onde_cada_um_vale() -> None:
    """interface/atalhos-na-ajuda: F1, Esc e teclado so com a janela em foco; o Push-to-Talk vale com o jogo ativo em foco."""
    shortcuts = _ts("config/shortcuts.ts", "m.SHORTCUTS")
    by_keys = {s["keys"]: s for s in shortcuts}
    assert list(by_keys) == ["F1", "Esc", "Tab / Shift+Tab", "Enter / Espaço", "← → Home End", "Push-to-Talk"]
    assert all(s["does"].strip() for s in shortcuts)
    assert {k: s["scope"] for k, s in by_keys.items()} == {
        "F1": "window", "Esc": "window", "Tab / Shift+Tab": "window", "Enter / Espaço": "window",
        "← → Home End": "window", "Push-to-Talk": "anywhere",
    }
    for game in ("iRacing", "Le Mans Ultimate"):
        assert _ts("config/shortcuts.ts", f"['window','anywhere'].map((s) => m.shortcutScopeLabel(s, '{game}'))") == [
            "Só com a janela do Apex AI em foco", f"Vale também com o {game} em foco",
        ]
    # cada atalho de teclado listado tem quem o trate
    app = _source("App.tsx")
    assert "if (e.key === 'F1') {" in app and "} else if (e.key === 'Escape') {" in app
    # o F1 tira da frente o Modo Foco e o All-in-One, senao a Ajuda abre escondida
    f1 = app[app.index("if (e.key === 'F1') {"):app.index("} else if (e.key === 'Escape') {")]
    assert "setFocusModeDesktop(false);" in f1 and "setAllInOneDesktop(false);" in f1 and "setActiveTab('help');" in f1
    assert "window.addEventListener('keydown', onKey);" in app
    guards = _source("config/uiGuards.ts")
    assert all(f"key === '{k}'" in guards for k in ("ArrowRight", "ArrowLeft", "Home", "End"))


def test_ajuda_mostra_os_atalhos_e_nao_chama_f1_de_global() -> None:
    """interface/atalhos-na-ajuda: a secao Atalhos desenha a lista inteira, e nenhum texto promete F1 fora da janela."""
    help_view = _source("views/HelpView.tsx")
    assert "{ id: 'shortcuts', label: '6. Atalhos', sub: 'Teclado e Push-to-Talk' }," in help_view
    section = help_view[help_view.index("{section === 'shortcuts' && ("):]
    assert "{SHORTCUTS.map((s) => (" in section and "{shortcutScopeLabel(s.scope, game)}" in section
    assert "{s.keys}" in section and "{s.does}" in section
    assert "só funcionam com a janela do Apex AI em foco" in section
    assert "F1 abre a Ajuda, com a janela do Apex AI em foco." in help_view
    promise = re.compile(r"atalho global|F1 a qualquer momento|a qualquer momento para abrir", re.IGNORECASE)
    assert _hits(promise, (".ts", ".tsx")) == []
    assert "Com a janela do Apex AI em foco, pressione F1" in _source("components/WhatsNewTourModal.tsx")
