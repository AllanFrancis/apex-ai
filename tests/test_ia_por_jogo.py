"""IA, respostas sem IA, conselho de box e vocabulario por jogo: o iRacing fica como era, o LMU fala so do que tem.

Nenhum teste abre o jogo nem a rede: os estados saem do simulado, e a transcricao e so o texto do vocabulario.
"""

from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

import pytest

from src.actions import game_answers, spoken
from src.actions.command_router import ALLOWED_ACTIONS, CommandRouter, game_actions
from src.ai import strategist as strategist_mod
from src.ai.game_prompts import lines_for_lmu
from src.ai.strategist import ENGINEER_SYSTEM_PROMPT, RaceStrategist, engineer_system_prompt
from src.audio.alerts import PHRASE_BOOK, PHRASES
from src.audio.local_stt import RACING_STT_PROMPT, racing_stt_prompt
from src.audio.tts_client import normalize_ptbr_for_tts
from src.audio.voice_listener import WakeWordVoiceListener
from src.main import RaceEngineerApp
from src.telemetry.game import IRACING, LMU
from src.telemetry.lmu_mock import LMUMockClient
from src.telemetry.mock_client import MockTelemetryClient
from src.telemetry.monitor import load_settings
from src.telemetry.state import (
    DamageState,
    EnergyState,
    RaceState,
    TrackLimitsState,
    TrackWetness,
    without_missing_keys,
)

ONLY_IRACING_WORDS = re.compile(
    r"iracing|irating|safety rating|\bsof\b|\bsoft\b|chat|macro|reparo r[áa]pido|fast_repair|incident|tearoff|scheduled_pit_service|repair_",
    re.IGNORECASE,
)
ONLY_IRACING_KEYS = {
    "sof", "player_irating", "player_irating_delta_est", "player_license", "license", "irating", "irating_delta", "country",
    "official", "incidents", "fast_repairs", "scheduled_pit_service", "pit_speed_limit_kph", "cold_pressure_bar",
    "repair_mandatory_sec", "repair_optional_sec", "nota_sdk", "live_lap_delta_to_optimal_sec",
}


@pytest.fixture(autouse=True)
def _serious_voice() -> Any:
    style, name = PHRASE_BOOK.style, PHRASE_BOOK.driver_name
    PHRASE_BOOK.style, PHRASE_BOOK.driver_name = "serio", None
    yield
    PHRASE_BOOK.style, PHRASE_BOOK.driver_name = style, name


def _mock(game: str) -> RaceState:
    client = LMUMockClient() if game == LMU else MockTelemetryClient()
    client.connect()
    state = client.read_state()
    state.is_on_track = True
    return state


def _lmu(*, fuel: float = 20.0, energy: float | None = 30.0, laps: int = 10, cap: float | None = 100.0, **over: Any) -> RaceState:
    """10 voltas pela frente, 5 L e 8 pontos de energia por volta; pneus medios a 90%."""
    state = RaceState(connected=True, game=LMU, session_type="Race", session_laps_remain=laps)
    state.fuel.level_l, state.fuel.avg_per_lap_l, state.fuel.laps_remaining = fuel, 5.0, fuel / 5.0
    state.fuel.max_capacity_l = cap
    if energy is not None:
        state.energy = EnergyState(energy, 8.0, energy / 8.0)
    for corner in (state.tires.fl, state.tires.fr, state.tires.rl, state.tires.rr):
        corner.live_wear_pct, corner.compound = 90.0, "M"
    state.tires.compound_label = "M"
    state.track_limits, state.damage, state.player_at_wheel = TrackLimitsState(2.0, 5.0, 0), DamageState(dents=[0] * 8), True
    for name, value in over.items():
        setattr(state, name, value)
    return state


def _ask(text: str, state: RaceState) -> str | None:
    """O que o app responde antes de chamar a IA, ou None se a pergunta vai para ela."""
    router = CommandRouter()
    routed = router.try_handle_local(text, state, None)
    if not routed.handled:
        routed = router.try_handle_factual_query(text, state)
    return routed.reply if routed.handled else None


