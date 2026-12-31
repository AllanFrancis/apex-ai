"""Revisao geral, distribuicao: instancia travada na venv, redirecionamento do download, download incompleto,
tag fora do padrao, settings.yaml invalido e padroes que o codigo ja lia sem estarem declarados."""

from __future__ import annotations

from collections.abc import Iterator
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import inspect
import json
import logging
import os
from pathlib import Path
import sys
import threading
import urllib.request

import pytest
import yaml

from src.actions.auto_fuel import AutoFuelConfig
from src.audio.voice_listener import WakeWordVoiceListener
from src.diagnostics import single_instance
from src.diagnostics.single_instance import SingleInstanceGuard, _is_same_or_expected_process
from src.preflight import REQUIRED_PACKAGES
from src.telemetry import monitor
from src.telemetry.monitor import load_settings
from src.updater import updater
from src.updater.integrity import is_trusted_download_url
from src.updater.updater import ReleaseInfo, check_for_updates, is_newer_version, parse_semver

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_YAML = ROOT / "config" / "settings.default.yaml"
OFFICIAL = "https://github.com/ErikPervious/apex-ai/releases/download/v9.9.0"
PAYLOAD = b"MZ" + bytes(range(256)) * 600  # ~150 KB: mais de um bloco de 64 KB


# --------------------------------------------------------------------------------------------------------------
# distribuicao/instancia-nova-substitui-antiga
# --------------------------------------------------------------------------------------------------------------


def _written_exe(tmp_path: Path) -> str:
    guard = SingleInstanceGuard(lock_file=tmp_path / "apex_ai.instance.json", scan_frozen_siblings=False)
    guard._write_lock_data(mode="mock")
    return json.loads(guard.lock_file.read_text(encoding="utf-8"))["exe"]


@pytest.mark.skipif(sys.platform != "win32", reason="a imagem do processo so e conferida no Windows")
def test_instance_file_keeps_the_real_process_image_even_in_a_venv(tmp_path: Path) -> None:
    """distribuicao/instancia-nova-substitui-antiga: o que fica gravado e o que o Windows diz que o processo e."""
    exe = _written_exe(tmp_path)
    # Era aqui que falhava: na venv, sys.executable e o lancador e nunca batia com a imagem do processo
    assert _is_same_or_expected_process(os.getpid(), exe) is True
    assert single_instance._normalize_exe_path(exe) == single_instance._normalize_exe_path(
        single_instance._get_process_image_path(os.getpid())
    )


@pytest.mark.skipif(sys.platform != "win32", reason="a imagem do processo so e conferida no Windows")
def test_other_program_with_the_same_pid_is_still_spared(tmp_path: Path) -> None:
    """distribuicao/instancia-nova-substitui-antiga: outro executavel no mesmo PID continua sem ser encerrado."""
    assert _is_same_or_expected_process(os.getpid(), r"C:\Windows\notepad.exe") is False
    assert _is_same_or_expected_process(os.getpid(), None) is False
    assert _is_same_or_expected_process(os.getpid(), "") is False


def test_instance_file_falls_back_to_the_interpreter_path(tmp_path: Path, monkeypatch) -> None:
    """distribuicao/instancia-nova-substitui-antiga: sem resposta do sistema, vale o caminho do interpretador."""
    monkeypatch.setattr(single_instance, "_get_process_image_path", lambda _pid: None)
    assert _written_exe(tmp_path) == str(Path(sys.executable).resolve())


# --------------------------------------------------------------------------------------------------------------
# distribuicao/download-so-do-github-oficial
# --------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/ErikPervious/apex-ai/releases/../../../evil/repo/releases/download/v1/x.exe",
        "https://github.com/ErikPervious/apex-ai/releases/download/../../../../evil/x.exe",
        "https://github.com/ErikPervious/apex-ai/releases/%2e%2e/%2e%2e/%2e%2e/evil/repo/x.exe",
        "https://github.com/ErikPervious/apex-ai/releases/%2E%2E/x.exe",
        "https://github.com/ErikPervious/apex-ai/releases/.%2e/x.exe",
        "https://github.com/ErikPervious/apex-ai/releases/%252e%252e/x.exe",
        "https://github.com/ErikPervious/apex-ai/releases/..%2f..%2f..%2fevil/x.exe",
        "https://github.com/ErikPervious/apex-ai/releases/..\\..\\evil/x.exe",
        "https://github.com/ErikPervious/apex-ai/releases/..",
        "https://objects.githubusercontent.com/a/../b",
    ],
)
def test_path_with_parent_segment_is_refused(url: str) -> None:
    """distribuicao/download-so-do-github-oficial: caminho com "..", puro ou codificado, e recusado."""
    assert is_trusted_download_url(url) is False


