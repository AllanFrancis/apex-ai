"""SPEC overlays-legenda-radio: a legenda do radio no overlay nativo e no do OBS."""

from __future__ import annotations

import os
from pathlib import Path
import time
from types import SimpleNamespace
from typing import Any, Iterator

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from src.actions.command_router import _FEMININE_OVERLAYS, OVERLAY_LABELS, CommandRouter
from src.audio.voice_state import VOICE_PHASE_LABELS, VOICE_PHASES
from src.main import RaceEngineerApp
from src.obs.overlay_server import OBS_OVERLAY_SPECS, _build_preview_state, _html_apex_ai
from src.telemetry.monitor import load_settings
from src.telemetry.state import RaceState
from src.obs import radio_caption
from src.ui.desktop.extra_overlays import ApexAIOverlayWidget
from src.ui.desktop.overlays import OverlayManager
from src.ui.desktop.settings_dialog import LEGACY_OVERLAY_LABELS
from src.ui.overlay_host import apex_live_view
from src.obs.radio_caption import (
    CAPTION_HOLD_SEC,
    ELLIPSIS,
    PHASE_RGB,
    CaptionTracker,
    caption_font_px,
    phase_label,
    phase_rgb,
    wrap_caption,
)

ROOT = Path(__file__).resolve().parents[1]
LONG_REPLY = (
    "Você está em P4, meio segundo atrás do P3 e oito décimos à frente do P5; o combustível dá para "
    "sete voltas com margem de uma volta e meia, os pneus traseiros já passaram de sessenta por cento "
    "de desgaste e a chuva chega em uns dez minutos, então a janela de box abre na volta vinte e dois "
    "e a gente para junto com o líder da classe para não perder posição na saída dos boxes."
)
LONG_PILOT = "Apex, me diz como está o grid, o combustível, os pneus, o clima e quando é que a gente para no box hoje"


@pytest.fixture()
def qapp() -> QApplication:
    return QApplication.instance() or QApplication([])


@pytest.fixture
def app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[RaceEngineerApp]:
    cfg = load_settings(ROOT / "config" / "settings.default.yaml")
    cfg["obs"] = {"enabled": False, "port": 14899}
    app = RaceEngineerApp(
        cfg, config_path=tmp_path / "settings.yaml", env_path=tmp_path / ".env", mode="mock", dry_run_audio=True,
        enable_voice=False,
    )
    app.latest_state.connected = True
    monkeypatch.setattr(app, "_current_radio_log_path", lambda: tmp_path / "radio.jsonl")
    yield app
    app.voice = None
    app.stop()


def _msg(
    ident: int, ftype: str, text: str, *, turn: int | None = None, ts: float | None = 100.0, tag: str = "PIT"
) -> dict[str, Any]:
    kind = {"pilot": "pilot", "engineer": "radio", "alert": "radio", "system": "pit"}[ftype]
    item: dict[str, Any] = {
        "id": ident, "kind": kind, "type": ftype, "text": text, "turn": turn, "time": "00:00:00", "tag": tag,
    }
    if ts is not None:
        item["ts"] = ts
    return item


def _chars(text: str) -> float:
    return float(len(text))


def _paint(widget: ApexAIOverlayWidget, width: int, height: int) -> QImage:
    widget.resize(width, height)
    img = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(0)
    widget.render(img)
    return img


def _widget(live: dict[str, Any], *, connected: bool = True) -> ApexAIOverlayWidget:
    widget = ApexAIOverlayWidget()
    widget.set_live_data(RaceState(connected=connected), live)
    return widget


def _ask(app: RaceEngineerApp, turn: int | None, key: str) -> None:
    app._turn_local.feed_turn = turn
    try:
        app.strategist.on_reply_key(key)
    finally:
        del app._turn_local.feed_turn


# --- overlays/legenda-legivel -------------------------------------------------------------


def test_tamanhos_da_letra_tem_numero_e_piso() -> None:
    """overlays/legenda-legivel: 16 px e 13 px na escala 1,0, vezes a escala, nunca abaixo de 12 e 10."""
    assert (radio_caption.CAPTION_REPLY_PX, radio_caption.CAPTION_PILOT_PX) == (16.0, 13.0)
    assert (radio_caption.CAPTION_REPLY_MAX_LINES, radio_caption.CAPTION_PILOT_MAX_LINES) == (4, 1)
    reply = [caption_font_px(16.0, 12, sc) for sc in (0.5, 0.75, 1.0, 1.5)]
    pilot = [caption_font_px(13.0, 10, sc) for sc in (0.5, 0.75, 1.0, 1.5)]
    assert reply == [12, 12, 16, 24]
    assert pilot == [10, 10, 13, 20]


def test_quebra_no_limite_exato_da_largura() -> None:
    """overlays/legenda-legivel: o que cabe justo fica na linha; uma letra a mais quebra."""
    assert wrap_caption("abcd efgh", _chars, 9, 4) == ["abcd efgh"]
    assert wrap_caption("abcd efghi", _chars, 9, 4) == ["abcd", "efghi"]
    assert wrap_caption("  abcd \n efgh  ", _chars, 9, 4) == ["abcd efgh"]
    assert wrap_caption("", _chars, 9, 4) == [] and wrap_caption("   ", _chars, 9, 4) == []
    assert wrap_caption("abcd", _chars, 9, 0) == []


