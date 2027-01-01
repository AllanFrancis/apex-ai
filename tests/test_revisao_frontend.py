"""Revisao do frontend: escala do All-in-One, falhas de carga, Esc nas boas-vindas e campos com rascunho."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend" / "src"
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="node nao instalado")

SETTINGS = {"voice": {"enabled": True}, "audio": {"volume": 80}, "ai": {"providers": []}}
DEVICES = {"inputs": [], "outputs": [], "controllers": []}
DETAIL = {"id": "a", "car": "MX-5", "track": "Okayama", "kpis": {"incidents": 0}, "laps": [], "corner_summary": [], "radio": []}


def _guard(expr: str) -> object:
    script = (
        "import * as g from './frontend/src/config/uiGuards.ts';"
        f"console.log(JSON.stringify({expr}))"
    )
    out = subprocess.run(
        [NODE, "--no-warnings", "--input-type=module-typescript", "-e", script],
        capture_output=True, text=True, encoding="utf-8", cwd=ROOT, timeout=30,
    )
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def _js(value: object) -> str:
    return json.dumps(value)


def _source(rel: str) -> str:
    return (SRC / rel).read_text(encoding="utf-8")


# --- interface/tema-all-in-one-separado


@needs_node
@pytest.mark.parametrize(
    ("route", "all_in_one_open", "app_owns"),
    [
        ("app", False, True),
        ("dash", False, True),
        ("focus", False, True),
        ("allinone", False, False),
        ("app", True, False),
        ("allinone", True, False),
    ],
)
def test_all_in_one_font_scale_is_not_overwritten_by_the_app(route: str, all_in_one_open: bool, app_owns: bool) -> None:
    """interface/tema-all-in-one-separado: com o All-in-One na tela, o painel principal nao grava a escala dele."""
    assert _guard(f"g.appOwnsRootFontScale({_js(route)}, {_js(all_in_one_open)})") is app_owns


def test_app_asks_before_writing_the_root_font_scale() -> None:
    """interface/tema-all-in-one-separado: o efeito do App roda depois do filho e so grava quando a escala e dele."""
    app = _source("App.tsx")
    effect = app[app.index("const ownsFontScale"):app.index("window.addEventListener('popstate'")]
    assert "appOwnsRootFontScale(route, allInOneDesktop)" in effect
    assert effect.index("if (!ownsFontScale) return;") < effect.index("setProperty('--font-scale'")
    assert "[fontScale, ownsFontScale]" in effect  # ao sair do All-in-One a escala do painel volta
    assert app.count("setProperty('--font-scale'") == 1


# --- interface/falha-de-carga-aparece: Configuracoes


@needs_node
def test_settings_load_accepts_only_real_settings() -> None:
    """interface/falha-de-carga-aparece: resposta de erro nao vira configuracao."""
    ok = _guard(f"g.readSettingsLoad(true, {_js(SETTINGS)}, true, {_js(DEVICES)})")
    assert ok == {"kind": "ok", "data": {"settings": SETTINGS, "devices": DEVICES}}

    denied = {"ok": False, "error": "PIN obrigatório"}
    assert _guard(f"g.readSettingsLoad(false, {_js(denied)}, true, {_js(DEVICES)})") == {
        "kind": "error", "message": "PIN obrigatório"}
    # 200 com corpo de erro: a forma decide, nao so o status
    assert _guard(f"g.readSettingsLoad(true, {_js(denied)}, true, {_js(DEVICES)})")["kind"] == "error"
    # falha de rede: sem corpo
    assert _guard(f"g.readSettingsLoad(false, null, true, {_js(DEVICES)})") == {
        "kind": "error", "message": "Não foi possível carregar as configurações."}
    # dispositivos falharam, configuracoes vieram
    assert _guard(f"g.readSettingsLoad(true, {_js(SETTINGS)}, false, null)")["kind"] == "error"
    assert _guard(f"g.readSettingsLoad(true, {_js(SETTINGS)}, true, [])")["kind"] == "error"


@needs_node
@pytest.mark.parametrize(
    "body",
    [None, "texto", [], {}, {"ok": False, "error": "x"}, {"voice": {}}, {"audio": {}}, {"voice": [], "audio": {}},
     {"voice": None, "audio": {}}],
)
def test_settings_shape_is_refused(body: object) -> None:
    """interface/falha-de-carga-aparece: sem `voice` e `audio` a tela quebraria ao ler `cfg.voice.enabled`."""
    assert _guard(f"g.isSettingsPayload({_js(body)})") is False


@needs_node
def test_save_is_confirmed_only_with_the_applied_settings() -> None:
    """interface/falha-de-carga-aparece: "salvas" so com as configuracoes devolvidas pelo app."""
    assert _guard(f"g.readSaveResult({_js({'ok': True, 'settings': SETTINGS})})") == {"kind": "ok", "data": SETTINGS}
    assert _guard(f"g.readSaveResult({_js({'ok': False, 'error': 'JSON inválido'})})") == {
        "kind": "error", "message": "JSON inválido"}
    for res in (None, {}, {"ok": True}, {"ok": True, "settings": {"ok": False}}, {"ok": False, "settings": SETTINGS}):
        got = _guard(f"g.readSaveResult({_js(res)})")
        assert got["kind"] == "error" and got["message"], res


def test_settings_screen_shows_error_and_keeps_the_typed_keys() -> None:
    """interface/falha-de-carga-aparece: erro com "tentar de novo"; chaves so sao limpas depois da confirmacao."""
    view = _source("views/SettingsView.tsx")
    load = view[view.index("const getJson"):view.index("// Acompanha o que muda fora desta tela")]
    assert "readSettingsLoad(s.ok, s.body, d.ok, d.body)" in load
    assert load.index("setLoadError(result.message)") < load.index("replaceCfg(settings)")
    assert "if (!cfg && loadError)" in view and "setLoadSeq((n) => n + 1)" in view and "Tentar de novo" in view

    save = view[view.index("const saveNow = async"):view.index("const saveNowRef")]
    refused = save.index("if (result.kind === 'error')")
    assert save.index("readSaveResult(rawSave)") < refused
    for confirmed_only in ("withoutSentKeys(prev, sent.newKeys)", "withoutSentKeys(prev, sent.removed)", "setSavedMsg('Salvo')"):
        assert save.count(confirmed_only) == 1 and save.index(confirmed_only) > refused
    # Recusa (a falha de rede chega da ponte como `ok: false`) e aviso de salvamento parcial
    assert save.count("showSaveError(") == 2

    eco = view[view.index("const toggleEconomyMode"):view.index("const showSaveError")]
    assert "mergeCfg(result.data)" in eco and "replaceCfg" not in eco  # edicoes nao salvas ficam


# --- interface/falha-de-carga-aparece: Telemetria


@needs_node
def test_session_detail_from_another_selection_is_discarded() -> None:
    """interface/falha-de-carga-aparece: detalhe da sessao A nao aparece com a B selecionada."""
    assert _guard(f"g.readSessionDetail(true, {_js(DETAIL)}, 'a', 'a')") == {"kind": "ok", "data": DETAIL}
    assert _guard(f"g.readSessionDetail(true, {_js(DETAIL)}, 'a', 'b')") == {"kind": "stale"}
    assert _guard(f"g.readSessionDetail(true, {_js(DETAIL)}, 'a', null)") == {"kind": "stale"}
    # erro de sessao que nao e mais a selecionada tambem some, em vez de aparecer na outra
    assert _guard("g.readSessionDetail(false, {error: 'Sessão não encontrada'}, 'a', 'b')") == {"kind": "stale"}


@needs_node
def test_session_detail_error_is_shown_instead_of_rendered() -> None:
    """interface/falha-de-carga-aparece: 404 `{error}` nao vira detalhe (quebrava em `detail.radio.length`)."""
    missing = {"error": "Sessão não encontrada"}
    assert _guard(f"g.readSessionDetail(false, {_js(missing)}, 'a', 'a')") == {
        "kind": "error", "message": "Sessão não encontrada"}
    assert _guard(f"g.readSessionDetail(true, {_js(missing)}, 'a', 'a')")["kind"] == "error"
    assert _guard("g.readSessionDetail(false, null, 'a', 'a')") == {
        "kind": "error", "message": "Não foi possível carregar esta sessão."}
    for field in ("kpis", "laps", "corner_summary", "radio"):
        partial = {k: v for k, v in DETAIL.items() if k != field}
        assert _guard(f"g.readSessionDetail(true, {_js(partial)}, 'a', 'a')")["kind"] == "error", field


@needs_node
def test_debrief_follows_the_selected_session() -> None:
    """interface/falha-de-carga-aparece: debriefing de outra sessao e descartado; erro vira mensagem."""
    done = {"ok": True, "debrief": "Bom ritmo."}
    assert _guard(f"g.readDebrief(true, {_js(done)}, 'a', 'a')") == {"kind": "ok", "data": "Bom ritmo."}
    assert _guard(f"g.readDebrief(true, {_js(done)}, 'a', 'b')") == {"kind": "stale"}
    assert _guard("g.readDebrief(true, {ok: true, debrief: ''}, 'a', 'a')") == {
        "kind": "ok", "data": "Sem dados suficientes para o debriefing."}
    assert _guard("g.readDebrief(false, {error: 'Sessão não encontrada'}, 'a', 'a')") == {
        "kind": "error", "message": "Sessão não encontrada"}
    assert _guard("g.readDebrief(false, null, 'a', 'a')")["kind"] == "error"
    assert _guard("g.readDebrief(true, {ok: false}, 'a', 'a')")["kind"] == "error"


def test_telemetry_screen_checks_every_answer_against_the_selection() -> None:
    """interface/falha-de-carga-aparece: a tela passa a sessao pedida e a selecionada agora, e mostra o erro."""
    view = _source("views/TelemetryView.tsx")
    assert "readSessionDetail(ok, body, requestedId, selectedIdRef.current)" in view
    assert "readDebrief(ok, body, requestedId, selectedIdRef.current)" in view
    assert "selectedIdRef.current = selectedId;" in view
    assert ".then((d) => setDetail(d))" not in view
    for state in ("listError", "detailError", "debriefError"):
        assert f"{{{state}}}" in view, state
    assert view.count("Tentar de novo") == 3


# --- interface/boas-vindas-em-ordem


@needs_node
@pytest.mark.parametrize(
    ("after", "ui", "expected"),
    [
        ("start", {"v2_video_watched": False, "v2_tour_completed": False, "show_discord_card": True}, "video"),
        ("start", {"v2_video_watched": True, "v2_tour_completed": False, "show_discord_card": True}, "tour"),
        ("start", {"v2_video_watched": True, "v2_tour_completed": True, "show_discord_card": True}, "discord"),
        ("start", {"v2_video_watched": True, "v2_tour_completed": True, "show_discord_card": False}, None),
        ("video", {"v2_video_watched": False, "v2_tour_completed": False, "show_discord_card": True}, "tour"),
        ("video", {"v2_video_watched": False, "v2_tour_completed": True, "show_discord_card": True}, "discord"),
        ("video", {"v2_video_watched": False, "v2_tour_completed": True, "show_discord_card": False}, None),
        ("tour", {"v2_video_watched": False, "v2_tour_completed": False, "show_discord_card": True}, "discord"),
        ("tour", {"v2_video_watched": True, "v2_tour_completed": False, "show_discord_card": False}, None),
        ("start", None, None),
        ("start", {}, None),
    ],
)
def test_welcome_modals_follow_the_order(after: str, ui: dict | None, expected: str | None) -> None:
    """interface/boas-vindas-em-ordem: video, depois tour, depois Discord; fechar um chama o proximo pendente."""
    assert _guard(f"g.nextWelcomeStep({_js(after)}, {_js(ui)})") == expected


@needs_node
def test_escape_closes_the_open_welcome_modal() -> None:
    """interface/boas-vindas-em-ordem: Esc age sobre o modal aberto, e sobre nenhum se nao ha modal."""
    assert _guard("g.escapeWelcomeAction(true, false)") == "video"
    assert _guard("g.escapeWelcomeAction(false, true)") == "tour"
    assert _guard("g.escapeWelcomeAction(false, false)") is None
    assert _guard("g.escapeWelcomeAction(true, true)") == "video"


def test_escape_uses_the_same_handlers_as_the_buttons() -> None:
    """interface/boas-vindas-em-ordem: Esc marca como visto e chama o proximo, como o botao de fechar."""
    app = _source("App.tsx")
    key = app[app.index("const onKey"):app.index("window.addEventListener('keydown'")]
    assert "escapeWelcomeRef.current();" in key
    assert "setVideoOpen(false)" not in key and "setTourOpen(false)" not in key
    esc = app[app.index("escapeWelcomeRef.current = () => {"):app.index("const handleCloseDiscord")]
    assert "escapeWelcomeAction(videoOpen, tourOpen, wizardOpen)" in esc
    assert "else if (closing === 'video') handleVideoWatched();" in esc
    assert "else if (closing === 'tour') handleFinishTour();" in esc
    assert "onWatched={handleVideoWatched}" in app and "onFinish={handleFinishTour}" in app


# --- frontend-menores


def test_navigation_from_python_leaves_the_focus_mode() -> None:
    """Entrega frontend-menores: `ui_nav` para outra aba sai do modo foco, como o ramo do All-in-One."""
    app = _source("App.tsx")
    nav = app[app.index("const nav = state?.ui_nav"):app.index("[state?.ui_nav]")]
    assert nav.count("setFocusModeDesktop(false);") == 2


@needs_node
@pytest.mark.parametrize(
    ("text", "color"),
    [
        ("#FF0000", "#ff0000"),
        ("ff0000", "#ff0000"),
        (" #a1B2c3 ", "#a1b2c3"),
        ("", None),
        ("#", None),
        ("#ff00", None),
        ("#ff000", None),
        ("#ff00000", None),
        ("#gg0000", None),
        ("ff0000ff", None),
    ],
)
def test_hex_field_applies_only_a_complete_color(text: str, color: str | None) -> None:
    """interface/tema-all-in-one-separado: cor so em `#rrggbb`; texto incompleto fica no rascunho."""
    assert _guard(f"g.hexDraftToColor({_js(text)})") == color


def test_hex_field_keeps_what_is_being_typed() -> None:
    """Entrega frontend-menores: o campo hexadecimal mostra o rascunho, nao so a cor ja aplicada."""
    view = _source("views/AllInOneDashboardView.tsx")
    field = view[view.index("const HexColorInput"):view.index("export const AllInOneDashboardView")]
    assert "value={draft ?? value.toUpperCase()}" in field
    assert field.index("setDraft(e.target.value);") < field.index("if (color) onApply(color);")
    assert "<HexColorInput" in view and "value={currentVal.toUpperCase()}" not in view


@needs_node
def test_slider_keeps_the_local_value_while_held() -> None:
    """Entrega frontend-menores: durante arrasto ou envio pendente o polegar nao volta ao valor do app."""
    assert _guard("g.heldSliderValue(60, 100, true)") == 60
    assert _guard("g.heldSliderValue(60, 100, false)") == 100
    assert _guard("g.heldSliderValue(60, 60, false)") == 60
    assert _guard("g.heldSliderValue(60, NaN, false)") == 60


def test_sliders_wait_before_sending() -> None:
    """Entrega frontend-menores: volume e sliders dos overlays usam o mesmo rascunho com espera."""
    dock = _source("components/VoiceOrbDock.tsx")
    assert "useHeldSlider(state?.voice.volume ?? 100, onVolumeChange)" in dock
    assert "setLocalVol" not in dock
    overlays = _source("views/OverlaysObsView.tsx")
    assert overlays.count("useHeldSlider(") == 4
    sliders = overlays[overlays.index('type="range"'):overlays.index("Ícone do Volante")]
    assert "onPatchSettings" not in sliders and sliders.count(".change(Number(e.target.value))") == 4
