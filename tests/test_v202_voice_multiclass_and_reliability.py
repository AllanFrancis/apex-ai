from __future__ import annotations

from pathlib import Path
import queue
import re
import threading
import time
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from src.actions.command_router import CommandRouter
from src.actions.pit_controller import PitController
from src.ai.strategist import RaceStrategist
from src.audio.local_stt import GROQ_STT_MODEL, GroqWhisperSTT
from src.audio.voice_listener import WakeWordVoiceListener
from src.main import RaceEngineerApp
from src.obs.overlay_server import _serialize_rival
from src.rules.engine import RulesEngine
from src.telemetry.iracing_client import IRacingClient
from src.telemetry.mock_client import MockTelemetryClient
from src.telemetry.state import (
    FuelState,
    PitState,
    RaceState,
    RivalInfo,
    TimingState,
    TireCornerState,
    TiresState,
    TrackWeatherState,
    TrackWetness,
)
from src.ui.overlay_host import _deserialize_rival

@pytest.fixture(autouse=True)
def _serious_openers(monkeypatch: pytest.MonkeyPatch) -> None:
    """Abertura fixa ("Confirmado"): estes testes conferem o que foi feito, nao o sorteio do estilo."""
    from src.audio import alerts as alerts_mod

    monkeypatch.setattr(alerts_mod, "PHRASE_BOOK", alerts_mod.PhraseBook(style="serio"))


class _FakeIR:
    is_initialized = True
    is_connected = True

    def __init__(self, data: dict):
        self._data = data

    def freeze_var_buffer_latest(self) -> None:
        pass

    def get_session_info_update_by_key(self, _k: str) -> int:
        return 1

    def __getitem__(self, key: str):
        return self._data.get(key)


def _multiclass_driver_info() -> dict:
    return {
        "DriverCarIdx": 2,
        "DriverCarFuelMaxLtr": 80.0,
        "DriverCarRedLine": 7800.0,
        "DriverCarSLShiftRPM": 7200.0,
        "DriverCarEstLapTime": 120.0,
        "Drivers": [
            {
                "CarIdx": 0,
                "UserName": "LMP Lider",
                "CarNumber": "3",
                "IRating": 3000,
                "LicString": "A 4.0",
                "LicSubLevel": 400,
                "CarScreenName": "Ligier JS P320",
                "CarClassID": 10,
                "CarClassShortName": "LMP3",
                "CarClassColor": 0xF59E0B,
                "IsSpectator": 0,
                "CarIsPaceCar": 0,
            },
            {
                "CarIdx": 1,
                "UserName": "LMP Segundo",
                "CarNumber": "7",
                "IRating": 2500,
                "LicString": "B 3.0",
                "LicSubLevel": 300,
                "CarScreenName": "Ligier JS P320",
                "CarClassID": 10,
                "CarClassShortName": "LMP3",
                "CarClassColor": 0xF59E0B,
                "IsSpectator": 0,
                "CarIsPaceCar": 0,
            },
            {
                "CarIdx": 2,
                "UserName": "Fernando Neto",
                "CarNumber": "39",
                "IRating": 2100,
                "LicString": "C 3.5",
                "LicSubLevel": 350,
                "CarScreenName": "BMW M2 Racing",
                "CarClassID": 20,
                "CarClassShortName": "BMW M2",
                "CarClassColor": 0x38BDF8,
                "IsSpectator": 0,
                "CarIsPaceCar": 0,
            },
            {
                "CarIdx": 3,
                "UserName": "M2 Rival",
                "CarNumber": "74",
                "IRating": 1950,
                "LicString": "C 2.8",
                "LicSubLevel": 280,
                "CarScreenName": "BMW M2 Racing",
                "CarClassID": 20,
                "CarClassShortName": "BMW M2",
                "CarClassColor": 0x38BDF8,
                "IsSpectator": 0,
                "CarIsPaceCar": 0,
            },
        ],
    }


