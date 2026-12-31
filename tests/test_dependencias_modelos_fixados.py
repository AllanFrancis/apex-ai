"""Dependencias com teto, modelos embutidos de revisao fixa com SHA-256 e desinstalacao com o app aberto."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import hashlib
from importlib import metadata
import inspect
import io
from pathlib import Path
import re
import sys
import types
import uuid

from packaging.requirements import Requirement
import pytest

import scripts.build_release as br
from scripts import fetch_models as fm
from src import main as main_mod
from src.diagnostics import single_instance

ROOT = Path(__file__).resolve().parents[1]
ISS = (ROOT / "scripts" / "apex_ai_installer.iss").read_text(encoding="utf-8")
SIX = (
    "piper/pt_BR-faber-medium.onnx",
    "piper/pt_BR-faber-medium.onnx.json",
    "whisper/base/config.json",
    "whisper/base/model.bin",
    "whisper/base/tokenizer.json",
    "whisper/base/vocabulary.txt",
)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _content(rel: str) -> bytes:
    return f"conteudo de {rel}".encode()


@pytest.fixture
def fake_table(monkeypatch) -> dict[str, str]:
    """Troca a tabela real por hashes de arquivos pequenos, para exercitar a conferencia sem os modelos."""
    table = {rel: _sha(_content(rel)) for rel in SIX}
    monkeypatch.setattr(fm, "MODEL_SHA256", table)
    return table


def _write_models(models_dir: Path, *, skip: str | None = None, alter: str | None = None) -> Path:
    for rel in SIX:
        if rel == skip:
            continue
        dest = models_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(_content(rel) + (b"!" if rel == alter else b""))
    return models_dir


# ---------------------------------------------------------------- distribuicao/modelos-embutidos


def test_models_come_from_a_fixed_commit_never_from_main() -> None:
    """distribuicao/modelos-embutidos: a voz e o Whisper apontam para um commit de 40 digitos, nao para `main`."""
    for revision in (fm.PIPER_REVISION, fm.WHISPER_REVISION):
        assert re.fullmatch(r"[0-9a-f]{40}", revision)
    assert f"/resolve/{fm.PIPER_REVISION}/" in fm.PIPER_BASE_URL
    assert fm.PIPER_BASE_URL.startswith("https://huggingface.co/rhasspy/piper-voices/")
    assert "resolve/main" not in Path(fm.__file__).read_text(encoding="utf-8")


def test_the_six_bundled_files_have_a_sha256() -> None:
    """distribuicao/modelos-embutidos: os seis arquivos que o instalador leva tem SHA-256 fixado, e so eles."""
    assert sorted(fm.MODEL_SHA256) == sorted(SIX)
    assert all(re.fullmatch(r"[0-9a-f]{64}", sha) for sha in fm.MODEL_SHA256.values())
    assert len(set(fm.MODEL_SHA256.values())) == 6


def test_hash_check_accepts_only_the_exact_content(tmp_path: Path) -> None:
    """distribuicao/modelos-embutidos: um byte a mais, um a menos, vazio ou ausente nao conferem."""
    path = tmp_path / "m.bin"
    data = b"modelo" * 1000
    path.write_bytes(data)
    assert fm.file_sha256(path) == _sha(data)
    assert fm.model_matches(path, _sha(data))
    assert fm.model_matches(path, _sha(data).upper())
    for other in (data + b"x", data[:-1], b""):
        path.write_bytes(other)
        assert not fm.model_matches(path, _sha(data))
    assert not fm.model_matches(tmp_path / "nao-existe.bin", _sha(data))
    assert not fm.model_matches(tmp_path, _sha(data))


def test_whole_folder_is_checked_and_names_what_is_wrong(tmp_path: Path, fake_table) -> None:
    """distribuicao/modelos-embutidos: a conferencia diz qual arquivo falta ou difere e recusa a pasta."""
    ok = _write_models(tmp_path / "ok")
    assert fm.stale_models(ok) == []
    fm.verify_models(ok)

    missing = _write_models(tmp_path / "falta", skip="whisper/base/model.bin")
    assert fm.stale_models(missing) == ["whisper/base/model.bin"]
    altered = _write_models(tmp_path / "difere", alter="piper/pt_BR-faber-medium.onnx")
    assert fm.stale_models(altered) == ["piper/pt_BR-faber-medium.onnx"]
    for folder, name in ((missing, "model.bin"), (altered, "pt_BR-faber-medium.onnx")):
        with pytest.raises(RuntimeError, match=re.escape(name)):
            fm.verify_models(folder)
    assert sorted(fm.stale_models(tmp_path / "vazia")) == sorted(SIX)


class _Urlopen:
    def __init__(self, body: bytes) -> None:
        self.body = body
        self.urls: list[str] = []

    def __call__(self, req, timeout=None):
        self.urls.append(req.full_url)
        return io.BytesIO(self.body)


def test_piper_download_is_kept_only_with_the_expected_hash(tmp_path: Path, monkeypatch) -> None:
    """distribuicao/modelos-embutidos: download com outro conteudo e apagado e a build para; o certo e gravado."""
    good = b"voz" * 500
    dest = tmp_path / "piper" / "voz.onnx"

    bad = _Urlopen(good + b"adulterado")
    monkeypatch.setattr(fm.urllib.request, "urlopen", bad)
    with pytest.raises(RuntimeError, match="nao confere"):
        fm._download_file("https://exemplo.invalid/voz.onnx", dest, _sha(good))
    assert not dest.exists()
    assert list(dest.parent.iterdir()) == []

    right = _Urlopen(good)
    monkeypatch.setattr(fm.urllib.request, "urlopen", right)
    fm._download_file("https://exemplo.invalid/voz.onnx", dest, _sha(good))
    assert dest.read_bytes() == good
    assert [p.name for p in dest.parent.iterdir()] == ["voz.onnx"]

    # Ja presente e conferindo: nao baixa de novo.
    fm._download_file("https://exemplo.invalid/voz.onnx", dest, _sha(good))
    assert len(right.urls) == 1

    # Presente com outro conteudo (mesmo que maior): baixa de novo da revisao fixada e troca.
    dest.write_bytes(good * 3)
    fm._download_file("https://exemplo.invalid/voz.onnx", dest, _sha(good))
    assert len(right.urls) == 2
    assert dest.read_bytes() == good


def test_piper_files_are_requested_at_the_fixed_commit(tmp_path: Path, monkeypatch, fake_table) -> None:
    """distribuicao/modelos-embutidos: os dois arquivos da voz saem do endereco do commit fixado."""
    seen: list[str] = []

    def fake_urlopen(req, timeout=None):
        seen.append(req.full_url)
        return io.BytesIO(_content("piper/" + req.full_url.rsplit("/", 1)[1]))

    monkeypatch.setattr(fm.urllib.request, "urlopen", fake_urlopen)
    onnx = fm.fetch_piper_model(models_dir=tmp_path)
    assert onnx == tmp_path / "piper" / "pt_BR-faber-medium.onnx"
    assert seen == [
        f"https://huggingface.co/rhasspy/piper-voices/resolve/{fm.PIPER_REVISION}/pt/pt_BR/faber/medium/{name}"
        for name in ("pt_BR-faber-medium.onnx", "pt_BR-faber-medium.onnx.json")
    ]


def _fake_hub(monkeypatch, write) -> list[dict]:
    calls: list[dict] = []

    def snapshot_download(**kwargs):
        calls.append(kwargs)
        write(Path(kwargs["local_dir"]))

    monkeypatch.setitem(sys.modules, "huggingface_hub", types.SimpleNamespace(snapshot_download=snapshot_download))
    return calls


def _write_whisper(folder: Path, *, alter: str | None = None) -> None:
    for name in fm.WHISPER_FILES:
        rel = f"whisper/base/{name}"
        (folder / name).write_bytes(_content(rel) + (b"!" if name == alter else b""))


def test_whisper_is_downloaded_at_the_fixed_revision_and_checked(tmp_path: Path, monkeypatch, fake_table) -> None:
    """distribuicao/modelos-embutidos: `snapshot_download` leva `revision` de commit, e o resultado e conferido."""
    calls = _fake_hub(monkeypatch, _write_whisper)
    # Um arquivo antigo, de outro conteudo, nao pode sobreviver nem fazer o download ser pulado.
    stale = tmp_path / "whisper" / "base" / "model.bin"
    stale.parent.mkdir(parents=True)
    stale.write_bytes(b"x" * 4096)

    folder = fm.fetch_whisper_model(models_dir=tmp_path)
    assert len(calls) == 1
    assert calls[0]["revision"] == fm.WHISPER_REVISION
    assert calls[0]["repo_id"] == "Systran/faster-whisper-base"
    assert sorted(calls[0]["allow_patterns"]) == sorted(fm.WHISPER_FILES)
    assert stale.read_bytes() == _content("whisper/base/model.bin")

    # Tudo conferindo: nem chega a importar o hub.
    assert fm.fetch_whisper_model(models_dir=tmp_path) == folder
    assert len(calls) == 1


def test_whisper_with_another_content_is_refused_and_removed(tmp_path: Path, monkeypatch, fake_table) -> None:
    """distribuicao/modelos-embutidos: Whisper baixado com hash errado para a build e nao fica em `models/`."""
    _fake_hub(monkeypatch, lambda folder: _write_whisper(folder, alter="model.bin"))
    with pytest.raises(RuntimeError, match="model.bin"):
        fm.fetch_whisper_model(models_dir=tmp_path)
    folder = tmp_path / "whisper" / "base"
    assert not (folder / "model.bin").exists()
    assert (folder / "config.json").read_bytes() == _content("whisper/base/config.json")


def test_build_refuses_to_package_a_model_with_another_hash(tmp_path: Path, fake_table) -> None:
    """distribuicao/modelos-embutidos: a build confere os seis arquivos que copia, mesmo ja estando em `models/`."""
    good = _write_models(tmp_path / "models")
    staged = br._stage_default_models(good, tmp_path / "staged")
    assert fm.stale_models(staged) == []

    for rel in ("whisper/base/vocabulary.txt", "piper/pt_BR-faber-medium.onnx"):
        bad = _write_models(tmp_path / f"models-{Path(rel).name}", alter=rel)
        with pytest.raises(RuntimeError, match=re.escape(rel)):
            br._stage_default_models(bad, tmp_path / f"staged-{Path(rel).name}")


def test_build_downloads_again_by_hash_not_by_presence() -> None:
    """distribuicao/modelos-embutidos: quem decide baixar de novo e o hash; o tamanho minimo saiu do codigo."""
    build_src = inspect.getsource(br.build_release)
    assert "fetch_models.stale_models(models_dir)" in build_src
    assert build_src.index("fetch_models.stale_models(models_dir)") < build_src.index("_stage_default_models(")
    fetch_src = Path(fm.__file__).read_text(encoding="utf-8")
    assert "st_size >=" not in fetch_src and "min_bytes" not in fetch_src


# ---------------------------------------------------------------- distribuicao/dependencias-com-teto

_LINE = re.compile(r"^([A-Za-z0-9_.-]+)>=(\d+)(?:\.\d+)*,<(\d+)$")


def _requirements(name: str) -> list[str]:
    lines = (ROOT / name).read_text(encoding="utf-8").splitlines()
    return [ln.strip() for ln in lines if ln.strip() and not ln.strip().startswith(("#", "-r"))]


@pytest.mark.parametrize("name", ["requirements.txt", "requirements-build.txt"])
def test_every_dependency_has_a_floor_and_a_major_ceiling(name: str) -> None:
    """distribuicao/dependencias-com-teto: toda linha e `pacote>=X,<N`, com N acima da versao maior minima."""
    lines = _requirements(name)
    assert lines
    for line in lines:
        match = _LINE.match(line)
        assert match, f"{name}: linha sem minimo e teto: {line!r}"
        assert int(match.group(3)) > int(match.group(2)), line


def test_ceiling_never_excludes_what_is_installed_and_tested() -> None:
    """distribuicao/dependencias-com-teto: a versao instalada cabe no intervalo, e a maior seguinte fica de fora."""
    checked: set[str] = set()
    for line in _requirements("requirements.txt") + _requirements("requirements-build.txt"):
        req = Requirement(line)
        try:
            installed = metadata.version(req.name)
        except metadata.PackageNotFoundError:
            continue
        assert req.specifier.contains(installed, prereleases=True), f"{line} exclui a instalada {installed}"
        ceiling = int(_LINE.match(line).group(3))
        assert not req.specifier.contains(f"{ceiling}.0.0"), line
        assert not req.specifier.contains(f"{ceiling + 1}.2.0"), line
        checked.add(req.name.lower())
    assert {"numpy", "pywebview", "pyside6", "google-genai"} <= checked


def test_build_only_tools_are_declared_in_the_build_file() -> None:
    """distribuicao/dependencias-com-teto: Pillow, huggingface_hub e PyInstaller ficam no arquivo da build."""
    raw = (ROOT / "requirements-build.txt").read_text(encoding="utf-8").splitlines()
    assert "-r requirements.txt" in [ln.strip() for ln in raw]
    names = {Requirement(line).name.lower() for line in _requirements("requirements-build.txt")}
    assert names == {"pyinstaller", "pillow", "huggingface_hub"}
    app_names = {Requirement(line).name.lower() for line in _requirements("requirements.txt")}
    assert not (names & app_names)
    # O que cada um declara e de fato o que os scripts importam.
    assert "from PIL import Image" in Path(br.__file__).read_text(encoding="utf-8")
    assert "from huggingface_hub import snapshot_download" in Path(fm.__file__).read_text(encoding="utf-8")


# ---------------------------------------------------------------- distribuicao/desinstalar-com-app-aberto


def _mutex_exists(name: str) -> bool:
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.OpenMutexW.restype = wintypes.HANDLE
    kernel32.OpenMutexW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel32.OpenMutexW(0x00100000, False, name)  # SYNCHRONIZE, como o CheckForMutexes do Inno Setup
    if handle:
        kernel32.CloseHandle(handle)
    return bool(handle)


def test_app_holds_the_mutex_the_uninstaller_looks_for(monkeypatch) -> None:
    """distribuicao/desinstalar-com-app-aberto: o mutex nasce na primeira chamada e fica ate o processo acabar."""
    name = f"ApexAI_Teste_{uuid.uuid4().hex}"
    monkeypatch.setattr(single_instance, "APP_RUNNING_MUTEX", name)
    monkeypatch.setattr(single_instance, "_app_running_handle", None)
    if sys.platform != "win32":
        assert single_instance.hold_app_running_mutex() is False
        return
    assert not _mutex_exists(name)
    try:
        assert single_instance.hold_app_running_mutex() is True
        first = single_instance._app_running_handle
        assert _mutex_exists(name)
        assert single_instance.hold_app_running_mutex() is True
        assert single_instance._app_running_handle == first
        assert _mutex_exists(name)
    finally:
        kernel32 = ctypes.WinDLL("kernel32")
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle(single_instance._app_running_handle)
    assert not _mutex_exists(name)


def test_every_packaged_process_takes_the_mutex_before_choosing_a_mode() -> None:
    """distribuicao/desinstalar-com-app-aberto: so o empacotado cria o mutex, e antes do desvio do host de overlays."""
    src = inspect.getsource(main_mod.main)
    call = src.index("hold_app_running_mutex()")
    guard = src.rindex("if is_frozen():", 0, call)
    assert src[guard:call].count("\n") == 2  # o `if`, o comentario e a chamada: nada entre eles
    assert call < src.index("if args.overlay_host:")
    assert call < src.index("SingleInstanceGuard(")


def _initialize_uninstall() -> str:
    start = ISS.index("function InitializeUninstall(): Boolean;")
    return ISS[start : ISS.index("procedure CurStepChanged", start)]


def test_uninstaller_looks_for_the_same_mutex_name() -> None:
    """distribuicao/desinstalar-com-app-aberto: o nome no `.iss` e o do app, sem prefixo de outra sessao."""
    match = re.search(r'^#define AppRunningMutex "([^"]+)"$', ISS, flags=re.MULTILINE)
    assert match and match.group(1) == single_instance.APP_RUNNING_MUTEX == "ApexAI_Running"
    assert "CheckForMutexes('{#AppRunningMutex}')" in _initialize_uninstall()


def test_uninstaller_does_not_start_while_the_app_is_open() -> None:
    """distribuicao/desinstalar-com-app-aberto: com o mutex presente, repete ou cancela; silencioso espera 10 s."""
    body = _initialize_uninstall()
    assert body.index("Result := True;") < body.index("while CheckForMutexes(")
    # Interativo: so "Repetir" volta a conferir; qualquer outra resposta desiste sem apagar nada.
    assert "MB_RETRYCANCEL) <> IDRETRY then" in body
    assert "bandeja" in body
    # Silencioso: nao abre caixa, espera em passos de 500 ms ate 10 s e desiste.
    silent = body[body.index("if UninstallSilent then") : body.index("else if MsgBox(")]
    assert "if Waited >= 10000 then" in silent and "Sleep(500);" in silent and "Waited := Waited + 500;" in silent
    assert "MsgBox" not in silent
    assert body.count("Result := False;") == 2
    # A instalacao nao usa AppMutex: na atualizacao silenciosa ele cancelaria com o app ainda saindo.
    setup = ISS[ISS.index("[Setup]") : ISS.index("[Languages]")]
    assert "AppMutex" not in setup
    assert "CloseApplications=force" in setup
