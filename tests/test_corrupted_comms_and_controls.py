from __future__ import annotations

import io
from pathlib import Path
from unittest.mock import patch

import numpy as np

from src.actions.command_router import CommandRouter
from src.actions.pit_controller import PitController
from src.audio import model_paths
from src.audio.local_stt import LocalWhisperSTT
from src.audio.player import AudioPlayer
from src.audio.tts_client import EdgeTTSClient, PiperTTSClient, create_tts_client
from src.audio.voice_listener import WakeWordVoiceListener
from src.telemetry.car_brands import detect_car_category, resolve_car_logo_filename
from src.telemetry.mock_client import MockTelemetryClient
from src.telemetry.state import RaceState


def _make_state() -> RaceState:
    return RaceState(
        connected=True,
        is_on_track=True,
        track_name="Interlagos",
        car_name="Ferrari 296 GT3",
        player_position=4,
    )


def test_free_chat_vs_macros_and_safety() -> None:
    router = CommandRouter()
    state = _make_state()
    client = MockTelemetryClient()
    pit = PitController(client, announce_confirmations=False)

    # Livre: nunca deve virar macro_2 (saindo do box)
    res = router.try_handle_local("manda boa noite no chat", state, pit)
    assert res.handled is True
    assert any(h.command_type == "chat_text" and h.action == "Boa noite" for h in pit.history)
    assert not any(h.command_type == "chat_macro" for h in pit.history)

    # Erro fonetico de "chat" ("xat")
    acts = CommandRouter.parse_local_actions("manda boa corrida no xat")
    assert len(acts) == 1 and acts[0].name == "send_chat_text" and acts[0].params["text"] == "Boa corrida"

    # Ordem invertida ("escreve no chat ...")
    acts_inv = CommandRouter.parse_local_actions("escreve no chat valeu galera")
    assert len(acts_inv) == 1 and acts_inv[0].name == "send_chat_text" and acts_inv[0].params["text"] == "Valeu galera"

    # Macro exata continua funcionando
    acts_exit = CommandRouter.parse_local_actions("avisa saindo do box no chat")
    assert len(acts_exit) == 1 and acts_exit[0].name == "send_chat_macro" and acts_exit[0].params["macro_index"] == 2

    acts_obg = CommandRouter.parse_local_actions("manda obrigado no chat")
    assert len(acts_obg) == 1 and acts_obg[0].name == "send_chat_macro" and acts_obg[0].params["macro_index"] == 6

    acts_thanks = CommandRouter.parse_local_actions("manda thanks no chat")
    assert len(acts_thanks) == 1 and acts_thanks[0].name == "send_chat_macro" and acts_thanks[0].params["macro_index"] == 6

    for sorry_phrase in (
        "manda sorry no chat",
        "envia a mensagem sorry no chat",
        "manda desculpa no chat",
        "pede desculpa no chat",
    ):
        acts_sorry = CommandRouter.parse_local_actions(sorry_phrase)
        assert len(acts_sorry) == 1 and acts_sorry[0].name == "send_chat_macro", sorry_phrase
        assert acts_sorry[0].params["macro_index"] == 5, sorry_phrase

    acts_left = CommandRouter.parse_local_actions("avisa passa esquerda no chat")
    assert len(acts_left) == 1 and acts_left[0].name == "send_chat_macro" and acts_left[0].params["macro_index"] == 3

    acts_right = CommandRouter.parse_local_actions("avisa passa direita no chat")
    assert len(acts_right) == 1 and acts_right[0].name == "send_chat_macro" and acts_right[0].params["macro_index"] == 4

    # Chat livre bloqueado no iRacing real fora de foco deve reportar bloqueio honestamente
    from src.actions.pit_controller import PitCommandRecord

    class _FakeBlockedPit:
        menu_editor = None  # so o LMU tem

        _announce_confirmations = False

        @staticmethod
        def _get_live_sdk():
            return object()

        @staticmethod
        def refusal(*, chat: bool = False) -> None:
            return None

        @staticmethod
        def send_chat_text(message: str):
            return PitCommandRecord(
                timestamp_sec=0.0,
                command_type="chat_text",
                action=message,
                value=0,
                sent_to_sim=False,
            )

    res_blocked = router.try_handle_local("manda boa noite no chat", state, _FakeBlockedPit())  # type: ignore[arg-type]
    assert res_blocked.handled is True
    assert "não enviei" in res_blocked.reply.lower()
    assert "iracing" in res_blocked.reply.lower()
    assert "enviada" not in res_blocked.reply.lower()

    # Frases sem intencao explicita de chat / box nunca disparam macro
    assert CommandRouter.parse_local_actions("saindo") == []
    assert CommandRouter.parse_local_actions("boa noite") == []

    # Truncado sem mensagem: pede repeticao e executa zero acoes
    before = len(pit.history)
    res_trunc = router.try_handle_local("manda no chat", state, pit)
    assert res_trunc.handled is True
    assert res_trunc.executed_descriptions == []
    assert "repete o pedido" in res_trunc.reply.lower()
    assert len(pit.history) == before


