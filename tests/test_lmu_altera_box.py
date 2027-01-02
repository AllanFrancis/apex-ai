"""SPEC-20270102-0043: o pedido do piloto muda o menu de box do Le Mans Ultimate, e nada mais muda."""

from __future__ import annotations

from collections.abc import Callable, Iterator
import copy
import json
from pathlib import Path
from typing import Any

import pytest

from src.actions import lmu_box, spoken
from src.actions.command_router import ALLOWED_ACTIONS, CommandAction, CommandRouter
from src.actions.lmu_box import LmuBoxEditor
from src.actions.pit_controller import CommandsNotSupported, PitController
from src.main import RaceEngineerApp, _check_settings_patch
from src.telemetry import lmu_local_api as api_mod
from src.telemetry.lmu_client import LMUClient
from src.telemetry.lmu_local_api import LMULocalApi, MenuError
from src.telemetry.monitor import load_settings, local_api_config
from src.telemetry.state import RaceState
from tests.lmu_frames import FakeGame, frame

ROOT = Path(__file__).resolve().parents[1]
DEFAULTS = ROOT / "config" / "settings.default.yaml"
TIRES = ("Sem alteração", "Novo Médio ", "Novo Molhado ", "INVALID")


def _line(name: str, at: int, *options: str) -> dict[str, Any]:
    return {"PMC Value": 1, "currentSetting": at, "default": 0, "name": name, "settings": [{"text": t} for t in options]}


def _energy_car(tires: tuple[str, ...] = TIRES) -> list[dict[str, Any]]:
    return [
        _line("DRIVER:", 0, "A Ação"),
        _line("VIRTUAL ENERGY:", 100, *(f"{n}% {n // 4} voltas" for n in range(101))),
        _line("FUEL RATIO:", 1, "0.66", "0.67"),
        *(_line(f"{c} TIRE:", 0, *tires) for c in ("FL", "FR", "RL", "RR")),
        _line("FL PRESS:", 2, "136", "137 (+1)", "138 (+2)"),
    ]


def _fuel_car(unit: str = "L") -> list[dict[str, Any]]:
    return [_line("FUEL:", 10, *(f"{n}{unit} {n // 3} voltas" for n in range(0, 91))), *_energy_car()[3:]]


class Menu:
    """O jogo: guarda o menu, aplica o que recebe e anota cada conversa."""

    def __init__(self, rows: list[dict[str, Any]] | None = None) -> None:
        self.rows = rows if rows is not None else _energy_car()
        self.now = 1000.0
        self.log: list[tuple[str, float]] = []
        self.sent: list[Any] = []
        self.read_status = self.send_status = 200
        self.read_error: Exception | None = None
        self.send_error: Exception | None = None
        self.applies = True
        self.on_read: Callable[[], None] = lambda: None
        self.api = LMULocalApi(True, get=self.get, clock=lambda: self.now, threaded=False, write=True, send=self.send, sleep=self.sleep)
        self.api.follow(("Pista", 10), 100.0, True, "Eu")

    def sleep(self, seconds: float) -> None:
        assert seconds > 0.0
        self.now += seconds

    def get(self, port: int, path: str) -> tuple[int, bytes]:
        assert path == api_mod.PATHS["plan"]
        self.log.append(("GET", self.now))
        if self.read_error is not None:
            raise self.read_error
        body = json.dumps(self.rows).encode()
        self.on_read()
        return self.read_status, body

    def send(self, port: int, body: bytes) -> int:
        self.log.append(("POST", self.now))
        rows = json.loads(body)
        assert isinstance(rows, list), "fora de lista, o jogo cai"
        self.sent.append(rows)
        if self.applies:
            self.rows = rows
        if self.send_error is not None:
            raise self.send_error
        return self.send_status

    def at(self, name: str) -> int:
        return next(r["currentSetting"] for r in self.rows if r["name"] == name)

    @property
    def wheels(self) -> list[int]:
        return [self.at(f"{c} TIRE:") for c in ("FL", "FR", "RL", "RR")]


@pytest.fixture
def menu() -> Menu:
    return Menu()


def _pit(menu: Menu) -> PitController:
    return PitController(LMUClient(local_api=menu.api))


