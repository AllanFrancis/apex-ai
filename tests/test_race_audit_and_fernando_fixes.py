from __future__ import annotations

import inspect
import subprocess
import sys
import textwrap

from src.ui import overlay_host


def test_point1_overlay_host_deserialize_no_path_and_gc_guard_wired() -> None:
    r1 = overlay_host._deserialize_rival(
        {"pos": 1, "num": "44", "name": "Erick", "logo": r"assets\car_logos\ferrari_296_gt3.png"}
    )
    assert r1.car_screen_name == "ferrari_296_gt3"
    r2 = overlay_host._deserialize_rival(
        {"pos": 2, "num": "7", "name": "Rival", "logo": "/assets/car_logos/mazda_mx5.svg"}
    )
    assert r2.car_screen_name == "mazda_mx5"
    r3 = overlay_host._deserialize_rival({"pos": 3, "num": "8", "name": "Other", "class_name": "GT3"})
    assert r3.car_screen_name == "GT3"

    src = inspect.getsource(overlay_host.run_overlay_host)
    assert "QtMainThreadGCGuard" in src
    assert "gc_guard.install(qt_app)" in src
    assert "gc_guard.uninstall()" in src
    ws_part = src.split("def _ws_thread()", 1)[1].split("worker = threading.Thread", 1)[0]
    assert "apply_bridge_messages_to_state" not in ws_part
    assert "Path(" not in inspect.getsource(overlay_host._deserialize_rival)


def test_point1_overlay_host_subprocess_ws_stress_no_access_violation() -> None:
    script = textwrap.dedent(
        r"""
        import asyncio
        import json
        import os
        import socket
        import threading
        import time

        import aiohttp
        from aiohttp import web

        from src.ui.overlay_host import run_overlay_host

        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]

        stop_srv = threading.Event()

        rivals = [
            {
                "pos": i,
                "num": str(i),
                "name": f"Driver {i}",
                "logo": r"assets\car_logos\mazda_mx5.png",
                "dist_pct": (i * 0.03) % 1.0,
                "gap_player": (i - 10) * 0.8,
                "gap_leader": i * 0.9,
                "ir_k": "2.1k",
                "cc": "BR",
                "lic_letter": "B",
                "lic_str": "B 3.4",
                "is_player": i == 10,
            }
            for i in range(1, 26)
        ]

        def srv_thread():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

            async def ws_handler(request):
                ws = web.WebSocketResponse()
                await ws.prepare(request)
                t0 = time.monotonic()
                tick = 0
                while time.monotonic() - t0 < 1.5 and not stop_srv.is_set():
                    if tick % 6 == 0:
                        st = {
                            "type": "state",
                            "session": {
                                "connected": True,
                                "is_on_track": True,
                                "source": "mock",
                                "session_type": "Race",
                                "track_name": "Virginia",
                                "car_name": "Mazda MX-5 Cup",
                                "position": 10,
                                "total_cars": 25,
                                "lap": 3,
                            },
                            "overlays": {
                                "locked": True,
                                "standings": {"enabled": True, "x": 10, "y": 10},
                                "apex_ai": {"enabled": True, "x": 400, "y": 10, "show_context_cards": True},
                            },
                            "standings": rivals,
                            "relative": rivals[:10],
                            "feed": [{"kind": "radio", "tag": "RADIO", "text": f"Tick {tick}", "time": "22:00:00"}],
                        }
                        await ws.send_str(json.dumps(st))
                    fast = {
                        "type": "fast",
                        "connected": True,
                        "is_on_track": True,
                        "speed_kph": 150.0 + (tick % 40),
                        "gear": 3,
                        "rpm": 6200.0,
                        "voice_rms": 0.25 if tick % 2 else 0.05,
                        "output_rms": 0.35 if tick % 3 else 0.0,
                        "is_speaking": tick % 4 < 2,
                        "voice_status": "listening",
                    }
                    await ws.send_str(json.dumps(fast))
                    tick += 1
                    await asyncio.sleep(0.03)
                await ws.close()
                return ws

            async def patch_handler(_request):
                return web.json_response({"ok": True})

            async def run():
                app = web.Application()
                app.router.add_get("/ws", ws_handler)
                app.router.add_patch("/api/settings", patch_handler)
                runner = web.AppRunner(app)
                await runner.setup()
                site = web.TCPSite(runner, "127.0.0.1", port)
                await site.start()
                while not stop_srv.is_set():
                    await asyncio.sleep(0.05)
                await runner.cleanup()

            loop.run_until_complete(run())
            loop.close()

        t = threading.Thread(target=srv_thread, daemon=True)
        t.start()
        time.sleep(0.25)

        def stopper():
            time.sleep(1.9)
            stop_srv.set()

        threading.Thread(target=stopper, daemon=True).start()
        env_os = os.environ.get("QT_QPA_PLATFORM")
        try:
            run_overlay_host(f"http://127.0.0.1:{port}", parent_pid=os.getpid())
        finally:
            stop_srv.set()
            t.join(timeout=2.0)
        """
    )
    proc = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        timeout=25,
    )
    assert proc.returncode == 0, f"stdout={proc.stdout}\nstderr={proc.stderr}"