def test_o_que_nao_cabe_termina_em_reticencias() -> None:
    """overlays/legenda-legivel: ate `max_lines` linhas, nenhuma passa da largura e a ultima fecha com "…"."""
    text = "um dois tres quatro cinco seis sete oito nove dez"
    assert wrap_caption(text, _chars, 10, 5) == ["um dois", "tres", "quatro", "cinco seis", "sete oito" + ELLIPSIS]
    assert wrap_caption(text, _chars, 10, 6) == ["um dois", "tres", "quatro", "cinco seis", "sete oito", "nove dez"]
    cut = wrap_caption(text, _chars, 10, 3)
    assert cut == ["um dois", "tres", "quatro" + ELLIPSIS]
    assert all(len(line) <= 10 for line in cut)
    tight = wrap_caption("aaaa bbbbbbbbbb cccc", _chars, 10, 2)
    assert tight == ["aaaa", "bbbbbbbbb" + ELLIPSIS]  # a ultima linha cede uma letra para a reticencia caber
    assert wrap_caption("fim, da linha. e mais", _chars, 14, 1) == ["fim, da linha" + ELLIPSIS]


def test_palavra_maior_que_a_linha_e_partida() -> None:
    """overlays/legenda-legivel: palavra sem espaco nao estoura a largura."""
    assert wrap_caption("abcdefghij", _chars, 4, 4) == ["abcd", "efgh", "ij"]
    assert wrap_caption("oi abcdefghij", _chars, 4, 2) == ["oi", "abc" + ELLIPSIS]
    assert wrap_caption("abc", _chars, 0.5, 2) == ["a", ELLIPSIS]


@pytest.mark.parametrize(("width", "px"), [(315, (10, 12)), (420, (13, 16)), (630, (20, 24)), (900, (20, 24))])
def test_nativo_desenha_pergunta_em_uma_linha_e_resposta_em_ate_quatro(qapp, width: int, px: tuple[int, int]) -> None:
    """overlays/legenda-legivel: no nativo a letra segue a escala e o que nao cabe vira reticencias."""
    widget = _widget({"voice_phase": "speaking", "caption": {"kind": "turn", "pilot": LONG_PILOT, "reply": LONG_REPLY}})
    sc = max(0.75, min(1.50, width / 420.0))
    _paint(widget, width, int(140 * sc))
    pilot_lines, reply_lines = widget._caption_lines
    assert widget._caption_px == px
    assert len(pilot_lines) == 1 and pilot_lines[0].startswith("“Apex") and pilot_lines[0].endswith(ELLIPSIS)
    assert len(reply_lines) == 4 and reply_lines[-1].endswith(ELLIPSIS)
    assert reply_lines[0].startswith("Você está em P4")


def test_nativo_nao_poe_reticencias_no_que_cabe(qapp) -> None:
    """overlays/legenda-legivel: texto curto sai inteiro."""
    widget = _widget({"voice_phase": "speaking", "caption": {"kind": "turn", "pilot": "box?", "reply": "Box limpo."}})
    _paint(widget, 420, 140)
    assert widget._caption_lines == (["“box?”"], ["Box limpo."])


def test_obs_usa_os_mesmos_numeros_do_python() -> None:
    """overlays/legenda-legivel: a pagina do OBS tira tamanho e linhas de `radio_caption` (desenho-duplicado-em-js)."""
    html = _html_apex_ai()
    reply_css = html.split(".reply {", 1)[1].split("}", 1)[0]
    pilot_css = html.split(".pilot {", 1)[1].split("}", 1)[0]
    assert "font-size: 16px" in reply_css and "-webkit-line-clamp: 4;" in reply_css
    assert "font-size: 13px" in pilot_css and "-webkit-line-clamp: 1;" in pilot_css
    assert "overflow: hidden" in reply_css and "overflow-wrap: anywhere" in reply_css
    server = (ROOT / "src" / "obs" / "overlay_server.py").read_text(encoding="utf-8")
    assert "font-size: {CAPTION_REPLY_PX:g}px" in server and "-webkit-line-clamp: {CAPTION_REPLY_MAX_LINES}" in server


# --- overlays/legenda-some-depois-da-fala -------------------------------------------------


def test_legenda_some_seis_segundos_depois_do_fim_da_fala() -> None:
    """overlays/legenda-some-depois-da-fala: fica enquanto fala e mais `CAPTION_HOLD_SEC`; os dois lados do limite."""
    assert CAPTION_HOLD_SEC == 6.0
    tracker = CaptionTracker()
    items = [_msg(1, "alert", "Bandeira amarela no setor 2.", ts=100.0)]
    for now in (100.0, 104.0, 109.0, 114.0):  # fala longa: passa dos 6 s sem sumir
        assert tracker.update(items, speaking=True, thinking=False, now=now)["reply"] == "Bandeira amarela no setor 2."
    assert tracker.update(items, speaking=False, thinking=False, now=120.0) is not None  # exatamente 6 s depois
    assert tracker.update(items, speaking=False, thinking=False, now=120.01) is None
    assert tracker.update(items, speaking=False, thinking=False, now=500.0) is None