def _say(text: str, pit: PitController) -> str | None:
    routed = CommandRouter().try_handle_local(text, RaceState(connected=True, game="lmu"), pit)
    return routed.reply if routed.handled else None


def _to(name: str, at: int) -> Callable[[Any], dict[str, int]]:
    return lambda _menu: {name: at}


# --- telemetria/lmu-escrita-do-box


def test_devolve_a_lista_inteira_com_so_a_linha_pedida_mudada(menu: Menu) -> None:
    """telemetria/lmu-escrita-do-box: le na hora, um envio, rele, e no maximo uma leitura por segundo."""
    expected = copy.deepcopy(menu.rows)
    expected[1]["currentSetting"] = 60
    before, after = menu.api.change(_to("VIRTUAL ENERGY:", 60))
    assert menu.sent == [expected]
    assert before["VIRTUAL ENERGY:"] == 100 and after["VIRTUAL ENERGY:"] == 60
    assert [kind for kind, _ in menu.log] == ["GET", "POST", "GET"]
    reads = [at for kind, at in menu.log if kind == "GET"]
    assert reads[1] - reads[0] >= api_mod.MIN_GAP_SEC
    assert menu.api.data().plan.energy_pct == 60.0  # as telas ja mostram o plano novo
    # ja esta como pedido: nada e enviado
    menu.api.change(_to("VIRTUAL ENERGY:", 60))
    assert len(menu.sent) == 1


def test_o_unico_envio_e_o_post_do_menu_em_127(monkeypatch: pytest.MonkeyPatch) -> None:
    """telemetria/lmu-escrita-do-box e projeto/so-sdk-oficial"""
    sent: list[Any] = []

    class Conn:
        def __init__(self, host: str, port: int, timeout: float) -> None:
            sent.append((host, port))

        def request(self, *args: Any) -> None:
            sent.append(args)

        def getresponse(self) -> Any:
            return type("R", (), {"status": 200, "read": lambda _s, n: b""})()

        def close(self) -> None:
            sent.append("fechou")

    monkeypatch.setattr(api_mod.http.client, "HTTPConnection", Conn)
    assert api_mod.http_change(7000, b"[]") == 200
    assert sent == [
        ("127.0.0.1", 7000),
        ("POST", "/rest/garage/PitMenu/loadPitMenu", b"[]", {"Content-Type": "application/json"}),
        "fechou",
    ]


@pytest.mark.parametrize("case", ["leitura", "alteracao", "fora da pista", "outro piloto"])
def test_sem_chave_ou_sem_o_piloto_no_carro_nada_sai(menu: Menu, case: str) -> None:
    """telemetria/lmu-escrita-do-box"""
    if case == "leitura":
        menu.api.configure(False, 6397, True)
    elif case == "alteracao":
        menu.api.configure(True, 6397, False)
    else:
        menu.api.follow(("Pista", 10), 101.0, case != "fora da pista", "Eu", at_wheel=case != "outro piloto")
    with pytest.raises(MenuError):
        menu.api.change(_to("VIRTUAL ENERGY:", 60))
    assert menu.log == []


def test_outro_piloto_ao_volante_vem_da_memoria(menu: Menu) -> None:
    """telemetria/lmu-escrita-do-box: o leitor avisa quem esta com o carro."""
    game = FakeGame(frame())
    client = LMUClient(
        open_memory=game.open, game_running=lambda: True, clock=lambda: game.now, local_api=menu.api
    )
    assert client.connect() and client.read_state().player_at_wheel and menu.api._at_wheel
    game.data.scoring.scoringInfo.mPlayerName = b"Outro"
    assert client.read_state().player_at_wheel is False and not menu.api._at_wheel
    game.data.scoring.scoringInfo.mPlayerName = b""  # sem saber quem dirige, tambem nao
    assert client.read_state().player_at_wheel is None and not menu.api._at_wheel


@pytest.mark.parametrize("rows", [
    {"name": "VIRTUAL ENERGY:"}, [], ["x"], [_line("A:", 5, "um")], [_line("A:", 0, "um"), _line("A:", 0, "um")],
    [{**_line("A:", 0, "um"), "currentSetting": True}], [{**_line("A:", 0), "settings": [{"texto": 1}]}],
])
def test_menu_em_formato_desconhecido_nao_e_devolvido(rows: Any) -> None:
    """telemetria/lmu-escrita-do-box"""
    menu = Menu()
    menu.rows = rows
    with pytest.raises(MenuError, match="não mudei nada"):
        menu.api.change(_to("A:", 0))
    assert menu.sent == []


