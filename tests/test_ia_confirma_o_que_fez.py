"""O que o piloto ouve quando a IA pede uma ação: só o que foi feito de verdade."""

from __future__ import annotations

import json
import re
from types import SimpleNamespace

import pytest

from src.actions.command_router import CommandRouter
from src.actions.pit_controller import PitController
from src.ai import strategist as strategist_mod
from src.ai.providers import CUT_REPLY_NOTICE, LOST_ACTION_REPLY, parse_structured_engineer_response
from src.ai.strategist import RaceStrategist
from src.telemetry.mock_client import MockTelemetryClient
from src.telemetry.state import FuelState, RaceState, TimingState

@pytest.fixture(autouse=True)
def _serious_openers(monkeypatch: pytest.MonkeyPatch) -> None:
    """Abertura fixa ("Confirmado"): estes testes conferem o que foi feito, nao o sorteio do estilo."""
    from src.audio import alerts as alerts_mod

    monkeypatch.setattr(alerts_mod, "PHRASE_BOOK", alerts_mod.PhraseBook(style="serio"))


from src.actions.command_router import _REFUSED_ACTION_DEFAULT as REFUSED_DEFAULT, _REFUSED_ACTION_REPLIES as REFUSED

QUESTION = "vale a pena forcar agora?"
AI_TEXT = "Pronto, marquei tudo como você pediu."
GROQ = "gsk_FakeGroqKey1234567890abcdef"
GEMINI = "AIzaSyFakeGemKey1234567890"


class _Radio:
    """Estrategista com provedores falsos que sempre pedem as ações dadas; conta as chamadas à IA."""

    def __init__(self, monkeypatch, actions: list, **kwargs) -> None:
        monkeypatch.setattr(strategist_mod, "_has_gemini_sdk", lambda: True)
        self.pit = PitController(MockTelemetryClient(), announce_confirmations=False)
        self.calls = 0
        self.actions = actions
        self.strat = RaceStrategist(
            provider_priority=["groq", "gemini"],
            provider_keys={"groq": GROQ, "gemini": GEMINI},
            pit_controller=self.pit,
            **kwargs,
        )
        monkeypatch.setattr(self.strat._openai_client, "chat_completion", self._answer)
        monkeypatch.setattr(self.strat, "_call_gemini_structured", lambda *_a: (self._count(), self.actions))

    def _count(self) -> str:
        self.calls += 1
        return AI_TEXT

    def _answer(self, **_kwargs) -> str:

        return json.dumps({"reply": self._count(), "actions": self.actions})

    def ask(self, state: RaceState | None = None):
        return self.strat.ask(QUESTION, state or _state(), speak=False)

    def sent(self) -> list[str]:
        return [h.action for h in self.pit.history]


def _state(**fuel) -> RaceState:
    return RaceState(connected=True, is_on_track=True, fuel=FuelState(**{"level_l": 20.0, "max_capacity_l": 100.0, **fuel}))


def _act(name: str, **params) -> dict:
    return {"name": name, "params": params}


# --- Ação recusada -----------------------------------------------------------------------------


def test_tudo_feito_mantem_o_texto_da_ia(monkeypatch) -> None:
    """ia/fala-o-que-foi-feito"""
    radio = _Radio(monkeypatch, [_act("set_fuel", liters=40)])
    resp = radio.ask()
    assert resp.text == AI_TEXT
    assert resp.executed_actions == ["40 litros"]


