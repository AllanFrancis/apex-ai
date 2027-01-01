"""voz/tamanho-da-gravacao: o minimo de 0,2 s do Push-to-Talk conta so o audio captado depois do aperto."""
from __future__ import annotations

import threading
import time
import types

import numpy as np
import pytest

import src.audio.voice_listener as vl_mod
from src.audio.voice_listener import DISCARD_EMPTY, DISCARD_TOO_SHORT, WakeWordVoiceListener

RATE = 16000
BLOCK_SEC = 0.08  # bloco do laco de captura
BYTES_PER_SEC = RATE * 2
PRE_FULL = 10  # blocos antes do aperto que enchem o pre-buffer (ele guarda 10 e o PTT leva os 7 ultimos)
AMBIENT = 60  # som ambiente antes do aperto: nivel de 0,002, abaixo da sensibilidade
VOICE = 8000  # o que o microfone capta com o botao apertado


def _wait_for(cond, timeout: float = 3.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.005)
    return False


class _Mic:
    """Microfone de mentira com roteiro: aperta o PTT antes do bloco `press_at` e solta antes do `release_at`.

    Os blocos `press_at` .. `release_at - 1` sao os captados com o botao apertado.
    """

    def __init__(self, listener: WakeWordVoiceListener, press_at: int, release_at: int) -> None:
        self.listener = listener
        self.press_at = press_at
        self.release_at = release_at
        self.i = 0
        self.released = threading.Event()

    def start(self) -> None: ...

    def stop(self) -> None: ...

    def close(self) -> None: ...

    def read(self, n: int):
        i = self.i
        self.i += 1
        if i == self.press_at:
            self.listener.begin_ptt()
        if i == self.release_at:
            self.listener.end_ptt()
            self.released.set()
        if i > self.release_at:
            time.sleep(0.002)
        held = self.press_at <= i < self.release_at
        return np.full((n, 1), VOICE if held else AMBIENT, dtype=np.int16), False


def _press(
    monkeypatch: pytest.MonkeyPatch,
    *,
    pre_blocks: int,
    held_blocks: int,
    transcript: str = "box nesta volta",
    mode: str = "ptt",
) -> types.SimpleNamespace:
    """Um aperto do PTT na escuta real, do microfone de mentira ate a transcricao de mentira."""
    sent: list[bytes] = []
    commands: list[str] = []
    feedback: list[str] = []

    def on_feedback(reason: str, _heard: str) -> str:
        feedback.append(reason)
        return "Não peguei, repete?"

    listener = WakeWordVoiceListener(
        mode=mode,
        stt_provider="google",
        on_command=commands.append,
        on_feedback=on_feedback,
        should_listen=lambda: True,
    )
    listener._silero_vad = types.SimpleNamespace(is_available=False, reset=lambda: None)

    def transcribe(utterance: bytes) -> tuple[str, str]:
        sent.append(utterance)
        return transcript, "fake"

    monkeypatch.setattr(listener, "transcribe", transcribe)
    mic = _Mic(listener, press_at=pre_blocks, release_at=pre_blocks + held_blocks)
    monkeypatch.setattr(vl_mod, "sd", types.SimpleNamespace(InputStream=lambda **_kw: mic))
    try:
        assert listener.start()
        assert mic.released.wait(3.0)
        if listener._audio_queue.qsize() or sent:
            # a gravacao foi para a transcricao: espera ela terminar de ser tratada
            assert _wait_for(lambda: bool(commands) or bool(feedback))
    finally:
        listener.stop()  # a fila e esvaziada antes de a thread de transcricao sair
    return types.SimpleNamespace(
        sent_sec=[round(len(u) / BYTES_PER_SEC, 2) for u in sent],
        sent=sent,
        commands=commands,
        feedback=feedback,
        discard=listener.last_discard,
    )


def _levels(utterance: bytes) -> list[int]:
    """O valor de cada bloco da gravacao, na ordem."""
    pcm = np.frombuffer(utterance, dtype=np.int16)
    block = int(RATE * BLOCK_SEC)
    return [int(pcm[i]) for i in range(0, len(pcm), block)]


# --- voz/tamanho-da-gravacao -------------------------------------------------------------------


def test_toque_de_50_ms_com_pre_buffer_cheio_nao_vai_a_transcricao(monkeypatch: pytest.MonkeyPatch) -> None:
    """voz/tamanho-da-gravacao: um toque de 50 ms cabe num bloco de 0,08 s; com os 0,56 s anteriores dava 0,64 s."""
    r = _press(monkeypatch, pre_blocks=PRE_FULL, held_blocks=1)
    assert r.sent_sec == []  # nada foi transcrito
    assert r.commands == []
    assert r.feedback == []  # voz/retorno-quando-nao-entende: toque curto nao ganha "Nao peguei, repete?"
    assert r.discard is not None and r.discard["reason"] == DISCARD_TOO_SHORT == "audio_curto"
    assert r.discard["heard"] == ""


def test_aperto_solto_antes_de_qualquer_bloco_e_descartado(monkeypatch: pytest.MonkeyPatch) -> None:
    """voz/tamanho-da-gravacao: aperto e soltura entre duas leituras do microfone nao gravam nada."""
    r = _press(monkeypatch, pre_blocks=PRE_FULL, held_blocks=0)
    assert r.sent_sec == [] and r.commands == [] and r.feedback == []
    assert r.discard is not None and r.discard["reason"] == DISCARD_TOO_SHORT