@pytest.mark.parametrize(
    "url",
    [
        f"{OFFICIAL}/ApexAI-Setup-9.9.0.exe",
        f"{OFFICIAL}/release_manifest.json",
        # Dois pontos dentro de um nome nao sobem de pasta
        "https://github.com/ErikPervious/apex-ai/releases/download/v9.9.0/ApexAI..Setup.exe",
        "https://objects.githubusercontent.com/github-production-release-asset/12345?X-Amz=..a",
        "https://release-assets.githubusercontent.com/github-production-release-asset/1/abc",
    ],
)
def test_official_urls_are_still_accepted(url: str) -> None:
    """distribuicao/download-so-do-github-oficial: o caminho oficial continua valendo."""
    assert is_trusted_download_url(url) is True


@pytest.mark.parametrize("bad", [None, 123, b"https://github.com/ErikPervious/apex-ai/releases/x", "", "https://[::1"])
def test_url_of_another_type_is_refused(bad: object) -> None:
    """distribuicao/download-so-do-github-oficial: o que nao e uma URL em texto e recusado sem erro."""
    assert is_trusted_download_url(bad) is False  # type: ignore[arg-type]


def _redirect(newurl: str) -> urllib.request.Request | None:
    req = urllib.request.Request(f"{OFFICIAL}/ApexAI-Setup-9.9.0.exe")
    return updater._TrustedRedirectHandler().redirect_request(req, None, 302, "Found", {}, newurl)


@pytest.mark.parametrize(
    "newurl",
    [
        "http://github.com/ErikPervious/apex-ai/releases/download/v9.9.0/ApexAI-Setup-9.9.0.exe",  # https -> http
        "http://objects.githubusercontent.com/github-production-release-asset/1",
        "https://evil-site.example/ApexAI-Setup.exe",
        "https://github.com/Atacante/apex-ai/releases/download/v9.9.0/a.exe",
        "https://github.com/ErikPervious/apex-ai/releases/../../../evil/repo/releases/download/v1/x.exe",
        "ftp://objects.githubusercontent.com/x",
    ],
)
def test_redirect_out_of_the_list_is_refused(newurl: str) -> None:
    """distribuicao/download-so-do-github-oficial: cada salto e conferido; fora da lista ou sem https, recusa."""
    with pytest.raises(ValueError, match="não autorizado"):
        _redirect(newurl)


def test_redirect_to_the_github_file_hosts_goes_on() -> None:
    """distribuicao/download-so-do-github-oficial: o salto normal do GitHub para o dominio de arquivos passa."""
    target = "https://release-assets.githubusercontent.com/github-production-release-asset/1/abc?sig=1"
    new_req = _redirect(target)
    assert new_req is not None and new_req.full_url == target


class _Site:
    """Servidor em 127.0.0.1 (o conftest so bloqueia rede externa) com as rotas que cada teste pede."""

    def __init__(self) -> None:
        self.routes: dict[str, tuple[int, dict[str, str], bytes]] = {}
        self.seen: list[str] = []
        site = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                site.seen.append(self.path)
                status, headers, body = site.routes.get(self.path, (404, {}, b""))
                self.send_response(status)
                for key, value in headers.items():
                    self.send_header(key, value)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_args: object) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def serve(self, path: str, body: bytes, *, announced: int | None = None, length: bool = True) -> str:
        headers = {"Content-Length": str(len(body) if announced is None else announced)} if length else {}
        self.routes[path] = (200, headers, body)
        return self.base + path

    def redirect(self, path: str, to: str) -> str:
        self.routes[path] = (302, {"Location": to, "Content-Length": "0"}, b"")
        return self.base + path