def test_pergunta_fica_enquanto_a_resposta_e_montada() -> None:
    """overlays/legenda-some-depois-da-fala: "pensando" segura a pergunta; sem isso ela some em 6 s."""
    items = [_msg(1, "pilot", "quanto combustível?", turn=1, ts=100.0)]
    waiting = CaptionTracker()
    for now in (101.0, 106.0, 111.0):
        assert waiting.update(items, speaking=False, thinking=True, now=now)["kind"] == "pilot"
    assert waiting.update(items, speaking=False, thinking=False, now=117.0) is not None
    assert waiting.update(items, speaking=False, thinking=False, now=117.5) is None
    alone = CaptionTracker()
    assert alone.update(items, speaking=False, thinking=False, now=106.0) is not None
    assert alone.update(items, speaking=False, thinking=False, now=106.5) is None


def test_legenda_que_sumiu_nao_volta_com_frase_de_teste() -> None:
    """overlays/legenda-some-depois-da-fala: fala que nao entra no feed (teste de voz) nao ressuscita a anterior."""
    tracker = CaptionTracker()
    items = [_msg(1, "engineer", "Box limpo.", ts=100.0)]
    assert tracker.update(items, speaking=False, thinking=False, now=101.0) is not None
    assert tracker.update(items, speaking=False, thinking=False, now=107.0) is None
    assert tracker.update(items, speaking=True, thinking=True, now=108.0) is None
    assert tracker.update(items, speaking=True, thinking=False, now=109.0) is None


def test_quem_comeca_a_olhar_depois_conta_pela_hora_da_mensagem() -> None:
    """overlays/legenda-some-depois-da-fala: o `ts` do feed vale para quem abre a pagina do OBS no meio."""
    old = [_msg(7, "engineer", "Box limpo.", ts=100.0)]
    assert CaptionTracker().update(old, speaking=False, thinking=False, now=130.0) is None
    assert CaptionTracker().update(old, speaking=False, thinking=False, now=105.9) is not None
    # fala ainda tocando quando se comeca a olhar: vale a partir de agora
    late = CaptionTracker()
    assert late.update(old, speaking=True, thinking=False, now=130.0) is not None
    assert late.update(old, speaking=False, thinking=False, now=136.0) is not None
    assert late.update(old, speaking=False, thinking=False, now=136.1) is None
    # fala por cima de mensagem antiga (teste de voz ao abrir a pagina) nao a traz de volta
    assert CaptionTracker().update(old, speaking=True, thinking=False, now=130.1) is None
    assert CaptionTracker().update(old, speaking=True, thinking=False, now=500.0) is None
    # sem `ts` (ou com `ts` do futuro), conta de quando foi vista
    for bad in (None, 999.0):
        blind = CaptionTracker()
        item = [_msg(8, "alert", "Chuva chegando.", ts=bad)]
        assert blind.update(item, speaking=False, thinking=False, now=200.0) is not None
        assert blind.update(item, speaking=False, thinking=False, now=206.0) is not None
        assert blind.update(item, speaking=False, thinking=False, now=206.1) is None


def test_relogio_atrasado_nao_prende_a_legenda() -> None:
    """overlays/legenda-some-depois-da-fala: se a hora do Windows volta, a contagem recomeça dali."""
    tracker = CaptionTracker()
    items = [_msg(1, "alert", "Amarela.", ts=100.0), _msg(2, "system", "Box limpo", ts=100.0)]
    assert tracker.update(items, speaking=False, thinking=False, now=101.0) is not None
    assert tracker.update(items, speaking=False, thinking=False, now=50.0) is not None
    assert tracker.update(items, speaking=False, thinking=False, now=56.0) is not None
    assert tracker.update(items, speaking=False, thinking=False, now=56.1) is None


def test_mensagem_nova_depois_de_sumir_reaparece() -> None:
    """overlays/legenda-some-depois-da-fala: a contagem recomeça a cada mensagem."""
    tracker = CaptionTracker()
    first = [_msg(1, "alert", "Amarela.", ts=100.0)]
    assert tracker.update(first, speaking=False, thinking=False, now=110.0) is None
    both = [*first, _msg(2, "alert", "Verde.", ts=111.0)]
    cap = tracker.update(both, speaking=False, thinking=False, now=111.5)
    assert cap is not None and cap["reply"] == "Verde." and cap["id"] == 2


def test_app_marca_a_hora_e_a_legenda_do_obs_expira(app, monkeypatch: pytest.MonkeyPatch) -> None:
    """overlays/legenda-some-depois-da-fala: `_add_feed` grava `ts` e o `apex_live` do OBS leva o `caption`."""
    before = time.time()
    app._on_radio_play("fuel_low", "Combustível baixo.")
    born = app.get_recent_feed()[-1]["ts"]
    assert before <= born <= time.time()
    clock = [born + 6.0]
    monkeypatch.setattr(radio_caption, "time", SimpleNamespace(time=lambda: clock[0]))
    assert app.get_apex_live_snapshot()["caption"] == {
        "kind": "alert", "pilot": "", "reply": "Combustível baixo.", "action": "", "id": 1,
    }
    clock[0] = born + 6.5
    assert app.get_apex_live_snapshot()["caption"] is None
    assert app.get_apex_live_snapshot()["last_reply"]["text"] == "Combustível baixo."  # os cartoes seguem com o feed