def test_point2_clear_fuel_never_hides_grid_overlay_and_gris_typo() -> None:
    from src.actions.command_router import CommandRouter

    acts1 = CommandRouter.parse_local_actions("desativar, abastecimento no grid, no box.")
    assert [a.name for a in acts1] == ["clear_fuel"]

    acts2 = CommandRouter.parse_local_actions("desativar abastecimento no box.")
    assert [a.name for a in acts2] == ["clear_fuel"]

    acts3 = CommandRouter.parse_local_actions("ativar overlay de gris,")
    assert len(acts3) == 1
    assert acts3[0].name == "set_overlay"
    assert acts3[0].params == {"target": "standings", "enabled": True}

    acts4 = CommandRouter.parse_local_actions("Ativar overlay de grid.")
    assert len(acts4) == 1
    assert acts4[0].name == "set_overlay"
    assert acts4[0].params == {"target": "standings", "enabled": True}

    acts5 = CommandRouter.parse_local_actions("coloca 30 litros e ativa o overlay de grid")
    names5 = [a.name for a in acts5]
    assert "set_fuel" in names5
    assert "set_overlay" in names5


def test_point3_aborted_speech_esquece_never_clears_pit() -> None:
    from src.actions.command_router import CommandRouter
    from src.actions.pit_controller import PitController
    from src.telemetry.mock_client import MockTelemetryClient

    client = MockTelemetryClient()
    client.connect()
    state = client.read_state()
    pit = PitController(telemetry_client=client, audio_player=None, announce_confirmations=False)
    router = CommandRouter()

    for phrase in (
        "ativa apenas, troca, esquece, esquece.",
        "coloca 50 litros não esquece",
        "deixa pra lá",
    ):
        res = router.try_handle_local(phrase, state, pit)
        assert res.handled is True
        assert res.reply == "Beleza, ignorado."
        assert res.executed_descriptions == []
        assert CommandRouter.parse_local_actions(phrase) == []
    assert pit.history == []


