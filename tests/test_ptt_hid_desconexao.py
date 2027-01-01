"""Push-to-Talk por HID: dispositivo removido, limite de 12 s, duas button boxes iguais, atalho entre origens e captura."""
from __future__ import annotations

import os
import threading
import time
import types

import numpy as np
import pytest

from src.audio import voice_listener as vl_mod
from src.audio.voice_listener import DISCARD_TOO_SHORT, WakeWordVoiceListener
from src.input import ptt
from src.input.ptt import PttInput, PushToTalkMonitor, _RawHidReader, capture_ptt_binding_paused

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

DEV = "346e:0002"
BOX_A = 0x10041  # dois hDevice do mesmo vid:pid: duas button boxes iguais ou duas colecoes do mesmo aparelho
BOX_B = 0x20043
BLOCK_BYTES = int(16000 * 0.08) * 2  # um bloco de 0,08 s do laco de captura, em int16
BLOCKS_12S = 150


def _wait_for(cond, timeout: float = 3.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.005)
    return bool(cond())


class _Recorder:
    """Leitor HID de verdade, sem janela: as mensagens do Raw Input entram pelos metodos de tratamento."""

    def __init__(self) -> None:
        self.buttons: list[tuple[str, frozenset[int]]] = []
        self.povs: list[tuple[str, str | None]] = []
        self.reader = _RawHidReader(
            on_change=lambda dev, btns: self.buttons.append((dev, btns)),
            on_pov_change=lambda dev, pov: self.povs.append((dev, pov)),
        )


class _ReaderSemJanela(_RawHidReader):
    """O leitor do monitor, sem abrir janela nem registrar Raw Input."""

    last: "_ReaderSemJanela | None" = None

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._alive = False
        _ReaderSemJanela.last = self

    @property
    def is_running(self) -> bool:
        return self._alive

    def start(self) -> bool:
        self._alive = True
        return True

    def stop(self) -> None:
        self._alive = False


@pytest.fixture
def hid_monitor(monkeypatch: pytest.MonkeyPatch):
    """Monitor com atalho num botao HID; devolve o monitor, o leitor dele e os avisos de aperto e soltura."""
    monkeypatch.setattr(ptt, "_RawHidReader", _ReaderSemJanela)
    started: list[PushToTalkMonitor] = []

    def make(binding: str = f"hid:{DEV}:btn:48", on_press=None, on_release=None):
        events: list[str] = []
        mon = PushToTalkMonitor(
            binding=binding,
            on_press=on_press or (lambda: events.append("down")),
            on_release=on_release or (lambda: events.append("up")),
        )
        assert mon.start() is True
        started.append(mon)
        reader = _ReaderSemJanela.last
        assert reader is not None
        return mon, reader, events

    yield make
    for mon in started:
        mon.stop()


class _Mic:
    """Microfone falso que so entrega os blocos liberados pelo teste."""

    sem = threading.Semaphore(0)
    free = False
    reads = 0

    def __init__(self, **_kw) -> None: ...
    def start(self) -> None: ...
    def stop(self) -> None: ...
    def close(self) -> None: ...

    def read(self, n: int):
        _Mic.reads += 1
        while not _Mic.free and not _Mic.sem.acquire(timeout=0.02):
            pass
        if _Mic.free:
            time.sleep(0.002)
        return np.zeros((n, 1), dtype=np.int16), False


def _feed(blocks: int) -> None:
    """Entrega `blocks` blocos a escuta e espera ela voltar a pedir o proximo (todos ja tratados)."""
    target = _Mic.reads + blocks
    for _ in range(blocks):
        _Mic.sem.release()
    assert _wait_for(lambda: _Mic.reads >= target)


@pytest.fixture
def listen(monkeypatch: pytest.MonkeyPatch):
    """Escuta em modo Push-to-Talk com microfone falso e transcricao fixa."""
    monkeypatch.setattr(vl_mod, "sd", types.SimpleNamespace(InputStream=_Mic))
    _Mic.sem, _Mic.free, _Mic.reads = threading.Semaphore(0), False, 0
    out = types.SimpleNamespace(commands=[], feedback=[], heard=[])

    def transcribe(utterance: bytes) -> tuple[str, str]:
        out.heard.append(len(utterance))
        return "box agora", "falso"

    listener = WakeWordVoiceListener(
        mode="ptt",
        stt_provider="google",
        mic_device=1,
        on_command=out.commands.append,
        on_feedback=lambda reason, heard: out.feedback.append((reason, heard)),
    )
    monkeypatch.setattr(listener, "transcribe", transcribe)
    assert listener.start()
    assert _wait_for(lambda: _Mic.reads == 1)  # parada no primeiro bloco, sem nada no pre-buffer
    out.listener = listener
    yield out
    _Mic.free = True
    listener.stop()


