"""O engenheiro nunca fica mudo quando o piloto fala e nada acontece, e o Auto-Fuel diz o que marcou."""
from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
import queue
import random
import threading
import time
import types
from typing import Any

import numpy as np
import pytest

from src.actions import auto_fuel as af_mod
from src.actions.auto_fuel import AutoFuelConfig, AutoFuelController
from src.actions.pit_controller import PitController
from src.ai import strategist as strategist_mod
from src.ai.strategist import AI_OFFLINE_NOTICE_COOLDOWN_SEC, AI_OFFLINE_NOTICE_KEY, RaceStrategist
from src.audio import alerts as alerts_mod
from src.audio import player as player_mod
from src.audio import voice_listener as vl_mod
from src.audio.alerts import PHRASE_BOOK, PhraseBook, phrase_versions
from src.audio.player import FAREWELL_WINDOW_SEC, AudioPlayer
from src.audio.voice_listener import ACK_GRACE_SEC, ARMED_WINDOW_SEC, WakeWordVoiceListener
from src import main as main_mod
from src.main import RaceEngineerApp
from src.telemetry.mock_client import MockTelemetryClient
from src.telemetry.monitor import load_settings
from src.telemetry.state import FuelState, PitState, RaceState, TimingState

ROOT = Path(__file__).resolve().parents[1]
UTTERANCE = b"\x01\x00" * 16000  # 1 s de audio
GROQ = "gsk_FakeGroqKey1234567890abcdef"


@pytest.fixture(autouse=True)
def _clean_book() -> Iterator[None]:
    saved = (PHRASE_BOOK.style, PHRASE_BOOK.driver_name, set(PHRASE_BOOK.known_names))
    yield
    PHRASE_BOOK.style, PHRASE_BOOK._driver_name = saved[0], saved[1]
    PHRASE_BOOK.known_names = saved[2]


# --- escuta: o que ela avisa e o que ela guarda -----------------------------------------------------


