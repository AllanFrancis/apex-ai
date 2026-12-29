from __future__ import annotations

from pathlib import Path
import subprocess
import sys
from unittest.mock import MagicMock

import numpy as np

from src.audio.local_stt import LocalWhisperSTT, SileroVADDetector
from src.audio.tts_client import EdgeTTSClient, PiperTTSClient
from src.main import RaceEngineerApp
from src.telemetry.monitor import load_settings
from src.telemetry.state import RaceState
from src.ui.desktop_v2 import _OverlayHostSupervisor, has_any_enabled_overlay, needs_overlay_host
from src.ui.web_bridge import WebUIBridge


def test_heavy_runtime_packages_are_lazily_imported() -> None:
    code = (
        "import sys; "
        "import src.audio.tts_client, src.audio.local_stt, src.ai.strategist; "
        "heavy = ['av', 'edge_tts', 'google.genai', 'onnxruntime', 'faster_whisper']; "
        "loaded = [m for m in heavy if m in sys.modules]; "
        "print(','.join(loaded)); "
        "assert not loaded, f'Eagerly imported: {loaded}'"
    )
    res = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=15)
    assert res.returncode == 0, f"stdout={res.stdout} stderr={res.stderr}"


def test_piper_low_ram_onnx_session_synthesis_and_unload() -> None:
    piper = PiperTTSClient()
    assert piper.is_configured
    assert piper._voice is None
    assert piper._cache_max_entries == 24

    pcm = piper.synthesize_pcm("Ok.")
    assert len(pcm) > 0
    assert piper._voice is not None
    sess_opts = piper._voice.session.get_session_options()
    assert sess_opts.enable_cpu_mem_arena is False
    assert sess_opts.enable_mem_pattern is False
    assert len(piper._pcm_cache) == 1

    assert piper.unload() is True
    assert piper._voice is None
    assert piper._warmed_up is False
    assert len(piper._pcm_cache) == 0
    assert piper.unload() is False


def test_whisper_and_silero_vad_lazy_load_and_unload() -> None:
    vad = SileroVADDetector()
    assert vad._session is None
    if vad.is_available:
        _ = vad.speech_probability(np.zeros(1600, dtype=np.int16), sample_rate=16000)
        assert vad._session is not None
        assert vad.unload() is True
        assert vad._session is None

    stt = LocalWhisperSTT()
    assert stt.is_loaded is False
    stt._model = object()
    assert stt.is_loaded is True
    assert stt.unload() is True
    assert stt.is_loaded is False
    assert stt.unload() is False


def test_overlay_host_on_demand_supervisor() -> None:
    all_off = {"locked": True, "standings": {"enabled": False}, "apex_ai": {"enabled": False}}
    standings_on_locked = {"locked": True, "standings": {"enabled": True}}
    standings_on_unlocked = {"locked": False, "standings": {"enabled": True}}

    assert has_any_enabled_overlay(all_off) is False
    assert needs_overlay_host(all_off, connected=True) is False
    assert needs_overlay_host(standings_on_locked, connected=False) is False
    assert needs_overlay_host(standings_on_locked, connected=True) is True
    assert needs_overlay_host(standings_on_unlocked, connected=False) is True

    class _FakeProc:
        def __init__(self) -> None:
            self.alive = True

        def poll(self):
            return None if self.alive else 0

    spawned: list[_FakeProc] = []
    stopped: list[_FakeProc] = []

    def _spawn(_url: str) -> _FakeProc:
        p = _FakeProc()
        spawned.append(p)
        return p

    def _stop(p: _FakeProc) -> None:
        p.alive = False
        stopped.append(p)

    state_holder = {"connected": False, "overlays": dict(all_off)}
    fake_app = MagicMock()
    fake_app.get_public_settings.side_effect = lambda: {"overlays": state_holder["overlays"]}
    type(fake_app).latest_state = property(lambda _self: RaceState(connected=state_holder["connected"]))

    sup = _OverlayHostSupervisor(fake_app, "http://127.0.0.1:9999", spawn_fn=_spawn, stop_fn=_stop, idle_stop_sec=10.0)

    # All disabled: never spawns
    sup.sync_once(now=0.0)
    assert len(spawned) == 0

    # Unlocked with overlay enabled while disconnected: spawns immediately
    state_holder["overlays"] = dict(standings_on_unlocked)
    sup.sync_once(now=1.0)
    assert len(spawned) == 1
    assert len(stopped) == 0

    # Locked while disconnected: waits idle_stop_sec before stopping
    state_holder["overlays"] = dict(standings_on_locked)
    sup.sync_once(now=5.0)
    assert len(stopped) == 0
    sup.sync_once(now=14.9)
    assert len(stopped) == 0
    sup.sync_once(now=15.0)
    assert len(stopped) == 1

    # Connected with overlay enabled: spawns again
    state_holder["connected"] = True
    sup.sync_once(now=20.0)
    assert len(spawned) == 2

    # Disabling all overlays stops immediately (no idle wait)
    state_holder["overlays"] = dict(all_off)
    sup.sync_once(now=20.1)
    assert len(stopped) == 2


