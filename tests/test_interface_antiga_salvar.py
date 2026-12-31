"""Interface antiga (PySide6): "Salvar e Aplicar" envia so o que mudou, sem perder dispositivo nem truncar faixa."""

from __future__ import annotations

import copy
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QDialog
import pytest

from src.audio.player import AudioPlayer
from src.audio.voice_listener import WakeWordVoiceListener
from src.main import RaceEngineerApp, _check_settings_patch
from src.telemetry.monitor import load_settings
from src.ui.desktop.overlays import OverlayManager
from src.ui.desktop.settings_dialog import LEGACY_OVERLAY_LABELS, RULE_LABELS, SettingsDialog
from src.ui.desktop.settings_diff import FIELD_RANGES, device_items, diff_settings

MICS = [{"name": "Headset"}, {"name": "Webcam"}]
OUTS = [{"name": "Fones"}]


def _cfg() -> dict[str, Any]:
    return {
        "ai": {"configured": False, "api_key_masked": ""},
        "voice": {
            "enabled": True,
            "mode": "ptt",
            "stt_provider": "whisper",
            "ptt_binding": "joy:0:5",
            "wake_words": ["apex", "engenheiro"],
            "mic_device": "Headset",
            "energy_threshold": 0.015,
        },
        "audio": {
            "radio_filter": True,
            "engineer_style": "parceiro",
            "tts_provider": "piper",
            "piper_speed": 1.18,
            "edge_rate": "+40%",
            "output_device": "Fones",
        },
        "alerts": {"rules": {rule_id: True for rule_id in RULE_LABELS}},
        "overlays": {
            "locked": True,
            "scale": 1.0,
            "opacity": 0.95,
            "standings_rows": 10,
            "relative_each_side": 4,
            **{oid: {"enabled": False} for oid, _label in LEGACY_OVERLAY_LABELS},
        },
        "ui": {"minimize_to_tray": False, "start_minimized_to_tray": False},
        "auto_fuel": {"enabled": False, "safety_margin_laps": 0.7, "trigger_mode": "on_pit_entry"},
        "obs": {"enabled": False, "port": 4747},
    }


class FakeApp:
    """So o que o dialogo usa do app; guarda os pedidos de gravacao."""

    def __init__(self, cfg: dict[str, Any]) -> None:
        self.cfg = cfg
        self.patches: list[dict[str, Any]] = []
        self.obs_server = SimpleNamespace(preview_mode=False, set_preview_mode=lambda _on: None)
        self.strategist = SimpleNamespace(is_configured=False)

    def get_public_settings(self) -> dict[str, Any]:
        return copy.deepcopy(self.cfg)

    def apply_settings_update(self, patch: dict[str, Any]) -> dict[str, Any]:
        self.patches.append(patch)
        return {}


@pytest.fixture
def devices(monkeypatch):
    """Lista de dispositivos controlada pelo teste, em vez da placa de som da maquina."""
    QApplication.instance() or QApplication([])
    state = {"mics": list(MICS), "outs": list(OUTS)}
    monkeypatch.setattr(WakeWordVoiceListener, "list_input_devices", staticmethod(lambda: list(state["mics"])))
    monkeypatch.setattr(AudioPlayer, "list_output_devices", staticmethod(lambda: list(state["outs"])))
    return state


def _dialog(cfg: dict[str, Any] | None = None) -> tuple[SettingsDialog, FakeApp]:
    app = FakeApp(cfg or _cfg())
    return SettingsDialog(app), app


# --- funcoes puras


def test_diff_keeps_only_the_keys_that_changed() -> None:
    """interface/antiga-salva-a-diferenca: a diferenca desce nos dicionarios e some quando nada mudou."""
    before = {
        "voice": {"enabled": True, "wake_words": ["apex"], "mic_device": 3, "ptt_binding": None},
        "overlays": {"scale": 1.0, "standings": {"enabled": False}, "radar": {"enabled": True}},
        "obs": {"enabled": False, "port": 4747},
    }
    assert diff_settings(before, copy.deepcopy(before)) == {}
    after = copy.deepcopy(before)
    after["voice"]["wake_words"] = ["apex", "box"]
    after["voice"]["mic_device"] = None
    after["overlays"]["radar"]["enabled"] = False
    assert diff_settings(before, after) == {
        "voice": {"wake_words": ["apex", "box"], "mic_device": None},
        "overlays": {"radar": {"enabled": False}},
    }
    # None, 0 e False sao valores diferentes; chave que nao existia antes entra
    assert diff_settings({"a": {"x": 0, "y": None}}, {"a": {"x": False, "y": 0, "z": 1}}) == {
        "a": {"x": False, "y": 0, "z": 1}
    }


