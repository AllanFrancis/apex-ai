"""Primeiro uso: assistente, teste de microfone e de voz e sensibilidade que sobe quando fica mais sensivel."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
import shutil
import subprocess
import threading
import time
import types
from typing import Any, Iterator

from aiohttp.test_utils import TestClient, TestServer
import numpy as np
import pytest
import yaml

from src.audio import voice_listener as vl_mod
from src.audio.alerts import PHRASE_BOOK, PHRASES, AlertPriority, phrase_versions
from src.audio.devices import PORTAUDIO_LOCK
from src.audio.mic_test import LISTEN_SEC, METER_WINDOW_SEC, MicTest, peak_rms, rms_of
from src.audio.voice_listener import WakeWordVoiceListener
from src.main import RaceEngineerApp, first_run_wizard_seen
from src.telemetry.monitor import load_settings
from src.telemetry.state import RaceState
from src.ui.web_bridge import _LAN_ADMIN_ROUTES, WebUIBridge

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend" / "src"
LOUD = 8000  # amplitude constante: nivel de uns 0,24, bem acima da sensibilidade de fabrica (0,015)
TEST_ROUTES = ("/api/mic/test/meter", "/api/mic/test/listen", "/api/voice/test")


def _wait_for(cond, timeout: float = 3.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.005)
    return False


class _Clock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


class _Stream:
    """Microfone de mentira: blocos com som constante; anota se abriu e fechou com o PortAudio travado."""

    def __init__(self, log: list[str]) -> None:
        self.log = log
        log.append("open-locked" if PORTAUDIO_LOCK.locked() else "open-unlocked")

    def start(self) -> None: ...

    def stop(self) -> None: ...

    def close(self) -> None:
        self.log.append("close-locked" if PORTAUDIO_LOCK.locked() else "close-unlocked")

    def read(self, n: int):
        time.sleep(0.002)
        return np.full((n, 1), LOUD, dtype=np.int16), False


@pytest.fixture
def mic(monkeypatch: pytest.MonkeyPatch):
    """Escuta real com microfone de mentira, sem sessao no simulador, e a janela de teste ligada nela."""
    log: list[str] = []
    monkeypatch.setattr(vl_mod, "sd", types.SimpleNamespace(InputStream=lambda **_kw: _Stream(log)))
    sim = types.SimpleNamespace(connected=False)
    commands: list[str] = []
    listener = WakeWordVoiceListener(
        mode="wake_word", stt_provider="google", on_command=commands.append, should_listen=lambda: sim.connected,
    )
    listener._recognizer = types.SimpleNamespace(recognize_google=lambda _audio, language: "apex box nesta volta")
    # Sem o detector de fala, o som constante do microfone de mentira basta para a escuta comecar a gravar.
    listener._silero_vad = types.SimpleNamespace(is_available=False, reset=lambda: None)
    clock = _Clock()
    test = MicTest(lambda: listener, get_sd=lambda: vl_mod.sd, clock=clock, sleep=lambda _s: None)
    listener.mic_test = test
    yield types.SimpleNamespace(listener=listener, test=test, clock=clock, sim=sim, commands=commands, log=log)
    test.close()
    listener.stop()


# --- voz/teste-de-microfone e voz/surdo-sem-simulador ------------------------------------------


def test_sem_sessao_o_nivel_so_e_medido_com_a_janela_de_teste_aberta(mic) -> None:
    """voz/surdo-sem-simulador e voz/teste-de-microfone: fora da janela o nivel e zero; dentro, e o do microfone."""
    assert mic.listener.start()
    assert _wait_for(lambda: mic.log == ["open-locked"])
    time.sleep(0.05)
    assert mic.listener.last_rms == 0.0  # surdo sem simulador

    mic.test.open_meter()
    assert mic.test.active
    assert _wait_for(lambda: mic.listener.last_rms > 0.2)
    assert mic.log == ["open-locked"]  # a escuta ja tem o microfone aberto: nenhum segundo stream

    mic.clock.now += METER_WINDOW_SEC - 0.01
    assert mic.test.active
    mic.clock.now += 0.02  # passou do fim da janela
    assert not mic.test.active
    assert _wait_for(lambda: mic.listener.last_rms == 0.0)
    assert mic.commands == [] and mic.listener._audio_queue.empty()


def test_janela_de_medidor_sem_sessao_nao_grava_nem_vira_comando(mic) -> None:
    """voz/teste-de-microfone: o medidor so mede; o som alto sem sessao nao entra na fila de comandos."""
    assert mic.listener.start()
    mic.test.open_meter()
    assert _wait_for(lambda: mic.listener.last_rms > 0.2)
    time.sleep(0.1)
    assert mic.listener._audio_queue.empty() and mic.commands == []
    assert mic.listener.status != "hearing"
    assert not mic.test.recording and mic.test.capture(b"\0\0") is False


def test_fale_algo_tira_os_blocos_da_fila_de_comandos_mesmo_com_sessao(mic) -> None:
    """voz/teste-de-microfone: durante a gravacao do teste os blocos vao so para o teste."""
    assert mic.listener.start()
    assert _wait_for(lambda: mic.log == ["open-locked"])
    seen: list[str] = []

    def with_session(_seconds: float) -> None:
        mic.sim.connected = True  # a sessao chega no meio da gravacao do teste
        assert _wait_for(lambda: len(mic.test._chunks or []) >= 8)
        seen.append(mic.listener.status)
        mic.sim.connected = False

    mic.test._sleep = with_session
    audio = mic.test.record(LISTEN_SEC)
    assert audio is not None and len(audio) >= 8 * 1280 * 2
    assert seen and seen[0] != "hearing"  # o mesmo som, sem o teste, poe a escuta em "hearing" (teste abaixo)
    assert peak_rms(audio, 16000) == pytest.approx(LOUD / 32768.0, rel=1e-3)
    assert not mic.test.recording
    assert mic.listener._audio_queue.empty() and mic.commands == []  # nada do teste virou comando
    assert mic.test.active  # a janela segue aberta um instante: o medidor nao cai no fim da gravacao


def test_com_sessao_e_sem_teste_a_escuta_segue_captando(mic) -> None:
    """voz/teste-de-microfone: fechada a janela, o som alto com sessao volta a ser fala do piloto."""
    mic.sim.connected = True
    assert mic.listener.start()
    assert _wait_for(lambda: mic.listener.status == "hearing")
    assert mic.listener.last_rms > 0.2


def test_so_uma_gravacao_de_teste_por_vez(mic) -> None:
    """voz/teste-de-microfone: o segundo "fale algo" em paralelo e recusado e nao mexe no primeiro."""
    release = threading.Event()
    mic.test._get_sd = lambda: None  # sem stream: os blocos deste teste sao so os entregues a mao
    mic.test._sleep = lambda _s: release.wait(5.0)
    first: list[bytes | None] = []
    worker = threading.Thread(target=lambda: first.append(mic.test.record(LISTEN_SEC)))
    worker.start()
    assert _wait_for(lambda: mic.test.recording)
    assert mic.test.capture(b"\1\0") is True
    assert mic.test.record(LISTEN_SEC) is None
    assert mic.test.recording  # a recusa nao derrubou a gravacao em curso
    release.set()
    worker.join(5.0)
    assert first == [b"\1\0"]
    assert mic.test.record(LISTEN_SEC) == b""  # liberado de novo


def test_com_a_escuta_desligada_o_teste_abre_o_proprio_stream_e_cede_a_escuta(mic) -> None:
    """voz/teste-de-microfone: stream proprio sob PORTAUDIO_LOCK, fechado no fim da janela ou quando a escuta liga."""
    assert not mic.listener.is_running and mic.test.level() == 0.0
    mic.test.open_meter()
    assert _wait_for(lambda: mic.test.level() > 0.2)
    mic.test.open_meter()  # renovar nao abre outro
    assert mic.log == ["open-locked"]
    mic.clock.now += METER_WINDOW_SEC + 0.01
    assert _wait_for(lambda: mic.log == ["open-locked", "close-locked"])
    assert mic.test.level() == 0.0

    mic.test.open_meter()
    assert _wait_for(lambda: mic.test.level() > 0.2)
    assert mic.listener.start()  # a escuta liga: o stream do teste sai e ela passa a alimentar a janela
    assert _wait_for(lambda: mic.log.count("close-locked") == 2)
    assert _wait_for(lambda: mic.listener.last_rms > 0.2)
    assert mic.log.count("open-locked") == 3 and "open-unlocked" not in mic.log and "close-unlocked" not in mic.log


def test_medidor_segue_a_troca_de_microfone_com_a_escuta_desligada(monkeypatch: pytest.MonkeyPatch) -> None:
    """voz/teste-de-microfone: trocou o microfone com a janela aberta, o stream proprio reabre no novo."""
    opened: list[Any] = []

    class _Named(_Stream):
        def __init__(self, device: Any) -> None:
            opened.append(device)
            super().__init__([])

    sd = types.SimpleNamespace(InputStream=lambda **kw: _Named(kw["device"]))
    listener = types.SimpleNamespace(is_running=False, sample_rate=16000, mic_device="A", _mic_target=lambda: listener.mic_device)
    test = MicTest(lambda: listener, get_sd=lambda: sd)
    try:
        test.open_meter()
        assert _wait_for(lambda: opened == ["A"] and test.level() > 0.2)
        listener.mic_device = "B"
        assert _wait_for(lambda: opened == ["A", "B"] and test.level() > 0.2)
        test.open_meter()
        time.sleep(0.05)
        assert opened == ["A", "B"]  # renovar sem trocar nao reabre
    finally:
        test.close()
        assert _wait_for(lambda: not test._probe.is_alive())


def test_microfone_que_nao_abre_deixa_o_motivo_e_um_aviso_so(caplog) -> None:
    """voz/teste-de-microfone: a falha de abertura fica em `error`, some quando abre e nao enche o log."""
    fail = [True]

    def open_stream(**_kw: Any) -> _Stream:
        if fail[0]:
            raise OSError("Invalid device")
        return _Stream([])

    listener = types.SimpleNamespace(is_running=False, sample_rate=16000, mic_device=None, _mic_target=lambda: None)
    test = MicTest(lambda: listener, get_sd=lambda: types.SimpleNamespace(InputStream=open_stream))
    try:
        with caplog.at_level("WARNING"):
            for _ in range(3):
                test.open_meter()
                assert _wait_for(lambda: test.error == "Invalid device" and not test._probe.is_alive())
        assert caplog.text.count("Invalid device") == 1
        assert test.level() == 0.0
        fail[0] = False
        test.open_meter()
        assert _wait_for(lambda: test.error == "" and test.level() > 0.2)
    finally:
        test.close()
        assert _wait_for(lambda: not test._probe.is_alive())


def test_gravacao_espera_o_stream_que_esta_fechando() -> None:
    """voz/teste-de-microfone: "fale algo" pedido enquanto o stream proprio fecha abre outro e grava."""

    class _SlowClose(_Stream):
        def close(self) -> None:
            time.sleep(0.2)

    clock = _Clock()
    listener = types.SimpleNamespace(is_running=False, sample_rate=16000, mic_device=None, _mic_target=lambda: None)
    sd = types.SimpleNamespace(InputStream=lambda **_kw: _SlowClose([]))
    test = MicTest(lambda: listener, get_sd=lambda: sd, clock=clock)
    test._sleep = lambda _s: _wait_for(lambda: len(test._chunks or []) >= 3)
    try:
        test.open_meter()
        assert _wait_for(lambda: test.level() > 0.2)
        clock.now += METER_WINDOW_SEC + 0.01  # a janela venceu: o stream comeca a fechar
        assert _wait_for(lambda: test._probe_closing)
        audio = test.record(LISTEN_SEC)
        assert audio and len(audio) >= 3 * 1280 * 2
    finally:
        test.close()
        assert _wait_for(lambda: not test._probe.is_alive())


def test_fale_algo_no_meio_de_uma_frase_devolve_a_fase_ao_repouso(mic) -> None:
    """voz/teste-de-microfone e voz/fases-da-voz: a frase cedida ao teste nao deixa a fase presa em OUVINDO VOCE."""
    mic.sim.connected = True
    assert mic.listener.start()
    assert _wait_for(lambda: mic.listener.status == "hearing")
    seen: list[str] = []

    def during(_seconds: float) -> None:
        assert _wait_for(lambda: len(mic.test._chunks or []) >= 4)
        seen.append(mic.listener.status)

    mic.test._sleep = during
    assert mic.test.record(LISTEN_SEC)
    assert seen and seen[0] != "hearing"
    assert mic.listener._audio_queue.empty() and mic.commands == []


def test_erro_de_leitura_zera_o_nivel(monkeypatch: pytest.MonkeyPatch) -> None:
    """voz/teste-de-microfone: microfone que para de ler nao deixa o medidor preso no ultimo bloco."""

    class _Dies(_Stream):
        reads = 0

        def read(self, n: int):
            type(self).reads += 1
            if type(self).reads > 3:
                raise OSError("device gone")
            return super().read(n)

    monkeypatch.setattr(vl_mod, "sd", types.SimpleNamespace(InputStream=lambda **_kw: _Dies([])))
    listener = WakeWordVoiceListener(mode="wake_word", stt_provider="google", should_listen=lambda: True)
    listener._silero_vad = types.SimpleNamespace(is_available=False, reset=lambda: None)
    try:
        assert listener.start()
        assert _wait_for(lambda: listener.status == "reconnecting")
        assert listener.last_rms == 0.0
    finally:
        listener.stop()


def test_sem_sounddevice_o_teste_nao_abre_stream() -> None:
    """voz/teste-de-microfone: sem PortAudio a janela abre, mas nao ha stream nem erro."""
    test = MicTest(lambda: types.SimpleNamespace(is_running=False), get_sd=lambda: None)
    test.open_meter()
    assert test.active and test._probe is None and test.level() == 0.0


def test_nivel_de_um_bloco() -> None:
    """voz/teste-de-microfone: nivel de 0 a 1; bloco vazio e gravacao vazia valem zero."""
    assert rms_of(np.zeros(100, dtype=np.int16)) == 0.0
    assert rms_of(np.array([], dtype=np.int16)) == 0.0
    assert rms_of(np.full(100, 16384, dtype=np.int16)) == pytest.approx(0.5)
    assert peak_rms(b"", 16000) == 0.0
    quiet_then_loud = np.concatenate([np.zeros(1280, dtype=np.int16), np.full(1280, 16384, dtype=np.int16)]).tobytes()
    assert peak_rms(quiet_then_loud, 16000) == pytest.approx(0.5)
    assert peak_rms(quiet_then_loud + b"\x7f", 16000) == pytest.approx(0.5)  # byte solto no fim nao quebra


def test_transcricao_segue_a_ordem_dos_motores(monkeypatch: pytest.MonkeyPatch) -> None:
    """voz/ordem-da-transcricao: `transcribe` usa Groq, depois o Whisper local e, sem ele, o Google."""
    listener = WakeWordVoiceListener(stt_provider="whisper", get_groq_api_key=lambda: "")
    listener._recognizer = types.SimpleNamespace(recognize_google=lambda _a, language: "pelo google")
    monkeypatch.setattr(vl_mod, "sr", types.SimpleNamespace(AudioData=lambda *a: a, UnknownValueError=ValueError))
    listener._local_stt = types.SimpleNamespace(is_configured=False)
    assert listener.transcribe(b"\0\0") == ("pelo google", "google")
    listener._local_stt = types.SimpleNamespace(
        is_configured=True, transcribe_pcm16=lambda _u, sample_rate, language: "pelo local"
    )
    assert listener.transcribe(b"\0\0") == ("pelo local", "whisper_local")
    monkeypatch.setattr(listener, "_get_valid_groq_key", lambda: "chave")
    listener._groq_stt = types.SimpleNamespace(
        is_in_cooldown=lambda: False, transcribe_pcm16=lambda _u, api_key, sample_rate, language: "pelo groq"
    )
    assert listener.transcribe(b"\0\0") == ("pelo groq", "groq_whisper")
    listener.stt_provider = "google"
    assert listener.transcribe(b"\0\0") == ("pelo google", "google")
    listener._recognizer = None
    with pytest.raises(RuntimeError):
        listener.transcribe(b"\0\0")


# --- o app: "fale algo", pedido de teste e teste de voz ----------------------------------------


@pytest.fixture
def app(tmp_path: Path, monkeypatch) -> Iterator[RaceEngineerApp]:
    cfg = load_settings(ROOT / "config" / "settings.default.yaml")
    cfg["obs"] = {"enabled": False, "port": 14898}
    app = RaceEngineerApp(
        cfg, config_path=tmp_path / "settings.yaml", env_path=tmp_path / ".env", mode="mock", dry_run_audio=True,
        enable_voice=False,
    )
    monkeypatch.setattr(app, "_current_radio_log_path", lambda: tmp_path / "radio.jsonl")
    monkeypatch.setattr(WakeWordVoiceListener, "is_available", property(lambda _self: True))
    yield app
    app.mic_test.close()
    app.voice = None
    app.stop()


def _pcm(amplitude: int, seconds: float = 1.0) -> bytes:
    return np.full(int(16000 * seconds), amplitude, dtype=np.int16).tobytes()


def _queued(app: RaceEngineerApp) -> list[tuple[str, str]]:
    return [(item.key, item.text) for item in list(app.audio._queue.queue) if item is not None]


def _spy(app: RaceEngineerApp, monkeypatch, audio: bytes | None, heard: Any = "quanto combustível eu tenho") -> list[str]:
    """Troca a gravacao e a transcricao por valores fixos e anota tudo o que nao pode ser chamado."""
    calls: list[str] = []
    monkeypatch.setattr(app.mic_test, "record", lambda seconds: calls.append(f"record:{seconds}") or audio)

    def transcribe(_audio: bytes) -> tuple[str, str]:
        calls.append("transcribe")
        if isinstance(heard, Exception):
            raise heard
        return heard, "google"

    monkeypatch.setattr(app.voice, "transcribe", transcribe)
    monkeypatch.setattr(app, "handle_command", lambda *a, **kw: calls.append("handle_command"))
    monkeypatch.setattr(app.strategist, "ask", lambda *a, **kw: calls.append("ask"))
    return calls


def test_fale_algo_devolve_o_texto_sem_comando_ia_feed_nem_fala(app, monkeypatch) -> None:
    """voz/teste-de-microfone e voz/surdo-sem-simulador: sem sessao o teste transcreve e nada mais acontece."""
    assert app.latest_state.connected is False
    calls = _spy(app, monkeypatch, _pcm(LOUD))
    feed_before = app.get_recent_feed()
    result = app.run_mic_listen_test()
    assert result == {"ok": True, "text": "quanto combustível eu tenho", "problem": None, "peak": pytest.approx(0.2441, abs=1e-3)}
    assert calls == [f"record:{LISTEN_SEC}", "transcribe"]  # nem comando, nem IA
    assert app.get_recent_feed() == feed_before and _queued(app) == []
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)
    assert "quanto combustível" not in json.dumps(bridge.build_state_payload(), ensure_ascii=False)
    assert app.voice.last_heard == "" and app.voice.last_discard is None


def test_fale_algo_com_sessao_tambem_nao_vira_comando(app, monkeypatch) -> None:
    """voz/teste-de-microfone: conectado ao simulador, o texto do teste continua fora de `handle_command`."""
    app.latest_state.connected = True
    calls = _spy(app, monkeypatch, _pcm(LOUD), heard="apex box nesta volta")
    assert app.run_mic_listen_test()["text"] == "apex box nesta volta"
    assert "handle_command" not in calls and "ask" not in calls


@pytest.mark.parametrize(
    ("amplitude", "heard", "problem", "transcribed"),
    [
        (0, "fantasma", "silence", False),  # nada acima da sensibilidade: nem tenta transcrever
        (400, "fantasma", "silence", False),  # 0,0122 < 0,015
        (600, "", "not_understood", True),  # 0,0183 >= 0,015, mas sem texto
        (LOUD, "  ", "not_understood", True),
    ],
)
def test_fale_algo_diz_se_faltou_som_ou_entendimento(app, monkeypatch, amplitude, heard, problem, transcribed) -> None:
    """interface/teste-de-microfone-e-voz: `problem` separa silencio de fala nao entendida, nos dois lados da sensibilidade."""
    calls = _spy(app, monkeypatch, _pcm(amplitude), heard=heard)
    result = app.run_mic_listen_test()
    assert (result["ok"], result["text"], result["problem"]) == (True, "", problem)
    assert ("transcribe" in calls) is transcribed
    assert _queued(app) == []


def test_pedido_de_teste_do_assistente_responde_com_frase_fixa_local(app, monkeypatch) -> None:
    """voz/teste-de-microfone e projeto/funciona-sem-ia: com `reply` o engenheiro confirma sem IA e sem comando."""
    calls = _spy(app, monkeypatch, _pcm(LOUD))
    assert app.run_mic_listen_test(reply=True)["text"] == "quanto combustível eu tenho"
    [(key, text)] = _queued(app)
    assert key == "voice_sample_test_mic_test_ok" and text in phrase_versions("mic_test_ok", PHRASE_BOOK.style)
    assert "handle_command" not in calls and "ask" not in calls

    app.audio._queue.queue.clear()
    app.audio._pending_keys.clear()
    _spy(app, monkeypatch, _pcm(0))
    assert app.run_mic_listen_test(reply=True)["problem"] == "silence"
    [(key, text)] = _queued(app)
    assert key == "voice_sample_test_mic_test_empty" and text in phrase_versions("mic_test_empty", PHRASE_BOOK.style)


def test_fale_algo_recusa_sem_reconhecimento_e_com_teste_em_curso(app, monkeypatch) -> None:
    """voz/teste-de-microfone: sem reconhecimento de voz ou com outro teste rodando, recusa sem gravar nem falar."""
    calls = _spy(app, monkeypatch, None)
    with pytest.raises(RuntimeError, match="em andamento"):
        app.run_mic_listen_test(reply=True)
    assert calls == [f"record:{LISTEN_SEC}"] and _queued(app) == []

    monkeypatch.setattr(WakeWordVoiceListener, "is_available", property(lambda _self: False))
    calls.clear()
    with pytest.raises(RuntimeError, match="indisponível"):
        app.run_mic_listen_test(reply=True)
    assert calls == [] and _queued(app) == []


def test_testar_voz_fala_frase_fixa_na_voz_ativa_sem_baixar_modelo(app, monkeypatch) -> None:
    """interface/teste-de-microfone-e-voz, voz/troca-de-voz-na-pista e alertas/estilo-configuravel."""
    downloads: list[str] = []
    monkeypatch.setattr("src.main.download_piper_voice", lambda name: downloads.append(name))
    monkeypatch.setattr(app, "select_voice", lambda *a, **kw: downloads.append("select_voice"))
    tts_before, voice_before = app.tts, app.get_public_settings()["audio"]["active_voice_id"]
    calls: list[dict[str, Any]] = []
    real = app.audio.enqueue_tts
    monkeypatch.setattr(app.audio, "enqueue_tts", lambda **kw: calls.append(kw) or real(**kw))

    assert app.speak_voice_test() is True
    assert calls[0]["key"] == "voice_sample_test_voice_test" and calls[0]["priority"] == AlertPriority.HIGH
    assert calls[0]["category"] == "ai" and calls[0]["cooldown_sec"] == 0.0
    assert calls[0]["text"] in PHRASES["voice_test"]["parceiro"]  # estilo de fabrica
    assert app.speak_voice_test() is False  # a mesma frase ja esta na fila
    assert len(_queued(app)) == 1
    assert downloads == [] and app.tts is tts_before
    assert app.get_public_settings()["audio"]["active_voice_id"] == voice_before

    app.audio._queue.queue.clear()
    app.audio._pending_keys.clear()
    app.apply_settings_update({"audio": {"engineer_style": "serio"}, "_silent": True})
    try:
        assert app.speak_voice_test() is True
        assert _queued(app)[0][1] == PHRASES["voice_test"]["serio"][0]
    finally:
        PHRASE_BOOK.style = "parceiro"


def test_transcricao_do_teste_nao_vai_ao_log_nem_a_saida(app, monkeypatch, capsys, caplog) -> None:
    """interface/teste-de-microfone-e-voz: o texto ouvido so existe na resposta; nem `print` nem log o levam."""
    _spy(app, monkeypatch, _pcm(LOUD), heard="frase secreta do teste")
    with caplog.at_level("DEBUG"):
        assert app.run_mic_listen_test(reply=True)["text"] == "frase secreta do teste"
    out = capsys.readouterr()
    assert "frase secreta" not in out.out + out.err + caplog.text


def test_falha_do_reconhecimento_e_erro_e_nao_fala_nao_entendida(app, monkeypatch, capsys) -> None:
    """interface/teste-de-microfone-e-voz: motor de transcricao fora vira erro com o motivo, sem resposta falada."""
    _spy(app, monkeypatch, _pcm(LOUD), heard=ConnectionError("sem internet em https://exemplo"))
    with pytest.raises(RuntimeError, match="reconhecimento de voz falhou"):
        app.run_mic_listen_test(reply=True)
    assert _queued(app) == []
    assert "exemplo" not in capsys.readouterr().out  # so o tipo do erro vai a saida

    class UnknownValueError(Exception):
        pass

    _spy(app, monkeypatch, _pcm(LOUD), heard=UnknownValueError())  # o Google ouviu e nao entendeu
    assert app.run_mic_listen_test()["problem"] == "not_understood"


def test_microfone_que_nao_abre_vira_erro_e_nao_silencio(app, monkeypatch) -> None:
    """interface/teste-de-microfone-e-voz: sem nenhum bloco gravado o teste diz que o microfone nao abriu."""
    calls = _spy(app, monkeypatch, b"")
    app.mic_test.error = "Invalid device"
    assert app.mic_test_problem() == "Não consegui abrir o microfone: Invalid device. Confira o microfone escolhido e o cabo."
    with pytest.raises(RuntimeError, match="Invalid device"):
        app.run_mic_listen_test(reply=True)
    assert "transcribe" not in calls and _queued(app) == []
    app.mic_test.error = ""
    assert app.mic_test_problem() is None
    with pytest.raises(RuntimeError, match="nenhum áudio chegou"):
        app.run_mic_listen_test()

    # com a escuta ligada o erro e o dela
    monkeypatch.setattr(WakeWordVoiceListener, "is_running", property(lambda _self: True))
    app.voice._mic_error = "Erro no microfone: Device unavailable."
    assert "Device unavailable. Confira" in str(app.mic_test_problem())

    bridge = WebUIBridge(app, host="127.0.0.1", port=0)
    monkeypatch.setattr(app.mic_test, "_ensure_probe", lambda **_kw: None)

    async def steps(cli) -> tuple[int, dict[str, Any]]:
        r = await cli.post("/api/mic/test/meter")
        return r.status, await r.json()

    status, body = _run(bridge, steps)
    assert status == 503 and body["ok"] is False and "Device unavailable" in body["error"]


def test_falas_de_teste_ficam_fora_do_feed_e_do_ouvir_de_novo(app) -> None:
    """voz/teste-de-microfone e interface/ouvir-de-novo: a frase de teste nao e conversa nem a ultima fala."""
    app._on_radio_play("ai_reply_1", "Box nesta volta.")
    feed_before = app.get_recent_feed()
    for key in ("voice_sample_test_voice_test", "voice_sample_test_mic_test_ok", "voice_sample_test_mic_test_empty"):
        app._on_radio_play(key, "Teste de voz.")
    assert app.get_recent_feed() == feed_before
    assert app.replay_last_engineer() == "ok"
    assert _queued(app) == [("replay_last", "Box nesta volta.")]
    app._on_radio_play("voice_sample_pt_BR-faber-medium", "Voz alterada para Faber.")  # a troca de voz segue no feed
    assert app.get_recent_feed()[-1]["text"] == "Voz alterada para Faber."


def test_push_to_talk_durante_o_fale_algo_nao_fala_nem_grava(app, monkeypatch) -> None:
    """voz/teste-de-microfone e voz/surdo-sem-simulador: gravando o teste, o botao nao dispara o aviso de simulador."""
    monkeypatch.setattr(WakeWordVoiceListener, "is_running", property(lambda _self: True))
    begun: list[str] = []
    monkeypatch.setattr(app.voice, "begin_ptt", lambda: begun.append("ptt"))
    monkeypatch.setattr(app.mic_test, "_ensure_probe", lambda **_kw: None)
    app.mic_test._chunks = []
    app.mic_test.open_meter()
    assert app.mic_test.recording
    app._on_ptt_press()
    assert _queued(app) == [] and begun == []
    app.latest_state.connected = True
    app._on_ptt_press()
    assert begun == []

    app.mic_test.close()  # fora do teste o botao volta ao normal, dos dois lados
    app._on_ptt_press()
    assert begun == ["ptt"]
    app.latest_state.connected = False
    app._on_ptt_press()
    assert [key for key, _text in _queued(app)] == ["feedback_ptt_no_sim"]


def test_modelos_recarregados_pelo_teste_voltam_a_ser_descarregados(app, monkeypatch) -> None:
    """voz/modelos-em-espera: depois de um teste, o prazo da espera conta de novo e os modelos saem outra vez."""
    from src.main import _TelemetryLoopState

    unloads: list[float] = []
    monkeypatch.setattr(app, "_unload_idle_voice_models", lambda: unloads.append(1.0))
    wait = app._standby_unload_sec
    loop = _TelemetryLoopState()
    app._standby_stage(loop, 1000.0)
    app._standby_stage(loop, 1000.0 + wait)
    assert len(unloads) == 1 and loop.standby_unloaded

    calls = _spy(app, monkeypatch, _pcm(LOUD))
    app.run_mic_listen_test()
    assert calls and app._voice_test_used
    app._standby_stage(loop, 2000.0)  # o teste acabou: a contagem recomeca daqui
    assert not app._voice_test_used and len(unloads) == 1
    app._standby_stage(loop, 2000.0 + wait - 0.01)
    assert len(unloads) == 1
    app._standby_stage(loop, 2000.0 + wait)
    assert len(unloads) == 2
    app._standby_stage(loop, 3000.0)
    assert len(unloads) == 2  # sem teste novo, nada a descarregar de novo


# --- rotas ------------------------------------------------------------------------------------


def _run(bridge: WebUIBridge, steps) -> Any:
    async def _go() -> Any:
        async with TestClient(TestServer(bridge._create_aiohttp_app())) as cli:
            return await steps(cli)

    return asyncio.run(_go())


def test_rotas_de_teste_sao_so_do_pc_principal(app, monkeypatch) -> None:
    """interface/teste-de-microfone-e-voz e interface/lan-sem-administracao: pela rede local, 403 e nada acontece."""
    for path in TEST_ROUTES:
        assert ("POST", path) in _LAN_ADMIN_ROUTES
    calls = _spy(app, monkeypatch, _pcm(LOUD))
    app.apply_settings_update({"companion": {"allow_controls": True}, "_silent": True})
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)
    pin = str(bridge._get_companion_cfg()["pin"])
    monkeypatch.setattr("src.ui.web_bridge.is_loopback_remote", lambda _remote: False)

    async def steps(cli) -> list[int]:
        return [(await cli.post(path, headers={"X-Apex-Pin": pin})).status for path in TEST_ROUTES]

    assert _run(bridge, steps) == [403, 403, 403]
    assert calls == [] and _queued(app) == [] and not app.mic_test.active


def test_rota_do_medidor_abre_a_janela_e_o_fast_leva_o_nivel(app, monkeypatch) -> None:
    """interface/teste-de-microfone-e-voz: o medidor le `voice_rms` do `fast`, sem campo novo no `state`."""
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)
    monkeypatch.setattr(app.mic_test, "_ensure_probe", lambda **_kw: None)
    assert bridge.build_fast_payload()["voice_rms"] == 0.0

    async def steps(cli) -> tuple[int, dict[str, Any]]:
        r = await cli.post("/api/mic/test/meter")
        return r.status, await r.json()

    assert _run(bridge, steps) == (200, {"ok": True, "listening": False})
    assert app.mic_test.active
    app.mic_test._probe_rms = 0.1234567
    assert bridge.build_fast_payload()["voice_rms"] == 0.1235  # escuta desligada: nivel do stream do teste
    state = bridge.build_state_payload()
    assert "voice_rms" not in json.dumps(state) and "mic_test" not in json.dumps(state)

    # com a escuta ligada vale o nivel que ela mesma mede
    running = [True]
    monkeypatch.setattr(WakeWordVoiceListener, "is_running", property(lambda _self: running[0]))
    app.voice._last_rms = 0.05
    assert bridge.build_fast_payload()["voice_rms"] == 0.05
    running[0] = False
    app.mic_test.close()
    assert bridge.build_fast_payload()["voice_rms"] == round(float(app.voice.last_rms), 4)


def test_rota_do_medidor_sem_microfone_responde_503(app, monkeypatch) -> None:
    """interface/teste-de-microfone-e-voz: sem reconhecimento de voz a janela nao abre e o motivo volta no erro."""
    monkeypatch.setattr(WakeWordVoiceListener, "is_available", property(lambda _self: False))
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)

    async def steps(cli) -> tuple[int, dict[str, Any]]:
        r = await cli.post("/api/mic/test/meter")
        return r.status, await r.json()

    status, body = _run(bridge, steps)
    assert status == 503 and body["ok"] is False and "indisponível" in body["error"]
    assert not app.mic_test.active


def test_rota_fale_algo_devolve_o_texto_so_na_resposta(app, monkeypatch) -> None:
    """interface/teste-de-microfone-e-voz: texto e `problem` na resposta; `reply` com tipo errado e recusado."""
    calls = _spy(app, monkeypatch, _pcm(LOUD))
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)

    async def steps(cli) -> list[tuple[int, dict[str, Any]]]:
        out = []
        for kwargs in ({}, {"json": {"reply": True}}, {"json": {"reply": "sim"}}, {"data": "{", "headers": {"Content-Type": "application/json"}}):
            r = await cli.post("/api/mic/test/listen", **kwargs)
            out.append((r.status, await r.json()))
        return out

    plain, replied, bad_type, bad_json = _run(bridge, steps)
    assert plain[0] == 200 and plain[1]["text"] == "quanto combustível eu tenho" and plain[1]["problem"] is None
    assert replied[0] == 200 and [key for key, _text in _queued(app)] == ["voice_sample_test_mic_test_ok"]
    assert bad_type[0] == 400 and bad_json[0] == 400
    assert calls.count("transcribe") == 2  # os dois pedidos recusados nao gravaram nada


def test_rota_fale_algo_ocupada_e_rota_de_voz_repetida_respondem_409(app, monkeypatch) -> None:
    """interface/teste-de-microfone-e-voz: a falha volta com o motivo, para a tela mostrar no proprio lugar."""
    _spy(app, monkeypatch, None)
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)

    async def steps(cli) -> list[tuple[int, dict[str, Any]]]:
        out = []
        for path in ("/api/mic/test/listen", "/api/voice/test", "/api/voice/test"):
            r = await cli.post(path)
            out.append((r.status, await r.json()))
        return out

    busy, spoke, repeated = _run(bridge, steps)
    assert busy[0] == 409 and busy[1]["ok"] is False and "em andamento" in busy[1]["error"]
    assert spoke == (200, {"ok": True})
    assert repeated[0] == 409 and repeated[1]["ok"] is False and repeated[1]["error"]
    assert [key for key, _text in _queued(app)] == ["voice_sample_test_voice_test"]


def test_ritmo_do_websocket_com_e_sem_janela_de_teste(app) -> None:
    """interface/ritmo-do-websocket: desconectado 500 ms; com o teste de microfone aberto, fast a 100 ms e state a cada 5."""
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)
    clock = _Clock()
    app.mic_test._clock = clock
    assert [bridge._broadcast_plan(t) for t in (0, 1)] == [(0.5, True), (0.5, True)]
    app.mic_test._until = clock.now + METER_WINDOW_SEC
    assert [bridge._broadcast_plan(t) for t in (0, 1, 4, 5)] == [(0.10, True), (0.10, False), (0.10, False), (0.10, True)]
    clock.now += METER_WINDOW_SEC  # o fim da janela ja e fora dela
    assert bridge._broadcast_plan(1) == (0.5, True)

    app.mic_test._until = clock.now + METER_WINDOW_SEC
    app._latest_state = RaceState(connected=True)
    assert [bridge._broadcast_plan(t) for t in (0, 1, 6)] == [(0.033, True), (0.033, False), (0.033, True)]
    app._economy_mode = True
    assert [bridge._broadcast_plan(t) for t in (0, 1, 5)] == [(0.10, True), (0.10, False), (0.10, True)]


# --- flag do assistente e chave -----------------------------------------------------------------


def test_flag_do_assistente_nasce_falsa_e_e_gravada(app) -> None:
    """interface/assistente-de-primeiro-uso: padrao de fabrica falso; gravada, aparece no `state` e no YAML."""
    default = load_settings(ROOT / "config" / "settings.default.yaml")
    assert default["ui"]["first_run_wizard_seen"] is False
    assert app.get_public_settings()["ui"]["first_run_wizard_seen"] is False
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)
    assert bridge.build_state_payload()["ui"]["first_run_wizard_seen"] is False

    updated = app.apply_settings_update({"ui": {"first_run_wizard_seen": True}, "_silent": True})
    assert updated["ui"]["first_run_wizard_seen"] is True
    assert bridge.build_state_payload()["ui"]["first_run_wizard_seen"] is True
    saved = load_settings(app.config_path)
    assert saved["ui"]["first_run_wizard_seen"] is True
    # as outras boas-vindas nao mudam junto (interface/boas-vindas-em-ordem)
    assert saved["ui"]["v2_video_watched"] is False and saved["ui"]["v2_tour_completed"] is False


@pytest.mark.parametrize(
    ("ui", "seen"),
    [
        ({}, False),
        (None, False),
        ({"v2_video_watched": False, "v2_tour_completed": False}, False),
        ({"v2_video_watched": True}, True),  # arquivo de antes da flag: quem ja usava nao e novato
        ({"v2_tour_completed": True}, True),
        ({"first_run_wizard_seen": False, "v2_video_watched": True, "v2_tour_completed": True}, False),
        ({"first_run_wizard_seen": True}, True),
    ],
)
def test_arquivo_sem_a_flag_conta_como_visto_para_quem_ja_usava(ui, seen) -> None:
    """interface/assistente-de-primeiro-uso: sem a flag, video ou tour da v2 ja vistos contam como visto."""
    assert first_run_wizard_seen(ui) is seen


def test_chave_do_assistente_vai_so_para_o_env_e_volta_mascarada(app, monkeypatch) -> None:
    """projeto/chave-so-no-env: o pedido do passo da chave grava no `.env` e a resposta so traz a mascara."""
    monkeypatch.setenv("GEMINI_API_KEY", "")  # devolvida ao valor de antes no fim do teste
    fake = "AIzaTestKey1234567890"
    updated = app.apply_settings_update({"ai": {"api_key": fake}, "_silent": True})
    assert f"GEMINI_API_KEY={fake}" in app.env_path.read_text(encoding="utf-8")
    assert fake not in app.config_path.read_text(encoding="utf-8")
    assert fake not in json.dumps(updated, ensure_ascii=False)
    gemini = next(p for p in updated["ai"]["providers"] if p["id"] == "gemini")
    assert gemini["has_key"] is True and gemini["key_masked"] and gemini["key_masked"] != fake


# --- interface (funcoes puras e trechos das telas) ----------------------------------------------


def _source(rel: str) -> str:
    return (SRC / rel).read_text(encoding="utf-8").replace("\r\n", "\n")


def _ts(module: str, expr: str) -> Any:
    """Avalia `expr` com as funcoes puras de `frontend/src/config/<module>.ts` em `m`."""
    node = shutil.which("node")
    assert node, "node e necessario para conferir as funcoes puras da interface"
    script = f"import * as m from './frontend/src/config/{module}.ts';console.log(JSON.stringify({expr}))"
    out = subprocess.run(
        [node, "--no-warnings", "--input-type=module-typescript", "-e", script],
        capture_output=True, text=True, encoding="utf-8", cwd=ROOT, timeout=30,
    )
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def _js(value: object) -> str:
    return json.dumps(value, ensure_ascii=False)


NEW_USER = {"first_run_wizard_seen": False, "v2_video_watched": False, "v2_tour_completed": False, "show_discord_card": True}


@pytest.mark.parametrize(
    ("after", "ui", "expected"),
    [
        ("start", NEW_USER, "wizard"),
        ("wizard", NEW_USER, None),  # fechar o assistente nao chama video, tour nem Discord
        ("wizard", {**NEW_USER, "first_run_wizard_seen": True}, None),
        ("start", {**NEW_USER, "first_run_wizard_seen": True}, "video"),  # abertura seguinte
        ("start", {**NEW_USER, "first_run_wizard_seen": True, "v2_video_watched": True}, "tour"),
        ("start", {"v2_video_watched": False, "v2_tour_completed": False, "show_discord_card": True}, "video"),
        ("video", NEW_USER, "tour"),
        ("tour", NEW_USER, "discord"),
        ("start", None, None),
    ],
)
def test_assistente_vem_antes_e_nao_chama_o_proximo(after: str, ui: dict | None, expected: str | None) -> None:
    """interface/boas-vindas-em-ordem: assistente primeiro e sozinho; depois video, tour e Discord em ordem."""
    assert _ts("uiGuards", f"m.nextWelcomeStep({_js(after)}, {_js(ui)})") == expected


def test_esc_fecha_o_assistente_pelo_mesmo_caminho_do_pular() -> None:
    """interface/assistente-de-primeiro-uso e interface/boas-vindas-em-ordem: Pular, Esc e Concluir gravam a flag."""
    assert _ts("uiGuards", "[m.escapeWelcomeAction(false,false,true), m.escapeWelcomeAction(true,true,true), m.escapeWelcomeAction(true,false), m.escapeWelcomeAction(false,false,false)]") == ["wizard", "wizard", "video", None]
    app = _source("App.tsx")
    close = app[app.index("const handleCloseWizard"):app.index("escapeWelcomeRef.current = () => {")]
    assert "setWizardOpen(false);" in close
    assert "patchSettings({ ui: { first_run_wizard_seen: true }, _silent: true });" in close
    assert "setVideoOpen" not in close and "setTourOpen" not in close and "setDiscordOpen" not in close
    esc = app[app.index("escapeWelcomeRef.current = () => {"):app.index("const handleCloseDiscord")]
    assert "escapeWelcomeAction(videoOpen, tourOpen, wizardOpen)" in esc
    assert "if (closing === 'wizard') handleCloseWizard();" in esc
    start = app[app.index("const first = nextWelcomeStep('start', state.ui);"):app.index("const onKey")]
    assert "if (first === 'wizard') {\n      window.setTimeout(() => setWizardOpen(true), 320);" in start
    assert "route !== 'app'" in app[app.index("welcomeCheckedRef.current ||") - 40:app.index("const onKey")]
    wizard_tag = app[app.index("<FirstRunWizard"):app.index("<CrashNotice")]
    assert "open={wizardOpen}" in wizard_tag and "onClose={handleCloseWizard}" in wizard_tag


def test_ajuda_reabre_o_assistente() -> None:
    """interface/assistente-de-primeiro-uso: a Ajuda tem o botao que reabre o assistente a qualquer hora."""
    app, help_view = _source("App.tsx"), _source("views/HelpView.tsx")
    assert "onOpenWizard={() => setWizardOpen(true)}" in app
    assert help_view.count("onClick={onOpenWizard}") == 2  # rodape da Ajuda e checklist de primeiro uso
    assert "Configuração inicial (microfone, voz e IA)" in help_view


def test_passos_do_assistente() -> None:
    """interface/assistente-de-primeiro-uso e projeto/funciona-sem-ia: seis passos, chave opcional com o aviso."""
    steps = _ts("firstRun", "m.WIZARD_STEPS")
    assert [s["id"] for s in steps] == ["game", "mic", "ptt", "voice", "ai", "test"]
    assert [s["id"] for s in steps if s["optional"]] == ["ptt", "ai"]
    text = _ts("firstRun", "m.WITHOUT_AI_TEXT")
    assert "opcional" in text
    for works in ("box", "combustível", "alertas", "overlays", "telemetria", "voz local"):
        assert works in text, works
    wizard = _source("components/FirstRunWizard.tsx")
    for step in ("game", "mic", "ptt", "voice", "ai", "test"):
        assert f"cur.id === '{step}'" in wizard, step
    assert "<p>{WITHOUT_AI_TEXT}</p>" in wizard
    assert "<MicLevelMeter subscribeFast={subscribeFast} threshold={threshold} />" in wizard
    assert "fetch('/api/ptt/capture', { method: 'POST' })" in wizard
    assert '<VoiceTestButton label="Ouvir a voz do engenheiro" />' in wizard
    assert '<SpeakSomethingTest reply label="Fazer o pedido de teste" />' in wizard
    assert wizard.count("onClick={onClose}") == 3  # X, Pular e Concluir


def test_passo_do_jogo_grava_a_escolha() -> None:
    """interface/assistente-de-primeiro-uso: automatico primeiro, depois os jogos que o app diz ler."""
    cfg = {"telemetry": {"game": "auto", "games": [{"id": "iracing", "name": "iRacing"}, {"id": "lmu", "name": "Le Mans Ultimate"}]}}
    assert _ts("firstRun", f"m.gameOptions({_js(cfg)}).map((o) => [o.value, o.label])") == [
        ["auto", "Automático (o que estiver aberto)"], ["iracing", "Sempre iRacing"], ["lmu", "Sempre Le Mans Ultimate"],
    ]
    assert _ts("firstRun", "[m.gameOptions(null).length, m.gameOptions({telemetry: {games: [null, {}]}}).length]") == [1, 1]
    wizard = _source("components/FirstRunWizard.tsx")
    assert "value={cfg?.telemetry?.game ?? 'auto'}" in wizard and "save({ telemetry: { game: e.target.value } })" in wizard
    assert load_settings(ROOT / "config" / "settings.default.yaml")["telemetry"]["game"] == "auto"


def test_assistente_nao_baixa_voz_e_trata_a_chave_como_segredo() -> None:
    """voz/troca-de-voz-na-pista e projeto/chave-so-no-env: sem troca de voz no assistente; chave em campo de senha."""
    wizard, tools = _source("components/FirstRunWizard.tsx"), _source("components/MicTestTools.tsx")
    for text in (wizard, tools):
        assert "/api/voices" not in text and "onSelectVoice" not in text
    assert "save({ ai: { api_key: key } })" in wizard
    key_input = wizard[wizard.index('aria-label="Chave de IA do Google Gemini"') - 120:wizard.index("Salvar chave")]
    assert 'type="password"' in key_input and 'autoComplete="off"' in key_input
    assert "setKeyDraft('')" in wizard  # salva, a chave digitada sai da tela
    assert "Chave do Gemini salva: <strong>{keyMask}</strong>" in wizard
    assert "localStorage" not in wizard and "console." not in wizard
    assert _ts("firstRun", "m.GEMINI_KEY_URL") == "https://aistudio.google.com/apikey"
    from src.ui.web_bridge import is_allowed_external_url

    assert is_allowed_external_url("https://aistudio.google.com/apikey")  # interface/url-externa-permitida


def test_mascara_da_chave_salva() -> None:
    """projeto/chave-so-no-env: a tela so mostra a mascara que o app devolve, e nada sem chave salva."""
    with_key = {"ai": {"providers": [{"id": "groq", "has_key": True, "key_masked": "gsk_••••"}, {"id": "gemini", "has_key": True, "key_masked": "AIza••••1234"}]}}
    no_key = {"ai": {"providers": [{"id": "gemini", "has_key": False, "key_masked": ""}]}}
    expr = f"[m.savedGeminiKeyMask({_js(with_key)}), m.savedGeminiKeyMask({_js(no_key)}), m.savedGeminiKeyMask(null), m.savedGeminiKeyMask({{ai: {{}}}})]"
    assert _ts("firstRun", expr) == ["AIza••••1234", "", "", ""]
    assert _ts("firstRun", "[m.modeAfterPttCapture('wake_word'), m.modeAfterPttCapture('both'), m.modeAfterPttCapture('ptt'), m.modeAfterPttCapture(undefined)]") == ["ptt", "both", "ptt", "ptt"]


def test_tour_apresenta_a_voz_padrao_de_fabrica() -> None:
    """interface/boas-vindas-em-ordem: o tour diz Faber, a mesma voz de `piper_voice` nos padroes."""
    default = load_settings(ROOT / "config" / "settings.default.yaml")
    assert default["audio"]["piper_voice"] == "pt_BR-faber-medium"
    tour = _source("components/WhatsNewTourModal.tsx")
    assert "Voz padrão Faber" in tour and "Antônio" not in tour and "Antonio" not in tour


def test_configuracoes_tem_medidor_testar_voz_e_fale_algo() -> None:
    """interface/teste-de-microfone-e-voz: os tres testes estao na secao de voz, e cada um chama a sua rota."""
    view, app = _source("views/SettingsView.tsx"), _source("App.tsx")
    # a secao do microfone fica na aba de voz, a primeira (interface/configuracoes-por-assunto)
    guard = "{tab === 'voz' && (\n        <section"
    section = view[view.index(guard):]
    section = section[:section.index("</section>")]
    assert "Microfone e Push-to-Talk" in section
    assert "<MicLevelMeter" in section and "subscribeFast={subscribeFast}" in section
    # o medidor abre o microfone: so enquanto o usuario pede, nao a cada visita a Configuracoes
    assert "{micMeterOn && (\n              <MicLevelMeter" in section
    assert "const [micMeterOn, setMicMeterOn] = useState(false);" in view
    assert "threshold={Number(cfg.voice.energy_threshold ?? DEFAULT_THRESHOLD)}" in section
    assert "<VoiceTestButton />" in section and "<SpeakSomethingTest />" in section
    assert "subscribeFast={subscribeFast}\n                onOpenUrl={handleOpenUrl}" in app
    tools = _source("components/MicTestTools.tsx")
    assert "postJson('/api/mic/test/meter')" in tools and "window.setInterval(renew, METER_KEEPALIVE_MS)" in tools
    assert "window.clearInterval(timer);" in tools  # saiu da tela, para de renovar a janela
    assert "postJson('/api/voice/test')" in tools
    assert "postJson('/api/mic/test/listen', { reply })" in tools
    assert "meterPct(f.voice_rms)" in tools
    assert tools.count('role="alert"') == 2 and "role={outcome.kind === 'ok' ? 'status' : 'alert'}" in tools
    assert tools.count("var(--accent-bad)") >= 2  # interface/falha-de-chamada-aparece: erro em cor de erro, no lugar
    assert _ts("firstRun", "[m.METER_KEEPALIVE_MS, m.LISTEN_SECONDS]") == [2000, int(LISTEN_SEC)]
    assert METER_WINDOW_SEC * 1000 > 2 * 2000  # a janela aguenta um pedido de renovacao perdido


def test_medidor_marca_quando_a_voz_passa_da_sensibilidade() -> None:
    """interface/teste-de-microfone-e-voz: barra de 0 a 100 e verde so do volume minimo para cima."""
    expr = "[m.meterPct(0), m.meterPct(0.25), m.meterPct(1), m.meterPct(0.0625), m.meterPct(-1), m.meterPct(NaN), m.meterPct('x')]"
    assert _ts("firstRun", expr) == [0, 100, 100, 50, 0, 0, 0]
    expr = "[m.meterHears(0.0149, 0.015), m.meterHears(0.015, 0.015), m.meterHears(0.2, 0.015), m.meterHears(0.02, undefined), m.meterHears(NaN, 0.015)]"
    assert _ts("firstRun", expr) == [False, True, True, True, False]


@pytest.mark.parametrize(
    ("http_ok", "body", "expected"),
    [
        (True, {"ok": True, "text": " box nesta volta ", "problem": None}, {"kind": "ok", "message": "box nesta volta"}),
        (True, {"ok": True, "text": "", "problem": "silence"}, ("warn", "Não captei som")),
        (True, {"ok": True, "text": "", "problem": "not_understood"}, ("warn", "não entendi")),
        (True, {"ok": True, "text": "", "problem": "outro"}, ("warn", "não entendi")),
        (False, {"ok": False, "error": "Já existe um teste de microfone em andamento."}, {"kind": "error", "message": "Já existe um teste de microfone em andamento."}),
        (True, {"ok": False, "error": "  "}, ("error", "O teste de microfone falhou")),
        (False, None, ("error", "O teste de microfone falhou")),
        (True, "texto", ("error", "O teste de microfone falhou")),
    ],
)
def test_resposta_do_fale_algo_na_tela(http_ok: bool, body: Any, expected: Any) -> None:
    """interface/teste-de-microfone-e-voz: transcricao, aviso (silencio ou nao entendido) ou erro com o motivo."""
    got = _ts("firstRun", f"m.listenOutcome({_js(http_ok)}, {_js(body)})")
    if isinstance(expected, dict):
        assert got == expected
    else:
        assert got["kind"] == expected[0] and expected[1] in got["message"]


def test_erro_dos_testes_de_voz_e_medidor() -> None:
    """interface/teste-de-microfone-e-voz: vazio quando deu certo; senao o motivo do app ou o texto padrao."""
    expr = "[m.testError(true, {ok: true}, 'padrão'), m.testError(false, {ok: false, error: 'Ocupada.'}, 'padrão'), m.testError(true, {ok: false}, 'padrão'), m.testError(false, null, 'padrão'), m.testError(true, null, 'padrão')]"
    assert _ts("firstRun", expr) == ["", "Ocupada.", "padrão", "padrão", "padrão"]


# --- interface/sensibilidade-sobe-mais-sensivel --------------------------------------------------


def test_sensibilidade_sobe_quando_fica_mais_sensivel() -> None:
    """interface/sensibilidade-sobe-mais-sensivel: 0% grava 0,080, 100% grava 0,004, sempre descendo."""
    values = _ts("firstRun", "Array.from({length: 101}, (_, pct) => m.thresholdFromSensitivity(pct))")
    assert values[0] == 0.08 and values[100] == 0.004 and values[50] == 0.042
    assert all(a > b for a, b in zip(values, values[1:]))  # mais sensivel = volume minimo menor
    assert all(round(v, 4) == v for v in values)
    assert _ts("firstRun", "[m.thresholdFromSensitivity(-5), m.thresholdFromSensitivity(140), m.thresholdFromSensitivity(NaN)]") == [0.08, 0.004, 0.08]


def test_sensibilidade_converte_o_valor_salvo_sem_mudar_o_arquivo() -> None:
    """interface/sensibilidade-sobe-mais-sensivel: o valor salvo vira posicao e a posicao volta ao mesmo lugar."""
    expr = "[0.015, 0.08, 0.004, 0.002, 0.5, 0.042, null, 'x', NaN].map((t) => m.sensitivityPct(t))"
    assert _ts("firstRun", expr) == [86, 0, 100, 100, 0, 50, 86, 86, 86]
    round_trip = _ts("firstRun", "Array.from({length: 101}, (_, pct) => m.sensitivityPct(m.thresholdFromSensitivity(pct)))")
    assert round_trip == list(range(101))  # o controle nao pula ao soltar
    default = load_settings(ROOT / "config" / "settings.default.yaml")
    assert default["voice"]["energy_threshold"] == 0.015  # o arquivo segue guardando o volume minimo


def test_controle_de_sensibilidade_da_tela_usa_a_conversao(app) -> None:
    """interface/sensibilidade-sobe-mais-sensivel e interface/limites-das-configuracoes: so a apresentacao muda."""
    view = _source("views/SettingsView.tsx")
    label = view[view.index("Sensibilidade do microfone ("):]
    slider = label[:label.index("</label>")]
    assert "sensitivityPct(Number(cfg.voice.energy_threshold ?? DEFAULT_THRESHOLD))}%)" in slider
    assert "min={0}" in slider and "max={100}" in slider and "step={1}" in slider
    assert "value={sensitivityPct(Number(cfg.voice.energy_threshold ?? DEFAULT_THRESHOLD))}" in slider
    assert "updateSection('voice', { energy_threshold: thresholdFromSensitivity(Number(e.target.value)) })" in slider
    assert "toFixed(3)" not in slider
    assert "energy_threshold: Number(cfg.voice.energy_threshold)," in view  # o pedido leva o volume minimo, nao a %
    # os dois extremos do controle sao aceitos pelo app como estao
    for pct, threshold in ((0, 0.08), (100, 0.004)):
        assert _ts("firstRun", f"m.thresholdFromSensitivity({pct})") == threshold
        updated = app.apply_settings_update({"voice": {"energy_threshold": threshold}, "_silent": True})
        assert updated["voice"]["energy_threshold"] == threshold
