"""Code review geral (SPEC-20261231-1522): a recusa de configuracao invalida de ponta a ponta, com o app real."""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any, Iterator

import aiohttp
import pytest
import yaml

from src.main import RaceEngineerApp
from src.telemetry.monitor import load_settings
from src.ui.web_bridge import WebUIBridge

ROOT = Path(__file__).resolve().parents[1]

BAD_PATCHES = [
    '{"alerts": null}',
    '{"audio": null}',
    '{"audio": {"volume": 1e999}}',
    '{"obs": {"port": null}}',
    '{"obs": {"port": 70000, "enabled": true}}',
    '{"overlays": {"inputs": "x"}}',
    '{"audio": {"volume": 31}, "alerts": null}',
    "[1]",
]


@pytest.fixture
def served(tmp_path: Path) -> Iterator[tuple[RaceEngineerApp, str]]:
    cfg = load_settings(ROOT / "config" / "settings.default.yaml")
    cfg["obs"] = {"enabled": False, "port": 14894}
    app = RaceEngineerApp(
        cfg, config_path=tmp_path / "settings.yaml", mode="mock", dry_run_audio=True, enable_voice=False
    )
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)
    url = bridge.start()
    try:
        yield app, url
    finally:
        bridge.stop()
        app.stop()


def _patch(url: str, raw: str) -> tuple[int, dict[str, Any]]:
    async def _go() -> tuple[int, dict[str, Any]]:
        async with aiohttp.ClientSession() as session:
            async with session.patch(
                f"{url}api/settings", data=raw, headers={"Content-Type": "application/json"}
            ) as r:
                return r.status, await r.json()

    return asyncio.run(_go())


@pytest.mark.parametrize("raw", BAD_PATCHES)
def test_patch_invalido_responde_400_e_nao_aplica_nada(served, raw: str) -> None:
    # interface/entrada-com-tipo-errado
    app, url = served
    before = yaml.safe_dump(app.get_public_settings(), sort_keys=True)
    obs_port = app.obs_server.port
    disk = app.config_path.read_text(encoding="utf-8") if app.config_path.exists() else None

    status, body = _patch(url, raw)

    assert status == 400
    assert body["ok"] is False and body["error"]
    assert yaml.safe_dump(app.get_public_settings(), sort_keys=True) == before
    assert app.obs_server.port == obs_port
    assert (app.config_path.read_text(encoding="utf-8") if app.config_path.exists() else None) == disk


def test_patch_valido_depois_de_uma_recusa_e_aplicado(served) -> None:
    # interface/entrada-com-tipo-errado: a recusa nao deixa o app travado nem pela metade
    app, url = served
    assert _patch(url, '{"audio": null}')[0] == 400
    status, body = _patch(url, '{"audio": {"volume": 42}}')
    assert status == 200
    assert app.get_public_settings()["audio"]["volume"] == 42
    assert yaml.safe_load(app.config_path.read_text(encoding="utf-8"))["audio"]["volume"] == 42


@pytest.mark.parametrize("value", ["nan", "inf", "-inf", "1e999"])
def test_pit_fuel_nao_finito_no_terminal_nao_anuncia_ajuste(served, capsys, value: str) -> None:
    # entrega box-menores: o valor recusado nao vira "Combustível ajustado para nan L"
    app, _url = served
    sent_before = list(app.pit.history) if hasattr(app.pit, "history") else None
    app._handle_pit_command(f"/pit fuel {value}", app.latest_state)
    out = capsys.readouterr().out
    assert "Uso: /pit fuel" in out
    assert "ajustado" not in out
    if sent_before is not None:
        assert list(app.pit.history) == sent_before


# --- achados da revisao independente


def _bad_settings(tmp_path: Path) -> Path:
    path = tmp_path / "settings.yaml"
    path.write_text("audio: [volume: 1\n  x", encoding="utf-8")
    return path


def test_settings_ilegivel_e_avisado_no_feed_ao_abrir(tmp_path: Path, capsys) -> None:
    # distribuicao/settings-invalido-nao-trava: o aviso chega ao piloto, nao so ao log
    from src import main as main_mod
    from src.telemetry import monitor

    path = _bad_settings(tmp_path)
    cfg = load_settings(path)
    assert (tmp_path / "settings.yaml.corrompido").is_file()
    assert monitor.LAST_SETTINGS_RECOVERY and "settings.yaml.corrompido" in monitor.LAST_SETTINGS_RECOVERY

    cfg["obs"] = {"enabled": False, "port": 14895}
    app = RaceEngineerApp(cfg, config_path=path, mode="mock", dry_run_audio=True, enable_voice=False)
    try:
        assert main_mod.announce_settings_recovery(app) is True
        assert any("settings.yaml.corrompido" in item.get("text", "") for item in app.get_recent_feed())
        assert "settings.yaml.corrompido" in capsys.readouterr().out
        # avisa uma vez so
        assert main_mod.announce_settings_recovery(app) is False
    finally:
        app.stop()


