"""Isola a suite das credenciais, da rede e dos jogos reais.

Sem isto, `RaceStrategist()` e `RaceEngineerApp()` leem o .env do desenvolvedor e os testes chamam as APIs de IA
de verdade, gastando cota e mudando de resultado conforme as chaves cadastradas.
"""

from __future__ import annotations

from collections.abc import Iterator
import ipaddress
import os
from pathlib import Path
import re
import socket
from typing import Any

import dotenv
import pytest

_REPO_ENV = (Path(__file__).resolve().parents[1] / ".env").resolve()
_KEY_VARS = ("GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY", "XAI_API_KEY", "OPENAI_API_KEY")
_KEY_RE = re.compile(rf"(?:{'|'.join(_KEY_VARS)})(?:_\d+)?")

_real_load_dotenv = dotenv.load_dotenv
_real_getaddrinfo = socket.getaddrinfo
_real_connect = socket.socket.connect
_LMU_LOCAL_API_PORT = 6397
_GAME_MAPPINGS = {"LMU_Data", "Local\\IRSDKMemMapFileName"}


def _load_dotenv_except_repo(dotenv_path: Any = None, *args: Any, **kwargs: Any) -> bool:
    """Ignora o .env do projeto; arquivos .env temporarios criados pelos testes continuam funcionando."""
    if dotenv_path is None or Path(dotenv_path).resolve() == _REPO_ENV:
        return False
    return _real_load_dotenv(dotenv_path, *args, **kwargs)


# Precisa valer antes de qualquer `from dotenv import load_dotenv` em src/ (o conftest e importado primeiro).
dotenv.load_dotenv = _load_dotenv_except_repo


def _blank_key_vars() -> dict[str, str]:
    """Chaves vazias: subprocessos herdam e o load_dotenv deles (override=False) nao as substitui pelas do .env."""
    names = set(_KEY_VARS) | {name for name in os.environ if _KEY_RE.fullmatch(name)}
    if _REPO_ENV.exists():
        names |= {name for name in dotenv.dotenv_values(_REPO_ENV) if _KEY_RE.fullmatch(name)}
    return dict.fromkeys(names, "")


_BLANK_KEYS = _blank_key_vars()


def _is_local(host: Any) -> bool:
    name = host.decode() if isinstance(host, bytes) else host
    if name in (None, "", "localhost") or name == socket.gethostname():
        return True
    try:
        addr = ipaddress.ip_address(str(name).split("%")[0])
    except ValueError:
        return False
    return addr.is_loopback or addr.is_unspecified


def _guarded_getaddrinfo(host: Any, *args: Any, **kwargs: Any) -> Any:
    if not _is_local(host):
        raise socket.gaierror(f"Rede externa bloqueada nos testes: {host}")
    return _real_getaddrinfo(host, *args, **kwargs)


def _guarded_connect(self: socket.socket, address: Any) -> Any:
    # UDP fica livre: connect() em datagrama nao envia nada (usado so para descobrir o IP da LAN)
    is_tcp_ip = self.family in (socket.AF_INET, socket.AF_INET6) and self.type == socket.SOCK_STREAM
    if is_tcp_ip and not _is_local(address[0]):
        raise OSError(f"Rede externa bloqueada nos testes: {address[0]}")
    if is_tcp_ip and address[1] == _LMU_LOCAL_API_PORT:
        raise OSError("API local do Le Mans Ultimate bloqueada nos testes")
    return _real_connect(self, address)


@pytest.fixture(autouse=True)
def _restore_engineer_persona() -> Iterator[None]:
    """O estilo e o nome do piloto ficam em PHRASE_BOOK, que e unico: o app os muda ao abrir."""
    from src.audio.alerts import PHRASE_BOOK

    saved = (PHRASE_BOOK.style, PHRASE_BOOK.driver_name, PHRASE_BOOK._named_last)
    known = set(PHRASE_BOOK.known_names)
    yield
    PHRASE_BOOK.style, PHRASE_BOOK.driver_name, PHRASE_BOOK._named_last = saved
    PHRASE_BOOK.known_names = known


@pytest.fixture(autouse=True)
def _quiet_slang(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """O dicionario de girias e unico e o app o enche ao abrir: cada teste comeca com ele vazio.

    O sorteio da giria no fim do aviso e do nome na resposta sem IA fica desligado, para os testes que
    conferem o texto exato de uma fala; quem prova essas duas regras liga a chance de novo.
    """
    from src.ai import strategist
    from src.ai.slang import SLANG_BOOK
    from src.audio import alerts

    saved = SLANG_BOOK.entries
    SLANG_BOOK.entries = ()
    monkeypatch.setattr(alerts, "SLANG_CLOSE_CHANCE", 0.0)
    monkeypatch.setattr(strategist, "LOCAL_REPLY_NAME_CHANCE", 0.0)
    yield
    SLANG_BOOK.entries = saved


@pytest.fixture(autouse=True)
def _forget_settings_recovery(monkeypatch: pytest.MonkeyPatch) -> None:
    """O aviso de settings.yaml recuperado e global: o de um teste nao pode sair no app montado por outro."""
    from src.telemetry import monitor

    monkeypatch.setattr(monitor, "LAST_SETTINGS_RECOVERY", None)


@pytest.fixture(autouse=True)
def _isolate_games(monkeypatch: pytest.MonkeyPatch) -> None:
    """projeto/teste-sem-chave-nem-rede: jogo aberto na maquina nao muda teste, nem e lido por ele."""
    from src.telemetry import display_mode, game, named_mapping

    real_open = named_mapping.NamedMapping.open.__func__

    def _open(cls: type, name: str, size: int) -> Any:
        return None if name in _GAME_MAPPINGS else real_open(cls, name, size)

    monkeypatch.setattr(named_mapping.NamedMapping, "open", classmethod(_open))
    monkeypatch.setattr(game, "process_is_running", lambda _exe: False)
    monkeypatch.setattr(display_mode, "_notification_state", lambda: 0)


@pytest.fixture(autouse=True)
def _isolate_credentials_and_network(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    saved = {name: value for name, value in os.environ.items() if _KEY_RE.fullmatch(name)}
    for name in saved:
        del os.environ[name]
    os.environ.update(_BLANK_KEYS)
    monkeypatch.setattr(socket, "getaddrinfo", _guarded_getaddrinfo)
    monkeypatch.setattr(socket.socket, "connect", _guarded_connect)
    yield
    # save_env_api_keys() mexe direto em os.environ, fora do alcance do monkeypatch
    for name in [n for n in os.environ if _KEY_RE.fullmatch(n)]:
        del os.environ[name]
    os.environ.update(saved)