def test_processo_dos_overlays_decide_igual_ao_app() -> None:
    """overlays/legenda-some-depois-da-fala: o nativo (overlay_host) e o OBS saem do mesmo `CaptionTracker`."""
    items = [_msg(1, "pilot", "box?", turn=1, ts=100.0), _msg(2, "engineer", "Box limpo.", turn=1, ts=101.0)]
    base = {"is_speaking": True, "voice_phase": "speaking", "voice_rms": 0.1}
    host_tracker, app_tracker = CaptionTracker(), CaptionTracker()
    live = apex_live_view(base, items, host_tracker, now=103.0)
    assert live["caption"] == app_tracker.update(items, speaking=True, thinking=False, now=103.0)
    assert live["caption"]["kind"] == "turn" and live["voice_rms"] == 0.1 and "caption" not in base
    quiet = {"is_speaking": False, "voice_phase": "listening"}
    assert apex_live_view(quiet, items, host_tracker, now=109.0)["caption"] is not None
    assert apex_live_view(quiet, items, host_tracker, now=109.1)["caption"] is None
    # a fase "pensando" da ponte segura a pergunta no processo dos overlays
    ask = [_msg(3, "pilot", "e os pneus?", turn=2, ts=200.0)]
    thinking = {"is_speaking": False, "voice_phase": "thinking"}
    assert apex_live_view(thinking, ask, host_tracker, now=230.0)["caption"] is None  # vista tarde demais
    fresh = CaptionTracker()
    for now in (205.0, 210.0, 215.0):
        assert apex_live_view(thinking, ask, fresh, now=now)["caption"]["kind"] == "pilot"
    assert apex_live_view(quiet, ask, fresh, now=221.1)["caption"] is None


def test_nativo_sem_legenda_mostra_so_a_orbe_e_o_estado(qapp) -> None:
    """overlays/legenda-some-depois-da-fala: sem `caption` o painel encolhe e nenhum texto de conversa e desenhado."""
    shown = _widget({"voice_phase": "speaking", "caption": {"kind": "alert", "pilot": "", "reply": "Chuva chegando."}})
    img_shown = _paint(shown, 420, 140)
    assert shown._caption_lines == ([], ["Chuva chegando."])
    assert img_shown.pixelColor(210, 120).alpha() > 200  # painel ocupa a janela

    idle = _widget({"voice_phase": "listening", "caption": None, "last_reply": {"text": "Chuva chegando."}})
    img_idle = _paint(idle, 420, 140)
    assert idle._caption_lines == ([], [])
    assert idle._status_text == "ESCUTANDO"
    assert img_idle.pixelColor(210, 120).alpha() == 0  # abaixo do cabecalho fica transparente
    assert img_idle.pixelColor(210, 40).alpha() > 200

    only_action = _widget({"voice_phase": "listening", "caption": {"kind": "action", "pilot": "", "reply": "", "action": "Box limpo"}})
    assert _paint(only_action, 420, 140).pixelColor(210, 120).alpha() == 0  # so a acao: fica no cabecalho


def test_nativo_destravado_mostra_legenda_de_exemplo(qapp) -> None:
    """overlays/destravado-mostra-tudo-ligado: sem legenda real, o exemplo aparece para posicionar."""
    widget = _widget({"voice_phase": "off", "caption": None}, connected=False)
    widget.set_preview_mode(True)
    _paint(widget, 420, 140)
    pilot_lines, reply_lines = widget._caption_lines
    # a fonte do Qt sem janela e mais larga que a real: confere o comeco de cada texto
    assert pilot_lines[0].startswith("“como está") and reply_lines[0].startswith("Você tem 22 litros")
    assert widget._status_text == "FALANDO"


def test_obs_so_desenha_o_caption_que_recebe() -> None:
    """overlays/legenda-some-depois-da-fala: a pagina do OBS nao tem tempo proprio para a legenda."""
    html = _html_apex_ai()
    assert "ax.caption" in html and "cap.reply" in html and "cap.pilot" in html and "cap.action" in html
    assert "lastActionSeenAt" not in html and "Pronto no rádio" not in html and "Escutando você" not in html
    assert ".wrap.nocap .body" in html and "' nocap'" in html
    native = (ROOT / "src" / "ui" / "desktop" / "extra_overlays.py").read_text(encoding="utf-8")
    assert "Pronto no rádio" not in native and "Aguardando sessão do iRacing" not in native
    preview = _build_preview_state()["apex_live"]["caption"]
    assert preview["kind"] == "turn" and preview["pilot"] and preview["reply"]


# --- overlays/legenda-por-turno -----------------------------------------------------------


def _cap(items: list[dict[str, Any]], now: float = 101.0) -> dict[str, Any] | None:
    return CaptionTracker().update(items, speaking=False, thinking=False, now=now)