def test_sessao_que_muda_durante_a_leitura_cancela_o_envio(menu: Menu) -> None:
    """telemetria/lmu-escrita-do-box"""
    menu.on_read = lambda: menu.api.follow(("Outra", 1), 0.0, True, "Eu")
    with pytest.raises(MenuError):
        menu.api.change(_to("VIRTUAL ENERGY:", 60))
    assert menu.sent == []


@pytest.mark.parametrize("status", [403, 429])
def test_recusa_do_jogo_desliga_ate_a_sessao_acabar(menu: Menu, status: int) -> None:
    """telemetria/lmu-escrita-do-box: uma vez so, sem repetir, e religar a chave nao passa por cima."""
    menu.send_status, menu.applies = status, False
    with pytest.raises(MenuError, match="não aceitou"):
        menu.api.change(_to("VIRTUAL ENERGY:", 60))
    assert len(menu.sent) == 1 and menu.api.take_notice() == api_mod.CHANGE_BLOCKED_NOTICE
    menu.send_status = 200
    menu.api.configure(False, 6397, False)
    menu.api.configure(True, 6397, True)
    menu.api.follow(("Pista", 10), 200.0, True, "Eu")
    with pytest.raises(MenuError, match="desligada"):
        menu.api.change(_to("VIRTUAL ENERGY:", 60))
    menu.api.follow(("Pista", 11), 0.0, True, "Eu")
    menu.applies = True
    assert menu.api.change(_to("VIRTUAL ENERGY:", 60))[1]["VIRTUAL ENERGY:"] == 60


def test_tres_falhas_seguidas_desligam_e_um_acerto_zera(menu: Menu) -> None:
    """telemetria/lmu-escrita-do-box"""
    def fail() -> None:
        menu.read_error = OSError()
        with pytest.raises(MenuError):
            menu.api.change(_to("VIRTUAL ENERGY:", 60))
        menu.read_error = None

    fail(), fail()
    menu.api.change(_to("VIRTUAL ENERGY:", 50))
    fail(), fail()
    assert menu.api.take_notice() == ""
    menu.applies = False  # a terceira: enviado e nunca confirmado
    assert menu.api.change(_to("VIRTUAL ENERGY:", 60))[1]["VIRTUAL ENERGY:"] == 50
    assert menu.api.take_notice() == api_mod.CHANGE_FAILING_NOTICE
    with pytest.raises(MenuError, match="desligada"):
        menu.api.change(_to("VIRTUAL ENERGY:", 60))


@pytest.mark.parametrize("status", [403, 429])
def test_recusa_na_releitura_tambem_desliga(menu: Menu, status: int) -> None:
    """telemetria/lmu-escrita-do-box: nem mais uma leitura depois da recusa."""
    menu.on_read = lambda: setattr(menu, "read_status", status if menu.sent else 200)
    menu.api.change(_to("VIRTUAL ENERGY:", 60))
    assert [kind for kind, _ in menu.log] == ["GET", "POST", "GET"]
    assert menu.api.take_notice() == api_mod.CHANGE_BLOCKED_NOTICE
    with pytest.raises(MenuError, match="desligada"):
        menu.api.change(_to("VIRTUAL ENERGY:", 50))


def test_leitura_comecada_antes_do_envio_nao_traz_o_plano_velho(menu: Menu) -> None:
    """telemetria/lmu-escrita-do-box"""
    def change_in_the_middle() -> None:
        menu.on_read = lambda: None
        menu.api.change(_to("VIRTUAL ENERGY:", 60))

    menu.on_read = change_in_the_middle
    menu.api.step()
    assert menu.sent and menu.api.data().plan.energy_pct == 60.0


def test_envio_sem_resposta_nao_repete_e_a_releitura_decide(menu: Menu) -> None:
    """telemetria/lmu-escrita-do-box"""
    menu.send_error = TimeoutError()
    assert menu.api.change(_to("VIRTUAL ENERGY:", 60))[1]["VIRTUAL ENERGY:"] == 60
    assert len(menu.sent) == 1


