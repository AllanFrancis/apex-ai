"""Estilo do engenheiro (serio, parceiro, resenha) e primeiro nome do piloto vindo do iRacing."""
from __future__ import annotations

import json
import logging
from pathlib import Path
import random
import re
import string
from typing import Any, Iterator
from unittest.mock import patch

import pytest
import yaml

from src.ai import strategist as strategist_mod
from src.ai.strategist import ENGINEER_SYSTEM_PROMPT, RaceStrategist, engineer_system_prompt
from src.audio import alerts as alerts_mod
from src.audio import player as player_mod
from src.audio.alerts import (
    CRITICAL_KEYWORDS,
    CRITICAL_MAX_WORDS,
    DEFAULT_STYLE,
    ENGINEER_STYLE_LABELS,
    FIXED_ALERTS,
    NAME_CHANCE,
    PHRASE_BOOK,
    PHRASES,
    PhraseBook,
    first_name,
    is_critical_phrase,
    normalize_style,
    phrase_versions,
    player_first_name,
    scrub_driver_name,
)
from src.audio.player import AudioPlayer
from src.audio.tts_client import DEFAULT_STYLE_INSTRUCTION, STYLE_INSTRUCTIONS, GeminiTTSClient
from src.diagnostics.crash_reporter import sanitize_text
from src.main import RaceEngineerApp, _TelemetryLoopState
from src.telemetry.monitor import load_settings
from src.telemetry.state import FuelState, RaceState, RivalInfo, TimingState

ROOT = Path(__file__).resolve().parents[1]
ALL_KEYS = sorted(set(FIXED_ALERTS) | set(PHRASES))
FIELDS = {
    "voltas": "duas voltas", "chegada": "em 2.3 segundos", "ganho": "0.4", "saida": "142", "perda": "0.6",
    "litros": "42 litros", "piloto": "piloto",
}
NON_CRITICAL = [k for k in ALL_KEYS if not is_critical_phrase(k)]


def _gaps(version: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(version) if name}


def _entry(name: str, *, is_player: bool, idx: int = 0) -> RivalInfo:
    return RivalInfo(
        car_idx=idx, driver_name=name, car_number=str(idx), position=idx + 1,
        lap_dist_pct=0.1, on_pit_road=False, is_player=is_player,
    )


def _app(tmp_path: Path, **audio: Any) -> RaceEngineerApp:
    cfg = load_settings(ROOT / "config" / "settings.default.yaml")
    cfg["obs"] = {"enabled": False, "port": 14896}
    cfg["audio"].update(audio)
    return RaceEngineerApp(
        cfg, config_path=tmp_path / "settings.yaml", mode="mock", dry_run_audio=True, enable_voice=False
    )


@pytest.fixture
def app(tmp_path: Path) -> Iterator[RaceEngineerApp]:
    built = _app(tmp_path)
    try:
        yield built
    finally:
        built.stop()


@pytest.fixture
def book(monkeypatch: pytest.MonkeyPatch) -> PhraseBook:
    fresh = PhraseBook(rng=random.Random(11))
    for mod in (alerts_mod, player_mod):
        monkeypatch.setattr(mod, "PHRASE_BOOK", fresh)
    return fresh


# --- estilo


def test_factory_style_is_partner_in_the_default_file() -> None:
    """alertas/estilo-configuravel e alertas/estilo-parceiro-de-fabrica: padrao no settings.default.yaml."""
    default = yaml.safe_load((ROOT / "config" / "settings.default.yaml").read_text(encoding="utf-8"))
    assert default["audio"]["engineer_style"] == DEFAULT_STYLE == "parceiro"
    assert list(ENGINEER_STYLE_LABELS) == ["serio", "parceiro", "resenha"]
    assert {s for by_style in PHRASES.values() for s in by_style} == set(ENGINEER_STYLE_LABELS)
    # estilo sem versoes para a fala usa as do parceiro; o serio so a frase unica
    assert phrase_versions("best_lap", "inexistente") == PHRASES["best_lap"]["parceiro"]
    assert phrase_versions("best_lap", "serio") == (FIXED_ALERTS["best_lap"].text,)


