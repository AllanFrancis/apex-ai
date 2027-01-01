"""Respostas locais do engenheiro: curtas, em portugues de piloto, e a pausa do Auto-Fuel sem depender do texto."""
from __future__ import annotations

import json
from pathlib import Path
import random
import re

import pytest

from src.actions import command_router as router_mod
from src.actions import spoken
from src.actions.command_router import (
    PAUSE_AUTO_FUEL_SIGNALS,
    SIGNAL_BOX_CLEARED,
    SIGNAL_FUEL,
    CommandAction,
    CommandRouter,
)
from src.actions.pit_controller import PitController
from src.ai import strategist as strategist_mod
from src.ai.strategist import RaceStrategist
from src.audio import alerts as alerts_mod
from src.audio.alerts import PhraseBook, phrase_versions
from src.audio.tts_client import normalize_ptbr_for_tts
from src.telemetry.monitor import load_settings
from src.main import RaceEngineerApp
from src import main as main_mod
from src.telemetry.mock_client import MockTelemetryClient
from src.telemetry.state import (
    CarDiagnosticsState,
    FuelState,
    IncidentState,
    PitState,
    RaceState,
    RivalInfo,
    TimingState,
)

STYLES = ("serio", "parceiro", "resenha")
SYMBOLS = re.compile(r"[()/~%]|\b(?:LF|RF|LR|RR|SDK|Wet|Dry|cooldown)\b|\d[.,]?\d*x\b|\w_\w")


def _sentences(text: str) -> int:
    return len([part for part in re.split(r"(?<=[.!?])\s+", text.strip()) if part])


@pytest.fixture
def book(monkeypatch: pytest.MonkeyPatch) -> PhraseBook:
    fresh = PhraseBook(rng=random.Random(11))
    monkeypatch.setattr(alerts_mod, "PHRASE_BOOK", fresh)
    return fresh


def _pit() -> PitController:
    return PitController(MockTelemetryClient(), announce_confirmations=False)


def _state(**kwargs) -> RaceState:
    fuel = kwargs.pop("fuel", FuelState(level_l=20.0, max_capacity_l=100.0))
    return RaceState(connected=True, is_on_track=True, fuel=fuel, **kwargs)


def _run(actions: list[CommandAction], state: RaceState | None = None, **handlers):
    errors: list[str] = []
    signals: set[str] = set()
    done = CommandRouter.execute_actions(
        actions, state or _state(), _pit(), out_errors=errors, out_signals=signals, **handlers
    )
    return done, errors, signals


def _local(text: str, state: RaceState | None = None, **handlers):
    return CommandRouter().try_handle_local(text, state or _state(), _pit(), **handlers)


def _openers(style: str) -> set[str]:
    return set(phrase_versions(spoken.CONFIRM_KEY, style))


# --- box/pausa-do-auto-fuel-por-sinal ------------------------------------------------------------


@pytest.mark.parametrize(
    ("action", "signal"),
    [
        (CommandAction("set_fuel", {"liters": 40.0}), SIGNAL_FUEL),
        (CommandAction("set_fuel", {"liters": 900.0}), SIGNAL_FUEL),
        (CommandAction("clear_fuel"), SIGNAL_FUEL),
        (CommandAction("clear_all"), SIGNAL_BOX_CLEARED),
    ],
)
def test_fuel_and_clear_actions_raise_the_pause_signal(action: CommandAction, signal: str, book: PhraseBook) -> None:
    """box/pausa-do-auto-fuel-por-sinal: quem mexe no combustivel ou limpa o box devolve o sinal."""
    _done, _errors, signals = _run([action])
    assert signals == {signal}
    assert signals & PAUSE_AUTO_FUEL_SIGNALS


@pytest.mark.parametrize(
    "action",
    [
        CommandAction("change_tires", {"lf": True, "rf": True, "lr": True, "rr": True}),
        CommandAction("tearoff_windshield"),
        CommandAction("fast_repair"),
        CommandAction("set_tire_compound", {"compound": "wet"}),
        CommandAction("set_fuel", {"liters": -3.0}),
        CommandAction("set_fuel", {"liters": float("nan")}),
        CommandAction("set_fuel_auto"),  # sem media e sem litros para manter: nada foi marcado
        CommandAction("send_chat_text", {"text": "tenho 30 litros de abastecimento"}),
    ],
)
def test_other_actions_and_failed_fuel_do_not_pause(action: CommandAction, book: PhraseBook) -> None:
    """box/pausa-do-auto-fuel-por-sinal: sem combustivel marcado nao ha sinal, mesmo com "litros" no texto."""
    full = _state(fuel=FuelState(level_l=100.0, max_capacity_l=100.0))
    _done, _errors, signals = _run([action], full)
    assert not signals & PAUSE_AUTO_FUEL_SIGNALS