def _make_multiclass_state() -> RaceState:
    lmp1 = RivalInfo(
        car_idx=0,
        driver_name="LMP Lider",
        car_number="3",
        position=1,
        on_pit_road=False,
        class_position=1,
        car_class_id=10,
        car_class_name="LMP3",
        car_class_color="#f59e0b",
        lap_dist_pct=0.55,
        gap_to_leader_sec=0.0,
        gap_to_player_sec=28.0,
        best_lap_time_sec=120.5,
    )
    lmp2 = RivalInfo(
        car_idx=1,
        driver_name="LMP Segundo",
        car_number="7",
        position=2,
        on_pit_road=False,
        class_position=2,
        car_class_id=10,
        car_class_name="LMP3",
        car_class_color="#f59e0b",
        lap_dist_pct=0.52,
        gap_to_leader_sec=1.5,
        gap_to_player_sec=26.5,
        best_lap_time_sec=122.0,
    )
    me = RivalInfo(
        car_idx=2,
        driver_name="Fernando Neto",
        car_number="39",
        position=3,
        on_pit_road=False,
        class_position=1,
        car_class_id=20,
        car_class_name="BMW M2",
        car_class_color="#38bdf8",
        is_player=True,
        lap_dist_pct=0.40,
        gap_to_leader_sec=0.0,
        gap_to_player_sec=0.0,
        best_lap_time_sec=143.5,
    )
    m2_behind = RivalInfo(
        car_idx=3,
        driver_name="M2 Rival",
        car_number="74",
        position=4,
        on_pit_road=False,
        class_position=2,
        car_class_id=20,
        car_class_name="BMW M2",
        car_class_color="#38bdf8",
        lap_dist_pct=0.38,
        gap_to_leader_sec=1.2,
        gap_to_player_sec=-1.2,
        best_lap_time_sec=144.7,
    )
    rel_ahead = RivalInfo(
        car_idx=1,
        driver_name="LMP Segundo",
        car_number="7",
        position=2,
        lap_dist_pct=0.41,
        on_pit_road=False,
        class_position=2,
        car_class_id=10,
        car_class_name="LMP3",
        gap_to_player_sec=1.4,
    )
    rel_me = RivalInfo(
        car_idx=2,
        driver_name="Fernando Neto",
        car_number="39",
        position=3,
        lap_dist_pct=0.40,
        on_pit_road=False,
        class_position=1,
        car_class_id=20,
        car_class_name="BMW M2",
        is_player=True,
        gap_to_player_sec=0.0,
    )
    rel_behind = RivalInfo(
        car_idx=3,
        driver_name="M2 Rival",
        car_number="74",
        position=4,
        lap_dist_pct=0.39,
        on_pit_road=False,
        class_position=2,
        car_class_id=20,
        car_class_name="BMW M2",
        gap_to_player_sec=-1.2,
    )
    return RaceState(
        connected=True,
        is_on_track=True,
        source="iracing",
        session_type="Race",
        track_name="Sebring International Raceway",
        car_name="BMW M2 Racing",
        player_position=3,
        total_cars=4,
        sof=1,  # offline AI dummy SOF
        fuel=FuelState(level_l=30.0, avg_per_lap_l=2.5, laps_remaining=12.0),
        timing=TimingState(current_lap=4, best_lap_time_sec=143.5),
        pit=PitState(stint_laps=4),
        weather=TrackWeatherState(track_temp_c=31.0, track_wetness=TrackWetness.DRY),
        standings=[lmp1, lmp2, me, m2_behind],
        relative=[rel_ahead, rel_me, rel_behind],
        rival_ahead=None,  # lider na classe!
        rival_behind=m2_behind,
    )


