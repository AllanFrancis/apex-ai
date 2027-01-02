"""A API local do LMU: lista fechada, so GET, desligada de fabrica, e o que ela acrescenta ao app. Sem rede nem jogo."""

from __future__ import annotations

from collections.abc import Callable, Iterator
import json
import operator
from pathlib import Path
import threading
import time
from typing import Any

import pytest

from src.actions import spoken
from src.actions.command_router import CommandRouter
from src.actions.pit_controller import PitController
from src.main import RaceEngineerApp, _check_settings_patch
from src.obs.overlay_server import serialize_obs_state
from src.telemetry import lmu_local_api as api_mod
from src.telemetry.lmu_client import LMUClient
from src.telemetry.lmu_local_api import BLOCKED_NOTICE, FAILING_NOTICE, MAX_BODY, PATHS, LMULocalApi
from src.telemetry.monitor import load_settings, local_api_config
from src.telemetry.state import ForecastPoint, PitMenuPlan, RaceState
from src.ui.overlay_host import apply_bridge_messages_to_state
from src.ui.web_bridge import WebUIBridge
from tests.lmu_frames import FakeGame, frame, move, player

ROOT = Path(__file__).resolve().parents[1]
DEFAULTS = ROOT / "config" / "settings.default.yaml"
ME = "Piloto 05"


def _line(name: str, at: int, *texts: str) -> dict[str, Any]:
    return {"PMC Value": 1, "currentSetting": at, "default": 0, "name": name, "settings": [{"text": t} for t in texts]}


def _menu() -> list[dict[str, Any]]:
    tires = ("Sem alteração", "Novo Médio ", "Novo Molhado ", "INVALID")
    return [
        _line("DAMAGE:", 0, "N/D"),
        _line("DRIVER:", 0, "A Piloto"),
        _line("VIRTUAL ENERGY:", 1, "0% 0 voltas", "60% 16 voltas"),
        _line("FUEL RATIO:", 1, "0.66", "0.67"),
        _line("TIRES:", 1, *tires),
        *(_line(f"{c} TIRE:", 1, *tires) for c in ("FL", "FR", "RL", "RR")),
        _line("REPLACE BRAKES:", 0, "Não", "Sim"),
    ]


def _node(rain: float) -> dict[str, Any]:
    return {
        "WNV_RAIN_CHANCE": {"currentValue": rain, "stringValue": f"{rain}%"},
        "WNV_SKY": {"currentValue": 1, "stringValue": "Poucas nuvens"},
        "WNV_TEMPERATURE": {"currentValue": 24, "stringValue": "24 °"},
    }


def _weather(*rain: float) -> dict[str, Any]:
    return {"RACE": dict(zip(("START", "NODE_25", "NODE_50", "NODE_75", "FINISH"), map(_node, rain)))}


def _usage() -> dict[str, Any]:
    levels = [(0, 1.0, 0.80, False), (1, 0.96, 0.77, True), (2, 1.0, 0.80, False), (3, 0.95, 0.77, False), (4, 0.90, 0.74, False)]
    return {
        "Outro Piloto": [{"lap": n, "pit": False, "stint": 1, "ve": 1.0 - n * 0.2} for n in range(4)],
        ME: [{"lap": n, "pit": pit, "stint": 1, "ve": ve, "fuel": fuel, "tyres": [99.0] * 4} for n, ve, fuel, pit in levels],
    }