# --- box/lmu-altera-o-menu


@pytest.mark.parametrize(("text", "energy", "wheels"), [
    ("coloca 60 por cento de energia", 60, [0, 0, 0, 0]),
    ("coloca sessenta por cento de energia", 60, [0, 0, 0, 0]),
    ("coloca sessenta e cinco por cento de energia", 65, [0, 0, 0, 0]),
    ("deixa a energia em 45%", 45, [0, 0, 0, 0]),
    ("zera a energia", 0, [0, 0, 0, 0]),
    ("põe energia 60 e troca os quatro pneus", 60, [1, 1, 1, 1]),
    ("troca os quatro pneus", 100, [1, 1, 1, 1]),
    ("coloca pneus médios na frente", 100, [1, 1, 0, 0]),
    ("troca os pneus traseiros", 100, [0, 0, 1, 1]),
    ("troca os pneus do lado esquerdo", 100, [1, 0, 1, 0]),
    ("troca só o pneu dianteiro direito", 100, [0, 1, 0, 0]),
    ("coloca pneu de chuva", 100, [2, 2, 2, 2]),
    ("limpa o box", 0, [0, 0, 0, 0]),
    ("bota 70 porcento de energia e pneus médios", 70, [1, 1, 1, 1]),
    ("coloca pneu de chuva na frente", 100, [2, 2, 0, 0]),
    ("coloca 60% de energia no próximo box, por favor", 60, [0, 0, 0, 0]),
])
def test_pedido_falado_marca_no_menu(menu: Menu, text: str, energy: int, wheels: list[int]) -> None:
    """box/lmu-altera-o-menu"""
    reply = _say(text, _pit(menu))
    assert reply and (menu.at("VIRTUAL ENERGY:"), menu.wheels) == (energy, wheels), reply
    assert menu.at("FL PRESS:") == 2 and menu.at("FUEL RATIO:") == 1 and len(menu.sent) == 1


def test_resposta_diz_o_que_ficou_marcado(menu: Menu) -> None:
    """box/lmu-altera-o-menu"""
    reply = _say("põe energia 60 e troca os quatro pneus", _pit(menu))
    assert reply and "energia virtual em 60 por cento" in reply and "quatro pneus com composto médio" in reply
    menu.applies = False
    reply = _say("coloca 30 por cento de energia", _pit(menu))
    assert reply and "Não consegui confirmar" in reply and "30 por cento" in reply


@pytest.mark.parametrize("text", [
    "não mexe na energia", "quanto de energia eu coloco?", "estou com 60 por cento de energia", "coloca mais 10 por cento de energia",
    "energia para 60 voltas", "60 por cento de energia",
    "por volta gasto 4 por cento de energia", "ele colocou 60 por cento de energia", "o líder marcou 80 por cento de energia",
    "quero terminar com 5 por cento de energia", "quero saber quando chegar a 20 por cento de energia",
    "coloca energia pra 20 minutos", "tira o pé pra economizar energia", "energia em 5 por cento", "o líder trocou os quatro pneus", "ele vai trocar os quatro pneus",
    "não coloca 60 por cento de energia",
])
def test_frase_que_nao_e_ordem_de_energia_nao_envia(menu: Menu, text: str) -> None:
    """box/lmu-altera-o-menu e box/pergunta-nao-age"""
    _say(text, _pit(menu))
    assert menu.sent == []


@pytest.mark.parametrize(("text", "why"), [
    ("coloca 40 litros", lmu_box.NEEDS_PERCENT),
    ("coloca 140 por cento de energia", "0 a 100"),
    ("coloca pneus duros", lmu_box.NO_COMPOUND),
    ("limpa o para-brisa", lmu_box.NO_SERVICE),
    ("troca os quatro pneus e limpa o para-brisa", lmu_box.NO_SERVICE),
    ("abastece até o fim", lmu_box.NO_FINISH),
    ("coloca 60 por cento de energia e troca os freios", lmu_box.NOT_MARKED),
    ("troca os quatro pneus e completa a energia", lmu_box.UNCLEAR_ENERGY),
    ("coloca 60 por cento de energia, não, 70", lmu_box.UNCLEAR_ENERGY),
    ("coloca pneus médios na frente e duros atrás", lmu_box.ONE_COMPOUND),
    ("coloca pneus de chuva na frente e médios atrás", lmu_box.ONE_COMPOUND),
])
def test_pedido_que_o_menu_nao_atende_nao_muda_nada(menu: Menu, text: str, why: str) -> None:
    """box/lmu-altera-o-menu"""
    reply = _say(text, _pit(menu))
    assert reply and why.rstrip(".") in reply and menu.sent == []


