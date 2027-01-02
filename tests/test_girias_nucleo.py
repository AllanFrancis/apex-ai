"""Girias com campos novos: no prompt, nos avisos fixos, nas respostas sem IA, no debriefing e no "Ouvir"."""
from __future__ import annotations

import asyncio
import inspect
from pathlib import Path
import random
from typing import Any, Iterator
from unittest.mock import patch

from aiohttp.test_utils import TestClient, TestServer
import pytest
import yaml

from src.actions import spoken
from src.ai import strategist as strategist_mod
from src.ai.slang import (
    SLANG_BOOK,
    SLANG_EMOTION_LABELS,
    SLANG_INTENSITY_LABELS,
    SLANG_LANGUAGE_LABELS,
    SLANG_MAX_EXAMPLE,
    SLANG_MAX_MEANING,
    SLANG_STYLE_LABELS,
    SLANG_STYLES,
    SlangEntry,
    normalize_slang,
    slang_alert_options,
    slang_example_text,
    slang_problem,
)
from src.ai.strategist import (
    ENGINEER_SYSTEM_PROMPT,
    RaceStrategist,
    debrief_style_prompt,
    engineer_system_prompt,
    local_personality,
)
from src.audio import alerts as alerts_mod
from src.audio.alerts import (
    FIXED_ALERTS,
    PHRASE_BOOK,
    PHRASES,
    AlertPriority,
    PhraseBook,
    is_critical_phrase,
    phrase_versions,
)
from src.audio.player import AudioPlayer
from src.main import VOICE_TEST_KEY_PREFIX, RaceEngineerApp
from src.rules.alert_catalog import ALERT_CATALOG, SLANG_ALERT_KEYS, public_alert_catalog
from src.telemetry.monitor import load_settings
from src.telemetry.state import FuelState, RaceState, TimingState
from src.ui.web_bridge import _LAN_ADMIN_ROUTES, WebUIBridge

ROOT = Path(__file__).resolve().parents[1]
DEFAULTS_FILE = ROOT / "config" / "settings.default.yaml"
FIELDS = ["text", "when", "style", "enabled", "intensity", "emotion", "language", "meaning", "example", "alert"]
GOOD: dict[str, Any] = {
    "text": "Bora!", "when": "pista livre", "style": "parceiro", "enabled": True, "intensity": "media",
    "emotion": "", "language": "pt", "meaning": "", "example": "", "alert": "",
}
LINKS = {
    "Tá voando!": "best_lap", "Voltaça!": "best_lap", "Que volta!": "best_lap", "Senta a bota!": "rival_ahead_pit",
    "Segura a onda.": "incident_warning", "Carro limpo agora.": "incident_warning",
}
# As quatro em ingles que a lista de fabrica tinha, e a expressao em portugues que entrou no lugar de cada uma.
REPLACED = {
    "Mega lap!": "Que volta!", "Push, push!": "Acelera, acelera!", "Send it!": "Mete o pé!", "Let's go!": "Vamo que vamo!",
}


def _factory() -> list[dict[str, Any]]:
    return load_settings(DEFAULTS_FILE)["audio"]["engineer_slang"]


def _state(last: float | None = 92.0, best: float | None = 92.0) -> RaceState:
    return RaceState(
        connected=True, is_on_track=True, player_position=4, total_cars=12, session_laps_remain=6,
        fuel=FuelState(level_l=18.0, avg_per_lap_l=2.5, laps_remaining=7.2, max_capacity_l=100.0),
        timing=TimingState(current_lap=3, last_lap_time_sec=last, best_lap_time_sec=best),
    )


def _build(tmp_path: Path, cfg: dict[str, Any]) -> RaceEngineerApp:
    cfg["obs"] = {"enabled": False, "port": 14892}
    return RaceEngineerApp(
        cfg, config_path=tmp_path / "settings.yaml", env_path=tmp_path / ".env", mode="mock", dry_run_audio=True,
        enable_voice=False,
    )


@pytest.fixture
def app(tmp_path: Path) -> Iterator[RaceEngineerApp]:
    built = _build(tmp_path, load_settings(DEFAULTS_FILE))
    try:
        yield built
    finally:
        built.stop()


@pytest.fixture(autouse=True)
def _keep_phrase_book() -> Iterator[None]:
    """As girias ligadas e a ultima sorteada ficam no PHRASE_BOOK, que e unico: cada teste devolve como achou."""
    saved = dict(PHRASE_BOOK._last), dict(PHRASE_BOOK._last_closer), PHRASE_BOOK._rng
    yield
    PHRASE_BOOK._last, PHRASE_BOOK._last_closer, PHRASE_BOOK._rng = saved


def _book(style: str = "parceiro", seed: int = 7, **closers: tuple[tuple[str, str], ...]) -> PhraseBook:
    book = PhraseBook(style=style, rng=random.Random(seed))
    book.closers = dict(closers)
    return book


def _spy_tts(app: RaceEngineerApp, monkeypatch, accept: bool = True) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []

    def fake(text: str, **kwargs: Any) -> bool:
        calls.append({"text": text, **kwargs})
        return accept

    monkeypatch.setattr(app.audio, "enqueue_tts", fake)
    return calls


def _run(bridge: WebUIBridge, steps) -> Any:
    async def _go() -> Any:
        async with TestClient(TestServer(bridge._create_aiohttp_app())) as cli:
            return await steps(cli)

    return asyncio.run(_go())


# ------------------------------------------------------------------ ia/dicionario-de-fabrica