@pytest.fixture
def site(monkeypatch) -> Iterator[_Site]:
    srv = _Site()
    # So para o teste alcancar o servidor local: "oficial" aqui e este servidor, menos o que estiver em /fora/
    monkeypatch.setattr(
        updater, "is_trusted_download_url", lambda url: url.startswith(srv.base + "/") and "/fora/" not in url
    )
    monkeypatch.setattr(urllib.request, "getproxies", lambda: {})
    yield srv
    srv.server.shutdown()
    srv.server.server_close()


def _leftovers(folder: Path) -> list[str]:
    return sorted(p.name for p in folder.iterdir()) if folder.exists() else []


def test_download_does_not_follow_a_redirect_out_of_the_list(site: _Site, tmp_path: Path) -> None:
    """distribuicao/download-so-do-github-oficial: o salto recusado nem chega a ser pedido, e nada fica no disco."""
    site.serve("/fora/x.exe", b"malware")
    start = site.redirect("/a.exe", site.base + "/fora/x.exe")
    with pytest.raises(ValueError, match="não autorizado"):
        updater._download_file(start, tmp_path / "out" / "a.exe")
    assert site.seen == ["/a.exe"]
    assert _leftovers(tmp_path / "out") == []


def test_download_refuses_the_second_hop_too(site: _Site, tmp_path: Path) -> None:
    """distribuicao/download-so-do-github-oficial: a conferencia vale a cada salto, nao so no primeiro."""
    site.serve("/fora/x.exe", b"malware")
    site.redirect("/b.exe", site.base + "/fora/x.exe")
    start = site.redirect("/a.exe", site.base + "/b.exe")
    with pytest.raises(ValueError, match="não autorizado"):
        updater._download_file(start, tmp_path / "out" / "a.exe")
    assert site.seen == ["/a.exe", "/b.exe"]
    assert _leftovers(tmp_path / "out") == []


def test_download_follows_a_redirect_inside_the_list(site: _Site, tmp_path: Path) -> None:
    """distribuicao/download-so-do-github-oficial: salto dentro da lista segue e entrega o arquivo."""
    site.serve("/files/a.exe", PAYLOAD)
    start = site.redirect("/a.exe", site.base + "/files/a.exe")
    dest = updater._download_file(start, tmp_path / "out" / "a.exe")
    assert dest.read_bytes() == PAYLOAD
    assert _leftovers(tmp_path / "out") == ["a.exe"]


def test_untrusted_first_url_never_connects(tmp_path: Path) -> None:
    """distribuicao/download-so-do-github-oficial: a URL inicial fora da lista e recusada antes de tudo."""
    with pytest.raises(ValueError, match="não autorizada"):
        updater._download_file("http://127.0.0.1:9/a.exe", tmp_path / "out" / "a.exe")
    assert not (tmp_path / "out").exists()


# --------------------------------------------------------------------------------------------------------------
# distribuicao/download-incompleto
# --------------------------------------------------------------------------------------------------------------


def test_download_uses_a_provisional_name_until_the_end(site: _Site, tmp_path: Path) -> None:
    """distribuicao/download-incompleto: o nome final so aparece com o arquivo inteiro."""
    url = site.serve("/a.exe", PAYLOAD)
    dest = tmp_path / "out" / "a.exe"
    during: list[tuple[bool, bool, int, int]] = []

    def on_progress(done: int, total: int) -> None:
        during.append((dest.exists(), dest.with_name("a.exe.part").exists(), done, total))

    assert updater._download_file(url, dest, on_progress=on_progress) == dest
    assert dest.read_bytes() == PAYLOAD
    assert _leftovers(dest.parent) == ["a.exe"]
    assert during and all(not final and part for final, part, _d, _t in during)
    assert during[-1][2:] == (len(PAYLOAD), len(PAYLOAD))


@pytest.mark.parametrize("received", [0, 1, 70_000, len(PAYLOAD) - 1])
def test_short_download_is_deleted_and_reported_as_incomplete(site: _Site, tmp_path: Path, received: int) -> None:
    """distribuicao/download-incompleto: menos bytes que o anunciado apaga o arquivo e pede para tentar de novo."""
    url = site.serve("/a.exe", PAYLOAD[:received], announced=len(PAYLOAD))
    dest = tmp_path / "out" / "a.exe"
    with pytest.raises(RuntimeError, match="Download incompleto, tente de novo"):
        updater._download_file(url, dest)
    assert _leftovers(dest.parent) == []