def test_pergunta_e_resposta_juntas_so_no_mesmo_turno() -> None:
    """overlays/legenda-por-turno: a resposta traz a pergunta do turno dela, nao a ultima pergunta."""
    q1 = _msg(1, "pilot", "quanto combustível?", turn=1)
    q2 = _msg(2, "pilot", "e os pneus?", turn=2)
    r1 = _msg(3, "engineer", "Sete voltas de combustível.", turn=1)
    cap = _cap([q1, q2, r1])
    assert (cap["kind"], cap["pilot"], cap["reply"]) == ("turn", "quanto combustível?", "Sete voltas de combustível.")
    r_other = _msg(3, "engineer", "Sete voltas de combustível.", turn=9)
    cap = _cap([q1, q2, r_other])
    assert (cap["kind"], cap["pilot"], cap["reply"]) == ("engineer", "", "Sete voltas de combustível.")


def test_alerta_e_repeticao_aparecem_sozinhos() -> None:
    """overlays/legenda-por-turno: alerta novo nao aparece sob pergunta antiga."""
    q1 = _msg(1, "pilot", "quanto combustível?", turn=1)
    r1 = _msg(2, "engineer", "Sete voltas.", turn=1)
    alert = _msg(3, "alert", "Bandeira azul.", turn=None)
    cap = _cap([q1, r1, alert])
    assert (cap["kind"], cap["pilot"], cap["reply"], cap["id"]) == ("alert", "", "Bandeira azul.", 3)
    replay = _msg(4, "engineer", "Sete voltas.", turn=None)
    cap = _cap([q1, r1, alert, replay])
    assert (cap["kind"], cap["pilot"], cap["reply"]) == ("engineer", "", "Sete voltas.")
    # alerta com `turn` por engano continua sozinho: so a fala do engenheiro pareia
    odd = _msg(5, "alert", "Chuva.", turn=1)
    assert _cap([q1, odd])["pilot"] == ""


def test_pergunta_sem_resposta_aparece_sozinha() -> None:
    """overlays/legenda-por-turno: a pergunta nova nao herda a resposta do turno anterior."""
    items = [
        _msg(1, "pilot", "quanto combustível?", turn=1),
        _msg(2, "engineer", "Sete voltas.", turn=1),
        _msg(3, "pilot", "e os pneus?", turn=2),
    ]
    cap = _cap(items)
    assert (cap["kind"], cap["pilot"], cap["reply"]) == ("pilot", "e os pneus?", "")
    assert _cap(list(reversed(items)))["pilot"] == "e os pneus?"  # vale o `id`, nao a ordem da lista


def test_acao_do_box_acompanha_o_turno_dela() -> None:
    """overlays/legenda-por-turno: a acao mais nova que a pergunta fica com a resposta; a antiga some em 6 s."""
    q = _msg(2, "pilot", "só 45 litros", turn=1, ts=100.0)
    act = _msg(3, "system", "Combustível ajustado para 45 L", ts=100.5)
    r = _msg(4, "engineer", "Programado 45 litros.", turn=1, ts=101.0)
    tracker = CaptionTracker()
    for now in (102.0, 108.0, 114.0):  # resposta longa: a acao passa dos 6 s junto com ela
        cap = tracker.update([q, act, r], speaking=True, thinking=False, now=now)
        assert (cap["kind"], cap["action"]) == ("turn", "Combustível ajustado para 45 L")
    old_act = _msg(1, "system", "Overlays travados", ts=90.0)
    tracker = CaptionTracker()
    assert tracker.update([old_act, q, r], speaking=True, thinking=False, now=102.0)["action"] == ""
    # acao sozinha (botao da tela): aparece sem pergunta nem resposta e some no mesmo tempo
    solo = CaptionTracker()
    cap = solo.update([old_act], speaking=False, thinking=False, now=96.0)
    assert cap == {"kind": "action", "pilot": "", "reply": "", "action": "Overlays travados", "id": None}
    assert solo.update([old_act], speaking=True, thinking=True, now=96.1) is None
    # alerta e fala sem pedido nao carregam acao, nem a recente
    alert = _msg(5, "alert", "Bandeira azul.", ts=101.5)
    assert CaptionTracker().update([q, act, r, alert], speaking=True, thinking=False, now=102.0)["action"] == ""
    lone = _msg(5, "engineer", "Sete voltas.", turn=None, ts=101.5)
    assert CaptionTracker().update([q, act, lone], speaking=True, thinking=False, now=102.0)["action"] == ""
    # acao do pedido anterior, ainda dentro dos 6 s dela, nao entra no turno seguinte
    prev = _msg(1, "system", "Pneus desmarcados", ts=100.0)
    q2 = _msg(2, "pilot", "quanto combustível?", turn=2, ts=102.0)
    r2 = _msg(3, "engineer", "Sete voltas.", turn=2, ts=102.5)
    assert CaptionTracker().update([prev, q2], speaking=False, thinking=True, now=102.1)["action"] == ""
    cap = CaptionTracker().update([prev, q2, r2], speaking=True, thinking=False, now=103.0)
    assert (cap["kind"], cap["action"]) == ("turn", "")
    # pergunta ainda sem resposta mostra a acao que veio depois dela, pelos 6 s da acao
    pending = CaptionTracker()
    for now in (101.0, 106.5):
        cap = pending.update([q, act], speaking=False, thinking=True, now=now)
        assert (cap["kind"], cap["action"]) == ("pilot", "Combustível ajustado para 45 L")
    cap = pending.update([q, act], speaking=False, thinking=True, now=106.6)
    assert (cap["kind"], cap["pilot"], cap["action"]) == ("pilot", "só 45 litros", "")


