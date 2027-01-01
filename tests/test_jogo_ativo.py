"""O jogo ativo: como se escolhe, quando troca, onde aparece. O segundo jogo destes testes tem leitor falso."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import replace
import json
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Any

import pytest

from src import main as main_mod
from src.main import RaceEngineerApp, _TelemetryLoopState
from src.telemetry import game as game_mod
from src.telemetry import monitor as monitor_mod
from src.telemetry.base import TelemetryClient
from src.telemetry.game import GameSelector
from src.telemetry.mock_client import MockTelemetryClient
from src.telemetry.monitor import create_client, load_settings, render_plain
from src.telemetry.named_mapping import NamedMapping, read_named_mapping
from src.telemetry.state import RaceState
from src.ui.overlay_host import apply_bridge_messages_to_state
from src.ui.web_bridge import WebUIBridge

ROOT = Path(__file__).resolve().parents[1]
DEFAULTS = ROOT / "config" / "settings.default.yaml"


class FakeReader(TelemetryClient):
    """Leitor de um jogo que abre e fecha quando o teste manda."""

    def __init__(self, game: str, is_open: Callable[[], bool]) -> None:
        self.game = game
        self._open = is_open

    @property
    def is_connected(self) -> bool:
        return self._open()

    def connect(self) -> bool:
        return self._open()

    def disconnect(self) -> None:
        pass

    def read_state(self) -> RaceState:
        return RaceState(source=self.game, connected=self._open(), track_name="Le Mans", car_name="499P")


class Desk:
    """Os dois jogos na mesa: `open` diz quais estao abertos."""

    def __init__(self) -> None:
        self.open: set[str] = set()


@pytest.fixture
def desk(monkeypatch: pytest.MonkeyPatch) -> Desk:
    d = Desk()
    monkeypatch.setitem(game_mod.GAMES, "lmu", replace(game_mod.GAMES["lmu"], has_reader=True))
    for gid in ("iracing", "lmu"):
        monkeypatch.setitem(game_mod.GAME_PROBES, gid, lambda gid=gid: gid in d.open)
        monkeypatch.setitem(
            monitor_mod.CLIENT_FACTORIES,
            gid,
            (lambda _s, gid=gid: FakeReader(gid, lambda: gid in d.open), lambda _s: MockTelemetryClient()),
        )
    return d


def _app(tmp_path: Path, mode: str = "real", game: str | None = None, **telemetry: Any) -> RaceEngineerApp:
    cfg = load_settings(DEFAULTS)
    cfg["telemetry"].update(telemetry)
    return RaceEngineerApp(
        cfg, config_path=tmp_path / "settings.yaml", env_path=tmp_path / ".env", mode=mode, game=game,
        dry_run_audio=True, enable_voice=False,
    )


@pytest.fixture
def make_app(tmp_path: Path) -> Iterator[Callable[..., RaceEngineerApp]]:
    apps: list[RaceEngineerApp] = []

    def build(**kw: Any) -> RaceEngineerApp:
        apps.append(_app(tmp_path, **kw))
        return apps[-1]

    yield build
    for a in apps:
        a.stop()


def _notices(app: RaceEngineerApp) -> list[str]:
    return [n["text"] for n in app._system_feed]


# --- telemetria/jogo-ativo


@pytest.mark.parametrize(
    ("choice", "last", "open_now", "expected"),
    [
        ("auto", None, set(), ("iracing", False)),
        ("auto", "lmu", set(), ("lmu", False)),
        ("auto", "iracing", {"lmu"}, ("lmu", False)),
        ("auto", "lmu", {"iracing"}, ("iracing", False)),
        ("auto", "lmu", {"iracing", "lmu"}, ("lmu", True)),
        ("auto", None, {"iracing", "lmu"}, ("iracing", True)),
        ("lmu", "iracing", {"iracing"}, ("lmu", False)),
        ("iracing", "lmu", {"lmu"}, ("iracing", False)),
        ("outro", "outro", set(), ("iracing", False)),
        (None, 7, set(), ("iracing", False)),
        (["lmu"], {"a": 1}, set(), ("iracing", False)),
    ],
)
def test_escolha_do_jogo(desk: Desk, choice: Any, last: Any, open_now: set[str], expected: tuple[str, bool]) -> None:
    """telemetria/jogo-ativo: preferencia, depois o unico aberto, depois o ultimo usado; nunca indefinido."""
    desk.open = open_now
    got = GameSelector(choice, last).decide()
    assert (got.game, got.both_open) == expected


def test_jogo_sem_leitor_nao_e_sondado_nem_escolhido(monkeypatch: pytest.MonkeyPatch) -> None:
    """telemetria/jogo-ativo: com um jogo so, nada e sondado, e pedir o que nao tem leitor vale `auto`."""
    monkeypatch.setitem(game_mod.GAMES, "lmu", replace(game_mod.GAMES["lmu"], has_reader=False))
    boom = {gid: lambda: pytest.fail("sondou") for gid in ("iracing", "lmu")}
    for choice in ("lmu", "auto", "iracing"):
        assert GameSelector(choice, "lmu", probes=boom).decide().game == "iracing"
    assert GameSelector("lmu").choice == "auto"


def test_os_dois_abertos_avisa_uma_vez_e_diz_como_trocar(desk: Desk, make_app: Callable[..., RaceEngineerApp]) -> None:
    """telemetria/jogo-ativo: os dois abertos, fica o ultimo usado, com um aviso so por ocasiao."""
    desk.open = {"iracing", "lmu"}
    app = make_app(last_game="lmu")
    warned = [t for t in _notices(app) if "Os dois jogos" in t]
    assert app.active_game == "lmu"
    assert len(warned) == 1 and "Le Mans Ultimate" in warned[0] and "Configurações" in warned[0]
    app._game_stage()
    assert len([t for t in _notices(app) if "Os dois jogos" in t]) == 1


def test_jogo_desta_abertura_nao_vira_preferencia(desk: Desk, make_app: Callable[..., RaceEngineerApp]) -> None:
    """telemetria/jogo-ativo: `--game` ganha da preferencia e nao a muda no arquivo."""
    app = make_app(game="lmu", mode="mock")
    assert app.active_game == "lmu"
    assert app.settings["telemetry"]["game"] == "auto"


def test_sonda_nao_cria_o_mapeamento() -> None:
    """telemetria/jogo-ativo: abrir o que ninguem publicou devolve None, nas duas vezes."""
    name = "Local\\ApexAiTesteInexistente"
    assert read_named_mapping(name, 8) is None
    assert NamedMapping.open(name, 8) is None


def test_sonda_do_iracing_le_o_bit_de_conectado(monkeypatch: pytest.MonkeyPatch) -> None:
    """telemetria/jogo-ativo: o iRacing esta aberto quando o bit 0 de `status` esta ligado."""
    import mmap

    name = "Local\\ApexAiTesteIrsdk"
    monkeypatch.setattr(game_mod, "_IRSDK_MAPPING", name)
    assert game_mod.iracing_is_open() is False
    with mmap.mmap(-1, 64, tagname=name) as shared:
        shared[:8] = (2).to_bytes(4, "little") + (0).to_bytes(4, "little")
        assert game_mod.iracing_is_open() is False
        shared[4] = 1
        assert game_mod.iracing_is_open() is True
        mapping = NamedMapping.open(name, 8)
        assert mapping is not None
        with pytest.raises(ValueError):
            mapping.read(4, 8)
        mapping.close()
        with pytest.raises(ValueError):
            mapping.read()


# --- telemetria/troca-de-jogo-so-desconectado


def test_troca_espera_a_sessao_acabar(desk: Desk, make_app: Callable[..., RaceEngineerApp]) -> None:
    """telemetria/troca-de-jogo-so-desconectado: escolha com sessao aberta so vale ao desconectar."""
    desk.open = {"iracing"}
    app = make_app()
    loop = _TelemetryLoopState()
    app._telemetry_tick(loop, 1.0)
    assert app.latest_state.connected and app.latest_state.game == "iracing"

    first = app.telemetry
    desk.open.add("lmu")
    app.apply_settings_update({"telemetry": {"game": "lmu"}})
    app._telemetry_tick(loop, 2.0)
    assert app.active_game == "iracing" and app.telemetry is first and app.latest_state.connected

    desk.open.remove("iracing")
    app._telemetry_tick(loop, 3.0)
    assert app.active_game == "lmu" and app.latest_state.game == "lmu"
    assert app.telemetry is not first and app.pit._client is app.telemetry
    assert app.telemetry.fuel_history_lookup == app.session_store.get_recent_avg_fuel
    app._telemetry_tick(loop, 4.0)
    assert app.latest_state.connected and app.latest_state.source == "lmu"
    assert any("Jogo ativo: Le Mans Ultimate" in t for t in _notices(app))


def test_ultimo_jogo_usado_e_gravado_so_quando_muda(
    desk: Desk, make_app: Callable[..., RaceEngineerApp], tmp_path: Path
) -> None:
    """telemetria/troca-de-jogo-so-desconectado: conectar no iRacing de sempre nao grava nada; no outro, grava."""
    desk.open = {"iracing"}
    app = make_app()
    loop = _TelemetryLoopState()
    app._telemetry_tick(loop, 1.0)
    assert not (tmp_path / "settings.yaml").exists()
    desk.open = set()
    app._telemetry_tick(loop, 2.0)
    desk.open = {"lmu"}
    app._telemetry_tick(loop, 3.0)
    app._telemetry_tick(loop, 4.0)
    assert app.latest_state.connected
    assert load_settings(tmp_path / "settings.yaml")["telemetry"]["last_game"] == "lmu"


def test_simulado_nao_conta_como_jogo_usado(
    desk: Desk, make_app: Callable[..., RaceEngineerApp], tmp_path: Path
) -> None:
    """telemetria/troca-de-jogo-so-desconectado: so jogo real vira o ultimo usado."""
    app = make_app(mode="mock", game="lmu")
    app._telemetry_tick(_TelemetryLoopState(), 1.0)
    assert app.latest_state.connected and app.latest_state.simulated
    assert "last_game" not in app.settings["telemetry"]
    assert not (tmp_path / "settings.yaml").exists()


def test_escolha_invalida_e_recusada_sem_mudar_nada(desk: Desk, make_app: Callable[..., RaceEngineerApp]) -> None:
    """telemetria/jogo-ativo + interface/entrada-com-tipo-errado: jogo desconhecido nao entra na preferencia."""
    app = make_app()
    for bad in ("rf2", None, 3, ["lmu"]):
        with pytest.raises(ValueError, match="telemetry.game"):
            app.apply_settings_update({"telemetry": {"game": bad}})
    with pytest.raises(ValueError):
        app.apply_settings_update({"telemetry": None})
    assert app.settings["telemetry"]["game"] == "auto"
    pub = app.apply_settings_update({"telemetry": {"game": "lmu"}})["telemetry"]
    assert {key: pub[key] for key in ("game", "games")} == {"game": "lmu", "games": [{"id": "iracing", "name": "iRacing"}, {"id": "lmu", "name": "Le Mans Ultimate"}]}


# --- telemetria/jogo-carimbado-no-estado


def test_estado_traz_o_jogo_ate_vazio_e_consulta_a_tabela(desk: Desk, make_app: Callable[..., RaceEngineerApp]) -> None:
    """telemetria/jogo-carimbado-no-estado: antes da primeira leitura, desconectado e depois de erro de leitura."""
    app = make_app(game="lmu")
    assert app.latest_state.game == "lmu" and not app.latest_state.connected
    app._telemetry_tick(_TelemetryLoopState(), 1.0)
    assert app.latest_state.game == "lmu"

    def broken() -> RaceState:
        raise OSError("sumiu")

    setattr(app.telemetry, "read_state", broken)
    app.on_background_error = lambda exc, where: None
    app._telemetry_tick(_TelemetryLoopState(read_failures=100), 2.0)
    assert app.latest_state.game == "lmu" and not app.latest_state.connected

    ir, lmu = RaceState(), RaceState(game="lmu")
    assert ir.supports("pit.chat") and ir.supports("rating") and not ir.supports("virtual_energy")
    assert lmu.supports("virtual_energy") and not lmu.supports("pit.chat") and not lmu.supports("inventada")
    assert RaceState(source="mock").simulated and not RaceState(source="iracing").simulated


# --- telemetria/modo-auto


def test_fonte_vale_para_o_jogo_ativo(desk: Desk) -> None:
    """telemetria/modo-auto: `auto` cai no simulado; `real` e o nome antigo `iracing` esperam o simulador."""
    settings = load_settings(DEFAULTS)
    assert isinstance(create_client("auto", settings, "lmu"), MockTelemetryClient)
    for mode in ("real", "iracing"):
        client = create_client(mode, settings, "lmu")
        assert isinstance(client, FakeReader) and client.game == "lmu" and not client.is_connected
    desk.open = {"lmu"}
    assert isinstance(create_client("auto", settings, "lmu"), FakeReader)
    assert isinstance(create_client("mock", settings, "lmu"), MockTelemetryClient)


# --- distribuicao/modo-inicial


@pytest.mark.parametrize(
    ("frozen", "argv", "mode", "game"),
    [
        (True, [], "real", None),
        (False, [], None, None),
        (True, ["--mode", "mock", "--game", "lmu"], "mock", "lmu"),
        (False, ["--mode", "iracing"], "iracing", None),
    ],
)
def test_modo_com_que_o_app_abre(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, frozen: bool, argv: list[str], mode: str | None, game: str | None
) -> None:
    """distribuicao/modo-inicial: empacotado abre em `real`; pelo codigo-fonte vale a configuracao."""
    seen: dict[str, Any] = {}

    def fake_app(**kw: Any) -> Any:
        seen.update(kw)
        raise KeyboardInterrupt

    monkeypatch.setattr(main_mod, "is_frozen", lambda: frozen)
    monkeypatch.setattr(main_mod, "hold_app_running_mutex", lambda: None)
    monkeypatch.setattr(main_mod, "get_user_data_dir", lambda: tmp_path)
    monkeypatch.setattr(main_mod, "_enable_native_faulthandler", lambda: None)
    real_cls = main_mod.RaceEngineerApp
    setattr(fake_app, "_write_config_atomic", real_cls._write_config_atomic)
    monkeypatch.setattr(main_mod, "RaceEngineerApp", fake_app)
    monkeypatch.setattr(sys, "argv", ["apex", "--ask", "oi", "--config", str(tmp_path / "s.yaml"), *argv])
    main_mod.main()
    assert (seen["mode"], seen["game"]) == (mode, game)


def test_bat_abre_no_simulador_de_verdade() -> None:
    """distribuicao/modo-inicial: o `.bat` sem `--mode` usa `real`."""
    bat = (ROOT / "abrir_engenheiro.bat").read_text(encoding="utf-8")
    assert 'set "MODE=real"' in bat and "-m src.main --mode %MODE%" in bat


# --- interface/jogo-ativo-na-tela


def test_painel_de_texto_avulso_carimba_o_jogo(desk: Desk, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: Any) -> None:
    """interface/jogo-ativo-na-tela + telemetria/jogo-carimbado-no-estado: o utilitario de terminal tambem."""
    monkeypatch.setattr(monitor_mod, "Live", None)
    argv = ["monitor", "--mode", "real", "--game", "lmu", "--duration", "0.01", "--config", str(tmp_path / "s.yaml")]
    monkeypatch.setattr(sys, "argv", argv)
    monitor_mod.main()
    assert "Aguardando conexao com o Le Mans Ultimate" in capsys.readouterr().out


def test_preferencia_do_jogo_vale_sem_reabrir(desk: Desk, make_app: Callable[..., RaceEngineerApp], tmp_path: Path) -> None:
    """interface/config-que-pede-reinicio: de `telemetry`, so o jogo tem gravacao pela interface e vale sem reabrir."""
    app = make_app()
    app.apply_settings_update({"telemetry": {"game": "lmu", "capture_hz": 5, "mode": "mock"}})
    app._game_stage()
    assert app.active_game == "lmu" and app.capture_hz == 60
    saved = load_settings(tmp_path / "settings.yaml")["telemetry"]
    assert saved["game"] == "lmu" and saved["capture_hz"] == 60 and saved["mode"] == "real"


def _ts(expr: str) -> Any:
    node = shutil.which("node")
    assert node
    script = (
        "import * as m from './frontend/src/config/format.ts';import * as v from './frontend/src/config/voiceState.ts';"
        f"console.log(JSON.stringify({expr}))"
    )
    out = subprocess.run(
        [node, "--no-warnings", "--input-type=module-typescript", "-e", script],
        capture_output=True, text=True, encoding="utf-8", cwd=ROOT, timeout=30,
    )
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


@pytest.mark.parametrize(("game", "name"), [("iracing", "iRacing"), ("lmu", "Le Mans Ultimate")])
def test_quadro_de_estado_leva_o_jogo_conectado_ou_nao(
    desk: Desk, make_app: Callable[..., RaceEngineerApp], game: str, name: str
) -> None:
    """interface/jogo-ativo-na-tela: `game`, `game_name` e `capabilities` no topo, e o processo dos overlays os le."""
    app = make_app(game=game)
    bridge = WebUIBridge(app)
    for connected in (False, True):
        app._latest_state = RaceState(game=game, connected=connected)
        frame = bridge.build_state_payload()
        assert (frame["game"], frame["game_name"]) == (game, name)
        assert frame["capabilities"] == sorted(game_mod.GAMES[game].capabilities)
        remote = RaceState()
        apply_bridge_messages_to_state(remote, json.loads(json.dumps(frame)))
        assert remote.game == game
    app._latest_state = RaceState(game=game)
    assert bridge.build_state_payload()["banner"]["text"] == f"AGUARDANDO SESSÃO DO {name.upper()}"
    old_frame = {"type": "state", "session": {}}
    remote = RaceState(game="lmu")
    apply_bridge_messages_to_state(remote, old_frame)
    assert remote.game == "iracing"


def test_textos_de_espera_dizem_o_jogo_ativo(desk: Desk, make_app: Callable[..., RaceEngineerApp], capsys: Any) -> None:
    """interface/jogo-ativo-na-tela: painel de texto, comando digitado, voz e botoes de box."""
    for game, name in (("iracing", "iRacing"), ("lmu", "Le Mans Ultimate")):
        assert f"conexao com o {name}" in render_plain(RaceState(game=game))
        ctx = f"{{connected: false, avg: null, game: '{name}'}}"
        assert _ts(f"[m.pitDisabledReason('clear', {ctx}), v.voiceCaption(null, [], false, '{name}').text]") == [
            f"Sem simulador conectado: entre numa sessão do {name}",
            f"Aguardando sessão do {name} (chat e voz em espera)",
        ]
    app = make_app(game="lmu")
    app.handle_command("como está o combustível?")
    assert "Entre em uma sessão no Le Mans Ultimate" in capsys.readouterr().out
    assert _ts("[m.gameName(null), m.gameName({game_name: 'Le Mans Ultimate'})]") == ["iRacing", "Le Mans Ultimate"]


def test_telas_nao_fixam_o_iracing_na_espera() -> None:
    """interface/jogo-ativo-na-tela: as telas leem o nome do quadro, e a barra do topo tem a etiqueta."""
    src = ROOT / "frontend" / "src"
    topbar = (src / "components" / "TopBar.tsx").read_text(encoding="utf-8")
    tag = topbar.index("data-game-tag")
    assert "{gameName(state)}" in topbar[tag : tag + 250]
    for rel in ("components/TopBar.tsx", "views/AllInOneDashboardView.tsx", "views/FocusModeView.tsx", "views/PitWallView.tsx"):
        text = (src / rel).read_text(encoding="utf-8")
        assert "iRacing" not in text, rel
        assert "gameName(state)" in text, rel
    window = (ROOT / "src" / "ui" / "desktop" / "window.py").read_text(encoding="utf-8")
    assert "IRACING" not in window and "iRacing" not in window


def test_escuta_segue_a_sessao_do_jogo_ativo(desk: Desk, make_app: Callable[..., RaceEngineerApp]) -> None:
    """voz/surdo-sem-simulador: quem abre a escuta e a sessao do jogo ativo, seja qual for; o outro jogo nao conta."""
    desk.open = {"iracing"}
    app = make_app(game="lmu")
    loop = _TelemetryLoopState()
    app._telemetry_tick(loop, 1.0)
    assert app.voice is not None and app.voice.should_listen() is False
    desk.open = {"lmu"}
    app._telemetry_tick(loop, 2.0)
    assert app.voice.should_listen() is True