def test_obs_default_off_and_economy_mode_roundtrip(tmp_path: Path) -> None:
    cfg = load_settings(Path("config/settings.default.yaml"))
    assert cfg["obs"]["enabled"] is False
    assert cfg["performance"]["economy_mode"] is False

    cfg["obs"] = {"enabled": True, "port": 14791}
    cfg["companion"] = {"enabled": True, "port": 14792, "allow_controls": False, "pin": ""}
    cfg["voice"]["enabled"] = False
    cfg["voice"]["stt_provider"] = "whisper"
    cfg["audio"]["tts_provider"] = "piper"
    cfg["alerts"]["rules"]["corner_coaching"] = True
    cfg.setdefault("overlays", {})["standings"] = {"enabled": True, "x": 10, "y": 10, "w": 600, "h": 300}
    cfg["overlays"]["relative"] = {"enabled": False, "x": 20, "y": 20, "w": 500, "h": 260}

    app = RaceEngineerApp(
        settings=cfg,
        config_path=tmp_path / "settings.yaml",
        env_path=tmp_path / ".env",
        mode="mock",
        dry_run_audio=True,
        enable_voice=False,
    )
    app.obs_server.local_dir = tmp_path / "obs"
    try:
        # Turn Economy Mode ON
        pub_on = app.apply_settings_update({"performance": {"economy_mode": True}, "_silent": True})
        assert pub_on["performance"]["economy_mode"] is True
        assert app.economy_mode is True
        assert app.voice is not None and app.voice.stt_provider == "google"
        assert isinstance(app.tts, EdgeTTSClient)
        assert pub_on["obs"]["enabled"] is False
        assert app.obs_server.is_running is False
        assert pub_on["companion"]["enabled"] is False
        assert app.rules.is_rule_enabled("corner_coaching") is False
        assert app.lap_analyzer.enabled is False
        assert pub_on["overlays"]["standings"]["enabled"] is False
        assert pub_on["overlays"]["relative"]["enabled"] is False

        bridge = WebUIBridge(app, host="127.0.0.1", port=0)
        assert bridge.build_fast_payload()["economy_mode"] is True
        assert bridge.build_state_payload()["performance"]["economy_mode"] is True

        # Turn Economy Mode OFF -> restores previous preferences
        pub_off = app.apply_settings_update({"performance": {"economy_mode": False}, "_silent": True})
        assert pub_off["performance"]["economy_mode"] is False
        assert app.economy_mode is False
        assert app.voice.stt_provider == "whisper"
        assert isinstance(app.tts, PiperTTSClient)
        assert pub_off["obs"]["enabled"] is True
        assert app.obs_server.is_running is True
        assert pub_off["companion"]["enabled"] is True
        assert app.rules.is_rule_enabled("corner_coaching") is True
        assert app.lap_analyzer.enabled is True
        assert pub_off["overlays"]["standings"]["enabled"] is True
        assert pub_off["overlays"]["relative"]["enabled"] is False
    finally:
        app.stop()


def test_standby_unload_and_reconnect_warmup(tmp_path: Path) -> None:
    cfg = load_settings(Path("config/settings.default.yaml"))
    cfg["voice"]["enabled"] = False
    cfg["obs"] = {"enabled": False, "port": 14793}
    app = RaceEngineerApp(
        settings=cfg,
        config_path=tmp_path / "settings.yaml",
        env_path=tmp_path / ".env",
        mode="mock",
        dry_run_audio=True,
        enable_voice=False,
    )
    app.obs_server.local_dir = tmp_path / "obs"
    try:
        assert isinstance(app.tts, PiperTTSClient)
        app.tts.synthesize_pcm("Ok.")
        assert app.tts._voice is not None
        assert app.voice is not None
        app.voice._local_stt._model = object()

        assert app._unload_idle_voice_models() is True
        assert app.tts._voice is None
        assert app.voice._local_stt.is_loaded is False
    finally:
        app.stop()