def test_so_acao_de_box_chat_e_overlay_vira_acao() -> None:
    """overlays/legenda-por-turno: "CONFIG", "STANDBY" e o estado da IA usam o kind "pit" e nao sao acao."""
    for tag in ("CONFIG", "STANDBY", "IA", "", "SIM"):
        assert _cap([_msg(1, "system", "Configurações atualizadas e salvas.", tag=tag)]) is None, tag
    for tag in ("PIT", "PIT (LOCAL)", "AUTO-FUEL", "CHAT"):
        cap = _cap([_msg(1, "system", "Feito.", tag=tag)])
        assert cap is not None and (cap["kind"], cap["action"]) == ("action", "Feito."), tag
    # o aviso mais novo nao esconde a acao que veio antes
    items = [_msg(1, "system", "Box limpo", tag="PIT"), _msg(2, "system", "Configurações salvas.", tag="CONFIG")]
    assert _cap(items)["action"] == "Box limpo"


def test_aviso_de_sistema_teste_de_voz_e_descarte_nao_viram_legenda(app) -> None:
    """overlays/legenda-por-turno: so a conversa do feed e a acao do box chegam a legenda (interface/feed-etiqueta-por-tipo)."""
    app.add_system_notice("SIM", "Simulador conectado.")
    app._on_radio_play("voice_sample_test_1", "Este é um teste da voz do engenheiro.")
    app.voice = SimpleNamespace(
        status="listening", status_detail="", is_running=True, last_rms=0.0, mic_error="", missing_mic=None,
        last_discard={"reason": "sem_palavra_de_chamada", "heard": "vamos almoçar", "at": 0.0},
    )
    app._add_feed("pit", "CONFIG", "Configurações atualizadas e salvas.")
    app._add_feed("pit", "STANDBY", "Simulador desconectado.")
    assert app.get_apex_live_snapshot()["caption"] is None
    app.voice = None
    app._add_feed("pit", "PIT", "Serviços de box limpos.")
    cap = app.get_apex_live_snapshot()["caption"]
    assert (cap["kind"], cap["action"]) == ("action", "Serviços de box limpos.")
    turn = app._add_feed("pilot", "PILOTO (VOZ)", "box?")
    _ask(app, turn, "ai_reply_7")
    app._on_radio_play("ai_reply_7", "Box limpo.")
    cap = app.get_apex_live_snapshot()["caption"]
    assert (cap["kind"], cap["pilot"], cap["reply"], cap["action"]) == ("turn", "box?", "Box limpo.", "")
    app._on_radio_play("fuel_low", "Combustível baixo.")
    cap = app.get_apex_live_snapshot()["caption"]
    assert (cap["kind"], cap["pilot"], cap["reply"]) == ("alert", "", "Combustível baixo.")


def test_mensagem_sem_texto_ou_malformada_e_ignorada() -> None:
    """overlays/legenda-por-turno: entrada que nao e mensagem nao derruba nem vira legenda."""
    junk: list[Any] = [None, "texto", 3, {"kind": "radio", "type": "engineer", "text": "   "}, {"kind": "pit", "text": ""}]
    assert _cap(junk) is None and _cap([]) is None
    legacy = [{"kind": "pilot", "text": "box?", "time": "10:00:00"}, {"kind": "radio", "text": "Box  limpo.\n", "time": "10:00:01"}]
    cap = _cap(legacy)
    assert (cap["kind"], cap["pilot"], cap["reply"]) == ("alert", "", "Box limpo.")  # sem tipo nem turno: sozinha


# --- overlays/legenda-estado-da-voz -------------------------------------------------------


def test_cada_fase_tem_rotulo_e_cor() -> None:
    """overlays/legenda-estado-da-voz: uma tabela de cores para as 14 fases de voz/fases-da-voz."""
    assert tuple(PHASE_RGB) == VOICE_PHASES and len(PHASE_RGB) == 14
    for phase in VOICE_PHASES:
        assert phase_label(phase) == VOICE_PHASE_LABELS[phase]
        assert len(phase_rgb(phase)) == 3 and all(0 <= c <= 255 for c in phase_rgb(phase))
    for unknown in (None, "", "inventada", "toString", 3):
        assert phase_label(unknown) == "MICROFONE DESLIGADO" and phase_rgb(unknown) == PHASE_RGB["off"]


@pytest.mark.parametrize("phase", VOICE_PHASES)
def test_nativo_mostra_o_rotulo_da_fase(qapp, phase: str) -> None:
    """overlays/legenda-estado-da-voz: o selo do nativo e o rotulo de `VOICE_PHASE_LABELS`."""
    widget = _widget({"voice_phase": phase, "voice_status": "ptt_recording", "voice_enabled": True, "caption": None})
    _paint(widget, 420, 140)
    assert widget._status_text == VOICE_PHASE_LABELS[phase]