@pytest.mark.parametrize(
    ("action", "said"),
    [
        (_act("set_fuel", liters=200), REFUSED["set_fuel"]),
        (_act("set_fuel", litros=40), REFUSED["set_fuel"]),
        (_act("set_volume", percent=140), REFUSED["set_volume"]),
        (_act("set_volume"), REFUSED["set_volume"]),
        (_act("set_volume", percent=float("inf")), REFUSED["set_volume"]),
        (_act("send_chat_macro", macro_index=16), REFUSED["send_chat_macro"]),
        (_act("send_chat_text", text=" "), REFUSED["send_chat_text"]),
        (_act("change_tires"), REFUSED["change_tires"]),
        (_act("set_tire_compound", compound="roxo"), REFUSED["set_tire_compound"]),
        (_act("set_speech_speed"), REFUSED_DEFAULT),
        (_act("set_speech_speed", speed=float("nan")), REFUSED_DEFAULT),
        (_act("set_volume", percent=-1), REFUSED["set_volume"]),
        (_act("liga_o_drs"), REFUSED_DEFAULT),
        # pedido sem nome continua sendo pedido
        ({"type": "set_fuel", "liters": 40}, REFUSED_DEFAULT),
        ({"set_fuel": {"liters": 40}}, REFUSED_DEFAULT),
        ({"params": {"liters": 40}}, REFUSED_DEFAULT),
    ],
)
def test_acao_recusada_nao_e_confirmada(monkeypatch, action: dict, said: str) -> None:
    """ia/fala-o-que-foi-feito, ia/acoes-da-lista-permitida, box/ia-lista-fechada"""
    radio = _Radio(monkeypatch, [action])
    resp = radio.ask()
    assert resp.text == said
    assert resp.executed_actions == []
    assert radio.sent() == []
    assert radio.strat.get_recent_history()[-1]["engineer"] == said


def test_recusada_nao_derruba_as_outras_e_a_fala_separa(monkeypatch) -> None:
    """box/ia-lista-fechada, ia/fala-o-que-foi-feito"""
    radio = _Radio(monkeypatch, [_act("set_fuel", liters=200), _act("fast_repair"), _act("x"), _act("y")])
    resp = radio.ask()
    assert resp.text == (
        "Confirmado: reparo rápido. Não marquei o combustível: só aceito de 0 a 150 litros, como 'coloca 30 litros'; "
        "esse pedido eu não consigo executar daqui: peça de outro jeito, como 'coloca 30 litros'."
    )
    assert resp.executed_actions == ["reparo rápido"]


@pytest.mark.parametrize("name", ["", "none", "None", "no_action"])
def test_nenhuma_acao_nao_e_recusa(monkeypatch, name: str) -> None:
    """ia/acoes-da-lista-permitida"""
    assert _Radio(monkeypatch, [_act(name)]).ask().text == AI_TEXT


def test_validacao_recusa_item_que_nao_e_objeto() -> None:
    """ia/acoes-da-lista-permitida"""
    refused: list[str] = []
    assert CommandRouter.validate_raw_actions(["clear_all", _act("clear_all")], out_refused=refused)[0].name == "clear_all"
    assert refused == [REFUSED_DEFAULT]
    assert CommandRouter.validate_raw_actions("clear_all", out_refused=refused) == []


# --- Ação que sai diferente do pedido ------------------------------------------------------------


def test_acima_do_tanque_fala_o_valor_enviado(monkeypatch) -> None:
    """box/limite-de-litros, ia/fala-o-que-foi-feito"""
    resp = _Radio(monkeypatch, [_act("set_fuel", liters=140)]).ask()
    assert resp.text == "Confirmado: 100 litros, o máximo que cabe no tanque."


@pytest.mark.parametrize("name", ["set_fuel_auto", "set_fuel_only"])
def test_tanque_ja_suficiente_nao_vira_abasteci(monkeypatch, name: str) -> None:
    """ia/fala-o-que-foi-feito"""
    radio = _Radio(monkeypatch, [_act(name)])
    monkeypatch.setattr(radio.pit, "set_fuel_to_finish", lambda _s: 0.0)
    monkeypatch.setattr(radio.pit, "calculate_fuel_to_finish", lambda _s: 0.0)
    assert radio.ask().text == "Confirmado: tanque já suficiente até o fim — abastecimento desmarcado."


def test_sem_media_fala_que_completou_ou_manteve(monkeypatch) -> None:
    """ia/fala-o-que-foi-feito"""
    radio = _Radio(monkeypatch, [_act("set_fuel_only")])
    assert radio.ask().text == "Confirmado: 80 litros para completar o tanque."

    kept = _state()
    kept.pit.pit_sv_flags, kept.pit.pit_sv_fuel_l = 0x10, 35.0
    assert radio.ask(kept).text == "Confirmado: 35 litros mantidos."