def test_litros_no_carro_sem_energia() -> None:
    """box/lmu-altera-o-menu: arredonda para cima, como no iRacing; galao e quantidade demais sao recusados."""
    menu = Menu(_fuel_car())
    reply = _say("coloca 40,5 litros", _pit(menu))
    assert menu.at("FUEL:") == 41 and reply and "41 litros" in reply
    assert "em litros" in str(_say("coloca 60 por cento de energia", _pit(menu))) and len(menu.sent) == 1
    assert "90 litros, o máximo do menu" in str(_say("coloca 91 litros", _pit(menu))) and menu.at("FUEL:") == 90
    assert "máximo" not in str(_say("coloca 90 litros", _pit(menu))) and menu.at("FUEL:") == 90
    _say("tira o combustível", _pit(menu))
    assert menu.at("FUEL:") == 0
    gallons = Menu(_fuel_car(" gal"))
    assert "galões" in str(_say("coloca 40 litros", _pit(gallons))) and gallons.sent == []


def test_composto_ambiguo_pergunta_e_o_ja_marcado_fica() -> None:
    """box/lmu-altera-o-menu: mais de um de pista seca, nomes em ingles e pneu usado."""
    menu = Menu(_energy_car(("No Change", "Used Medium", "New Soft", "New Medium", "New Hard", "New Wet")))
    pit = _pit(menu)
    assert "Diga o composto" in str(_say("troca os quatro pneus", pit)) and menu.sent == []
    # palavra solta nao escolhe o composto
    for loose in ("troca os pneus, o carro está duro de guiar", "troca os quatro pneus, os médios acabaram"):
        assert "Diga o composto" in str(_say(loose, pit)) and menu.sent == []
    _say("coloca pneus médios", pit)
    assert menu.wheels == [3, 3, 3, 3]
    _say("troca os quatro pneus por duros", pit)
    assert menu.wheels == [4, 4, 4, 4]
    _say("coloca médios", pit)
    _say("troca os quatro pneus por médios", pit)
    _say("troca os pneus dianteiros", pit)
    assert menu.wheels == [3, 3, 0, 0]


@pytest.mark.parametrize("text", ["limpa tudo menos a energia", "limpa tudo, mantém a energia", "limpa o box mas mantém a energia"])
def test_limpar_com_a_energia_de_fora(menu: Menu, text: str) -> None:
    """box/lmu-altera-o-menu e box/limpar-tudo-com-ressalva"""
    pit = _pit(menu)
    _say("troca os quatro pneus", pit)
    _say(text, pit)
    assert menu.at("VIRTUAL ENERGY:") == 100 and menu.wheels == [0, 0, 0, 0]


def test_apenas_energia_desmarca_os_pneus_e_diz(menu: Menu) -> None:
    """box/lmu-altera-o-menu e box/apenas-limpa-antes"""
    pit = _pit(menu)
    _say("troca os quatro pneus", pit)
    reply = _say("apenas coloca 60 por cento de energia", pit)
    assert menu.at("VIRTUAL ENERGY:") == 60 and menu.wheels == [0, 0, 0, 0] and reply and "desmarcada" in reply


# --- box/lmu-recusa-com-fala


def test_chave_desligada_recusa_como_antes(menu: Menu) -> None:
    """box/lmu-recusa-com-fala"""
    menu.api.configure(True, 6397, False)
    pit = _pit(menu)
    assert pit.menu_editor is None and _say("coloca 40 litros", pit) == spoken.LMU_NO_BOX
    assert menu.log == [] and pit.history == []