@pytest.mark.parametrize("pre_blocks", [0, 3, PRE_FULL])
def test_dois_blocos_apertados_ficam_abaixo_de_0_2_s_com_qualquer_pre_buffer(
    monkeypatch: pytest.MonkeyPatch, pre_blocks: int
) -> None:
    """voz/tamanho-da-gravacao: 0,16 s depois do aperto e menos que 0,2 s, tenha o pre-buffer 0, 0,24 ou 0,56 s."""
    r = _press(monkeypatch, pre_blocks=pre_blocks, held_blocks=2)
    assert r.sent_sec == [] and r.commands == [] and r.feedback == []
    assert r.discard is not None and r.discard["reason"] == DISCARD_TOO_SHORT


def test_aperto_de_0_24_s_com_fala_e_aceito_e_leva_o_pre_buffer(monkeypatch: pytest.MonkeyPatch) -> None:
    """voz/tamanho-da-gravacao: passou de 0,2 s apertado, a gravacao vai inteira, com os 0,56 s anteriores na frente."""
    r = _press(monkeypatch, pre_blocks=PRE_FULL, held_blocks=3)
    assert r.sent_sec == [0.8]  # 0,56 s de antes + 0,24 s apertado
    assert _levels(r.sent[0]) == [AMBIENT] * 7 + [VOICE] * 3  # o comeco da fala nao e cortado
    assert r.commands == ["box nesta volta"]  # voz/ptt-dispensa-chamada: a frase inteira e o comando
    assert r.feedback == []
    assert r.discard is None


@pytest.mark.parametrize(("pre_blocks", "total_sec"), [(0, 0.24), (3, 0.48)])
def test_aperto_aceito_com_pre_buffer_vazio_ou_parcial(
    monkeypatch: pytest.MonkeyPatch, pre_blocks: int, total_sec: float
) -> None:
    """voz/tamanho-da-gravacao: o pre-buffer e o que houver, ate 0,56 s; sem ele, os 0,24 s apertados bastam."""
    r = _press(monkeypatch, pre_blocks=pre_blocks, held_blocks=3)
    assert r.sent_sec == [total_sec]
    assert _levels(r.sent[0]) == [AMBIENT] * pre_blocks + [VOICE] * 3
    assert r.commands == ["box nesta volta"]


def test_aperto_aceito_no_modo_both_leva_o_pre_buffer(monkeypatch: pytest.MonkeyPatch) -> None:
    """voz/tamanho-da-gravacao: com palavra de chamada e PTT juntos o minimo e o mesmo."""
    curto = _press(monkeypatch, pre_blocks=PRE_FULL, held_blocks=1, mode="both")
    assert curto.sent_sec == [] and curto.feedback == []
    assert curto.discard is not None and curto.discard["reason"] == DISCARD_TOO_SHORT
    longo = _press(monkeypatch, pre_blocks=PRE_FULL, held_blocks=3, mode="both")
    assert longo.sent_sec == [0.8]
    assert longo.commands == ["box nesta volta"]


def test_gravacao_aceita_que_volta_vazia_ganha_o_nao_peguei(monkeypatch: pytest.MonkeyPatch) -> None:
    """voz/retorno-quando-nao-entende: a fala so sai para a gravacao que foi a transcricao e voltou vazia."""
    r = _press(monkeypatch, pre_blocks=PRE_FULL, held_blocks=3, transcript="")
    assert r.sent_sec == [0.8]
    assert r.commands == []
    assert r.feedback == ["not_understood"]
    assert r.discard is not None and r.discard["reason"] == DISCARD_EMPTY


@pytest.mark.parametrize(
    ("held_bytes", "accepted"),
    [(6398, False), (6400, True)],  # 0,19994 s e 0,2 s exatos a 16 kHz, 16 bits
)
def test_limite_exato_de_0_2_s_conta_so_o_que_veio_depois_do_aperto(held_bytes: int, accepted: bool) -> None:
    """voz/tamanho-da-gravacao: os dois lados do limite, com 0,56 s de pre-buffer na frente em ambos."""
    listener = WakeWordVoiceListener(mode="ptt", stt_provider="google")
    pre = b"\x01\x00" * int(RATE * 0.56)
    with listener._ptt_lock:
        listener._ptt_active = True
        listener._ptt_chunks = [pre, b"\x02\x00" * (held_bytes // 2)]
        listener._ptt_pre_bytes = len(pre)
    listener.end_ptt()
    if accepted:
        item = listener._audio_queue.get_nowait()
        assert len(item[0]) == len(pre) + held_bytes and item[1] is True
        assert listener.last_discard is None
    else:
        assert listener._audio_queue.empty()
        assert listener.last_discard is not None and listener.last_discard["reason"] == DISCARD_TOO_SHORT


def test_segundo_aperto_nao_herda_o_pre_buffer_do_primeiro(monkeypatch: pytest.MonkeyPatch) -> None:
    """voz/tamanho-da-gravacao: a conta do que veio antes do aperto recomeca a cada aperto."""
    listener = WakeWordVoiceListener(mode="ptt", stt_provider="google")
    monkeypatch.setattr(type(listener), "is_running", property(lambda _self: True))
    listener._ptt_pre_bytes = 99999  # sobra de um aperto anterior que foi cancelado no meio
    listener.begin_ptt()
    with listener._ptt_lock:
        listener._ptt_chunks = [b"\x02\x00" * 3200]  # 0,2 s captados, sem pre-buffer
    listener.end_ptt()
    assert len(listener._audio_queue.get_nowait()[0]) == 6400