def test_corrupted_comms_and_noise_never_trigger_actions() -> None:
    router = CommandRouter()
    state = _make_state()
    pit = PitController(MockTelemetryClient(), announce_confirmations=False)

    for noisy in ("...", "uhm", "krrr", "coloca", "abastece", "volume para"):
        assert CommandRouter.is_corrupted_or_noise(noisy) is True, noisy
        res = router.try_handle_local(noisy, state, pit)
        assert res.handled is True
        assert res.executed_descriptions == []
        assert "repete o pedido" in res.reply.lower()

    for benign in ("volta limpa", "ar limpo", "pista limpa"):
        assert CommandRouter.parse_local_actions(benign) == [], benign
    assert pit.history == []


def test_ui_navigation_commands_and_overlay_disambiguation() -> None:
    router = CommandRouter()
    state = _make_state()
    nav_calls: list[tuple[str, str | None]] = []

    def _nav(tab: str, sub: str | None) -> None:
        nav_calls.append((tab, sub))

    res = router.try_handle_local("apex eu queria ver o mapa no programa", state, None, ui_nav_handler=_nav)
    assert res.handled is True
    assert nav_calls[-1] == ("grid", None)

    for phrase, expected in (
        ("abre a telemetria", ("telemetry", None)),
        ("abre o discord", ("discord", None)),
        ("volta pro pit wall", ("pitwall", None)),
        ("abre as configuracoes", ("settings", None)),
        ("coloca no relative no painel", ("grid", "relative")),
    ):
        acts = CommandRouter.parse_local_actions(phrase)
        assert len(acts) == 1 and acts[0].name == "navigate_ui", f"{phrase} -> {acts}"
        assert (acts[0].params["tab"], acts[0].params.get("sub_view")) == expected

    # Garante compatibilidade com controle de overlay do Monitor 1
    ov_acts = CommandRouter.parse_local_actions("mostra o mapa da pista")
    assert len(ov_acts) == 1 and ov_acts[0].name == "set_overlay" and ov_acts[0].params["target"] == "track_map"


def test_volume_voice_commands() -> None:
    router = CommandRouter()
    state = _make_state()
    vol = {"pct": 80}

    def _vol_handler(mode: str, value: int) -> int:
        if mode == "set":
            vol["pct"] = 80 if value < 0 else max(0, min(100, value))
        elif mode == "adjust":
            vol["pct"] = max(0, min(100, vol["pct"] + value))
        return vol["pct"]

    router.try_handle_local("aumenta o volume para 50%", state, None, volume_handler=_vol_handler)
    assert vol["pct"] == 50

    router.try_handle_local("volume 80", state, None, volume_handler=_vol_handler)
    assert vol["pct"] == 80

    router.try_handle_local("aumenta o volume", state, None, volume_handler=_vol_handler)
    assert vol["pct"] == 95

    router.try_handle_local("abaixa o volume", state, None, volume_handler=_vol_handler)
    assert vol["pct"] == 80

    router.try_handle_local("muta o engenheiro", state, None, volume_handler=_vol_handler)
    assert vol["pct"] == 0

    router.try_handle_local("desmuta o audio", state, None, volume_handler=_vol_handler)
    assert vol["pct"] == 80

    router.try_handle_local("volume no maximo", state, None, volume_handler=_vol_handler)
    assert vol["pct"] == 100


def test_audio_player_volume_mute_and_rms() -> None:
    player = AudioPlayer(volume=0.5, dry_run=True)
    assert player.volume_pct == 50
    assert player.toggle_mute() == 0
    assert player.volume_pct == 0
    assert player.toggle_mute() == 50
    assert player.volume_pct == 50

    samples = np.full(1024, 16384, dtype=np.int16)
    half = player._apply_volume(samples)
    assert int(half[0]) == 8192
    assert player._calc_rms(samples) > 0.5
    player.set_volume_pct(0)
    assert player._apply_volume(samples).size == 0


def test_car_category_and_brand_resolution() -> None:
    assert detect_car_category("Dallara F3") == "formula"
    assert detect_car_category("Mercedes-AMG W13 E Performance") == "formula"
    assert detect_car_category("Ferrari 499P", "GTP") == "prototype"
    assert detect_car_category("Acura ARX-06 GTP") == "prototype"
    assert detect_car_category("Subaru WRX STI", "Rallycross") == "rally"
    assert detect_car_category("VW Beetle GRC") == "rally"
    assert detect_car_category("NASCAR Cup Series Next Gen Chevrolet Camaro ZL1") == "stock"
    assert detect_car_category("Ferrari 296 GT3") == "gt"

    assert resolve_car_logo_filename("Lamborghini Temerario GT3") == "Lamborghini.png"
    assert resolve_car_logo_filename("Mercedes-AMG W13") == "Mercedes.png"
    assert resolve_car_logo_filename("Ferrari 499P") == "Ferrari.png"
    assert resolve_car_logo_filename("Dallara Super Formula Lights") == "Dallara.png"