# --- voz/ptt-hid-dispositivo-removido -----------------------------------------------------------------------------


def test_registro_do_raw_input_pede_aviso_de_chegada_e_remocao() -> None:
    """voz/ptt-hid-dispositivo-removido: valores do winuser.h (RAWINPUTDEVICE e WM_INPUT_DEVICE_CHANGE)."""
    assert ptt._RIDEV_INPUTSINK == 0x00000100 and ptt._RIDEV_DEVNOTIFY == 0x00002000
    assert ptt._RAW_INPUT_FLAGS == 0x00002100
    assert ptt._WM_INPUT_DEVICE_CHANGE == 0x00FE
    assert (ptt._GIDC_ARRIVAL, ptt._GIDC_REMOVAL) == (1, 2)


def test_remocao_com_botao_apertado_limpa_botoes_e_dpad() -> None:
    """voz/ptt-hid-dispositivo-removido"""
    rec = _Recorder()
    rec.reader._set_buttons(DEV, frozenset({5, 48}), BOX_A)
    rec.reader._set_pov(DEV, "up", BOX_A)

    rec.reader._handle_device_change(ptt._GIDC_ARRIVAL, BOX_A)  # chegada nao solta nada
    rec.reader._handle_device_change(ptt._GIDC_REMOVAL, 0x999)  # outro dispositivo saiu
    assert rec.reader.get_all_pressed() == {DEV: frozenset({5, 48})}
    assert rec.reader.get_all_povs() == {DEV: "up"}

    rec.reader._handle_device_change(ptt._GIDC_REMOVAL, BOX_A)
    assert rec.reader.get_all_pressed() == {DEV: frozenset()}
    assert rec.reader.get_all_povs() == {DEV: None}
    assert rec.buttons == [(DEV, frozenset({5, 48})), (DEV, frozenset())]
    assert rec.povs == [(DEV, "up"), (DEV, None)]

    rec.reader._handle_device_change(ptt._GIDC_REMOVAL, BOX_A)  # aviso repetido nao avisa de novo
    assert len(rec.buttons) == 2 and len(rec.povs) == 2


def test_remocao_chega_com_o_handle_como_lparam_negativo() -> None:
    """voz/ptt-hid-dispositivo-removido: o WM_INPUT traz o HANDLE sem sinal e o lParam da janela vem com sinal."""
    rec = _Recorder()
    high = 0xFFFFFFFF80000010
    rec.reader._set_buttons(DEV, frozenset({1}), high)
    rec.reader._handle_device_change(ptt._GIDC_REMOVAL, high - (1 << 64))
    assert rec.reader.get_all_pressed() == {DEV: frozenset()}


def test_remocao_solta_o_ptt_e_reconexao_so_vale_com_aperto_novo(hid_monitor) -> None:
    """voz/ptt-hid-dispositivo-removido"""
    mon, reader, events = hid_monitor()
    reader._set_buttons(DEV, frozenset({48}), BOX_A)
    assert events == ["down"] and mon.is_held

    reader._handle_device_change(ptt._GIDC_REMOVAL, BOX_A)
    assert events == ["down", "up"] and not mon.is_held

    novo = 0x30055  # reconectado: o Windows da outro handle
    reader._handle_device_change(ptt._GIDC_ARRIVAL, novo)
    reader._set_buttons(DEV, frozenset(), novo)
    reader._set_buttons(DEV, frozenset({2}), novo)
    assert events == ["down", "up"] and not mon.is_held
    reader._set_buttons(DEV, frozenset({48}), novo)
    assert events == ["down", "up", "down"] and mon.is_held


def test_remocao_solta_atalho_no_dpad(hid_monitor) -> None:
    """voz/ptt-hid-dispositivo-removido"""
    mon, reader, events = hid_monitor(binding=f"hid:{DEV}:pov:up")
    reader._set_pov(DEV, "up", BOX_A)
    assert events == ["down"]
    reader._handle_device_change(ptt._GIDC_REMOVAL, BOX_A)
    assert events == ["down", "up"] and not mon.is_held


