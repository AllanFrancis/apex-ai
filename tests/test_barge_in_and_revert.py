from __future__ import annotations

from pathlib import Path
import threading
import time
from unittest.mock import patch

import numpy as np
import pytest

from src.actions.command_router import CommandRouter
from src.audio.alerts import AlertPriority
from src.audio.player import AudioPlayer
from src.audio.voice_listener import WakeWordVoiceListener
from src.main import RaceEngineerApp
from src.telemetry.mock_client import MockTelemetryClient

@pytest.fixture(autouse=True)
def _serious_openers(monkeypatch: pytest.MonkeyPatch) -> None:
    """Abertura fixa ("Confirmado"): estes testes conferem o que foi feito, nao o sorteio do estilo."""
    from src.audio import alerts as alerts_mod

    monkeypatch.setattr(alerts_mod, "PHRASE_BOOK", alerts_mod.PhraseBook(style="serio"))


def _make_app(tmp_path: Path) -> RaceEngineerApp:
    settings = {
        "telemetry": {"mode": "mock", "capture_hz": 60, "rules_hz": 2},
        "audio": {
            "volume": 100,
            "tts_provider": "piper",
            "piper_voice": "pt_BR-faber-medium",
            "piper_speed": 1.18,
            "edge_voice": "pt-BR-AntonioNeural",
            "edge_rate": "+40%",
            "cache_dir": str(tmp_path / "audio_cache"),
        },
        "voice": {
            "enabled": False,
            "mode": "both",
            "stt_provider": "whisper",
            "wake_words": ["apex", "engenheiro"],
        },
        "overlays": {
            "locked": True,
            "standings": {"enabled": False},
            "relative": {"enabled": False},
            "spotter_rejoin": {"enabled": False},
            "inputs": {"enabled": False},
            "radar": {"enabled": False},
            "pit_lane": {"enabled": False},
            "delta_bar": {"enabled": False},
            "mini_fuel": {"enabled": False},
            "track_map": {"enabled": False},
            "apex_ai": {"enabled": False},
        },
        "obs": {"enabled": False},
        "companion": {"enabled": False},
        "ai": {"provider_priority": ["gemini"]},
    }
    cfg_path = tmp_path / "settings.yaml"
    env_path = tmp_path / ".env"
    app = RaceEngineerApp(
        settings=settings,
        config_path=cfg_path,
        mode="mock",
        dry_run_audio=True,
        enable_voice=False,
        env_path=env_path,
    )
    assert isinstance(app.telemetry, MockTelemetryClient)
    app.telemetry.connect()
    app._latest_state = app.telemetry.read_state()
    return app


def test_audio_player_interrupt_clears_pending_preserves_critical_and_allows_next_speech() -> None:
    played: list[str] = []

    def _on_play(key: str, _text: str) -> None:
        played.append(key)

    player = AudioPlayer(dry_run=True, global_cooldown_sec=0.0, on_play_callback=_on_play)
    player.start()
    try:
        # Enqueue a normal item, a queued normal item, and a critical item while paused via monkeypatch
        gate = threading.Event()
        orig_play_item = player._play_item

        def _controlled_play(item, cancel_ev=None):
            if item.key == "first_normal":
                played.append(item.key)
                gate.set()
                if cancel_ev is not None:
                    cancel_ev.wait(2.0)
                return
            orig_play_item(item, cancel_ev)

        player._play_item = _controlled_play  # type: ignore[method-assign]
        player.enqueue_pcm(b"\x00\x00", key="first_normal", priority=AlertPriority.NORMAL, cooldown_sec=0.0)
        assert gate.wait(timeout=1.5)
        player.enqueue_pcm(b"\x00\x00", key="stale_normal", priority=AlertPriority.NORMAL, cooldown_sec=0.0)
        player.enqueue_pcm(b"\x00\x00", key="low_coach", priority=AlertPriority.LOW, cooldown_sec=0.0)
        player.enqueue_pcm(b"\x00\x00", key="critical_alert", priority=AlertPriority.CRITICAL, cooldown_sec=0.0)

        t0 = time.monotonic()
        assert player.interrupt_speech(clear_pending=True) is True
        player.enqueue_pcm(b"\x00\x00", key="after_interrupt", priority=AlertPriority.NORMAL, cooldown_sec=0.0)
        assert player.wait_until_idle(timeout=2.0) is True
        elapsed = time.monotonic() - t0
        assert elapsed < 1.2

        assert "first_normal" in played
        assert "stale_normal" not in played
        assert "low_coach" not in played
        assert "critical_alert" in played
        assert "after_interrupt" in played
    finally:
        player.stop(timeout=2.0)


