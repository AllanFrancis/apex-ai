"""Falas do engenheiro com versoes: sorteio sem repetir, criticos curtos, giria sem ofensa e estilo de fabrica."""
from __future__ import annotations

from pathlib import Path
import random
import re

import pytest

from src.audio import alerts as alerts_mod
from src.audio import player as player_mod
from src.audio.alerts import (
    CRITICAL_KEYWORDS,
    CRITICAL_MAX_WORDS,
    DEFAULT_STYLE,
    FIXED_ALERTS,
    PHRASE_BOOK,
    PHRASES,
    AlertPriority,
    PhraseBook,
    phrase_versions,
)
from src.audio.player import AudioPlayer
from src.rules import engine as engine_mod
from src.rules.engine import RulesConfig, RulesEngine
from src.telemetry import lap_analyzer as lap_mod
from src.telemetry.state import RaceState, TrackSurface

ALL_KEYS = sorted(set(FIXED_ALERTS) | set(PHRASES))
FIELDS = {
    "voltas": "duas voltas", "chegada": "em 2.3 segundos", "ganho": "0.4", "saida": "142", "perda": "0.6",
    "litros": "42 litros", "piloto": "piloto",
}
APPROVED = {
    "fuel_critical": ["Tanque no osso! Box nesta volta."],
    "rival_ahead_pit": ["O da frente foi pro box. Pista limpa, senta a bota!"],
    "best_lap": ["Voltaça! Melhor volta sua.", "Aí sim, tá voando!"],
    "incident_warning": ["Mais um incidente. Segura a onda aí."],
    "white_flag": ["Última volta! Traz esse carro pra casa."],
    "pit_limiter_off": ["Limitador! Tira o pé!"],
}


DRAWN_STYLES = sorted({style for by_style in PHRASES.values() for style in by_style} - {"serio"})


def _spoken(key: str, style: str = DEFAULT_STYLE, **fields: str) -> list[str]:
    return [v.format(**{**FIELDS, **fields}) for v in phrase_versions(key, style)]


@pytest.fixture
def book(monkeypatch: pytest.MonkeyPatch) -> PhraseBook:
    fresh = PhraseBook(rng=random.Random(7))
    for mod in (alerts_mod, player_mod, engine_mod, lap_mod):
        monkeypatch.setattr(mod, "PHRASE_BOOK", fresh)
    return fresh


class _Voice:
    is_configured = True
    voice_name = "voz"
    sample_rate = 24000


class _Radio:
    """Fila de mentira: guarda o que o Rejoin mandou falar e aceita ou recusa conforme `accept`."""

    def __init__(self) -> None:
        self.said: list[tuple[str, str]] = []
        self.accept = True

    def enqueue_tts(self, text: str, key: str, **_kw: object) -> bool:
        if self.accept:
            self.said.append((key, text))
        return self.accept

    def enqueue_alert(self, *_a: object, **_kw: object) -> bool:
        return True


@pytest.mark.parametrize("key", ALL_KEYS)
def test_every_phrase_has_three_or_four_versions(key: str) -> None:
    """alertas/frases-com-versoes: de 3 a 4 versoes, todas diferentes, em cada fala e estilo sorteado."""
    assert DRAWN_STYLES == ["parceiro", "resenha"]
    for style in DRAWN_STYLES:
        versions = PHRASES[key][style]
        assert 3 <= len(versions) <= 4, (key, style)
        assert len(set(versions)) == len(versions)
        assert all(v.format(**FIELDS).strip() for v in versions)
    assert len(phrase_versions(key, "serio")) == 1


@pytest.mark.parametrize("key", ALL_KEYS)
def test_pick_never_repeats_the_last_spoken_version(key: str) -> None:
    """alertas/frases-com-versoes: a sorteada nunca e a ultima marcada como dita."""
    book = PhraseBook(rng=random.Random(3))
    heard = [book.say(key, lambda _t: True, **FIELDS) for _ in range(60)]
    assert all(a != b for a, b in zip(heard, heard[1:]))
    assert set(heard) == set(_spoken(key))


def test_refused_phrase_does_not_count_as_spoken() -> None:
    """alertas/frases-com-versoes: recusada pela fila, a versao nao vira "a ultima"; aceita, vira."""
    book = PhraseBook(rng=random.Random(1))
    last = book.pick("best_lap")
    book.mark("best_lap", last)
    for _ in range(40):
        assert book.say("best_lap", lambda _t: False) != last
    assert book._last["best_lap"] == last
    accepted = book.say("best_lap", lambda _t: True)
    assert book._last["best_lap"] == accepted != last