def test_remocao_no_meio_da_fala_transcreve_o_que_foi_dito_sem_fala_de_erro(hid_monitor, listen) -> None:
    """voz/ptt-hid-dispositivo-removido: o fim e o mesmo de soltar o botao."""
    listener = listen.listener
    mon, reader, _events = hid_monitor(on_press=listener.begin_ptt, on_release=listener.end_ptt)
    reader._set_buttons(DEV, frozenset({48}), BOX_A)
    assert listener.is_ptt_active
    _feed(3)  # 0,24 s: acima do minimo de 0,2 s

    reader._handle_device_change(ptt._GIDC_REMOVAL, BOX_A)
    assert not listener.is_ptt_active and not mon.is_held
    assert _wait_for(lambda: listen.commands == ["box agora"])
    assert listen.heard == [3 * BLOCK_BYTES]
    assert listen.feedback == [] and listener.last_discard is None


def test_remocao_com_audio_curto_descarta_como_toque_curto(hid_monitor, listen) -> None:
    """voz/ptt-hid-dispositivo-removido + voz/tamanho-da-gravacao: menos de 0,2 s nao vira comando."""
    listener = listen.listener
    _mon, reader, _events = hid_monitor(on_press=listener.begin_ptt, on_release=listener.end_ptt)
    reader._set_buttons(DEV, frozenset({48}), BOX_A)
    _feed(2)  # 0,16 s

    reader._handle_device_change(ptt._GIDC_REMOVAL, BOX_A)
    assert not listener.is_ptt_active
    assert (listener.last_discard or {}).get("reason") == DISCARD_TOO_SHORT
    assert listen.heard == [] and listen.commands == [] and listen.feedback == []


# --- voz/tamanho-da-gravacao --------------------------------------------------------------------------------------


def test_ptt_termina_sozinho_aos_12_segundos_e_so_recomeca_em_aperto_novo(listen) -> None:
    """voz/tamanho-da-gravacao: botao preso (ou volante que sumiu sem aviso) nao grava alem de 12 s."""
    listener = listen.listener
    listener.begin_ptt()
    _feed(BLOCKS_12S - 1)
    assert listener.is_ptt_active and listen.heard == []  # 11,92 s: segue gravando

    _feed(1)
    assert not listener.is_ptt_active
    assert _wait_for(lambda: listen.commands == ["box agora"])
    assert listen.heard == [BLOCKS_12S * BLOCK_BYTES]

    _feed(20)  # botao ainda apertado: nada novo e gravado
    assert not listener.is_ptt_active and listen.heard == [BLOCKS_12S * BLOCK_BYTES]
    listener.end_ptt()  # a soltura que chega depois nao descarta nem envia nada
    assert listener.last_discard is None and listen.feedback == []

    listener.begin_ptt()  # aperto novo
    assert listener.is_ptt_active
    _feed(4)
    listener.end_ptt()
    assert _wait_for(lambda: len(listen.commands) == 2)


# --- voz/ptt-hid-estado-por-dispositivo ---------------------------------------------------------------------------


def test_duas_button_boxes_iguais_nao_se_sobrescrevem() -> None:
    """voz/ptt-hid-estado-por-dispositivo"""
    rec = _Recorder()
    assert rec.reader._set_buttons(DEV, frozenset({3}), BOX_A) is True
    assert rec.reader._set_buttons(DEV, frozenset(), BOX_B) is False  # a outra caixa, sem nada apertado
    assert rec.reader.get_pressed(DEV) == frozenset({3})

    assert rec.reader._set_buttons(DEV, frozenset({7}), BOX_B) is True
    assert rec.reader.get_pressed(DEV) == frozenset({3, 7})
    assert rec.reader._set_buttons(DEV, frozenset(), BOX_A) is True
    assert rec.reader.get_pressed(DEV) == frozenset({7})
    # voz/ptt-hid-leitura-que-falha: leitura que falhou numa caixa nao solta o botao dela
    assert rec.reader._set_buttons(DEV, None, BOX_B) is False
    assert rec.reader.get_pressed(DEV) == frozenset({7})
    assert rec.buttons == [(DEV, frozenset({3})), (DEV, frozenset({3, 7})), (DEV, frozenset({7}))]

    rec.reader._set_buttons("0eb7:0001", frozenset({7}), 0x40001)  # outro modelo nao entra na uniao
    assert rec.reader.get_all_pressed() == {DEV: frozenset({7}), "0eb7:0001": frozenset({7})}