def test_point4_stt_prompt_ptt_prebuffer_and_typo_fixes() -> None:
    import inspect
    from src.actions.command_router import CommandRouter, _fix_stt_typos, _normalize, _strip_inner_punct
    from src.audio.local_stt import RACING_STT_PROMPT
    from src.audio.voice_listener import WakeWordVoiceListener

    assert "mutar" not in RACING_STT_PROMPT.lower()
    for term in ("desgaste", "gap", "reparo rápido", "reverter", "Faber", "Cadu", "iRacing"):
        assert term in RACING_STT_PROMPT

    assert "list(pre_buffer)[-7:]" in inspect.getsource(WakeWordVoiceListener._capture_loop)

    cases = {
        "com mutar desgaste dos pneus": "como ta desgaste dos pneus",
        "ativar overlay de gris": "ativar overlay de grid",
        "eu quero a voz fabir": "eu quero a voz faber",
        "Procar para voz cadupe.": "trocar para voz cadu",
        "Paul Gap do carro de trás": "qual o gap do carro de tras",
        "call dano no carro": "qual dano no carro",
        "caudando no carro": "qual dano no carro",
        "inisativa, tudo do box, e deixa apenas reparar o rapida": "desativa tudo do box e deixa apenas reparo rapido",
        "Petiva no box apenas, reparo rápido": "ativa no box apenas reparo rapido",
    }
    for raw, expected in cases.items():
        got = _strip_inner_punct(_fix_stt_typos(_normalize(raw)))
        assert got == expected, f"{raw!r} -> {got!r} != {expected!r}"

    acts_f = CommandRouter.parse_local_actions("eu quero a voz fabir")
    assert len(acts_f) == 1 and acts_f[0].name == "set_voice" and acts_f[0].params["voice"] == "faber"
    acts_c = CommandRouter.parse_local_actions("Procar para voz cadupe.")
    assert len(acts_c) == 1 and acts_c[0].name == "set_voice" and acts_c[0].params["voice"] == "cadu"


def test_point5_local_routing_coverage_and_gemini_failover_timeout() -> None:
    from unittest.mock import MagicMock, patch
    from src.actions.command_router import CommandRouter
    from src.ai.strategist import RaceStrategist
    from src.telemetry.state import FuelState, PitState, RaceState, RivalInfo, TimingState

    state = RaceState(
        connected=True,
        is_on_track=True,
        session_type="Race",
        player_position=4,
        total_cars=12,
        session_laps_remain=None,
        session_time_remain_sec=0.0,
        fuel=FuelState(level_l=24.0, avg_per_lap_l=2.5, laps_remaining=9.6, max_capacity_l=45.0),
        timing=TimingState(current_lap=11, best_lap_time_sec=99.0, recent_lap_times_sec=[99.5, 99.8, 100.0]),
        pit=PitState(stint_laps=5, fast_repairs_remaining=1),
        rival_ahead=RivalInfo(car_idx=2, driver_name="A", car_number="2", position=3, lap_dist_pct=0.52, on_pit_road=False, gap_to_player_sec=1.8),
        rival_behind=RivalInfo(car_idx=5, driver_name="John", car_number="5", position=5, lap_dist_pct=0.40, on_pit_road=False, gap_to_player_sec=-9.2),
    )

    assert [a.name for a in CommandRouter.parse_local_actions("desativa, tudo do box")] == ["clear_all"]
    acts_combo = CommandRouter.parse_local_actions("inisativa, tudo do box, e deixa apenas reparo rapido")
    assert [a.name for a in acts_combo] == ["clear_all", "fast_repair"]

    for q, must_contain in (
        ("quantas pessoas estao na corrida", "12 carros"),
        ("quantas voltas restam", "volta final"),
        ("qual a configuracao do box", "nada marcado no box"),
        ("como está o desgaste dos pneus", "Desgaste estimado"),
        ("como ta os pneus", "Desgaste estimado"),
        ("Paul Gap do carro de trás", "9,2 segundos"),
        ("call dano no carro", "Sem reparos"),
    ):
        res = CommandRouter.try_handle_factual_query(q, state)
        assert res.handled is True, f"Nao caiu no local: {q!r}"
        assert must_contain.lower() in res.reply.lower(), f"{q!r} -> {res.reply!r}"

    # Gemini API rejeita deadlines < 10s (400 INVALID_ARGUMENT); fast_failover deve usar 10500ms.
    captured = {}

    class _FakeGenai:
        class Client:
            def __init__(self, api_key, http_options=None):
                captured["api_key"] = api_key
                captured["timeout"] = getattr(http_options, "timeout", None)

    class _FakeTypes:
        class HttpOptions:
            def __init__(self, timeout=None):
                self.timeout = timeout

    strat = RaceStrategist(
        api_key="test-key-1234567890",
        provider_priority=["gemini", "groq"],
        providers_config={"gemini": {"enabled": True}, "groq": {"enabled": True}},
        provider_keys={"gemini": "test-key-1234567890", "groq": "gsk_test_1234567890"},
    )
    with patch("src.ai.strategist._load_gemini_sdk", return_value=(_FakeGenai, _FakeTypes)):
        strat._get_client(fast_failover=True)
    assert captured["timeout"] == 10500
    assert captured["timeout"] >= 10000


