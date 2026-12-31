"""Leitura que sobrevive a erro, aviso de erro na interface v2, atualizacao assinada e codigo de saida."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
import types

import aiohttp
import pytest

import src.main as main_mod
from src.diagnostics.crash_reporter import GlobalCrashManager, build_crash_report, sanitize_text
from src.main import RaceEngineerApp, _TelemetryLoopState
from src.telemetry.monitor import load_settings
from src.telemetry.state import RaceState
from src.ui import web_bridge as bridge_mod
from src.ui.web_bridge import _LAN_ADMIN_ROUTES, WebUIBridge
from src.updater import install_job as job_mod
from src.updater import updater
from src.updater.install_job import UpdateInstallJob, can_install
from src.updater.updater import ReleaseInfo, UpdateCheckResult
from src.version import __version__

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def app(tmp_path: Path):
    cfg = load_settings(ROOT / "config" / "settings.default.yaml")
    app = RaceEngineerApp(
        cfg, config_path=tmp_path / "settings.yaml", mode="mock", dry_run_audio=True, enable_voice=False
    )
    app.reported = []
    app.on_background_error = lambda exc, ctx: app.reported.append((ctx, str(exc)))
    yield app
    app.stop()


def _boom(message: str):
    def fail(*_a, **_k):
        raise RuntimeError(message)

    return fail


# --- ciclo de telemetria


@pytest.mark.parametrize(
    ("target", "method", "stage"),
    [
        ("track_map", "ingest_state", "mapa"),
        ("strategist", "clear_history", "sessao"),
        ("auto_fuel", "evaluate", "auto-fuel"),
        ("lap_analyzer", "record_frame", "coach"),
        ("rules", "evaluate", "alertas"),
    ],
)
def test_error_in_one_stage_spares_the_others(app, monkeypatch, target: str, method: str, stage: str) -> None:
    """telemetria/leitura-sobrevive-a-erro"""
    ran: list[str] = []
    for name in ("_track_map_stage", "_session_stage", "_auto_fuel_stage", "_coach_stage", "_rules_stage"):
        original = getattr(app, name)
        monkeypatch.setattr(app, name, lambda *a, _n=name, _o=original: (ran.append(_n), _o(*a)))
    monkeypatch.setattr(getattr(app, target), method, _boom(stage))
    app.telemetry.connect()
    interval = app._telemetry_tick(_TelemetryLoopState(), 100.0)
    assert len(ran) == 5
    assert app.reported == [(f"Telemetria/{stage}", stage)]
    assert app._latest_state.connected
    assert interval == pytest.approx(1.0 / app.capture_hz)


def test_loop_thread_survives_and_keeps_reading(app, monkeypatch) -> None:
    """telemetria/leitura-sobrevive-a-erro: o ciclo de verdade, com alerta que sempre falha."""
    monkeypatch.setattr(app.rules, "evaluate", _boom("regra"))
    app.telemetry.connect()
    app.start(enable_hotkeys=False)
    end = time.monotonic() + 3.0
    while not app.reported and time.monotonic() < end:
        time.sleep(0.01)
    assert app.reported
    first = app._latest_state
    time.sleep(0.15)
    assert app._loop_thread.is_alive()
    assert app._latest_state is not first


def test_failed_read_is_retried_and_then_counts_as_disconnected(app, monkeypatch) -> None:
    """telemetria/leitura-sobrevive-a-erro: 2 falhas mantem o estado; a 3a desconecta; depois volta."""
    app.telemetry.connect()
    loop = _TelemetryLoopState()
    app._telemetry_tick(loop, 100.0)
    good_read = app.telemetry.read_state
    monkeypatch.setattr(app.telemetry, "read_state", _boom("sdk"))
    for i in range(2):
        assert app._telemetry_tick(loop, 101.0 + i) == 1.0
        assert app._latest_state.connected
    assert app._telemetry_tick(loop, 103.0) == 1.0
    assert not app._latest_state.connected and not loop.was_connected

    monkeypatch.setattr(app.telemetry, "read_state", good_read)
    app._telemetry_tick(loop, 104.0)
    assert app._latest_state.connected and loop.was_connected
    monkeypatch.setattr(app.telemetry, "read_state", _boom("sdk"))
    app._telemetry_tick(loop, 105.0)
    assert app._latest_state.connected  # a contagem recomecou


def test_third_failure_also_clears_what_the_client_accumulated(app, monkeypatch) -> None:
    """telemetria/leitura-sobrevive-a-erro: o cliente da SDK desconecta junto e e religado na volta."""
    calls: list[str] = []
    monkeypatch.setattr(app.telemetry, "read_state", _boom("sdk"))
    monkeypatch.setattr(app.telemetry, "disconnect", lambda: calls.append("disconnect"))
    monkeypatch.setattr(app.telemetry, "connect", lambda: calls.append("connect"))
    loop = _TelemetryLoopState()
    for i in range(3):
        app._telemetry_tick(loop, 100.0 + i)
    assert calls == ["disconnect"]
    app._telemetry_tick(loop, 103.0)
    assert calls == ["disconnect", "connect", "disconnect"]


def test_reading_goes_on_even_if_the_warning_itself_fails(app, monkeypatch) -> None:
    """telemetria/leitura-sobrevive-a-erro: saida fechada nao derruba a leitura."""
    app.on_background_error = _boom("stderr fechado")
    monkeypatch.setattr(app.rules, "evaluate", _boom("regra"))
    app.telemetry.connect()
    app._telemetry_tick(_TelemetryLoopState(), 100.0)
    monkeypatch.setattr(app.telemetry, "read_state", _boom("sdk"))
    assert app._telemetry_tick(_TelemetryLoopState(), 101.0) == 1.0


def test_same_error_is_reported_once_every_five_minutes(app, monkeypatch) -> None:
    """telemetria/erro-repetido-avisa-pouco"""
    clock = [1000.0]
    monkeypatch.setattr(main_mod.time, "monotonic", lambda: clock[0])
    fail = _boom("x")
    app._run_stage("alertas", fail)
    clock[0] += 299.9
    app._run_stage("alertas", fail)
    assert len(app.reported) == 1
    app._run_stage("coach", fail)
    app._run_stage("alertas", lambda: {}["chave"])
    assert len(app.reported) == 3
    clock[0] += 0.2
    app._run_stage("alertas", fail)
    assert len(app.reported) == 4


def test_session_change_still_resets_everything(app, monkeypatch) -> None:
    """telemetria/leitura-sobrevive-a-erro: a divisao em etapas manteve a troca de sessao."""
    resets: list[str] = []
    monkeypatch.setattr(app.auto_fuel, "reset", lambda: resets.append("af"))
    loop = _TelemetryLoopState()
    state = RaceState(connected=True, car_name="a", track_name="b", session_type="Practice", subsession_id=1)
    app._session_stage(loop, state, 1.0)
    app._session_stage(loop, state, 2.0)
    assert resets == ["af"]
    state.session_type = "Race"
    app._session_stage(loop, state, 3.0)
    assert resets == ["af", "af"]
    app._session_stage(loop, RaceState(), 4.0)
    assert resets == ["af"] * 3 and loop.disconnected_since == 4.0


# --- aviso de erro


def _call(bridge: WebUIBridge, *calls: tuple[str, str, dict]) -> list[tuple[int, dict]]:
    async def run():
        out = []
        async with aiohttp.ClientSession() as http:
            for method, path, headers in calls:
                async with http.request(method, bridge.url.rstrip("/") + path, headers=headers) as r:
                    out.append((r.status, await r.json()))
        return out

    return asyncio.run(run())


@pytest.fixture
def bridge(app):
    bridge = WebUIBridge(app)
    bridge.start()
    yield bridge
    bridge.stop()


def test_unexpected_error_reaches_the_panel_until_dismissed(bridge, tmp_path: Path) -> None:
    """interface/aviso-de-erro-inesperado"""
    crash = GlobalCrashManager(log_dir=tmp_path)
    crash.set_ui_handler(bridge.show_crash)
    assert bridge.build_state_payload()["crash_seq"] == 0
    try:
        raise ValueError("falhou em C:\\Users\\Maria Souza\\app\\x.py")
    except ValueError as exc:
        crash.handle_exception(ValueError, exc, exc.__traceback__)
    payload = bridge.build_state_payload()
    assert payload["crash_seq"] == 1
    assert "ValueError" not in json.dumps(payload)  # o estado vai para a rede local

    (_, got), (_, _), (_, after) = _call(
        bridge, ("GET", "/api/crash", {}), ("POST", "/api/crash/dismiss?seq=1", {}), ("GET", "/api/crash", {})
    )
    info = got["crash"]
    assert info["summary"] == "ValueError: falhou em C:\\Users\\<USER>\\app\\x.py"
    assert bridge_mod.is_allowed_external_url(info["issue_url"])
    assert "Maria" not in json.dumps(info) and "Souza" not in json.dumps(info)
    assert (tmp_path / info["log_file"]).is_file()
    assert after == {"crash": None}
    assert bridge.build_state_payload()["crash_seq"] == 0


def test_each_error_waits_its_turn(bridge, tmp_path: Path) -> None:
    """interface/aviso-de-erro-inesperado: dois erros juntos aparecem um de cada vez, cada um com seu log."""
    reports = [build_crash_report(ValueError, ValueError(n), None, log_dir=tmp_path) for n in ("um", "dois")]
    assert len({r.log_path for r in reports}) == 2
    for report in reports:
        bridge.show_crash(report)
    assert bridge.build_state_payload()["crash_seq"] == 1
    # clique no aviso antigo nao fecha o que o piloto ainda nao viu
    calls = [("POST", "/api/crash/dismiss?seq=1", {})] * 2 + [("GET", "/api/crash", {})]
    assert _call(bridge, *calls)[-1][1]["crash"]["summary"] == "ValueError: dois"
    assert bridge.build_state_payload()["crash_seq"] == 2
    foreign = {"Host": "exemplo.com"}
    refused = _call(bridge, ("GET", "/api/crash", foreign), ("POST", "/api/crash/dismiss?seq=2", foreign))
    assert [status for status, _ in refused] == [403, 403]
    assert bridge.build_state_payload()["crash_seq"] == 2


@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        (r"C:\Users\Joao Silva\app\a.py", r"C:\Users\<USER>\app\a.py"),
        (r"C:\Users\joao\app", r"C:\Users\<USER>\app"),
        ("abriu C:/Users/Ana Maria de Sa/x e saiu", "abriu C:/Users/<USER>/x e saiu"),
        (r"pasta C:\Users\joao nao existe", r"pasta C:\Users\<USER> nao existe"),
        (r"'C:\\Users\\Joao Silva\\a'", r"'C:\\Users\\<USER>\\a'"),
        (r"Acesso negado: 'C:\Users\Joao Silva'", r"Acesso negado: 'C:\Users\<USER>'"),
        (r"C:\Users\Joao D'Avila\x", r"C:\Users\<USER>\x"),
        (r"'C:\Users\joao' e 'D:\y'", r"'C:\Users\<USER>' e 'D:\y'"),
    ],
)
def test_user_name_is_masked_even_with_spaces(raw: str, clean: str) -> None:
    """distribuicao/crash-mascarado"""
    assert sanitize_text(raw) == clean


def test_own_user_name_is_masked_in_the_middle_of_a_sentence(monkeypatch) -> None:
    """distribuicao/crash-mascarado: sem barra nem aspa depois, vale o nome desta maquina."""
    from src.diagnostics import crash_reporter

    monkeypatch.setattr(crash_reporter.Path, "home", lambda: Path("C:/Users/Joao Silva"))
    assert sanitize_text(r"pasta C:\Users\joao silva nao existe") == r"pasta C:\Users\<USER> nao existe"
    assert sanitize_text(r"C:\Users\Joao Silva") == r"C:\Users\<USER>"


def test_crash_report_masks_message_and_link() -> None:
    """distribuicao/crash-mascarado"""
    report = build_crash_report(OSError, OSError(r"C:\Users\Joao Silva\x"), None, log_dir=None)
    assert "Silva" not in report.issue_url + report.issue_body + report.issue_title + report.traceback_text


# --- atualizacao

RELEASE = ReleaseInfo(
    version="9.9.9", tag_name="v9.9.9", title="t", changelog="c", release_url="https://github.com/x",
    installer_name="ApexAI-Setup.exe", installer_url="https://x/s.exe", manifest_url="https://x/m.json",
)


@pytest.fixture
def release(monkeypatch, tmp_path: Path):
    """Release falsa com o app empacotado; cada campo pode ser trocado pelo teste."""
    fake = types.SimpleNamespace(
        check=UpdateCheckResult(True, __version__, RELEASE), download=None, opened=[], gate=threading.Event()
    )
    fake.gate.set()

    def download(rel, *, on_stage, on_progress):
        assert rel is fake.check.release
        on_stage("Baixando")
        on_progress(50, 200)
        assert fake.gate.wait(5.0)
        if fake.download is not None:
            raise fake.download
        return tmp_path / "setup.exe"

    monkeypatch.setattr(job_mod, "is_frozen", lambda: True)
    monkeypatch.setattr(updater, "check_for_updates", lambda: fake.check)
    monkeypatch.setattr(bridge_mod, "check_for_updates", lambda: fake.check)
    monkeypatch.setattr(updater, "download_and_verify_update", download)
    monkeypatch.setattr(updater, "launch_verified_installer", fake.opened.append)
    return fake


def _finish(job: UpdateInstallJob) -> dict:
    end = time.monotonic() + 5.0
    while job.status()["phase"] == "running" and time.monotonic() < end:
        time.sleep(0.01)
    return job.status()


def _wait_quit(quits: list) -> bool:
    end = time.monotonic() + 2.0
    while not quits and time.monotonic() < end:
        time.sleep(0.01)
    return bool(quits)


def test_update_downloads_opens_the_installer_and_quits(release, tmp_path: Path) -> None:
    """distribuicao/atualizar-pela-interface + distribuicao/instalar-so-pelo-pc: uma por vez."""
    release.gate.clear()
    quits: list[int] = []
    job = UpdateInstallJob()
    assert job.start(lambda: quits.append(1))
    assert not job.start(None)
    end = time.monotonic() + 3.0
    while job.status()["progress_pct"] is None and time.monotonic() < end:
        time.sleep(0.01)
    assert (job.status()["stage"], job.status()["progress_pct"]) == ("Baixando", 25)
    assert release.opened == [] and quits == []
    release.gate.set()
    assert _finish(job)["phase"] == "done"
    assert _wait_quit(quits)
    assert release.opened == [tmp_path / "setup.exe"]
    assert not job.start(None)


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"download": RuntimeError("Atualização BLOQUEADA: assinatura inválida")}, "BLOQUEADA"),
        ({"check": UpdateCheckResult(False, "1", error="Sem conexão com GitHub Releases")}, "Sem conexão"),
        ({"check": UpdateCheckResult(False, "1", RELEASE)}, "versão mais recente"),
        ({"check": UpdateCheckResult(True, "1", ReleaseInfo("9.9.9", "v", "t", "c", "u"))}, "página do GitHub"),
    ],
)
def test_failed_update_installs_nothing_and_can_be_retried(release, change: dict, reason: str) -> None:
    """distribuicao/atualizar-pela-interface: nada e aberto e o app continua."""
    before = dict(vars(release))
    vars(release).update(change)
    quits: list[int] = []
    job = UpdateInstallJob()
    job.start(lambda: quits.append(1))
    status = _finish(job)
    assert status["phase"] == "error" and reason in status["error"]
    assert release.opened == [] and quits == []
    vars(release).update(before)
    assert job.start(None)
    assert _finish(job) == {"phase": "done", "stage": "O app vai fechar e reabrir atualizado.", "progress_pct": 100, "error": None}


def test_installer_that_does_not_open_keeps_the_app(release, monkeypatch) -> None:
    """distribuicao/atualizar-pela-interface"""
    monkeypatch.setattr(updater, "launch_verified_installer", _boom("bloqueado pelo Windows"))
    quits: list[int] = []
    job = UpdateInstallJob()
    job.start(lambda: quits.append(1))
    assert _finish(job)["error"] == "bloqueado pelo Windows"
    assert quits == []


def test_source_code_and_unsigned_release_only_offer_the_page(release, monkeypatch) -> None:
    """distribuicao/codigo-fonte-nao-instala + distribuicao/atualizar-pela-interface"""
    assert can_install(RELEASE)
    assert not can_install(None)
    assert not can_install(ReleaseInfo("9.9.9", "v", "t", "c", "u", installer_url="https://x/s.exe"))
    assert not can_install(ReleaseInfo("9.9.9", "v", "t", "c", "u", manifest_url="https://x/m.json"))
    monkeypatch.setattr(job_mod, "is_frozen", lambda: False)
    assert not can_install(RELEASE)
    job = UpdateInstallJob()
    job.start(None)
    assert _finish(job)["phase"] == "error" and release.opened == []


def test_install_request_only_from_the_app_window(bridge, release) -> None:
    """distribuicao/instalar-so-pelo-pc"""
    quits: list[int] = []
    bridge.set_quit_callback(lambda: quits.append(1))
    ok = {"X-Apex-Action": "install-update"}
    refused = _call(
        bridge,
        ("POST", "/api/updates/install", {}),
        ("POST", "/api/updates/install", {**ok, "Host": "exemplo.com"}),
        ("GET", "/api/updates/status", {}),
    )
    assert [s for s, _ in refused] == [403, 403, 200]
    assert refused[2][1]["phase"] == "idle"
    assert _call(bridge, ("GET", "/api/updates/check", {}))[0][1]["can_install"] is True

    release.gate.clear()
    first, second = _call(bridge, ("POST", "/api/updates/install", ok), ("POST", "/api/updates/install", ok))
    assert (first[0], second[0]) == (200, 409)
    release.gate.set()
    assert _wait_quit(quits)
    for route in (("POST", "/api/updates/install"), ("GET", "/api/updates/status"), ("GET", "/api/crash"),
                  ("POST", "/api/crash/dismiss")):
        assert route in _LAN_ADMIN_ROUTES


# --- codigo de saida, versao e README


def _run_main(monkeypatch, tmp_path: Path, failure: BaseException | None) -> int:
    class FakeApp:
        def __init__(self, **_k) -> None:
            if failure is not None:
                raise failure
            self.audio = types.SimpleNamespace(wait_until_idle=lambda timeout: True)

        start = stop = handle_command = lambda self, *a, **k: None

    monkeypatch.setattr(main_mod, "RaceEngineerApp", FakeApp)
    monkeypatch.setattr(main_mod, "migrate_settings_for_offline_voice", lambda _s: False)
    monkeypatch.setattr(main_mod, "get_user_data_dir", lambda: tmp_path)
    monkeypatch.setattr(main_mod, "_enable_native_faulthandler", lambda: None)
    cfg = tmp_path / "settings.yaml"
    cfg.write_text((ROOT / "config/settings.default.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["apex", "--ask", "oi", "--config", str(cfg)])
    try:
        main_mod.main()
    except SystemExit as exc:
        return int(exc.code or 0)
    return 0


def test_fatal_failure_exits_with_code_one(monkeypatch, tmp_path: Path) -> None:
    """distribuicao/falha-fatal-sai-com-erro"""
    assert _run_main(monkeypatch, tmp_path, RuntimeError("fatal")) == 1
    assert list((tmp_path / "logs" / "crashes").glob("crash_*.log"))
    assert _run_main(monkeypatch, tmp_path, KeyboardInterrupt()) == 0
    assert _run_main(monkeypatch, tmp_path, None) == 0


def test_bat_warns_and_waits_on_error_code() -> None:
    """distribuicao/falha-fatal-sai-com-erro"""
    bat = (ROOT / "abrir_engenheiro.bat").read_text(encoding="utf-8")
    tail = bat[bat.index('set "EXIT_CODE=%errorlevel%"') :]
    assert re.search(r'if not "%EXIT_CODE%"=="0" \(.*?pause\s*\)\s*exit /b %EXIT_CODE%', tail, re.S)


def test_version_and_readme_counts_match_the_code() -> None:
    """distribuicao/versao-unica"""
    from src.obs.overlay_server import OBS_OVERLAY_SPECS

    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r'^version = "(.+)"', pyproject, re.M).group(1) == __version__
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    overlays = {int(n) for n in re.findall(r"(\d+) overlays", readme, re.I)}
    sources = {int(n) for n in re.findall(r"(\d+) (?:fontes OBS|Browser Sources|arquivos HTML)", readme)}
    assert overlays == {len(main_mod._ALL_OVERLAY_IDS)}
    assert sources == {len(OBS_OVERLAY_SPECS)}
    for oid, *_ in OBS_OVERLAY_SPECS:
        assert f"obs/{oid}.html" in readme


def test_old_installer_is_gone() -> None:
    """Entrega instalador-antigo."""
    assert not (ROOT / "scripts" / "installer_gui.py").exists()
    out = subprocess.run(["git", "grep", "-l", "installer_gui", "--", "src", "scripts", "README.md"],
                         cwd=ROOT, capture_output=True, text=True)
    assert out.stdout == ""