def test_failed_download_keeps_the_file_that_was_already_there(site: _Site, tmp_path: Path) -> None:
    """distribuicao/download-incompleto: a recusa deixa tudo como estava, inclusive um download anterior inteiro."""
    url = site.serve("/a.exe", PAYLOAD[:10], announced=len(PAYLOAD))
    dest = tmp_path / "a.exe"
    dest.write_bytes(b"anterior")
    with pytest.raises(RuntimeError, match="Download incompleto"):
        updater._download_file(url, dest)
    assert dest.read_bytes() == b"anterior"
    assert _leftovers(tmp_path) == ["a.exe"]

    # E a tentativa seguinte, inteira, substitui o anterior e nao esbarra em sobra da que falhou
    site.serve("/a.exe", PAYLOAD)
    updater._download_file(url, dest)
    assert dest.read_bytes() == PAYLOAD
    assert _leftovers(tmp_path) == ["a.exe"]


def test_download_without_announced_size_is_accepted_as_it_came(site: _Site, tmp_path: Path) -> None:
    """distribuicao/download-incompleto: sem tamanho anunciado nao ha com o que comparar; quem decide e o hash."""
    url = site.serve("/a.exe", PAYLOAD, length=False)
    dest = updater._download_file(url, tmp_path / "a.exe")
    assert dest.read_bytes() == PAYLOAD


def test_error_in_the_middle_leaves_no_provisional_file(site: _Site, tmp_path: Path) -> None:
    """distribuicao/download-incompleto: qualquer falha no meio apaga o provisorio."""
    url = site.serve("/a.exe", PAYLOAD)

    def boom(_done: int, _total: int) -> None:
        raise OSError("disco cheio")

    with pytest.raises(OSError, match="disco cheio"):
        updater._download_file(url, tmp_path / "a.exe", on_progress=boom)
    assert _leftovers(tmp_path) == []


def _release(site: _Site, version: str = "9.9.0") -> ReleaseInfo:
    return ReleaseInfo(
        version=version,
        tag_name=f"v{version}",
        title="Apex AI",
        changelog="",
        release_url=site.base,
        installer_name="ApexAI-Setup.exe",
        installer_url=site.base + "/ApexAI-Setup.exe",
        manifest_url=site.base + "/release_manifest.json",
    )


def _serve_release(site: _Site, monkeypatch, *, installer: bytes, announced: int | None = None) -> None:
    manifest = {"version": "9.9.0", "installer_sha256": hashlib.sha256(PAYLOAD).hexdigest(), "signature": "x"}
    site.serve("/release_manifest.json", json.dumps(manifest).encode("utf-8"))
    site.serve("/ApexAI-Setup.exe", installer, announced=announced)
    monkeypatch.setattr(updater, "verify_manifest_signature", lambda _m, public_key_b64="": (True, "ok"))


def test_update_with_short_installer_is_not_a_security_alert(site: _Site, tmp_path: Path, monkeypatch) -> None:
    """distribuicao/download-incompleto: conexao que cai vira "download incompleto", nao alerta de seguranca."""
    _serve_release(site, monkeypatch, installer=PAYLOAD[:5000], announced=len(PAYLOAD))
    with pytest.raises(RuntimeError) as err:
        updater.download_and_verify_update(_release(site), dest_dir=tmp_path)
    assert str(err.value) == "Download incompleto, tente de novo."
    assert "SEGURAN" not in str(err.value)
    assert _leftovers(tmp_path) == ["release_manifest.json"]


def test_update_with_wrong_bytes_is_still_a_security_alert(site: _Site, tmp_path: Path, monkeypatch) -> None:
    """distribuicao/instalador-verificado-antes-de-abrir: arquivo inteiro com outro conteudo segue bloqueado."""
    _serve_release(site, monkeypatch, installer=PAYLOAD[:-1] + b"!")
    with pytest.raises(RuntimeError, match="ALERTA DE SEGURANÇA"):
        updater.download_and_verify_update(_release(site), dest_dir=tmp_path)
    assert _leftovers(tmp_path) == ["release_manifest.json"]