def test_settings_valido_que_nao_pode_ser_lido_nao_e_trocado_pelos_padroes(tmp_path: Path, monkeypatch) -> None:
    # distribuicao/settings-invalido-nao-trava: arquivo em uso nao e arquivo corrompido
    from src.telemetry import monitor

    path = tmp_path / "settings.yaml"
    path.write_text("audio:\n  volume: 77\n", encoding="utf-8")
    monkeypatch.setattr(monitor, "LAST_SETTINGS_RECOVERY", None)
    real_open = Path.open

    def _locked(self: Path, *args, **kwargs):
        if self == path:
            raise PermissionError("em uso por outro programa")
        return real_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", _locked)
    with pytest.raises(PermissionError):
        load_settings(path)
    monkeypatch.undo()

    assert not (tmp_path / "settings.yaml.corrompido").exists()
    assert path.read_text(encoding="utf-8") == "audio:\n  volume: 77\n"


def test_settings_ilegivel_sem_conseguir_guardar_a_copia_fica_intocado(tmp_path: Path, monkeypatch) -> None:
    # distribuicao/settings-invalido-nao-trava: sem a copia guardada nada e recriado por cima
    from src.telemetry import monitor

    path = _bad_settings(tmp_path)
    original = path.read_text(encoding="utf-8")
    monkeypatch.setattr(monitor, "LAST_SETTINGS_RECOVERY", None)

    def _no_replace(*_args, **_kwargs):
        raise PermissionError("antivirus segurando o arquivo")

    monkeypatch.setattr(monitor.os, "replace", _no_replace)
    with pytest.raises(PermissionError):
        load_settings(path)

    assert path.read_text(encoding="utf-8") == original
    assert monitor.LAST_SETTINGS_RECOVERY is None


def test_env_que_nao_grava_volta_como_aviso_e_nao_como_tudo_salvo(served, monkeypatch) -> None:
    # ia/env-gravado-inteiro + interface/falha-de-carga-aparece: a tela so limpa as chaves digitadas se o app gravou
    import src.main as main_mod

    app, url = served

    def _fail(*_args, **_kwargs):
        raise PermissionError(13, "Permission denied", str(Path("C:/Users/fulano/apex/.env")))

    for name in ("save_env_api_keys", "save_env_provider_keys"):
        if hasattr(main_mod, name):
            monkeypatch.setattr(main_mod, name, _fail)

    status, body = _patch(
        url, '{"audio": {"volume": 37}, "ai": {"providers": {"groq": {"add_keys": ["gsk_TESTE1111aaaa"]}}}}'
    )

    assert status == 200
    assert "não foram gravadas" in body["warning"]
    assert "fulano" not in body["warning"]
    assert app.get_public_settings()["audio"]["volume"] == 37
    feed = " ".join(item.get("text", "") for item in app.get_recent_feed())
    assert "PermissionError" in feed and "fulano" not in feed and "gsk_TESTE1111aaaa" not in feed

    # o salvamento seguinte, sem chave, nao herda o aviso
    status, body = _patch(url, '{"audio": {"volume": 38}}')
    assert status == 200 and "warning" not in body


def test_tela_de_configuracoes_trata_o_aviso_de_salvamento_parcial() -> None:
    # interface/falha-de-carga-aparece: com aviso, as chaves digitadas ficam e "salvas" nao aparece
    source = (ROOT / "frontend/src/views/SettingsView.tsx").read_text(encoding="utf-8")
    guard = source.index("if (!saveWarning) {")
    clear = source.index("setAiNewKeys((prev) => withoutSentKeys(prev, sent.newKeys));", guard)
    assert clear - guard < 60
    assert source.index("showSaveError(saveWarning);") < source.index("setSavedMsg('Salvo')")


def test_temporario_do_env_fica_fora_do_git() -> None:
    # projeto/chave-so-no-env: o temporario da gravacao atomica leva as chaves reais
    lines = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert ".env.*.tmp" in lines and "config/settings.yaml.corrompido" in lines