def test_device_items_add_the_saved_device_that_is_missing() -> None:
    """interface/antiga-dispositivo-indisponivel: o salvo fora da lista vira item proprio, com o valor salvo."""
    base = [("Padrão", None), ("Headset", "Headset"), ("Webcam", "Webcam")]
    assert device_items(MICS, None, "Padrão") == base
    assert device_items(MICS, "Webcam", "Padrão") == base  # presente: nada a mais
    assert device_items(MICS, "Mesa USB", "Padrão") == base + [("Mesa USB (indisponível)", "Mesa USB")]
    assert device_items([], "Fones USB", "Padrão") == [("Padrão", None), ("Fones USB (indisponível)", "Fones USB")]


# --- o dialogo


def test_save_without_changes_sends_nothing(devices) -> None:
    """interface/antiga-salva-a-diferenca: sem diferenca, nada e enviado e o dialogo fecha como salvo."""
    dlg, app = _dialog()
    dlg._save()
    assert app.patches == []
    assert dlg.result() == QDialog.DialogCode.Accepted


def test_save_sends_only_what_the_user_changed(devices) -> None:
    """interface/antiga-salva-a-diferenca: um campo mudado vira um pedido com uma chave so."""
    dlg, app = _dialog()
    dlg.chk_radio.setChecked(False)
    dlg._save()
    assert app.patches == [{"audio": {"radio_filter": False}}]

    dlg, app = _dialog()
    dlg._select_combo(dlg.cb_engineer_style, "resenha")
    dlg._ov_checks["radar"].setChecked(True)
    dlg._rule_checks["blue_flag"].setChecked(False)
    dlg.sp_obs_port.setValue(4800)
    dlg.ed_wake.setText("apex, box")
    dlg._clear_ptt_binding()
    dlg._save()
    assert app.patches == [
        {
            "voice": {"ptt_binding": None, "wake_words": ["apex", "box"]},
            "audio": {"engineer_style": "resenha"},
            "alerts": {"rules": {"blue_flag": False}},
            "overlays": {"radar": {"enabled": True}},
            "obs": {"port": 4800},
        }
    ]


def test_field_changed_and_changed_back_is_not_sent(devices) -> None:
    """interface/antiga-salva-a-diferenca: vale o valor final contra o retrato, nao o fato de ter mexido."""
    dlg, app = _dialog()
    dlg.sp_piper_speed.setValue(1.5)
    dlg.sp_piper_speed.setValue(1.18)
    dlg.chk_voice.setChecked(False)
    dlg.chk_voice.setChecked(True)
    dlg._save()
    assert app.patches == []


def test_api_key_goes_alone_when_only_it_changed(devices) -> None:
    """interface/antiga-salva-a-diferenca: a chave digitada e enviada sem arrastar os outros campos."""
    dlg, app = _dialog()
    dlg.ed_api_key.setText("AIzaChaveDeTeste000111")
    dlg._on_api_key_edited("AIzaChaveDeTeste000111")
    dlg._save()
    assert app.patches == [{"ai": {"api_key": "AIzaChaveDeTeste000111"}}]


def test_value_outside_the_combo_list_is_not_overwritten(devices) -> None:
    """interface/antiga-salva-a-diferenca: seletor cujo valor salvo nao esta na lista nao e regravado."""
    cfg = _cfg()
    cfg["audio"]["tts_provider"] = "gemini"
    cfg["voice"]["stt_provider"] = "groq"
    dlg, app = _dialog(cfg)
    dlg.chk_min_tray.setChecked(True)
    dlg._save()
    assert app.patches == [{"ui": {"minimize_to_tray": True}}]


def test_missing_devices_show_as_unavailable_and_are_kept(devices) -> None:
    """interface/antiga-dispositivo-indisponivel: microfone e saida ausentes nao viram None ao salvar."""
    devices["mics"], devices["outs"] = [], []
    dlg, app = _dialog()
    assert dlg.cb_mic.currentText() == "Headset (indisponível)" and dlg.cb_mic.currentData() == "Headset"
    assert dlg.cb_out.currentText() == "Fones (indisponível)" and dlg.cb_out.currentData() == "Fones"
    dlg.chk_radio.setChecked(False)
    dlg._save()
    assert app.patches == [{"audio": {"radio_filter": False}}]