@pytest.mark.parametrize(("raw", "style"), [
    ("resenha", "resenha"), ("serio", "serio"), (" Parceiro ", "parceiro"),
    ("palhaco", "parceiro"), (None, "parceiro"), ("", "parceiro"), (3, "parceiro"),
])
def test_style_read_from_the_file_falls_back_to_partner(raw: object, style: str) -> None:
    """alertas/estilo-configuravel: valor invalido ou ausente no arquivo vale como parceiro."""
    assert normalize_style(raw) == style


def test_app_opens_with_the_style_of_the_file(tmp_path: Path) -> None:
    """alertas/estilo-configuravel: o app abre no estilo gravado; lixo no arquivo vira parceiro."""
    for raw, style in (("serio", "serio"), ("xingador", "parceiro")):
        built = _app(tmp_path, engineer_style=raw)
        try:
            assert PHRASE_BOOK.style == style
            assert built.get_public_settings()["audio"]["engineer_style"] == style
        finally:
            built.stop()


def test_saving_the_style_applies_it_at_once_everywhere(app: RaceEngineerApp, tmp_path: Path) -> None:
    """alertas/estilo-configuravel e interface/config-ao-vivo: vale na hora em frases, IA e voz Gemini."""
    assert PHRASE_BOOK.style == "parceiro"
    updated = app.apply_settings_update({"audio": {"engineer_style": "resenha"}, "_silent": True})
    assert updated["audio"]["engineer_style"] == "resenha" == PHRASE_BOOK.style
    saved = yaml.safe_load((tmp_path / "settings.yaml").read_text(encoding="utf-8"))
    assert saved["audio"]["engineer_style"] == "resenha"
    player = AudioPlayer(dry_run=True)
    assert player.enqueue_alert("fuel_critical")
    assert player._queue.queue[0].text in PHRASES["fuel_critical"]["resenha"]
    assert "ESTILO RESENHA" in engineer_system_prompt()
    assert GeminiTTSClient()._format_prompt("oi").startswith(STYLE_INSTRUCTIONS["resenha"])
    app.apply_settings_update({"audio": {"engineer_style": "serio"}, "_silent": True})
    other = AudioPlayer(dry_run=True)
    assert other.enqueue_alert("fuel_critical")
    assert other._queue.queue[0].text == FIXED_ALERTS["fuel_critical"].text
    assert "ESTILO SÉRIO" in engineer_system_prompt()
    # pedido que nao fala de estilo nao mexe nele
    app.apply_settings_update({"audio": {"volume": 70}, "_silent": True})
    assert PHRASE_BOOK.style == "serio"


@pytest.mark.parametrize("bad", ["palhaco", "", "Resenha", None, 2, ["resenha"]])
def test_style_outside_the_list_is_refused_before_anything_changes(app: RaceEngineerApp, bad: object) -> None:
    """alertas/estilo-configuravel e interface/entrada-com-tipo-errado: recusa deixa tudo como estava."""
    volume = app.audio.volume_pct
    with pytest.raises(ValueError, match="engineer_style"):
        app.apply_settings_update({"audio": {"engineer_style": bad, "volume": 11}, "_silent": True})
    assert PHRASE_BOOK.style == "parceiro"
    assert app.audio.volume_pct == volume != 11
    assert app.get_public_settings()["audio"]["engineer_style"] == "parceiro"


# --- estilo resenha


@pytest.mark.parametrize("key", ALL_KEYS)
def test_banter_has_its_own_versions_for_every_phrase(key: str) -> None:
    """alertas/estilo-resenha-completo: 3 a 4 versoes proprias em toda fala, com as mesmas lacunas."""
    banter, partner = PHRASES[key]["resenha"], PHRASES[key]["parceiro"]
    assert 3 <= len(banter) <= 4
    assert len(set(banter)) == len(banter)
    assert not set(banter) & set(partner)
    assert phrase_versions(key, "resenha") == banter
    for version in banter:
        assert _gaps(version) == _gaps(partner[0]), version
        assert version.format(**FIELDS).strip()