def test_lista_de_fabrica_traz_os_dez_campos_de_cada_expressao() -> None:
    """ia/dicionario-de-fabrica: 24 expressoes com os dez campos, exemplo em todas e nenhuma em ingles."""
    raw = _factory()
    assert len(raw) == 24 and slang_problem(raw) is None
    assert [e.as_dict() for e in normalize_slang(raw)] == raw
    for item in raw:
        assert list(item) == FIELDS, item["text"]
        assert item["style"] in SLANG_STYLES and item["enabled"] is True
        assert item["intensity"] in SLANG_INTENSITY_LABELS and item["emotion"] in SLANG_EMOTION_LABELS
        assert item["emotion"] != ""  # toda expressao de fabrica ja vem com a emocao marcada
        assert 1 <= len(item["example"]) <= SLANG_MAX_EXAMPLE and item["text"] in item["example"], item["text"]
        assert len(item["meaning"]) <= SLANG_MAX_MEANING
    # todas em portugues: a voz sintetizada le ingles com sotaque de portugues
    assert all(i["language"] == "pt" and i["meaning"] == "" for i in raw)
    texts = [i["text"] for i in raw]
    assert not set(REPLACED) & set(texts) and set(REPLACED.values()) <= set(texts)
    by_text = {i["text"]: i for i in raw}
    assert by_text["Que volta!"] | {"example": ""} == {
        "text": "Que volta!", "when": "recorde pessoal batido", "style": "parceiro", "enabled": True,
        "intensity": "alta", "emotion": "comemoracao", "language": "pt", "meaning": "", "example": "", "alert": "best_lap",
    }
    assert [(by_text[t]["style"], by_text[t]["intensity"], by_text[t]["emotion"], by_text[t]["alert"]) for t in REPLACED.values()] == [
        ("parceiro", "alta", "comemoracao", "best_lap"), ("parceiro", "alta", "incentivo", ""),
        ("resenha", "alta", "empolgacao", ""), ("resenha", "alta", "comemoracao", ""),
    ]
    assert {i["text"]: i["alert"] for i in raw if i["alert"]} == LINKS
    assert {i["intensity"] for i in raw} == set(SLANG_INTENSITY_LABELS)  # ha das tres


def test_expressao_antiga_de_quatro_campos_ganha_os_padroes(tmp_path: Path) -> None:
    """ia/dicionario-de-fabrica: `settings.yaml` gravado antes dos campos novos abre com media, pt e vazios."""
    cfg = load_settings(DEFAULTS_FILE)
    cfg["audio"]["engineer_slang"] = [
        {"text": "Bora!", "when": "pista livre", "style": "resenha", "enabled": False},
        {"text": "Vai!", "when": "rival perto"},
        {"text": "Ruim.", "when": "aviso que nao aceita giria", "alert": "fuel_critical"},  # linha invalida sai
        {"text": "Outra.", "when": "intensidade errada", "intensity": "forte"},
    ]
    built = _build(tmp_path, cfg)
    try:
        assert built.get_public_settings()["audio"]["engineer_slang"] == [
            {**GOOD, "style": "resenha", "enabled": False},
            {**GOOD, "text": "Vai!", "when": "rival perto"},
        ]
    finally:
        built.stop()


# ------------------------------------------------------------------ ia/dicionario-no-prompt

BOOK = (
    SlangEntry("Tá voando!", "última volta no recorde", intensity="media", emotion="empolgacao",
               example="EXEMPLO-QUE-NAO-VAI", alert="best_lap"),
    SlangEntry("Send it!", "rival a menos de 1 segundo", "resenha", intensity="alta", emotion="comemoracao",
               language="en", meaning="vai pra cima"),
    SlangEntry("Calma.", "logo depois de erro", intensity="baixa"),
)


def test_linha_do_prompt_leva_intensidade_e_significado() -> None:
    """ia/dicionario-no-prompt: "expressão | quando usar | intensidade" e o significado quando preenchido."""
    prompt = engineer_system_prompt("resenha", "Allan", BOOK)
    extra = prompt[len(ENGINEER_SYSTEM_PROMPT):]
    block = extra[extra.index("DICIONÁRIO DE EXPRESSÕES"):extra.index("EXEMPLOS (")]
    assert block.splitlines() == [
        "DICIONÁRIO DE EXPRESSÕES (lista atual; pode mudar de uma pergunta para outra). "
        "Cada linha: expressão | quando usar | intensidade (e o significado, quando houver).",
        "Tá voando! | última volta no recorde | média",
        "Send it! | rival a menos de 1 segundo | alta | significa: vai pra cima",
        "Calma. | logo depois de erro | baixa",
        "- Intensidade alta só em momento forte (disputa, recorde, últimas voltas, resultado); "
        "a baixa cabe em qualquer momento.",
        "- Em português você fala naturalmente. Frase de efeito e tudo o que for em inglês saem só desta lista, "
        "com o sentido e na situação descritos.",
        "- Nenhuma combina com o momento? Responda sem expressão. A lista é vocabulário, não roteiro.",
    ]
    # emocao, idioma, exemplo e aviso ligado ficam na tela: nunca vao no prompt
    for hidden in ("EXEMPLO-QUE-NAO-VAI", "empolgacao", "Empolgação", "comemoracao", "best_lap", "| en", "Inglês"):
        assert hidden not in extra, hidden
    partner = engineer_system_prompt("parceiro", "Allan", BOOK)
    assert "Calma. | logo depois de erro | baixa" in partner and "Send it!" not in partner
    assert "DICIONÁRIO DE EXPRESSÕES: vazio." in engineer_system_prompt("serio", "Allan", BOOK)