def test_update_with_whole_installer_is_released(site: _Site, tmp_path: Path, monkeypatch) -> None:
    """distribuicao/download-incompleto: o caminho bom entrega o instalador com o nome final."""
    _serve_release(site, monkeypatch, installer=PAYLOAD)
    installer = updater.download_and_verify_update(_release(site), dest_dir=tmp_path)
    assert installer == tmp_path / "ApexAI-Setup.exe" and installer.read_bytes() == PAYLOAD
    assert _leftovers(tmp_path) == ["ApexAI-Setup.exe", "release_manifest.json"]


def _temp_with_old_versions(tmp_path: Path, monkeypatch) -> Path:
    monkeypatch.setattr(updater.tempfile, "gettempdir", lambda: str(tmp_path))
    root = tmp_path / "ApexAI_Update"
    for name in ("2.0.0", "2.1.0", "9.9.0", "9.9.0-beta"):
        (root / name / "sub").mkdir(parents=True)
        (root / name / "ApexAI-Setup.exe").write_bytes(b"velho " + name.encode())
    (root / "solto.txt").write_text("nao e pasta de versao", encoding="utf-8")
    (tmp_path / "OutroPrograma" / "2.0.0").mkdir(parents=True)
    (tmp_path / "OutroPrograma" / "2.0.0" / "dados.bin").write_bytes(b"x")
    return root


def test_other_versions_are_removed_before_a_new_download(site: _Site, tmp_path: Path, monkeypatch) -> None:
    """distribuicao/download-incompleto: so as pastas de outras versoes saem, e so de dentro de ApexAI_Update."""
    root = _temp_with_old_versions(tmp_path, monkeypatch)
    (root / "9.9.0" / "anotacao.txt").write_text("da versao em curso", encoding="utf-8")
    _serve_release(site, monkeypatch, installer=PAYLOAD)

    installer = updater.download_and_verify_update(_release(site))

    assert installer == root / "9.9.0" / "ApexAI-Setup.exe" and installer.read_bytes() == PAYLOAD
    assert _leftovers(root) == ["9.9.0", "solto.txt"]
    assert (root / "9.9.0" / "anotacao.txt").is_file() and (root / "9.9.0" / "sub").is_dir()
    assert (tmp_path / "OutroPrograma" / "2.0.0" / "dados.bin").is_file()


def test_cleanup_runs_even_when_the_download_fails_after_it(site: _Site, tmp_path: Path, monkeypatch) -> None:
    """distribuicao/download-incompleto: a limpeza vem antes do download; a falha depois nao traz os velhos de volta
    nem apaga a pasta da versao em curso."""
    root = _temp_with_old_versions(tmp_path, monkeypatch)
    _serve_release(site, monkeypatch, installer=PAYLOAD[:10], announced=len(PAYLOAD))
    with pytest.raises(RuntimeError, match="Download incompleto"):
        updater.download_and_verify_update(_release(site))
    assert _leftovers(root) == ["9.9.0", "solto.txt"]
    # O instalador antigo da mesma versao continua ali: o provisorio nunca tomou o lugar dele
    assert (root / "9.9.0" / "ApexAI-Setup.exe").read_bytes() == b"velho 9.9.0"


def test_explicit_folder_does_not_touch_the_temp_folder(site: _Site, tmp_path: Path, monkeypatch) -> None:
    """distribuicao/download-incompleto: com pasta de destino informada, a temporaria fica como estava."""
    root = _temp_with_old_versions(tmp_path, monkeypatch)
    _serve_release(site, monkeypatch, installer=PAYLOAD)
    updater.download_and_verify_update(_release(site), dest_dir=tmp_path / "meu")
    assert _leftovers(root) == ["2.0.0", "2.1.0", "9.9.0", "9.9.0-beta", "solto.txt"]