class _Ears:
    """Escuta com transcricao de mentira: `heard` e o que o reconhecedor devolve a cada fala."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, mode: str = "both", reply: str | None = "Fala, piloto.") -> None:
        monkeypatch.setattr(
            vl_mod,
            "sr",
            types.SimpleNamespace(AudioData=lambda *a: a, UnknownValueError=LookupError, Recognizer=lambda: None),
        )
        self.commands: list[str] = []
        self.feedback: list[str] = []
        self.barges = 0
        self.reply = reply
        self.speaking = False
        self.spoken_text = ""
        self.heard: list[Any] = []
        self.listener = WakeWordVoiceListener(
            mode=mode,
            stt_provider="google",
            on_command=self.commands.append,
            should_listen=lambda: True,
            should_pause_wake=lambda: self.speaking,
            on_barge_in=self._barge,
            get_spoken_text=lambda: self.spoken_text,
            on_feedback=self._on_feedback,
        )
        self.listener._recognizer = types.SimpleNamespace(recognize_google=self._recognize)

    def _barge(self) -> None:
        self.barges += 1

    def _on_feedback(self, reason: str, _heard: str) -> str | None:
        self.feedback.append(reason)
        return self.reply

    def _recognize(self, *_a: Any, **_kw: Any) -> str:
        result = self.heard.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    def hear(self, result: Any, *, ptt: bool = False, during_speech: bool = False) -> None:
        """Passa uma fala gravada pela transcricao, como a thread de STT faria."""
        self.heard.append(result)
        q: queue.Queue = queue.Queue()
        q.put((UTTERANCE, ptt, time.monotonic(), 0, during_speech))
        q.put(None)
        self.listener._stt_loop(threading.Event(), q)

    def transcript(self, text: str, *, ptt: bool = False, during_speech: bool = False) -> bool:
        return self.listener._handle_transcript(
            text, is_ptt=ptt, during_speech=during_speech, speech_end_ts=time.monotonic()
        )


@pytest.mark.parametrize("result", ["", "   ", LookupError(), RuntimeError("prazo estourado")])
def test_ptt_that_transcribes_nothing_asks_to_repeat(monkeypatch: pytest.MonkeyPatch, result: Any) -> None:
    """voz/retorno-quando-nao-entende: no Push-to-Talk, transcricao vazia ou que falha sempre ganha retorno."""
    ears = _Ears(monkeypatch, mode="ptt")
    ears.hear(result, ptt=True)
    ears.hear(result if isinstance(result, str) else type(result)(), ptt=True)
    assert ears.feedback == ["not_understood", "not_understood"]
    assert ears.commands == []
    assert ears.listener.last_discard["reason"] == "transcricao_vazia"
    assert ears.listener.status == "ptt_idle"


def test_ptt_that_transcribes_something_gets_no_extra_reply(monkeypatch: pytest.MonkeyPatch) -> None:
    """voz/retorno-quando-nao-entende e voz/ptt-dispensa-chamada: entendeu, vira comando e nao ha retorno."""
    ears = _Ears(monkeypatch, mode="ptt")
    ears.hear("coloca trinta litros", ptt=True)
    assert ears.commands == ["coloca trinta litros"] and ears.feedback == []
    assert ears.listener.last_discard is None


def test_nothing_understood_after_the_call_asks_once_and_reopens_the_window(monkeypatch: pytest.MonkeyPatch) -> None:
    """voz/retorno-quando-nao-entende: na janela da chamada, um "nao peguei" por chamada, reabrindo 8,5 s."""
    ears = _Ears(monkeypatch)
    assert ears.transcript("apex") is True
    ears.feedback.clear()
    ears.listener._armed_until = time.monotonic() + 0.5  # janela quase no fim

    ears.hear("")
    assert ears.feedback == ["not_understood"]
    left = ears.listener._armed_until - time.monotonic()
    assert ARMED_WINDOW_SEC - 1.0 < left <= ARMED_WINDOW_SEC == 8.5
    assert ears.listener.status == "armed"

    ears.hear("")  # ruido de novo: nao vira conversa
    ears.hear(LookupError())
    assert ears.feedback == ["not_understood"]

    ears.hear("coloca trinta litros")  # a janela reaberta ainda atende sem repetir a chamada
    assert ears.commands == ["coloca trinta litros"]

    assert ears.transcript("apex") is True  # chamada nova, direito a outro retorno
    ears.feedback.clear()
    ears.hear("")
    assert ears.feedback == ["not_understood"]


def test_window_is_not_reopened_when_the_reply_was_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """voz/retorno-quando-nao-entende: retorno recusado pelo limite de repeticao nao estica a janela."""
    ears = _Ears(monkeypatch)
    ears.transcript("apex")
    ears.reply = None
    ears.listener._armed_until = before = time.monotonic() + 0.5
    ears.hear("")
    assert ears.listener._armed_until == before


def test_noise_and_talk_outside_the_window_get_no_voice_only_a_record(monkeypatch: pytest.MonkeyPatch) -> None:
    """voz/retorno-quando-nao-entende, voz/palavra-de-chamada e armadilha alucinacao-no-silencio:
    fora do Push-to-Talk e da janela ninguem responde; fica o motivo do descarte como dado."""
    ears = _Ears(monkeypatch)
    assert ears.listener.last_discard is None

    ears.hear("")  # ruido que nao virou texto
    assert ears.listener.last_discard["reason"] == "transcricao_vazia"

    ears.hear("obrigado tchau")  # o que o Whisper inventa no silencio, ou conversa na sala
    discard = ears.listener.last_discard
    assert (discard["reason"], discard["heard"]) == ("sem_palavra_de_chamada", "obrigado tchau")
    assert abs(float(discard["at"]) - time.time()) < 5.0

    ears.speaking = True
    ears.hear("", during_speech=True)  # eco do proprio engenheiro que nao virou texto
    assert ears.feedback == [] and ears.commands == [] and ears.barges == 0
    assert set(vl_mod.DISCARD_REASONS) == {"sem_palavra_de_chamada", "audio_curto", "transcricao_vazia", "eco"}


def test_ptt_tap_too_short_is_recorded_without_voice(monkeypatch: pytest.MonkeyPatch) -> None:
    """voz/retorno-quando-nao-entende e voz/tamanho-da-gravacao: menos de 0,2 s nao e fala; so fica o motivo."""
    ears = _Ears(monkeypatch, mode="ptt")
    listener = ears.listener
    for size, expected in ((int(16000 * 2 * 0.2) - 2, "audio_curto"), (int(16000 * 2 * 0.2), None)):
        listener._last_discard = None
        with listener._ptt_lock:
            listener._ptt_active, listener._ptt_chunks = True, [b"\x00" * size]
        listener.end_ptt()
        assert (listener.last_discard or {}).get("reason") == expected
    assert ears.feedback == []
    assert listener._audio_queue.qsize() == 1


def test_wake_word_alone_gets_a_spoken_reply(monkeypatch: pytest.MonkeyPatch) -> None:
    """voz/chamada-sozinha-responde e voz/palavra-de-chamada: so a chamada abre a janela e ganha resposta."""
    ears = _Ears(monkeypatch)
    assert ears.transcript("Apex.") is True
    assert ears.feedback == ["wake_only"] and ears.commands == []
    assert ears.listener._armed_until > time.monotonic() + 8.0

    assert ears.transcript("coloca trinta litros") is True  # dentro da janela, sem repetir a chamada
    assert ears.commands == ["coloca trinta litros"]

    assert ears.transcript("apex, coloca dez litros") is True  # chamada com comando: age, sem "fala, piloto"
    assert ears.feedback == ["wake_only"]


def test_wake_word_alone_over_the_engineer_interrupts_and_replies(monkeypatch: pytest.MonkeyPatch) -> None:
    """voz/chamada-sozinha-responde e voz/chamada-durante-a-fala: a chamada corta a fala e so depois vem a resposta."""
    ears = _Ears(monkeypatch)
    order: list[str] = []
    ears.listener.on_barge_in = lambda: order.append("corta")
    ears.listener.on_feedback = lambda reason, _h: order.append(reason) or "Fala, piloto."
    ears.speaking, ears.spoken_text = True, "Você tem doze litros no tanque."
    assert ears.transcript("engenheiro", during_speech=True) is True
    assert order == ["corta", "wake_only"]


def test_wake_word_alone_on_ptt_is_still_a_command(monkeypatch: pytest.MonkeyPatch) -> None:
    """voz/chamada-sozinha-responde e voz/ptt-dispensa-chamada: no botao a frase inteira segue como comando,
    e quem responde e o engenheiro; o "Fala, piloto" e da escuta continua."""
    ears = _Ears(monkeypatch, mode="ptt")
    ears.hear("Apex", ptt=True)
    assert ears.commands == ["Apex"] and ears.feedback == []
    assert ears.listener._armed_until == 0.0


def test_command_spoken_over_the_call_reply_is_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    """voz/chamada-durante-a-fala: por cima do "Fala, piloto" o comando vale; por cima de outra fala, nao."""
    ears = _Ears(monkeypatch, reply="Fala, Allan.")
    ears.transcript("apex")
    ears.speaking, ears.spoken_text = True, "Fala, Allan."
    assert ACK_GRACE_SEC == 6.0

    assert ears.transcript("coloca trinta litros", during_speech=True) is True
    assert ears.commands == ["coloca trinta litros"] and ears.barges == 1

    # depois dos 6 s, ou sem a resposta ter saido, volta a valer so a palavra de chamada
    for setup in ("expired", "no_reply"):
        late = _Ears(monkeypatch, reply=None if setup == "no_reply" else "Fala, Allan.")
        late.transcript("apex")
        late.speaking, late.spoken_text = True, "Atenção, combustível baixo."
        if setup == "expired":
            late.listener._ack_until = time.monotonic() - 0.01
        assert late.transcript("coloca trinta litros", during_speech=True) is False
        assert late.commands == [] and late.barges == 0
        assert late.listener.last_discard["reason"] == "sem_palavra_de_chamada"


def test_echo_of_the_call_reply_never_becomes_a_command(monkeypatch: pytest.MonkeyPatch) -> None:
    """voz/chamada-durante-a-fala e armadilha alucinacao-no-silencio: o eco do "Fala, Allan" nao e comando,
    nem inteiro, nem uma palavra so, nem quando a gravacao escapa da marca de "durante a fala"."""
    ears = _Ears(monkeypatch, reply="Fala, Allan.")
    ears.transcript("apex")
    ears.speaking, ears.spoken_text = True, "Fala, Allan."
    for echo in ("Fala, Allan.", "fala", "Allan"):
        assert ears.transcript(echo, during_speech=True) is False
        assert ears.listener.last_discard["reason"] == "eco"
    ears.speaking, ears.spoken_text = False, ""
    assert ears.transcript("fala allan") is False
    assert ears.commands == [] and ears.barges == 0
    assert ears.listener._armed_until > time.monotonic()  # a janela continua aberta para o comando de verdade

    # eco de outra fala que entrou na folga tambem e ignorado
    ears.speaking, ears.spoken_text = True, "Você tem doze litros no tanque."
    assert ears.transcript("doze litros no tanque", during_speech=True) is False
    assert ears.commands == []


# --- app: o que e falado, e quantas vezes -----------------------------------------------------------


def _app(tmp_path: Path) -> RaceEngineerApp:
    cfg = load_settings(ROOT / "config" / "settings.default.yaml")
    cfg["obs"] = {"enabled": False, "port": 14897}
    return RaceEngineerApp(cfg, config_path=tmp_path / "settings.yaml", mode="mock", dry_run_audio=True, enable_voice=False)


@pytest.fixture
def app(tmp_path: Path) -> Iterator[RaceEngineerApp]:
    built = _app(tmp_path)
    built._latest_state = RaceState(connected=True, is_on_track=True)
    PHRASE_BOOK.style, PHRASE_BOOK.driver_name = "parceiro", ""
    try:
        yield built
    finally:
        built.stop()


def _queued(app: RaceEngineerApp) -> list[tuple[str, str, str]]:
    return [(i.key, i.text or "", i.category) for i in sorted(app.audio._queue.queue)]


def _played(app: RaceEngineerApp, key: str, seconds_ago: float) -> None:
    """Faz de conta que a fala da chave tocou ha `seconds_ago` e limpa a fila."""
    with app.audio._lock:
        app.audio._queue.queue.clear()
        app.audio._pending_keys.clear()
        app.audio._last_played_by_key[key] = time.monotonic() - seconds_ago
        app.audio._last_global_play = time.monotonic()  # acabou de falar outra coisa


def test_approved_examples_are_in_the_partner_style() -> None:
    """voz/retorno-quando-nao-entende e ia/sem-ia-avisa-e-segue: os exemplos aprovados, ao pe da letra."""
    assert "Não peguei, repete?" in phrase_versions("not_understood", "parceiro")
    assert "Tô sem IA agora, mas box e combustível seguem comigo." in phrase_versions("ai_offline", "parceiro")
    assert "Fala, {piloto}." in phrase_versions("wake_ack", "parceiro")
    for key in ("not_understood", "wake_ack", "ptt_no_sim", "ai_offline"):
        for style in ("serio", "parceiro", "resenha"):
            for version in phrase_versions(key, style):
                text = version.format(piloto="piloto")
                assert len([p for p in text.replace("?", ".").replace("!", ".").split(".") if p.strip()]) <= 2, text
                assert "Configurações" not in text and "/" not in text


def test_not_understood_is_spoken_and_limited_to_one_every_4_seconds(app: RaceEngineerApp) -> None:
    """voz/retorno-quando-nao-entende e alertas/cooldown-global: resposta ao piloto nao espera o cooldown
    global, mas a mesma chave so volta depois de 4 s."""
    assert main_mod.NOT_UNDERSTOOD_COOLDOWN_SEC == 4.0
    said = app._on_voice_feedback("not_understood", "")
    assert said in phrase_versions("not_understood", "parceiro")
    assert _queued(app) == [("feedback_not_understood", said, "ai")]
    assert app._on_voice_feedback("not_understood", "") is None  # a primeira ainda esta na fila

    _played(app, "feedback_not_understood", 3.9)
    assert app._on_voice_feedback("not_understood", "") is None and _queued(app) == []
    _played(app, "feedback_not_understood", 4.1)
    again = app._on_voice_feedback("not_understood", "")
    assert again in phrase_versions("not_understood", "parceiro") and again != said  # sem repetir a versao


def test_call_reply_uses_the_driver_name_and_is_limited_to_one_every_5_seconds(app: RaceEngineerApp) -> None:
    """voz/chamada-sozinha-responde e alertas/nome-do-piloto: "Fala, <nome>", ou "piloto" sem nome."""
    assert main_mod.WAKE_ACK_COOLDOWN_SEC == 5.0
    said = app._on_voice_feedback("wake_only", "")
    assert said in [v.format(piloto="piloto") for v in phrase_versions("wake_ack", "parceiro")]
    assert _queued(app) == [("feedback_wake_ack", said, "ai")]

    _played(app, "feedback_wake_ack", 4.9)
    assert app._on_voice_feedback("wake_only", "") is None
    _played(app, "feedback_wake_ack", 5.1)
    PHRASE_BOOK.driver_name = "Allan"
    named = app._on_voice_feedback("wake_only", "")
    assert named is not None and named.endswith(", Allan.") and named.count("Allan") == 1

    _played(app, "feedback_wake_ack", 60.0)
    PHRASE_BOOK.style = "serio"
    assert app._on_voice_feedback("wake_only", "") == "Pode falar."


def test_feedback_stays_out_of_the_ai_context_and_the_name_out_of_the_log(
    app: RaceEngineerApp, tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """voz/chamada-sozinha-responde e alertas/nome-fora-do-disco: "Fala, Allan" nao vira assunto da IA nem log."""
    PHRASE_BOOK.driver_name = "Allan"
    recorded: list[str] = []
    monkeypatch.setattr(app.strategist, "record_radio_callout", lambda _s, key, _t: recorded.append(key))
    monkeypatch.setattr(app, "_current_radio_log_path", lambda: tmp_path / "radio.jsonl")
    app._on_radio_play("feedback_wake_ack", "Fala, Allan.")
    app._on_radio_play("feedback_ai_offline", "Tô sem IA agora, mas box e combustível seguem comigo.")
    app._on_radio_play("pit_confirmed", "Box configurado.")
    assert recorded == ["pit_confirmed"]
    assert "Fala, piloto." in capsys.readouterr().out
    assert "Allan" not in (tmp_path / "radio.jsonl").read_text(encoding="utf-8")


def test_ptt_without_simulator_says_so_once_every_30_seconds(app: RaceEngineerApp) -> None:
    """voz/surdo-sem-simulador: sem sessao o aperto do botao nao grava, mas ganha aviso; a escuta continua, nao."""
    assert main_mod.PTT_NO_SIM_COOLDOWN_SEC == 30.0
    presses: list[str] = []
    app.voice = types.SimpleNamespace(
        is_running=True, begin_ptt=lambda: presses.append("grava"), end_ptt=lambda: None, stop=lambda: None
    )
    app._latest_state = RaceState(connected=False)

    app._on_ptt_press()
    queued = _queued(app)
    assert presses == [] and len(queued) == 1
    assert queued[0][0] == "feedback_ptt_no_sim" and queued[0][1] in phrase_versions("ptt_no_sim", "parceiro")
    assert "simulador" in queued[0][1].lower()

    _played(app, "feedback_ptt_no_sim", 29.0)
    app._on_ptt_press()
    assert _queued(app) == []
    _played(app, "feedback_ptt_no_sim", 31.0)
    app._on_ptt_press()
    assert [q[0] for q in _queued(app)] == ["feedback_ptt_no_sim"]

    # escuta continua sem sessao segue calada, e comando que chega sem sessao nao e executado
    _played(app, "feedback_ptt_no_sim", 999.0)
    assert app._on_voice_feedback("wake_only", "") is None
    assert app._on_voice_feedback("not_understood", "") is None
    app._on_voice_command("coloca trinta litros")
    assert _queued(app) == [] and app.pit.history == []


def test_ptt_with_voice_off_or_with_simulator_does_not_warn(app: RaceEngineerApp) -> None:
    """voz/surdo-sem-simulador: voz desligada nao fala; com sessao, o botao grava e nao ha aviso."""
    presses: list[str] = []
    voice = types.SimpleNamespace(
        is_running=False, begin_ptt=lambda: presses.append("grava"), end_ptt=lambda: None, stop=lambda: None
    )
    app.voice = voice
    app._latest_state = RaceState(connected=False)
    app._on_ptt_press()
    assert _queued(app) == [] and presses == []

    voice.is_running = True
    app._latest_state = RaceState(connected=True)
    app._on_ptt_press()
    assert _queued(app) == [] and presses == ["grava"]


# --- mudo com confirmacao audivel -------------------------------------------------------------------


def _volumes_heard(player: AudioPlayer, items: list[tuple[str, str]]) -> list[tuple[str, float, int]]:
    """Toca os itens (chave, categoria) e devolve o volume com que cada um saiu e quantas amostras tocou."""
    heard: list[tuple[str, float, int]] = []

    def _fake_play(item: Any, _cancel: Any = None) -> None:
        heard.append((item.key, player._playback_volume(), int(player._apply_volume(np.ones(8, dtype=np.int16)).size)))

    setattr(player, "_play_item", _fake_play)
    for key, category in items:
        assert player.enqueue_tts(text=key, key=key, category=category)
    player.start()
    try:
        assert player.wait_until_idle(timeout=5.0)
    finally:
        player.stop()
    return heard


def test_mute_confirmation_is_heard_before_the_silence() -> None:
    """voz/volume-e-mudo: com volume zero nada toca, menos a primeira resposta ao piloto depois do pedido."""
    player = AudioPlayer(dry_run=True, volume=0.8)
    assert player.set_volume_pct(0) == 0
    player.allow_farewell(0.8)
    assert player.volume_pct == 0  # tela e arquivo ja veem zero

    heard = _volumes_heard(player, [("alerta", "pit"), ("resposta", "ai"), ("resposta_2", "ai"), ("alerta_2", "fuel")])
    assert heard == [("alerta", 0.0, 0), ("resposta", 0.8, 8), ("resposta_2", 0.0, 0), ("alerta_2", 0.0, 0)]
    assert player._playback_volume() == 0.0


def test_mute_confirmation_window_expires_and_is_cancelled_by_unmuting(monkeypatch: pytest.MonkeyPatch) -> None:
    """voz/volume-e-mudo: a confirmacao so vale por 10 s, e reativar o som volta ao ultimo volume, minimo 10%."""
    assert FAREWELL_WINDOW_SEC == 10.0
    player = AudioPlayer(dry_run=True, volume=0.8)
    player.set_volume_pct(0)
    player.allow_farewell()
    assert 9.0 < player._farewell_until - time.monotonic() <= 10.0
    player._farewell_until = time.monotonic() - 0.01  # passaram os 10 s
    assert _volumes_heard(player, [("resposta", "ai")]) == [("resposta", 0.0, 0)]

    for unmute in (lambda p: p.toggle_mute(), lambda p: p.set_volume_pct(40)):
        other = AudioPlayer(dry_run=True, volume=0.05)
        other.set_volume_pct(0)
        other.allow_farewell()
        restored = unmute(other)
        assert restored in (10, 40) and other._farewell_until == 0.0
        assert _volumes_heard(other, [("resposta", "ai")]) == [("resposta", restored / 100.0, 8)]


def test_asking_to_mute_arms_the_audible_confirmation(app: RaceEngineerApp) -> None:
    """voz/volume-e-mudo: o pedido de silenciar zera e salva o volume, e a confirmacao dele ainda e ouvida."""
    app.audio.set_volume_pct(80)
    resp = app.strategist.ask("silencia o áudio", app.latest_state, speak=True)
    assert "áudio silenciado" in resp.text
    assert app.audio.volume_pct == 0 and app.settings["audio"]["volume"] == 0
    assert app.audio._farewell_volume == pytest.approx(0.8)
    assert app.audio._farewell_until > time.monotonic()
    assert [(q[1], q[2]) for q in _queued(app)] == [(resp.text, "ai")]

    app.audio._farewell_until = 0.0
    assert app._apply_volume_action("set", 0) == 0  # ja estava mudo: nada a confirmar em voz alta
    assert app.audio._farewell_until == 0.0
    assert app._apply_volume_action("set", 30) == 30
    assert app.audio._farewell_until == 0.0


# --- sem IA -----------------------------------------------------------------------------------------


class _FailingAI:
    """Estrategista com um provedor que sempre falha e uma fila de audio de verdade, sem tocar."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, *, keys: bool = True, local_answer: str | None = None) -> None:
        monkeypatch.setattr(strategist_mod, "_has_gemini_sdk", lambda: False)
        self.audio = AudioPlayer(dry_run=True)
        self.calls = 0
        self.strat = RaceStrategist(
            audio_player=self.audio,
            pit_controller=PitController(MockTelemetryClient(), announce_confirmations=False),
            provider_priority=["groq"],
            provider_keys={"groq": GROQ} if keys else {},
        )
        monkeypatch.setattr(self.strat._openai_client, "chat_completion", self._fail)
        if local_answer is not None:
            monkeypatch.setattr(self.strat, "_local_fallback_with_history", lambda _q, _s: local_answer)

    def _fail(self, **_kw: Any) -> str:
        self.calls += 1
        raise RuntimeError("503 service unavailable")

    def ask(self, question: str = "vale a pena forçar agora?"):
        return self.strat.ask(question, RaceState(connected=True, is_on_track=True), speak=True)

    def queued(self) -> list[tuple[str, str]]:
        return [(i.key.rstrip("0123456789"), i.text or "") for i in sorted(self.audio._queue.queue)]