@pytest.mark.parametrize("key", sorted(CRITICAL_KEYWORDS))
def test_banter_critical_versions_open_with_the_keyword(key: str) -> None:
    """alertas/estilo-resenha-completo e alertas/critico-abre-com-palavra-chave: palavra-chave e ate 8 palavras."""
    for version in PHRASES[key]["resenha"]:
        text = version.format(**FIELDS)
        assert text.startswith(CRITICAL_KEYWORDS[key]), text
        assert len(text.split()) <= CRITICAL_MAX_WORDS, text


_OFFENSIVE = re.compile(
    r"\b(merda|porra|caralh\w*|cacete|bosta|put[ao]\w*|fod\w+|droga|desgraç\w+|burr[oa]|idiota|imbecil|otári[oa]|"
    r"trouxa|lerd[oa]|ruim|péssim[oa]|horrível|barbeir\w+|bração|braço duro|pangaré|incompetente|vergonha|"
    r"ridícul[oa]|lixo|inútil|aprende a|de novo\?)",
    re.IGNORECASE,
)


def test_banter_is_looser_but_never_offends_or_mocks_the_driver() -> None:
    """alertas/giria-sem-ofensa: em nenhum estilo ha palavrao, ofensa ou deboche; o resenha brinca com a corrida."""
    by_style = {
        style: [v for key in ALL_KEYS for v in phrase_versions(key, style)] for style in ENGINEER_STYLE_LABELS
    }
    for style, texts in by_style.items():
        assert [t for t in texts if _OFFENSIVE.search(t)] == [], style
    assert _OFFENSIVE.search("Que volta ruim") and _OFFENSIVE.search("Aprende a frear") and _OFFENSIVE.search("Bateu de novo?")
    partner, banter = (" ".join(by_style[s]).lower() for s in ("parceiro", "resenha"))
    assert all(term in partner for term in ("senta a bota", "segura a onda", "voltaça"))
    assert all(term in banter for term in ("pau na máquina", "tá voando baixo"))
    assert not any(term in " ".join(by_style["serio"]).lower() for term in ("senta a bota", "pau na máquina"))


# --- nome do piloto


@pytest.mark.parametrize(("full", "first"), [
    ("Allan Francis", "Allan"), ("  erick silva ", "Erick"), ("JOÃO PEDRO", "João"), ("McQueen Lightning", "McQueen"),
    ("Ana-Clara Souza", "Ana-Clara"), ("O'Neil Smith", "O'Neil"), ("JEAN-LUC PICARD", "Jean-Luc"), ("o'neil smith", "O'Neil"), ("Allan2 Francis", ""), ("Car #12", ""),
    ("", ""), (None, ""), ("   ", ""), ("X Y", ""), ("12345", ""), ("A" * 21 + " Silva", ""), ("A" * 20 + " Silva", "A" + "a" * 19),
    ("Li Wei", "Li"),
])
def test_first_name_comes_clean_or_empty(full: object, first: str) -> None:
    """alertas/nome-do-piloto: so o primeiro nome, e nada quando nao e nome de gente."""
    assert first_name(full) == first


def test_player_name_comes_from_the_player_car_in_the_telemetry() -> None:
    """alertas/nome-do-piloto: o nome e o do carro do jogador; sem ele, vazio."""
    rivals = [_entry("Bruno Rival", is_player=False, idx=1)]
    me = _entry("Allan Francis", is_player=True, idx=2)
    assert player_first_name(RaceState(standings=[*rivals, me])) == "Allan"
    assert player_first_name(RaceState(standings=rivals, relative=[*rivals, me])) == "Allan"
    assert player_first_name(RaceState(standings=rivals, relative=rivals)) == ""
    assert player_first_name(RaceState()) == ""
    assert player_first_name(RaceState(standings=[_entry("Car #7", is_player=True)])) == ""