def test_prompt_com_a_lista_de_fabrica_cresce_pouco() -> None:
    """ia/dicionario-no-prompt: os campos novos custam menos de 600 caracteres sobre as 24 linhas de fabrica."""
    entries = normalize_slang(_factory())
    short = tuple(SlangEntry(e.text, e.when, e.style, e.enabled) for e in entries)
    full, plain = (engineer_system_prompt("resenha", "", book) for book in (entries, short))
    assert full.count(" | significa: ") == 0 == plain.count(" | significa: ")  # nenhuma de fabrica tem significado
    # sem significado, a linha de fabrica so difere da basica pela palavra da intensidade ("alta", "baixa", "média")
    assert abs(len(full) - len(plain)) < 100


# ------------------------------------------------------------------ alertas/giria-ligada-ao-aviso


def test_avisos_que_aceitam_giria_sao_os_fixos_nao_criticos() -> None:
    """alertas/giria-ligada-ao-aviso: quinze avisos aceitam giria, tres deles so do LMU; critico, Rejoin e coach de curvas ficam de fora."""
    assert SLANG_ALERT_KEYS == (
        "fuel_low", "energy_low", "yellow_flag", "blue_flag", "white_flag", "full_course_yellow", "rain_starting",
        "track_wet", "track_drying", "rival_ahead_pit", "rival_behind_pit", "incident_warning", "track_limits",
        "abs_heavy", "best_lap",
    )
    for key in SLANG_ALERT_KEYS:
        assert key in FIXED_ALERTS and not is_critical_phrase(key)
    assert not {"fuel_critical", "black_flag", "incident_near_limit", "pit_limiter_off", "rejoin_voice",
                "corner_coaching"} & set(SLANG_ALERT_KEYS)
    assert slang_alert_options() == [(key, ALERT_CATALOG[key].label) for key in SLANG_ALERT_KEYS]
    served = {r["id"]: r["slang_ok"] for g in public_alert_catalog()["groups"] for r in g["rules"]}
    assert served == {rule_id: rule_id in SLANG_ALERT_KEYS for rule_id in ALERT_CATALOG}
    assert alerts_mod.SLANG_CLOSE_CHANCE == 0.0  # o conftest desliga o sorteio; de fabrica e 1/3:
    assert "SLANG_CLOSE_CHANCE = 1 / 3\n" in Path(alerts_mod.__file__).read_text(encoding="utf-8").replace("\r\n", "\n")


def test_dicionario_empurra_para_os_avisos_so_as_girias_ligadas() -> None:
    """alertas/giria-ligada-ao-aviso: so expressao ligada e com aviso chega ao PHRASE_BOOK; trocar a lista troca tudo."""
    SLANG_BOOK.entries = (
        SlangEntry("Mega lap!", "recorde", alert="best_lap"),
        SlangEntry("Voltaça!", "recorde", "resenha", alert="best_lap"),
        SlangEntry("Apagada!", "recorde", enabled=False, alert="best_lap"),
        SlangEntry("Solta!", "sem aviso"),
        SlangEntry("Senta a bota!", "pista livre", alert="rival_ahead_pit"),
    )
    assert PHRASE_BOOK.closers == {
        "best_lap": (("Mega lap!", "parceiro"), ("Voltaça!", "resenha")),
        "rival_ahead_pit": (("Senta a bota!", "parceiro"),),
    }
    SLANG_BOOK.entries = ()
    assert PHRASE_BOOK.closers == {}


def test_giria_fecha_o_aviso_respeitando_estilo_critico_e_repeticao(monkeypatch) -> None:
    """alertas/giria-ligada-ao-aviso: nunca no serio nem no critico, nunca a que a frase ja traz nem a mesma seguida."""
    monkeypatch.setattr(alerts_mod, "SLANG_CLOSE_CHANCE", 1.0)
    links = (("Mega lap!", "parceiro"), ("Voltaça!", "resenha"), ("Tá voando!", "parceiro"))
    partner = _book("parceiro", best_lap=links)
    drawn = [partner.closing("best_lap", "Melhor volta pessoal! Ritmo bonito.") for _ in range(30)]
    assert {d.removeprefix("Melhor volta pessoal! Ritmo bonito. ") for d in drawn} == {"Mega lap!", "Tá voando!"}
    assert all(a != b for a, b in zip(drawn, drawn[1:]))  # havendo outra, nunca a mesma duas vezes seguidas
    banter = _book("resenha", best_lap=links)
    assert {banter.closing("best_lap", "Boa!").removeprefix("Boa! ") for _ in range(40)} == {
        "Mega lap!", "Voltaça!", "Tá voando!",
    }
    # a frase sorteada ja traz a giria: sobra a outra, ou nenhuma
    assert partner.closers_for("best_lap", "Aí sim, tá voando!") == ["Mega lap!"]
    only = _book("parceiro", best_lap=(("Voltaça!", "parceiro"),))
    assert only.closing("best_lap", "Voltaça! Melhor volta sua.") == "Voltaça! Melhor volta sua."
    assert [only.closing("best_lap", "Boa!") for _ in range(3)] == ["Boa! Voltaça!"] * 3  # uma so: pode repetir
    # serio, critico e aviso sem giria ligada ficam como vieram
    assert _book("serio", best_lap=links).closing("best_lap", "Melhor volta.") == "Melhor volta."
    critical = _book("resenha", fuel_critical=links, black_flag=links)
    for key in ("fuel_critical", "black_flag"):
        assert critical.closing(key, "Box nesta volta!") == "Box nesta volta!"
    assert partner.closing("yellow_flag", "Bandeira amarela.") == "Bandeira amarela."
    assert _book("parceiro", best_lap=(("Voltaça!", "resenha"),)).closing("best_lap", "Boa!") == "Boa!"