def test_player_queues_the_drawn_version_and_marks_only_when_accepted(book: PhraseBook) -> None:
    """alertas/frases-com-versoes e alertas/cooldown-por-alerta: o feed recebe a versao sorteada."""
    player = AudioPlayer(dry_run=True)
    assert player.enqueue_alert("best_lap")
    first = player._queue.queue[0].text
    assert first in _spoken("best_lap")
    assert book._last["best_lap"] == first
    assert not player.enqueue_alert("best_lap")  # a mesma chave ja esta na fila
    assert book._last["best_lap"] == first
    assert [i.text for i in player._queue.queue] == [first]


def test_player_fills_the_gap_or_falls_back_to_the_catalog_text(book: PhraseBook) -> None:
    """alertas/frases-com-versoes: a lacuna e preenchida, e a frase do momento (`text`) dispensa o sorteio."""
    player = AudioPlayer(dry_run=True)
    assert player.enqueue_alert("fuel_low", fields={"voltas": "três voltas"})
    assert player._queue.queue[0].text in _spoken("fuel_low", voltas="três voltas")
    # sem o dado da lacuna vale a frase inteira do catalogo, e ela nao conta como versao dita
    other = AudioPlayer(dry_run=True)
    last = dict(book._last)
    assert other.enqueue_alert("fuel_low")
    assert other._queue.queue[0].text == FIXED_ALERTS["fuel_low"].text
    assert book._last == last
    explicit = AudioPlayer(dry_run=True)
    assert explicit.enqueue_alert("fuel_critical", text="Frase do momento.")
    assert explicit._queue.queue[0].text == "Frase do momento."
    with pytest.raises(KeyError):
        explicit.enqueue_alert("nao_existe")


def _rejoin(status: str, gap: float | None = None) -> RaceState:
    return RaceState(
        connected=True, is_on_track=True, speed_kph=10.0,
        rejoin_active=status != "inactive", rejoin_status=status, rejoin_gap_sec=gap,
    )


def test_rejoin_phrases_are_drawn_and_never_repeat(book: PhraseBook) -> None:
    """alertas/frases-com-versoes e alertas/rejoin-frases: aguarde, atencao e livre com versoes."""
    radio = _Radio()
    engine = RulesEngine(audio_player=radio, config=RulesConfig(enabled_rules={"rejoin_voice": True}))
    engine.evaluate(_rejoin("inactive"))
    for _ in range(12):
        engine.evaluate(_rejoin("hold", 2.3))
        engine.evaluate(_rejoin("clear"))
        engine.evaluate(_rejoin("inactive"))
        engine.evaluate(_rejoin("caution", 3.1))
        engine.evaluate(_rejoin("inactive"))
    by_key: dict[str, list[str]] = {}
    for key, text in radio.said:
        by_key.setdefault(key, []).append(text)
    assert {k: len(v) for k, v in by_key.items()} == {"rejoin_hold": 12, "rejoin_clear": 12, "rejoin_caution": 12}
    assert set(by_key["rejoin_hold"]) <= set(_spoken("rejoin_hold"))
    assert set(by_key["rejoin_clear"]) <= set(_spoken("rejoin_clear"))
    assert set(by_key["rejoin_caution"]) <= set(_spoken("rejoin_caution", chegada="em 3.1 segundos"))
    for texts in by_key.values():
        assert all(a != b for a, b in zip(texts, texts[1:]))


def test_rejoin_without_gap_says_perto_and_refusal_keeps_the_last(book: PhraseBook) -> None:
    """alertas/rejoin-sem-medida-diz-perto e alertas/frases-com-versoes: fila que recusa nao gasta a versao."""
    radio = _Radio()
    engine = RulesEngine(audio_player=radio, config=RulesConfig(enabled_rules={"rejoin_voice": True}))
    engine.evaluate(_rejoin("inactive"))
    events = engine.evaluate(_rejoin("hold"))
    assert radio.said[0][1] in _spoken("rejoin_hold", chegada="perto")
    assert "em perto" not in radio.said[0][1]
    assert [e.reason for e in events] == ["REJOIN HOLD · tráfego perto"]
    engine.evaluate(_rejoin("inactive"))
    events = engine.evaluate(_rejoin("caution"))
    assert radio.said[1][1] in _spoken("rejoin_caution", chegada="perto")
    assert [e.reason for e in events] == ["REJOIN CAUTION · carro perto"]
    engine.evaluate(_rejoin("inactive"))
    events = engine.evaluate(_rejoin("caution", 3.14))
    assert radio.said[2][1] in _spoken("rejoin_caution", chegada="em 3.1 segundos")
    assert [e.reason for e in events] == ["REJOIN CAUTION · carro em 3.1 segundos"]
    last = dict(book._last)
    radio.accept = False
    engine.evaluate(_rejoin("inactive"))
    engine.evaluate(_rejoin("hold", 1.0))
    assert book._last == last
    silent = RulesEngine(config=RulesConfig(enabled_rules={"rejoin_voice": True}))
    silent.evaluate(_rejoin("inactive"))
    assert [e.alert_id for e in silent.evaluate(_rejoin("hold", 1.0))] == ["rejoin_hold"]
    assert book._last == last