def test_so_o_pedido_do_piloto_passa(menu: Menu) -> None:
    """box/lmu-recusa-com-fala: com a chave ligada, IA, botao, Auto-Fuel e chat seguem recusados."""
    pit, state = _pit(menu), RaceState(connected=True, game="lmu")
    asked = [CommandAction("set_fuel", {"liters": 20.0}), CommandAction("change_tires", {"lf": True})]
    assert CommandRouter.execute_actions(asked, state, pit) == [spoken.LMU_ASK_DIRECT]  # caminho da IA
    assert not {"set_energy", "lmu_menu_changed"} & ALLOWED_ACTIONS
    for order in (lambda: pit.set_fuel(20.0), pit.clear_all, lambda: pit.change_tires(lf=True), lambda: pit.send_chat_text("oi")):
        with pytest.raises(CommandsNotSupported):
            order()
    assert _say("escreve no chat boa corrida", pit) == spoken.LMU_NO_CHAT
    assert menu.log == [] and pit.history == []


def test_no_iracing_nada_muda() -> None:
    """box/lmu-recusa-com-fala e projeto/so-sdk-oficial: a energia nao existe la, e o editor nunca aparece."""
    from src.telemetry.mock_client import MockTelemetryClient

    pit = PitController(MockTelemetryClient())
    assert pit.menu_editor is None
    state = RaceState(connected=True)
    assert not CommandRouter().try_handle_local("coloca 60 por cento de energia", state, pit).handled
    assert CommandRouter().try_handle_local("coloca 40 litros", state, pit).handled and pit.history


# --- box/lmu-desfazer-menu


@pytest.fixture
def app(tmp_path: Path, menu: Menu) -> Iterator[RaceEngineerApp]:
    built = RaceEngineerApp(
        load_settings(DEFAULTS, "lmu"), config_path=tmp_path / "settings.yaml", env_path=tmp_path / ".env", mode="mock",
        game="lmu", dry_run_audio=True, enable_voice=False,
    )
    built.telemetry.local_api = menu.api
    yield built
    built.stop()


def _ask(app: RaceEngineerApp, text: str) -> str:
    return app.strategist.ask(text, RaceState(connected=True, game="lmu"), speak=False).text


def test_desfazer_devolve_so_o_que_o_pedido_mudou(app: RaceEngineerApp, menu: Menu) -> None:
    """box/lmu-desfazer-menu: a linha que o piloto mudou depois, no jogo, fica como ele deixou."""
    _ask(app, "põe energia 60 e troca os quatro pneus")
    next(r for r in menu.rows if r["name"] == "FL TIRE:")["currentSetting"] = 2
    assert "box como estava" in _ask(app, "desfaz")
    assert menu.at("VIRTUAL ENERGY:") == 100 and menu.wheels == [2, 0, 0, 0]


def test_desfazer_em_ordem_e_com_outro_ajuste_junto(app: RaceEngineerApp, menu: Menu) -> None:
    """box/lmu-desfazer-menu"""
    volume = app.audio.volume_pct
    _ask(app, "coloca 60 por cento de energia e volume em 30 por cento")
    assert menu.at("VIRTUAL ENERGY:") == 60 and app.audio.volume_pct == 30
    _ask(app, "coloca 50 por cento de energia")
    _ask(app, "desfaz")
    assert menu.at("VIRTUAL ENERGY:") == 60 and app.audio.volume_pct == 30
    _ask(app, "desfaz")
    assert menu.at("VIRTUAL ENERGY:") == 100 and app.audio.volume_pct == volume


def test_desfazer_que_falha_pode_ser_pedido_de_novo(app: RaceEngineerApp, menu: Menu) -> None:
    """box/lmu-desfazer-menu"""
    _ask(app, "coloca 60 por cento de energia")
    menu.read_error = OSError()
    assert _ask(app, "desfaz") == api_mod.MENU_UNREAD
    menu.read_error = None
    _ask(app, "desfaz")
    assert menu.at("VIRTUAL ENERGY:") == 100
    _ask(app, "coloca 60 por cento de energia")
    next(r for r in menu.rows if r["name"] == "VIRTUAL ENERGY:")["currentSetting"] = 70
    assert _ask(app, "desfaz") == lmu_box.CHANGED_BY_HAND and menu.at("VIRTUAL ENERGY:") == 70


