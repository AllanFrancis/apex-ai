"""Alertas falados por jogo: o do iRacing nunca fala no LMU, o do LMU nunca fala no iRacing, e cada um tem prova.

Nenhum teste abre o jogo: os estados sao montados a mao, pelas estruturas do leitor ou pelo simulado do LMU.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
import json
from pathlib import Path
from typing import Any

import pytest

from src.ai.slang import slang_alert_options
from src.audio.alerts import CRITICAL_KEYWORDS, CRITICAL_MAX_WORDS, FIXED_ALERTS, PHRASE_BOOK, PHRASES, player_first_name
from src.main import RaceEngineerApp, rules_config_of
from src.rules.alert_catalog import ALERT_CATALOG, CHATTER_LEVELS, chatter_speaks, public_alert_catalog, rule_exists
from src.rules.engine import DEFAULT_ENABLED_RULES, RulesConfig, RulesEngine
from src.settings_store import SettingsStore
from src.telemetry.game import IRACING, LMU
from src.telemetry.lmu_mock import LMUMockClient
from src.telemetry.monitor import load_settings
from src.telemetry.state import EnergyState, RaceState, TrackLimitsState, TrackSurface
from src.ui import radio_feed
from tests.lmu_frames import FakeGame, frame, move, player

ROOT = Path(__file__).resolve().parents[1]
DEFAULTS = ROOT / "config" / "settings.default.yaml"
ONLY_IRACING = {"incident_warning", "incident_near_limit", "white_flag", "black_flag"}
ONLY_LMU = {"energy_low", "energy_critical", "full_course_yellow", "penalty_pending", "track_limits"}
FCY = {"full_course_yellow", "fcy_pits_closed", "fcy_pits_open", "fcy_last_lap", "fcy_resume"}


class _Audio:
    def __init__(self) -> None:
        self.said: list[tuple[str, dict[str, str] | None]] = []

    def enqueue_alert(self, alert_id: str, fields: dict[str, str] | None = None) -> bool:
        self.said.append((alert_id, fields))
        return True

    def enqueue_tts(self, *_args: Any, **_kwargs: Any) -> bool:
        return True


def _state(game: str = LMU, *, fuel: float = 20.0, energy: float | None = None, **over: Any) -> RaceState:
    """Carro andando na pista, em corrida com 30 voltas pela frente."""
    state = RaceState(connected=True, is_on_track=True, session_type="Race", session_laps_remain=30, speed_kph=180.0)
    state.game = game
    state.incidents.track_surface = TrackSurface.ON_TRACK
    state.fuel.level_l, state.fuel.avg_per_lap_l, state.fuel.laps_remaining = fuel * 3.0, 3.0, fuel
    if energy is not None:
        state.energy = EnergyState(energy * 8.0, 8.0, energy)
    for name, value in over.items():
        setattr(state, name, value)
    return state


def _engine(first: RaceState, config: RulesConfig | None = None, **rules: bool) -> tuple[RulesEngine, _Audio]:
    audio: Any = _Audio()
    config = config or RulesConfig(enabled_rules={**{r: True for r in DEFAULT_ENABLED_RULES}, **rules})
    engine = RulesEngine(config, audio_player=audio)
    assert engine.evaluate(first) == []
    return engine, audio


def _ids(engine: RulesEngine, state: RaceState) -> list[str]:
    return [e.alert_id for e in engine.evaluate(state)]


# --- alertas/cada-aviso-no-seu-jogo


def test_catalogo_diz_em_que_jogo_cada_aviso_existe() -> None:
    """alertas/cada-aviso-no-seu-jogo; alertas/catalogo-unico"""
    by_game = {g: {r for r in ALERT_CATALOG if rule_exists(r, g)} for g in (IRACING, LMU)}
    assert by_game[IRACING] - by_game[LMU] == ONLY_IRACING and by_game[LMU] - by_game[IRACING] == ONLY_LMU
    assert len(by_game[IRACING]) == 18 and by_game[IRACING] | by_game[LMU] == set(ALERT_CATALOG)
    public = {r["id"]: r for g in public_alert_catalog()["groups"] for r in g["rules"]}
    for rule_id, rule in public.items():
        assert rule["games"] == [g for g in (IRACING, LMU) if rule_id in by_game[g]]
        info = ALERT_CATALOG[rule_id]
        assert rule["when_in"] == info.when_in and info.when_for(IRACING) == info.when
        if rule_id in by_game[LMU]:
            assert "iRacing" not in info.when_for(LMU) and "branca" not in info.when_for(LMU)
    json.dumps(public)


def _everything(game: str) -> RaceState:
    """Tudo o que faz algum aviso falar, dos dois jogos, de uma vez."""
    state = _state(game, fuel=5.0, energy=1.2, active_flags=["white", "black", "yellow", "blue", "caution"])
    state.timing.laps_completed = 3
    state.incidents.my_incident_count, state.incidents.incident_limit = 15, 17
    state.fcy, state.track_limits = "pits_closed", TrackLimitsState(4.5, 5.0, 1)
    return state


def test_aviso_de_um_jogo_nunca_sai_no_outro() -> None:
    """alertas/cada-aviso-no-seu-jogo: nem evento nem fala, com todas as chaves ligadas."""
    for game, others in ((IRACING, ONLY_LMU | FCY), (LMU, ONLY_IRACING)):
        engine, audio = _engine(_state(game))
        ids = _ids(engine, _everything(game))
        assert not others & set(ids) and [i for i, _f in audio.said] == ids
        own = {"incident_near_limit", "white_flag", "black_flag"} if game == IRACING else {
            "energy_critical", "full_course_yellow", "fcy_pits_closed", "penalty_pending"}
        assert own <= set(ids) and {"yellow_flag", "blue_flag"} <= set(ids)


def test_ordem_e_textos_do_iracing_seguem_iguais() -> None:
    """alertas/cada-aviso-no-seu-jogo: o iRacing nao muda, e ignora energia, amarela geral e limites que venham no estado."""
    engine, _audio = _engine(_state(IRACING))
    events = engine.evaluate(_everything(IRACING))
    assert [(e.alert_id, e.reason) for e in events] == [
        ("incident_near_limit", "Incidentes: 15/17x"),
        ("yellow_flag", "Bandeira amarela na pista"),
        ("blue_flag", "Bandeira azul ativa"),
        ("white_flag", "Bandeira branca (ultima volta)"),
        ("black_flag", "Bandeira preta recebida"),
    ]
    low = _state(IRACING, fuel=1.2)
    assert [(e.alert_id, e.reason) for e in engine.evaluate(low)] == [("fuel_critical", "Autonomia critica: 1.20 voltas")]


def test_configuracoes_de_cada_jogo_so_tem_os_avisos_dele() -> None:
    """alertas/cada-aviso-no-seu-jogo; alertas/liga-desliga-por-regra: arquivo plano antigo vira dois grupos."""
    rules = {r: False for r in ONLY_IRACING} | {"fuel_low": False, "minha_regra": True}
    store = SettingsStore.from_raw({"alerts": {"rules": dict(rules)}, "auto_fuel": {"enabled": True}})
    assert store.doc["iracing"]["alerts"]["rules"] == rules
    assert store.doc["lmu"]["alerts"]["rules"] == {"fuel_low": False, "minha_regra": True}
    assert store.doc["lmu"]["auto_fuel"] == {"enabled": False}


@pytest.fixture
def make_app(tmp_path: Path) -> Iterator[Callable[[str], RaceEngineerApp]]:
    apps: list[RaceEngineerApp] = []

    def build(game: str) -> RaceEngineerApp:
        apps.append(RaceEngineerApp(
            load_settings(DEFAULTS, game), config_path=tmp_path / f"{game}.yaml", env_path=tmp_path / ".env",
            mode="mock", game=game, dry_run_audio=True, enable_voice=False,
        ))
        return apps[-1]

    yield build
    for app in apps:
        app.stop()


def test_telas_de_configuracao_so_mostram_os_avisos_do_jogo(
    make_app: Callable[[str], RaceEngineerApp], monkeypatch: pytest.MonkeyPatch
) -> None:
    """alertas/cada-aviso-no-seu-jogo; interface/antiga-alertas-do-catalogo: a nova filtra pelas chaves, a antiga pelo jogo."""
    from PySide6.QtWidgets import QApplication

    from src.audio.player import AudioPlayer
    from src.audio.voice_listener import WakeWordVoiceListener
    from src.ui.desktop.settings_dialog import SettingsDialog

    _qt = QApplication.instance() or QApplication([])
    monkeypatch.setattr(WakeWordVoiceListener, "list_input_devices", staticmethod(lambda: []))
    monkeypatch.setattr(AudioPlayer, "list_output_devices", staticmethod(lambda: []))
    for game, others in ((IRACING, ONLY_LMU), (LMU, ONLY_IRACING)):
        app = make_app(game)
        expected = {r for r in ALERT_CATALOG if rule_exists(r, game)}
        for asked in (IRACING, LMU):
            served = set(app.get_public_settings(asked)["alerts"]["rules"])
            assert served == {r for r in ALERT_CATALOG if rule_exists(r, asked)}
        dlg = SettingsDialog(app)
        assert set(dlg._rule_checks) == expected and not others & set(dlg._rule_checks)
        for rule_id, box in dlg._rule_checks.items():
            assert box.toolTip() == ALERT_CATALOG[rule_id].when_for(game)
        dlg.close()


def test_giria_de_incidente_nao_atrapalha_o_lmu(make_app: Callable[[str], RaceEngineerApp]) -> None:
    """alertas/cada-aviso-no-seu-jogo: a giria de fabrica ligada a incidente segue guardada com o LMU ativo."""
    app = make_app(LMU)
    linked = [i for i in app.get_public_settings()["audio"]["engineer_slang"] if i["alert"] == "incident_warning"]
    assert linked and "incident_warning" in PHRASE_BOOK.closers
    options = dict(slang_alert_options())
    assert {"energy_low", "full_course_yellow", "track_limits", "incident_warning"} <= set(options)
    assert not {"energy_critical", "penalty_pending"} & set(options)


# --- alertas/energia-virtual


def test_fala_do_que_acaba_primeiro() -> None:
    """alertas/energia-virtual: energia ou combustivel, um aviso so por faixa."""
    engine, audio = _engine(_state(energy=20.0))
    assert _ids(engine, _state(fuel=2.9, energy=2.4)) == ["energy_low"]
    assert audio.said[-1] == ("energy_low", {"voltas": "três voltas"})
    assert _ids(engine, _state(fuel=2.2, energy=2.3)) == []  # trocou quem limita, a faixa ja foi avisada
    assert _ids(engine, _state(fuel=1.4, energy=1.6)) == ["fuel_critical"]
    assert _ids(engine, _state(fuel=1.3, energy=1.2)) == []
    engine, audio = _engine(_state(energy=20.0))
    assert _ids(engine, _state(fuel=2.4, energy=2.9)) == ["fuel_low"]


def test_os_dois_lados_de_cada_limite_da_energia() -> None:
    """alertas/energia-virtual: 3,0 e 1,5 voltas; rearma acima de 4,0 ou com recarga de mais de 2 pontos."""
    engine, _audio = _engine(_state(energy=20.0))
    assert _ids(engine, _state(energy=3.01)) == [] and _ids(engine, _state(energy=3.0)) == ["energy_low"]
    assert _ids(engine, _state(energy=1.51)) == [] and _ids(engine, _state(energy=1.5)) == ["energy_critical"]
    for peak, again in ((4.0, []), (4.01, ["energy_low"])):  # a autonomia sobe sem recarga quando o consumo cai
        engine, _audio = _engine(_state(energy=20.0))
        assert _ids(engine, _state(energy=2.9)) == ["energy_low"]
        saving = _state(energy=2.9)
        saving.energy = EnergyState(2.9 * 8.0, 2.9 * 8.0 / peak, peak)
        assert _ids(engine, saving) == [] and _ids(engine, _state(energy=2.8)) == again
    engine, _audio = _engine(_state(energy=20.0))
    assert _ids(engine, _state(energy=2.0)) == ["energy_low"]
    assert _ids(engine, _state(energy=2.0 + 2.0 / 8.0)) == []  # subiu 2 pontos
    assert _ids(engine, _state(energy=2.0 + 2.1 / 8.0)) == ["energy_low"]  # subiu mais de 2


def test_limites_da_energia_vem_do_grupo_do_lmu() -> None:
    """alertas/energia-virtual: proprios, separados dos do combustivel."""
    settings = load_settings(DEFAULTS, LMU)
    assert (settings["alerts"]["low_energy_laps_warning"], settings["alerts"]["low_energy_laps_critical"]) == (3.0, 1.5)
    assert "low_energy_laps_warning" not in load_settings(DEFAULTS, IRACING)["alerts"]
    settings["alerts"] |= {"low_energy_laps_warning": 6.0, "low_energy_laps_critical": 2.0}
    engine, _audio = _engine(_state(energy=20.0), rules_config_of(settings))
    assert _ids(engine, _state(fuel=7.0, energy=5.5)) == ["energy_low"]
    assert _ids(engine, _state(fuel=7.0, energy=1.9)) == ["energy_critical"]
    engine, _audio = _engine(_state(energy=20.0), rules_config_of(settings))
    assert _ids(engine, _state(fuel=5.5, energy=7.0)) == []
    fuel_first = RulesConfig(low_fuel_laps_warning=6.0, low_energy_laps_warning=3.0)
    engine, _audio = _engine(_state(fuel=5.6, energy=20.0), fuel_first)
    seen = [_ids(engine, _state(fuel=f, energy=e)) for f, e in ((5.5, 5.6), (5.5, 5.4), (5.3, 5.4))]
    assert seen == [["fuel_low"], [], []]  # trocar quem limita nao rearma o aviso ja dado


def test_energia_que_chega_ao_fim_nao_avisa() -> None:
    """alertas/energia-virtual: folga de 0,15 volta, so em corrida; o aviso nao e gasto."""
    engine, _audio = _engine(_state(energy=20.0))
    assert _ids(engine, _state(energy=2.2, session_laps_remain=2)) == []
    assert _ids(engine, _state(energy=2.1, session_laps_remain=2)) == ["energy_low"]
    engine, _audio = _engine(_state(energy=20.0))
    assert _ids(engine, _state(energy=2.2, session_laps_remain=2, session_type="Practice")) == ["energy_low"]


def test_energia_desligada_ou_sem_energia_vale_o_combustivel() -> None:
    """alertas/energia-virtual: chaves desligadas, carro sem energia e energia ainda sem media."""
    engine, _audio = _engine(_state(energy=20.0), energy_low=False, energy_critical=False)
    assert _ids(engine, _state(fuel=2.5, energy=1.0)) == ["fuel_low"]
    engine, _audio = _engine(_state(energy=20.0), energy_critical=False)
    assert _ids(engine, _state(energy=1.0)) == ["energy_low"]
    engine, _audio = _engine(_state())
    assert _ids(engine, _state(fuel=2.5)) == ["fuel_low"]
    engine, _audio = _engine(_state())
    assert _ids(engine, _state(fuel=2.5, energy=None)) == ["fuel_low"]
    no_average = _state(fuel=1.0)
    no_average.energy = EnergyState(3.0)
    assert _ids(engine, no_average) == ["fuel_critical"]


# --- alertas/amarela-geral


def test_cada_etapa_da_amarela_geral_fala_uma_vez() -> None:
    """alertas/amarela-geral: entrada, box fechado, box aberto, ultima volta e verde; a volta do lider cala."""
    engine, _audio = _engine(_state(fcy="none"))
    spoken = []
    for stage in ("pending", "pending", "pits_closed", "pits_closed", "pit_lead_lap", "pits_open", "last_lap", "resume", "none"):
        spoken.append(_ids(engine, _state(fcy=stage, active_flags=["caution"])))
    assert spoken == [
        ["full_course_yellow"], [], ["fcy_pits_closed"], [], [], ["fcy_pits_open"], ["fcy_last_lap"], ["fcy_resume"], [],
    ]


def test_amarela_geral_sem_detalhe_e_sem_retomada() -> None:
    """alertas/amarela-geral: o jogo pode ir direto da amarela para a verde."""
    engine, _audio = _engine(_state(fcy="none"))
    assert _ids(engine, _state(fcy="active")) == ["full_course_yellow"]
    assert _ids(engine, _state(fcy="none")) == ["fcy_resume"]
    assert _ids(engine, _state(fcy="pits_closed")) == ["full_course_yellow", "fcy_pits_closed"]  # pulou a entrada
    assert _ids(engine, _state(fcy="race_halt")) == [] and _ids(engine, _state(fcy="resume")) == ["fcy_resume"]
    assert [_ids(engine, _state(fcy=s)) for s in ("active", "none", "race_halt", "none")] == [[]] * 4


def test_verde_que_o_piloto_nao_viu_nao_e_anunciada() -> None:
    """alertas/amarela-geral: fora do carro na retomada, ou corrida reiniciada no meio da amarela."""
    engine, _audio = _engine(_state(fcy="none"))
    assert _ids(engine, _state(fcy="pits_closed")) != []
    assert _ids(engine, _state(fcy="none", is_on_track=False)) == [] and _ids(engine, _state(fcy="none")) == []
    assert _ids(engine, _state(fcy="active")) == ["full_course_yellow"]
    assert _ids(engine, _state(fcy="none", session_state=1)) == [] and _ids(engine, _state(fcy="none")) == []


def test_amarela_geral_parado_no_box_e_fora_do_carro() -> None:
    """alertas/amarela-geral: vale parado e no box; fora do carro espera o piloto voltar."""
    engine, _audio = _engine(_state(fcy="none"))
    stopped = _state(fcy="pits_closed", speed_kph=0.0)
    stopped.pit.on_pit_road = stopped.pit.in_pit_stall = True
    assert _ids(engine, stopped) == ["full_course_yellow", "fcy_pits_closed"]
    assert _ids(engine, _state(fcy="pits_open", is_on_track=False)) == []
    assert _ids(engine, _state(fcy="pits_open")) == ["fcy_pits_open"]
    engine, _audio = _engine(_state(fcy="pits_open"))  # ja valia na primeira leitura
    assert _ids(engine, _state(fcy="pits_open")) == []
    done = _state(fcy="none", active_flags=["checkered"])
    assert _ids(engine, done) == [] and _ids(engine, _state(fcy="none")) == []


def test_uma_chave_cala_todas_as_etapas_e_devolve_a_amarela_comum() -> None:
    """alertas/amarela-geral; alertas/bandeiras-so-pilotando: a geral so conta como amarela com o aviso dela desligado."""
    engine, _audio = _engine(_state(fcy="none"), full_course_yellow=False)
    assert _ids(engine, _state(fcy="pending", active_flags=["caution"])) == ["yellow_flag"]
    assert [_ids(engine, _state(fcy=s, active_flags=["caution"])) for s in ("pits_open", "last_lap", "resume")] == [[]] * 3
    engine, _audio = _engine(_state(IRACING))
    assert _ids(engine, _state(IRACING, active_flags=["caution"])) == ["yellow_flag"]


def test_amarela_local_no_lmu() -> None:
    """alertas/bandeiras-so-pilotando: a de setor fala como a do iRacing, tambem depois de uma geral."""
    engine, _audio = _engine(_state(fcy="none"))
    assert _ids(engine, _state(fcy="none", active_flags=["yellow"], speed_kph=24.0)) == []
    engine, _audio = _engine(_state(fcy="active", active_flags=["caution"]))
    assert _ids(engine, _state(fcy="none", active_flags=["yellow"])) == ["fcy_resume", "yellow_flag"]
    in_pit = _state(active_flags=["yellow"])
    in_pit.pit.on_pit_road = in_pit.pit.pit_limiter_on = True
    engine, _audio = _engine(_state())
    assert _ids(engine, in_pit) == [] and _ids(engine, _state(active_flags=["yellow"])) == ["yellow_flag"]


def test_bandeiras_do_leitor_do_lmu_ate_o_aviso() -> None:
    """alertas/amarela-geral; alertas/silencio-apos-bandeirada: do quadro do jogo ao evento; a pausa nao encerra a amarela."""
    data = frame()
    game = FakeGame(data)
    client = game.client()
    info, (own, _tel) = data.scoring.scoringInfo, player(data)
    engine, _audio = _engine(client.read_state())

    def step(**fields: Any) -> list[str]:
        for name, value in fields.items():
            setattr(info, name, value)
        move(data, 0.5)
        game.now += 0.5
        return _ids(engine, client.read_state())

    info.mSectorFlag[:] = [11, 1, 11]
    assert step() == ["yellow_flag"]
    info.mSectorFlag[:] = [11, 11, 11]
    assert step(mGamePhase=6, mYellowFlagState=2) == ["full_course_yellow", "fcy_pits_closed"]
    info.mSectorFlag[:] = [11, 1, 11]  # com um setor tambem em amarelo, a pausa nao troca a geral pela local
    assert step(mGamePhase=9, mYellowFlagState=0) == []
    info.mSectorFlag[:] = [11, 11, 11]
    assert step(mGamePhase=6, mYellowFlagState=4) == ["fcy_pits_open"]
    assert step(mYellowFlagState=5) == ["fcy_last_lap"]
    assert step(mGamePhase=5, mYellowFlagState=0) == ["fcy_resume"]
    own.mFlag = 6
    assert step() == ["blue_flag"]
    own.mNumPenalties = 1
    assert step(mGamePhase=8) == []  # bandeirada: nem critico fala


# --- alertas/limites-de-pista-e-punicao


def test_limites_de_pista_perto_da_punicao() -> None:
    """alertas/limites-de-pista-e-punicao: a cada subida com 1 ponto ou menos de folga."""
    def at(points: float, total: float | None = 5.0, penalties: int = 0) -> RaceState:
        return _state(track_limits=TrackLimitsState(points, total, penalties))

    engine, _audio = _engine(at(0.0))
    assert _ids(engine, at(3.75)) == [] and _ids(engine, at(4.0)) == ["track_limits"]
    assert _ids(engine, at(4.0)) == [] and _ids(engine, at(4.5)) == ["track_limits"]
    assert _ids(engine, at(0.0, penalties=1)) == ["penalty_pending"]
    assert _ids(engine, at(0.0, penalties=1)) == [] and _ids(engine, at(0.0, penalties=0)) == []
    assert _ids(engine, at(0.0, penalties=2)) == ["penalty_pending"]
    assert _ids(engine, at(9.0, None, 2)) == []  # sem saber quantos pontos dao punicao
    engine, _audio = _engine(at(4.0))
    assert _ids(engine, at(5.0, penalties=1)) == ["penalty_pending"]  # a punicao ja diz tudo
    engine, _audio = _engine(at(4.5, penalties=1))
    assert _ids(engine, at(4.5, penalties=1)) == [] and _ids(engine, _state()) == []


def test_punicao_recebida_fora_do_carro_espera_o_piloto() -> None:
    """alertas/limites-de-pista-e-punicao: vale com o piloto no carro, mesmo parado."""
    engine, _audio = _engine(_state(track_limits=TrackLimitsState()))
    given = TrackLimitsState(0.0, 5.0, 1)
    assert _ids(engine, _state(track_limits=given, is_on_track=False)) == []
    assert _ids(engine, _state(track_limits=given, speed_kph=0.0)) == ["penalty_pending"]


def test_pontos_antigos_nao_avisam_ao_entrar_no_carro() -> None:
    """alertas/limites-de-pista-e-punicao: a primeira leitura no carro so serve de base."""
    engine, _audio = _engine(_state(is_on_track=False))
    assert _ids(engine, _state(track_limits=TrackLimitsState(4.0, 5.0))) == []
    assert _ids(engine, _state(track_limits=TrackLimitsState(4.5, 5.0))) == ["track_limits"]


# --- alertas/limitador-de-box


def _pit(speed: float, *, limiter: bool = False, stall: bool = False, game: str = LMU, limit: float | None = None) -> RaceState:
    state = _state(game, speed_kph=speed)
    state.pit.on_pit_road, state.pit.pit_limiter_on, state.pit.in_pit_stall = True, limiter, stall
    state.pit.pit_speed_limit_kph = limit
    return state


def test_limitador_no_lmu_nao_compara_com_limite() -> None:
    """alertas/limitador-de-box: a 10 km/h ou mais com ele desligado, uma vez por passagem e de novo ao sair da vaga."""
    engine, _audio = _engine(_state())
    assert _ids(engine, _pit(9.9)) == [] and _ids(engine, _pit(10.0)) == ["pit_limiter_off"]
    assert _ids(engine, _pit(60.0)) == [] and _ids(engine, _pit(0.0, stall=True)) == []
    assert _ids(engine, _pit(20.0)) == ["pit_limiter_off"]
    assert _ids(engine, _state()) == [] and _ids(engine, _pit(50.0)) == ["pit_limiter_off"]


def test_quem_ligou_o_limitador_nao_ouve_na_saida() -> None:
    """alertas/limitador-de-box: no LMU, desligar na linha de saida e o normal."""
    engine, _audio = _engine(_state())
    assert _ids(engine, _pit(60.0, limiter=True)) == [] and _ids(engine, _pit(62.0)) == []
    assert _ids(engine, _state()) == [] and _ids(engine, _pit(60.0)) == ["pit_limiter_off"]


def test_limitador_no_iracing_continua_pelo_limite() -> None:
    """alertas/limitador-de-box: mais de 2 km/h acima, e nada sem limite conhecido; religar e desligar rearma."""
    engine, _audio = _engine(_state(IRACING))
    assert _ids(engine, _pit(200.0, game=IRACING)) == []
    assert _ids(engine, _pit(62.0, game=IRACING, limit=60.0)) == []
    assert _ids(engine, _pit(62.1, game=IRACING, limit=60.0)) == ["pit_limiter_off"]
    assert _ids(engine, _pit(70.0, game=IRACING, limit=60.0, limiter=True)) == []
    assert _ids(engine, _pit(70.0, game=IRACING, limit=60.0)) == ["pit_limiter_off"]


# --- alertas/desgaste-estimado


def test_desgaste_medido_no_lmu_e_estimado_no_iracing() -> None:
    """alertas/desgaste-estimado: a roda mais gasta; 70% e 40% nos dois lados."""
    def worn(game: str, worst: float | None) -> Any:
        state = _state(game)
        state.pit.stint_laps, state.weather.track_temp_c = 12, 40.0
        for corner, wear in zip((state.tires.fl, state.tires.fr, state.tires.rl, state.tires.rr), (95.0, worst, 96.0, 97.0)):
            corner.live_wear_pct = wear if worst is not None else None
        return RulesEngine.estimate_stint_status(state)

    for worst, level in ((70.0, "baixo"), (69.9, "moderado"), (40.0, "moderado"), (39.9, "alto")):
        got = worn(LMU, worst)
        assert (got.wear_level, got.estimated_wear_pct, got.measured, got.stint_laps) == (level, round(worst), True, 12)
    before = worn(IRACING, None)
    assert (before.wear_level, before.estimated_wear_pct, before.measured) == ("moderado", 59, False)
    assert worn(IRACING, 20.0) == before and worn(LMU, None) == before


# --- frases, prioridades e Direcao de Prova


def test_avisos_criticos_novos_abrem_com_a_palavra_chave() -> None:
    """alertas/critico-abre-com-palavra-chave; alertas/frases-com-versoes"""
    assert CRITICAL_KEYWORDS["energy_critical"] == ("Box", "Energia") and CRITICAL_KEYWORDS["penalty_pending"] == ("Punição",)
    for key in ONLY_LMU | FCY:
        for style in ("parceiro", "resenha"):
            versions = PHRASES[key][style]
            assert 3 <= len(versions) <= 4 and len(set(versions)) == len(versions), key
            if key in CRITICAL_KEYWORDS:
                assert all(v.startswith(CRITICAL_KEYWORDS[key]) and len(v.split()) <= CRITICAL_MAX_WORDS for v in versions)


def test_energia_e_amarela_geral_sobrevivem_a_interrupcao() -> None:
    """alertas/interrupcao-pelo-piloto: nao disparam de novo, entao esperam o piloto terminar."""
    assert FIXED_ALERTS["energy_low"].one_shot and FIXED_ALERTS["full_course_yellow"].one_shot
    assert not any(FIXED_ALERTS[k].one_shot for k in FCY - {"full_course_yellow"})


def test_nivel_pouco_fala_os_avisos_do_lmu() -> None:
    """alertas/nivel-de-falacao: todos os novos sao altos ou criticos, e o texto do nivel os cita."""
    assert all(chatter_speaks("pouco", FIXED_ALERTS[k].priority) for k in ONLY_LMU | FCY)
    effect = CHATTER_LEVELS["pouco"].effect
    assert all(word in effect for word in ("energia", "amarela geral", "de pista", "punição", "branca e preta"))


def test_direcao_de_prova_registra_amarela_geral_limites_e_punicao(make_app: Callable[[str], RaceEngineerApp]) -> None:
    """interface/direcao-de-prova-so-bandeira-e-penalidade: energia e combustivel ficam fora dela."""
    app = make_app(LMU)
    app.rules.reset()
    app._rules_stage(_state(fcy="none"))
    app._rules_stage(_state(energy=1.2, fcy="pits_closed", track_limits=TrackLimitsState(0.0, 5.0, 1)))
    app._rules_stage(_state(energy=1.2, fcy="pits_closed", track_limits=TrackLimitsState(4.5, 5.0, 1)))
    texts = [item["text"] for item in app.get_race_control_log()]
    assert {"AMARELA GERAL: BOX FECHADO", "LIMITES DE PISTA: 4.5 DE 5 PONTOS", "PUNIÇÃO A CUMPRIR (1)"} <= set(texts)
    assert not [t for t in texts if "ENERGIA" in t]
    assert radio_feed.is_race_control_alert("incident_warning") and not radio_feed.is_race_control_alert("energy_low")


# --- alertas/nome-do-piloto e alertas/rival-no-box


def test_nome_e_o_de_quem_esta_ao_volante() -> None:
    """alertas/nome-do-piloto: com troca de piloto no LMU, o nome muda com o carro."""
    data = frame()
    client = FakeGame(data).client()
    player(data)[0].mDriverName = b"Ana Souza"
    assert player_first_name(client.read_state()) == "Ana"
    player(data)[0].mDriverName = b"Beto Lima"
    assert player_first_name(client.read_state()) == "Beto"


def test_rival_que_troca_de_piloto_no_box_avisa_uma_vez() -> None:
    """alertas/rival-no-box: quem identifica o rival e o carro, nao o nome."""
    data = frame()
    game = FakeGame(data)
    client = game.client()
    engine, _audio = _engine(client.read_state())
    ahead = data.scoring.vehScoringInfo[3]
    spoken = []
    for name, in_pits in ((b"Piloto 04", True), (b"Piloto 44", True), (b"Piloto 44", False)):
        ahead.mDriverName, ahead.mInPits = name, in_pits
        move(data, 0.5)
        game.now += 0.5
        spoken.append(_ids(engine, client.read_state()))
    assert spoken == [["rival_ahead_pit"], [], []]


# --- no simulado do LMU


def test_avisos_novos_disparam_no_simulado() -> None:
    """alertas/amarela-geral; alertas/energia-virtual; alertas/limites-de-pista-e-punicao: a corrida simulada passa por todos."""
    client = LMUMockClient(initial_fuel_l=120.0)
    client.connect()
    engine, _audio = _engine(client.read_state())
    heard: list[str] = []
    for lap in range(1, 12):
        for dist in (0.1, 0.25, 0.4, 0.65, 0.9):
            client._current_lap, client._stint_laps, client._lap_dist_pct = lap, lap, dist
            state = client.read_state()
            state.is_on_track, state.incidents.track_surface, state.speed_kph = True, TrackSurface.ON_TRACK, 180.0
            heard += _ids(engine, state)
    assert [h for h in heard if h in FCY] == ["full_course_yellow", "fcy_pits_closed", "fcy_pits_open", "fcy_resume"]
    assert [h for h in heard if h in ("energy_low", "energy_critical")] == ["energy_low", "energy_critical"]
    assert [h for h in heard if h in ("track_limits", "penalty_pending")] == ["track_limits", "penalty_pending"]
    assert not ONLY_IRACING & set(heard)