def test_sem_media_no_automatico_diz_o_que_falta(monkeypatch) -> None:
    """ia/fala-o-que-foi-feito"""
    resp = _Radio(monkeypatch, [_act("set_fuel_auto"), _act("fast_repair")]).ask()
    assert resp.text == (
        "Confirmado: reparo rápido. Ainda não tenho média de consumo: diga a quantidade, como 'coloca 30 litros'."
    )


def test_troca_sem_nenhuma_roda_fala_que_desmarcou(monkeypatch) -> None:
    """ia/fala-o-que-foi-feito"""
    resp = _Radio(monkeypatch, [_act("change_tires", lf=False, rf=False, lr=False, rr=False)]).ask()
    assert resp.text == "Confirmado: pneus desmarcados."


def test_chat_no_intervalo_nao_e_confirmado(monkeypatch) -> None:
    """box/chat-intervalo, ia/fala-o-que-foi-feito"""
    radio = _Radio(monkeypatch, [_act("send_chat_macro", macro_index=2)])
    assert radio.ask().text == AI_TEXT
    assert radio.ask().text == "Acabei de mandar uma mensagem no chat: espere uns segundos e peça de novo, como 'manda a macro 3'."
    radio.actions = [_act("send_chat_text", text="oi")]
    assert radio.ask().text == "Acabei de mandar uma mensagem no chat: espere uns segundos e peça de novo, como 'manda a macro 3'."


def test_chat_sem_foco_nao_e_confirmado(monkeypatch) -> None:
    """box/chat-livre-exige-foco, ia/fala-o-que-foi-feito"""
    radio = _Radio(monkeypatch, [_act("send_chat_text", text="oi")])
    monkeypatch.setattr(radio.pit, "_get_live_sdk", lambda: object())
    monkeypatch.setattr("src.actions.pit_controller._is_iracing_foreground", lambda: False)
    monkeypatch.setattr("src.actions.pit_controller.irsdk", SimpleNamespace())
    assert radio.ask().text == 'Não enviei "oi" no chat: clique na janela do iRacing e peça de novo, como "escreve no chat boa corrida".'


@pytest.mark.parametrize(
    "action",
    [
        _act("navigate_ui", tab="settings"),
        _act("set_volume", percent=50),
        _act("adjust_volume", delta=10),
        _act("set_speech_speed", speed=1.2),
        _act("adjust_speech_speed", delta=0.1),
        _act("set_voice", voice="ana"),
        _act("set_overlay", target="all"),
        _act("set_overlays_locked", locked=True),
    ],
)
def test_ajuste_sem_quem_execute_nao_e_confirmado(monkeypatch, action: dict) -> None:
    """ia/fala-o-que-foi-feito"""
    assert CommandRouter.validate_raw_actions([action]), action
    assert _Radio(monkeypatch, [action]).ask().text == "Não consegui fazer um dos ajustes agora: tente de novo ou ajuste pela tela."


def test_box_sem_controlador_nao_e_confirmado(monkeypatch) -> None:
    """ia/fala-o-que-foi-feito"""
    radio = _Radio(monkeypatch, [_act("clear_all")])
    radio.strat._pit = None
    assert radio.ask().text == "Não consegui fazer um dos ajustes agora: tente de novo ou ajuste pela tela."


def _race(laps: int, level: float) -> RaceState:
    state = _state(level_l=level, avg_per_lap_l=2.0)
    state.session_laps_remain = laps
    return state


@pytest.mark.parametrize("name", ["set_fuel_auto", "set_fuel_only"])
@pytest.mark.parametrize(
    ("laps", "level", "said"),
    [
        (30, 20.0, AI_TEXT),
        (90, 20.0, "Confirmado: 80 litros, o que cabe no tanque, mas não chega até o fim."),
        (90, 100.0, "Confirmado: tanque já cheio, mas não chega até o fim — abastecimento desmarcado."),
        (5, 100.0, "Confirmado: tanque já suficiente até o fim — abastecimento desmarcado."),
    ],
)
def test_ate_o_fim_que_nao_cabe_no_tanque_e_dito(monkeypatch, name: str, laps: int, level: float, said: str) -> None:
    """box/ate-o-fim-que-nao-cabe, ia/fala-o-que-foi-feito"""
    assert _Radio(monkeypatch, [_act(name)]).ask(_race(laps, level)).text == said