def test_mesmo_botao_nas_duas_caixas_so_solta_quando_as_duas_soltam(hid_monitor) -> None:
    """voz/ptt-hid-estado-por-dispositivo"""
    mon, reader, events = hid_monitor()
    reader._set_buttons(DEV, frozenset({48}), BOX_A)
    reader._set_buttons(DEV, frozenset(), BOX_B)  # relatorio da caixa gemea nao solta o PTT
    reader._set_buttons(DEV, frozenset({1}), BOX_B)
    assert events == ["down"] and mon.is_held

    reader._set_buttons(DEV, frozenset({48}), BOX_B)
    reader._set_buttons(DEV, frozenset(), BOX_A)
    assert events == ["down"] and mon.is_held
    reader._handle_device_change(ptt._GIDC_REMOVAL, BOX_B)  # a que segurava o botao saiu
    assert events == ["down", "up"] and not mon.is_held


def test_dpad_de_uma_colecao_nao_e_apagado_pela_outra() -> None:
    """voz/ptt-hid-estado-por-dispositivo"""
    rec = _Recorder()
    rec.reader._set_pov(DEV, "up", BOX_A)
    rec.reader._set_pov(DEV, None, BOX_B)
    assert rec.reader.get_all_povs() == {DEV: "up"}
    rec.reader._set_pov(DEV, "left", BOX_B)  # vale a direcao de quem mexeu por ultimo
    assert rec.reader.get_all_povs() == {DEV: "left"}
    rec.reader._set_pov(DEV, None, BOX_B)
    assert rec.reader.get_all_povs() == {DEV: "up"}
    rec.reader._set_pov(DEV, None, BOX_A)
    assert rec.reader.get_all_povs() == {DEV: None}
    assert rec.povs == [(DEV, "up"), (DEV, "left"), (DEV, "up"), (DEV, None)]


# --- voz/atalho-combinado -----------------------------------------------------------------------------------------


def test_soltura_de_outra_origem_espera_o_aviso_de_aperto_terminar() -> None:
    """voz/atalho-combinado: tecla + botao HID; o aviso de fim nao passa na frente do de comeco."""
    key = PttInput("key", 0, "f8")
    btn = PttInput("hid_btn", DEV, 48)
    events: list[str] = []
    in_press = threading.Event()
    gate = threading.Event()

    def on_press() -> None:
        in_press.set()
        gate.wait(5.0)  # a thread do HID ainda esta avisando o aperto
        events.append("down")

    mon = PushToTalkMonitor(binding=None, on_press=on_press, on_release=lambda: events.append("up"))
    mon._required = frozenset((key, btn))
    mon._set_input_state(key, True)

    hid_thread = threading.Thread(target=lambda: mon._set_input_state(btn, True))
    hid_thread.start()
    assert in_press.wait(3.0)
    kb_thread = threading.Thread(target=lambda: mon._set_input_state(key, False))  # a tecla solta nesse meio
    kb_thread.start()
    kb_thread.join(0.3)
    solta_adiantada = list(events)

    gate.set()
    hid_thread.join(3.0)
    kb_thread.join(3.0)
    assert solta_adiantada == []
    assert events == ["down", "up"]
    assert not mon.is_held


def test_callback_que_para_o_monitor_nao_trava() -> None:
    """voz/atalho-combinado: o lock de despacho e reentrante."""
    events: list[str] = []
    btn = PttInput("hid_btn", DEV, 48)
    mon = PushToTalkMonitor(binding=None, on_release=lambda: events.append("up"))
    mon._on_press = lambda: (events.append("down"), mon.stop())
    mon._required = frozenset((btn,))

    worker = threading.Thread(target=lambda: mon._set_input_state(btn, True), daemon=True)
    worker.start()
    worker.join(3.0)
    assert not worker.is_alive()
    assert events == ["down", "up"] and not mon.is_held


# --- voz/captura-pausa-o-monitor ----------------------------------------------------------------------------------


class _FakeMonitor:
    def __init__(self, running: bool = True, binding: str | None = "hid:346e:0002:btn:48") -> None:
        self.running = running
        self.binding = binding
        self.calls: list[str] = []
        self.restarted = threading.Event()

    @property
    def is_running(self) -> bool:
        return self.running

    def stop(self) -> None:
        self.calls.append("stop")
        self.running = False

    def start(self) -> bool:
        self.calls.append("start")
        self.running = True
        self.restarted.set()
        return True


def _fake_capture(monkeypatch: pytest.MonkeyPatch, mon: _FakeMonitor, result="key:f8", during=None):
    seen: dict[str, object] = {}

    def capture(timeout_sec: float = 10.0, on_progress=None):
        mon.calls.append("capture")
        seen.update(running=mon.running, timeout=timeout_sec, on_progress=on_progress)
        if during is not None:
            during()
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(ptt, "capture_next_ptt_binding", capture)
    return seen