def test_download_piper_voice_whitelist_and_atomic_write(tmp_path: Path) -> None:
    try:
        model_paths.download_piper_voice("voz_invalida_ataque")
        raise AssertionError("Deveria rejeitar voz fora da whitelist")
    except ValueError:
        pass

    class _FakeResp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.close()

    def _fake_urlopen(req, timeout=45.0):
        return _FakeResp(b"fake-model-data" if req.full_url.endswith(".onnx") else b"{}")

    with (
        patch.object(model_paths, "get_writable_piper_dir", return_value=tmp_path),
        patch.object(model_paths.urllib.request, "urlopen", side_effect=_fake_urlopen),
    ):
        onnx_p, cfg_p = model_paths.download_piper_voice("pt_BR-cadu-medium")
        assert onnx_p.is_file() and onnx_p.read_bytes() == b"fake-model-data"
        assert cfg_p.is_file() and cfg_p.read_bytes() == b"{}"


def test_default_voice_is_faber_piper_and_alerts_unify_voice(tmp_path: Path) -> None:
    tts_default = create_tts_client({})
    assert isinstance(tts_default, PiperTTSClient)
    assert tts_default.voice_name == "pt_BR-faber-medium"

    with patch("src.audio.tts_client.PiperTTSClient.is_configured", new_callable=lambda: property(lambda _self: False)):
        tts_fallback = create_tts_client({})
        assert isinstance(tts_fallback, EdgeTTSClient)
        assert tts_fallback.voice_name == "pt-BR-AntonioNeural"

    # Quando a voz ativa for Piper (Faber), alertas NAO podem usar cache legado de Antonio
    legacy_wav = tmp_path / "fuel_low.wav"
    legacy_wav.write_bytes(b"legacy-antonio-wav")
    piper_dir = tmp_path / "pt_BR-faber-medium"
    piper_dir.mkdir()
    piper_wav = piper_dir / "fuel_low.wav"
    piper_wav.write_bytes(b"piper-faber-wav")

    fake_piper = PiperTTSClient(voice_name="pt_BR-faber-medium")
    player = AudioPlayer(cache_dir=tmp_path, tts_client=fake_piper, dry_run=True)
    assert player.enqueue_alert("fuel_low", fallback_to_tts=False) is True
    queued = player._queue.get_nowait()
    assert queued is not None and queued.wav_path == piper_wav

    # Quando nao ha cache da voz ativa nova, cai no TTS da voz ativa em vez do wav legado
    piper_wav.unlink()
    player2 = AudioPlayer(cache_dir=tmp_path, tts_client=fake_piper, dry_run=True)
    with patch.object(PiperTTSClient, "is_configured", new_callable=lambda: property(lambda self: True)):
        assert player2.enqueue_alert("fuel_low", fallback_to_tts=True) is True
        queued2 = player2._queue.get_nowait()
        assert queued2 is not None and queued2.kind == "tts_stream"

    # Quando a voz selecionada for Antonio (Edge), o cache legado plano continua sendo usado
    player3 = AudioPlayer(cache_dir=tmp_path, tts_client=tts_fallback, dry_run=True)
    assert player3.enqueue_alert("fuel_low", fallback_to_tts=False) is True
    queued3 = player3._queue.get_nowait()
    assert queued3 is not None and queued3.wav_path == legacy_wav


def test_box_phrase_never_sends_chat_macro_and_stt_tuning() -> None:
    router = CommandRouter()
    state = _make_state()
    pit = PitController(MockTelemetryClient(), announce_confirmations=False)

    res = router.try_handle_local("quero entrar no box", state, pit)
    assert res.handled is True
    assert res.executed_descriptions == []
    assert not any(h.command_type == "chat_macro" for h in pit.history)
    assert "box nesta volta" in res.reply.lower()

    # silence_timeout_sec configuravel e com limites seguros
    listener = WakeWordVoiceListener(silence_timeout_sec=1.35)
    assert listener.silence_timeout_sec == 1.35
    listener.update_config(silence_timeout_sec=9.9)
    assert listener.silence_timeout_sec == 2.5
    listener.update_config(silence_timeout_sec=0.1)
    assert listener.silence_timeout_sec == 0.5

    # LocalWhisperSTT aplica normalizacao de ganho + padding silencioso (0.15s cada lado)
    captured: dict[str, np.ndarray] = {}

    class _FakeModel:
        def transcribe(self, audio, **kwargs):
            captured["audio"] = audio
            captured["beam_size"] = kwargs.get("beam_size")
            return [], None

    stt = LocalWhisperSTT()
    stt._model = _FakeModel()
    quiet_pcm = (np.full(16000, 300, dtype=np.int16)).tobytes()
    stt.transcribe_pcm16(quiet_pcm, sample_rate=16000, language="pt-BR")
    assert captured["beam_size"] == 3
    assert len(captured["audio"]) == 16000 + 2 * int(16000 * 0.15)
    assert float(np.sqrt(np.mean(captured["audio"][2400:-2400] ** 2))) > 0.02

