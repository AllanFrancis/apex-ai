"""Auto-Fuel cede ao combustivel marcado no F4, e desfazer preserva ajustes feitos depois da fala."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
import types

import pytest

from src.actions import auto_fuel as af_mod
from src.actions.auto_fuel import AutoFuelConfig, AutoFuelController
from src.actions.pit_controller import PitCommandRecord, PitController, plan_after_commands
from src.main import RaceEngineerApp
from src.telemetry.iracing_client import IRacingClient
from src.telemetry.mock_client import MockTelemetryClient
from src.telemetry.monitor import load_settings
from src.telemetry.state import FuelState, PitState, RaceState, TimingState
from src.ui.web_bridge import WebUIBridge


class Race:
    """Corrida que precisa de 23 L no pit, com relogio controlado pelo teste."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, mode: str = "on_pit_entry", liters: int = 0) -> None:
        self.now = 1000.0
        monkeypatch.setattr(af_mod.time, "monotonic", lambda: self.now)
        self.pit = PitController(MockTelemetryClient(), announce_confirmations=False)
        self.af = AutoFuelController(self.pit, AutoFuelConfig(enabled=True, trigger_mode=mode))
        self.liters = liters
        self.lap = 5

    def tick(self, dt: float = 0.0, liters: int | None = None, **kw) -> float | None:
        self.now += dt
        if liters is not None:
            self.liters = liters
        state = RaceState(
            connected=True, is_on_track=kw.pop("on_track", True), session_type="Race", session_laps_remain=10,
            timing=TimingState(current_lap=self.lap, last_lap_time_sec=90.0, best_lap_time_sec=90.0),
            fuel=FuelState(level_l=10.0, avg_per_lap_l=3.0, max_capacity_l=100.0),
            pit=PitState(
                on_pit_road=kw.pop("pit", False), in_pit_stall=kw.pop("stall", False),
                pit_sv_flags=0x10 if self.liters else 0, pit_sv_fuel_l=float(self.liters),
                sim_autofuel_active=kw.pop("sim_auto", False),
            ),
        )
        return self.af.evaluate(state)


def test_fuel_set_in_f4_before_the_pit_is_kept(monkeypatch) -> None:
    """box/auto-fuel-cede-ao-piloto: 50 L marcados no F4 nao viram 23 L."""
    race = Race(monkeypatch)
    race.tick()
    race.tick(10.0, liters=50)
    assert race.af.manual_override_active is False
    race.tick(0.5)
    assert race.af.manual_override_active is True
    assert race.tick(60.0, pit=True) is None
    assert race.pit.history == []
    # depois da parada, volta a calcular
    race.tick(20.0, pit=True, stall=True)
    race.tick(20.0, pit=True, liters=0)
    race.tick(5.0)
    assert race.tick(600.0, pit=True) == 23.0


def test_unmarking_fuel_in_f4_is_also_a_choice(monkeypatch) -> None:
    """box/auto-fuel-cede-ao-piloto: desmarcar conta como mudanca."""
    race = Race(monkeypatch, liters=30)
    race.tick()
    race.tick(10.0, liters=0)
    race.tick(0.6)
    assert race.tick(60.0, pit=True) is None


def test_change_made_right_at_the_pit_entry_is_kept(monkeypatch) -> None:
    """box/auto-fuel-ponto-de-partida: na entrada do pit nao se espera o meio segundo."""
    race = Race(monkeypatch)
    race.tick()
    race.tick(10.0)
    assert race.tick(0.1, liters=50, pit=True) is None
    assert race.af.manual_override_active is True


def test_untouched_fuel_is_the_starting_point(monkeypatch) -> None:
    """box/auto-fuel-ponto-de-partida: valor que ja estava la, ou que assenta em 2 s, e recalculado."""
    race = Race(monkeypatch, liters=50)
    race.tick()
    race.tick(1.9, liters=40)
    race.tick(30.0)
    assert race.tick(30.0, pit=True) == 23.0


def test_change_after_two_seconds_is_the_pilot(monkeypatch) -> None:
    """box/auto-fuel-ponto-de-partida: o outro lado do limite de 2 s."""
    race = Race(monkeypatch, liters=50)
    race.tick()
    race.tick(2.1, liters=40)
    race.tick(0.6)
    assert race.af.manual_override_active is True


def test_passing_zero_while_the_box_is_rewritten_is_not_the_pilot(monkeypatch) -> None:
    """box/auto-fuel-ponto-de-partida: desfazer limpa e remarca o mesmo valor."""
    race = Race(monkeypatch, liters=50)
    race.tick()
    race.tick(10.0, liters=0)
    race.tick(0.4, liters=50)
    race.tick(5.0, liters=0)
    race.tick(0.4, liters=50)
    race.tick(5.0)
    assert race.af.manual_override_active is False


def test_leaving_the_car_or_turning_on_again_restarts_the_reference(monkeypatch) -> None:
    """box/auto-fuel-ponto-de-partida: valor trocado fora da pista ou com o Auto-Fuel desligado."""
    race = Race(monkeypatch)
    race.tick()
    race.tick(10.0, on_track=False)
    race.tick(10.0, liters=50)
    race.tick(10.0)
    assert race.af.manual_override_active is False

    race.af.update_config(enabled=False)
    race.tick(10.0, liters=60)
    race.af.update_config(enabled=True)
    race.tick(10.0)
    race.tick(10.0)
    assert race.af.manual_override_active is False
    assert race.tick(1.0, pit=True) == 23.0