@pytest.mark.parametrize("keys", [True, False])
def test_without_ai_the_driver_hears_what_still_works(monkeypatch: pytest.MonkeyPatch, keys: bool) -> None:
    """ia/sem-ia-avisa-e-segue e projeto/funciona-sem-ia: com ou sem chave, nada de mandar abrir Configuracoes."""
    radio = _FailingAI(monkeypatch, keys=keys)
    resp = radio.ask()
    assert (radio.calls > 0) is keys
    assert resp.source == "local_fallback"
    assert resp.text in phrase_versions("ai_offline", "parceiro")
    assert "box e combustível" in resp.text.lower() and "Configurações" not in resp.text
    assert radio.queued() == [("ai_reply_", resp.text)]  # o aviso e a propria resposta: nao sai duas vezes


def test_every_local_fallback_text_avoids_the_settings_screen() -> None:
    """ia/sem-ia-avisa-e-segue: a resposta local sem assunto nunca manda o piloto a uma tela."""
    state = RaceState(connected=True, is_on_track=True)
    for _ in range(12):
        text = RaceStrategist._local_fallback("me conta uma piada", state)
        assert text in phrase_versions("ai_offline", PHRASE_BOOK.style)
        assert "Configurações" not in text and "chave" not in text.lower()


def test_provider_failure_is_told_before_the_local_answer_once_every_5_minutes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ia/sem-ia-avisa-e-segue: a falha dos provedores nao fica so no log; o aviso sai antes da resposta
    local e nao se repete por 5 minutos."""
    assert AI_OFFLINE_NOTICE_COOLDOWN_SEC == 300.0 and AI_OFFLINE_NOTICE_KEY == "feedback_ai_offline"
    answer = "Posição P3, volta 5, combustível para 4 voltas e 0 incidentes."
    radio = _FailingAI(monkeypatch, local_answer=answer)

    resp = radio.ask()
    assert resp.text == answer and radio.calls >= 1
    queued = radio.queued()
    assert [k for k, _ in queued] == ["feedback_ai_offline", "ai_reply_"]
    assert queued[0][1] in phrase_versions("ai_offline", "parceiro") and queued[1][1] == answer
    notice = radio.audio._queue.queue[0]
    assert (notice.category, notice.cooldown_sec) == ("ai", 300.0)

    for ago, expected in ((299.0, ["ai_reply_"]), (301.0, ["feedback_ai_offline", "ai_reply_"])):
        with radio.audio._lock:
            radio.audio._queue.queue.clear()
            radio.audio._pending_keys.clear()
            radio.audio._last_played_by_key["feedback_ai_offline"] = time.monotonic() - ago
        radio.ask()
        assert [k for k, _ in radio.queued()] == expected, ago


def test_no_key_and_local_answer_gives_no_ai_notice(monkeypatch: pytest.MonkeyPatch) -> None:
    """ia/sem-ia-avisa-e-segue: sem chave cadastrada nao houve falha; a resposta local sai sozinha."""
    radio = _FailingAI(monkeypatch, keys=False, local_answer="Posição P3, volta 5.")
    radio.ask()
    assert radio.queued() == [("ai_reply_", "Posição P3, volta 5.")]


# --- Auto-Fuel --------------------------------------------------------------------------------------


class _Race:
    """Corrida que precisa de `need` litros no box, com relogio do teste e fila de audio sem som."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, mode: str = "on_pit_entry", laps_remain: int = 10) -> None:
        self.now = 1000.0
        monkeypatch.setattr(af_mod.time, "monotonic", lambda: self.now)
        book = PhraseBook(rng=random.Random(5))
        for mod in (alerts_mod, player_mod):
            monkeypatch.setattr(mod, "PHRASE_BOOK", book)
        self.audio = AudioPlayer(dry_run=True)
        self.pit = PitController(MockTelemetryClient(), audio_player=self.audio, announce_confirmations=False)
        self.af = AutoFuelController(self.pit, AutoFuelConfig(enabled=True, trigger_mode=mode))
        self.laps_remain = laps_remain

    def tick(self, dt: float = 0.0, *, pit: bool = False, level: float = 10.0) -> float | None:
        self.now += dt
        marked = self.pit.history[-1].value if self.pit.history else 0  # o simulador mostra o que foi enviado
        state = RaceState(
            connected=True, is_on_track=True, session_type="Race", session_laps_remain=self.laps_remain,
            timing=TimingState(current_lap=5, last_lap_time_sec=90.0, best_lap_time_sec=90.0),
            fuel=FuelState(level_l=level, avg_per_lap_l=3.0, max_capacity_l=100.0),
            pit=PitState(on_pit_road=pit, pit_sv_flags=0x10 if marked else 0, pit_sv_fuel_l=float(marked)),
        )
        return self.af.evaluate(state)

    def said(self) -> list[tuple[str, str]]:
        return [(i.key, i.text or "") for i in sorted(self.audio._queue.queue)]