def test_ate_o_fim_que_nao_cabe_vale_no_comando_local() -> None:
    """box/ate-o-fim-que-nao-cabe"""
    pit = PitController(MockTelemetryClient(), announce_confirmations=False)
    reply = CommandRouter().try_handle_local("abastece até o fim", _race(90, 20.0), pit).reply
    assert "80 litros, o que cabe no tanque, mas não chega até o fim" in reply


def test_litros_quebrados_falam_o_valor_enviado(monkeypatch) -> None:
    """box/litros-falados, ia/fala-o-que-foi-feito"""
    assert _Radio(monkeypatch, [_act("set_fuel", liters=37.4)]).ask().text == "Confirmado: 38 litros."


def test_valor_levado_ao_limite_e_ajuste_relativo_falam_o_aplicado(monkeypatch) -> None:
    """ia/fala-o-que-foi-feito"""
    radio = _Radio(
        monkeypatch,
        [_act("set_speech_speed", speed=3)],
        speech_speed_handler=lambda _mode, value: f"velocidade em {value:.2f}x",
        volume_handler=lambda mode, value: 100 if mode == "adjust" else value,
    )
    assert radio.ask().text == "Confirmado: velocidade em 1.65x."
    radio.actions = [_act("set_speech_speed", speed=1.2), _act("set_volume", percent=50)]
    assert radio.ask().text == AI_TEXT
    radio.actions = [_act("adjust_speech_speed", delta=0.1), _act("adjust_volume", delta=20)]
    assert radio.ask().text == "Confirmado: velocidade em 0.10x e volume em 100 por cento."


def test_chat_cortado_em_80_fala_o_que_foi_enviado(monkeypatch) -> None:
    """ia/fala-o-que-foi-feito"""
    radio = _Radio(monkeypatch, [_act("send_chat_text", text="a" * 90)])
    assert radio.ask().text == f'Confirmado: mensagem "{"a" * 80}" enviada no chat.'


# --- Erro no meio da execução ---------------------------------------------------------------------


def test_erro_na_acao_nao_repete_nem_culpa_o_provedor(monkeypatch) -> None:
    """ia/erro-na-acao-nao-troca-provedor"""
    saved: list[list[str]] = []
    radio = _Radio(
        monkeypatch,
        [_act("fast_repair"), _act("set_fuel", liters=40), _act("tearoff_windshield")],
        action_batch_recorder=lambda _actions, _state: saved.append,
    )
    tries: list[float] = []

    def _boom(liters: float) -> None:
        tries.append(liters)
        raise RuntimeError("503 unavailable")

    monkeypatch.setattr(radio.pit, "set_fuel", _boom)
    resp = radio.ask()

    assert radio.calls == 1 and tries == [40.0]
    assert resp.source == "groq"
    # ia/erro-no-pedido-diz-o-que-ficou: o que ficou feito vai na propria frase do erro
    assert resp.text == "Deu erro no meio do pedido e parei: ficou só reparo rápido."
    assert resp.executed_actions == ["reparo rápido"]
    assert saved == [["reparo rápido"]]


def _sentences(text: str) -> int:
    return len([part for part in re.split(r"(?<=[.!?])\s+", text.strip()) if part])


def test_erro_no_meio_diz_tudo_o_que_ficou_feito_em_ate_duas_frases(monkeypatch) -> None:
    """ia/erro-no-pedido-diz-o-que-ficou e box/resposta-em-duas-frases: dois feitos, uma recusa e o erro."""
    radio = _Radio(
        monkeypatch,
        [_act("fast_repair"), _act("set_fuel", liters=40), _act("set_fuel", liters=999), _act("tearoff_windshield")],
    )
    monkeypatch.setattr(radio.pit, "tearoff_windshield", lambda: (_ for _ in ()).throw(RuntimeError("falhou")))
    resp = radio.ask()

    assert resp.text.startswith("Deu erro no meio do pedido e parei: ficou só reparo rápido e 40 litros")
    assert "Confira o que ficou marcado" not in resp.text
    assert _sentences(resp.text) <= 2, resp.text
    assert resp.executed_actions == ["reparo rápido", "40 litros"]
    assert resp.pauses_auto_fuel is True  # o sinal da pausa nao depende do texto