def test_giria_entra_em_um_terco_dos_avisos(monkeypatch) -> None:
    """alertas/giria-ligada-ao-aviso: uma em cada tres, em media; com a chance em zero, nunca."""
    monkeypatch.setattr(alerts_mod, "SLANG_CLOSE_CHANCE", 1 / 3)
    book = _book("parceiro", seed=3, best_lap=(("Mega lap!", "parceiro"),))
    closed = sum(book.closing("best_lap", "Boa!") != "Boa!" for _ in range(3000))
    assert 900 <= closed <= 1100
    monkeypatch.setattr(alerts_mod, "SLANG_CLOSE_CHANCE", 0.0)
    assert all(book.closing("best_lap", "Boa!") == "Boa!" for _ in range(200))


def test_aviso_fixo_vai_para_a_fila_com_a_giria_e_os_outros_caminhos_nao(monkeypatch) -> None:
    """alertas/giria-ligada-ao-aviso: so o alerta fixo sorteado ganha giria; critico, frase do momento, Rejoin e coach nao."""
    monkeypatch.setattr(alerts_mod, "SLANG_CLOSE_CHANCE", 1.0)
    PHRASE_BOOK.style, PHRASE_BOOK.driver_name = "parceiro", None
    SLANG_BOOK.entries = (
        SlangEntry("Mega lap!", "recorde", alert="best_lap"),
        SlangEntry("Segura a onda.", "incidentes", alert="incident_warning"),
    )
    player = AudioPlayer(dry_run=True)
    assert player.enqueue_alert("best_lap")
    spoken_text = player._queue.queue[0].text  # e este texto que toca e segue para o feed e o contexto da IA
    assert spoken_text.endswith(" Mega lap!")
    assert spoken_text.removesuffix(" Mega lap!") in PHRASES["best_lap"]["parceiro"]
    assert PHRASE_BOOK._last["best_lap"] == spoken_text.removesuffix(" Mega lap!")  # a versao marcada e a sorteada
    # critico: mesmo com giria forcada no mapa, a frase sai inteira e curta
    PHRASE_BOOK.closers = {**PHRASE_BOOK.closers, "fuel_critical": (("Mega lap!", "parceiro"),)}
    other = AudioPlayer(dry_run=True)
    assert other.enqueue_alert("fuel_critical")
    assert other._queue.queue[0].text in PHRASES["fuel_critical"]["parceiro"]
    # frase do momento mandada pela regra
    third = AudioPlayer(dry_run=True)
    assert third.enqueue_alert("best_lap", text="Melhor volta da sessão.")
    assert third._queue.queue[0].text == "Melhor volta da sessão."
    # Rejoin e coach passam por `say`, que nao fecha com giria
    PHRASE_BOOK.closers = {**PHRASE_BOOK.closers, "rejoin_clear": (("Mega lap!", "parceiro"),)}
    said = PHRASE_BOOK.say("rejoin_clear", lambda _text: True)
    assert said in phrase_versions("rejoin_clear", "parceiro")
    assert "closing" not in inspect.getsource(PhraseBook.say)
    # estilo serio: a frase unica do catalogo
    PHRASE_BOOK.style = "serio"
    fourth = AudioPlayer(dry_run=True)
    assert fourth.enqueue_alert("best_lap") and fourth._queue.queue[0].text == FIXED_ALERTS["best_lap"].text


def test_nome_vem_na_frente_da_frase_ja_fechada_com_a_giria(monkeypatch) -> None:
    """alertas/giria-ligada-ao-aviso e alertas/nome-do-piloto: "Allan, <frase> <gíria>", e a marca do nome continua certa."""
    monkeypatch.setattr(alerts_mod, "SLANG_CLOSE_CHANCE", 1.0)
    monkeypatch.setattr(alerts_mod, "NAME_CHANCE", 1.0)
    PHRASE_BOOK.style, PHRASE_BOOK.driver_name = "parceiro", "Allan"
    PHRASE_BOOK._named_last = False
    SLANG_BOOK.entries = (SlangEntry("Mega lap!", "recorde", alert="best_lap"),)
    player = AudioPlayer(dry_run=True)
    assert player.enqueue_alert("best_lap")
    text = player._queue.queue[0].text
    assert text.startswith("Allan, ") and text.endswith(" Mega lap!") and PHRASE_BOOK._named_last is True


