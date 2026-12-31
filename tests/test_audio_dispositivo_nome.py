"""Microfone e saida guardados pelo nome do dispositivo, e a fala DirectSound que sempre pode ser cortada.

Nada aqui abre audio de verdade: a lista de dispositivos e os streams sao falsos.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
import shutil
import subprocess
import threading
import time
import types
from typing import Any

import numpy as np
import pytest
import yaml

from src.audio import devices as devices_mod
from src.audio import player as player_mod
from src.audio import voice_listener as vl_mod
from src.audio.devices import canonical_name, list_devices, migrate_saved_device, resolve_device_index
from src.audio.player import AudioPlayer
from src.audio.voice_listener import WakeWordVoiceListener
from src.main import RaceEngineerApp, _check_settings_patch
from src.telemetry.monitor import load_settings

ROOT = Path(__file__).resolve().parents[1]
RATE = 24000

FULL_MIC = "Microfone (HyperX Cloud Alpha Wireless)"
FULL_OUT = "Fones de ouvido (HyperX Cloud Alpha Wireless)"
MME_MIC = FULL_MIC[:31]
MME_OUT = FULL_OUT[:31]
SPEAKERS = "Alto-falantes (Realtek)"
KS_OUT = "Speakers (Realtek HD Audio output)"
HOSTAPIS = [{"name": "MME"}, {"name": "Windows DirectSound"}, {"name": "Windows WASAPI"}, {"name": "Windows WDM-KS"}]


def _dev(name: str, hostapi: int, *, ins: int = 0, outs: int = 0) -> dict[str, Any]:
    return {
        "name": name,
        "hostapi": hostapi,
        "max_input_channels": ins,
        "max_output_channels": outs,
        "default_samplerate": 48000.0,
    }


def _windows_devices() -> list[dict[str, Any]]:
    """O mesmo aparelho aparece uma vez por host API; no MME, com o nome cortado em 31 caracteres."""
    return [
        _dev(MME_MIC, 0, ins=2),  # 0
        _dev(MME_OUT, 0, outs=2),  # 1
        _dev(SPEAKERS, 0, outs=2),  # 2
        _dev(FULL_MIC, 1, ins=2),  # 3
        _dev(FULL_OUT, 1, outs=2),  # 4
        _dev(SPEAKERS, 1, outs=2),  # 5
        _dev(FULL_OUT, 2, outs=2),  # 6
        _dev(FULL_MIC, 2, ins=2),  # 7
        _dev(KS_OUT, 3, outs=2),  # 8
    ]


class _PortAudioError(Exception):
    pass


class _CallbackStop(Exception):
    pass


class _CallbackAbort(Exception):
    pass


def _fake_sd(devices: list[dict[str, Any]] | None = None, hostapis: list[dict[str, Any]] | None = None, **extra: Any):
    devs = _windows_devices() if devices is None else devices
    apis = HOSTAPIS if hostapis is None else hostapis

    def query_devices(device: Any = None, kind: Any = None) -> Any:
        return list(devs) if device is None else devs[device]

    def query_hostapis(index: Any = None) -> Any:
        return tuple(apis) if index is None else apis[index]

    return types.SimpleNamespace(
        PortAudioError=_PortAudioError,
        CallbackStop=_CallbackStop,
        CallbackAbort=_CallbackAbort,
        query_devices=query_devices,
        query_hostapis=query_hostapis,
        check_output_settings=lambda **_kw: None,
        devices=devs,
        **extra,
    )


def _wait_for(cond, timeout: float = 3.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.01)
    return False


def _tone(n: int = 480) -> np.ndarray:
    return np.full(n, 1000, dtype=np.int16)


@pytest.fixture
def default_out(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """Cada reproducao entregue ao som padrao do Windows, em amostras."""
    log: list[int] = []
    monkeypatch.setattr(player_mod, "winsound", object())
    monkeypatch.setattr(AudioPlayer, "_play_winsound", lambda self, audio, **_kw: log.append(len(audio)))
    return log


# ---------------------------------------------------------------- lista e nome -> indice


def test_list_shows_one_host_api_and_one_entry_per_name(monkeypatch) -> None:
    """voz/dispositivo-pelo-nome: a lista e a do MME, um item por nome, so com nome e taxa."""
    sd = _fake_sd(_windows_devices() + [_dev(SPEAKERS, 0, outs=2)])  # o mesmo nome duas vezes no MME
    monkeypatch.setattr(player_mod, "sd", sd)
    monkeypatch.setattr(vl_mod, "sd", sd)
    assert AudioPlayer.list_output_devices() == [
        {"name": MME_OUT, "default_samplerate": 48000.0},
        {"name": SPEAKERS, "default_samplerate": 48000.0},
    ]
    assert WakeWordVoiceListener.list_input_devices() == [{"name": MME_MIC, "default_samplerate": 48000.0}]
    assert len(MME_OUT) == 31 and len(MME_MIC) == 31


def test_list_falls_to_the_next_host_api_and_survives_a_broken_backend() -> None:
    """voz/dispositivo-pelo-nome: sem MME vale a proxima da ordem; sem sounddevice ou com erro, lista vazia."""
    no_mme = [d for d in _windows_devices() if d["hostapi"] != 0]
    assert [d["name"] for d in list_devices(_fake_sd(no_mme), "output")] == [FULL_OUT, SPEAKERS]
    # MME so com saida: o microfone vem da host API seguinte que tiver entrada
    only_out = [d for d in _windows_devices() if not (d["hostapi"] == 0 and d["max_input_channels"])]
    assert [d["name"] for d in list_devices(_fake_sd(only_out), "input")] == [FULL_MIC]
    other_os = _fake_sd([_dev("Built-in Output", 0, outs=2)], [{"name": "Core Audio"}])
    assert [d["name"] for d in list_devices(other_os, "output")] == ["Built-in Output"]
    assert list_devices(None, "output") == []

    def boom(*_a: Any, **_kw: Any) -> Any:
        raise _PortAudioError("PortAudio not initialized")

    broken = types.SimpleNamespace(query_devices=boom, query_hostapis=boom)
    assert list_devices(broken, "input") == []
    assert resolve_device_index(broken, SPEAKERS, "output") is None


def test_name_resolves_by_host_api_order_and_follows_the_device() -> None:
    """voz/dispositivo-pelo-nome: MME, DirectSound, WASAPI, demais; igualdade exata; so canais do tipo pedido."""
    sd = _fake_sd()
    assert resolve_device_index(sd, SPEAKERS, "output") == 2  # MME antes do DirectSound (5)
    assert resolve_device_index(sd, FULL_OUT, "output") == 4  # DirectSound antes do WASAPI (6)
    assert resolve_device_index(sd, KS_OUT, "output") == 8
    assert resolve_device_index(sd, MME_MIC, "input") == 0
    assert resolve_device_index(sd, f"  {SPEAKERS} ", "output") == 2
    assert resolve_device_index(sd, FULL_MIC, "output") is None  # existe, mas e entrada
    assert resolve_device_index(sd, SPEAKERS[:-1], "output") is None  # prefixo nao vale
    assert resolve_device_index(None, SPEAKERS, "output") is None
    # outro aparelho entrou na frente: o indice muda, o nome acha o mesmo dispositivo
    shuffled = [_dev("Webcam", 0, ins=1), _dev("Monitor HDMI", 0, outs=2)] + _windows_devices()
    assert resolve_device_index(_fake_sd(shuffled), SPEAKERS, "output") == 4
    assert shuffled[4]["name"] == SPEAKERS


# ---------------------------------------------------------------- player e escuta abrem pelo nome


class _OutStream:
    opened: list[Any] = []

    def __init__(self, **kw: Any) -> None:
        type(self).opened.append(kw["device"])

    def start(self) -> None: ...
    def stop(self) -> None: ...
    def close(self) -> None: ...
    def write(self, _blk: Any) -> None: ...


def test_player_opens_the_saved_name_at_its_current_index(monkeypatch, default_out) -> None:
    """voz/dispositivo-pelo-nome: o nome e resolvido a cada fala; o indice que mudou nao troca de aparelho."""
    _OutStream.opened = []
    devs = _windows_devices()
    monkeypatch.setattr(player_mod, "sd", _fake_sd(devs, OutputStream=_OutStream))
    player = AudioPlayer(output_device=SPEAKERS)
    player._play_audio_array(_tone(), sample_rate=RATE, channels=1)
    devs.insert(0, _dev("Monitor HDMI", 0, outs=2))
    player._play_audio_array(_tone(), sample_rate=RATE, channels=1)
    assert _OutStream.opened == [2, 3]
    assert default_out == [] and player.output_device == SPEAKERS


def test_saved_output_that_is_not_listed_plays_on_the_default_and_warns_once(monkeypatch, default_out, caplog) -> None:
    """voz/saida-que-sumiu-cai-no-padrao: nome ausente da lista cai no som padrao, um aviso, valor salvo intacto."""
    _OutStream.opened = []
    devs = _windows_devices()
    monkeypatch.setattr(player_mod, "sd", _fake_sd(devs, OutputStream=_OutStream))
    player = AudioPlayer(output_device="Headset que saiu")
    with caplog.at_level(logging.WARNING, logger=player_mod.logger.name):
        player._play_audio_array(_tone(), sample_rate=RATE, channels=1)
        player._play_audio_array(_tone(240), sample_rate=RATE, channels=1)
    assert default_out == [480, 240] and _OutStream.opened == []
    assert sum("Headset que saiu" in r.getMessage() for r in caplog.records) == 1
    assert player.output_device == "Headset que saiu"
    # voltou a lista: a fala seguinte ja sai por ele, sem reiniciar o player
    devs.append(_dev("Headset que saiu", 0, outs=2))
    player._play_audio_array(_tone(), sample_rate=RATE, channels=1)
    assert _OutStream.opened == [len(devs) - 1] and len(default_out) == 2


def test_saved_output_missing_without_windows_default_raises(monkeypatch) -> None:
    """voz/saida-que-sumiu-cai-no-padrao: sem o som padrao do Windows nao ha para onde cair."""
    monkeypatch.setattr(player_mod, "sd", _fake_sd(OutputStream=_OutStream))
    monkeypatch.setattr(player_mod, "winsound", None)
    with pytest.raises(player_mod._OutputDeviceUnavailable):
        AudioPlayer(output_device="Headset que saiu")._play_audio_array(_tone(), sample_rate=RATE, channels=1)


class _Mic:
    def __init__(self, opened: list[Any], device: Any) -> None:
        opened.append(device)

    def start(self) -> None: ...
    def stop(self) -> None: ...
    def close(self) -> None: ...

    def read(self, n: int):
        time.sleep(0.01)
        return np.zeros((n, 1), dtype=np.int16), False


@pytest.fixture
def mic_rig(monkeypatch: pytest.MonkeyPatch):
    opened: list[Any] = []
    monkeypatch.setattr(vl_mod, "sd", _fake_sd(InputStream=lambda **kw: _Mic(opened, kw["device"])))
    started: list[WakeWordVoiceListener] = []

    def make(mic: Any) -> WakeWordVoiceListener:
        listener = WakeWordVoiceListener(mode="ptt", stt_provider="google", mic_device=mic, on_command=lambda _t: None)
        started.append(listener)
        assert listener.start()
        return listener

    yield make, opened
    for listener in started:
        listener.stop()


def test_listener_opens_the_saved_microphone_by_name(mic_rig) -> None:
    """voz/dispositivo-pelo-nome: a escuta abre o indice atual do nome; trocar o nome reabre no outro."""
    make, opened = mic_rig
    listener = make(FULL_MIC)
    assert _wait_for(lambda: opened == [3])
    listener.update_config(mic_device=MME_MIC)
    assert _wait_for(lambda: opened == [3, 0])
    assert listener.mic_device == MME_MIC


def test_saved_microphone_that_is_not_listed_opens_the_default_at_once(mic_rig, caplog) -> None:
    """voz/microfone-salvo-ausente: sem espera de reconexao, um aviso por microfone, valor salvo intacto."""
    make, opened = mic_rig
    with caplog.at_level(logging.WARNING, logger=vl_mod.logger.name):
        t0 = time.monotonic()
        listener = make("Mesa USB que saiu")
        assert _wait_for(lambda: opened == [None])
        assert time.monotonic() - t0 < 1.0  # a primeira espera de reconexao e de 1,5 s
        listener.stop()
        assert listener.start()
        assert _wait_for(lambda: opened == [None, None])
        assert listener.mic_device == "Mesa USB que saiu"
        assert sum("Mesa USB que saiu" in r.getMessage() for r in caplog.records) == 1
        # outro microfone ausente avisa de novo; o presente nao avisa
        listener.update_config(mic_device="Outro que saiu")
        assert _wait_for(lambda: opened == [None, None, None])
        listener.update_config(mic_device=MME_MIC)
        assert _wait_for(lambda: opened[-1] == 0)
    warnings = [r.getMessage() for r in caplog.records if "nao esta entre os dispositivos" in r.getMessage()]
    assert len(warnings) == 2 and "Outro que saiu" in warnings[1]


# ---------------------------------------------------------------- migracao do indice salvo


def test_saved_index_becomes_the_listed_name() -> None:
    """voz/indice-salvo-vira-nome: indice vira nome; nome de outra host API vira o da lista quando e o mesmo."""
    sd = _fake_sd()
    assert migrate_saved_device(sd, 2, "output") == (SPEAKERS, True)
    assert migrate_saved_device(sd, 6, "output") == (MME_OUT, True)  # WASAPI, nome inteiro -> nome do MME
    assert migrate_saved_device(sd, 7, "input") == (MME_MIC, True)
    assert migrate_saved_device(sd, 8, "output") == (KS_OUT, True)  # sem par na lista: fica o nome dele
    assert migrate_saved_device(sd, 0, "input") == (MME_MIC, True)


def test_saved_index_that_does_not_resolve_becomes_the_default() -> None:
    """voz/indice-salvo-vira-nome: indice fora da lista, do tipo errado ou lista inacessivel vira None."""
    sd = _fake_sd()
    assert migrate_saved_device(sd, 9, "output") == (None, True)  # um alem do ultimo
    assert migrate_saved_device(sd, -1, "output") == (None, True)
    assert migrate_saved_device(sd, 3, "output") == (None, True)  # e microfone
    assert migrate_saved_device(sd, 1, "input") == (None, True)  # e saida
    assert migrate_saved_device(sd, True, "output") == (None, True)
    assert migrate_saved_device(sd, 2.0, "output") == (None, True)
    assert migrate_saved_device(None, 2, "output") == (None, True)

    def boom() -> Any:
        raise _PortAudioError("PortAudio not initialized")

    assert migrate_saved_device(types.SimpleNamespace(query_devices=boom), 2, "output") == (None, True)


def test_saved_name_is_left_alone() -> None:
    """voz/indice-salvo-vira-nome: o que ja e nome nao muda, mesmo ausente; so sobra de espaco e aparada."""
    sd = _fake_sd()
    assert migrate_saved_device(sd, None, "output") == (None, False)
    assert migrate_saved_device(sd, "Headset que saiu", "output") == ("Headset que saiu", False)
    assert migrate_saved_device(sd, FULL_OUT, "output") == (FULL_OUT, False)
    assert migrate_saved_device(sd, f" {SPEAKERS} ", "output") == (SPEAKERS, True)
    assert migrate_saved_device(sd, "   ", "output") == (None, True)


def test_truncated_name_matches_only_from_31_characters() -> None:
    """voz/indice-salvo-vira-nome: os dois lados do corte do MME."""
    assert devices_mod.MME_NAME_LIMIT == 31
    cut31, cut30 = "A" * 31, "B" * 30
    assert canonical_name(cut31 + " resto", [cut31]) == cut31
    assert canonical_name(cut30 + " resto", [cut30]) == cut30 + " resto"
    assert canonical_name(cut31, [cut31 + " resto"]) == cut31 + " resto"
    assert canonical_name(SPEAKERS, [MME_OUT, SPEAKERS]) == SPEAKERS
    assert canonical_name("Outro", []) == "Outro"


def _app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mic: Any, out: Any, sd: Any = None) -> RaceEngineerApp:
    fake = _fake_sd() if sd is None else sd
    monkeypatch.setattr(player_mod, "sd", fake)
    monkeypatch.setattr(vl_mod, "sd", fake)
    cfg = load_settings(ROOT / "config" / "settings.default.yaml")
    cfg["obs"] = {"enabled": False, "port": 14897}
    cfg["voice"]["mic_device"] = mic
    cfg["audio"]["output_device"] = out
    return RaceEngineerApp(cfg, config_path=tmp_path / "settings.yaml", mode="mock", dry_run_audio=True, enable_voice=False)


def _saved(tmp_path: Path) -> dict[str, Any]:
    return yaml.safe_load((tmp_path / "settings.yaml").read_text(encoding="utf-8"))


def test_app_start_rewrites_saved_indexes_as_names(tmp_path, monkeypatch) -> None:
    """voz/indice-salvo-vira-nome: ao abrir, o arquivo passa a guardar o nome e o app ja usa o nome."""
    app = _app(tmp_path, monkeypatch, mic=7, out=6)
    try:
        assert app.voice.mic_device == MME_MIC and app.audio.output_device == MME_OUT
        saved = _saved(tmp_path)
        assert saved["voice"]["mic_device"] == MME_MIC and saved["audio"]["output_device"] == MME_OUT
        public = app.get_public_settings()
        assert public["voice"]["mic_device"] == MME_MIC and public["audio"]["output_device"] == MME_OUT
    finally:
        app.stop()


def test_app_start_with_dead_indexes_opens_on_the_default(tmp_path, monkeypatch) -> None:
    """voz/indice-salvo-vira-nome: indice que nao resolve nao trava a abertura e vira null no arquivo."""
    app = _app(tmp_path, monkeypatch, mic=99, out=3)
    try:
        assert app.voice.mic_device is None and app.audio.output_device is None
        saved = _saved(tmp_path)
        assert saved["voice"]["mic_device"] is None and saved["audio"]["output_device"] is None
    finally:
        app.stop()


def test_app_start_with_names_does_not_touch_the_file(tmp_path, monkeypatch) -> None:
    """voz/indice-salvo-vira-nome: o outro lado; nome ja salvo (mesmo ausente) nao regrava nada."""
    app = _app(tmp_path, monkeypatch, mic="Mesa USB que saiu", out=None)
    try:
        assert app.voice.mic_device == "Mesa USB que saiu" and app.audio.output_device is None
        assert not (tmp_path / "settings.yaml").exists()
    finally:
        app.stop()


def test_app_start_survives_a_disk_that_refuses_the_rewrite(tmp_path, monkeypatch) -> None:
    """voz/indice-salvo-vira-nome: falha ao regravar nao impede o app de abrir com o nome."""

    def refuse(*_a: Any, **_kw: Any) -> None:
        raise OSError("disco cheio")

    monkeypatch.setattr(RaceEngineerApp, "_write_config_atomic", staticmethod(refuse))
    app = _app(tmp_path, monkeypatch, mic=None, out=2)
    try:
        assert app.audio.output_device == SPEAKERS
    finally:
        app.stop()


# ---------------------------------------------------------------- configuracao: so nome entra


@pytest.mark.parametrize("section,field", [("voice", "mic_device"), ("audio", "output_device")])
@pytest.mark.parametrize("bad", [3, 0, True, 2.5, "", "   ", "x" * 201, ["Fones"], {"name": "Fones"}])
def test_device_that_is_not_a_name_is_refused(section: str, field: str, bad: Any) -> None:
    """interface/dispositivo-pelo-nome: numero, texto vazio e texto longo demais sao recusados."""
    with pytest.raises(ValueError, match=f"'{section}.{field}' deve ser o nome do dispositivo"):
        _check_settings_patch({section: {field: bad}})


@pytest.mark.parametrize("good", [None, "Fones", "x" * 200, MME_OUT])
def test_device_name_or_null_is_accepted(good: Any) -> None:
    """interface/dispositivo-pelo-nome: os dois lados do limite de 200 caracteres."""
    _check_settings_patch({"voice": {"mic_device": good}, "audio": {"output_device": good}})


def test_refused_device_changes_nothing_and_a_name_is_saved(tmp_path, monkeypatch) -> None:
    """interface/dispositivo-pelo-nome: a recusa vem antes de aplicar; o nome aceito vale e vai para o arquivo."""
    app = _app(tmp_path, monkeypatch, mic=None, out=None)
    try:
        before = app.get_public_settings()
        with pytest.raises(ValueError):
            app.apply_settings_update({"audio": {"volume": 12, "output_device": 4}, "voice": {"mic_device": MME_MIC}})
        assert app.get_public_settings() == before
        assert not (tmp_path / "settings.yaml").exists()

        public = app.apply_settings_update({"audio": {"output_device": "Headset que saiu"}, "voice": {"mic_device": MME_MIC}})
        assert public["audio"]["output_device"] == "Headset que saiu" and public["voice"]["mic_device"] == MME_MIC
        assert app.audio.output_device == "Headset que saiu" and app.voice.mic_device == MME_MIC
        saved = _saved(tmp_path)
        assert saved["audio"]["output_device"] == "Headset que saiu" and saved["voice"]["mic_device"] == MME_MIC

        public = app.apply_settings_update({"audio": {"output_device": None}})
        assert public["audio"]["output_device"] is None and _saved(tmp_path)["audio"]["output_device"] is None
        assert public["voice"]["mic_device"] == MME_MIC
    finally:
        app.stop()


# ---------------------------------------------------------------- tela React


def _guard(expr: str) -> Any:
    node = shutil.which("node")
    assert node, "node e necessario para conferir as funcoes puras da interface"
    script = f"import * as g from './frontend/src/config/uiGuards.ts';console.log(JSON.stringify({expr}))"
    out = subprocess.run(
        [node, "--no-warnings", "--input-type=module-typescript", "-e", script],
        capture_output=True, text=True, encoding="utf-8", cwd=ROOT, timeout=30,
    )
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_react_selector_lists_names_and_keeps_the_missing_saved_one() -> None:
    """interface/dispositivo-pelo-nome: itens pelo nome; o salvo ausente entra como "(indisponível)"."""
    devs = json.dumps([{"name": "Headset"}, {"name": "Webcam"}, {"name": "Headset"}, {"index": 3}])
    base = [
        {"value": "", "label": "Padrão do Windows"},
        {"value": "Headset", "label": "Headset"},
        {"value": "Webcam", "label": "Webcam"},
    ]
    assert _guard(f"g.deviceOptions({devs}, null, 'Padrão do Windows')") == base
    assert _guard(f"g.deviceOptions({devs}, 'Webcam', 'Padrão do Windows')") == base
    assert _guard(f"g.deviceOptions({devs}, 'Mesa USB', 'Padrão do Windows')") == base + [
        {"value": "Mesa USB", "label": "Mesa USB (indisponível)"}
    ]
    assert _guard("g.deviceOptions(undefined, 'Mesa USB', 'Padrão')") == [
        {"value": "", "label": "Padrão"},
        {"value": "Mesa USB", "label": "Mesa USB (indisponível)"},
    ]


def test_react_settings_saves_the_device_name_not_the_index() -> None:
    """interface/dispositivo-pelo-nome: os dois seletores usam deviceOptions e gravam o texto do item."""
    view = (ROOT / "frontend/src/views/SettingsView.tsx").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert "mic_device: e.target.value === '' ? null : e.target.value }" in view
    assert "output_device: e.target.value === '' ? null : e.target.value }" in view
    assert "deviceOptions(inputs, cfg.voice.mic_device, 'Padrão do Windows')" in view
    assert "deviceOptions(outputs, cfg.audio.output_device, 'Padrão dinâmico do Windows')" in view
    assert "d.index" not in view


# ---------------------------------------------------------------- DirectSound: interrupcao em qualquer momento

DS_NAME = "Fones DirectSound"


class _DsStream:
    """Stream de callback falso: entrega blocos numa thread, como o PortAudio, e anota tudo."""

    instances: list["_DsStream"] = []
    hold_open: threading.Event | None = None  # com evento: a abertura espera o teste liberar
    opening = threading.Event()
    fail_on: str | None = None
    block_sleep = 0.0

    def __init__(self, **kw: Any) -> None:
        cls = type(self)
        self.kw = kw
        self.calls: list[str] = ["init"]
        self.locked: list[bool] = [player_mod.PORTAUDIO_LOCK.locked()]
        self.delivered = 0
        self._halt = threading.Event()
        self._thread: threading.Thread | None = None
        cls.instances.append(self)
        cls.opening.set()
        if cls.hold_open is not None:
            assert cls.hold_open.wait(5.0)
        if cls.fail_on == "init":
            raise _PortAudioError("Error opening OutputStream")

    def _note(self, call: str) -> None:
        self.calls.append(call)
        self.locked.append(player_mod.PORTAUDIO_LOCK.locked())

    def _run(self) -> None:
        out = np.zeros((256, self.kw["channels"]), dtype=np.int16)
        try:
            while not self._halt.is_set():
                try:
                    self.kw["callback"](out, 256, None, None)
                except _CallbackAbort:
                    return
                except _CallbackStop:
                    self.delivered += int(np.count_nonzero(out[:, 0]))
                    return
                self.delivered += 256
                time.sleep(type(self).block_sleep)
        finally:
            self.kw["finished_callback"]()

    def start(self) -> None:
        self._note("start")
        if type(self).fail_on == "start":
            raise _PortAudioError("Error starting stream")
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._note("stop")
        if self._thread is not None:
            self._thread.join(2.0)

    def abort(self) -> None:
        self._note("abort")
        self._halt.set()
        if self._thread is not None:
            self._thread.join(2.0)

    def close(self) -> None:
        self._note("close")


@pytest.fixture
def ds_player(monkeypatch: pytest.MonkeyPatch) -> AudioPlayer:
    _DsStream.instances = []
    _DsStream.hold_open = None
    _DsStream.opening = threading.Event()
    _DsStream.fail_on = None
    _DsStream.block_sleep = 0.0
    devs = [_dev("Fones MME", 0, outs=2), _dev(DS_NAME, 1, outs=2)]
    monkeypatch.setattr(player_mod, "sd", _fake_sd(devs, OutputStream=_DsStream))
    return AudioPlayer(output_device=DS_NAME)


def _play_in_thread(player: AudioPlayer, audio: np.ndarray) -> tuple[threading.Thread, threading.Event, list[Exception]]:
    cancel_ev = threading.Event()
    player._active_cancel_event = cancel_ev  # o que o worker faz antes de tocar cada item
    errors: list[Exception] = []

    def run() -> None:
        try:
            player._play_audio_array(audio, sample_rate=48000, channels=1, cancel_ev=cancel_ev)
        except Exception as exc:
            errors.append(exc)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return thread, cancel_ev, errors


def test_directsound_speech_plays_whole_inside_the_portaudio_lock(ds_player) -> None:
    """voz/directsound-interrompe-sempre: sem interrupcao a fala sai inteira; abrir, parar e fechar com o lock."""
    ds_player._play_audio_array(_tone(1000), sample_rate=48000, channels=1)
    (stream,) = _DsStream.instances
    assert stream.kw["device"] == 1 and stream.kw["samplerate"] == 48000
    assert stream.delivered == 1000
    assert stream.calls == ["init", "start", "stop", "close"]
    assert stream.locked == [True, True, True, True]
    assert not player_mod.PORTAUDIO_LOCK.locked()


def test_interruption_before_the_directsound_stream_exists_cuts_the_speech(ds_player) -> None:
    """voz/directsound-interrompe-sempre: a interrupcao que chega durante a abertura nao se perde."""
    _DsStream.hold_open = threading.Event()
    thread, _cancel_ev, errors = _play_in_thread(ds_player, _tone(48000 * 5))
    assert _DsStream.opening.wait(3.0)  # o stream esta sendo aberto e ainda nao existe para o player
    ds_player.interrupt_speech()
    _DsStream.hold_open.set()
    thread.join(1.0)
    assert not thread.is_alive() and errors == []
    (stream,) = _DsStream.instances
    assert stream.delivered == 0
    assert stream.calls == ["init", "start", "abort", "close"]
    assert all(stream.locked)
    assert not player_mod.PORTAUDIO_LOCK.locked()


def test_interruption_in_the_middle_of_directsound_speech_cuts_within_20ms(ds_player) -> None:
    """voz/directsound-interrompe-sempre: no meio da fala o corte vem na conferencia seguinte."""
    _DsStream.block_sleep = 0.005
    thread, _cancel_ev, errors = _play_in_thread(ds_player, _tone(48000 * 5))  # 5 s de fala
    assert _wait_for(lambda: bool(_DsStream.instances) and _DsStream.instances[0].delivered >= 512)
    t0 = time.monotonic()
    ds_player.interrupt_speech()
    thread.join(1.0)
    assert not thread.is_alive() and errors == []
    assert time.monotonic() - t0 < 0.5
    stream = _DsStream.instances[0]
    assert 512 <= stream.delivered < 48000
    assert stream.calls[-2:] == ["abort", "close"]


def test_stopping_the_player_also_cuts_directsound_speech(ds_player) -> None:
    """voz/directsound-interrompe-sempre: parar o player vale como interrupcao."""
    _DsStream.block_sleep = 0.005
    thread, _cancel_ev, errors = _play_in_thread(ds_player, _tone(48000 * 5))
    assert _wait_for(lambda: bool(_DsStream.instances) and _DsStream.instances[0].delivered >= 256)
    ds_player._stop_event.set()
    thread.join(1.0)
    assert not thread.is_alive() and errors == []
    assert _DsStream.instances[0].calls[-2:] == ["abort", "close"]


@pytest.mark.parametrize("fail_on,calls", [("init", ["init"]), ("start", ["init", "start", "close"])])
def test_directsound_device_that_fails_to_open_falls_back(ds_player, default_out, fail_on, calls) -> None:
    """voz/saida-que-sumiu-cai-no-padrao: vale tambem no caminho DirectSound, sem deixar stream aberto."""
    _DsStream.fail_on = fail_on
    ds_player._play_audio_array(_tone(), sample_rate=48000, channels=1)
    assert default_out == [480]
    assert _DsStream.instances[0].calls == calls
    assert not player_mod.PORTAUDIO_LOCK.locked()


# ---------------------------------------------------------------- interface antiga


def test_old_dialog_items_show_and_keep_the_device_name() -> None:
    """interface/antiga-dispositivo-indisponivel: rotulo e valor sao o nome; o salvo ausente guarda o nome salvo."""
    from src.ui.desktop.settings_diff import device_items

    listed = [{"name": MME_OUT, "default_samplerate": 48000.0}, {"name": SPEAKERS, "default_samplerate": 48000.0}]
    base = [("Padrão do Windows", None), (MME_OUT, MME_OUT), (SPEAKERS, SPEAKERS)]
    assert device_items(listed, None, "Padrão do Windows") == base
    assert device_items(listed, SPEAKERS, "Padrão do Windows") == base
    assert device_items(listed, "Headset que saiu", "Padrão do Windows") == base + [
        ("Headset que saiu (indisponível)", "Headset que saiu")
    ]
    assert all("[" not in label for label, _value in base)  # sem o indice do PortAudio no rotulo