def test_erro_na_primeira_acao_diz_que_nada_foi_feito(monkeypatch) -> None:
    """ia/erro-no-pedido-diz-o-que-ficou: sem nada feito antes do erro, a fala diz isso."""
    radio = _Radio(monkeypatch, [_act("fast_repair"), _act("set_fuel", liters=40)])
    monkeypatch.setattr(radio.pit, "fast_repair", lambda: (_ for _ in ()).throw(RuntimeError("falhou")))
    resp = radio.ask()

    assert resp.text == "Deu erro no pedido e não fiz nada dele."
    assert resp.executed_actions == [] and radio.sent() == []
    assert resp.pauses_auto_fuel is False
    groq = next(p for p in radio.strat.get_providers_public_state()["providers"] if p["id"] == "groq")
    assert groq["status"] not in ("cooldown", "error") and groq["error"] is None


# --- Resposta cortada -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "said"),
    [
        # cortada no meio da fala: so as frases completas
        ('{"reply":"Segure o ritmo. O carro de trás está a 1.', f"Segure o ritmo. {CUT_REPLY_NOTICE}"),
        ('{"reply":"Segure o ritmo. O carro de trás está a 1.2 e vem', f"Segure o ritmo. {CUT_REPLY_NOTICE}"),
        ('{"reply":"Segure o ritmo.', f"Segure o ritmo. {CUT_REPLY_NOTICE}"),
        ('{"reply":"Segure o rit', CUT_REPLY_NOTICE),
        ('```json\n{"reply":"Boa! Segure o', f"Boa! {CUT_REPLY_NOTICE}"),
        ('Claro: {"reply":"Boa! Segure o', f"Boa! {CUT_REPLY_NOTICE}"),
        ("{'reply': 'Segure o ritmo.'}", CUT_REPLY_NOTICE),
        ('[{"rep', CUT_REPLY_NOTICE),
        ('Claro: {"actions":[{"name":"clear_all"', LOST_ACTION_REPLY),
        ('Ok\n```json\n{"actions":[{"na', LOST_ACTION_REPLY),
        ("Claro: {", CUT_REPLY_NOTICE),
        ("<think>o piloto quer", CUT_REPLY_NOTICE),
        # fala inteira, sem saber se vinha uma acao
        ('{"reply":"Segure o ritmo","act', f"Segure o ritmo. {CUT_REPLY_NOTICE}"),
        ('{"reply":"Segure o ritmo."', f"Segure o ritmo. {CUT_REPLY_NOTICE}"),
        # nada se perdeu
        ('{"reply":"Segure o ritmo.","actions":[ ]', "Segure o ritmo."),
        # a acao se perdeu: a confirmacao seria falsa
        ('{"reply":"Marquei 40 litros.","actions":[{"name":"set_fuel","par', LOST_ACTION_REPLY),
        ('{"actions":[{"name":"clear_all"}],"reply":"Limpei tu', LOST_ACTION_REPLY),
        ('{"actions":[],"reply":""', LOST_ACTION_REPLY),
        ('{"reply":"Marquei 40 litros.","actions":["set_fuel"]}', LOST_ACTION_REPLY),
        ('{"reply":"Marquei 40 litros.","actions":{"name":"set_fuel"}}', LOST_ACTION_REPLY),
        ('{"reply":"Segure o ritmo.","actions":null}', "Segure o ritmo."),
        ('{"reply":"Segure o ritmo.","actions":"none"}', "Segure o ritmo."),
        ('{"reply":"Segure o ritmo.","actions":[null]}', "Segure o ritmo."),
    ],
)
def test_json_cortado_nunca_e_lido_cru_nem_executa(raw: str, said: str) -> None:
    """ia/resposta-cortada, ia/texto-solto-nao-executa"""
    assert parse_structured_engineer_response(raw) == (said, [])