def test_telemetry_reading_tells_the_book_who_drives(app: RaceEngineerApp) -> None:
    """alertas/nome-do-piloto: a cada leitura o nome do iRacing vai para o engenheiro, sem campo de digitar."""
    assert PHRASE_BOOK.driver_name == ""  # app aberto sem sessao: vale "piloto"
    assert PHRASE_BOOK.driver_call == "piloto"
    app.telemetry.connect()
    app._telemetry_tick(_TelemetryLoopState(), 1000.0)
    assert PHRASE_BOOK.driver_name == "Erick"  # o piloto do simulador de teste e "Erick Silva"
    # conectado e sem o carro do jogador na classificacao por um instante: vale o ultimo nome lido
    with patch.object(app.telemetry, "read_state", return_value=RaceState(connected=True)):
        app._telemetry_tick(_TelemetryLoopState(), 1000.5)
    assert PHRASE_BOOK.driver_name == "Erick"
    with patch.object(app.telemetry, "read_state", return_value=RaceState()):
        app._telemetry_tick(_TelemetryLoopState(), 1001.0)
    assert PHRASE_BOOK.driver_name == ""
    assert "nickname" not in json.dumps(app.get_public_settings()) and "apelido" not in json.dumps(app.get_public_settings())


@pytest.mark.parametrize("style", ["parceiro", "resenha"])
def test_name_opens_one_in_three_phrases_never_twice_in_a_row(style: str) -> None:
    """alertas/nome-do-piloto: em media uma de cada tres falas, nunca em duas seguidas."""
    book = PhraseBook(style=style, rng=random.Random(5))
    book.driver_name = "Allan"
    heard = [book.say(NON_CRITICAL[i % len(NON_CRITICAL)], lambda _t: True, **FIELDS) for i in range(6000)]
    named = [text.startswith("Allan, ") for text in heard]
    assert NAME_CHANCE == 0.5
    assert 0.30 < sum(named) / len(named) < 0.37
    assert not any(a and b for a, b in zip(named, named[1:]))
    assert all("Allan" not in text for text, has in zip(heard, named) if not has)
    plain = {v.format(**FIELDS) for key in NON_CRITICAL for v in phrase_versions(key, style)}
    assert {t for t, has in zip(heard, named) if not has} <= plain


def test_name_goes_in_front_and_the_phrase_follows_in_lowercase() -> None:
    """alertas/nome-do-piloto: "Allan, box configurado."; sigla fica como esta; sem nome, "Piloto"."""
    book = PhraseBook(rng=random.Random(1))
    book.driver_name = "Allan"
    with patch.object(book._rng, "random", return_value=0.0):
        assert book.address("pit_confirmed", "Box configurado.") == "Allan, box configurado."
        assert book.address("abs_heavy", "ABS trabalhando muito.") == "Allan, ABS trabalhando muito."
        assert book.address("track_wet", "A pista tá molhada.") == "Allan, a pista tá molhada."
        book.mark("track_wet", "A pista tá molhada.", named=True)
        assert book.address("track_wet", "A pista tá molhada.") == "A pista tá molhada."  # nunca duas seguidas
        book.mark("track_wet", "A pista tá molhada.")
        book.driver_name = ""
        assert book.address("pit_confirmed", "Box configurado.") == "Piloto, box configurado."
    with patch.object(book._rng, "random", return_value=0.5):  # o limite da chance fica de fora
        assert book.address("pit_confirmed", "Box configurado.") == "Box configurado."
    with patch.object(book._rng, "random", return_value=0.49):
        assert book.address("pit_confirmed", "Box configurado.") == "Piloto, box configurado."


def test_refused_phrase_does_not_count_for_the_two_in_a_row_rule(book: PhraseBook) -> None:
    """alertas/nome-do-piloto: fala recusada pela fila nao conta; o piloto nunca ouve duas seguidas com o nome."""
    book.driver_name = "Allan"
    with patch.object(book._rng, "random", return_value=0.0):
        first = book.say("pit_confirmed", lambda _t: True)
        refused = book.say("best_lap", lambda _t: False)  # sem nome, e a fila nao aceitou
        second = book.say("pit_cleared", lambda _t: True)
        third = book.say("pit_cleared", lambda _t: False)  # com nome, recusada: a vez do nome continua
        fourth = book.say("yellow_flag", lambda _t: True)
        player = AudioPlayer(dry_run=True)
        assert player.enqueue_alert("best_lap") and player.enqueue_alert("white_flag")
        assert not player.enqueue_alert("white_flag")  # ja esta na fila: recusada
        assert player.enqueue_alert("blue_flag")
    assert first.startswith("Allan, ") and not refused.startswith("Allan, ")
    assert not second.startswith("Allan, ")
    assert third.startswith("Allan, ") and fourth.startswith("Allan, ")
    named = {i.key: i.text.startswith("Allan, ") for i in player._queue.queue}
    assert named == {"best_lap": False, "white_flag": True, "blue_flag": False}