def test_groq_whisper_stt_transcribes_and_sets_cooldown_on_429() -> None:
    stt = GroqWhisperSTT()
    pcm = (np.sin(np.linspace(0, 100, 3200)) * 8000).astype(np.int16).tobytes()

    ok_resp = MagicMock(status_code=200)
    ok_resp.json.return_value = {"text": "  desativa tudo do box  "}
    with patch("src.audio.local_stt.requests.post", return_value=ok_resp) as post_mock:
        out = stt.transcribe_pcm16(pcm, api_key="gsk_valid_key_1234567890", sample_rate=16000, language="pt-BR")
    assert out == "desativa tudo do box"
    assert post_mock.call_args.kwargs["data"]["model"] == GROQ_STT_MODEL

    err_429 = MagicMock(status_code=429)
    with patch("src.audio.local_stt.requests.post", return_value=err_429):
        with pytest.raises(RuntimeError, match="groq_stt_rate_limit"):
            stt.transcribe_pcm16(pcm, api_key="gsk_valid_key_1234567890", sample_rate=16000, language="pt")
    assert stt.is_in_cooldown() is True
    stt.clear_cooldown()
    assert stt.is_in_cooldown() is False


def test_voice_listener_groq_fallback_and_offline_toggle() -> None:
    heard: list[str] = []
    listener = WakeWordVoiceListener(
        mode="ptt",
        stt_provider="whisper",
        groq_whisper_auto=True,
        get_groq_api_key=lambda: "gsk_valid_key_1234567890",
        on_command=lambda cmd: heard.append(cmd),
        should_listen=lambda: True,
    )
    assert listener.active_stt_engine == "groq_whisper"

    # Toggle para forcar 100% offline
    listener.update_config(groq_whisper_auto=False)
    assert listener.active_stt_engine != "groq_whisper"

    # Reativa Groq e simula falha -> fallback imediato para Whisper local
    listener.update_config(groq_whisper_auto=True)
    pcm = (np.ones(6400, dtype=np.int16) * 5000).tobytes()
    with (
        patch.object(listener._groq_stt, "transcribe_pcm16", side_effect=RuntimeError("groq_stt_rate_limit")),
        patch.object(listener._local_stt, "transcribe_pcm16", return_value="reverter") as local_mock,
        patch.object(type(listener._local_stt), "is_configured", property(lambda _self: True)),
    ):
        listener._audio_queue.put_nowait((pcm, True, time.monotonic(), 0, False))
        listener._audio_queue.put_nowait(None)
        listener._stt_loop()

    local_mock.assert_called_once()
    assert heard == ["reverter"]
    metrics = listener.consume_last_turn_metrics()
    assert metrics is not None and metrics["stt_engine"] == "whisper_local"


def test_voice_listener_capture_auto_reconnects_after_portaudio_error() -> None:
    statuses: list[str] = []
    attempts = {"n": 0}

    class _FakeStream:
        def __init__(self, fail_on_read: bool):
            self._fail = fail_on_read

        def start(self) -> None:
            pass

        def read(self, blocksize: int):
            if self._fail:
                raise RuntimeError("Unanticipated host error [PaErrorCode -9999]")
            listener._stop_event.set()
            return np.zeros((blocksize, 1), dtype=np.int16), False

        def stop(self) -> None:
            pass

        def close(self) -> None:
            pass

    class _FakeSD:
        def InputStream(self, **_kwargs):
            attempts["n"] += 1
            return _FakeStream(fail_on_read=(attempts["n"] == 1))

    listener = WakeWordVoiceListener(
        mode="ptt",
        on_status=lambda st, _d: statuses.append(st),
        should_listen=lambda: True,
    )
    orig_wait = listener._stop_event.wait
    with (
        patch("src.audio.voice_listener.sd", _FakeSD()),
        patch.object(listener._stop_event, "wait", side_effect=lambda _t: orig_wait(0.01)),
    ):
        listener._capture_loop()

    assert attempts["n"] >= 2
    assert "reconnecting" in statuses