def test_ouvir_do_alerta_e_app_aberto_seguem_o_dicionario(app: RaceEngineerApp, monkeypatch) -> None:
    """alertas/giria-ligada-ao-aviso e interface/alerta-com-quando-e-ouvir: o app liga as seis de fabrica; o "Ouvir" nao ganha giria."""
    assert PHRASE_BOOK.closers == {
        "best_lap": (("Tá voando!", "parceiro"), ("Voltaça!", "parceiro"), ("Que volta!", "parceiro")),
        "rival_ahead_pit": (("Senta a bota!", "parceiro"),),
        "incident_warning": (("Segura a onda.", "parceiro"), ("Carro limpo agora.", "parceiro")),
    }
    monkeypatch.setattr(alerts_mod, "SLANG_CLOSE_CHANCE", 1.0)
    calls = _spy_tts(app, monkeypatch)
    for _ in range(6):
        assert app.speak_alert_example("best_lap") in phrase_versions("best_lap", PHRASE_BOOK.style)
    assert len(calls) == 6
    # a lista nova vale no aviso seguinte, e a recusa deixa o mapa como estava
    app.apply_settings_update({"audio": {"engineer_slang": [{**GOOD, "alert": "yellow_flag"}]}, "_silent": True})
    assert PHRASE_BOOK.closers == {"yellow_flag": (("Bora!", "parceiro"),)}
    with pytest.raises(ValueError, match="aviso ligado"):
        app.apply_settings_update({"audio": {"engineer_slang": [{**GOOD, "alert": "fuel_critical"}]}, "_silent": True})
    assert PHRASE_BOOK.closers == {"yellow_flag": (("Bora!", "parceiro"),)}


# ------------------------------------------------------------------ ia/resposta-local-com-personalidade

LAP_LINK = (SlangEntry("Voltaça!", "melhor volta", alert="best_lap"),)


def _ask(question: str, state: RaceState) -> Any:
    return RaceStrategist(provider_priority=[], provider_keys={}).ask(question, state, speak=False)


def test_resposta_de_tempo_de_volta_fecha_com_a_giria_da_melhor_volta() -> None:
    """ia/resposta-local-com-personalidade e box/resposta-em-duas-frases: ultima igual a melhor fecha com a giria; os numeros nao mudam."""
    PHRASE_BOOK.style, PHRASE_BOOK.driver_name = "serio", None
    dry = {q: _ask(q, _state()) for q in ("qual minha melhor volta", "qual foi meu tempo de volta")}
    assert {r.source for r in dry.values()} == {"local_factual", "local_fallback"}
    PHRASE_BOOK.style = "parceiro"
    SLANG_BOOK.entries = LAP_LINK
    for question, plain in dry.items():
        reply = _ask(question, _state())
        assert reply.text == f"{plain.text} Voltaça!" and reply.source == plain.source, question
    # os dois lados do limite de 0,001 s, e a sessao sem volta
    assert _ask("qual minha melhor volta", _state(92.001, 92.0)).text.endswith(" Voltaça!")
    for last, best in ((92.002, 92.0), (93.5, 92.0), (None, 92.0), (None, None), (0.0, 0.0)):
        assert "Voltaça" not in _ask("qual minha melhor volta", _state(last, best)).text, (last, best)
    # pergunta que nao e de tempo de volta nao ganha giria, mesmo com a ultima igual a melhor
    # nem a que cita a ultima volta e recebe resposta de combustivel ou de posicao
    for question in (
        "quanto combustível eu tenho", "qual minha posição", "quanto combustível gastei na última volta",
        "quantas voltas faltam, já é a última volta?", "qual minha posição na última volta",
    ):
        assert "Voltaça" not in _ask(question, _state()).text, question
    # estilo serio, giria desligada, de outro estilo ou ligada a outro aviso: resposta como antes
    for style, entries in (
        ("serio", LAP_LINK),
        ("parceiro", (SlangEntry("Voltaça!", "melhor volta", enabled=False, alert="best_lap"),)),
        ("parceiro", (SlangEntry("Voltaça!", "melhor volta", "resenha", alert="best_lap"),)),
        ("parceiro", (SlangEntry("Voltaça!", "melhor volta", alert="rival_ahead_pit"),)),
        ("parceiro", (SlangEntry("Voltaça!", "melhor volta"),)),
    ):
        PHRASE_BOOK.style, SLANG_BOOK.entries = style, entries
        assert _ask("qual minha melhor volta", _state()).text == dry["qual minha melhor volta"].text, (style, entries)
    PHRASE_BOOK.style, SLANG_BOOK.entries = "resenha", (SlangEntry("Voltaça!", "melhor volta", "resenha", alert="best_lap"),)
    assert _ask("qual minha melhor volta", _state()).text.endswith(" Voltaça!")


def test_giria_da_melhor_volta_nao_repete_nem_passa_de_duas_frases() -> None:
    """ia/resposta-local-com-personalidade e box/resposta-em-duas-frases: so em resposta de uma frase que ainda nao a traz."""
    PHRASE_BOOK.style, PHRASE_BOOK.driver_name = "parceiro", None
    SLANG_BOOK.entries = LAP_LINK
    question, state = "qual minha melhor volta", _state()
    assert local_personality("Sua melhor volta pessoal é 1 minuto e 32.", question, state).endswith(" Voltaça!")
    two = "Sua melhor volta pessoal é 1 minuto e 32. A última volta foi igual."
    assert local_personality(two, question, state) == two
    has_it = "Voltaça, sua melhor volta é 1 minuto e 32."
    assert local_personality(has_it, question, state) == has_it
    for other in ("Você tem 18 litros no tanque.", "Você tem 18 litros no tanque, dá para 7,2 voltas.",
                  "Você está em P4 de 12, volta 9, faltam 6 voltas."):
        assert local_personality(other, question, state) == other  # a resposta nao e de tempo de volta
    for lap_reply in ("Sua última volta foi 1 minuto e 32.", "Última volta em 1 minuto e 32, melhor volta em 1 minuto e 32."):
        assert local_personality(lap_reply, question, state) == f"{lap_reply} Voltaça!"
    for untouched in ("", "Repetindo: sua melhor volta pessoal é 1 minuto e 32.", PHRASES["ai_offline"]["parceiro"][0]):
        assert local_personality(untouched, question, state) == untouched
    assert spoken.is_ai_offline(PHRASES["ai_offline"]["parceiro"][0])