@pytest.mark.parametrize("name", ["set_fuel_auto", "set_fuel_only"])
def test_fuel_to_the_finish_with_average_pauses(name: str, book: PhraseBook) -> None:
    """box/pausa-do-auto-fuel-por-sinal: "ate o fim" com media marca litros e devolve o sinal."""
    state = _state(fuel=FuelState(level_l=5.0, max_capacity_l=100.0, avg_per_lap_l=2.5), session_laps_remain=10)
    done, errors, signals = _run([CommandAction(name)], state)
    assert errors == [] and len(done) == 1 and "litros" in done[0]
    assert signals == {SIGNAL_FUEL}


def test_kept_liters_without_average_also_pause(book: PhraseBook) -> None:
    """box/pausa-do-auto-fuel-por-sinal: sem media, os litros que ja estavam marcados sao mantidos, e isso pausa."""
    marked = _state(pit=PitState(pit_sv_flags=0x10, pit_sv_fuel_l=35.0))
    only = _run([CommandAction("set_fuel_only")], marked)
    assert (only[0], only[2]) == (["35 litros mantidos"], {SIGNAL_FUEL})
    batch = [CommandAction("clear_all"), CommandAction("tearoff_windshield"), CommandAction("set_fuel_auto")]
    done, errors, signals = _run(batch, marked)
    assert "35 litros mantidos" in done and errors == [spoken.NO_FUEL_AVERAGE]
    assert SIGNAL_FUEL in signals
    one = _run([CommandAction("set_fuel_only")], _state(pit=PitState(pit_sv_flags=0x10, pit_sv_fuel_l=1.0)))
    assert one[0] == ["1 litro mantido"]


def test_fuel_only_without_average_fills_the_tank_and_pauses(book: PhraseBook) -> None:
    """box/pausa-do-auto-fuel-por-sinal: "so abastece" sem media completa o tanque, e isso e mexer."""
    done, errors, signals = _run([CommandAction("set_fuel_only")])
    assert (done, errors) == (["80 litros para completar o tanque"], [])
    assert signals == {SIGNAL_FUEL}


@pytest.fixture
def app(tmp_path: Path):
    cfg = load_settings(Path("config/settings.default.yaml"))
    engineer = RaceEngineerApp(
        cfg, config_path=tmp_path / "settings.yaml", mode="mock", dry_run_audio=True, enable_voice=False
    )
    yield engineer
    engineer.stop()


def _count_pauses(app: RaceEngineerApp, monkeypatch: pytest.MonkeyPatch) -> list[int]:
    calls: list[int] = []
    monkeypatch.setattr(app.auto_fuel, "notify_manual_override", lambda: calls.append(1))
    app._latest_state = app.telemetry.read_state()
    return calls


@pytest.mark.parametrize("style", STYLES)
def test_pause_survives_any_wording_of_the_confirmation(
    app: RaceEngineerApp, monkeypatch: pytest.MonkeyPatch, style: str
) -> None:
    """box/pausa-do-auto-fuel-por-sinal: a pausa vale em todo estilo e ate com a frase trocada por outra."""
    monkeypatch.setattr(alerts_mod.PHRASE_BOOK, "style", style)
    calls = _count_pauses(app, monkeypatch)
    assert app.handle_command("coloca 40 litros") is True
    assert len(calls) == 1
    # frase nova, sem nenhuma das palavras que o app procurava antes
    monkeypatch.setattr(spoken, "qty", lambda *_a: "tanque no jeito")
    monkeypatch.setattr(router_mod, "_BOX_CLEARED_DESC", "tudo zerado")
    assert app.handle_command("coloca 35 litros") is True
    assert len(calls) == 2
    assert app.handle_command("limpa o box") is True
    assert len(calls) == 3
    assert "litro" not in " ".join(i.get("text", "") for i in app.get_recent_feed()[-2:]).lower()


def test_tires_only_command_does_not_pause(app: RaceEngineerApp, monkeypatch: pytest.MonkeyPatch) -> None:
    """box/pausa-do-auto-fuel-por-sinal e box/auto-fuel-cede-ao-piloto: so combustivel e limpeza calam o Auto-Fuel."""
    calls = _count_pauses(app, monkeypatch)
    assert app.handle_command("troca os quatro pneus") is True
    assert app.handle_command("mostra o radar") is True
    assert calls == []