def test_local_fallback_is_honest_and_separates_ahead_behind_multiclass() -> None:
    st = _make_multiclass_state()

    # Pergunta desconexa nao deve despejar telemetria aleatoria
    unrelated = RaceStrategist._local_fallback("o que significa stint?", st)
    # ia/sem-ia-avisa-e-segue: diz que esta sem IA e o que segue funcionando
    assert " ia " in f" {unrelated.lower()} " and "box e combustível" in unrelated.lower()
    assert "litros" not in unrelated.lower()

    # Pergunta de comando nao deve responder combustivel/clima
    cmd_fb = RaceStrategist._local_fallback("Desmarquei tudo no box", st)
    assert "box e combustível" in cmd_fb.lower() and "litros" not in cmd_fb.lower()

    # Frente vs tras separados em multiclasse
    ahead_fb = RaceStrategist._local_fallback("como está o carro à frente?", st)
    assert "líder da sua classe" in ahead_fb.lower()
    assert "m2 rival" not in ahead_fb.lower()

    behind_fb = RaceStrategist._local_fallback("quanto está o carro detrás?", st)
    assert "p2 na classe" in behind_fb.lower()
    assert "1,2 segundos" in behind_fb
    assert "líder da sua classe" not in behind_fb.lower()

    # SOF <= 1 ocultado
    sof_fb = RaceStrategist._local_fallback("o que significa sof?", st)
    assert "está em 1." not in sof_fb.lower()


def test_ai_snapshot_includes_multiclass_and_on_track_fields() -> None:
    st = _make_multiclass_state()
    snap = st.to_ai_snapshot()
    sess = snap["session"]
    assert sess["is_multiclass"] is True
    assert sess["class_name"] == "BMW M2"
    assert sess["class_position"] == 1
    assert sess["class_total"] == 2
    assert sess["overall_position"] == 3
    assert sess["sof"] is None
    assert snap["class_leader"]["driver"] == "Fernando Neto"
    assert snap["class_rival_ahead"] is None
    assert snap["class_rival_behind"]["driver"] == "M2 Rival"
    assert snap["on_track_ahead"]["driver"] == "LMP Segundo"
    assert snap["on_track_behind"]["driver"] == "M2 Rival"


def test_command_router_fixes_real_29dec_transcripts_and_ptpt() -> None:
    router = CommandRouter()
    st = _make_multiclass_state()

    # Typos reais -> acoes corretas
    for phrase in (
        "e zaciva todo do box.",
        "Disativa, tudo do box.",
        "desativa a todos do box.",
        "Desmarquei tudo no box.",
        "Quero entrar no box e não fazer nada.",
    ):
        acts = router.parse_local_actions(phrase)
        assert acts and acts[0].name == "clear_all", f"{phrase!r} -> {acts}"

    for rev in ("e vestir,", "Devistei", "Revestes, porra!"):
        acts = router.parse_local_actions(rev)
        assert acts and acts[0].name == "revert_last_action", f"{rev!r} -> {acts}"

    acts_inputs = router.parse_local_actions("Ativar overlay em putz 60hz")
    assert any(a.name == "set_overlay" and a.params.get("target") == "inputs" and a.params.get("enabled") is True for a in acts_inputs)

    acts_grid = router.parse_local_actions("Ativar o verde e grigia.")
    assert any(a.name == "set_overlay" and a.params.get("target") == "standings" for a in acts_grid)

    acts_multi = router.parse_local_actions("ativar overlay de grid, relativ e alvivo")
    targets = {a.params.get("target") for a in acts_multi if a.name == "set_overlay"}
    assert {"standings", "relative", "apex_ai"}.issubset(targets)

    acts_delta = router.parse_local_actions("Zacivar o deota.")
    assert any(a.name == "set_overlay" and a.params.get("target") == "delta_bar" and a.params.get("enabled") is False for a in acts_delta)

    acts_rf = router.parse_local_actions("Trocar pneu, diante, direto,")
    assert acts_rf and acts_rf[0].name == "change_tires"
    assert acts_rf[0].params == {"lf": False, "rf": True, "lr": False, "rr": False}

    acts_wet = router.parse_local_actions("Quero trocar pneus para mulhar.")
    assert any(a.name == "set_tire_compound" and a.params.get("compound") == "wet" for a in acts_wet)
    assert any(a.name == "change_tires" for a in acts_wet)

    acts_nofuel = router.parse_local_actions("Não quero abastecer no box.")
    assert any(a.name == "clear_fuel" for a in acts_nofuel)

    # Traducao no chat deve delegar para a IA (nao enviar texto literal em portugues)
    acts_tr = router.parse_local_actions("Manda boa noite em inglês no chat.")
    assert not any(a.name == "send_chat_text" for a in acts_tr)

    # SOF=1 nao deve ser anunciado
    res_cars = router.try_handle_factual_query("Quantas pessoas na corrida?", st)
    assert res_cars.handled is True
    assert "sof" not in res_cars.reply.lower()

    # Posicao multiclasse
    res_pos = router.try_handle_factual_query("Qual minha posição na minha classe?", st)
    assert res_pos.handled is True
    assert "p1 de 2 na classe bmw m2" in res_pos.reply.lower()
    assert "p3 no geral" in res_pos.reply.lower()

    # Frente vs tras PT-PT/PT-BR
    res_front = router.try_handle_factual_query("Quanto está o carro à frente?", st)
    assert res_front.handled is True
    assert "líder da sua classe" in res_front.reply.lower()
    res_back = router.try_handle_factual_query("Distância para o carro detrás?", st)
    assert res_back.handled is True
    assert "1,2" in res_back.reply and "líder" not in res_back.reply.lower()