def test_audio_player_interrupt_aborts_overlapped_tts_mid_stream() -> None:
    player = AudioPlayer(dry_run=False, radio_filter=True)
    chunk_played: list[int] = []
    started_first = threading.Event()
    release_producer = threading.Event()

    def _fake_play_array(audio: np.ndarray, sample_rate: int, channels: int, cancel_ev=None) -> None:
        chunk_played.append(int(audio.size))
        started_first.set()
        if cancel_ev is not None:
            cancel_ev.wait(2.0)

    def _slow_chunks():
        # Block waiting for next sentence, simulating slow synthesis
        release_producer.wait(timeout=3.0)
        yield b"\x01\x00" * 400
        yield b"\x02\x00" * 400

    cancel_ev = threading.Event()
    with patch.object(player, "_play_audio_array", side_effect=_fake_play_array):
        t = threading.Thread(
            target=player._play_stream_overlapped,
            args=(b"\x03\x00" * 400, _slow_chunks(), 24000, cancel_ev),
            daemon=True,
        )
        t.start()
        assert started_first.wait(timeout=1.0)
        t0 = time.monotonic()
        cancel_ev.set()
        t.join(timeout=1.0)
        assert not t.is_alive()
        assert (time.monotonic() - t0) < 0.8
        # Only first chunk played; no subsequent chunks and no closing squelch click
        assert len(chunk_played) == 1
    release_producer.set()


def test_voice_listener_barge_in_ptt_and_wake_word_echo_guard() -> None:
    barge_calls = 0
    commands: list[str] = []
    statuses: list[tuple[str, str]] = []
    spoken = {"text": "Você tem doze litros no tanque, suficiente para quatro voltas."}

    def _on_barge() -> None:
        nonlocal barge_calls
        barge_calls += 1

    listener = WakeWordVoiceListener(
        wake_words=["apex", "engenheiro"],
        mode="both",
        on_command=commands.append,
        on_status=lambda s, d: statuses.append((s, d)),
        should_listen=lambda: True,
        should_pause_wake=lambda: True,
        on_barge_in=_on_barge,
        get_spoken_text=lambda: spoken["text"],
    )

    # 1) PTT immediately triggers barge-in
    with patch.object(type(listener), "is_running", property(lambda _self: True)):
        listener.begin_ptt()
    assert barge_calls == 1
    listener.end_ptt()

    # 2) Non-wake speech during playback is ignored as echo even when armed
    listener._armed_until = time.monotonic() + 10.0
    assert listener._handle_transcript(
        "doze litros no tanque",
        is_ptt=False,
        during_speech=True,
        speech_end_ts=time.monotonic(),
    ) is False
    assert barge_calls == 1
    assert commands == []

    # 3) Multi-word self-echo containing the wake word is also rejected
    spoken["text"] = "Olá piloto, eu sou o Apex AI, seu engenheiro."
    assert listener._handle_transcript(
        "sou o apex ai seu engenheiro",
        is_ptt=False,
        during_speech=True,
        speech_end_ts=time.monotonic(),
    ) is False
    assert barge_calls == 1
    assert commands == []

    # 4) Bare "Apex" during speech triggers barge-in and arms listener without dispatching
    listener._armed_until = 0.0
    assert listener._handle_transcript(
        "Apex",
        is_ptt=False,
        during_speech=True,
        speech_end_ts=time.monotonic(),
    ) is True
    assert barge_calls == 2
    assert commands == []
    assert listener._armed_until > time.monotonic()
    assert statuses[-1][0] == "armed"

    # 5) "Apex, qual o combustível" during speech triggers barge-in and dispatches immediately
    assert listener._handle_transcript(
        "Apex, qual o combustível?",
        is_ptt=False,
        during_speech=True,
        speech_end_ts=time.monotonic(),
    ) is True
    assert barge_calls == 3
    assert commands == ["qual o combustivel"]


@pytest.mark.parametrize(
    "phrase",
    [
        "reverter",
        "apex reverter",
        "reverte",
        "desfaz",
        "desfazer o último comando",
        "volta como estava",
        "cancela o que você fez",
        "ctrl z",
        "não era isso, volta",
    ],
)
def test_command_router_parses_revert_phrases(phrase: str) -> None:
    acts = CommandRouter.parse_local_actions(phrase)
    assert len(acts) == 1
    assert acts[0].name == "revert_last_action"


@pytest.mark.parametrize(
    "phrase",
    [
        "qual minha última volta",
        "volta pro grid no programa",
        "volta o som",
        "cancela o box",
        "como funciona reverter",
    ],
)
def test_command_router_does_not_false_positive_revert(phrase: str) -> None:
    acts = CommandRouter.parse_local_actions(phrase)
    assert all(a.name != "revert_last_action" for a in acts)