def test_present_devices_have_no_unavailable_item(devices) -> None:
    """interface/antiga-dispositivo-indisponivel: com o dispositivo presente, a lista e so a do sistema."""
    dlg, _app = _dialog()
    assert [dlg.cb_mic.itemText(i) for i in range(dlg.cb_mic.count())] == ["Padrão do Windows", "Headset", "Webcam"]
    assert dlg.cb_mic.currentData() == "Headset" and dlg.cb_out.currentData() == "Fones"
    assert dlg.cb_out.count() == 2


def test_choosing_the_default_device_is_the_only_way_to_none(devices) -> None:
    """interface/antiga-dispositivo-indisponivel: so a escolha do usuario troca o salvo pelo padrao."""
    devices["mics"] = []
    dlg, app = _dialog()
    dlg.cb_mic.setCurrentIndex(0)
    dlg._save()
    assert app.patches == [{"voice": {"mic_device": None}}]

    devices["mics"] = list(MICS)
    cfg = _cfg()
    cfg["voice"]["mic_device"] = "Mesa USB"
    dlg, app = _dialog(cfg)
    dlg._select_combo(dlg.cb_mic, "Webcam")
    dlg._save()
    assert app.patches == [{"voice": {"mic_device": "Webcam"}}]


def test_dialog_fields_use_the_shared_ranges(devices) -> None:
    """interface/antiga-faixas-dos-campos: cada campo numerico do dialogo tem a faixa da tabela."""
    dlg, _app = _dialog()
    spins = {
        "voice.energy_threshold": dlg.sp_thresh,
        "audio.piper_speed": dlg.sp_piper_speed,
        "auto_fuel.safety_margin_laps": dlg.sp_af_margin,
        "obs.port": dlg.sp_obs_port,
        "overlays.scale": dlg.sp_ov_scale,
        "overlays.opacity": dlg.sp_ov_opacity,
        "overlays.standings_rows": dlg.sp_st_rows,
        "overlays.relative_each_side": dlg.sp_rel_side,
    }
    assert set(spins) == set(FIELD_RANGES)
    for key, spin in spins.items():
        assert (spin.minimum(), spin.maximum()) == pytest.approx(FIELD_RANGES[key]), key
    assert FIELD_RANGES["audio.piper_speed"] == (0.6, 2.0)
    assert FIELD_RANGES["voice.energy_threshold"] == (0.002, 1.0)
    assert FIELD_RANGES["obs.port"] == (1, 65535)


def test_values_at_the_limits_are_shown_without_truncation(devices) -> None:
    """interface/antiga-faixas-dos-campos: os dois extremos de cada faixa aparecem como foram salvos."""
    for edge in (0, 1):
        cfg = _cfg()
        cfg["voice"]["energy_threshold"] = FIELD_RANGES["voice.energy_threshold"][edge]
        cfg["audio"]["piper_speed"] = FIELD_RANGES["audio.piper_speed"][edge]
        cfg["auto_fuel"]["safety_margin_laps"] = FIELD_RANGES["auto_fuel.safety_margin_laps"][edge]
        cfg["obs"]["port"] = FIELD_RANGES["obs.port"][edge]
        for name in ("scale", "opacity", "standings_rows", "relative_each_side"):
            cfg["overlays"][name] = FIELD_RANGES[f"overlays.{name}"][edge]
        dlg, _app = _dialog(cfg)
        fields = dlg._read_fields()
        assert fields["voice"]["energy_threshold"] == cfg["voice"]["energy_threshold"]
        assert fields["audio"]["piper_speed"] == cfg["audio"]["piper_speed"]
        assert fields["auto_fuel"]["safety_margin_laps"] == cfg["auto_fuel"]["safety_margin_laps"]
        assert fields["obs"]["port"] == cfg["obs"]["port"]
        for name in ("scale", "opacity", "standings_rows", "relative_each_side"):
            assert fields["overlays"][name] == cfg["overlays"][name], name