def test_nativo_sem_fase_conhecida_diz_microfone_desligado(qapp) -> None:
    """overlays/legenda-estado-da-voz: o status cru da escuta nao vira estado na tela."""
    for live in ({"voice_status": "ptt_recording", "voice_enabled": True}, {"voice_phase": "inventada"}, {}):
        widget = _widget(live)
        _paint(widget, 420, 140)
        assert widget._status_text == "MICROFONE DESLIGADO"
    native = (ROOT / "src" / "ui" / "desktop" / "extra_overlays.py").read_text(encoding="utf-8")
    for old in ('"PTT ATIVO"', '"PAUSADO"', '"EM ESPERA"', '"ESCUTANDO"'):
        assert old not in native


def test_orbe_do_nativo_segue_a_cor_da_fase(qapp) -> None:
    """overlays/legenda-estado-da-voz: a cor da orbe caminha para a cor da fase."""
    widget = ApexAIOverlayWidget()
    for _ in range(80):
        widget.set_live_data(RaceState(connected=True), {"voice_phase": "mic_error"})
    assert [round(c) for c in widget._cur_rgb] == list(PHASE_RGB["mic_error"])


def test_obs_mostra_as_mesmas_fases_com_a_tabela_do_python() -> None:
    """overlays/legenda-estado-da-voz: a pagina do OBS leva rotulos e cores do Python e perde os estados proprios."""
    html = _html_apex_ai()
    for phase, label in VOICE_PHASE_LABELS.items():
        assert f'"{phase}": "{label}"' in html
        r, g, b = PHASE_RGB[phase]
        assert f'"{phase}": [{r}, {g}, {b}]' in html
    assert "PHASE_LABELS[voicePhase]" in html and "ax.voice_phase" in html
    assert "hasOwnProperty.call(PHASE_LABELS, ax.voice_phase) ? ax.voice_phase : PHASE_FALLBACK" in html
    assert "const PHASE_FALLBACK = 'off';" in html
    for old in ("PALETTES", "'COMANDO'", "'AO VIVO'", "'OUVINDO'", "ax.voice_status", "vStatus"):
        assert old not in html
    assert '<span id="status" class="pill">MICROFONE DESLIGADO</span>' in html


# --- overlays/legenda-nome ----------------------------------------------------------------


def test_nome_e_o_mesmo_em_todas_as_listas() -> None:
    """overlays/legenda-nome: "Legenda do Rádio" nas listas gemeas (projeto/listas-gemeas); o id continua `apex_ai`."""
    assert radio_caption.OVERLAY_TITLE == "Legenda do Rádio"
    obs_label = next(label for oid, label, _w, _h in OBS_OVERLAY_SPECS if oid == "apex_ai")
    legacy_label = dict(LEGACY_OVERLAY_LABELS)["apex_ai"]
    assert obs_label.startswith("Legenda do Rádio") and legacy_label.startswith("Legenda do Rádio")
    assert OVERLAY_LABELS["apex_ai"] == "legenda do rádio" and "apex_ai" in _FEMININE_OVERLAYS  # "ativada"
    assert next((w, h) for oid, _l, w, h in OBS_OVERLAY_SPECS if oid == "apex_ai") == (460, 150)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "Apex AI Live" not in readme and "**Legenda do Rádio (Pergunta + Resposta + Estado da voz)** (`460 × 150`)" in readme
    view = (ROOT / "frontend" / "src" / "views" / "OverlaysObsView.tsx").read_text(encoding="utf-8")
    assert "{ id: 'apex_ai', title: 'Legenda do Rádio', desc: 'Legenda do rádio: " in view
    assert f"desc: '{radio_caption.OVERLAY_DESC}'" in view
    assert "Cards dinâmicos na Legenda do Rádio" in view
    help_view = (ROOT / "frontend" / "src" / "views" / "HelpView.tsx").read_text(encoding="utf-8")
    # interface/ajuda-numeros-da-lista: a Ajuda lê os nomes da lista do app
    from src.ui.help_content import help_facts

    assert "joinNames(overlayNames)" in help_view and help_facts()["overlays"][-1] == "Legenda do Rádio"
    prompt = (ROOT / "src" / "ai" / "strategist.py").read_text(encoding="utf-8")
    assert '"apex_ai" é a legenda do rádio' in prompt
    assert "<title>Apex AI — Legenda do Rádio</title>" in _html_apex_ai()
    for rel in ("frontend/src/views/OverlaysObsView.tsx", "frontend/src/views/HelpView.tsx",
                "frontend/src/config/releaseVideo.ts", "src/obs/overlay_server.py",
                "src/ui/desktop/settings_dialog.py", "src/ui/desktop/overlays.py"):
        text = (ROOT / rel).read_text(encoding="utf-8").lower()
        assert "apex ai ao vivo" not in text and "apex ai live" not in text, rel