def test_desfazer_misto_guarda_so_a_parte_do_box(app: RaceEngineerApp, menu: Menu) -> None:
    """box/lmu-desfazer-menu"""
    volume = app.audio.volume_pct
    _ask(app, "coloca 60 por cento de energia e volume em 30 por cento")
    menu.read_error = OSError()
    assert api_mod.MENU_UNREAD in _ask(app, "desfaz") and app.audio.volume_pct == volume
    menu.read_error = None
    _ask(app, "volume em 20 por cento")
    _ask(app, "desfaz")
    _ask(app, "desfaz")
    assert menu.at("VIRTUAL ENERGY:") == 100 and app.audio.volume_pct == volume


def test_chave_desligada_nao_prende_o_desfazer(app: RaceEngineerApp, menu: Menu) -> None:
    """box/lmu-desfazer-menu"""
    volume = app.audio.volume_pct
    _ask(app, "volume em 30 por cento")
    _ask(app, "coloca 60 por cento de energia")
    menu.api.configure(True, 6397, False)
    assert _ask(app, "desfaz") == spoken.LMU_NO_BOX
    _ask(app, "desfaz")
    assert app.audio.volume_pct == volume and menu.at("VIRTUAL ENERGY:") == 60


def test_a_ia_nao_desfaz_o_box(app: RaceEngineerApp, menu: Menu) -> None:
    """box/lmu-recusa-com-fala e box/lmu-desfazer-menu"""
    _ask(app, "coloca 60 por cento de energia")
    state = RaceState(connected=True, game="lmu")
    text, _, _ = app.strategist._apply_ai_actions("Pronto.", [{"name": "revert_last_action", "params": {}}], state)
    assert "diga 'desfaz'" in text and menu.at("VIRTUAL ENERGY:") == 60
    _ask(app, "desfaz")
    assert menu.at("VIRTUAL ENERGY:") == 100


def test_pedido_recusado_nao_entra_no_desfazer(app: RaceEngineerApp, menu: Menu) -> None:
    """box/lmu-desfazer-menu"""
    _ask(app, "coloca 40 litros")
    _ask(app, "coloca 100 por cento de energia")  # ja estava
    assert menu.sent == [] and not app._undo_stack


def test_linha_sem_releitura_ainda_pode_ser_desfeita(menu: Menu) -> None:
    """box/lmu-desfazer-menu: enviado e nao conferido pode ter mudado."""
    menu.on_read = lambda: setattr(menu, "read_error", OSError())
    editor = LmuBoxEditor(menu.api)
    done, errors, rows = editor.apply([CommandAction("set_energy", {"percent": 60.0})])
    assert done == [] and "confirmar" in errors[0] and rows == {"VIRTUAL ENERGY:": (100, 60)}
    menu.read_error, menu.on_read = None, lambda: None
    assert editor.restore(rows) == (True, lmu_box.RESTORED) and menu.at("VIRTUAL ENERGY:") == 100


# --- interface/lmu-alterar-box-chave


def test_chave_de_alterar_o_box(app: RaceEngineerApp, menu: Menu) -> None:
    """interface/lmu-alterar-box-chave: de fabrica desligada, depende da leitura, vale na hora e recusa outro tipo."""
    assert load_settings(DEFAULTS, "lmu")["local_api"]["write"] is False
    assert local_api_config({"local_api": {"enabled": True, "write": "sim"}})[2] is False
    app.apply_settings_update({"local_api": {"enabled": False, "write": True}})
    assert not menu.api.can_change
    assert app.apply_settings_update({"local_api": {"enabled": True}})["local_api"]["write"] is True and menu.api.can_change
    app.apply_settings_update({"local_api": {"write": False}})
    assert not menu.api.can_change and menu.api.enabled
    for bad in ("sim", 1, None):
        with pytest.raises(ValueError, match="local_api.write"):
            _check_settings_patch({"local_api": {"write": bad}})
    view = (ROOT / "frontend/src/views/SettingsView.tsx").read_text(encoding="utf-8")
    assert "Deixar o engenheiro alterar o box" in view and "sem documentação pública" in view
    assert "disabled={!cfg.local_api?.enabled}" in view