def test_ranges_match_what_the_overlay_manager_accepts() -> None:
    """interface/antiga-faixas-dos-campos e overlays/limites-da-personalizacao: mesma faixa nos dois lados."""
    low = OverlayManager._merge_config({"scale": 0.01, "opacity": 0.01, "standings_rows": 1, "relative_each_side": 1})
    high = OverlayManager._merge_config({"scale": 99, "opacity": 99, "standings_rows": 99, "relative_each_side": 99})
    for name in ("scale", "opacity", "standings_rows", "relative_each_side"):
        assert (low[name], high[name]) == FIELD_RANGES[f"overlays.{name}"], name


def test_obs_port_range_matches_the_validator() -> None:
    """interface/antiga-faixas-dos-campos e interface/entrada-com-tipo-errado: porta do OBS de 1 a 65535."""
    low, high = FIELD_RANGES["obs.port"]
    _check_settings_patch({"obs": {"port": low}})
    _check_settings_patch({"obs": {"port": high}})
    for outside in (low - 1, high + 1):
        with pytest.raises(ValueError):
            _check_settings_patch({"obs": {"port": outside}})


# --- com o app de verdade


@pytest.fixture
def real_app(tmp_path: Path, monkeypatch, devices):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    cfg = load_settings(Path("config/settings.default.yaml"))
    cfg["ui"] = {"show_discord_card": False}
    cfg["obs"] = {"enabled": False, "port": 14798}
    app = RaceEngineerApp(
        cfg,
        config_path=tmp_path / "settings.yaml",
        env_path=tmp_path / ".env",
        mode="mock",
        dry_run_audio=True,
        enable_voice=False,
    )
    yield app
    app.stop()


def test_ranges_match_what_the_app_accepts(real_app) -> None:
    """interface/antiga-faixas-dos-campos: fora da faixa o app ajusta para o mesmo limite da tabela."""
    app = real_app
    for edge, outside in ((0, -50.0), (1, 50.0)):
        app.apply_settings_update(
            {
                "audio": {"piper_speed": outside},
                "auto_fuel": {"safety_margin_laps": outside},
                "_silent": True,
            }
        )
        assert app.settings["audio"]["piper_speed"] == FIELD_RANGES["audio.piper_speed"][edge]
        assert app.auto_fuel.config.safety_margin_laps == FIELD_RANGES["auto_fuel.safety_margin_laps"][edge]
    app.apply_settings_update({"voice": {"energy_threshold": 0.00001}, "_silent": True})
    assert app.voice.energy_threshold == FIELD_RANGES["voice.energy_threshold"][0]


def test_saved_limits_survive_saving_another_field(real_app) -> None:
    """interface/limites-das-configuracoes: piper_speed 0,6 e 2,0 e sensibilidade 0,002 nao sao truncados."""
    app = real_app
    for speed in (0.6, 2.0):
        app.apply_settings_update({"audio": {"piper_speed": speed}, "voice": {"energy_threshold": 0.002}, "_silent": True})
        dlg = SettingsDialog(app)
        assert dlg.sp_piper_speed.value() == pytest.approx(speed)
        assert dlg.sp_thresh.value() == pytest.approx(0.002)
        dlg.chk_radio.setChecked(not dlg.chk_radio.isChecked())
        dlg._save()
        assert app.settings["audio"]["piper_speed"] == speed
        assert app.voice.energy_threshold == 0.002
        assert app.get_public_settings()["audio"]["piper_speed"] == speed


def test_overlay_turned_on_by_voice_with_the_dialog_open_stays_on(real_app) -> None:
    """interface/antiga-salva-a-diferenca: o que mudou fora com o dialogo aberto nao e revertido."""
    app = real_app
    app.apply_settings_update({"overlays": {"standings": {"enabled": False}, "radar": {"enabled": False}}, "_silent": True})
    dlg = SettingsDialog(app)
    assert dlg._ov_checks["standings"].isChecked() is False
    # como o comando de voz faz: liga o overlay e muda a velocidade da fala com o dialogo aberto
    app.apply_settings_update({"overlays": {"standings": {"enabled": True}}, "audio": {"piper_speed": 1.4}, "_silent": True})
    dlg._ov_checks["radar"].setChecked(True)
    dlg._save()
    assert app.settings["overlays"]["standings"]["enabled"] is True
    assert app.settings["overlays"]["radar"]["enabled"] is True
    assert app.settings["audio"]["piper_speed"] == 1.4
