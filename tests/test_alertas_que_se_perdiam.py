"""Alertas que deixavam de sair: abastecer pouco, regra vizinha desligada, amarela no box e interrupcao."""
from __future__ import annotations

from pathlib import Path
import threading
import time

import pytest
import yaml

from src.telemetry.monitor import load_settings
from src.audio import player as player_mod
from src.audio.alerts import AlertPriority, FIXED_ALERTS, phrase_versions
from src.audio.player import AudioPlayer
from src.rules.engine import DEFAULT_ENABLED_RULES, RulesConfig, RulesEngine, low_fuel_laps
from src.telemetry.state import RaceState, TrackSurface


def _state(laps: float = 20.0, *, flags: tuple[str, ...] = (), pit: bool = False, in_car: bool = True,
           speed: float = 180.0, incidents: int = 0, limit: int | None = 17) -> RaceState:
    s = RaceState(connected=True, is_on_track=in_car, session_type="Race", session_laps_remain=30, speed_kph=speed)
    s.incidents.track_surface = TrackSurface.ON_TRACK
    s.incidents.my_incident_count = incidents
    s.incidents.incident_limit = limit
    s.fuel.level_l = laps * 3.0
    s.fuel.avg_per_lap_l = 3.0
    s.fuel.laps_remaining = laps
    s.pit.on_pit_road = pit
    s.active_flags = list(flags)
    return s


def _engine(first: RaceState | None = None, audio=None, **off: bool) -> RulesEngine:
    engine = RulesEngine(RulesConfig(enabled_rules={**DEFAULT_ENABLED_RULES, **off}), audio_player=audio)
    engine.evaluate(first or _state())
    return engine


def _ids(engine: RulesEngine, state: RaceState) -> list[str]:
    return [e.alert_id for e in engine.evaluate(state)]


def test_small_refuel_rearms_fuel_alerts() -> None:
    """alertas/combustivel-baixo-e-critico: abastecer 1 volta e chegar de novo a 1,5 avisa de novo."""
    engine = _engine()
    assert _ids(engine, _state(1.5)) == ["fuel_critical"]
    assert _ids(engine, _state(1.0)) == []
    assert _ids(engine, _state(2.5, pit=True)) == []
    assert _ids(engine, _state(2.5)) == ["fuel_low"]
    assert _ids(engine, _state(2.0)) == []
    assert _ids(engine, _state(1.4)) == ["fuel_critical"]
    assert _ids(engine, _state(1.3)) == []


def test_refuel_threshold_is_half_a_liter() -> None:
    """alertas/combustivel-baixo-e-critico: os dois lados de 0,5 L (3 L por volta)."""
    engine = _engine()
    assert _ids(engine, _state(1.2)) == ["fuel_critical"]
    assert _ids(engine, _state(1.2 + 0.4 / 3.0)) == []
    assert _ids(engine, _state(1.2 + 0.6 / 3.0)) == ["fuel_critical"]


def test_new_session_forgets_the_lowest_fuel() -> None:
    """alertas/combustivel-baixo-e-critico"""
    engine = _engine()
    assert _ids(engine, _state(1.2)) == ["fuel_critical"]
    engine.reset()
    engine.evaluate(_state(1.4))
    assert _ids(engine, _state(1.4)) == ["fuel_critical"]


def test_critical_off_falls_back_to_low_fuel() -> None:
    """alertas/combustivel-baixo-e-critico: e cada chave continua calando so o proprio aviso."""
    engine = _engine(fuel_critical=False)
    assert _ids(engine, _state(1.2)) == ["fuel_low"]
    assert _ids(engine, _state(1.0)) == []
    engine = _engine(fuel_low=False)
    assert _ids(engine, _state(2.5)) == []
    assert _ids(engine, _state(1.2)) == ["fuel_critical"]


@pytest.mark.parametrize(
    ("laps", "amount"),
    [(3.0, "três voltas"), (2.4, "três voltas"), (1.9, "duas voltas"), (0.8, "uma volta"), (0.0, "uma volta"),
     (10.0, "dez voltas"), (10.5, "11 voltas")],
)
def test_low_fuel_text_says_the_current_range(laps: float, amount: str) -> None:
    """alertas/combustivel-baixo-diz-a-autonomia: toda versao diz a autonomia arredondada para cima."""
    assert low_fuel_laps(laps) == amount
    for style in ("serio", "parceiro"):
        for version in phrase_versions("fuel_low", style):
            assert f"menos de {amount}" in version.format(voltas=low_fuel_laps(laps)).lower()


class _Voice:
    is_configured = True
    voice_name = "voz"
    sample_rate = 24000


def test_low_fuel_text_beats_the_recorded_audio(tmp_path: Path) -> None:
    """alertas/combustivel-baixo-diz-a-autonomia: gravacao so sem voz configurada."""
    (tmp_path / "voz").mkdir()
    for alert_id in ("fuel_low", "fuel_critical"):
        (tmp_path / "voz" / f"{alert_id}.wav").write_bytes(b"x")
    player = AudioPlayer(cache_dir=tmp_path, tts_client=_Voice(), dry_run=True)
    engine = _engine(audio=player)
    engine.evaluate(_state(1.9))
    engine.evaluate(_state(1.4))
    items = {i.key: i for i in player._queue.queue}
    assert items["fuel_low"].kind == "tts_stream"
    assert items["fuel_low"].text in [v.format(voltas="duas voltas") for v in phrase_versions("fuel_low")]
    # alertas/versao-sorteada-sintetizada-na-hora: com voz, nem o critico toca a gravacao
    assert items["fuel_critical"].kind == "tts_stream"

    mute = AudioPlayer(cache_dir=tmp_path, tts_client=_Voice(), dry_run=True)
    mute.tts_client.is_configured = False
    assert mute.enqueue_alert("fuel_low", text="Menos de duas voltas.")
    assert mute._queue.queue[0].kind == "wav"