def test_point6_stint_outlier_filter_and_apex_ai_in_context() -> None:
    from src.ai.strategist import RaceStrategist
    from src.rules.engine import RulesEngine
    from src.telemetry.state import PitState, RaceState, TimingState, TrackWeatherState

    state = RaceState(
        connected=True,
        is_on_track=True,
        timing=TimingState(best_lap_time_sec=134.0, recent_lap_times_sec=[134.0, 134.5, 158.0, 134.8]),
        pit=PitState(stint_laps=4),
        weather=TrackWeatherState(track_temp_c=26.0),
    )
    est = RulesEngine.estimate_stint_status(state)
    assert est.pace_drop_sec is not None
    assert est.pace_drop_sec < 0.8
    assert est.pace_drop_sec == round(((134.0 + 134.5 + 134.8) / 3.0) - 134.0, 3)
    assert est.wear_level == "baixo"

    strat = RaceStrategist(
        api_key="",
        overlay_state_getter=lambda: {"locked": True, "standings": {"enabled": True}, "apex_ai": {"enabled": True}},
    )
    ctx = strat.build_context(state, "quais overlays ativos")
    assert "apex_ai" in ctx["overlays_status"]
    assert ctx["overlays_status"]["apex_ai"] is True


def test_fn1_fn2_fuel_calculation_leader_rule_dirty_laps_and_sprint_query() -> None:
    import pytest
    from src.actions.command_router import CommandRouter
    from src.telemetry.iracing_client import IRacingClient
    from src.telemetry.state import FuelState, RaceState, TimingState, compute_fuel_strategy

    # 1) Lap-limited race discounts current lap progress (0.6 completed)
    st_laps = RaceState(
        connected=True,
        is_on_track=True,
        session_type="Race",
        session_laps_remain=10,
        timing=TimingState(current_lap=3, lap_dist_pct=0.6, best_lap_time_sec=90.0),
        fuel=FuelState(level_l=10.0, avg_per_lap_l=2.0, max_capacity_l=50.0),
    )
    f_laps = compute_fuel_strategy(st_laps, extra_laps_margin=0.8)
    assert f_laps["race_laps_remaining_est"] == pytest.approx(9.4)
    assert f_laps["fuel_to_add_l"] == pytest.approx((9.4 + 0.8) * 2.0 - 10.0)

    # 2) Timed race leader crossing rule:
    # time_rem=901, ref_lap=90, player=0, leader=0 -> 11 laps
    st_t1 = RaceState(
        connected=True,
        is_on_track=True,
        session_type="Race",
        session_laps_remain=None,
        session_time_remain_sec=901.0,
        leader_est_lap_time_sec=90.0,
        leader_lap_dist_pct=0.0,
        timing=TimingState(current_lap=1, lap_dist_pct=0.0),
        fuel=FuelState(level_l=5.0, avg_per_lap_l=2.0, max_capacity_l=60.0),
    )
    assert compute_fuel_strategy(st_t1)["race_laps_remaining_est"] == pytest.approx(11.0)

    # Leader at 0.85 with 40s left -> crosses with 26.5s remaining -> +1 extra lap (1.15)
    st_t2 = RaceState(
        connected=True,
        is_on_track=True,
        session_type="Race",
        session_time_remain_sec=40.0,
        leader_est_lap_time_sec=90.0,
        leader_lap_dist_pct=0.85,
        timing=TimingState(current_lap=10, lap_dist_pct=0.85),
        fuel=FuelState(level_l=5.0, avg_per_lap_l=2.0, max_capacity_l=60.0),
    )
    assert compute_fuel_strategy(st_t2)["race_laps_remaining_est"] == pytest.approx(1.15)

    # Leader at 0.50 with 40s left -> clock hits 0 before SF -> finishes current lap (0.50)
    st_t3 = RaceState(
        connected=True,
        is_on_track=True,
        session_type="Race",
        session_time_remain_sec=40.0,
        leader_est_lap_time_sec=90.0,
        leader_lap_dist_pct=0.50,
        timing=TimingState(current_lap=10, lap_dist_pct=0.50),
        fuel=FuelState(level_l=5.0, avg_per_lap_l=2.0, max_capacity_l=60.0),
    )
    assert compute_fuel_strategy(st_t3)["race_laps_remaining_est"] == pytest.approx(0.50)

    # 3) Dirty slow last_lap (115s) does NOT fool ref_lap when recent clean laps are ~90s
    st_dirty = RaceState(
        connected=True,
        is_on_track=True,
        session_type="Race",
        session_time_remain_sec=900.0,
        timing=TimingState(
            current_lap=5,
            lap_dist_pct=0.0,
            best_lap_time_sec=90.0,
            last_lap_time_sec=115.0,
            recent_lap_times_sec=[90.2, 90.4, 115.0],
        ),
        fuel=FuelState(level_l=5.0, avg_per_lap_l=2.0, max_capacity_l=60.0),
    )
    assert compute_fuel_strategy(st_dirty)["race_laps_remaining_est"] == pytest.approx(10.0)

    # 4) IRacingClient: ignores Parade/CoolDown/Caution, no FuelUsePerHour fallback, preserves Practice->Race avg, DriverCarMaxFuelPct
    class _FakeIR:
        is_initialized = True
        is_connected = True

        def __init__(self, data):
            self._data = data

        def freeze_var_buffer_latest(self):
            pass

        def get_session_info_update_by_key(self, _k):
            return 1

        def __getitem__(self, k):
            return self._data.get(k)

    client = IRacingClient(reconnect_interval_sec=0.0)
    data = {
        "SessionTick": 10,
        "SessionNum": 0,
        "SessionState": 4,
        "SessionFlags": 0,
        "IsOnTrack": True,
        "PlayerCarIdx": 0,
        "CarIdxPosition": [1],
        "DriverInfo": {"DriverCarIdx": 0, "DriverCarFuelMaxLtr": 100.0, "DriverCarMaxFuelPct": 0.6, "Drivers": [{"CarIdx": 0, "UserName": "Erick", "CarNumber": "44"}]},
        "SessionInfo": {"Sessions": [{"SessionType": "Practice"}, {"SessionType": "Race"}]},
        "WeekendInfo": {"TrackDisplayName": "Interlagos"},
        "FuelLevel": 30.0,
        "FuelUsePerHour": 999.0,  # kg/h instant value must NOT contaminate avg_per_lap_l
        "Lap": 1,
        "LapDistPct": 0.0,  # visto desde a linha: telemetria/consumo-volta-valida
        "LapLastLapTime": 90.0,
        "LapBestLapTime": 90.0,
    }
    client._ir = _FakeIR(data)
    st_init = client.read_state()
    assert st_init.fuel.max_capacity_l == pytest.approx(60.0)
    assert st_init.fuel.avg_per_lap_l is None  # no broken FuelUsePerHour fallback

    # Clean Practice lap burns 2.5L
    data.update({"SessionTick": 20, "Lap": 2, "FuelLevel": 27.5, "LapDistPct": 0.05})
    st_p2 = client.read_state()
    assert st_p2.fuel.avg_per_lap_l == pytest.approx(2.5)

    # Caution lap burns 0.8L -> must be ignored!
    data.update({"SessionTick": 30, "SessionFlags": 0x4000, "Lap": 3, "FuelLevel": 26.7})
    st_caut = client.read_state()
    assert st_caut.fuel.avg_per_lap_l == pytest.approx(2.5)

    # Parade lap burns 0.5L -> must be ignored!
    data.update({"SessionTick": 40, "SessionState": 3, "SessionFlags": 0, "Lap": 4, "FuelLevel": 26.2})
    assert client.read_state().fuel.avg_per_lap_l == pytest.approx(2.5)

    # Transition Practice -> Race preserves prior session average!
    data.update({"SessionTick": 50, "SessionNum": 1, "SessionState": 4, "Lap": 1, "FuelLevel": 25.0})
    st_race = client.read_state()
    assert st_race.fuel.avg_per_lap_l == pytest.approx(2.5)

    # 5) Sprint no-pit query answered accurately and exposed in to_ai_snapshot()
    st_sprint = RaceState(
        connected=True,
        is_on_track=True,
        session_type="Race",
        session_laps_remain=8,
        timing=TimingState(current_lap=2, lap_dist_pct=0.0, best_lap_time_sec=90.0),
        fuel=FuelState(level_l=24.0, avg_per_lap_l=2.0, laps_remaining=12.0, max_capacity_l=45.0),
    )
    snap = st_sprint.to_ai_snapshot()
    assert snap["fuel"]["can_finish_without_pit"] is True
    assert snap["fuel"]["fuel_margin_laps"] == pytest.approx(4.0)
    res_q = CommandRouter.try_handle_factual_query("o combustível dá até o fim da corrida?", st_sprint)
    assert res_q.handled is True
    assert "sim, dá até o fim" in res_q.reply.lower()