class _Radio:
    """Estrategista com um provedor falso que sempre pede as acoes dadas."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, actions: list) -> None:
        monkeypatch.setattr(strategist_mod, "_has_gemini_sdk", lambda: True)
        self.pit = _pit()
        self.strat = RaceStrategist(
            provider_priority=["groq"],
            provider_keys={"groq": "gsk_FakeGroqKey1234567890abcdef"},
            pit_controller=self.pit,
        )
        reply = json.dumps({"reply": "Feito como você pediu.", "actions": actions})
        monkeypatch.setattr(self.strat._openai_client, "chat_completion", lambda **_k: reply)

    def ask(self):
        return self.strat.ask("vale a pena forcar agora?", _state(), speak=False)


def test_ai_actions_carry_the_pause_signal(monkeypatch: pytest.MonkeyPatch, book: PhraseBook) -> None:
    """box/pausa-do-auto-fuel-por-sinal: pela IA o sinal chega igual, com a fala dela ou com a factual."""
    asked = _Radio(monkeypatch, [{"name": "set_fuel", "params": {"liters": 40}}]).ask()
    assert (asked.text, asked.pauses_auto_fuel) == ("Feito como você pediu.", True)
    rounded = _Radio(monkeypatch, [{"name": "set_fuel", "params": {"liters": 40.5}}]).ask()
    assert rounded.pauses_auto_fuel is True and rounded.text != "Feito como você pediu."
    tires = _Radio(monkeypatch, [{"name": "change_tires", "params": {"lf": True, "rf": True}}]).ask()
    assert tires.pauses_auto_fuel is False
    refused = _Radio(monkeypatch, [{"name": "set_fuel", "params": {"liters": 900}}]).ask()
    assert refused.pauses_auto_fuel is False and "litros" in refused.text


# --- box/confirmacao-curta -----------------------------------------------------------------------


@pytest.mark.parametrize("style", STYLES)
def test_confirmation_is_one_short_sentence_with_a_drawn_opener(book: PhraseBook, style: str) -> None:
    """box/confirmacao-curta: abertura do estilo, dois-pontos e os itens com "e"."""
    book.style = style
    heard = {_local("coloca 40 litros e troca os quatro pneus").reply for _ in range(40)}
    assert heard == {f"{opener}: 40 litros e quatro pneus." for opener in _openers(style)}


def test_openers_keep_the_approved_examples_and_serious_stays_sober(book: PhraseBook) -> None:
    """box/confirmacao-curta: "Fechado" e "Tá na mão" no parceiro; "Confirmado" no serio."""
    assert {"Fechado", "Tá na mão"} <= _openers("parceiro")
    assert _openers("serio") == {"Confirmado"}
    assert not _openers("resenha") & _openers("parceiro")
    book.style = "serio"
    assert _local("coloca 40 litros e troca os quatro pneus").reply == "Confirmado: 40 litros e quatro pneus."


def test_opener_never_repeats_twice_in_a_row(book: PhraseBook) -> None:
    """box/confirmacao-curta: o sorteio e o do PHRASE_BOOK, que nao repete a ultima abertura."""
    openers = [_local("coloca 40 litros").reply.split(":")[0] for _ in range(40)]
    assert all(a != b for a, b in zip(openers, openers[1:]))
    assert set(openers) == _openers("parceiro")


def test_three_items_and_cleared_rest(book: PhraseBook) -> None:
    """box/confirmacao-curta: tres itens com virgula e "e"; "apenas" diz o que ficou e que o resto saiu."""
    book.style = "serio"
    three = _local("coloca 40 litros, troca os quatro pneus e limpa o para-brisa").reply
    assert three == "Confirmado: 40 litros, quatro pneus e limpeza de para-brisa."
    only = _local("apenas 30 litros").reply
    assert only == "Confirmado: só 30 litros, o resto do box desmarcado."
    # item que ja tem virgula nao entra na lista com "e"
    capped = _local("coloca 500 litros e troca os quatro pneus").reply
    assert capped == "Confirmado: 100 litros, o máximo que cabe no tanque; quatro pneus."


def test_ai_factual_reply_uses_the_same_opener(monkeypatch: pytest.MonkeyPatch, book: PhraseBook) -> None:
    """box/confirmacao-curta e ia/fala-o-que-foi-feito: a fala factual da IA abre como a do roteador."""
    book.style = "serio"
    resp = _Radio(monkeypatch, [{"name": "set_fuel", "params": {"liters": 40.5}}]).ask()
    assert resp.text == "Confirmado: 41 litros."


# --- box/fala-de-piloto --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("action", "said"),
    [
        (CommandAction("change_tires", {"rf": True}), "pneu dianteiro direito"),
        (CommandAction("change_tires", {"lf": True, "rr": True}), "pneus dianteiro esquerdo e traseiro direito"),
        (
            CommandAction("change_tires", {"lf": True, "rf": True, "lr": True}),
            "pneus dianteiro esquerdo, dianteiro direito e traseiro esquerdo",
        ),
        (CommandAction("change_tires", {"lf": True, "rf": True}), "pneus dianteiros"),
        (CommandAction("change_tires", {"rf": True, "rr": True}), "pneus direitos"),
        (CommandAction("set_tire_compound", {"compound": "wet"}), "pneu de chuva"),
        (CommandAction("set_tire_compound", {"compound": "dry"}), "pneu de pista seca"),
        (CommandAction("set_fuel", {"liters": 1.0}), "1 litro"),
        (CommandAction("set_fuel", {"liters": 30.5}), "31 litros"),
        (CommandAction("set_fuel", {"liters": 900.0}), "100 litros, o máximo que cabe no tanque"),
        (CommandAction("fast_repair"), "reparo rápido"),
    ],
)
def test_box_items_are_spoken_in_full(action: CommandAction, said: str, book: PhraseBook) -> None:
    """box/fala-de-piloto e box/litros-falados: roda por extenso, composto sem sigla e litro no singular."""
    done, errors, _signals = _run([action])
    assert (done, errors) == ([said], [])
    assert not SYMBOLS.search(said)


@pytest.mark.parametrize(
    ("target", "enabled", "said"),
    [
        ("delta_bar", True, "barra de delta ativada"),
        ("delta_bar", False, "barra de delta ocultada"),
        ("track_map", False, "mapa da pista ocultado"),
        ("radar", True, "radar de proximidade ativado"),
        ("all", True, "todos os overlays ativados"),
        ("all", False, "todos os overlays ocultados"),
    ],
)
def test_overlay_confirmation_agrees_in_gender_and_number(target: str, enabled: bool, said: str, book: PhraseBook) -> None:
    """box/fala-de-piloto: "barra de delta ativada", "mapa da pista ocultado"."""
    done, _errors, _signals = _run(
        [CommandAction("set_overlay", {"target": target, "enabled": enabled})], overlay_handler=lambda _patch: None
    )
    assert done == [said]


def test_kept_wheels_volume_and_speech_rate_have_no_code(app: RaceEngineerApp, book: PhraseBook) -> None:
    """box/fala-de-piloto: troca mantida por extenso, volume e velocidade em por cento."""
    marked = _state(pit=PitState(pit_sv_flags=0x0F))
    one_axle, _e, _s = _run([CommandAction("clear_tires", {"only": ["lf", "rf"]})], marked)
    assert one_axle == ["troca mantida só nos pneus traseiros"]
    one_wheel, _e, _s = _run([CommandAction("clear_tires", {"only": ["lf", "rf", "lr"]})], marked)
    assert one_wheel == ["troca mantida só no pneu traseiro direito"]
    volume, _e, _s = _run([CommandAction("set_volume", {"percent": 80})], volume_handler=lambda _m, v: v)
    assert volume == ["volume em 80 por cento"]
    assert spoken.speech_rate(33) == "fala 33 por cento mais rápida"
    assert spoken.speech_rate(-15) == "fala 15 por cento mais lenta"
    assert spoken.speech_rate(0) == "fala na velocidade normal"
    # o normal e a velocidade de fabrica da voz (1.18), nao 1.00
    assert app._apply_speech_speed_action("set", 1.18) == "fala na velocidade normal"
    assert app._apply_speech_speed_action("set", 1.33) == "fala 13 por cento mais rápida"
    assert app._apply_speech_speed_action("set", 1.0) == "fala 15 por cento mais lenta"
    for said in (app._apply_speech_speed_action("set", 1.33), app._apply_speech_speed_action("adjust", -0.4)):
        assert said.startswith("fala ") and not SYMBOLS.search(said) and "." not in said


@pytest.mark.parametrize(
    ("value", "said"),
    [(0.0, "0"), (1.0, "1"), (2.5, "2,5"), (9.96, "10"), (10.0, "10"), (10.4, "10"), (10.5, "11"), (42.37, "42")],
)
def test_amount_has_no_decimal_above_ten(value: float, said: str) -> None:
    """box/fala-de-piloto: sem casa decimal acima de 10, com virgula ate 10."""
    assert spoken.amount(value) == said


def test_singular_in_the_factual_answers(book: PhraseBook) -> None:
    """box/fala-de-piloto: "1 incidente", "falta 1 volta", "resta 1 minuto", "1 volta neste stint"."""
    router = CommandRouter()
    one = _state(
        incidents=IncidentState(my_incident_count=1, incident_limit=17),
        session_laps_remain=1,
        player_position=5,
        total_cars=20,
        pit=PitState(stint_laps=1, fast_repairs_remaining=1),
    )
    assert router.try_handle_factual_query("quantos incidentes eu tenho", one).reply == (
        "Você está com 1 incidente de 17, sem reparos pendentes. Um reparo rápido disponível."
    )
    assert router.try_handle_factual_query("quantas voltas faltam", one).reply == "Você está em P5 de 20, falta 1 volta."
    assert "com 1 volta neste stint" in router.try_handle_factual_query("como estão os pneus", one).reply
    timed = _state(session_time_remain_sec=61.0)
    assert router.try_handle_factual_query("quanto tempo falta", timed).reply == "Restam 1 minuto e 1 segundo."
    assert router.try_handle_factual_query("quanto tempo falta", _state(session_time_remain_sec=60.0)).reply == "Resta 1 minuto."
    many = _state(incidents=IncidentState(my_incident_count=4), session_laps_remain=12)
    assert "4 incidentes, sem" in router.try_handle_factual_query("quantos incidentes eu tenho", many).reply
    assert router.try_handle_factual_query("quantas voltas faltam", many).reply == "Faltam 12 voltas."


def test_fuel_and_laps_are_rounded_in_the_answers(book: PhraseBook) -> None:
    """box/fala-de-piloto: combustivel e voltas sem decimal acima de 10 e com virgula ate 10."""
    router = CommandRouter()
    big = _state(fuel=FuelState(level_l=42.37, max_capacity_l=100.0, laps_remaining=12.6))
    assert router.try_handle_factual_query("quanto combustível eu tenho", big).reply == (
        "Você tem 42 litros no tanque, dá para 13 voltas."
    )
    small = _state(fuel=FuelState(level_l=8.24, max_capacity_l=100.0, laps_remaining=2.5))
    assert router.try_handle_factual_query("quanto combustível eu tenho", small).reply == (
        "Você tem 8,2 litros no tanque, dá para 2,5 voltas."
    )
    assert RaceStrategist._local_fallback("como está o combustível", big).startswith(
        "Você tem 42 litros no tanque, dá para 13 voltas."
    )


def test_car_condition_names_the_engine_alert_and_has_no_slash(book: PhraseBook) -> None:
    """box/fala-de-piloto: alerta de motor pelo nome e "4 incidentes de 17", sem codigo nem barra."""
    state = _state(
        incidents=IncidentState(my_incident_count=4, incident_limit=17),
        diagnostics=CarDiagnosticsState(
            water_temp_c=112.0, oil_temp_c=120.0, engine_warning_labels=["temp_agua_alta", "pressao_oleo"]
        ),
    )
    reply = CommandRouter().try_handle_factual_query("como está o carro", state).reply
    assert reply == (
        "Carro sem danos e sem reparos pendentes, com alerta de temperatura da água alta e pressão de óleo baixa. "
        "Água a 112 graus, óleo a 120 graus, 4 incidentes de 17 e 20 litros no tanque."
    )
    assert not SYMBOLS.search(reply)


def test_pressure_and_brake_answers_do_not_mention_the_sdk(book: PhraseBook) -> None:
    """box/fala-de-piloto: sem "SDK" e sem "composto seco"."""
    router = CommandRouter()
    assert router.try_handle_factual_query("qual a pressão dos pneus", _state()).reply == (
        "Você está com pneu de pista seca. Ainda não tenho a pressão fria."
    )
    assert router.try_handle_factual_query("qual o balanço de freio", _state()).reply == "Ainda não tenho o balanço de freio."


# --- box/resposta-em-duas-frases -----------------------------------------------------------------


def _voice_catalog() -> list[dict]:
    return [
        {"id": "faber", "label": "Faber (offline)", "voice": "faber", "provider": "piper", "gender": "M", "installed": True},
        {"id": "cadu", "label": "Cadu (offline)", "voice": "cadu", "provider": "piper", "gender": "M", "installed": False},
        {"id": "ana", "label": "Ana (online)", "voice": "ana", "provider": "edge", "gender": "F", "installed": False},
    ]


def _local_replies(app: RaceEngineerApp, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    monkeypatch.setattr(main_mod, "list_voice_catalog", _voice_catalog)
    router = CommandRouter()
    busy = _state(
        incidents=IncidentState(my_incident_count=4, incident_limit=17),
        diagnostics=CarDiagnosticsState(
            water_temp_c=112.0, oil_temp_c=120.0, pit_repair_left_sec=30.0, engine_warning_labels=["temp_agua_alta"]
        ),
        pit=PitState(pit_sv_flags=0x7F, pit_sv_fuel_l=40.0, pit_sv_tire_compound=1, fast_repairs_remaining=2),
        active_flags=["repair"],
        player_position=3,
    )
    replies = {
        "vozes": router.try_handle_factual_query("quais vozes você tem", busy).reply,
        "carro": router.try_handle_factual_query("como está o carro", busy).reply,
        "incidentes": router.try_handle_factual_query("quantos incidentes eu tenho", busy).reply,
        "plano": router.try_handle_factual_query("o que está marcado no box", busy).reply,
        "overlay": _local("mostra o overlay de banana").reply,
        "ruido": _local("...").reply,
        "box": _local("vou entrar no box", busy).reply,
        "voz desconhecida": app._apply_voice_switch_action("zulu")[1],
        "voz sem baixar": app._apply_voice_switch_action("cadu")[1],
        "voz fora do ar": app._apply_voice_switch_action("ana")[1],
        "feito e recusado": spoken.reply(["40 litros"], ["Um problema.", "Outro problema.", "Mais um."]),
        "sem media": _local("troca os quatro pneus e abastece até o fim").reply,
    }
    for question in ("situação do motor", "e os incidentes", "resumo da corrida", "como estão os pneus", "o que está programado"):
        replies[f"sem IA: {question}"] = RaceStrategist._local_fallback(question, busy)
    return replies


def test_local_answers_have_at_most_two_sentences(app: RaceEngineerApp, monkeypatch: pytest.MonkeyPatch, book: PhraseBook) -> None:
    """box/resposta-em-duas-frases: nenhuma resposta local passa de duas frases."""
    replies = _local_replies(app, monkeypatch)
    assert {name: text for name, text in replies.items() if not text.strip()} == {}
    assert {name: text for name, text in replies.items() if _sentences(text) > 2} == {}
    assert _sentences("Uma. Duas! Três?") == 3


def test_problems_share_one_sentence_after_the_confirmation(book: PhraseBook) -> None:
    """box/resposta-em-duas-frases: a confirmacao e uma frase; os problemas cabem juntos na outra."""
    book.style = "serio"
    assert spoken.reply(["40 litros"], ["Não marquei os pneus: diga quais.", "Não enviei o chat."]) == (
        "Confirmado: 40 litros. Não marquei os pneus: diga quais; não enviei o chat."
    )
    assert spoken.reply([], ["Um problema"]) == "Um problema."
    mixed = _local("troca os quatro pneus e abastece até o fim").reply
    assert mixed == f"Confirmado: quatro pneus. {spoken.NO_FUEL_AVERAGE}"


def test_voice_and_overlay_lists_are_not_read_in_full(book: PhraseBook) -> None:
    """box/resposta-em-duas-frases: conta as vozes e da um exemplo, em vez de ler as oito."""
    from src.audio.tts_client import VOICE_CATALOG

    names = [str(v["label"]).split("(")[0].strip() for v in VOICE_CATALOG]
    voices = CommandRouter().try_handle_factual_query("quais vozes você tem", _state()).reply
    assert voices.startswith(f"Temos {len(names)} vozes: ")
    assert sum(name in voices for name in names) == 1
    overlay = _local("mostra o overlay de banana").reply
    assert overlay == "Não achei esse overlay. Peça pelo nome, como 'mostra o radar' ou 'esconde o mapa'."


# --- box/erro-diz-o-que-fazer --------------------------------------------------------------------


def test_every_refusal_says_what_to_do_with_an_example(app: RaceEngineerApp, monkeypatch: pytest.MonkeyPatch) -> None:
    """box/erro-diz-o-que-fazer: toda recusa traz um exemplo do pedido certo entre aspas."""
    monkeypatch.setattr(main_mod, "list_voice_catalog", _voice_catalog)
    with_example = [
        spoken.NO_FUEL_AVERAGE,
        spoken.NOTHING_TO_UNDO,
        router_mod._BAD_FUEL_REPLY,
        router_mod._UNKNOWN_OVERLAY_REPLY,
        router_mod._NOISE_REPLY,
        router_mod._REFUSED_ACTION_DEFAULT,
        *router_mod._REFUSED_ACTION_REPLIES.values(),
        app._apply_voice_switch_action("zulu")[1],
        app._apply_voice_switch_action("cadu")[1],
        app._apply_voice_switch_action("ana")[1],
    ]
    assert len(with_example) == 15
    assert [m for m in with_example if not re.search(r"'[^']{4,}'", m)] == []
    assert app._apply_voice_switch_action("cadu") == (
        False,
        "A voz Cadu ainda não foi baixada, e na pista eu não baixo: baixe em Configurações ou peça outra, "
        "como 'troca a voz para Faber'.",
    )
    assert "de novo" in router_mod._NO_HANDLER_REPLY and not SYMBOLS.search(router_mod._NO_HANDLER_REPLY)
    assert router_mod._CHAT_COOLDOWN_REPLY.endswith("peça de novo, como 'manda a macro 3'")


class _NoFocusPit:
    """Chat livre com o jogo aberto e sem foco: o texto nao chega ao simulador."""

    _announce_confirmations = False

    def _get_live_sdk(self) -> object:
        return object()

    def refusal(self, *, chat: bool = False) -> None:
        return None

    def send_chat_text(self, text: str):
        from types import SimpleNamespace

        return SimpleNamespace(action=text, sent_to_sim=False)


def test_chat_refusals_bring_an_example() -> None:
    """box/erro-diz-o-que-fazer: chat sem foco e chat em intervalo dizem o que fazer, com exemplo."""
    errors: list[str] = []
    action = [CommandAction("send_chat_text", {"text": "oi"})]
    CommandRouter.execute_actions(action, _state(), _NoFocusPit(), out_errors=errors)
    assert errors == ['Não enviei "oi" no chat: clique na janela do iRacing e peça de novo, como "escreve no chat boa corrida"']
    pit = _pit()
    busy: list[str] = []
    twice = [CommandAction("send_chat_macro", {"macro_index": 3})] * 2
    CommandRouter.execute_actions(twice, _state(), pit, out_errors=busy)
    assert busy == [router_mod._CHAT_COOLDOWN_REPLY]
    assert len(pit.history) == 1


def test_voice_switch_refusal_keeps_the_voice_and_downloads_nothing(app: RaceEngineerApp, monkeypatch: pytest.MonkeyPatch) -> None:
    """box/erro-diz-o-que-fazer e voz/troca-de-voz-na-pista: voz nao baixada e recusada sem baixar nem trocar."""
    monkeypatch.setattr(main_mod, "list_voice_catalog", _voice_catalog)
    selected: list[str] = []
    monkeypatch.setattr(app, "select_voice", lambda voice_id, **_k: selected.append(voice_id))
    assert app._apply_voice_switch_action("cadu")[0] is False
    assert app._apply_voice_switch_action("zulu") == (False, "Não achei essa voz: peça outra, como 'troca a voz para Faber'.")
    assert selected == []
    assert app._apply_voice_switch_action("faber") == (True, "voz alterada para Faber")
    assert selected == ["faber"]


def test_refusals_leave_the_box_as_it_was(book: PhraseBook) -> None:
    """box/erro-diz-o-que-fazer: valor invalido e chat sem intervalo nao marcam nada."""
    pit = _pit()
    errors: list[str] = []
    bad = [CommandAction("set_fuel", {"liters": -1.0}), CommandAction("set_fuel", {"liters": float("inf")})]
    CommandRouter.execute_actions(bad, _state(), pit, out_errors=errors)
    assert errors == [router_mod._BAD_FUEL_REPLY] * 2
    assert pit.history == []
    assert _local("desfaz").reply == spoken.NOTHING_TO_UNDO
    assert _local("...").reply == "Não entendi pelo rádio. Repete o pedido, como 'coloca 30 litros'."


# --- box/mesma-situacao-mesmo-texto --------------------------------------------------------------


def test_no_average_has_one_text_in_both_fuel_requests(book: PhraseBook) -> None:
    """box/mesma-situacao-mesmo-texto: "ate o fim" e "so abastece" recusam com a mesma frase."""
    full = _state(fuel=FuelState(level_l=100.0, max_capacity_l=100.0))
    to_finish = _run([CommandAction("set_fuel_auto")], full)
    fuel_only = _run([CommandAction("set_fuel_only")], full)
    assert to_finish[1] == fuel_only[1] == [spoken.NO_FUEL_AVERAGE]
    assert spoken.NO_FUEL_AVERAGE == "Ainda não tenho média de consumo: diga a quantidade, como 'coloca 30 litros'."


def _race() -> RaceState:
    return _state(
        incidents=IncidentState(my_incident_count=2, incident_limit=17),
        pit=PitState(pit_sv_flags=0x1B, pit_sv_fuel_l=40.0, pit_sv_tire_compound=1),
        player_position=4,
        rival_ahead=RivalInfo(1, "A", "1", 3, 0.5, False, gap_to_player_sec=-1.0),
        rival_behind=RivalInfo(2, "B", "2", 5, 0.4, True, gap_to_player_sec=12.34),
    )


def test_router_and_no_ai_mode_say_the_same(book: PhraseBook) -> None:
    """box/mesma-situacao-mesmo-texto: plano do box, incidentes e gap com um texto so nos dois caminhos."""
    router, state = CommandRouter(), _race()
    plan = router.try_handle_factual_query("o que está marcado no box", state).reply
    assert plan == "Marcado no box: 40 litros; pneus dianteiro esquerdo, dianteiro direito e traseiro direito de chuva."
    assert RaceStrategist._local_fallback("o que está programado", state) == plan
    assert _local("vou entrar no box", state).reply == f"Entendido, box nesta volta. {plan}"
    incidents = router.try_handle_factual_query("quantos incidentes eu tenho", state).reply
    assert RaceStrategist._local_fallback("e os incidentes", state) == incidents
    pressure = router.try_handle_factual_query("qual a pressão dos pneus", state).reply
    assert RaceStrategist._local_fallback("qual a pressão", state) == pressure
    gap = router.try_handle_factual_query("qual o gap", state).reply
    assert gap == "Carro da frente em P3 está a 1 segundo. Carro de trás em P5 a 12 segundos e entrou nos boxes."
    assert RaceStrategist._local_fallback("qual o gap", state) == gap
    empty = _state()
    assert router.try_handle_factual_query("o que está marcado no box", empty).reply == "Nada marcado no box agora."
    assert RaceStrategist._local_fallback("o que está programado", empty) == "Nada marcado no box agora."


# --- ia/sem-ia-fala-como-gente -------------------------------------------------------------------


def _no_ai(question: str, state: RaceState | None = None, **timing) -> str:
    state = state or _state()
    state.timing = TimingState(**timing)
    return RaceStrategist._local_fallback(question, state)


def test_lap_time_is_spoken_in_full_without_ai() -> None:
    """ia/sem-ia-fala-como-gente e ia/local-por-palavra-inteira: tempo por extenso, sem "1:30.512"."""
    both = _no_ai("qual foi meu tempo de volta", last_lap_time_sec=90.512, best_lap_time_sec=59.94)
    assert both == "Última volta em 1 minuto e 30 ponto 5, melhor volta em 59 ponto 9 segundos."
    assert _no_ai("qual foi meu tempo de volta") == "Ainda não tenho volta registrada nesta sessão."


def test_wear_is_spoken_as_percent_and_missing_lap_has_no_dashes() -> None:
    """ia/sem-ia-fala-como-gente: "perto de N por cento" e "ainda não registrada" no lugar de "--:--.---"."""
    with_lap = _no_ai("como estão os pneus", best_lap_time_sec=90.512)
    assert re.search(r"desgaste estimado \w+, perto de \d+ por cento\. Melhor volta em 1 minuto e 30 ponto 5\.$", with_lap)
    assert _no_ai("como estão os pneus").endswith("Melhor volta ainda não registrada.")


@pytest.mark.parametrize(
    "question",
    [
        "o que está programado",
        "o que significa sof",
        "quanto irating eu ganho",
        "qual o gap",
        "como está o freio",
        "qual a estratégia",
        "qual a bandeira",
        "e os incidentes",
        "situação do motor",
        "como está o combustível",
        "qual foi meu tempo de volta",
        "vai chover",
        "qual a pressão",
        "como estão os pneus",
        "resumo da corrida",
    ],
)
def test_no_ai_answers_have_no_symbols(question: str) -> None:
    """ia/sem-ia-fala-como-gente: sem parentese, til, simbolo de por cento, "SDK" ou tempo cru."""
    state = _race()
    state.fuel = FuelState(level_l=42.37, max_capacity_l=100.0, laps_remaining=12.6)
    state.sof = 2100
    state.diagnostics = CarDiagnosticsState(water_temp_c=90.0, oil_temp_c=100.0, brake_bias_pct=54.5)
    reply = _no_ai(question, state, last_lap_time_sec=90.512, best_lap_time_sec=89.9)
    assert reply and not SYMBOLS.search(reply), reply
    assert not re.search(r"\d:\d\d|\d\.\d", reply), reply


# --- voz/simbolos-lidos-por-extenso --------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "spoken_text"),
    [
        ("Você está em P5 de 20", "Você está em pê 5 de 20"),
        ("Largou em P12.", "Largou em pê 12."),
        ("Incidentes: 4/17.", "Incidentes: 4 de 17."),
        ("desgaste médio (~65%)", "desgaste médio (cerca de 65 por cento)"),
        ("chuva em 30 %", "chuva em 30 por cento"),
        ("fala em 1.33x", "fala em 1,33 vezes"),
        ("troca de pneus LF, RF, LR, RR", "troca de pneus dianteiro esquerdo, dianteiro direito, traseiro esquerdo, traseiro direito"),
        ("só o RR.", "só o traseiro direito."),
    ],
)
def test_piper_text_has_symbols_spelled_out(text: str, spoken_text: str) -> None:
    """voz/simbolos-lidos-por-extenso: "P5", barra, til, por cento, "x" e sigla de roda por extenso."""
    assert normalize_ptbr_for_tts(text) == spoken_text


@pytest.mark.parametrize(
    "text",
    ["Box nesta volta", "P2P ativo", "ABS atuando", "Max passou", "2 x 3", "ele/ela", "texto", "divide 50/50", "equipe RR Racing"],
)
def test_piper_text_without_symbols_is_untouched(text: str) -> None:
    """voz/simbolos-lidos-por-extenso: so troca simbolo colado em numero e sigla de roda inteira."""
    assert normalize_ptbr_for_tts(text) == text