def test_near_limit_off_still_reports_the_incident() -> None:
    """alertas/incidentes"""
    engine = _engine(incident_near_limit=False)
    assert _ids(engine, _state(incidents=15)) == ["incident_warning"]
    engine = _engine()
    assert _ids(engine, _state(incidents=13)) == ["incident_warning"]
    assert _ids(engine, _state(incidents=14)) == ["incident_near_limit"]
    engine = _engine(incident_warning=False)
    assert _ids(engine, _state(incidents=2)) == []
    assert _ids(engine, _state(incidents=15)) == ["incident_near_limit"]


@pytest.mark.parametrize("away", [{"pit": True, "speed": 60.0}, {"in_car": False, "speed": 0.0}])
def test_yellow_seen_in_the_box_is_spoken_once_on_track(away: dict) -> None:
    """alertas/bandeiras-so-pilotando"""
    engine = _engine()
    assert _ids(engine, _state(flags=("yellow",), **away)) == []
    assert _ids(engine, _state(flags=("yellow",), speed=20.0)) == []
    assert _ids(engine, _state(flags=("yellow",))) == ["yellow_flag"]
    assert _ids(engine, _state(flags=("yellow",))) == []
    # ja falada: passar pelo box com a mesma amarela nao repete
    assert _ids(engine, _state(flags=("yellow",), pit=True)) == []
    assert _ids(engine, _state(flags=("yellow",))) == []


def test_yellow_that_ends_before_the_exit_is_not_spoken() -> None:
    """alertas/bandeiras-so-pilotando"""
    engine = _engine()
    engine.evaluate(_state(flags=("yellow",), pit=True))
    engine.evaluate(_state(pit=True))
    assert _ids(engine, _state()) == []
    engine.evaluate(_state(flags=("yellow",), pit=True))
    engine.reset()
    engine.evaluate(_state(flags=("yellow",)))
    assert _ids(engine, _state(flags=("yellow",))) == []


def test_code_defaults_match_the_settings_file() -> None:
    """alertas/liga-desliga-por-regra"""
    rules = {g: load_settings(Path("config/settings.default.yaml"), g)["alerts"]["rules"] for g in ("iracing", "lmu")}
    assert rules["iracing"] | rules["lmu"] == DEFAULT_ENABLED_RULES
    assert all(on == DEFAULT_ENABLED_RULES[r] for group in rules.values() for r, on in group.items())


@pytest.fixture
def radio(monkeypatch: pytest.MonkeyPatch):
    """Player com uma fala tocando ate ser cortada."""
    monkeypatch.setattr(player_mod, "HELD_ALERT_DELAY_SEC", 0.4)
    played: list[tuple[str, float]] = []
    player = AudioPlayer(dry_run=True, on_play_callback=lambda key, _t: played.append((key, time.monotonic())))
    player.start()
    original, busy = player._play_item, threading.Event()

    def play(item, cancel_ev=None):
        if item.key == "longa":
            busy.set()
            cancel_ev.wait(5.0)
            return
        original(item, cancel_ev)

    monkeypatch.setattr(player, "_play_item", play)
    player.enqueue_pcm(b"\0\0", key="longa")
    assert busy.wait(2.0)
    yield player, played
    player.stop()


def _wait(cond, timeout: float = 3.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.01)
    return False


def test_one_shot_alert_waiting_in_line_comes_back_after_the_interruption(radio) -> None:
    """alertas/interrupcao-pelo-piloto + alertas/aviso-unico-volta-depois + voz/interrupcao-da-fala"""
    player, played = radio
    for alert_id in ("fuel_low", "yellow_flag", "incident_warning", "rival_ahead_pit", "pit_confirmed"):
        assert player.enqueue_alert(alert_id)
    t0 = time.monotonic()
    player.interrupt_speech()
    assert not player.enqueue_alert("fuel_low")  # ainda pendente: nao entra duas vezes
    time.sleep(0.25)
    assert played == []
    player.interrupt_speech()  # o piloto seguiu falando: a espera recomeca
    assert _wait(lambda: len(played) == 2)
    assert [key for key, _ in played] == ["fuel_low", "yellow_flag"]
    assert played[0][1] - t0 >= 0.6
    assert _wait(lambda: player._pending_keys == set())
    assert not player.enqueue_alert("fuel_low")  # agora vale o cooldown normal


def test_critical_alert_still_plays_right_after_the_interruption(radio) -> None:
    """alertas/interrupcao-pelo-piloto"""
    player, played = radio
    player.enqueue_alert("fuel_critical")
    t0 = time.monotonic()
    player.interrupt_speech()
    assert _wait(lambda: played != [])
    assert played[0][0] == "fuel_critical" and played[0][1] - t0 < 0.3


def test_closing_the_player_drops_the_held_alerts(radio) -> None:
    """alertas/aviso-unico-volta-depois"""
    player, played = radio
    player.enqueue_alert("fuel_low")
    player.interrupt_speech()
    player.stop()
    time.sleep(0.5)
    assert played == [] and all(i.key != "fuel_low" for i in player._queue.queue)


def test_only_alerts_that_never_fire_again_are_held() -> None:
    """alertas/interrupcao-pelo-piloto: a lista do contrato."""
    assert {a.alert_id for a in FIXED_ALERTS.values() if a.one_shot} == {
        "fuel_low", "rain_starting", "track_wet", "track_drying", "yellow_flag", "white_flag",
        "energy_low", "full_course_yellow",
    }
    assert all(a.priority != AlertPriority.CRITICAL for a in FIXED_ALERTS.values() if a.one_shot)
