"""Servidor do OBS com a porta ocupada: o erro fica guardado, vai para o estado e aparece nas telas."""

from __future__ import annotations

import errno
import os
from pathlib import Path
import socket
import threading
from types import SimpleNamespace
from typing import Any

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication
import pytest

from src.audio.player import AudioPlayer
from src.audio.voice_listener import WakeWordVoiceListener
import src.main as main_mod
from src.main import RaceEngineerApp
from src.obs.overlay_server import OBS_RETRY_HINT, OBSOverlayServer, describe_obs_start_error
from src.telemetry.monitor import load_settings
from src.telemetry.state import RaceState
from src.ui.desktop.settings_dialog import SettingsDialog
from src.ui.web_bridge import WebUIBridge
from tests.test_interface_antiga_salvar import FakeApp, _cfg

ROOT = Path(__file__).resolve().parents[1]


def _busy_socket() -> socket.socket:
    """Outro programa na porta: socket comum do proprio teste, em 127.0.0.1 e porta sorteada, sem opcao nenhuma."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    sock.listen(1)
    return sock


def _port(sock: socket.socket) -> int:
    return int(sock.getsockname()[1])


def _free_port() -> int:
    sock = _busy_socket()
    port = _port(sock)
    sock.close()
    return port


def _source(rel: str) -> str:
    return (ROOT / "frontend" / "src" / rel).read_text(encoding="utf-8").replace("\r\n", "\n")


@pytest.fixture
def busy():
    sock = _busy_socket()
    yield sock
    sock.close()


@pytest.fixture
def app(tmp_path: Path, busy: socket.socket):
    """App com o OBS desligado e a porta configurada ja ocupada por outro programa."""
    settings = load_settings(ROOT / "config" / "settings.default.yaml")
    settings["obs"] = {"enabled": False, "port": _port(busy)}
    settings["voice"]["enabled"] = False
    instance = RaceEngineerApp(
        settings=settings,
        config_path=tmp_path / "settings.yaml",
        env_path=tmp_path / ".env",
        mode="mock",
        dry_run_audio=True,
        enable_voice=False,
    )
    instance.obs_server.local_dir = tmp_path / "obs"
    instance._fallback_radio_log = tmp_path / "radio.jsonl"
    yield instance
    instance.obs_server.stop(grace_sec=0.0)


def _obs_notices(app: RaceEngineerApp) -> list[str]:
    return [str(it["text"]) for it in app.get_recent_feed() if it["tag"] == "OBS"]


# --- overlays/obs-erro-guardado ------------------------------------------------------------------


def test_porta_ocupada_guarda_o_erro_e_porta_livre_limpa(tmp_path: Path, busy: socket.socket) -> None:
    """overlays/obs-erro-guardado: porta de outro programa e recusada, com causa e o que fazer; abrir limpa."""
    server = OBSOverlayServer(lambda: RaceState(connected=False), port=_port(busy), local_dir=tmp_path / "obs")
    assert server.last_error is None
    try:
        assert server.start() is False
        assert server.is_running is False
        assert server.last_error == describe_obs_start_error(_port(busy), OSError(errno.EADDRINUSE, "em uso"))
        assert f"A porta {_port(busy)} já está em uso por outro programa" in server.last_error
        assert server.last_error.endswith(OBS_RETRY_HINT)
        assert not (tmp_path / "obs").exists()

        server.port = _free_port()
        assert server.start() is True
        assert server.is_running is True
        assert server.last_error is None
    finally:
        server.stop(grace_sec=0.0)


def test_porta_liberada_abre_na_tentativa_seguinte(tmp_path: Path, busy: socket.socket) -> None:
    """overlays/obs-erro-guardado: a mesma porta, livre depois, abre e limpa o erro na nova chamada de start()."""
    port = _port(busy)
    server = OBSOverlayServer(lambda: RaceState(connected=False), port=port, local_dir=tmp_path / "obs")
    try:
        assert server.start() is False and server.last_error
        assert server.start() is False and server.last_error  # ainda ocupada: o erro continua
        busy.close()
        assert server.start() is True
        assert server.last_error is None and server.port == port
    finally:
        server.stop(grace_sec=0.0)


@pytest.mark.parametrize("port", [0, 65536, None, "4747"])
def test_porta_invalida_guarda_o_erro_e_desligar_limpa(tmp_path: Path, port: Any) -> None:
    """overlays/obs-erro-guardado: porta fora de 1 a 65535 tambem fica guardada, e stop() limpa."""
    server = OBSOverlayServer(lambda: RaceState(connected=False), port=4747, local_dir=tmp_path / "obs")
    server.port = port
    assert server.start() is False
    assert server.last_error == f"A porta {port} do OBS não é válida: use de 1 a 65535 nas Configurações."
    server.stop(grace_sec=0.0)
    assert server.last_error is None


def test_frase_do_erro_por_causa() -> None:
    """overlays/obs-erro-guardado: em uso, recusada pelo Windows, fora da faixa e falha qualquer, cada uma com a sua frase."""
    in_use_win = OSError(errno.EADDRINUSE, "x")
    setattr(in_use_win, "winerror", 10048)
    denied_win = OSError(errno.EACCES, "x")
    setattr(denied_win, "winerror", 10013)
    assert "já está em uso por outro programa" in describe_obs_start_error(4747, in_use_win)
    assert "já está em uso por outro programa" in describe_obs_start_error(4747, OSError(errno.EADDRINUSE, "x"))
    assert "O Windows não deixou abrir a porta 4747" in describe_obs_start_error(4747, denied_win)
    assert "O Windows não deixou abrir a porta 4747" in describe_obs_start_error(4747, OSError(errno.EACCES, "x"))
    other = describe_obs_start_error(4747, OSError(errno.ENOBUFS, "sem buffer"))
    assert "não abriu na porta 4747" in other and "sem buffer" in other
    assert "não é válida" in describe_obs_start_error(70000, OverflowError("bind(): port must be 0-65535"))
    for exc in (in_use_win, denied_win, OSError(errno.ENOBUFS, "sem buffer")):
        text = describe_obs_start_error(4747, exc)
        assert text.endswith(OBS_RETRY_HINT) and "as fontes do OBS ficam em branco" in text


# --- overlays/obs-erro-no-estado -----------------------------------------------------------------


def test_erro_vai_para_o_estado_e_some_ao_abrir(app: RaceEngineerApp, busy: socket.socket) -> None:
    """overlays/obs-erro-no-estado: obs.error em get_public_settings e no estado da ponte; null sem erro."""
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)
    assert app.get_public_settings()["obs"]["error"] is None
    assert bridge.build_state_payload()["obs"]["error"] is None

    pub = app.apply_settings_update({"obs": {"enabled": True}, "_silent": True})
    assert pub["obs"]["enabled"] is True and pub["obs"]["running"] is False
    assert pub["obs"]["error"] == app.obs_server.last_error
    assert f"A porta {_port(busy)} já está em uso" in pub["obs"]["error"]
    obs = bridge.build_state_payload()["obs"]
    assert obs["error"] == pub["obs"]["error"]
    assert obs["running"] is False and obs["port"] == _port(busy) and len(obs["specs"]) == 11

    free = _free_port()
    pub = app.apply_settings_update({"obs": {"port": free}, "_silent": True})
    assert pub["obs"] == {"enabled": True, "running": True, "port": free, "error": None}
    assert bridge.build_state_payload()["obs"]["error"] is None


def test_erro_fica_fora_das_paginas_do_obs() -> None:
    """overlays/obs-erro-no-estado: o serializador das paginas do OBS nao leva o erro do servidor."""
    from src.obs.overlay_server import serialize_obs_state

    payload = serialize_obs_state(RaceState(connected=False))
    assert "error" not in payload and "obs" not in payload


# --- overlays/obs-nova-tentativa -----------------------------------------------------------------


def test_trocar_a_porta_tenta_de_novo_e_limpa_o_erro(app: RaceEngineerApp, busy: socket.socket) -> None:
    """overlays/obs-nova-tentativa: com o erro na tela, porta nova livre sobe o servidor; porta nova ocupada avisa dela."""
    app.apply_settings_update({"obs": {"enabled": True}, "_silent": True})
    assert app.obs_server.last_error

    other = _busy_socket()
    try:
        pub = app.apply_settings_update({"obs": {"port": _port(other)}, "_silent": True})
        assert pub["obs"]["running"] is False
        assert f"A porta {_port(other)} já está em uso" in pub["obs"]["error"]
    finally:
        other.close()

    free = _free_port()
    pub = app.apply_settings_update({"obs": {"port": free}, "_silent": True})
    assert pub["obs"]["running"] is True and pub["obs"]["error"] is None
    assert app.obs_server.port == free


def test_tentar_de_novo_e_desligar(app: RaceEngineerApp, busy: socket.socket) -> None:
    """overlays/obs-nova-tentativa: o pedido do botao (obs.enabled de novo) tenta outra vez; desligar limpa o erro."""
    retry = {"obs": {"enabled": True}, "_silent": True}
    assert app.apply_settings_update(retry)["obs"]["error"]
    assert app.apply_settings_update(retry)["obs"]["error"]  # porta ainda ocupada: o erro continua

    off = app.apply_settings_update({"obs": {"enabled": False}, "_silent": True})
    assert off["obs"] == {"enabled": False, "running": False, "port": _port(busy), "error": None}

    assert app.apply_settings_update(retry)["obs"]["error"]
    busy.close()  # a porta ficou livre: nada acontece sozinho, so na tentativa seguinte
    assert app.get_public_settings()["obs"]["running"] is False
    pub = app.apply_settings_update(retry)
    assert pub["obs"]["running"] is True and pub["obs"]["error"] is None


def test_modo_economia_limpa_o_erro_e_a_saida_tenta_de_novo(
    app: RaceEngineerApp, busy: socket.socket, monkeypatch
) -> None:
    """overlays/obs-nova-tentativa e overlays/modo-economia-desliga-tudo: sair do Modo Economia tenta abrir de novo."""
    monkeypatch.setattr(main_mod, "_is_edge_runtime_available", lambda: False)
    monkeypatch.setattr(main_mod, "_trim_process_working_set", lambda: None)
    assert app.apply_settings_update({"obs": {"enabled": True}, "_silent": True})["obs"]["error"]

    on = app.apply_settings_update({"performance": {"economy_mode": True}, "_silent": True})
    assert on["obs"]["enabled"] is False and on["obs"]["error"] is None

    off = app.apply_settings_update({"performance": {"economy_mode": False}, "_silent": True})
    assert off["obs"]["enabled"] is True and off["obs"]["running"] is False
    assert f"A porta {_port(busy)} já está em uso" in off["obs"]["error"]

    app.apply_settings_update({"performance": {"economy_mode": True}, "_silent": True})
    busy.close()
    off = app.apply_settings_update({"performance": {"economy_mode": False}, "_silent": True})
    assert off["obs"]["running"] is True and off["obs"]["error"] is None


def test_nova_tentativa_roda_fora_do_lock(app: RaceEngineerApp, monkeypatch) -> None:
    """overlays/obs-nova-tentativa e interface/aplicacao-lenta-fora-do-lock: quem le a configuracao nao espera a tentativa."""
    seen: dict[str, bool] = {}

    def _start(*_a: Any, **_k: Any) -> bool:
        def _reader() -> None:
            seen["free"] = app._settings_lock.acquire(timeout=2.0)
            if seen["free"]:
                app._settings_lock.release()

        th = threading.Thread(target=_reader)
        th.start()
        th.join(5.0)
        app.obs_server.last_error = "porta ocupada"
        return False

    monkeypatch.setattr(app.obs_server, "start", _start)
    pub = app.apply_settings_update({"obs": {"enabled": True}, "_silent": True})
    assert seen == {"free": True}
    assert pub["obs"]["error"] == "porta ocupada"


# --- interface/obs-erro-avisado-no-radio ---------------------------------------------------------


def test_cada_falha_vira_aviso_de_sistema(app: RaceEngineerApp, busy: socket.socket) -> None:
    """interface/obs-erro-avisado-no-radio e interface/aviso-de-sistema-fora-da-conversa: aviso OBS a cada falha."""
    assert _obs_notices(app) == []
    app.apply_settings_update({"obs": {"enabled": True}, "_silent": True})
    assert _obs_notices(app) == [app.obs_server.last_error]
    notice = next(it for it in app.get_recent_feed() if it["tag"] == "OBS")
    assert notice["kind"] == "system" and notice["turn"] is None

    state = WebUIBridge(app, host="127.0.0.1", port=0).build_state_payload()
    assert [n["text"] for n in state["system_notices"] if n["tag"] == "OBS"] == _obs_notices(app)
    assert all(it["tag"] != "OBS" for it in state["feed"])

    app.apply_settings_update({"obs": {"enabled": True}, "_silent": True})
    assert len(_obs_notices(app)) == 2

    app.apply_settings_update({"obs": {"port": _free_port()}, "_silent": True})
    assert app.obs_server.is_running is True
    assert len(_obs_notices(app)) == 2  # abriu: nenhum aviso novo


def test_abertura_do_app_com_a_porta_ocupada_avisa(app: RaceEngineerApp, busy: socket.socket) -> None:
    """interface/obs-erro-avisado-no-radio: a tentativa da abertura do app guarda o erro e avisa, sem derrubar nada."""
    app._obs_enabled = True
    assert app._start_obs_server() is False
    assert app.get_public_settings()["obs"]["error"] == app.obs_server.last_error
    assert _obs_notices(app) == [app.obs_server.last_error]
    # a abertura chama o mesmo caminho
    source = (ROOT / "src" / "main.py").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert "        if self._obs_enabled:\n            self._start_obs_server()\n" in source
    assert "self.obs_server.start()" not in source.replace("if self.obs_server.start():", "")


# --- interface/obs-erro-na-tela ------------------------------------------------------------------


def test_tela_de_overlays_le_o_erro_e_oferece_nova_tentativa() -> None:
    """interface/obs-erro-na-tela e interface/falha-de-chamada-aparece: erro em cor de erro, com Tentar de novo."""
    view = _source("views/OverlaysObsView.tsx")
    assert "const obsError = obsEnabled && !state?.obs.running ? String(state?.obs.error || '') : '';" in view
    block = view[view.index("{obsError ? (") : view.index("Servidor local iniciando na porta")]
    assert 'role="alert"' in block and "color: 'var(--accent-bad)'" in block and "{obsError}" in block
    assert "onPatchSettings({ obs: { enabled: true }, _silent: true })" in block
    assert "Tentar de novo" in block
    # o "iniciando" so aparece no ramo sem erro
    assert view.index(") : (", view.index("{obsError ? (")) < view.index("Servidor local iniciando na porta")


def test_tipo_e_configuracoes_leem_o_mesmo_campo() -> None:
    """interface/obs-erro-na-tela e overlays/obs-erro-no-estado: tipo do estado, App e Configurações."""
    types = _source("types/telemetry.ts")
    obs_type = types[types.index("  obs: {") : types.index("specs: ObsSpec[];")]
    assert "error?: string | null;" in obs_type

    assert "obsError={state?.obs.error}" in _source("App.tsx")
    settings = _source("views/SettingsView.tsx")
    assert "obsError?: string | null;" in settings
    port_field = settings.index("updateSection('obs', { port: Number(e.target.value) })")
    shown = settings.index("{Boolean(cfg.obs?.enabled ?? false) && obsError && (")
    assert port_field < shown < settings.index("minimize_to_tray", port_field)
    alert = settings[shown : shown + 260]
    assert 'role="alert"' in alert and "var(--accent-bad)" in alert and "{obsError}" in alert


@pytest.mark.parametrize("error", ["A porta 4747 já está em uso por outro programa.", None])
def test_interface_antiga_mostra_o_erro_ao_abrir(monkeypatch, error: str | None) -> None:
    """interface/obs-erro-na-tela: a seção do OBS da interface antiga mostra o erro; sem erro, a linha fica escondida."""
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(WakeWordVoiceListener, "list_input_devices", staticmethod(lambda: [{"name": "Headset"}]))
    monkeypatch.setattr(AudioPlayer, "list_output_devices", staticmethod(lambda: [{"name": "Fones"}]))
    fake = FakeApp(_cfg())
    fake.obs_server = SimpleNamespace(preview_mode=False, set_preview_mode=lambda _on: None, last_error=error)
    dlg = SettingsDialog(fake)
    try:
        assert dlg.lbl_obs_error.text() == (error or "")
        assert dlg.lbl_obs_error.isHidden() is (error is None)
    finally:
        dlg.deleteLater()