def test_auto_fuel_says_the_liters_on_pit_entry(monkeypatch: pytest.MonkeyPatch) -> None:
    """box/auto-fuel-fala-os-litros: na entrada do pit a fala traz os litros marcados."""
    race = _Race(monkeypatch)
    race.tick()
    assert race.said() == []
    liters = race.tick(5.0, pit=True)
    assert liters is not None and liters > 0
    amount = f"{int(liters)} litros"
    assert race.pit.history[-1].action == "fuel" and race.pit.history[-1].value == int(liters)
    assert race.said() == [("auto_fuel_set", race.said()[0][1])]
    text = race.said()[0][1]
    assert text in [v.format(litros=amount) for v in phrase_versions("auto_fuel_set", "parceiro")]
    assert amount in text and "Configuração de box confirmada" not in text


def test_auto_fuel_stays_quiet_in_continuous_mode_until_the_pit(monkeypatch: pytest.MonkeyPatch) -> None:
    """box/auto-fuel-fala-os-litros: no modo continuo, fora do pit, marca calado; entrando no pit, fala."""
    race = _Race(monkeypatch, mode="continuous")
    first = race.tick()
    assert first is not None and race.pit.history[-1].value == int(first)
    assert race.said() == []

    spoke = race.tick(5.0, pit=True, level=1.0)  # gastou: o valor sobe, e a entrada do pit fala
    assert spoke is not None and spoke > first
    assert [k for k, _ in race.said()] == ["auto_fuel_set"]
    assert f"{int(spoke)} litros" in race.said()[0][1]