def _offline() -> RaceStrategist:
    return RaceStrategist(provider_priority=[], provider_keys={})


def _keys(value: Any) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {k for v in value.values() for k in _keys(v)}
    return {k for v in value for k in _keys(v)} if isinstance(value, list) else set()


# --- ia/prompt-por-jogo


def test_prompt_do_lmu_nao_cita_o_que_e_do_iracing() -> None:
    """ia/prompt-por-jogo; ia/personalidade-no-prompt"""
    prompt = engineer_system_prompt(game=LMU)
    assert ONLY_IRACING_WORDS.search(prompt) is None
    assert "Le Mans Ultimate" in prompt and '"box_advice"' in prompt and '"damage"' in prompt
    assert "quem marca no menu do box é o piloto" in prompt and "até 35 palavras" in prompt
    assert "PERSONALIDADE NO RÁDIO" in prompt and "EXEMPLOS" in prompt


def test_prompt_do_iracing_fica_igual() -> None:
    """ia/prompt-por-jogo: sem jogo, com o iRacing ou com jogo desconhecido, o texto e o de sempre."""
    prompt = engineer_system_prompt()
    assert prompt.startswith(ENGINEER_SYSTEM_PROMPT + strategist_mod._PERSONALITY_PROMPT)
    assert prompt == engineer_system_prompt(game=IRACING) == engineer_system_prompt(game="outro")


def test_lista_de_acoes_do_prompt_e_a_da_validacao() -> None:
    """ia/acoes-da-lista-permitida; ia/prompt-por-jogo"""
    for game in (IRACING, LMU):
        listed = set(re.findall(r'^  - \{"name": "(\w+)"', engineer_system_prompt(game=game), re.MULTILINE))
        assert listed == game_actions(game) - {"set_fuel_only"}  # esta so o comando local usa
    assert game_actions(IRACING) == ALLOWED_ACTIONS
    assert ALLOWED_ACTIONS - game_actions(LMU) == {
        "set_fuel", "set_fuel_auto", "set_fuel_only", "clear_fuel", "change_tires", "set_tire_compound", "clear_tires",
        "tearoff_windshield", "clear_windshield", "fast_repair", "clear_fast_repair", "clear_all", "send_chat_macro",
        "send_chat_text",
    }


def test_linha_da_base_que_muda_nao_some_em_silencio() -> None:
    """ia/prompt-por-jogo"""
    with pytest.raises(ValueError, match="Macros de chat"):
        lines_for_lmu(ENGINEER_SYSTEM_PROMPT.replace("- Macros de chat padrão", "- As macros de chat"))