def test_no_drawn_version_opens_with_a_proper_noun() -> None:
    """alertas/nome-do-piloto: a frase segue o nome em minuscula, entao nenhuma versao abre com nome proprio."""
    openers = {v.split()[0].strip(",.!:") for key in NON_CRITICAL for s in ("parceiro", "resenha") for v in PHRASES[key][s]}
    assert not openers & {"São", "Pedro", "Deus", "Senna", "Interlagos", "Brasil"}


@pytest.mark.parametrize("key", sorted(k for k in ALL_KEYS if is_critical_phrase(k)))
def test_critical_alert_never_carries_the_name(key: str) -> None:
    """alertas/nome-do-piloto e alertas/critico-abre-com-palavra-chave: no critico a palavra-chave abre a frase."""
    for style in ("parceiro", "resenha"):
        book = PhraseBook(style=style, rng=random.Random(2))
        book.driver_name = "Allan"
        with patch.object(book._rng, "random", return_value=0.0):
            heard = {book.say(key, lambda _t: True, **FIELDS) for _ in range(30)}
        assert heard <= {v.format(**FIELDS) for v in phrase_versions(key, style)}
        assert all(text.startswith(CRITICAL_KEYWORDS[key]) for text in heard)


def test_critical_set_is_the_five_known_alerts() -> None:
    """alertas/nome-do-piloto: os criticos sao os de prioridade critica e o "aguarde" do Rejoin."""
    assert {k for k in ALL_KEYS if is_critical_phrase(k)} == set(CRITICAL_KEYWORDS)
    assert len(NON_CRITICAL) == len(ALL_KEYS) - 5


def test_serious_style_and_unknown_driver_keep_the_phrase_as_is() -> None:
    """alertas/nome-do-piloto: o serio nao poe nome nas frases fixas; sem piloto informado, tambem nao."""
    serious = PhraseBook(style="serio", rng=random.Random(3))
    serious.driver_name = "Allan"
    nobody = PhraseBook(rng=random.Random(3))
    assert nobody.driver_name is None
    for book in (serious, nobody):
        with patch.object(book._rng, "random", return_value=0.0):
            for key in NON_CRITICAL:
                text = book.say(key, lambda _t: True, **FIELDS)
                assert text in {v.format(**FIELDS) for v in phrase_versions(key, book.style)}


def test_player_alert_carries_the_name_and_still_marks_the_version(book: PhraseBook) -> None:
    """alertas/nome-do-piloto e alertas/frases-com-versoes: o alerta da fila leva o nome; a versao marcada e a sorteada."""
    book.driver_name = "Allan"
    with patch.object(book._rng, "random", return_value=0.0):
        player = AudioPlayer(dry_run=True)
        assert player.enqueue_alert("best_lap")
        assert player.enqueue_alert("fuel_critical")
    spoken = {i.key: i.text for i in player._queue.queue}
    assert spoken["best_lap"].startswith("Allan, ")
    assert book._last["best_lap"] in PHRASES["best_lap"]["parceiro"]
    assert spoken["best_lap"] == "Allan, " + book._last["best_lap"][:1].lower() + book._last["best_lap"][1:]
    assert spoken["fuel_critical"] in PHRASES["fuel_critical"]["parceiro"]
    explicit = AudioPlayer(dry_run=True)
    with patch.object(book._rng, "random", return_value=0.0):
        book._named_last = False
        assert explicit.enqueue_alert("best_lap", text="Frase do momento.")
    assert explicit._queue.queue[0].text == "Frase do momento."