# --- Limite de tempo do Gemini --------------------------------------------------------------------


def _fake_gemini(monkeypatch) -> list[int | None]:
    timeouts: list[int | None] = []

    class _Client:
        def __init__(self, api_key: str, http_options=None) -> None:
            timeout = getattr(http_options, "timeout", None)

            def _generate(**_kwargs):
                timeouts.append(timeout)
                return SimpleNamespace(text='{"reply":"Na escuta.","actions":[]}')

            self.models = SimpleNamespace(generate_content=_generate)

    types = SimpleNamespace(HttpOptions=SimpleNamespace, GenerateContentConfig=SimpleNamespace)
    monkeypatch.setattr(strategist_mod, "_load_gemini_sdk", lambda: (SimpleNamespace(Client=_Client), types))
    monkeypatch.setattr(strategist_mod, "_has_gemini_sdk", lambda: True)
    return timeouts


def test_gemini_sozinho_tambem_tem_limite_de_tempo(monkeypatch) -> None:
    """ia/tempo-limite-gemini"""
    timeouts = _fake_gemini(monkeypatch)
    strat = RaceStrategist(provider_priority=["gemini"], provider_keys={"gemini": GEMINI})
    assert strat.ask(QUESTION, _state(), speak=False).source == "gemini"
    assert strat._allow_gemini_transient_retry is True  # era este o caso sem limite
    assert timeouts == [10500]

    strat.generate_post_race_debrief({})
    assert timeouts == [10500, 30000]

    assert strat.test_provider("gemini")["ok"] is True
    assert timeouts == [10500, 30000, 15000]


# --- Resposta sem IA ------------------------------------------------------------------------------


def _local(question: str, **timing) -> str:
    state = _state()
    state.timing = TimingState(**timing)
    state.sof = 2100
    return RaceStrategist._local_fallback(question, state)


@pytest.mark.parametrize(
    "question",
    [
        "qual foi meu tempo de volta",
        "qual meu melhor tempo?",
        "tempo da última volta",
        "que tempo eu fiz?",
        "como está meu tempo de volta?",
        "como tá meu tempo?",
        "como vai meu tempo de volta",
        "como está o tempo de volta?",
    ],
)
def test_tempo_de_volta_responde_a_volta(question: str) -> None:
    """ia/local-por-palavra-inteira"""
    both = _local(question, last_lap_time_sec=91.5, best_lap_time_sec=90.25)
    assert both == "Última volta em 1 minuto e 31 ponto 5, melhor volta em 1 minuto e 30 ponto 2."
    assert _local(question, best_lap_time_sec=90.25) == "Melhor volta em 1 minuto e 30 ponto 2."
    assert _local(question) == "Ainda não tenho volta registrada nesta sessão."


@pytest.mark.parametrize(
    "question",
    [
        "como está o tempo?",
        "o tempo vai virar?",
        "o tempo vira na próxima volta?",
        "o tempo vai mudar?",
        "o tempo vai melhorar?",
        "que tempo está fazendo?",
        "o tempo está nublado?",
        "o tempo está bom?",
        "previsão do tempo",
        "qual a temperatura?",
        "e a temp?",
        "vai ter chuva?",
    ],
)
def test_pergunta_de_clima_segue_respondendo_o_clima(question: str) -> None:
    """ia/local-por-palavra-inteira"""
    assert "por cento de chuva" in _local(question, last_lap_time_sec=91.5)


def test_sof_e_bar_so_como_palavra_inteira() -> None:
    """ia/local-por-palavra-inteira"""
    assert "SOF" in _local("qual o sof?")
    assert "desgaste" in _local("estou sofrendo com os pneus")
    assert "pressão fria" in _local("quantos bar tem?")
    assert "pressão fria" not in _local("que barulho é esse?")
    assert "chuva" not in _local("quanto tempo dura o pneu?")
    assert "chuva" not in _local("quanto tempo vai durar o pneu?")