def test_captura_para_o_monitor_e_religa_depois(monkeypatch: pytest.MonkeyPatch) -> None:
    """voz/captura-pausa-o-monitor"""
    mon = _FakeMonitor()

    def progress(_partial: str) -> None: ...

    seen = _fake_capture(monkeypatch, mon)
    assert capture_ptt_binding_paused(mon, timeout_sec=7.0, on_progress=progress) == "key:f8"
    assert mon.calls == ["stop", "capture", "start"]
    assert seen == {"running": False, "timeout": 7.0, "on_progress": progress}


@pytest.mark.parametrize("result", [None, RuntimeError("falhou")])
def test_captura_cancelada_ou_com_erro_tambem_religa(monkeypatch: pytest.MonkeyPatch, result) -> None:
    """voz/captura-pausa-o-monitor"""
    mon = _FakeMonitor()
    _fake_capture(monkeypatch, mon, result=result)
    if result is None:
        assert capture_ptt_binding_paused(mon) is None
    else:
        with pytest.raises(RuntimeError):
            capture_ptt_binding_paused(mon)
    assert mon.calls == ["stop", "capture", "start"] and mon.is_running


def test_captura_nao_liga_monitor_que_estava_desligado_nem_sem_atalho(monkeypatch: pytest.MonkeyPatch) -> None:
    """voz/captura-pausa-o-monitor"""
    parado = _FakeMonitor(running=False)
    _fake_capture(monkeypatch, parado)
    assert capture_ptt_binding_paused(parado) == "key:f8"
    assert parado.calls == ["capture"] and not parado.is_running

    sem_atalho = _FakeMonitor()
    _fake_capture(monkeypatch, sem_atalho, during=lambda: setattr(sem_atalho, "binding", None))
    capture_ptt_binding_paused(sem_atalho)
    assert sem_atalho.calls == ["stop", "capture"] and not sem_atalho.is_running

    religado = _FakeMonitor()  # as Configuracoes religaram o monitor durante a captura
    _fake_capture(monkeypatch, religado, during=lambda: setattr(religado, "running", True))
    capture_ptt_binding_paused(religado)
    assert religado.calls == ["stop", "capture"] and religado.is_running

    _fake_capture(monkeypatch, _FakeMonitor())
    assert capture_ptt_binding_paused(None) == "key:f8"  # sem monitor, so captura


def test_interface_antiga_pausa_o_monitor_ao_capturar(monkeypatch: pytest.MonkeyPatch) -> None:
    """voz/captura-pausa-o-monitor: o dialogo Qt para o monitor do app e o religa ao fim da captura."""
    from PySide6.QtWidgets import QApplication

    from src.audio.player import AudioPlayer
    from src.ui.desktop.settings_dialog import LEGACY_OVERLAY_LABELS, SettingsDialog
    from test_configuracoes_organizadas import _FakeApp, _old_cfg

    QApplication.instance() or QApplication([])
    monkeypatch.setattr(WakeWordVoiceListener, "list_input_devices", staticmethod(lambda: []))
    monkeypatch.setattr(AudioPlayer, "list_output_devices", staticmethod(lambda: []))
    cfg = _old_cfg()
    cfg["overlays"].update({oid: {"enabled": False} for oid, _label in LEGACY_OVERLAY_LABELS})
    fake_app = _FakeApp(cfg)
    fake_app.ptt = _FakeMonitor()
    seen = _fake_capture(monkeypatch, fake_app.ptt)

    dlg = SettingsDialog(fake_app)
    dlg._start_ptt_capture()
    assert fake_app.ptt.restarted.wait(3.0)
    assert fake_app.ptt.calls == ["stop", "capture", "start"]
    assert seen["running"] is False and seen["timeout"] == 10.0 and callable(seen["on_progress"])


def test_interface_nova_pausa_o_monitor_ao_capturar(monkeypatch: pytest.MonkeyPatch) -> None:
    """voz/captura-pausa-o-monitor: a rota /api/ptt/capture usa a mesma pausa."""
    import asyncio
    import json

    from src.ui import web_bridge

    mon = _FakeMonitor()
    _fake_capture(monkeypatch, mon)
    monkeypatch.setattr(web_bridge, "list_ptt_controllers", lambda: [])
    bridge = types.SimpleNamespace(app=types.SimpleNamespace(ptt=mon))

    response = asyncio.run(web_bridge.WebUIBridge._handle_ptt_capture(bridge, None))
    body = json.loads(response.body)
    assert body["ok"] is True and body["binding"] == "key:f8"
    assert mon.calls == ["stop", "capture", "start"] and mon.is_running