# --- prompt da IA


@pytest.mark.parametrize(("style", "mark"), [
    ("serio", "ESTILO SÉRIO"), ("parceiro", "ESTILO PARCEIRO"), ("resenha", "ESTILO RESENHA"),
])
def test_system_prompt_carries_style_and_name_and_keeps_the_limits(style: str, mark: str) -> None:
    """ia/estilo-e-nome-no-prompt: estilo e nome no fim do prompt; JSON, 2 frases e 35 palavras intactos."""
    prompt = engineer_system_prompt(style, "Allan")
    assert prompt.startswith(ENGINEER_SYSTEM_PROMPT)
    assert "no máximo 2 frases curtas (até 35 palavras)" in ENGINEER_SYSTEM_PROMPT
    extra = prompt[len(ENGINEER_SYSTEM_PROMPT):]
    assert mark in extra and 'O primeiro nome do piloto é "Allan"' in extra
    assert [m for m in ("ESTILO SÉRIO", "ESTILO PARCEIRO", "ESTILO RESENHA") if m in extra] == [mark]
    assert "só em parte das respostas" in extra
    assert "2 frases curtas e até 35 palavras" in extra and "não mudam o formato JSON" in extra
    assert "NUNCA use palavrão, ofensa nem deboche do piloto" in extra


def test_system_prompt_without_a_name_says_piloto_and_forbids_inventing() -> None:
    """ia/estilo-e-nome-no-prompt: sem nome, a ordem e dizer "piloto" e nunca inventar."""
    for name in ("", None):
        PHRASE_BOOK.driver_name = name
        extra = engineer_system_prompt()[len(ENGINEER_SYSTEM_PROMPT):]
        assert 'diga "piloto"' in extra and "NUNCA invente um nome" in extra
        assert "O primeiro nome do piloto" not in extra
    assert "ESTILO PARCEIRO" in engineer_system_prompt("palhaco", "")  # estilo desconhecido vira o de fabrica


def test_every_provider_receives_the_prompt_of_the_moment() -> None:
    """ia/estilo-e-nome-no-prompt: o provedor recebe o prompt com o estilo e o nome de agora."""
    state = RaceState(
        connected=True, is_on_track=True, player_position=4, total_cars=12, session_laps_remain=6,
        fuel=FuelState(level_l=18.0, avg_per_lap_l=2.5, laps_remaining=7.2, max_capacity_l=100.0),
        timing=TimingState(current_lap=3, last_lap_time_sec=92.5, best_lap_time_sec=92.0),
    )
    strat = RaceStrategist(provider_priority=["groq"], provider_keys={"groq": "gsk_FakeGroqKey1234567890abcdef"})
    PHRASE_BOOK.style, PHRASE_BOOK.driver_name = "resenha", "Allan"
    with patch.object(strat._openai_client, "chat_completion", return_value='{"reply":"Bora!","actions":[]}') as call:
        assert strat.ask("vale a pena forcar agora?", state, speak=False).text == "Bora!"
        PHRASE_BOOK.style, PHRASE_BOOK.driver_name = "serio", ""
        strat.ask("vale a pena poupar agora?", state, speak=False)
    first, second = (c.kwargs["system_prompt"] for c in call.call_args_list)
    assert first == engineer_system_prompt("resenha", "Allan") and "ESTILO RESENHA" in first and '"Allan"' in first
    assert second == engineer_system_prompt("serio", "") and "ESTILO SÉRIO" in second and "Allan" not in second
    # o Gemini usa a mesma funcao como system_instruction
    source = Path(strategist_mod.__file__).read_text(encoding="utf-8")
    assert '"system_instruction": engineer_system_prompt()' in source
    assert source.count("ENGINEER_SYSTEM_PROMPT,") == 0


# --- voz Gemini


