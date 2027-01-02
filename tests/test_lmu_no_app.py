"""O LMU dentro do app: recusa dos comandos de box, historico por jogo, modo simulado, avisos e ponte."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterator
import json
from pathlib import Path
import types
from typing import Any

import pytest

from src.actions import spoken
from src.actions.auto_fuel import AutoFuelController
from src.actions.command_router import CommandAction, CommandRouter
from src.actions.pit_controller import CommandsNotSupported, PitController
from src.main import RaceEngineerApp, _TelemetryLoopState
from src.telemetry.lmu_mock import LMUMockClient
from src.telemetry.mock_client import MockTelemetryClient
from src.telemetry.monitor import create_client, load_settings
from src.telemetry.session_store import SessionStore
from src.telemetry.state import RaceState
from src.telemetry.track_map import TrackMapBuilder
from src.ui.overlay_host import apply_bridge_messages_to_state
from src.ui.web_bridge import WebUIBridge
from tests.lmu_frames import FakeGame, frame

DEFAULTS = Path(__file__).resolve().parents[1] / "config" / "settings.default.yaml"


@pytest.fixture
def make_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[[str], RaceEngineerApp]]:
    apps: list[RaceEngineerApp] = []

    def build(game: str) -> RaceEngineerApp:
        app = RaceEngineerApp(
            load_settings(DEFAULTS), config_path=tmp_path / "settings.yaml", env_path=tmp_path / ".env", mode="mock",
            game=game, dry_run_audio=True, enable_voice=False,
        )
        app.said = []  # o que foi para a fila da voz
        monkeypatch.setattr(app.audio, "enqueue_tts", lambda *_a, text="", **_k: app.said.append(text))
        app._latest_state = app.telemetry.read_state()
        apps.append(app)
        return app

    yield build
    for a in apps:
        a.stop()


def _post_pit(app: RaceEngineerApp, body: dict[str, Any]) -> Any:
    async def read() -> dict[str, Any]:
        return body

    return asyncio.run(WebUIBridge(app)._handle_pit(types.SimpleNamespace(json=read)))


# --- box/lmu-recusa-com-fala


@pytest.mark.parametrize(
    ("line", "refusal"),
    [("/pit fuel 20", spoken.LMU_NO_BOX), ("/pit clear", spoken.LMU_NO_BOX), ("/pit tires all", spoken.LMU_NO_BOX),
     ("/chat 1", spoken.LMU_NO_CHAT)],
)
def test_comando_digitado_e_recusado_com_fala_so_no_lmu(
    make_app: Callable[[str], RaceEngineerApp], line: str, refusal: str
) -> None:
    """box/lmu-recusa-com-fala"""
    lmu, iracing = make_app("lmu"), make_app("iracing")
    for app in (lmu, iracing):
        assert app.handle_command(line) is True
    assert lmu.said == [refusal] and lmu.pit.history == []
    assert refusal not in iracing.said and iracing.pit.history != []


@pytest.mark.parametrize(
    ("body", "refusal"),
    [({"action": "fuel", "liters": 20}, spoken.LMU_NO_BOX), ({"action": "clear"}, spoken.LMU_NO_BOX),
     ({"action": "chat", "macro": 1}, spoken.LMU_NO_CHAT)],
)
def test_botao_e_recusado_com_fala_so_no_lmu(
    make_app: Callable[[str], RaceEngineerApp], body: dict[str, Any], refusal: str
) -> None:
    """box/lmu-recusa-com-fala"""
    lmu, iracing = make_app("lmu"), make_app("iracing")
    answer = _post_pit(lmu, body)
    assert answer.status == 409
    assert json.loads(answer.text) == {"ok": False, "error": refusal, "reason": "unsupported"}
    assert lmu.said == [refusal] and lmu.pit.history == []
    assert _post_pit(iracing, body).status == 200 and iracing.pit.history != []


def test_pedido_misto_faz_o_que_nao_e_de_box(make_app: Callable[[str], RaceEngineerApp]) -> None:
    """box/lmu-recusa-com-fala: recusa uma vez, e o volume muda."""
    volumes: list[tuple[str, int]] = []

    def volume(action: str, value: int) -> int:
        volumes.append((action, value))
        return 50

    actions = [
        CommandAction("set_fuel", {"liters": 20.0}), CommandAction("change_all_tires"),
        CommandAction("set_volume", {"value": 50}), CommandAction("send_chat_text", {"text": "oi"}),
    ]
    for game in ("lmu", "iracing"):
        app = make_app(game)
        volumes.clear()
        errors: list[str] = []
        done = CommandRouter.execute_actions(
            list(actions), app.latest_state, app.pit, volume_handler=volume, out_errors=errors
        )
        assert len(volumes) == 1
        if game == "lmu":
            assert errors == [spoken.LMU_NO_BOX, spoken.LMU_NO_CHAT]
            assert done[:2] == errors and len(done) == 3 and app.pit.history == []
        else:
            assert spoken.LMU_NO_BOX not in done and app.pit.history != []


def test_voz_desfazer_e_auto_fuel(make_app: Callable[[str], RaceEngineerApp]) -> None:
    """box/lmu-recusa-com-fala: a frase falada recusa; desfazer e Auto-Fuel nao enviam nada."""
    app = make_app("lmu")
    for phrase in ("coloca 20 litros", "troca os quatro pneus", "limpa o box"):
        actions = CommandRouter.parse_local_actions(phrase)
        assert actions, phrase
        assert CommandRouter.execute_actions(actions, app.latest_state, app.pit) == [spoken.LMU_NO_BOX]
    app._apply_revert_last_action()
    app.latest_state.session_type, app.latest_state.is_on_track = "Race", True
    assert AutoFuelController(app.pit).evaluate(app.latest_state) is None
    assert app.pit.history == []


def test_ultima_porta_do_box_tambem_recusa() -> None:
    """box/lmu-recusa-com-fala: um caminho novo que esqueca de perguntar recebe erro, e nao sucesso."""
    lmu, iracing = PitController(LMUMockClient()), PitController(MockTelemetryClient())
    for call in (
        lambda p: p.set_fuel(20.0), lambda p: p.clear_all(), lambda p: p.change_all_tires(),
        lambda p: p.send_chat_macro(1), lambda p: p.send_chat_text("oi"),
    ):
        with pytest.raises(CommandsNotSupported):
            call(lmu)
        call(iracing)
    assert lmu.history == [] and iracing.history != []
    assert (iracing.refusal(), iracing.refusal(chat=True)) == (None, None)


def test_recusa_diz_onde_marcar_e_o_que_pedir() -> None:
    """box/lmu-recusa-com-fala"""
    assert "menu de box do jogo" in spoken.LMU_NO_BOX and "quanto de combustível" in spoken.LMU_NO_BOX
    assert "chat do próprio jogo" in spoken.LMU_NO_CHAT and "quem está na minha frente" in spoken.LMU_NO_CHAT


def test_box_nesta_volta_nao_inventa_o_plano(make_app: Callable[[str], RaceEngineerApp]) -> None:
    """box/lmu-recusa-com-fala: o LMU nao informa o que esta marcado, entao o app nao diz que nao ha nada."""
    replies = {}
    for game in ("lmu", "iracing"):
        app = make_app(game)
        app.latest_state.pit.pit_sv_flags = 0
        state = app.latest_state
        replies[game, "box"] = CommandRouter().try_handle_local("box nesta volta", state, app.pit).reply
        replies[game, "plano"] = CommandRouter.try_handle_factual_query("o que está marcado no box", state).reply
    assert replies["lmu", "box"].startswith("Entendido, box nesta volta. ") and "marcado" not in replies["lmu", "box"]
    assert replies["lmu", "plano"] == spoken.LMU_NO_PLAN
    assert replies["iracing", "box"] == "Entendido, box nesta volta. Nada marcado no box agora."


def test_recusa_cabe_em_duas_frases() -> None:
    """box/lmu-recusa-com-fala e box/resposta-em-duas-frases: uma frase cada, e juntas viram uma so."""
    for text in (spoken.LMU_NO_BOX, spoken.LMU_NO_CHAT, spoken.LMU_NO_PLAN):
        assert text.count(".") == 1
    assert spoken.reply(["radar aberto"], [spoken.LMU_NO_BOX, spoken.LMU_NO_CHAT]).count(".") == 2


# --- telemetria/historico-por-jogo


def _profile(store: SessionStore, environment: str) -> Path:
    return store.update_profile_from_session(
        car_name="Carro", track_name="Le Mans", environment=environment, session_type="Race",
        session_file=Path("s.json"), laps=[], corner_summary=[],
    )


def test_historico_de_cada_jogo_na_sua_pasta(tmp_path: Path) -> None:
    """telemetria/historico-por-jogo: o do iRacing fica onde sempre esteve."""
    store = SessionStore(base_dir=tmp_path / "data" / "sessions", mock_dir=tmp_path / "cache" / "mock_sessions")
    want = {
        ("iracing", "offline"): "data/sessions", ("iracing", "mock"): "cache/mock_sessions",
        ("lmu", "offline"): "data/sessions_lmu", ("lmu", "mock"): "cache/mock_sessions_lmu",
    }
    for (game, environment), folder in want.items():
        store.game = game
        path = _profile(store, environment)
        assert path.is_relative_to(tmp_path / folder)
        assert json.loads(path.read_text(encoding="utf-8"))["game"] == game
    store.game = "lmu"
    assert len(store.list_car_track_catalog()) == 1
    assert store.get_recent_avg_fuel("Carro", "Le Mans", "offline") is None


def test_arquivo_sem_jogo_e_do_iracing(tmp_path: Path) -> None:
    """telemetria/historico-por-jogo: historico antigo continua lido, no lugar dele, so pelo iRacing."""
    store = SessionStore(base_dir=tmp_path / "sessions", mock_dir=tmp_path / "mock")
    path = _profile(store, "offline")
    old = json.loads(path.read_text(encoding="utf-8"))
    del old["game"]
    path.write_text(json.dumps(old), encoding="utf-8")
    assert len(store.list_car_track_catalog()) == 1
    store.game = "lmu"
    assert store.list_car_track_catalog() == [] and path.exists()


def test_mapa_e_perda_no_box_por_jogo(tmp_path: Path) -> None:
    """telemetria/historico-por-jogo"""
    maps = TrackMapBuilder(cache_dir=tmp_path / "track_maps", default_pit_loss_sec=24.0)
    assert maps.cache_dir == tmp_path / "track_maps"
    maps._measured_pit_loss["le_mans"] = 60.0
    assert maps.get_pit_loss_sec("Le Mans") == 60.0
    maps.set_game("lmu")
    assert maps.cache_dir == tmp_path / "track_maps_lmu" and maps.get_pit_loss_sec("Le Mans") == 24.0


def test_troca_de_jogo_troca_as_pastas(make_app: Callable[[str], RaceEngineerApp]) -> None:
    """telemetria/historico-por-jogo"""
    app = make_app("iracing")
    before = (app.session_store.root, app.track_map.cache_dir)
    app._switch_game("lmu")
    assert app.session_store.root == before[0].with_name(before[0].name + "_lmu")
    assert app.track_map.cache_dir == before[1].with_name(before[1].name + "_lmu")
    app._switch_game("iracing")
    assert (app.session_store.root, app.track_map.cache_dir) == before


# --- telemetria/simulado-do-lmu


def test_simulado_do_lmu_e_multiclasse_com_os_dados_dele() -> None:
    """telemetria/simulado-do-lmu"""
    client = create_client("mock", {}, "lmu")
    assert isinstance(client, LMUMockClient) and type(create_client("mock", {}, "iracing")) is MockTelemetryClient
    assert client.connect()
    state = client.read_state()
    own = next(r for r in state.standings if r.is_player)
    assert {r.car_class_name for r in state.standings} == {"Hypercar", "LMP2", "LMGT3"} and own.car_class_name == "LMGT3"
    assert state.game == "lmu" and "Sarthe" in state.track_name and state.energy is not None
    assert {state.tires.fl.compound, state.tires.rl.compound} == {"M", "H"}
    assert all(r.irating is None and not r.license_str for r in state.standings)
    assert (state.player_irating, state.incidents.my_incident_count, state.pit.pit_sv_flags) == (None, 0, 0)
    for klass in ("Hypercar", "LMP2", "LMGT3"):
        rows = [r for r in state.standings if r.car_class_name == klass]
        assert [r.class_position for r in rows] == list(range(1, len(rows) + 1)) and rows[0].gap_to_leader_sec == 0.0


def test_simulado_do_lmu_tem_amarela_geral_e_troca_de_piloto() -> None:
    """telemetria/simulado-do-lmu"""
    client = LMUMockClient()
    client.connect()
    client._current_lap, client._lap_dist_pct = 1, 0.3
    before = client.read_state()
    assert before.fcy == "none" and not any(r.driver_swaps for r in before.standings)
    seen = set()
    for dist in (0.25, 0.4, 0.65):
        client._current_lap, client._lap_dist_pct = 3, dist
        state = client.read_state()
        seen.add(state.fcy)
        assert "caution" in state.active_flags
    assert seen == {"pits_closed", "pits_open", "resume"}
    assert [r.driver_swaps for r in state.standings if r.driver_swaps] == [1]


# --- telemetria/lmu-dados-proprios e telemetria/lmu-plugins-desligados, ate a tela


def test_dados_do_lmu_chegam_a_tela_e_ao_processo_dos_overlays(make_app: Callable[[str], RaceEngineerApp]) -> None:
    """telemetria/lmu-dados-proprios e telemetria/desgaste-num-campo-so"""
    app = make_app("lmu")
    data = frame()
    data.scoring.vehScoringInfo[3].mDriverName = b"Piloto 04"
    client = FakeGame(data).client()
    client.read_state()
    data.scoring.vehScoringInfo[3].mDriverName = b"Piloto 44"
    state = app._latest_state = client.read_state()
    sent = json.loads(json.dumps(WebUIBridge(app).build_state_payload()))
    assert sent["energy"]["level_pct"] == 75.0 and sent["fcy"] == "none" and sent["player_at_wheel"] is True
    assert (sent["tires"]["fl"]["wear_pct"], sent["tires"]["fl"]["wear_estimated"]) == (90, False)
    remote = RaceState()
    apply_bridge_messages_to_state(remote, sent)
    assert (remote.energy, remote.track_limits, remote.damage) == (state.energy, state.track_limits, state.damage)
    assert remote.tires.rr.live_wear_pct == state.tires.rr.live_wear_pct and remote.tires.rr.compound == "M"


def test_quadro_do_iracing_leva_os_campos_vazios(make_app: Callable[[str], RaceEngineerApp]) -> None:
    """telemetria/lmu-dados-proprios"""
    sent = WebUIBridge(make_app("iracing")).build_state_payload()
    assert [sent[k] for k in ("energy", "fcy", "track_limits", "damage", "player_at_wheel")] == [None] * 5
    assert sent["tires"]["fl"]["live_wear_pct"] is None


def test_aviso_de_plugins_vai_para_a_tela_e_para_os_avisos(make_app: Callable[[str], RaceEngineerApp]) -> None:
    """telemetria/lmu-plugins-desligados: um aviso de sistema so, enquanto o motivo for o mesmo."""
    app = make_app("lmu")
    game = FakeGame(None)
    client = game.client()
    client.read_state()
    game.now += 16.0
    state = app._latest_state = client.read_state()
    banner = WebUIBridge(app).build_state_payload()["banner"]
    assert banner["level"] == "warning" and "Enable Plugins" in banner["text"]
    loop = _TelemetryLoopState()
    for notice in (state.notice, state.notice, "", state.notice):
        app._notice_stage(loop, notice)
    assert [n["text"] for n in app._system_feed].count(state.notice) == 2