def test_nome_abre_parte_das_respostas_sem_ia_e_nunca_duas_seguidas(monkeypatch) -> None:
    """ia/resposta-local-com-personalidade e alertas/nome-do-piloto: metade das vezes, nunca seguidas, nunca no serio."""
    assert strategist_mod.LOCAL_REPLY_NAME_CHANCE == 0.0  # o conftest desliga; de fabrica e a das frases fixas:
    source = Path(strategist_mod.__file__).read_text(encoding="utf-8")
    assert "LOCAL_REPLY_NAME_CHANCE = NAME_CHANCE\n" in source.replace("\r\n", "\n")
    assert "NAME_CHANCE = 0.5\n" in Path(alerts_mod.__file__).read_text(encoding="utf-8").replace("\r\n", "\n")
    PHRASE_BOOK.style, PHRASE_BOOK.driver_name, PHRASE_BOOK._named_last = "serio", "Allan", False
    plain = _ask("quanto combustível eu tenho", _state(93.5, 92.0)).text
    monkeypatch.setattr(strategist_mod, "LOCAL_REPLY_NAME_CHANCE", 1.0)
    assert _ask("quanto combustível eu tenho", _state(93.5, 92.0)).text == plain  # serio: sem nome
    PHRASE_BOOK.style = "parceiro"
    first = _ask("quanto combustível eu tenho", _state(93.5, 92.0)).text
    second = _ask("quanto combustível eu tenho", _state(93.5, 92.0)).text
    third = _ask("quanto combustível eu tenho", _state(93.5, 92.0)).text
    assert first == f"Allan, {plain[:1].lower()}{plain[1:]}" == third and second == plain
    # sem nome na telemetria vale "piloto"; com o nome nunca informado (None), nada entra
    PHRASE_BOOK.driver_name, PHRASE_BOOK._named_last = "", False
    assert _ask("quanto combustível eu tenho", _state(93.5, 92.0)).text.startswith("Piloto, ")
    PHRASE_BOOK.driver_name, PHRASE_BOOK._named_last = None, False
    assert _ask("quanto combustível eu tenho", _state(93.5, 92.0)).text == plain
    # nome e giria juntos: o nome na frente, a giria no fim, o miolo igual
    PHRASE_BOOK.driver_name, PHRASE_BOOK._named_last, SLANG_BOOK.entries = "Allan", False, LAP_LINK
    PHRASE_BOOK.style = "serio"
    lap = _ask("qual minha melhor volta", _state()).text
    PHRASE_BOOK.style = "parceiro"
    assert _ask("qual minha melhor volta", _state()).text == f"Allan, {lap[:1].lower()}{lap[1:]} Voltaça!"
    # metade das vezes, em media, quando a anterior nao levou o nome
    monkeypatch.setattr(strategist_mod, "LOCAL_REPLY_NAME_CHANCE", 0.5)
    PHRASE_BOOK._rng, named = random.Random(5), 0
    for _ in range(2000):
        PHRASE_BOOK._named_last = False
        named += local_personality(plain, "quanto combustível eu tenho", _state(93.5, 92.0)) != plain
    assert 900 <= named <= 1100


def test_confirmacao_de_comando_nao_passa_pela_personalidade() -> None:
    """ia/resposta-local-com-personalidade e box/confirmacao-curta: so a consulta factual e a resposta sem provedor mudam."""
    ask = inspect.getsource(RaceStrategist.ask)
    assert "self._speak_if_needed(routed.reply, speak" in ask and "text=routed.reply," in ask
    assert "reply = local_personality(factual.reply, question, state)" in ask
    assert ask.count("local_personality(self._local_fallback_with_history(question, state), question, state)") == 2
    assert ask.count("local_personality(") == 3


# ------------------------------------------------------------------ ia/debriefing-sempre-sai


def test_pedido_do_debriefing_leva_estilo_e_dicionario_sem_o_nome() -> None:
    """ia/debriefing-sempre-sai: linha do estilo, dicionario cabivel, uma expressao no maximo e nada do nome."""
    PHRASE_BOOK.driver_name = "Allan"
    by_style = {style: debrief_style_prompt(style, BOOK) for style in ("serio", "parceiro", "resenha")}
    for style, mark in (("serio", "ESTILO SÉRIO"), ("parceiro", "ESTILO PARCEIRO"), ("resenha", "ESTILO RESENHA")):
        tone = by_style[style]
        assert tone.startswith("TOM DO TEXTO (os 4 bullets, a ordem deles e os números não mudam):\n")
        assert [m for m in ("ESTILO SÉRIO", "ESTILO PARCEIRO", "ESTILO RESENHA") if m in tone] == [mark]
        assert '- Trate o piloto por "você" e não escreva o nome dele.\n' in tone and "Allan" not in tone
        assert "- No máximo UMA expressão do dicionário no debriefing inteiro.\n" in tone
        assert tone.endswith("- NUNCA use palavrão, ofensa nem deboche do piloto.\n")
    assert "DICIONÁRIO DE EXPRESSÕES: vazio." in by_style["serio"] and "Calma." not in by_style["serio"]
    assert "Calma. | logo depois de erro | baixa" in by_style["parceiro"] and "Send it!" not in by_style["parceiro"]
    assert "Send it! | rival a menos de 1 segundo | alta | significa: vai pra cima" in by_style["resenha"]
    # o provedor recebe o tom de agora, antes dos dados
    PHRASE_BOOK.style, SLANG_BOOK.entries = "resenha", BOOK
    strat = RaceStrategist(provider_priority=["groq"], provider_keys={"groq": "gsk_FakeGroqKey1234567890abcdef"})
    with patch.object(strat._openai_client, "chat_completion", return_value="• a\n• b\n• c\n• d") as call:
        assert strat.generate_post_race_debrief({}) == "• a\n• b\n• c\n• d"
    sent = " ".join(str(v) for v in (*call.call_args.args, *call.call_args.kwargs.values()))
    assert debrief_style_prompt("resenha", BOOK) in sent and "EXATAMENTE 4 bullets" in sent
    assert sent.index("TOM DO TEXTO") < sent.index("DADOS: ") and "Allan" not in sent