def test_fn3_cooldown_and_checkered_silence_rules_coaching_and_autofuel(tmp_path) -> None:
    from src.actions.auto_fuel import AutoFuelConfig, AutoFuelController
    from src.actions.pit_controller import PitController
    from src.rules.engine import RulesEngine
    from src.telemetry.lap_analyzer import LapCornerAnalyzer
    from src.telemetry.mock_client import MockTelemetryClient
    from src.telemetry.state import (
        FuelState,
        IncidentState,
        PitState,
        RaceState,
        TimingState,
        TrackSurface,
    )

    rules = RulesEngine(audio_player=None)
    # Initialize baseline
    base = RaceState(
        connected=True,
        is_on_track=True,
        session_type="Race",
        session_state=4,
        fuel=FuelState(level_l=20.0, avg_per_lap_l=2.0, laps_remaining=10.0),
        incidents=IncidentState(my_incident_count=0, track_surface=TrackSurface.ON_TRACK),
        speed_kph=140.0,
    )
    assert rules.evaluate(base) == []

    mock = MockTelemetryClient()
    pit = PitController(mock, audio_player=None, announce_confirmations=False)
    af = AutoFuelController(pit, AutoFuelConfig(enabled=True, trigger_mode="continuous"))
    analyzer = LapCornerAnalyzer(output_dir=tmp_path)

    for kw in (
        {"session_state": 6, "active_flags": [], "race_finished": False},
        {"session_state": 5, "active_flags": ["checkered"], "race_finished": False},
        {"session_state": 4, "active_flags": ["yellow"], "race_finished": True},
    ):
        post = RaceState(
            connected=True,
            is_on_track=True,
            session_type="Race",
            session_state=kw["session_state"],
            race_finished=kw["race_finished"],
            active_flags=kw["active_flags"] + ["yellow", "blue"],
            session_laps_remain=2,
            fuel=FuelState(level_l=1.0, avg_per_lap_l=2.0, laps_remaining=0.5),
            incidents=IncidentState(my_incident_count=5, incident_limit=17, track_surface=TrackSurface.ON_TRACK),
            timing=TimingState(current_lap=10, lap_dist_pct=0.25, best_lap_time_sec=90.0),
            pit=PitState(on_pit_road=False),
            speed_kph=90.0,
        )
        assert rules.evaluate(post) == []
        assert analyzer.record_frame(post) is None
        assert af.evaluate(post) is None