def test_iracing_client_lap0_grid_qualify_gap_and_multiclass_rivals() -> None:
    payload = {
        "SessionTick": 42,
        "SessionNum": 0,
        "SessionState": 4,
        "IsOnTrack": True,
        "PlayerCarIdx": 2,
        "Lap": 0,
        "LapCompleted": -1,
        "LapDistPct": 0.15,
        "DriverInfo": _multiclass_driver_info(),
        "WeekendInfo": {"TrackDisplayName": "Sebring", "SubSessionID": 0, "Official": 0},
        "SessionInfo": {"Sessions": [{"SessionType": "Open Qualify"}]},
        # Todos com CarIdxPosition == 0 (volta 0) e CarIdxF2Time com valores brutos enganosos
        "CarIdxPosition": [0, 0, 0, 0],
        "CarIdxClassPosition": [0, 0, 0, 0],
        "CarIdxF2Time": [120.9, 122.4, 144.5, 145.6],
        "CarIdxBestLapTime": [120.9, 122.4, 144.5, 145.6],
        "CarIdxLastLapTime": [0.0, 0.0, 0.0, 0.0],
        "CarIdxLap": [0, 0, 0, 0],
        "CarIdxLapCompleted": [-1, -1, -1, -1],
        "CarIdxLapDistPct": [0.3, 0.25, 0.15, 0.10],
        "CarIdxEstTime": [36.0, 30.0, 21.0, 14.0],
        "CarIdxOnPitRoad": [False, False, False, False],
        "CarIdxTrackSurface": [3, 3, 3, 3],
        "CarIdxSessionFlags": [0, 0, 0, 0],
    }
    client = IRacingClient(reconnect_interval_sec=0.0)
    client._ir = _FakeIR(payload)
    client._connected = True
    st = client.read_state()

    # Todos os 4 carros aparecem mesmo com CarIdxPosition=0
    assert len(st.standings) == 4
    by_idx = {e.car_idx: e for e in st.standings}

    # GAP calculado dentro de cada classe (nao 120.9 / 144.5!)
    assert by_idx[0].gap_to_leader_sec == pytest.approx(0.0, abs=0.01)
    assert by_idx[1].gap_to_leader_sec == pytest.approx(1.5, abs=0.01)
    assert by_idx[2].gap_to_leader_sec == pytest.approx(0.0, abs=0.01)
    assert by_idx[3].gap_to_leader_sec == pytest.approx(1.1, abs=0.01)

    # Rivais separados pela classe (Fernando e P1 na BMW M2 -> sem rival_ahead na classe; rival_behind = M2 Rival)
    assert st.rival_ahead is None
    assert st.rival_behind is not None and st.rival_behind.driver_name == "M2 Rival"