def test_debriefing_local_e_o_mesmo_em_todo_estilo() -> None:
    """ia/debriefing-sempre-sai: sem provedor saem os 4 bullets dos KPIs, sem estilo, giria nem nome."""
    PHRASE_BOOK.driver_name, SLANG_BOOK.entries = "Allan", BOOK
    texts = []
    for style in ("serio", "parceiro", "resenha"):
        PHRASE_BOOK.style = style
        texts.append(RaceStrategist(provider_priority=[], provider_keys={}).generate_post_race_debrief({}))
    assert texts[0] == texts[1] == texts[2] and texts[0].count("• ") == 4
    assert "Allan" not in texts[0] and "Calma." not in texts[0] and "Send it!" not in texts[0]


# ------------------------------------------------------------------ interface/dicionario-validado


@pytest.mark.parametrize(
    ("bad", "why"),
    [
        ({"meaning": "m" * (SLANG_MAX_MEANING + 1)}, "a gíria 1 deve ter o significado em até 80 caracteres"),
        ({"meaning": "a | b"}, "deve ter o significado"),
        ({"meaning": 3}, "deve ter o significado"),
        ({"example": "e" * (SLANG_MAX_EXAMPLE + 1)}, "a gíria 1 deve ter o exemplo em até 120 caracteres"),
        ({"example": "uma\nduas"}, "deve ter o exemplo"),
        ({"example": "invisível\u200b"}, "deve ter o exemplo"),
        ({"example": "meio emoji \ud83d"}, "deve ter o exemplo"),  # surrogate solto nao codifica em UTF-8
        ({"meaning": "\ud83d"}, "deve ter o significado"),
        ({"text": "Bora\ud83d"}, "precisa de uma expressão"),
        ({"example": None}, "deve ter o exemplo"),
        ({"intensity": "forte"}, "a gíria 1 deve ter a intensidade 'baixa' ou 'media' ou 'alta'"),
        ({"intensity": "Alta"}, "deve ter a intensidade"),
        ({"intensity": 3}, "deve ter a intensidade"),
        ({"emotion": "raiva"}, "a gíria 1 deve ter a emoção vazia ou 'empolgacao'"),
        ({"emotion": None}, "deve ter a emoção"),
        ({"language": "es"}, "a gíria 1 deve ter o idioma 'pt' ou 'en'"),
        ({"language": ""}, "deve ter o idioma"),
        ({"alert": "fuel_critical"}, "a gíria 1 deve ter o aviso ligado vazio ou um aviso fixo que não é crítico"),
        ({"alert": "rejoin_voice"}, "deve ter o aviso ligado"),
        ({"alert": "corner_coaching"}, "deve ter o aviso ligado"),
        ({"alert": "nao_existe"}, "deve ter o aviso ligado"),
        ({"alert": ["best_lap"]}, "deve ter o aviso ligado"),
        ({"alert": None}, "deve ter o aviso ligado"),
    ],
)
def test_campo_novo_ruim_recusa_o_pedido_inteiro(app: RaceEngineerApp, bad: dict[str, Any], why: str) -> None:
    """interface/dicionario-validado e interface/entrada-com-tipo-errado: a recusa deixa lista, avisos e volume como estavam."""
    before, closers, volume = SLANG_BOOK.entries, dict(PHRASE_BOOK.closers), app.audio.volume_pct
    with pytest.raises(ValueError, match="Configuração inválida: ") as refusal:
        app.apply_settings_update({"audio": {"volume": 11, "engineer_slang": [{**GOOD, **bad}]}, "_silent": True})
    assert why in str(refusal.value)
    assert SLANG_BOOK.entries is before and PHRASE_BOOK.closers == closers and app.audio.volume_pct == volume != 11