def test_janela_nativa_leva_o_nome_novo(qapp) -> None:
    """overlays/legenda-nome: o titulo da janela do overlay nativo."""
    mgr = OverlayManager(get_state=lambda: RaceState(connected=True), initial_config={"locked": True})
    try:
        assert mgr.windows["apex_ai"].overlay_title == "LEGENDA DO RÁDIO"
    finally:
        mgr.close_all()


@pytest.mark.parametrize(
    ("phrase", "enabled"),
    [
        ("liga a legenda do rádio", True),
        ("desliga a legenda", False),
        ("mostra as legendas", True),
        ("esconde o overlay da legenda do rádio", False),
        ("esconde o overlay do apex", False),
        ("mostra o apex ai", True),
        ("liga a orbe do apex", True),
        ("desativa o overlay ao vivo", False),
    ],
)
def test_comando_de_voz_aceita_o_nome_novo_e_os_antigos(phrase: str, enabled: bool) -> None:
    """overlays/legenda-nome: "legenda" liga e desliga o `apex_ai`, e os nomes antigos continuam valendo."""
    acts = CommandRouter.parse_local_actions(phrase)
    assert [(a.name, a.params) for a in acts] == [("set_overlay", {"target": "apex_ai", "enabled": enabled})]


def test_legenda_no_comando_nao_pega_outros_overlays() -> None:
    """overlays/legenda-nome: o nome novo nao desvia os outros alvos nem vale sem verbo de ligar/desligar."""
    acts = CommandRouter.parse_local_actions("esconde o radar")
    assert [(a.name, a.params["target"]) for a in acts] == [("set_overlay", "radar")]
    assert not any(a.name == "set_overlay" for a in CommandRouter.parse_local_actions("o que diz a legenda"))


# --- overlays/altura-calculada ------------------------------------------------------------


@pytest.mark.parametrize("scale", [0.75, 1.0, 1.5])
def test_janela_sem_cartao_tem_148_px_e_cabem_quatro_linhas(qapp, scale: float) -> None:
    """overlays/altura-calculada: 148 px na escala 1,0 (o `h` salvo e ignorado) e a legenda inteira cabe."""
    assert ApexAIOverlayWidget.BASE_HEIGHT_COMPACT == 148
    live = {"voice_phase": "speaking", "caption": {"kind": "turn", "pilot": LONG_PILOT, "reply": LONG_REPLY}}
    mgr = OverlayManager(
        get_state=lambda: RaceState(connected=True),
        initial_config={"locked": True, "scale": scale, "apex_ai": {"enabled": True, "h": 40}},
        get_apex_live=lambda: live,
    )
    try:
        mgr._tick_fast()
        win = mgr.windows["apex_ai"]
        assert win.height() == int(round(148 * scale))
        widget = mgr.apex_ai_widget
        _paint(widget, win.width() - 8, win.height() - 8)
        pilot_lines, reply_lines = widget._caption_lines
        assert len(pilot_lines) == 1 and len(reply_lines) == 4
    finally:
        mgr.close_all()


@pytest.mark.parametrize("scale", [0.75, 0.9, 1.0, 1.25, 1.5])
@pytest.mark.parametrize(("ask", "card", "base_h"), [("quanto de combustível?", "fuel", 230), ("mostra o mapa da pista", "map", 274)])
def test_altura_com_cartao_deixa_o_bloco_da_legenda_inteiro(qapp, scale: float, ask: str, card: str, base_h: int) -> None:
    """overlays/altura-calculada: com cartao aberto, na janela que o gerenciador cria, a legenda mantem as 4 linhas."""
    live = {
        "voice_phase": "speaking",
        "is_speaking": True,
        "last_pilot": {"text": ask},
        "caption": {"kind": "turn", "pilot": LONG_PILOT, "reply": LONG_REPLY},
    }
    mgr = OverlayManager(
        get_state=lambda: RaceState(connected=True),
        initial_config={"locked": True, "scale": scale, "apex_ai": {"enabled": True, "show_context_cards": True}},
        get_apex_live=lambda: live,
    )
    try:
        mgr._tick_fast()
        mgr._tick_fast()
        widget, win = mgr.apex_ai_widget, mgr.windows["apex_ai"]
        assert widget._active_card == card and widget.desired_base_height() == base_h
        assert win.height() == int(round(base_h * scale))
        _paint(widget, win.width() - 8, win.height() - 8)
        assert len(widget._caption_lines[0]) == 1 and len(widget._caption_lines[1]) == 4
    finally:
        mgr.close_all()


def test_tipos_da_legenda_sao_os_do_feed() -> None:
    """overlays/legenda-por-turno: os tipos repetidos em `radio_caption` sao os de `radio_feed` (projeto/listas-gemeas)."""
    from src.ui import radio_feed

    assert (radio_caption.TYPE_PILOT, radio_caption.TYPE_ENGINEER, radio_caption.TYPE_ALERT, radio_caption.TYPE_SYSTEM) == (
        radio_feed.FEED_TYPE_PILOT, radio_feed.FEED_TYPE_ENGINEER, radio_feed.FEED_TYPE_ALERT, radio_feed.FEED_TYPE_SYSTEM,
    )
    for kind in ("pilot", "radio", "pit", "system", ""):
        assert radio_caption._type_of({"kind": kind}) == radio_feed.feed_type(kind, None)