@pytest.mark.parametrize(
    ("key", "fields"),
    [("coach_gain_exit", {"ganho": "0.4", "saida": "142"}), ("coach_gain", {"ganho": "0.4"}),
     ("coach_loss_abs", {"perda": "0.6"}), ("coach_loss_apex", {"perda": "0.6"}),
     ("coach_loss_exit", {"perda": "0.6"}), ("coach_loss", {"perda": "0.6"})],
)
def test_coach_phrases_are_drawn_and_never_repeat(book: PhraseBook, key: str, fields: dict[str, str]) -> None:
    """alertas/frases-com-versoes e telemetria/coach-aviso: no coach conta a ultima sorteada."""
    heard = [lap_mod._coach_phrase(key, **fields) for _ in range(40)]
    assert set(heard) == set(_spoken(key))
    assert all(a != b for a, b in zip(heard, heard[1:]))
    assert all(fields[name] in text for text in heard for name in fields)


def test_critical_keywords_cover_exactly_the_critical_phrases() -> None:
    """alertas/critico-abre-com-palavra-chave: todo critico tem palavra-chave, e so eles."""
    critical = {a.alert_id for a in FIXED_ALERTS.values() if a.priority == AlertPriority.CRITICAL} | {"rejoin_hold"}
    assert set(CRITICAL_KEYWORDS) == critical
    assert CRITICAL_MAX_WORDS == 8


@pytest.mark.parametrize("key", sorted(CRITICAL_KEYWORDS))
def test_critical_versions_open_with_the_keyword_and_stay_short(key: str) -> None:
    """alertas/critico-abre-com-palavra-chave: em todo estilo sorteado, palavra-chave na frente e ate 8 palavras."""
    for style in DRAWN_STYLES:
        for version in PHRASES[key][style]:
            text = version.format(**FIELDS)
            assert text.startswith(CRITICAL_KEYWORDS[key]), text
            assert len(text.split()) <= CRITICAL_MAX_WORDS, text


_OFFENSIVE = re.compile(
    r"\b(merda|porra|caralh\w*|cacete|bosta|put[ao]\w*|fod\w+|droga|desgraç\w+|burr[oa]|idiota|imbecil|otári[oa]|"
    r"trouxa|lerd[oa]|ruim|péssim[oa]|horrível|barbeir\w+|bração|braço duro|pangaré|incompetente|vergonha|"
    r"ridícul[oa]|lixo|inútil|aprende a|de novo\?)",
    re.IGNORECASE,
)


def test_no_version_has_swearing_offense_or_mockery() -> None:
    """alertas/giria-sem-ofensa: nenhuma versao, de nenhum estilo, ofende ou debocha do piloto."""
    texts = [v for key in ALL_KEYS for style in ("serio", *DRAWN_STYLES) for v in phrase_versions(key, style)]
    assert len(texts) > 100
    assert [t for t in texts if _OFFENSIVE.search(t)] == []
    assert _OFFENSIVE.search("Que volta ruim") and _OFFENSIVE.search("Aprende a frear")
    slang = " ".join(texts).lower()
    assert all(term in slang for term in ("senta a bota", "segura a onda", "voltaça"))
    banter = " ".join(v for key in ALL_KEYS for v in PHRASES[key]["resenha"]).lower()
    assert all(term in banter for term in ("pau na máquina", "tá voando baixo"))


def test_partner_is_the_factory_style_and_keeps_the_approved_examples() -> None:
    """alertas/estilo-parceiro-de-fabrica: parceiro de fabrica, com os exemplos aprovados ao pe da letra."""
    assert (DEFAULT_STYLE, PHRASE_BOOK.style, PhraseBook().style) == ("parceiro", "parceiro", "parceiro")
    for key, examples in APPROVED.items():
        assert set(examples) <= set(phrase_versions(key)), key
        assert set(examples) <= set(phrase_versions(key, "parceiro")), key