def test_auto_fuel_with_enough_fuel_says_no_refuel_is_needed(monkeypatch: pytest.MonkeyPatch) -> None:
    """box/auto-fuel-fala-os-litros: valor zero desmarca o abastecimento e a fala diz que nao precisa."""
    race = _Race(monkeypatch)
    race.pit.set_fuel(0, announce=True, say_liters=True)
    assert race.pit.history[-1].action == "clear_fuel"
    key, text = race.said()[0]
    assert key == "auto_fuel_none" and text in phrase_versions("auto_fuel_none", "parceiro")
    assert "litro" not in text


def test_liters_are_spoken_in_singular_and_in_every_style(monkeypatch: pytest.MonkeyPatch) -> None:
    """box/auto-fuel-fala-os-litros e box/litros-inteiros-para-cima: "1 litro", e o estilo "serio" tambem diz."""
    race = _Race(monkeypatch)
    race.pit.set_fuel(0.4, announce=True, say_liters=True)
    assert race.pit.history[-1].value == 1 and "1 litro " in race.said()[0][1] + " "
    assert "1 litros" not in race.said()[0][1]

    serious = _Race(monkeypatch)
    alerts_mod.PHRASE_BOOK.style = "serio"
    serious.pit.set_fuel(42, announce=True, say_liters=True)
    assert serious.said() == [("auto_fuel_set", "Combustível automático no box: 42 litros.")]


def test_fuel_asked_by_the_driver_keeps_the_short_confirmation(monkeypatch: pytest.MonkeyPatch) -> None:
    """box/auto-fuel-fala-os-litros e box/confirmacao-curta: so o Auto-Fuel usa a fala com litros."""
    race = _Race(monkeypatch)
    race.pit.set_fuel(30, announce=True)
    assert [k for k, _ in race.said()] == ["pit_confirmed"]
    quiet = _Race(monkeypatch)
    quiet.pit.set_fuel(30, announce=False, say_liters=True)
    quiet.pit.set_fuel(30, say_liters=True)  # sem dizer nada: vale o padrao do controlador (calado)
    assert quiet.said() == []