def test_first_update_ever_has_nothing_to_clean(site: _Site, tmp_path: Path, monkeypatch) -> None:
    """distribuicao/download-incompleto: sem a pasta ApexAI_Update, o download cria a dele e segue."""
    monkeypatch.setattr(updater.tempfile, "gettempdir", lambda: str(tmp_path))
    _serve_release(site, monkeypatch, installer=PAYLOAD)
    installer = updater.download_and_verify_update(_release(site))
    assert installer == tmp_path / "ApexAI_Update" / "9.9.0" / "ApexAI-Setup.exe"


# --------------------------------------------------------------------------------------------------------------
# distribuicao/tag-fora-do-padrao e distribuicao/comparacao-de-versao
# --------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("v2.2", (2, 2, 0)),
        ("2.2", (2, 2, 0)),
        ("V2.2", (2, 2, 0)),
        ("v2.2-beta", (2, 2, 0)),
        ("2.0", (2, 0, 0)),
        (" v2.2.1 ", (2, 2, 1)),
        ("release-2026.12.31", (0, 0, 0)),
        ("apex-v2.2.0", (0, 0, 0)),
        ("build 2.2.0", (0, 0, 0)),
        ("v2", (0, 0, 0)),
        ("2", (0, 0, 0)),
        ("v.2.2", (0, 0, 0)),
        ("-2.2.0", (0, 0, 0)),
        ("latest", (0, 0, 0)),
        ("", (0, 0, 0)),
        (None, (0, 0, 0)),
        (2.2, (0, 0, 0)),
    ],
)
def test_tag_out_of_pattern(text: object, expected: tuple[int, int, int]) -> None:
    """distribuicao/tag-fora-do-padrao: dois numeros valem com zero no fim; o que nao comeca pela versao nao e versao."""
    assert parse_semver(text) == expected  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("v1.2.3", (1, 2, 3)),
        ("1.2.3", (1, 2, 3)),
        ("1.10.0", (1, 10, 0)),
        ("2.1.0-beta", (2, 1, 0)),
        ("v2.1.0-rc.4", (2, 1, 0)),
        ("2.1.0+build.7", (2, 1, 0)),
    ],
)
def test_versions_that_already_counted_still_do(text: str, expected: tuple[int, int, int]) -> None:
    """distribuicao/comparacao-de-versao: so os tres numeros contam e o sufixo e ignorado."""
    assert parse_semver(text) == expected


@pytest.mark.parametrize(
    ("remote", "current", "newer"),
    [
        ("1.10.0", "1.9.0", True),  # distribuicao/comparacao-de-versao: numero, nao texto
        ("1.9.0", "1.10.0", False),
        ("2.1.0-beta", "2.1.0", False),
        ("2.1.0", "2.1.0-beta", False),
        ("2.1.1-beta", "2.1.0", True),
        ("2.2", "2.1.9", True),  # distribuicao/tag-fora-do-padrao
        ("2.2", "2.2.0", False),
        ("2.2.0", "2.2", False),
        ("2.2", "2.2.1", False),
        ("2.3", "2.2.1", True),
        ("release-2026.12.31", "2.1.0", False),
        ("release-2026.12.31", "0.0.1", False),
        ("2026.12.31", "2.1.0", True),  # comeca pela versao: e versao
    ],
)
def test_newer_version(remote: str, current: str, newer: bool) -> None:
    """distribuicao/tag-fora-do-padrao e distribuicao/comparacao-de-versao: os dois lados de cada limite."""
    assert is_newer_version(remote, current) is newer


@pytest.mark.parametrize(
    ("tag", "current", "offered"),
    [
        ("v2.2", "2.1.0", True),
        ("v2.2", "2.2.0", False),
        ("2.2", "2.1.0", True),
        ("release-2026.12.31", "2.1.0", False),
        ("nightly", "2.1.0", False),
        ("v2.1.0-beta", "2.1.0", False),
        ("v1.10.0", "1.9.0", True),
    ],
)
def test_only_a_real_version_is_offered(monkeypatch, tag: str, current: str, offered: bool) -> None:
    """distribuicao/tag-fora-do-padrao e distribuicao/comparacao-de-versao: pela consulta inteira da release."""
    monkeypatch.setattr(updater, "_http_get_json", lambda _url, timeout=8.0: {"tag_name": tag, "assets": []})
    result = check_for_updates(current_version=current)
    assert result.error is None
    assert result.update_available is offered