def test_game_own_autofuel_does_not_silence_ours(monkeypatch) -> None:
    """box/auto-fuel-e-o-automatico-do-jogo: so a mudanca feita com ele desligado e do piloto."""
    race = Race(monkeypatch)
    race.tick(sim_auto=True)
    race.tick(10.0, liters=30, sim_auto=True)
    race.tick(10.0, liters=28, sim_auto=True)
    race.tick(10.0)
    assert race.af.manual_override_active is False
    race.tick(10.0, liters=50)
    race.tick(0.6)
    assert race.af.manual_override_active is True


def test_change_after_continuous_send_still_pauses(monkeypatch) -> None:
    """box/auto-fuel-cede-ao-piloto: depois do primeiro envio, como ja era."""
    race = Race(monkeypatch, mode="continuous")
    assert race.tick() == 23.0
    race.tick(3.0, liters=23)
    race.tick(3.0, liters=50)
    race.tick(0.6)
    race.lap += 1
    assert race.tick(60.0) is None
    assert race.af.manual_override_active is True


def test_sdk_flag_of_the_game_autofuel_reaches_the_state() -> None:
    """box/auto-fuel-e-o-automatico-do-jogo"""

    class FakeIR(dict):
        is_initialized = is_connected = True

        def freeze_var_buffer_latest(self) -> None: ...

        def get_session_info_update_by_key(self, _k):
            return 1

        def __getitem__(self, k):
            return self.get(k)

    for value, expected in ((True, True), (False, False), (None, False)):
        client = IRacingClient(reconnect_interval_sec=0.0)
        client._ir = FakeIR(SessionTick=1, IsOnTrack=True, PlayerCarIdx=0, dpFuelAutoFillActive=value)
        client._connected = True
        assert client.read_state().pit.sim_autofuel_active is expected


def test_plan_after_commands_covers_every_box_command() -> None:
    """box/desfazer-por-lote"""

    def after(flags, *cmds):
        recs = [PitCommandRecord(0.0, "pit", a, v, False) for a, v in cmds]
        return plan_after_commands(flags, 30.0, 0, recs)

    assert after(0x7F, ("clear_tires", 0)) == (0x70, 30.0, 0)
    assert after(0x7F, ("clear_fuel", 0)) == (0x6F, 30.0, 0)
    assert after(0x7F, ("clear_ws", 0), ("clear_fr", 0)) == (0x1F, 30.0, 0)
    assert after(0x7F, ("clear", 0)) == (0, 0.0, 0)
    assert after(0, ("lf", 0), ("rf", 0), ("lr", 0), ("rr", 0)) == (0x0F, 30.0, 0)
    assert after(0, ("fuel", 60), ("ws", 0), ("fr", 0), ("tc", 1)) == (0x70, 60.0, 1)
    chat = PitCommandRecord(0.0, "chat_macro", "macro_1", 1, False)
    assert plan_after_commands(0x10, 30.0, None, [chat]) == (0x10, 30.0, None)


@pytest.fixture
def app(tmp_path: Path):
    cfg = load_settings(Path("config/settings.default.yaml"))
    app = RaceEngineerApp(
        cfg, config_path=tmp_path / "settings.yaml", mode="mock", dry_run_audio=True, enable_voice=False
    )
    yield app
    app.stop()


def _plan(app: RaceEngineerApp) -> tuple[int, float]:
    app._latest_state = app.telemetry.read_state()
    return app._latest_state.pit.pit_sv_flags, app._latest_state.pit.pit_sv_fuel_l


def _say(app: RaceEngineerApp, text: str) -> tuple[int, float]:
    _plan(app)
    app.handle_command(text)
    return _plan(app)


def test_undo_keeps_what_was_set_later_by_slash_command(app: RaceEngineerApp) -> None:
    """box/desfazer-por-lote: dois comandos desfeitos em sequencia, com /pit no meio."""
    app.pit.clear_all()
    assert _say(app, "troca os quatro pneus") == (0x0F, 0.0)
    assert _say(app, "/pit fuel 60") == (0x1F, 60.0)
    assert _say(app, "marca o para-brisa") == (0x3F, 60.0)
    assert _say(app, "desfaz") == (0x1F, 60.0)
    assert _say(app, "desfaz") == (0x10, 60.0)


def test_undo_keeps_what_was_set_later_by_button(app: RaceEngineerApp) -> None:
    """box/desfazer-por-lote: botao da interface."""
    app.pit.clear_all()
    _say(app, "abastece 40 litros")
    bridge = WebUIBridge(app, port=0)

    async def body() -> dict:
        return {"action": "tires_all"}

    resp = asyncio.run(bridge._handle_pit(types.SimpleNamespace(json=body)))
    assert json.loads(resp.body)["ok"] is True
    assert _plan(app) == (0x1F, 40.0)
    assert _say(app, "desfaz") == (0x0F, 0.0)


def test_undo_without_later_changes_is_unchanged(app: RaceEngineerApp) -> None:
    """box/desfazer-por-lote"""
    app.pit.clear_all()
    app.pit.set_fuel(30)
    assert _say(app, "limpa tudo e abastece 40 litros") == (0x10, 40.0)
    assert _say(app, "desfaz") == (0x10, 30.0)