def test_serious_style_keeps_the_old_single_phrase() -> None:
    """alertas/estilo-parceiro-de-fabrica: "serio" e a frase unica de antes."""
    for key, alert in FIXED_ALERTS.items():
        if key not in ("fuel_low", "energy_low", "auto_fuel_set"):  # levam o dado na frase: voltas e litros
            assert phrase_versions(key, "serio") == (alert.text,), key
    assert _spoken("auto_fuel_set", "serio") == ["Combustível automático no box: 42 litros."]
    assert _spoken("fuel_low", "serio") == ["Atenção, combustível baixo. Menos de duas voltas."]
    assert _spoken("rejoin_clear", "serio") == ["Pista livre, pode retornar com segurança."]
    assert _spoken("coach_loss", "serio") == ["Nessa última curva saiu do seu padrão, perdeu 0.6 segundos."]
    serious = PhraseBook(style="serio")
    assert {serious.pick("best_lap") for _ in range(5)} == {FIXED_ALERTS["best_lap"].text}


def test_style_without_versions_falls_to_partner_then_serious(monkeypatch: pytest.MonkeyPatch) -> None:
    """alertas/estilo-parceiro-de-fabrica: estilo sem versoes usa o parceiro e, na falta, o serio."""
    assert phrase_versions("best_lap", "estilo-sem-versoes") == phrase_versions("best_lap", "parceiro")
    assert phrase_versions("best_lap", "resenha") == PHRASES["best_lap"]["resenha"] != phrase_versions("best_lap", "parceiro")
    monkeypatch.setitem(PHRASES, "best_lap", {"resenha": ("Voou!",)})
    assert phrase_versions("best_lap", "resenha") == ("Voou!",)
    assert phrase_versions("best_lap", "parceiro") == (FIXED_ALERTS["best_lap"].text,)
    monkeypatch.setitem(PHRASES, "rejoin_clear", {"serio": ("Pista livre.",)})
    assert phrase_versions("rejoin_clear", "resenha") == ("Pista livre.",)
    with pytest.raises(KeyError):
        phrase_versions("fala_que_nao_existe")


def test_cached_wav_only_plays_without_a_configured_voice(book: PhraseBook, tmp_path: Path) -> None:
    """alertas/versao-sorteada-sintetizada-na-hora: com voz, sintese da versao sorteada; sem voz, o .wav."""
    (tmp_path / "voz").mkdir()
    (tmp_path / "voz" / "fuel_critical.wav").write_bytes(b"x")
    player = AudioPlayer(cache_dir=tmp_path, tts_client=_Voice(), dry_run=True)
    assert player.enqueue_alert("fuel_critical")
    item = player._queue.queue[0]
    assert item.kind == "tts_stream"
    assert item.text in _spoken("fuel_critical")
    assert book._last["fuel_critical"] == item.text

    mute = AudioPlayer(cache_dir=tmp_path, tts_client=_Voice(), dry_run=True)
    mute.tts_client.is_configured = False
    before = dict(book._last)
    assert mute.enqueue_alert("fuel_critical")
    assert (mute._queue.queue[0].kind, mute._queue.queue[0].text) == ("wav", FIXED_ALERTS["fuel_critical"].text)
    assert book._last == before


# alertas/combustivel-baixo-diz-a-autonomia
def test_low_fuel_version_from_the_rules_says_the_current_range(book: PhraseBook) -> None:
    player = AudioPlayer(dry_run=True)
    engine = RulesEngine(audio_player=player, config=RulesConfig(enabled_rules={"fuel_low": True}))
    state = RaceState(connected=True, is_on_track=True, session_type="Practice", speed_kph=180.0)
    state.incidents.track_surface = TrackSurface.ON_TRACK
    state.fuel.level_l, state.fuel.avg_per_lap_l, state.fuel.laps_remaining = 60.0, 3.0, 20.0
    engine.evaluate(state)
    state.fuel.level_l, state.fuel.laps_remaining = 7.2, 2.4
    engine.evaluate(state)
    engine.evaluate(state)
    said = [i.text for i in player._queue.queue if i.key == "fuel_low"]
    assert len(said) == 1
    assert said[0] in _spoken("fuel_low", voltas="três voltas")
    assert "menos de três voltas" in said[0].lower()