# --------------------------------------------------------------------------------------------------------------
# distribuicao/settings-invalido-nao-trava
# --------------------------------------------------------------------------------------------------------------

DEFAULTS = yaml.safe_load(DEFAULT_YAML.read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    "bad",
    [
        b"telemetry: [auto\n  mode: {\n",  # YAML quebrado
        b"- a\n- b\n",  # lista, nao mapa
        b"so um texto\n",
        b"42\n",
        b"\xff\xfe\x00\x00settings",  # nem texto e
        b"telemetry:\n\tmode: auto\n",  # tabulacao na indentacao
    ],
)
def test_invalid_settings_is_set_aside_and_the_app_opens_with_defaults(tmp_path: Path, caplog, bad: bytes) -> None:
    """distribuicao/settings-invalido-nao-trava: guarda o arquivo ruim, recria do padrao, abre e avisa."""
    cfg = tmp_path / "config" / "settings.yaml"
    cfg.parent.mkdir()
    cfg.write_bytes(bad)

    with caplog.at_level(logging.WARNING, logger="src.telemetry.monitor"):
        settings = load_settings(cfg)

    assert settings == DEFAULTS and settings["telemetry"]["mode"] == "auto"
    assert (cfg.parent / "settings.yaml.corrompido").read_bytes() == bad
    assert cfg.read_bytes() == DEFAULT_YAML.read_bytes()
    assert _leftovers(cfg.parent) == ["settings.yaml", "settings.yaml.corrompido"]
    assert any("settings.yaml.corrompido" in rec.getMessage() for rec in caplog.records)
    # Na abertura seguinte o arquivo ja e bom: nada novo e guardado
    assert load_settings(cfg) == DEFAULTS
    assert (cfg.parent / "settings.yaml.corrompido").read_bytes() == bad


def test_previous_set_aside_file_is_replaced(tmp_path: Path) -> None:
    """distribuicao/settings-invalido-nao-trava: fica so o ultimo arquivo ruim, sem acumular copias."""
    cfg = tmp_path / "settings.yaml"
    (tmp_path / "settings.yaml.corrompido").write_text("antigo", encoding="utf-8")
    cfg.write_text("- outro\n", encoding="utf-8")
    assert load_settings(cfg) == DEFAULTS
    assert (tmp_path / "settings.yaml.corrompido").read_text(encoding="utf-8") == "- outro\n"
    assert _leftovers(tmp_path) == ["settings.yaml", "settings.yaml.corrompido"]


def test_valid_empty_and_missing_settings_are_left_alone(tmp_path: Path, caplog) -> None:
    """distribuicao/settings-invalido-nao-trava: arquivo bom, vazio ou ausente nao e mexido nem gera aviso."""
    good = tmp_path / "settings.yaml"
    good.write_text("telemetry:\n  mode: mock\nui: {}\n", encoding="utf-8")
    empty = tmp_path / "vazio.yaml"
    empty.write_bytes(b"")
    only_comment = tmp_path / "comentario.yaml"
    only_comment.write_text("# nada ainda\n", encoding="utf-8")

    with caplog.at_level(logging.WARNING, logger="src.telemetry.monitor"):
        assert load_settings(good) == {"telemetry": {"mode": "mock"}, "ui": {}}
        assert load_settings(empty) == {}
        assert load_settings(only_comment) == {}
        assert load_settings(tmp_path / "nao_existe.yaml") == {}

    assert good.read_text(encoding="utf-8") == "telemetry:\n  mode: mock\nui: {}\n"
    assert _leftovers(tmp_path) == ["comentario.yaml", "settings.yaml", "vazio.yaml"]
    assert caplog.records == []


def test_invalid_defaults_file_is_never_renamed(tmp_path: Path, monkeypatch) -> None:
    """distribuicao/settings-invalido-nao-trava: o proprio arquivo de padroes nao e guardado como corrompido,
    e sem padroes legiveis o app ainda abre, com o que o codigo traz."""
    default = tmp_path / "settings.default.yaml"
    default.write_text("- quebrado\n", encoding="utf-8")
    monkeypatch.setattr(monitor, "get_resource_path", lambda *_parts: default)

    assert load_settings(default) == {}
    assert _leftovers(tmp_path) == ["settings.default.yaml"]

    cfg = tmp_path / "settings.yaml"
    cfg.write_text("[", encoding="utf-8")
    assert load_settings(cfg) == {}
    assert (tmp_path / "settings.yaml.corrompido").read_text(encoding="utf-8") == "["