class FakeWeb:
    """O jogo do outro lado da porta: guarda cada pedido e responde o que estiver em `bodies`."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.asked: list[tuple[float, str]] = []
        self.status = 200
        self.error: Exception | None = None
        self.bodies: dict[str, Any] = {
            "plan": _menu(), "stop": {"tires": 12.0, "total": 12.0}, "usage": _usage(), "weather": _weather(0, 0, 10, 40, 20),
        }

    def get(self, port: int, path: str) -> tuple[int, bytes]:
        name = next(n for n, p in PATHS.items() if p == path)
        self.asked.append((self.now, name))
        if self.error is not None:
            raise self.error
        body = self.bodies[name]
        return self.status, body if isinstance(body, bytes) else json.dumps(body).encode()

    def api(self, enabled: bool = True) -> LMULocalApi:
        api = LMULocalApi(enabled, get=self.get, clock=lambda: self.now, threaded=False)
        api.follow(("Pista", 10), 100.0, True, ME)
        return api

    def run(self, api: LMULocalApi, seconds: float, step: float = 0.25) -> None:
        for _ in range(int(seconds / step)):
            api.step()
            self.now += step


@pytest.fixture
def web() -> FakeWeb:
    return FakeWeb()


# --- telemetria/lmu-api-local


def test_lista_fechada_de_quatro_enderecos_e_so_get(monkeypatch: pytest.MonkeyPatch) -> None:
    """telemetria/lmu-api-local e projeto/so-sdk-oficial: 127.0.0.1, GET, e nada alem da lista."""
    assert dict(PATHS) == {
        "plan": "/rest/garage/PitMenu/receivePitMenu",
        "stop": "/rest/strategy/pitstop-estimate",
        "usage": "/rest/strategy/usage",
        "weather": "/rest/sessions/weather",
    }
    with pytest.raises(TypeError):
        operator.setitem(PATHS, "x", "/rest/garage/PitMenu/loadPitMenu")
    sent: list[tuple[Any, ...]] = []

    class Conn:
        def __init__(self, host: str, port: int, timeout: float) -> None:
            sent.append((host, port))

        def request(self, *args: Any, **kw: Any) -> None:
            sent.append((*args, kw))

        def getresponse(self) -> Any:
            return type("R", (), {"status": 302, "read": lambda _s, n: b"x" * 3})()

        def close(self) -> None:
            sent.append(("close",))

    monkeypatch.setattr(api_mod.http.client, "HTTPConnection", Conn)
    assert api_mod.http_get(6397, PATHS["plan"]) == (302, b"xxx")  # o redirecionamento volta como veio
    assert sent == [("127.0.0.1", 6397), ("GET", PATHS["plan"], {}), ("close",)]
    source = (ROOT / "src/telemetry/lmu_local_api.py").read_text(encoding="utf-8")
    # o unico envio e o do menu de box (telemetria/lmu-escrita-do-box)
    assert not any(f'"{verb}"' in source for verb in ("PUT", "DELETE", "PATCH"))
    assert source.count(".request(") == 2 and source.count('"POST"') == 1 and source.count('"/rest/') == len(PATHS) + 1


def test_no_maximo_uma_consulta_por_segundo_e_cada_uma_no_seu_tempo(web: FakeWeb) -> None:
    """telemetria/lmu-api-local"""
    web.run(web.api(), 60.0)
    times = [t for t, _ in web.asked]
    assert min(b - a for a, b in zip(times, times[1:])) >= 1.0
    for name, every, least in (("plan", 3.0, 15), ("stop", 5.0, 9), ("usage", 30.0, 2), ("weather", 30.0, 2)):
        at = [t for t, n in web.asked if n == name]
        assert len(at) >= least and min(b - a for a, b in zip(at, at[1:])) >= every


@pytest.mark.parametrize("why", ["desligada", "fora da pista", "desconectado"])
def test_sem_chave_ou_sem_carro_na_pista_nada_e_pedido(web: FakeWeb, why: str) -> None:
    """telemetria/lmu-api-local"""
    api = web.api(enabled=why != "desligada")
    if why == "fora da pista":
        api.follow(("Pista", 10), 101.0, False, ME)
    elif why == "desconectado":
        api.pause()
    web.run(api, 10.0)
    assert web.asked == [] and api.data().plan is None


@pytest.mark.parametrize("status", [403, 429])
def test_recusa_do_jogo_desliga_na_primeira_ate_a_sessao_acabar(web: FakeWeb, status: int) -> None:
    """telemetria/lmu-api-local"""
    api = web.api()
    web.run(api, 5.0)
    assert api.data().plan is not None
    web.status, before = status, len(web.asked)
    web.run(api, 20.0)
    assert len(web.asked) == before + 1
    assert api.take_notice() == BLOCKED_NOTICE and api.take_notice() == ""
    assert api.data().plan is None and api.data().forecast == {}

    web.status = 200
    api.configure(False, 6397)
    api.configure(True, 6397)  # religar nao passa por cima do bloqueio
    api.pause()
    api.follow(("Pista", 10), 130.0, True, ME)  # nem sair e voltar na mesma sessao
    web.run(api, 10.0)
    assert len(web.asked) == before + 1
    api.follow(("Pista", 11), 0.0, True, ME)
    web.run(api, 5.0)
    assert api.data().plan is not None


def test_sessao_reiniciada_libera_a_leitura(web: FakeWeb) -> None:
    """telemetria/lmu-api-local"""
    api = web.api()
    web.status = 403
    web.run(api, 2.0)
    web.status = 200
    api.follow(("Pista", 10), 99.0, True, ME)  # um segundo a menos ainda e a mesma
    web.run(api, 3.0)
    assert len(web.asked) == 1
    api.follow(("Pista", 10), 5.0, True, ME)
    web.run(api, 3.0)
    assert len(web.asked) > 1


@pytest.mark.parametrize("how", ["sem resposta", "codigo 500", "nao e json", "outro formato", "grande demais", "aninhado demais"])
def test_tres_falhas_seguidas_desligam(web: FakeWeb, how: str) -> None:
    """telemetria/lmu-api-local"""
    api = web.api()
    if how == "sem resposta":
        web.error = ConnectionRefusedError()
    elif how == "codigo 500":
        web.status = 500
    else:
        bad = {"nao e json": b"<html>", "outro formato": {"x": 1}, "grande demais": b"[" + b" " * MAX_BODY + b"]",
               "aninhado demais": b"[" * 200_000}[how]
        web.bodies = {name: bad if how != "outro formato" else ["x"] for name in PATHS}
    web.run(api, 2.0)
    assert len(web.asked) == 2 and api.take_notice() == ""
    web.run(api, 20.0)
    assert len(web.asked) == 3 and api.take_notice() == FAILING_NOTICE


def test_uma_resposta_boa_zera_a_conta_de_falhas(web: FakeWeb) -> None:
    """telemetria/lmu-api-local"""
    api = web.api()
    for _ in range(4):
        web.status = 500
        web.run(api, 2.0)
        web.status = 200
        web.run(api, 3.0)
    assert api.take_notice() == "" and api.data().plan is not None


def test_plano_velho_some_e_resposta_da_sessao_anterior_nao_entra(web: FakeWeb) -> None:
    """telemetria/lmu-api-local"""
    api = web.api()
    api.step()
    web.now += 10.0
    assert api.data().plan is not None
    web.now += 0.1
    assert api.data().plan is None

    real = web.get

    def session_ends_meanwhile(port: int, path: str) -> tuple[int, bytes]:
        api.follow(("Pista", 11), 0.0, True, ME)
        return real(port, path)

    api._get = session_ends_meanwhile
    api.step()
    assert api.data().plan is None and len(web.asked) == 2


def test_a_consulta_roda_fora_do_ciclo_de_telemetria() -> None:
    """telemetria/lmu-api-local: jogo que demora a responder nao segura quem le a telemetria."""
    asked, release = threading.Event(), threading.Event()

    def slow(_port: int, _path: str) -> tuple[int, bytes]:
        asked.set()
        release.wait(5.0)
        return 200, json.dumps(_menu()).encode()

    api = LMULocalApi(True, get=slow)
    began = time.monotonic()
    api.follow(("Pista", 10), 1.0, True, ME)
    assert asked.wait(5.0) and api.data().plan is None and time.monotonic() - began < 4.0
    api.pause()
    release.set()
    api._thread.join(5.0)
    assert not api._thread.is_alive()


# --- telemetria/lmu-api-dados


def test_o_que_se_aproveita_do_menu() -> None:
    """telemetria/lmu-api-dados"""
    plan = api_mod.parse_plan(_menu())
    assert plan == PitMenuPlan(energy_pct=60.0, fuel_ratio=0.67, tires=dict.fromkeys(("fl", "fr", "rl", "rr"), "médio"))
    other = [
        _line("FUEL:", 0, "40.5 L"), _line("FL TIRE:", 0, "Sem alteração"), _line("RR TIRE:", 1, "x", "Novo Molhado"),
        _line("DAMAGE:", 1, "Não", "Reparar tudo"), _line("REPLACE BRAKES:", 1, "Não", "Sim"), _line("F WING:", 9, "1"),
    ]
    assert api_mod.parse_plan(other) == PitMenuPlan(fuel_l=40.5, tires={"rr": "molhado"}, repair="Reparar tudo", brakes=True)
    for bad in ({}, [], [1], [{"name": "FUEL:"}]):
        with pytest.raises(ValueError):
            api_mod.parse_plan(bad)


def test_consumo_por_volta_e_so_o_do_piloto_e_pula_a_parada() -> None:
    """telemetria/lmu-api-dados: 5 quedas no maximo, sem a volta seguinte a parada."""
    assert api_mod.parse_usage(_usage(), ME) == (pytest.approx((0.04 + 0.05 + 0.05) / 3), pytest.approx(0.03))
    assert api_mod.parse_usage(_usage(), "Ninguem") == (None, None)
    long = {ME: [{"lap": n, "pit": False, "ve": 1.0 - (0.1 if n else 0.0) - n * 0.01} for n in range(7)]}
    assert api_mod.parse_usage(long, ME)[0] == pytest.approx(0.01)  # a primeira queda, de 0,11, ja saiu da janela
    with pytest.raises(ValueError):
        api_mod.parse_usage([], ME)


def _lmu(web: FakeWeb) -> tuple[FakeGame, LMUClient]:
    game = FakeGame(frame())
    client = LMUClient(
        open_memory=game.open, game_running=lambda: True, clock=lambda: game.now,
        local_api=LMULocalApi(True, get=web.get, clock=lambda: web.now, threaded=False),
    )
    return game, client


def test_o_estado_ganha_plano_previsao_e_consumo(web: FakeWeb) -> None:
    """telemetria/lmu-api-dados"""
    game, client = _lmu(web)
    first = client.read_state()
    assert first.pit_menu is None and first.forecast is None and not first.supports("pit.plan")
    assert first.energy.avg_per_lap_pct is None
    web.run(client.local_api, 6.0)
    state = client.read_state()
    assert state.pit_menu.energy_pct == 60.0 and state.pit_menu.stop_sec == 12.0 and state.supports("pit.plan")
    assert not state.supports("pit.commands")
    assert [p.rain_pct for p in state.forecast] == [0, 0, 10, 40, 20]
    assert state.session_elapsed_pct == pytest.approx(1000.0 / 2800.0 * 100.0)
    assert state.energy.avg_per_lap_pct == pytest.approx(4.67) and state.energy.laps_remaining == pytest.approx(16.07, abs=0.01)
    assert state.fuel.avg_per_lap_l == pytest.approx(3.0) and state.fuel.laps_remaining == pytest.approx(20.0)
    assert "Outro Piloto" not in repr(client.local_api.data()) + json.dumps(state.to_ai_snapshot())

    info = game.data.scoring.scoringInfo
    info.mEndET, info.mMaxLaps = 0.0, 40  # por voltas: o lider diz quanto ja passou
    by_laps = client.read_state()
    assert by_laps.session_elapsed_pct == pytest.approx(100.0 - by_laps.session_laps_remain / 40 * 100.0)
    info.mMaxLaps = 2_147_483_647
    assert client.read_state().session_elapsed_pct is None
    info.mEndET = 2800.0

    client._energy._used.append(8.0)  # media medida nesta sessao vale mais
    assert client.read_state().energy.avg_per_lap_pct == 8.0

    game.data.scoring.scoringInfo.mInRealtime = False
    assert client.read_state().pit_menu is None
    client.disconnect()
    assert client.local_api.data().plan is None
    asked = len(web.asked)
    web.run(client.local_api, 10.0)
    assert len(web.asked) == asked


def test_previsao_e_a_da_sessao_em_curso(web: FakeWeb) -> None:
    """telemetria/lmu-api-dados"""
    game, client = _lmu(web)
    game.data.scoring.scoringInfo.mSession = 1
    client.read_state()
    web.run(client.local_api, 6.0)
    assert client.read_state().forecast is None  # treino: so veio a da corrida
    move(game.data, 1.0)
    assert player(game.data)[0].mIsPlayer


# --- box/lmu-plano-lido


def _with_plan(**changes: Any) -> RaceState:
    plan = PitMenuPlan(energy_pct=60.0, fuel_ratio=0.67, tires=dict.fromkeys(("fl", "fr", "rl", "rr"), "médio"), stop_sec=12.0)
    for name, value in changes.items():
        setattr(plan, name, value)
    return RaceState(connected=True, game="lmu", pit_menu=plan)


def test_fala_do_plano_lido() -> None:
    """box/lmu-plano-lido"""
    assert spoken.pit_plan_reply(_with_plan()) == (
        "Marcado no box: energia virtual em 60 por cento; taxa de combustível 0,67; quatro pneus com composto médio. "
        "Parada de cerca de 12 segundos."
    )
    mixed = _with_plan(energy_pct=None, fuel_l=40.0, tires={"fl": "médio", "rr": "molhado"}, repair="Tudo", brakes=True, stop_sec=None)
    said = spoken.pit_plan_reply(mixed)
    assert "40 litros" in said and "composto médio" in said and "composto molhado" in said
    assert "reparo: Tudo" in said and "troca de freios" in said and "Parada" not in said
    assert spoken.pit_plan_reply(_with_plan(energy_pct=0.0, tires={})) == "Nada marcado no box agora."
    assert spoken.pit_plan_reply(RaceState(connected=True, game="lmu")) == spoken.LMU_NO_PLAN


def test_telas_mostram_o_plano_so_quando_ele_existe(tmp_path: Path) -> None:
    """box/lmu-plano-lido: ponte, processo dos overlays e OBS."""
    lines = ["Energia 60%", "Taxa 0,67", "Quatro pneus: médio", "Parada ~12 s"]
    state = _with_plan()
    obs = serialize_obs_state(state)
    assert obs["pit_menu"] == lines and "pit.plan" in obs["caps"] and "pit.commands" not in obs["caps"]
    none = serialize_obs_state(RaceState(connected=True, game="lmu"))
    assert none["pit_menu"] is None and "pit.plan" not in none["caps"]
    app = _app(tmp_path, "lmu")
    try:
        app._latest_state = state
        sent = json.loads(json.dumps(WebUIBridge(app).build_state_payload()))
        assert sent["pit"]["menu_lines"] == lines and "pit.plan" in sent["capabilities"]
        remote = RaceState()
        apply_bridge_messages_to_state(remote, sent)
        assert remote.pit_menu == state.pit_menu and remote.supports("pit.plan")
        app._latest_state = RaceState(connected=True, game="lmu")
        sent = WebUIBridge(app).build_state_payload()
        apply_bridge_messages_to_state(remote, sent)
        assert sent["pit"]["menu_lines"] is None and "pit.plan" not in sent["capabilities"] and remote.pit_menu is None
    finally:
        app.stop()


def test_cartoes_do_plano_no_overlay_e_nas_telas() -> None:
    """box/lmu-plano-lido: cartao nativo, do OBS, do Modo Foco e resumo do Pit Wall; o Mini Combustivel segue com a energia."""
    from PySide6.QtWidgets import QApplication

    from src.obs import overlay_server
    from src.ui.desktop import extra_overlays

    QApplication.instance() or QApplication([])
    drawn: list[list[str]] = []
    widget = extra_overlays.ApexAIOverlayWidget()
    widget.resize(420, 250)
    widget.set_show_context_cards(True)
    original = extra_overlays.ApexAIOverlayWidget._draw_pit_menu
    extra_overlays.ApexAIOverlayWidget._draw_pit_menu = staticmethod(lambda p, r, s, lines: (drawn.append(lines), original(p, r, s, lines)))
    try:
        widget._state, widget._active_card = _with_plan(), "pit"
        widget.grab()
    finally:
        extra_overlays.ApexAIOverlayWidget._draw_pit_menu = staticmethod(original)
    assert drawn and drawn[0][0] == "Energia 60%"
    # o plano some com o cartao aberto: o do iRacing nao pode aparecer no lugar
    widget._active_card, widget._last_card_ts = "pit", time.monotonic()
    widget.set_live_data(_with_plan())
    assert widget._active_card == "pit"
    widget.set_live_data(RaceState(connected=True, game="lmu"))
    assert widget._active_card is None
    page = overlay_server._html_apex_ai()
    assert "slice(0, 6)" not in page[page.index("Array.isArray(st.pit_menu)"):][:400]  # a parada e a ultima linha
    assert "Array.isArray(st.pit_menu)" in page and ".textContent = line" in page
    focus = (ROOT / "frontend/src/views/FocusModeView.tsx").read_text(encoding="utf-8")
    wall = (ROOT / "frontend/src/views/PitWallView.tsx").read_text(encoding="utf-8")
    assert "menuLines.map(" in focus and "menuLines ? boxSummaryText : boxNote" in wall


# --- ia


def test_previsao_na_resposta_sem_ia() -> None:
    """ia/lmu-previsao-do-tempo"""
    state = RaceState(connected=True, game="lmu", session_elapsed_pct=60.0)
    plain = spoken.forecast_sentence(state)
    state.forecast = [ForecastPoint(pct, rain) for pct, rain in ((0, 90), (25, 80), (50, 70), (75, 40), (100, 20))]
    assert plain == "" and spoken.forecast_sentence(state) == (
        " A previsão dá até 70 por cento de chance de chuva, neste trecho da sessão."
    )
    state.session_elapsed_pct = 20.0
    state.forecast[0].rain_pct = 10.0
    assert "80 por cento de chance de chuva, no primeiro quarto" in spoken.forecast_sentence(state)
    state.forecast[0].rain_pct = 90.0
    state.session_elapsed_pct = 100.0
    assert "20 por cento de chance de chuva, neste trecho da sessão" in spoken.forecast_sentence(state)
    state.session_elapsed_pct = 26.0  # o ponto dos 25 por cento acabou de passar e ainda vale
    assert "80 por cento de chance de chuva, neste trecho da sessão" in spoken.forecast_sentence(state)
    state.session_elapsed_pct = None
    assert spoken.forecast_sentence(state) == (
        " Na sessão inteira, a previsão dá até 90 por cento de chance de chuva, no começo da sessão."
    )
    state.forecast = [ForecastPoint(100, 0.0)]
    assert spoken.forecast_sentence(state) == " Sem chuva na previsão até o fim da sessão."


def test_contexto_da_ia_leva_plano_e_previsao_so_quando_lidos() -> None:
    """ia/contexto-por-jogo"""
    bare = json.dumps(RaceState(connected=True, game="lmu").to_ai_snapshot())
    assert "scheduled_pit_service" not in bare and "forecast" not in bare
    state = _with_plan()
    state.forecast, state.session_elapsed_pct = [ForecastPoint(50, 30.0, "Nublado", 24.0)], 41.6
    snap = state.to_ai_snapshot()
    plan = snap["pit_and_stint"]["scheduled_pit_service"]
    assert plan["energy_pct"] == 60.0 and None not in plan.values() and "fuel_l" not in plan
    assert snap["forecast"] == {
        "session_elapsed_pct": 42, "points": [{"session_pct": 50, "rain_pct": 30.0, "sky": "Nublado", "temp_c": 24.0}],
    }
    iracing = RaceState(connected=True).to_ai_snapshot()
    assert "has_any_service" in iracing["pit_and_stint"]["scheduled_pit_service"] and "forecast" not in iracing


# --- interface/lmu-api-local-chave


def _app(tmp_path: Path, game: str) -> RaceEngineerApp:
    return RaceEngineerApp(
        load_settings(DEFAULTS, game), config_path=tmp_path / "settings.yaml", env_path=tmp_path / ".env", mode="mock",
        game=game, dry_run_audio=True, enable_voice=False,
    )


@pytest.fixture
def make_app(tmp_path: Path) -> Iterator[Callable[[str], RaceEngineerApp]]:
    apps: list[RaceEngineerApp] = []

    def build(game: str) -> RaceEngineerApp:
        apps.append(_app(tmp_path, game))
        return apps[-1]

    yield build
    for app in apps:
        app.stop()


def test_de_fabrica_desligada_e_valor_estranho_vale_o_de_fabrica() -> None:
    """interface/lmu-api-local-chave"""
    assert load_settings(DEFAULTS, "lmu")["local_api"] == {"enabled": False, "port": 6397, "write": False}
    for raw in (None, [], {"enabled": "sim", "port": "6397"}, {"enabled": 1, "port": 0}, {"port": 65536}, {"port": True}):
        assert local_api_config({"local_api": raw}) == (False, 6397, False)
    assert local_api_config({"local_api": {"enabled": True, "port": 65535}}) == (True, 65535, False)


@pytest.mark.parametrize("bad", [{"enabled": "sim"}, {"enabled": None}, {"port": 0}, {"port": 65536}, {"port": 1.5}, {"port": True}, {"port": None}])
def test_valor_de_outro_tipo_e_recusado(bad: dict[str, Any]) -> None:
    """interface/lmu-api-local-chave"""
    with pytest.raises(ValueError, match="local_api"):
        _check_settings_patch({"local_api": bad})
    _check_settings_patch({"local_api": {"enabled": True, "port": 1}})


def test_chave_vale_na_hora_e_so_no_lmu(make_app: Callable[[str], RaceEngineerApp], web: FakeWeb) -> None:
    """interface/lmu-api-local-chave"""
    app = make_app("lmu")
    reader = app.telemetry.local_api = web.api(enabled=False)
    public = app.apply_settings_update({"local_api": {"enabled": True}})
    assert public["local_api"] == {"enabled": True, "port": 6397, "write": False} and reader.enabled
    assert app.apply_settings_update({"local_api": {"port": 7000}})["local_api"] == {"enabled": True, "port": 7000, "write": False}
    assert reader.port == 7000
    app.apply_settings_update({"local_api": {"enabled": False}})
    web.run(reader, 5.0)
    assert web.asked == []
    with pytest.raises(ValueError, match="não existe no iRacing"):
        app.apply_settings_update({"_game": "iracing", "local_api": {"enabled": True}})


def test_grupo_do_lmu_editado_com_o_iracing_ativo(make_app: Callable[[str], RaceEngineerApp]) -> None:
    """interface/lmu-api-local-chave"""
    app = make_app("iracing")
    public = app.apply_settings_update({"_game": "lmu", "local_api": {"enabled": True, "port": 7001}})
    assert public["local_api"] == {"enabled": True, "port": 7001, "write": False}
    assert app._store.view("lmu")["local_api"] == {"enabled": True, "port": 7001}
    assert app.get_public_settings()["local_api"]["enabled"] is False
    view = (ROOT / "frontend/src/views/SettingsView.tsx").read_text(encoding="utf-8")
    assert "tab === 'alertas' && game?.id === 'lmu'" in view and "Ler o plano de box do jogo" in view


def test_leitura_desligada_vira_aviso_de_sistema(make_app: Callable[[str], RaceEngineerApp], web: FakeWeb) -> None:
    """telemetria/lmu-api-local"""
    app = make_app("lmu")
    app.telemetry.local_api = web.api()
    web.status = 429
    web.run(app.telemetry.local_api, 2.0)
    app._local_api_stage()
    app._local_api_stage()
    assert [n["text"] for n in app._system_feed if n["tag"] == "LMU"] == [BLOCKED_NOTICE]
    make_app("iracing")._local_api_stage()  # o leitor do iRacing nao tem API local


def _ask(text: str, state: RaceState) -> str:
    router = CommandRouter()
    routed = router.try_handle_local(text, state, None)
    return (routed if routed.handled else router.try_handle_factual_query(text, state)).reply


def test_perguntas_de_clima_e_de_plano_pelo_roteador() -> None:
    """box/lmu-plano-lido e ia/lmu-previsao-do-tempo: do texto do piloto ate a resposta, e a recusa de marcar."""
    state = _with_plan()
    state.forecast = [ForecastPoint(100, 30.0)]
    assert "energia virtual em 60 por cento" in _ask("o que está marcado no box", state)
    assert "30 por cento de chance de chuva" in _ask("vai chover", state)
    asked = CommandRouter.parse_local_actions("coloca 40 litros")
    assert asked and CommandRouter.execute_actions(asked, state, PitController(LMUClient())) == [spoken.LMU_NO_BOX]
    dry = RaceState(connected=True, game="lmu")
    assert _ask("o que está marcado no box", dry) == spoken.LMU_NO_PLAN and "previs" not in _ask("vai chover", dry).lower()


def test_restaurar_padrao_da_secao_do_plano() -> None:
    """interface/restaurar-padrao-por-secao e interface/lmu-api-local-chave: porta trocada volta a de fabrica."""
    from src.rules.alert_catalog import public_settings_defaults
    from src.settings_store import SettingsStore
    from src.telemetry.monitor import read_settings_raw
    from tests.test_configuracoes_por_jogo import _ts

    store = SettingsStore.from_raw(read_settings_raw(ROOT / "config/settings.default.yaml"))
    defaults = json.dumps(public_settings_defaults(store.view("lmu")))
    draft = '{"local_api": {"enabled": true, "port": 1, "write": true}, "alerts": {"chatter": "x"}}'
    out = _ts("settingsSections", f"m.withSectionDefaults({draft}, {defaults}, 'plano_lmu')")
    assert out == {"local_api": {"enabled": False, "port": 6397, "write": False}, "alerts": {"chatter": "x"}}
    assert "restoreButton('plano_lmu')" in (ROOT / "frontend/src/views/SettingsView.tsx").read_text(encoding="utf-8")