def test_fn4_piper_ptbr_phonetic_normalizer_fixes_posicao() -> None:
    from src.audio.tts_client import PiperTTSClient, normalize_ptbr_for_tts

    raw = "Sua posicao atual e P4, pressao ok, nao precisa parar no pit lane, iRating +20, cuidado com off-track e 22.5 litros."
    got = normalize_ptbr_for_tts(raw)
    assert "posição" in got
    assert "pressão" in got
    assert "não" in got
    assert "píti leine" in got
    assert "ai rêiting" in got
    assert "óf tréqui" in got
    assert "22,5" in got

    assert normalize_ptbr_for_tts("Posicao POSICAO") == "Posição POSIÇÃO"

    tts = PiperTTSClient()
    if tts.is_configured:
        voice = tts._ensure_voice()
        ph = voice.phonemize(normalize_ptbr_for_tts("posicao"))[0]
        assert "k" not in ph, f"Nao deveria pronunciar 'k' (pozicau): {ph}"
        assert "s" in ph


def test_fn5_prompt_allows_general_chat_and_readme_credits_fernando() -> None:
    from pathlib import Path
    from src.actions.command_router import CommandRouter
    from src.ai.strategist import ENGINEER_SYSTEM_PROMPT
    from src.telemetry.state import RaceState

    assert "EXCLUSIVAMENTE nos números do JSON de telemetria" in ENGINEER_SYSTEM_PROMPT
    assert "CONVERSA GERAL E CURIOSIDADES" in ENGINEER_SYSTEM_PROMPT
    assert '"actions": []' in ENGINEER_SYSTEM_PROMPT

    st = RaceState(connected=True, is_on_track=True, track_name="Interlagos")
    assert CommandRouter.parse_local_actions("me conta uma curiosidade sobre interlagos") == []
    assert CommandRouter.try_handle_factual_query("me conta uma curiosidade sobre interlagos", st).handled is False

    readme = Path("README.md").read_text(encoding="utf-8")
    assert "Fernando Neto" in readme
    assert "@derikdasb" in readme