def test_missing_defaults_file_still_opens(tmp_path: Path, monkeypatch) -> None:
    """distribuicao/settings-invalido-nao-trava: sem arquivo de padroes, o ruim e guardado e o app abre vazio."""
    monkeypatch.setattr(monitor, "get_resource_path", lambda *_parts: tmp_path / "sumiu.yaml")
    cfg = tmp_path / "settings.yaml"
    cfg.write_text("[", encoding="utf-8")
    assert load_settings(cfg) == {}
    assert _leftovers(tmp_path) == ["settings.yaml.corrompido"]


# --------------------------------------------------------------------------------------------------------------
# Entrega padroes-e-dependencias
# --------------------------------------------------------------------------------------------------------------


def test_defaults_declare_what_the_code_already_reads_with_the_same_values() -> None:
    """Entrega padroes-e-dependencias: cada padrao novo tem o valor que o codigo usa quando a chave falta."""
    from src.ui.desktop.overlays import DEFAULT_OVERLAY_CONFIG

    code_af = AutoFuelConfig()
    assert DEFAULTS["auto_fuel"] == {
        "enabled": code_af.enabled,
        "safety_margin_laps": code_af.safety_margin_laps,
        "trigger_mode": code_af.trigger_mode,
    }
    assert DEFAULTS["auto_fuel"] == {"enabled": False, "safety_margin_laps": 0.7, "trigger_mode": "on_pit_entry"}

    groq_default = inspect.signature(WakeWordVoiceListener.__init__).parameters["groq_whisper_auto"].default
    assert DEFAULTS["voice"]["groq_whisper_auto"] is groq_default is True

    overlays = DEFAULTS["overlays"]
    for key in ("scale", "opacity", "standings_rows", "relative_each_side"):
        assert overlays[key] == DEFAULT_OVERLAY_CONFIG[key], key
        assert type(overlays[key]) is type(DEFAULT_OVERLAY_CONFIG[key]), key
    for oid in ("radar", "pit_lane", "delta_bar", "gap_rivals", "mini_fuel", "track_map"):
        assert overlays[oid] == DEFAULT_OVERLAY_CONFIG[oid], oid
    # Todo overlay que o codigo conhece tem entrada no arquivo de padroes
    assert {k for k, v in DEFAULT_OVERLAY_CONFIG.items() if isinstance(v, dict)} <= set(overlays)


def test_defaults_match_the_literals_in_main() -> None:
    """Entrega padroes-e-dependencias: os mesmos valores que `src/main.py` usa ao montar o app."""
    main_src = (ROOT / "src" / "main.py").read_text(encoding="utf-8")
    af = DEFAULTS["auto_fuel"]
    assert f'af_cfg.get("trigger_mode", "{af["trigger_mode"]}")' in main_src
    assert f'af_cfg.get("enabled", {af["enabled"]})' in main_src
    assert f'af_cfg.get("safety_margin_laps", {af["safety_margin_laps"]})' in main_src
    assert f'voice_cfg.get("groq_whisper_auto", {DEFAULTS["voice"]["groq_whisper_auto"]})' in main_src


def test_unused_mock_default_is_gone() -> None:
    """Entrega padroes-e-dependencias: `mock.lap_length_km` nao e lido por ninguem e saiu dos padroes."""
    assert "lap_length_km" not in DEFAULTS["mock"]
    readers = [p for p in (ROOT / "src").rglob("*.py") if "lap_length_km" in p.read_text(encoding="utf-8")]
    assert readers == []


def test_cryptography_is_declared_where_dependencies_are_listed() -> None:
    """Entrega padroes-e-dependencias: a assinatura da atualizacao depende de `cryptography`, agora declarada."""
    lines = (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
    assert any(line.strip().lower().startswith("cryptography>=") for line in lines)
    assert ("cryptography", "cryptography") in REQUIRED_PACKAGES
    import cryptography  # noqa: F401