def test_campos_novos_nos_limites_e_ausentes(app: RaceEngineerApp, tmp_path: Path) -> None:
    """interface/dicionario-validado: 80 e 120 caracteres passam, campo ausente vale o padrao e tudo volta para a tela."""
    edge = {
        **GOOD, "intensity": "alta", "emotion": "comemoracao", "language": "en", "alert": "best_lap",
        "meaning": "m" * SLANG_MAX_MEANING, "example": "e" * SLANG_MAX_EXAMPLE,
    }
    sent = [edge, {"text": "  Só   o básico ", "when": "pista livre"}]
    want = [edge, {**GOOD, "text": "Só o básico"}]
    updated = app.apply_settings_update({"audio": {"engineer_slang": sent}, "_silent": True})
    assert updated["audio"]["engineer_slang"] == want == app.get_public_settings()["audio"]["engineer_slang"]
    saved = load_settings(tmp_path / "settings.yaml")
    assert saved["audio"]["engineer_slang"] == want
    assert PHRASE_BOOK.closers == {"best_lap": (("Bora!", "parceiro"),)}  # vale no aviso seguinte
    assert "Bora! | pista livre | alta | significa: " + "m" * SLANG_MAX_MEANING in engineer_system_prompt("parceiro", "")
    # cada lista aceita todos os seus valores
    for field, values in (
        ("intensity", SLANG_INTENSITY_LABELS), ("emotion", SLANG_EMOTION_LABELS), ("language", SLANG_LANGUAGE_LABELS),
        ("style", SLANG_STYLE_LABELS), ("alert", ("", *SLANG_ALERT_KEYS)),
    ):
        for value in values:
            assert slang_problem([{**GOOD, field: value}]) is None, (field, value)
    assert list(SLANG_INTENSITY_LABELS) == ["baixa", "media", "alta"] and list(SLANG_LANGUAGE_LABELS) == ["pt", "en"]
    assert list(SLANG_EMOTION_LABELS) == ["", "empolgacao", "tensao", "incentivo", "calma", "frustracao", "comemoracao"]
    assert (SLANG_MAX_MEANING, SLANG_MAX_EXAMPLE) == (80, 120)


# ------------------------------------------------------------------ interface/giria-ouvir


def test_ouvir_da_giria_poe_o_texto_na_fila_fora_do_feed(app: RaceEngineerApp, monkeypatch) -> None:
    """interface/giria-ouvir: voz ativa, prioridade HIGH, chave de teste, fora do feed e do contexto da IA."""
    calls = _spy_tts(app, monkeypatch)
    records: list[Any] = []
    monkeypatch.setattr(app.strategist, "record_radio_callout", lambda *a, **k: records.append(a))
    assert app.speak_slang_example("  Recorde pessoal   batido. Mega lap! ") == "Recorde pessoal batido. Mega lap!"
    assert calls == [{
        "text": "Recorde pessoal batido. Mega lap!", "key": f"{VOICE_TEST_KEY_PREFIX}slang",
        "priority": AlertPriority.HIGH, "cooldown_sec": 0.0, "category": "ai",
    }]
    assert app.speak_slang_example("e" * SLANG_MAX_EXAMPLE) == "e" * SLANG_MAX_EXAMPLE  # no limite passa
    for bad in ("", "   ", "e" * (SLANG_MAX_EXAMPLE + 1), "uma\nduas", "a | b", "\u200b", "\ud83d", None, 5, ["Mega lap!"]):
        with pytest.raises(ValueError, match="de 1 a 120 caracteres, numa linha só e sem barra vertical"):
            app.speak_slang_example(bad)
        with pytest.raises(ValueError):
            slang_example_text(bad)
    assert len(calls) == 2
    before = app.get_recent_feed()
    app._on_radio_play(f"{VOICE_TEST_KEY_PREFIX}slang", "Recorde pessoal batido. Mega lap!")
    assert app.get_recent_feed() == before and records == []
    # a fila recusou (o exemplo anterior ainda esta nela): None, e nada e marcado
    app._voice_test_used = False
    busy = _spy_tts(app, monkeypatch, accept=False)
    assert app.speak_slang_example("Mega lap!") is None and len(busy) == 1 and not app._voice_test_used


def test_rota_de_ouvir_giria_responde_200_400_409_e_so_no_pc_principal(app: RaceEngineerApp, monkeypatch) -> None:
    """interface/giria-ouvir e interface/lan-sem-administracao: 200 com o texto, 400 no texto ruim, 409 ocupada, 403 pela rede."""
    calls = _spy_tts(app, monkeypatch)
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)

    async def steps(cli) -> list[tuple[int, Any]]:
        out = []
        for kwargs in (
            {"json": {"text": "Vitória na classe. Let's go!"}},
            {"json": {"text": ""}},
            {"json": {}},
            {"json": {"text": 7}},
            {"json": {"text": "e" * (SLANG_MAX_EXAMPLE + 1)}},
            {"json": ["Mega lap!"]},
            {"data": b"{isto nao e json"},
        ):
            r = await cli.post("/api/slang/example", **kwargs)
            out.append((r.status, await r.json()))
        return out

    results = _run(bridge, steps)
    assert [status for status, _ in results] == [200, 400, 400, 400, 400, 400, 400]
    assert results[0][1] == {"ok": True, "text": "Vitória na classe. Let's go!"} and len(calls) == 1
    assert all(body.get("error") for _, body in results[1:])

    _spy_tts(app, monkeypatch, accept=False)

    async def busy(cli) -> tuple[int, Any]:
        r = await cli.post("/api/slang/example", json={"text": "Mega lap!"})
        return r.status, await r.json()

    status, body = _run(bridge, busy)
    assert status == 409 and body["ok"] is False and "ocupada" in body["error"]

    assert ("POST", "/api/slang/example") in _LAN_ADMIN_ROUTES
    lan_calls = _spy_tts(app, monkeypatch)
    app.apply_settings_update({"companion": {"allow_controls": True}, "_silent": True})
    lan_bridge = WebUIBridge(app, host="127.0.0.1", port=0)
    pin = str(lan_bridge._get_companion_cfg()["pin"])
    monkeypatch.setattr("src.ui.web_bridge.is_loopback_remote", lambda _remote: False)

    async def from_lan(cli) -> int:
        return (await cli.post("/api/slang/example", json={"text": "Mega lap!"}, headers={"X-Apex-Pin": pin})).status

    assert _run(lan_bridge, from_lan) == 403 and lan_calls == []