def test_credits_tab_voice_nav_and_attributions() -> None:
    from pathlib import Path
    from src.actions.command_router import CommandAction, CommandRouter, UI_TAB_LABELS, VALID_UI_TABS

    assert "credits" in VALID_UI_TABS
    assert UI_TAB_LABELS["credits"] == "Créditos"
    assert CommandRouter.parse_local_actions("abre os créditos") == [
        CommandAction("navigate_ui", {"tab": "credits"})
    ]
    assert CommandRouter.parse_local_actions("mostra os agradecimentos") == [
        CommandAction("navigate_ui", {"tab": "credits"})
    ]

    credits_tsx = Path("frontend/src/views/CreditsView.tsx").read_text(encoding="utf-8")
    assert "Fernando Neto" in credits_tsx
    assert "@derikdasb" in credits_tsx
    assert "Thiago Trindade" in credits_tsx
    assert "All-in-One" in credits_tsx
    assert "solicitar a remoção" in credits_tsx
    assert "comprovação" in credits_tsx
    assert "YouTube" in credits_tsx
    assert "Star" not in credits_tsx
    assert "Sparkles" not in credits_tsx

    sidebar_tsx = Path("frontend/src/components/Sidebar.tsx").read_text(encoding="utf-8")
    assert sidebar_tsx.index("id: 'settings'") < sidebar_tsx.index("id: 'credits'")
    assert "Star" not in sidebar_tsx
    assert "Sparkles" not in sidebar_tsx

    readme = Path("README.md").read_text(encoding="utf-8")
    assert "Fernando Neto" in readme
    assert "All-in-One" in readme
    assert "Thiago Trindade" in readme