def test_gemini_voice_instruction_follows_the_style_of_the_moment() -> None:
    """voz/instrucao-de-estilo-gemini: a instrucao acompanha o estilo a cada fala; o serio guarda a de antes."""
    voice = GeminiTTSClient()
    assert set(STYLE_INSTRUCTIONS) == set(ENGINEER_STYLE_LABELS)
    assert len(set(STYLE_INSTRUCTIONS.values())) == 3
    assert STYLE_INSTRUCTIONS["serio"] == DEFAULT_STYLE_INSTRUCTION
    assert "voz firme, ágil, clara e objetiva" in STYLE_INSTRUCTIONS["serio"]
    assert "próximo e descontraído" in STYLE_INSTRUCTIONS["parceiro"]
    assert "solto, animado e bem-humorado" in STYLE_INSTRUCTIONS["resenha"] and "Sem gritar" in STYLE_INSTRUCTIONS["resenha"]
    for style in ("resenha", "serio", "parceiro"):
        PHRASE_BOOK.style = style
        assert voice._format_prompt("  Box nesta volta.  ") == f"{STYLE_INSTRUCTIONS[style]}\n\nBox nesta volta."
    PHRASE_BOOK.style = "estilo-quebrado"
    assert voice._format_prompt("oi").startswith(STYLE_INSTRUCTIONS["parceiro"])


def test_explicit_gemini_instruction_still_wins() -> None:
    """voz/instrucao-de-estilo-gemini: instrucao passada ao cliente vale no lugar da do estilo."""
    PHRASE_BOOK.style = "resenha"
    assert GeminiTTSClient(style_instruction="Fale baixo:")._format_prompt("oi") == "Fale baixo:\n\noi"


# --- telas


def test_style_list_is_the_same_in_python_and_typescript() -> None:
    """interface/seletor-de-estilo: armadilha listas-gemeas, a lista do TypeScript e a do Python."""
    draft = (ROOT / "frontend/src/config/settingsDraft.ts").read_text(encoding="utf-8").replace("\r\n", "\n")
    block = re.search(r"export const ENGINEER_STYLES = \[\n(.*?)\n\] as const;", draft, re.DOTALL)
    assert block is not None
    lines = block.group(1).splitlines()
    styles = [re.fullmatch(r"\s*\{ value: '([a-z]+)', label: '([^']+)' \},", line) for line in lines]
    assert all(styles), lines
    assert [m.groups() for m in styles if m] == list(ENGINEER_STYLE_LABELS.items())
    assert list(ENGINEER_STYLE_LABELS.values()) == ["Sério", "Parceiro", "Resenha"]
    assert f"export const DEFAULT_ENGINEER_STYLE = '{DEFAULT_STYLE}';" in draft


def test_both_settings_screens_have_the_style_selector() -> None:
    """interface/seletor-de-estilo: seletor na tela React (grava sozinho) e na antiga, com a lista comum."""
    react = (ROOT / "frontend/src/views/SettingsView.tsx").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert "Estilo do engenheiro</span>" in react
    assert "value={cfg.audio.engineer_style ?? DEFAULT_ENGINEER_STYLE}" in react
    assert "onChange={(e) => updateSection('audio', { engineer_style: e.target.value })}" in react
    assert "{ENGINEER_STYLES.map((s) => (" in react
    assert "engineer_style: cfg.audio.engineer_style ?? DEFAULT_ENGINEER_STYLE," in react  # entra no que e gravado
    assert not any(f">{label}</option>" in react for label in ENGINEER_STYLE_LABELS.values())  # sem lista repetida
    qt = (ROOT / "src/ui/desktop/settings_dialog.py").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert 'self._lbl("Estilo do engenheiro:")' in qt
    assert "for style_id, style_label in ENGINEER_STYLE_LABELS.items():" in qt
    assert "self.cb_engineer_style.addItem(style_label, style_id)" in qt
    assert '"engineer_style": self.cb_engineer_style.currentData() or DEFAULT_STYLE,' in qt
    assert not any(f'"{label}"' in qt for label in ENGINEER_STYLE_LABELS.values())


# --- dado pessoal