def test_overlay_rival_serialization_preserves_multiclass_fields() -> None:
    orig = RivalInfo(
        car_idx=17,
        driver_name="Fernando Neto",
        car_number="39",
        position=23,
        lap_dist_pct=0.45,
        on_pit_road=False,
        class_position=1,
        car_class_id=4029,
        car_class_name="BMW M2 Racing",
        car_class_color="#38bdf8",
        best_lap_time_sec=143.589,
        out_lap=True,
        is_player=True,
    )
    ser = _serialize_rival(orig)
    assert ser["car_idx"] == 17
    assert ser["class_id"] == 4029
    assert ser["class_pos"] == 1
    assert ser["out_lap"] is True

    deser = _deserialize_rival(ser)
    assert deser.car_idx == 17
    assert deser.car_class_id == 4029
    assert deser.class_position == 1
    assert deser.best_lap_time_sec == pytest.approx(143.589, abs=0.001)
    assert deser.out_lap is True


def test_estimated_tire_wear_drops_each_lap() -> None:
    st0 = RaceState(
        pit=PitState(stint_laps=0),
        tires=TiresState(compound_label="D", fl=TireCornerState(last_pit_wear_pct=100.0)),
        weather=TrackWeatherState(track_temp_c=32.0, track_wetness=TrackWetness.DRY),
    )
    st5 = RaceState(
        pit=PitState(stint_laps=5),
        tires=TiresState(compound_label="D", fl=TireCornerState(last_pit_wear_pct=100.0)),
        weather=TrackWeatherState(track_temp_c=32.0, track_wetness=TrackWetness.DRY),
    )
    st12 = RaceState(
        pit=PitState(stint_laps=12),
        tires=TiresState(compound_label="D", fl=TireCornerState(last_pit_wear_pct=100.0)),
        timing=TimingState(best_lap_time_sec=90.0, recent_lap_times_sec=[90.0, 90.8, 91.0, 91.1]),
        weather=TrackWeatherState(track_temp_c=32.0, track_wetness=TrackWetness.DRY),
    )
    e0 = RulesEngine.estimate_stint_status(st0)
    e5 = RulesEngine.estimate_stint_status(st5)
    e12 = RulesEngine.estimate_stint_status(st12)
    assert e0.estimated_wear_pct == 100
    assert 70 <= e5.estimated_wear_pct < 100
    assert 15 <= e12.estimated_wear_pct < e5.estimated_wear_pct


def test_atomic_config_write_is_thread_safe(tmp_path: Path) -> None:
    cfg = tmp_path / "settings.yaml"
    lock = threading.Lock()
    errors: list[Exception] = []

    def _writer(tid: int) -> None:
        for i in range(15):
            try:
                RaceEngineerApp._write_config_atomic(cfg, f"tid: {tid}\nseq: {i}\n", lock)
            except Exception as exc:
                errors.append(exc)

    threads = [threading.Thread(target=_writer, args=(t,)) for t in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    assert cfg.is_file()
    leftovers = list(tmp_path.glob("*.tmp"))
    assert leftovers == []


def test_credits_view_updated_and_no_star_icons() -> None:
    credits_path = Path(__file__).resolve().parents[1] / "frontend" / "src" / "views" / "CreditsView.tsx"
    tsx = credits_path.read_text(encoding="utf-8")
    assert "Issue #3" in tsx
    assert "Issue #1" not in tsx
    assert "gamer_darm" in tsx
    assert "fn-multiclass-grid" in tsx
    assert re.search(r"\b(Star|Sparkles)\b", tsx) is None