@pytest.mark.parametrize("game", [IRACING, LMU])
def test_cada_provedor_recebe_o_prompt_do_jogo(game: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """ia/prompt-por-jogo: pelo caminho do Gemini e pelo dos outros provedores."""
    seen: list[str] = []
    state = _mock(game)
    strat = RaceStrategist(provider_priority=["groq"], provider_keys={"groq": "chave-de-teste-123"})

    def chat(**kwargs: Any) -> str:
        seen.append(kwargs["system_prompt"])
        return '{"reply": "Certo.", "actions": []}'

    monkeypatch.setattr(strat._openai_client, "chat_completion", chat)
    assert strat.ask("me conta uma curiosidade da cidade", state, speak=False).text == "Certo."
    gemini = RaceStrategist(provider_priority=["gemini"], provider_keys={"gemini": "chave-de-teste-123"})

    def structured(_question: str, _context: str) -> tuple[str, list[dict[str, Any]]]:
        seen.append(engineer_system_prompt(game=gemini._gemini_call.game))
        return "Certo.", []

    monkeypatch.setattr(gemini, "_call_gemini_structured", structured)
    gemini.ask("me conta uma curiosidade da cidade", state, speak=False)
    assert seen == [engineer_system_prompt(game=game)] * 2


# --- ia/contexto-por-jogo


def test_contexto_do_lmu_sem_chave_do_iracing() -> None:
    """ia/contexto-por-jogo; ia/contexto-sob-demanda"""
    context = _offline().build_context(_mock(LMU))
    assert not ONLY_IRACING_KEYS & _keys(context)
    assert context["game"] == "Le Mans Ultimate" and context["player_at_wheel"] is True
    assert context["full_course_yellow"] == "none" and set(context["tires"]["fl"]) == {"compound", "wear_left_pct", "temp_c"}
    assert set(context["virtual_energy"]) == {"level_pct", "avg_per_lap_pct", "laps_remaining"}
    assert context["track_limits"]["pending_penalties"] == 0 and context["damage"]["worst_dent"] == 0
    assert {"fuel_to_add_l", "energy_to_add_pct", "tires"} <= set(context["box_advice"])
    assert "fuel_to_add_l" not in context["fuel"] and "desgaste_medido_restante_pct" in context["tire_stint_estimate"]
    json.dumps(context)


def test_contexto_do_iracing_fica_igual() -> None:
    """ia/contexto-por-jogo: as mesmas chaves, inclusive as nulas, e nenhuma do LMU."""
    state = _mock(IRACING)
    state.energy, state.fcy, state.player_at_wheel = EnergyState(50.0), "active", False
    context = _offline().build_context(state)
    assert ONLY_IRACING_KEYS <= _keys(context)
    assert not {"game", "virtual_energy", "box_advice", "tires", "damage", "track_surface", "player_at_wheel"} & set(context)
    assert list(state.to_ai_snapshot())[:3] == ["session", "top3", "class_top3"]
    assert context["fuel"]["fuel_to_add_l"] is not None and "desgaste_estimado_restante_pct" in context["tire_stint_estimate"]
    career = {"pressure_comparison": {"incidents_delta_online_vs_offline": 1.0, "x": 1}, "pb_online_official_sec": 90.0}
    assert without_missing_keys(career, IRACING) is career
    assert without_missing_keys(career, LMU) == {"pressure_comparison": {"x": 1}}


def test_sem_leitura_propria_o_contexto_nao_envia_nulo() -> None:
    """ia/contexto-por-jogo: carro sem energia e estado ainda sem os dados do LMU."""
    context = _offline().build_context(RaceState(connected=True, game=LMU))
    assert not {"virtual_energy", "track_limits", "damage", "player_at_wheel", "full_course_yellow", "box_advice"} & set(context)


# --- ia/acoes-da-lista-permitida e box/ia-lista-fechada


def test_acao_de_box_e_de_chat_da_ia_e_recusada_no_lmu() -> None:
    """ia/acoes-da-lista-permitida; box/ia-lista-fechada; ia/fala-o-que-foi-feito: o resto do pedido segue."""
    raw = [{"name": "set_fuel", "params": {"liters": 30}}, {"name": "send_chat_macro", "params": {"macro_index": 3}},
           {"name": "set_volume", "params": {"percent": 50}}, {"name": "voar"}]
    refused: list[str] = []
    assert [a.name for a in CommandRouter.validate_raw_actions(raw, refused, LMU)] == ["set_volume"]
    assert refused[:2] == [spoken.LMU_NO_BOX, spoken.LMU_NO_CHAT] and "'mostra o radar'" in refused[2]
    refused = []
    assert [a.name for a in CommandRouter.validate_raw_actions(raw, refused)] == ["set_fuel", "send_chat_macro", "set_volume"]
    assert len(refused) == 1 and "'coloca 30 litros'" in refused[0]


def test_resposta_da_ia_que_diz_ter_marcado_o_box_nao_e_falada(monkeypatch: pytest.MonkeyPatch) -> None:
    """ia/fala-o-que-foi-feito; box/ia-lista-fechada: no LMU o piloto ouve a recusa, e nao "marquei"."""
    strat = RaceStrategist(provider_priority=["gemini"], provider_keys={"gemini": "chave-de-teste-123"})
    reply = ("Marquei 30 litros.", [{"name": "set_fuel", "params": {"liters": 30}}])
    monkeypatch.setattr(strat, "_call_gemini_structured", lambda *_a: reply)
    answer = strat.ask("me conta uma curiosidade da cidade", _mock(LMU), speak=False)
    assert answer.text == spoken.LMU_NO_BOX and not answer.pauses_auto_fuel


# --- box/conselho-de-box-no-lmu


def test_conselho_conta_a_margem_de_oito_decimos() -> None:
    """box/conselho-de-box-no-lmu; box/combustivel-ate-o-fim: 10,8 voltas de cada recurso, menos o que ja tem."""
    advice = game_answers.box_advice(_lmu())
    assert advice is not None and (advice["fuel_to_add_l"], advice["energy_to_add_pct"]) == (34.0, 56.4)
    assert advice["reaches_finish_after_stop"] is True and advice["can_finish_without_pit"] is False
    assert _ask("quanto coloco para o fim", _lmu()) == (
        "Marque você no menu do box 34 litros e 57 por cento de energia virtual, sem trocar os pneus: chega ao fim."
    )
    assert _ask("quanto de combustível eu preciso", _lmu(energy=None)) == (
        "Marque você no menu do box 34 litros, sem trocar os pneus: chega ao fim."
    )


def test_conselho_espera_o_consumo_da_energia() -> None:
    """box/conselho-de-box-no-lmu: energia lida e sem media, com a do combustivel ja vinda do historico."""
    state = _lmu(fuel=60.0, energy=40.0)
    state.energy = EnergyState(40.0)
    assert game_answers.box_advice(state) is None and "box_advice" not in _offline().build_context(state)
    assert _ask("o combustível dá até o fim", state) == f"{game_answers.NO_BOX_NUMBERS}."


def test_conselho_so_para_pergunta_de_box() -> None:
    """box/conselho-de-box-no-lmu: "da" preposicao, tempo, posicao e pneu nao sao pergunta de abastecer."""
    for text in ("quanto tempo eu preciso tirar do líder", "quantas posições preciso ganhar para o pódio",
                 "quantas voltas da corrida faltam até o fim", "dá pra passar o carro da frente até o fim", "o pneu dá até o fim",
                 "qual pneu colocar e qual minha posição"):
        for said in (_ask(text, _lmu()), _offline()._local_fallback(text, _lmu())):
            assert "Sem parar" not in str(said), (text, said)
        assert "Marque" not in str(_ask(text, _lmu())), text
    for text in ("dá pra chegar ao fim", "consigo chegar ao final da corrida", "dá pra ir até o fim sem parar", "dá pra terminar a corrida"):
        assert str(_ask(text, _lmu())).startswith("Sem parar não chega. Marque você no menu do box 34 litros"), text
    for text in ("quanto preciso de combustível", "quanto falta abastecer, quanto coloco", "quanto coloco de energia e combustível"):
        assert str(_ask(text, _lmu())).startswith("Marque você"), text


def test_conselho_quando_nao_cabe_enche_para_o_stint() -> None:
    """box/conselho-de-box-no-lmu; box/ate-o-fim-que-nao-cabe: a energia da 12,5 voltas, o tanque 20."""
    for laps, reaches in ((12, True), (13, False)):
        advice = game_answers.box_advice(_lmu(laps=laps))
        assert advice is not None and advice["reaches_finish_after_stop"] is reaches
        assert (advice["energy_to_add_pct"], advice["fuel_to_add_l"]) == (70.0, 42.5)  # litros so do stint
    assert str(_ask("preciso abastecer", _lmu(laps=13))).endswith("não chega ao fim, são cerca de 13 voltas.")
    small = game_answers.box_advice(_lmu(laps=30, energy=None, cap=50.0))
    assert small is not None and (small["fuel_to_add_l"], small["laps_after_stop"]) == (30.0, 10.0)
    full = _lmu(laps=30, fuel=50.0, energy=None, cap=50.0)
    assert _ask("quanto coloco", full) == "Não cabe mais nada no carro e não chega ao fim, são cerca de 10 voltas."


def test_conselho_de_quem_ja_chega() -> None:
    """box/conselho-de-box-no-lmu: folga de 0,15 volta nos dois recursos; a energia curta pede a parada."""
    enough = _lmu(fuel=51.0, energy=82.0)
    assert _ask("o combustível dá até o fim", enough) == "Dá até o fim sem abastecer, com cerca de 0,2 voltas de margem."
    assert str(_ask("o combustível dá até o fim", _lmu(fuel=51.0, energy=81.0))).startswith("Sem parar não chega. Marque você")
    worn = _lmu(fuel=60.0, energy=99.0)
    worn.tires.rr.live_wear_pct = 30.0
    assert str(_ask("que pneu eu uso", worn)).endswith("; se parar, marque você pneus novos no menu do box.")


def test_conselho_de_pneu() -> None:
    """box/conselho-de-box-no-lmu: chuva, seca, desgaste nos dois lados de 70% e pneu que ainda serve."""
    for wetness, label, expected in (
        (TrackWetness.LIGHTLY_WET, "M", "chuva"), (TrackWetness.VERY_LIGHTLY_WET, "M", "manter"),
        (TrackWetness.VERY_WET, "W", "manter"), (TrackWetness.VERY_LIGHTLY_WET, "W", "manter"),
        (TrackWetness.MOSTLY_DRY, "W", "pista seca"), (TrackWetness.UNKNOWN, "W", "manter"),
    ):
        state = _lmu()
        state.weather.track_wetness, state.tires.compound_label = wetness, label
        assert game_answers.tire_advice(state) == expected, (wetness, label)
    for wear, expected in ((70.0, "manter"), (69.9, "novos")):
        state = _lmu()
        state.tires.fr.live_wear_pct = wear
        assert game_answers.tire_advice(state) == expected
    assert "57 por cento de energia virtual e pneus novos: chega" in str(_ask("qual pneu colocar", state)).replace("34 litros, ", "")


def test_sem_consumo_o_conselho_nao_inventa_numero() -> None:
    """box/conselho-de-box-no-lmu"""
    state = _lmu()
    state.fuel.avg_per_lap_l = None
    assert game_answers.box_advice(state) is None and _ask("quanto coloco para o fim", state) == f"{game_answers.NO_BOX_NUMBERS}."
    state.weather.track_wetness = TrackWetness.VERY_WET
    assert "marque você pneus de chuva" in str(_ask("box nesta volta", state))


def test_conselho_so_existe_onde_o_engenheiro_nao_comanda_o_box() -> None:
    """box/conselho-de-box-no-lmu; box/lmu-recusa-com-fala: o que esta marcado, ele nao ve."""
    assert _ask("o que está marcado no box", _lmu()) == spoken.LMU_NO_PLAN
    assert str(_ask("o que vamos fazer no box", _lmu())).startswith("Marque você")
    state = _mock(IRACING)
    state.pit.pit_sv_flags = 0
    assert _ask("o que vamos fazer no box", state) == "Nada marcado no box agora."
    assert _ask("box nesta volta", state) == "Entendido, box nesta volta. Nada marcado no box agora."
    assert _ask("quanto coloco para o fim", state) is None and "no tanque" in str(_ask("quanto de combustível eu preciso", state))


# --- ia/pergunta-por-jogo


def test_o_que_nao_existe_no_lmu_e_dito() -> None:
    """ia/pergunta-por-jogo"""
    for text in ("qual meu iRating", "qual o SOF", "qual minha licença"):
        assert str(_ask(text, _lmu())).startswith("No Le Mans Ultimate não há iRating, SOF nem licença")
    assert _ask("quantos incidentes eu tenho", _lmu()) == (
        "No Le Mans Ultimate não há contagem de incidentes. Nenhuma punição a cumprir."
    )
    assert _ask("tenho fast repair", _lmu()) == "No Le Mans Ultimate não existe reparo rápido. Carro sem danos."


def test_sem_ia_nenhuma_pergunta_cai_na_resposta_do_iracing() -> None:
    """ia/pergunta-por-jogo"""
    def said(text: str) -> str:
        return _ask(text, _lmu()) or _offline()._local_fallback(text, _lmu())

    assert said("quantos off-tracks eu tenho").startswith("No Le Mans Ultimate não há contagem de incidentes.")
    for text in ("qual é o limite", "estou no limite"):
        assert said(text) == "Nenhuma punição a cumprir. Limites de pista em 2 de 5 pontos."
    for text in ("qual meu rating", "qual o soft estimado"):
        assert said(text).startswith("No Le Mans Ultimate não há iRating")
    assert said("qual o limite de velocidade do box") == "No Le Mans Ultimate eu não recebo o limite de velocidade do box."
    assert said("qual a pressão dos pneus") == (
        "No Le Mans Ultimate eu não recebo a pressão dos pneus. A roda mais gasta é a dianteira direita, com 90 por cento de pneu."
    )
    for text in ("o rival tem punição", "qual pneu o líder está usando"):
        assert _ask(text, _lmu()) is None and said(text) == "Sem IA, isso eu só respondo do seu carro."


def test_dados_do_lmu_respondidos_do_estado() -> None:
    """ia/pergunta-por-jogo: energia, punicao, volante, dano e pneu."""
    assert _ask("como está a energia", _lmu()) == (
        "Você tem 30 por cento de energia virtual, para 3,8 voltas, e 20 litros no tanque, para 4 voltas."
    )
    assert "não está informando energia virtual" in str(_ask("como está a energia", _lmu(energy=None)))
    assert _ask("tem punição", _lmu()) == "Nenhuma punição a cumprir. Limites de pista em 2 de 5 pontos."
    punished = _lmu(track_limits=TrackLimitsState(0.0, None, 1))
    assert _ask("tem punição", punished) == "Você tem 1 punição a cumprir."
    assert _ask("quem está ao volante", _lmu()) == "Você está ao volante."
    away = _mock(LMU)
    away.player_at_wheel = False
    next(e for e in away.standings if e.is_player).driver_name = "Ana Souza"
    assert _ask("quem está pilotando", away) == "Quem está ao volante é Ana Souza."
    hurt = _lmu(damage=DamageState(dents=[0, 2], flat_tires=1))
    assert str(_ask("tem dano", hurt)).startswith("Carro com 1 pneu furado e batida forte na lataria.")
    worn = _lmu()
    worn.tires.rl.live_wear_pct, worn.tires.rl.compound = 61.0, "H"
    assert _ask("como estão os pneus", worn) == (
        "Você está com pneu médio na frente e duro atrás. A roda mais gasta é a traseira esquerda, com 61 por cento de pneu."
    )


def test_pergunta_aberta_ou_composta_segue_para_a_ia() -> None:
    """ia/pergunta-por-jogo; ia/local-antes-da-ia"""
    for text in ("o que acontece se eu tomar punição", "como funciona a energia virtual", "vale a pena economizar energia",
                 "tem punição e qual a minha posição", "quanto eu gasto por volta"):
        assert _ask(text, _lmu()) is None, text


def test_respostas_cabem_em_duas_frases_sem_simbolo() -> None:
    """box/resposta-em-duas-frases; ia/sem-ia-fala-como-gente"""
    strat = _offline()
    for state in (_lmu(), _lmu(energy=None), _lmu(laps=40), RaceState(connected=True, game=LMU)):
        for text in ("quanto coloco", "box nesta volta", "como está a energia", "tem punição", "como está o carro", "como estão os pneus",
                     "qual meu iRating", "quantos incidentes", "tem reparo rápido", "o combustível dá até o fim", "resumo"):
            said = _ask(text, state) or strat._local_fallback(text, state)
            assert len(re.findall(r"[.!?](?:\s|$)", said)) <= 2, said
            assert not re.search(r"[%~()]|SDK|None", said), said


def test_perguntas_no_iracing_seguem_iguais() -> None:
    """ia/pergunta-por-jogo; ia/local-por-palavra-inteira: nada do modulo responde no iRacing."""
    state = _mock(IRACING)
    state.energy, state.track_limits, state.damage = EnergyState(50.0), TrackLimitsState(), DamageState()
    for text in ("qual meu irating", "quantos incidentes", "tenho fast repair", "como esta a energia", "tem punicao", "quem esta no volante",
                 "como estao os pneus", "quanto coloco pro fim", "box", "qual o sof", "como esta o carro"):
        assert game_answers.answer(text, state) is None and game_answers.answer(text, state, loose=True) is None
    assert "incidente" in str(_ask("como está o carro", state)) and "SOF" in str(_ask("qual o SOF", state))


# --- ia/sem-ia-avisa-e-segue


def test_aviso_sem_ia_de_cada_jogo() -> None:
    """ia/sem-ia-avisa-e-segue: no LMU o engenheiro nao promete o box."""
    strat = _offline()
    said = {game: strat.ask("me conta uma piada", _mock(game), speak=False).text for game in (IRACING, LMU)}
    assert said[IRACING] == "Estou sem IA no momento. Box e combustível continuam funcionando."
    assert said[LMU] == "Estou sem IA no momento. Combustível, pneus e posição eu continuo informando."
    assert all(spoken.is_ai_offline(text) for text in said.values())
    for style, versions in PHRASES["ai_offline_no_box"].items():
        assert all("sem IA" in v or "A IA" in v for v in versions) and not any("ox e" in v for v in versions), style


def test_provedor_que_falha_avisa_com_a_fala_do_jogo(monkeypatch: pytest.MonkeyPatch) -> None:
    """ia/sem-ia-avisa-e-segue: o aviso que sai antes da resposta local."""
    queued: list[str] = []

    class _Audio:
        def enqueue_tts(self, text: str, **_kwargs: Any) -> bool:
            queued.append(text)
            return True

    audio: Any = _Audio()
    strat = RaceStrategist(provider_priority=["gemini"], provider_keys={"gemini": "chave-de-teste-123"}, audio_player=audio)

    def fail(*_args: Any) -> Any:
        raise RuntimeError("503")

    monkeypatch.setattr(strat, "_call_gemini_structured", fail)
    strat.ask("me fala da estratégia", _lmu())
    assert queued[0] == PHRASES["ai_offline_no_box"]["serio"][0] and queued[1].startswith("Marque você")


# --- ia/debriefing-sempre-sai


def _session(game: str | None) -> dict[str, Any]:
    laps = [{"lap_time_sec": 100.0 + i / 10, "clean": i != 2} for i in range(4)]
    return {"laps": laps, "incidents": 6, "final_position": 3, "total_cars": 20, **({"game": game} if game else {})}


def test_debriefing_local_de_cada_jogo() -> None:
    """ia/debriefing-sempre-sai: sessao antiga, sem o jogo gravado, e do iRacing."""
    strat = _offline()
    lmu, old = strat.generate_post_race_debrief(_session(LMU)), strat.generate_post_race_debrief(_session(None))
    assert old == strat.generate_post_race_debrief(_session(IRACING)) and "6x incidentes" in old and "Safety Rating" in old
    assert ONLY_IRACING_WORDS.search(lmu) is None and "3 de 4 voltas limpas" in lmu and "limites de pista" in lmu
    assert lmu.count("•") == old.count("•") == 4 and lmu.splitlines()[:3] == old.splitlines()[:3]


def test_pedido_de_debriefing_de_cada_jogo(monkeypatch: pytest.MonkeyPatch) -> None:
    """ia/debriefing-sempre-sai; ia/prompt-por-jogo: os dois textos."""
    strat = RaceStrategist(provider_priority=["groq"], provider_keys={"groq": "chave-de-teste-123"})
    sent: list[str] = []

    def chat(**kwargs: Any) -> str:
        sent.append(kwargs["system_prompt"] + "\n" + kwargs["user_prompt"])
        return "• a\n• b\n• c\n• d"

    monkeypatch.setattr(strat._openai_client, "chat_completion", chat)
    for game in (LMU, IRACING):
        strat.generate_post_race_debrief(_session(game))
    assert ONLY_IRACING_WORDS.search(sent[0]) is None and sent[0].count("sênior do Le Mans Ultimate") == 2
    assert sent[1].count("sênior do iRacing") == 2 and "4) Gestão de incidentes" in sent[1] and '"incidents": 6' in sent[1]


# --- voz/vocabulario-por-jogo e voz/simbolos-lidos-por-extenso


def test_vocabulario_de_cada_jogo() -> None:
    """voz/vocabulario-por-jogo"""
    lmu = racing_stt_prompt(LMU)
    assert racing_stt_prompt(IRACING) == RACING_STT_PROMPT
    assert not re.search(r"iRacing|iRating|SOF|Safety Rating|fast repair|chat", lmu)
    for term in ("energia virtual", "full course yellow", "Hypercar", "LMP2", "LMGT3", "punição", "Helena", "combustível", "overlay"):
        assert term in lmu
    assert len(lmu) < 950  # acima disso os motores cortam o comeco


def test_escuta_recebe_o_vocabulario_do_jogo_ativo() -> None:
    """voz/vocabulario-por-jogo: troca sem recarregar o modelo, e o modelo trocado depois mantem o do jogo."""
    listener = WakeWordVoiceListener()
    clients = listener._local_stt, listener._groq_stt
    assert [c.initial_prompt for c in clients] == [RACING_STT_PROMPT] * 2
    listener.set_game(LMU)
    assert (listener._local_stt, listener._groq_stt) == clients
    assert [c.initial_prompt for c in clients] == [racing_stt_prompt(LMU)] * 2
    listener.update_config(whisper_model="tiny")
    assert listener._local_stt is not clients[0] and listener._local_stt.initial_prompt == racing_stt_prompt(LMU)
    listener.set_game(IRACING)
    assert listener._local_stt.initial_prompt == listener._groq_stt.initial_prompt == RACING_STT_PROMPT


def test_troca_de_jogo_no_app_troca_o_vocabulario(tmp_path: Path) -> None:
    """voz/vocabulario-por-jogo: do inicio do app e a cada troca."""
    settings = load_settings(Path(__file__).resolve().parents[1] / "config" / "settings.default.yaml", LMU)
    app = RaceEngineerApp(
        settings, config_path=tmp_path / "settings.yaml", env_path=tmp_path / ".env", mode="mock", game=LMU,
        dry_run_audio=True, enable_voice=False,
    )
    try:
        assert app.voice is not None and app.voice._groq_stt.initial_prompt == racing_stt_prompt(LMU)
        app._switch_game(IRACING)
        assert app.voice._groq_stt.initial_prompt == app.voice._local_stt.initial_prompt == RACING_STT_PROMPT
    finally:
        app.stop()


def test_pronuncia_dos_termos_de_endurance() -> None:
    """voz/simbolos-lidos-por-extenso"""
    said = normalize_ptbr_for_tts("Hypercar na frente, LMP2 atrás, LMGT3 em P5: full course yellow no fim do stint.")
    assert said == (
        "ráiper car na frente, éle eme pê dois atrás, éle eme gê tê três em pê 5: ful córse iélou no fim do istínti."
    )
    assert normalize_ptbr_for_tts("dois stints") == "dois istíntis" and normalize_ptbr_for_tts("stinta") == "stinta"