def test_scrub_swaps_only_the_whole_name() -> None:
    """alertas/nome-fora-do-disco: o nome inteiro vira "piloto"; pedaco de palavra e texto sem nome ficam."""
    assert scrub_driver_name("Allan, box configurado.") == "Allan, box configurado."  # ninguem informado ainda
    PHRASE_BOOK.driver_name = "Allan"
    assert scrub_driver_name("Allan, box configurado. Boa, Allan!") == "piloto, box configurado. Boa, piloto!"
    assert scrub_driver_name("Allana e Mcallan seguem") == "Allana e Mcallan seguem"
    # a sessao caiu ou trocou de piloto antes de gravar: o nome ja visto continua saindo limpo
    for later in ("", "Max"):
        PHRASE_BOOK.driver_name = later
        assert scrub_driver_name("Boa, Allan!") == "Boa, piloto!"
    # grafia exata: palavra comum igual ao nome, em outra caixa, fica
    assert scrub_driver_name("y = max(a, b) para o Max") == "y = max(a, b) para o piloto"


def test_crash_report_and_radio_file_never_keep_the_name(app: RaceEngineerApp, tmp_path: Path) -> None:
    """alertas/nome-fora-do-disco: relatorio de erro e registro do radio guardam "piloto"; a tela mostra o nome."""
    PHRASE_BOOK.driver_name = "Allan"
    assert sanitize_text("RuntimeError: falha ao falar 'Allan, box configurado.'") == (
        "RuntimeError: falha ao falar 'piloto, box configurado.'"
    )
    radio = tmp_path / "radio.jsonl"
    app._fallback_radio_log = radio
    with patch.object(app, "_current_radio_log_path", return_value=radio):
        app._add_feed("engineer", "ENG", "Allan, box configurado.")
        app._append_radio_audit({"kind": "qa_audit", "question": "sou o Allan", "reply": "Boa, Allan!", "latency_ms": 3})
    written = radio.read_text(encoding="utf-8")
    assert "Allan" not in written
    records = [json.loads(line) for line in written.splitlines()]
    assert [r.get("text") or r.get("reply") for r in records] == ["piloto, box configurado.", "Boa, piloto!"]
    assert records[1]["question"] == "sou o piloto" and records[1]["latency_ms"] == 3
    assert any(entry["text"] == "Allan, box configurado." for entry in app.get_recent_feed())


def test_console_output_that_becomes_the_log_file_has_no_name(
    app: RaceEngineerApp, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """alertas/nome-fora-do-disco: no app instalado a saida padrao e o log; a fala sai nela sem o nome."""
    PHRASE_BOOK.driver_name = "Allan"
    with patch.object(app, "_current_radio_log_path", return_value=tmp_path / "radio.jsonl"):
        app._on_radio_play("pit_confirmed", "Allan, box configurado.")
        PHRASE_BOOK.driver_name = ""  # a sessao caiu antes de a fala tocar
        app._on_radio_play("ai_reply_1", "Boa, Allan!")
    out = capsys.readouterr()
    assert "[RADIO] (pit_confirmed) piloto, box configurado." in out.out
    assert "[RADIO] (ai_reply_1) Boa, piloto!" in out.out
    assert "Allan" not in out.out + out.err
    assert "Allan" not in (tmp_path / "radio.jsonl").read_text(encoding="utf-8")
    source = Path(ROOT / "src" / "main.py").read_text(encoding="utf-8")
    assert "]: {scrub_driver_name(resp.text)}" in source and "]: {resp.text}" not in source


def test_speaking_with_the_name_writes_nothing_of_it_to_the_log(
    book: PhraseBook, caplog: pytest.LogCaptureFixture
) -> None:
    """alertas/nome-fora-do-disco: falar com o nome nao deixa o nome no log."""
    book.driver_name = "Allan"
    caplog.set_level(logging.DEBUG)
    player = AudioPlayer(dry_run=True)
    with patch.object(book._rng, "random", return_value=0.0):
        for key in (k for k in NON_CRITICAL if k in FIXED_ALERTS):
            book._named_last = False
            player.enqueue_alert(key, fields=FIELDS)
    assert any(i.text.startswith("Allan, ") for i in player._queue.queue)
    assert "Allan" not in caplog.text
    assert "Allan" not in " ".join(str(r.args) for r in caplog.records)
