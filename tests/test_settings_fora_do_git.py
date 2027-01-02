"""O settings.yaml e do usuario: fica fora do Git, nasce do padrao quando falta e nao entra no pacote."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import venv
from pathlib import Path

import pytest

import src.main as main_mod
from src.telemetry import monitor

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_YAML = ROOT / "config" / "settings.default.yaml"
USER_TEXT = "audio:\n  voice: escolhida-pelo-usuario\n"


class _Parou(Exception):
    """Interrompe o utilitario logo depois de ele garantir o arquivo."""


# ---------------------------------------------------------------- fora do git


def test_settings_yaml_is_ignored_and_not_tracked() -> None:
    """distribuicao/settings-fora-do-git: ignorado no .gitignore e ausente do indice; o padrao segue versionado."""
    lines = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "config/settings.yaml" in lines
    assert DEFAULT_YAML.is_file()
    if shutil.which("git") is None or not (ROOT / ".git").exists():
        pytest.skip("sem git ou fora de um clone: so o .gitignore pode ser conferido")
    tracked = subprocess.run(
        ["git", "ls-files", "--", "config"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.split()
    assert "config/settings.default.yaml" in tracked
    assert "config/settings.yaml" not in tracked


def test_no_test_reads_the_machine_settings() -> None:
    """distribuicao/settings-fora-do-git: num clone limpo o arquivo nao existe, entao nenhum teste pode le-lo."""
    name = "settings" + ".yaml"
    reads = re.compile(
        r"""(?:Path\(\s*["']config/%s["']\s*\)|ROOT\s*/\s*["']config["']\s*/\s*["']%s["']|ROOT\s*/\s*["']config/%s["'])"""
        % (re.escape(name), re.escape(name), re.escape(name))
    )
    offenders = [
        f"{path.name}:{number}"
        for path in sorted((ROOT / "tests").glob("*.py"))
        if path.name != Path(__file__).name  # este arquivo so compara o caminho devolvido, em pasta temporaria
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if reads.search(line)
    ]
    assert offenders == []


# ---------------------------------------------------------- nasce do padrao


def test_missing_settings_is_born_from_the_default(tmp_path: Path) -> None:
    """distribuicao/settings-nasce-do-padrao: copia byte a byte, criando a pasta que faltar."""
    cfg = tmp_path / "nova" / "config" / "settings.yaml"
    assert monitor.ensure_settings_file(cfg) is True
    assert cfg.read_bytes() == DEFAULT_YAML.read_bytes()
    assert monitor.load_settings(cfg) == monitor.load_settings(DEFAULT_YAML)
    # Segunda chamada: ja existe, nada muda
    assert monitor.ensure_settings_file(cfg) is False


def test_existing_settings_is_never_replaced(tmp_path: Path) -> None:
    """distribuicao/settings-nasce-do-padrao: o arquivo do usuario, mesmo vazio, fica como esta."""
    cfg = tmp_path / "settings.yaml"
    cfg.write_text(USER_TEXT, encoding="utf-8")
    assert monitor.ensure_settings_file(cfg) is False
    assert cfg.read_text(encoding="utf-8") == USER_TEXT

    empty = tmp_path / "vazio.yaml"
    empty.write_bytes(b"")
    assert monitor.ensure_settings_file(empty) is False
    assert empty.read_bytes() == b""


def test_without_the_default_nothing_is_created(tmp_path: Path, monkeypatch) -> None:
    """distribuicao/settings-nasce-do-padrao: sem o padrao nao nasce arquivo nem pasta, e o app abre sem configuracao."""
    monkeypatch.setattr(monitor, "get_resource_path", lambda *parts: tmp_path / "nao-existe" / parts[-1])
    cfg = tmp_path / "config" / "settings.yaml"
    assert monitor.ensure_settings_file(cfg) is False
    assert not cfg.parent.exists()
    assert monitor.load_settings(cfg) == {}


def test_source_run_creates_settings_in_the_working_folder(tmp_path: Path, monkeypatch) -> None:
    """distribuicao/settings-nasce-do-padrao: `python -m src.main` em codigo-fonte, sem --config e com --config."""
    monkeypatch.setattr(main_mod, "is_frozen", lambda: False)
    monkeypatch.chdir(tmp_path)

    cfg_path, env_path = main_mod._resolve_runtime_paths(None)
    assert (cfg_path, env_path) == (Path("config/settings.yaml"), Path(".env"))
    assert (tmp_path / "config" / "settings.yaml").read_bytes() == DEFAULT_YAML.read_bytes()

    other = tmp_path / "outra" / "meu.yaml"
    cfg_path, env_path = main_mod._resolve_runtime_paths(other)
    assert (cfg_path, env_path) == (other, other.parent / ".env")
    assert other.read_bytes() == DEFAULT_YAML.read_bytes()


def test_source_run_keeps_the_user_settings(tmp_path: Path, monkeypatch) -> None:
    """distribuicao/settings-nasce-do-padrao: quem ja tem o arquivo abre com ele."""
    monkeypatch.setattr(main_mod, "is_frozen", lambda: False)
    monkeypatch.chdir(tmp_path)
    cfg = tmp_path / "config" / "settings.yaml"
    cfg.parent.mkdir()
    cfg.write_text(USER_TEXT, encoding="utf-8")

    main_mod._resolve_runtime_paths(None)
    assert cfg.read_text(encoding="utf-8") == USER_TEXT


def test_packaged_run_creates_settings_in_user_data(tmp_path: Path, monkeypatch) -> None:
    """distribuicao/settings-nasce-do-padrao e distribuicao/pasta-de-dados: empacotado, nasce em user_data e nao e trocado depois."""
    monkeypatch.setattr(main_mod, "is_frozen", lambda: True)
    monkeypatch.setattr(main_mod, "get_user_data_dir", lambda: tmp_path)

    cfg_path, env_path = main_mod._resolve_runtime_paths(None)
    assert (cfg_path, env_path) == (tmp_path / "config" / "settings.yaml", tmp_path / ".env")
    assert cfg_path.read_bytes() == DEFAULT_YAML.read_bytes()

    cfg_path.write_text(USER_TEXT, encoding="utf-8")
    main_mod._resolve_runtime_paths(None)
    assert cfg_path.read_text(encoding="utf-8") == USER_TEXT


@pytest.mark.parametrize("module_name", ["src.telemetry.monitor", "src.audio.tts_client"])
def test_terminal_tools_create_settings_before_reading(tmp_path: Path, monkeypatch, module_name: str) -> None:
    """distribuicao/settings-nasce-do-padrao: os dois utilitarios de terminal garantem o arquivo antes de ler."""
    import importlib

    module = importlib.import_module(module_name)
    cfg = tmp_path / "config" / "settings.yaml"
    seen: list[bytes] = []

    def fake_load(path: Path) -> dict:
        seen.append(Path(path).read_bytes() if Path(path).exists() else b"<ausente>")
        raise _Parou

    monkeypatch.setattr(monitor, "load_settings", fake_load)
    monkeypatch.setattr(sys, "argv", [module_name, "--config", str(cfg)])
    with pytest.raises(_Parou):
        module.main()
    assert seen == [DEFAULT_YAML.read_bytes()]


# ------------------------------------------------------------------ o .bat


@pytest.fixture(scope="module")
def bat_project(tmp_path_factory) -> Path:
    """Pasta minima do projeto, com .venv de verdade e um src.main que so imprime os argumentos."""
    root = tmp_path_factory.mktemp("bat")
    for name in ("abrir_engenheiro.bat", "abrir_engenheiro_mock.bat"):
        shutil.copy(ROOT / name, root / name)
    for rel in ("src/__init__.py", "src/preflight.py", "requirements.txt", ".env"):
        (root / rel).parent.mkdir(exist_ok=True)
        (root / rel).write_text("", encoding="utf-8")
    (root / "src/main.py").write_text("import sys; print('APP', *sys.argv[1:])", encoding="utf-8")
    (root / "config").mkdir()
    venv.create(root / ".venv", with_pip=False)
    return root


def _run_bat(root: Path, *args: str) -> tuple[int, str]:
    result = subprocess.run(
        ["cmd.exe", "/d", "/c", str(root / "abrir_engenheiro.bat"), "--mode", "mock", *args],
        cwd=root,
        capture_output=True,
        stdin=subprocess.DEVNULL,
        timeout=60,
    )
    return result.returncode, (result.stdout + result.stderr).decode("utf-8", errors="replace")


def _reset_config(root: Path, *, default: str | None, user: str | None) -> tuple[Path, Path]:
    default_path, user_path = root / "config" / "settings.default.yaml", root / "config" / "settings.yaml"
    for path, text in ((default_path, default), (user_path, user)):
        path.unlink(missing_ok=True)
        if text is not None:
            path.write_text(text, encoding="utf-8")
    return default_path, user_path


@pytest.mark.skipif(sys.platform != "win32", reason="launcher .bat so existe no Windows")
def test_bat_creates_settings_from_the_default(bat_project: Path) -> None:
    """distribuicao/settings-nasce-do-padrao: clone limpo, o .bat cria o arquivo e abre o app."""
    default_path, user_path = _reset_config(bat_project, default="telemetry:\n  mode: auto\n", user=None)
    code, output = _run_bat(bat_project)
    assert code == 0, output
    assert "APP --mode mock" in output
    assert user_path.read_bytes() == default_path.read_bytes()
    assert "Configuracao criada" in output


def test_bat_tenta_instalar_o_iracing_e_abre_mesmo_sem_ele(bat_project: Path) -> None:
    """distribuicao/codigos-do-preflight: falta so a pyirsdk; com --check-only nada e instalado."""
    _reset_config(bat_project, default="telemetry:\n  mode: auto\n", user=USER_TEXT)
    check, pip = bat_project / "src/preflight.py", bat_project / "pip.py"
    check.write_text("import sys; sys.exit(1 if '--iracing' in sys.argv else 0)", encoding="utf-8")
    # o codigo de saida vem de um arquivo: reescrever o pip.py no mesmo segundo reaproveitaria o .pyc
    exit_code = bat_project / "pip_code.txt"
    pip.write_text("import sys; print('PIP', *sys.argv[1:]); sys.exit(int(open('pip_code.txt').read()))", encoding="utf-8")
    try:
        for pip_code, warned in (("0", False), ("1", True)):
            exit_code.write_text(pip_code, encoding="utf-8")
            code, output = _run_bat(bat_project)
            assert code == 0 and "PIP install -r requirements.txt" in output and "APP --mode mock" in output, output
            assert ("[AVISO]" in output) is warned
        code, output = _run_bat(bat_project, "--check-only")
        assert code == 0 and "PIP" not in output
    finally:
        check.write_text("", encoding="utf-8")
        pip.unlink()
        exit_code.unlink()


@pytest.mark.skipif(sys.platform != "win32", reason="launcher .bat so existe no Windows")
def test_bat_keeps_the_existing_settings(bat_project: Path) -> None:
    """distribuicao/settings-nasce-do-padrao: o .bat nao troca o arquivo que ja existe."""
    _, user_path = _reset_config(bat_project, default="telemetry:\n  mode: auto\n", user=USER_TEXT)
    code, output = _run_bat(bat_project)
    assert code == 0, output
    assert "APP --mode mock" in output
    assert user_path.read_text(encoding="utf-8") == USER_TEXT
    assert "Configuracao criada" not in output


@pytest.mark.skipif(sys.platform != "win32", reason="launcher .bat so existe no Windows")
def test_bat_check_only_creates_nothing(bat_project: Path) -> None:
    """distribuicao/settings-nasce-do-padrao e distribuicao/codigos-do-preflight: --check-only passa sem criar o arquivo."""
    _, user_path = _reset_config(bat_project, default="telemetry:\n  mode: auto\n", user=None)
    code, output = _run_bat(bat_project, "--check-only")
    assert code == 0, output
    assert "[OK] Tudo pronto." in output
    assert "APP" not in output
    assert not user_path.exists()


@pytest.mark.skipif(sys.platform != "win32", reason="launcher .bat so existe no Windows")
def test_bat_without_the_default_is_an_incomplete_project(bat_project: Path) -> None:
    """distribuicao/settings-nasce-do-padrao: sem settings.default.yaml o .bat recusa, mesmo com settings.yaml presente."""
    _, user_path = _reset_config(bat_project, default=None, user=USER_TEXT)
    code, output = _run_bat(bat_project, "--check-only")
    assert code == 1, output
    assert "Arquivos do projeto nao encontrados" in output
    assert "APP" not in output
    assert user_path.read_text(encoding="utf-8") == USER_TEXT


def test_bat_keeps_crlf_and_the_new_block_has_no_parenthesis_trap() -> None:
    """distribuicao/settings-nasce-do-padrao: o bloco novo usa goto, sem `if (` com echo dentro (armadilha parenteses-e-crlf-no-bat)."""
    raw = (ROOT / "abrir_engenheiro.bat").read_bytes()
    assert b"\n" not in raw.replace(b"\r\n", b"")
    text = raw.decode("utf-8")
    block = text[text.index(":check_env") : text.index(":after_settings")]
    assert 'copy /y "config\\settings.default.yaml" "config\\settings.yaml"' in block
    assert "(" not in block and ")" not in block


# ------------------------------------------------------------------ a build


def test_build_packs_only_the_default(tmp_path: Path, monkeypatch) -> None:
    """distribuicao/pacote-sem-preferencias-do-dev: vai o padrao, e o settings.yaml da maquina fica de fora."""
    import scripts.build_release as br

    root = tmp_path / "repo"
    (root / "config").mkdir(parents=True)
    (root / "config" / "settings.default.yaml").write_text("padrao: 1\n", encoding="utf-8")
    (root / "config" / "settings.yaml").write_text(USER_TEXT, encoding="utf-8")
    monkeypatch.setattr(br, "ROOT", root)

    staged = br._stage_default_settings(tmp_path / "work")
    assert staged == tmp_path / "work" / "config" / "settings.default.yaml"
    assert staged.read_text(encoding="utf-8") == "padrao: 1\n"
    assert sorted(p.name for p in staged.parent.iterdir()) == ["settings.default.yaml"]


def test_build_fails_without_the_default(tmp_path: Path, monkeypatch) -> None:
    """distribuicao/pacote-sem-preferencias-do-dev: sem o padrao a build falha; o do disco e o do git nao servem de reserva."""
    import scripts.build_release as br

    root = tmp_path / "repo"
    (root / "config").mkdir(parents=True)
    (root / "config" / "settings.yaml").write_text(USER_TEXT, encoding="utf-8")
    monkeypatch.setattr(br, "ROOT", root)
    calls: list[object] = []
    monkeypatch.setattr(br.subprocess, "check_output", lambda *a, **k: calls.append(a) or b"")

    with pytest.raises(FileNotFoundError, match="settings.default.yaml"):
        br._stage_default_settings(tmp_path / "work")
    assert calls == []
    assert not (tmp_path / "work").exists()
    assert "git show" not in (ROOT / "scripts" / "build_release.py").read_text(encoding="utf-8")