def test_app_revert_overlay_pit_nav_volume_speed_and_multistep(tmp_path: Path) -> None:
    app = _make_app(tmp_path)
    init_flags = app.latest_state.pit.pit_sv_flags
    init_fuel = app.latest_state.pit.pit_sv_fuel_l
    init_comp = app.latest_state.pit.pit_sv_tire_compound

    # Overlay toggle + revert leaves pit intact
    assert app.handle_command("ativa o overlay de grid") is True
    assert app.get_public_settings()["overlays"]["standings"]["enabled"] is True
    assert app.handle_command("apex reverter") is True
    assert app.get_public_settings()["overlays"]["standings"]["enabled"] is False
    assert app.telemetry.read_state().pit.pit_sv_flags == init_flags

    # Multi-action pit change + revert restores exact original pit flags/fuel/compound
    app._latest_state = app.telemetry.read_state()
    assert app.handle_command("coloca 45 litros, troca os 4 pneus e ativa reparo rápido") is True
    after_pit = app.telemetry.read_state().pit
    assert after_pit.pit_sv_flags & 0x10
    assert after_pit.pit_sv_fuel_l == pytest.approx(45.0)
    assert after_pit.pit_sv_flags & 0x40
    assert app.handle_command("apex reverter") is True
    restored_pit = app.telemetry.read_state().pit
    assert restored_pit.pit_sv_flags == init_flags
    assert restored_pit.pit_sv_fuel_l == pytest.approx(init_fuel)
    assert restored_pit.pit_sv_tire_compound == init_comp

    # UI nav revert
    assert app.get_ui_navigation_state()["tab"] == "pitwall"
    assert app.handle_command("abre o mapa no programa") is True
    assert app.get_ui_navigation_state()["tab"] == "grid"
    assert app.handle_command("desfaz") is True
    assert app.get_ui_navigation_state()["tab"] == "pitwall"

    # Speech speed revert
    assert app.get_public_settings()["audio"]["piper_speed"] == pytest.approx(1.18)
    assert app.handle_command("fala mais rápido") is True
    assert app.get_public_settings()["audio"]["piper_speed"] > 1.18
    assert app.handle_command("reverter") is True
    assert app.get_public_settings()["audio"]["piper_speed"] == pytest.approx(1.18)

    # Multi-step stack: A (overlay) then B (volume)
    assert app.handle_command("ativa o overlay de grid") is True
    assert app.handle_command("volume 40") is True
    assert app.get_public_settings()["overlays"]["standings"]["enabled"] is True
    assert app.audio.volume_pct == 40

    # First revert undoes ONLY volume
    assert app.handle_command("reverter") is True
    assert app.audio.volume_pct == 100
    assert app.get_public_settings()["overlays"]["standings"]["enabled"] is True

    # Second revert undoes overlay
    assert app.handle_command("reverter") is True
    assert app.get_public_settings()["overlays"]["standings"]["enabled"] is False

    # Third revert reports empty stack cleanly
    ok, msg = app._apply_revert_last_action()
    assert ok is False
    assert "Não tenho nada para desfazer" in msg


def test_app_revert_ai_multi_domain_batch_and_failed_action_not_stacked(tmp_path: Path) -> None:
    app = _make_app(tmp_path)
    init_flags = app.latest_state.pit.pit_sv_flags
    init_fuel = app.latest_state.pit.pit_sv_fuel_l
    init_ov = app.get_public_settings()["overlays"]["standings"]["enabled"]

    # Failed voice switch must NOT push onto undo stack (no network calls)
    exec_errs: list[str] = []
    app.strategist._router.execute_actions(
        app.strategist._router.validate_raw_actions([{"name": "set_voice", "params": {"voice": "inexistente"}}]),
        app.latest_state,
        app.pit,
        voice_switch_handler=app._apply_voice_switch_action,
        out_errors=exec_errs,
        action_batch_recorder=app._begin_reversible_action_batch,
    )
    assert exec_errs
    assert len(app._undo_stack) == 0

    # Mock AI returning two actions in one batch: set_overlay + set_fuel
    ai_reply = (
        "Beleza, liguei o grid e marquei 30 litros.",
        [
            {"name": "set_overlay", "params": {"target": "standings", "enabled": True}},
            {"name": "set_fuel", "params": {"liters": 30}},
        ],
    )
    with patch.object(app.strategist, "_get_ready_candidates", return_value=["gemini"]), patch.object(
        app.strategist, "_call_gemini_structured", return_value=ai_reply
    ):
        resp = app.strategist.ask("chefe, me ajuda com a estrategia de parada aqui", app.latest_state, speak=False)
    assert resp.source == "gemini"
    assert app.get_public_settings()["overlays"]["standings"]["enabled"] is True
    assert app.telemetry.read_state().pit.pit_sv_fuel_l == pytest.approx(30.0)

    # Single revert rolls back BOTH domains atomically
    assert app.handle_command("apex reverter") is True
    assert app.get_public_settings()["overlays"]["standings"]["enabled"] is init_ov
    assert app.telemetry.read_state().pit.pit_sv_flags == init_flags
    assert app.telemetry.read_state().pit.pit_sv_fuel_l == pytest.approx(init_fuel)


def test_handle_command_interrupts_active_speech(tmp_path: Path) -> None:
    app = _make_app(tmp_path)
    app.audio._is_speaking = True
    with patch.object(app.audio, "interrupt_speech", return_value=True) as mock_int:
        assert app.handle_command("quanto combustivel eu tenho") is True
    mock_int.assert_called_once_with(clear_pending=True)
