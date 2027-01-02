"""Configuracoes organizadas: abas, linguagem de piloto, velocidade unica, alertas com grupo e exemplo,
nivel de falacao e restaurar padrao por secao."""
from __future__ import annotations

import asyncio
import copy
import json
import os
from pathlib import Path
import re
import shutil
import string
import subprocess
from types import SimpleNamespace
from typing import Any, Iterator

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from aiohttp.test_utils import TestClient, TestServer
import pytest
import yaml

from src.audio.alerts import (
    ENGINEER_STYLE_LABELS,
    FIXED_ALERTS,
    PHRASE_BOOK,
    AlertPriority,
    phrase_versions,
)
from src.main import VOICE_TEST_KEY_PREFIX, RaceEngineerApp, _check_settings_patch
from src.rules import alert_catalog
from src.rules.alert_catalog import (
    ALERT_CATALOG,
    ALERT_GROUPS,
    CHATTER_LEVELS,
    DEFAULT_CHATTER,
    chatter_coach_interval,
    chatter_global_cooldown,
    chatter_speaks,
    example_phrase,
    normalize_chatter,
    rule_exists,
    public_alert_catalog,
    public_settings_defaults,
)
from src.rules.engine import DEFAULT_ENABLED_RULES, RulesConfig, RulesEngine
from src.settings_store import SettingsStore
from src.telemetry.monitor import load_settings, read_settings_raw
from src.telemetry.state import RaceState, TrackSurface
from src.ui.web_bridge import _LAN_ADMIN_ROUTES, WebUIBridge

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend" / "src"
DEFAULTS_FILE = ROOT / "config" / "settings.default.yaml"

# Avisos de prioridade normal e baixa: os unicos que o nivel "pouco" cala
QUIET_ON_LOW = {
    "incident_warning", "track_drying", "rival_ahead_pit", "rival_behind_pit", "blue_flag", "abs_heavy",
    "best_lap", "corner_coaching",
}


def _source(rel: str) -> str:
    return (SRC / rel).read_text(encoding="utf-8").replace("\r\n", "\n")


def _ts(expr: str) -> Any:
    """Avalia `expr` com as funcoes puras de `frontend/src/config/settingsSections.ts` em `m`."""
    node = shutil.which("node")
    assert node, "node e necessario para conferir as funcoes puras da interface"
    script = f"import * as m from './frontend/src/config/settingsSections.ts';console.log(JSON.stringify({expr}))"
    out = subprocess.run(
        [node, "--no-warnings", "--input-type=module-typescript", "-e", script],
        capture_output=True, text=True, encoding="utf-8", cwd=ROOT, timeout=30,
    )
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def _js(value: object) -> str:
    return json.dumps(value, ensure_ascii=False)


@pytest.fixture
def app(tmp_path: Path) -> Iterator[RaceEngineerApp]:
    cfg = load_settings(DEFAULTS_FILE)
    cfg["obs"] = {"enabled": False, "port": 14899}
    app = RaceEngineerApp(
        cfg, config_path=tmp_path / "settings.yaml", env_path=tmp_path / ".env", mode="mock", dry_run_audio=True,
        enable_voice=False,
    )
    yield app
    app.stop()


def _run(bridge: WebUIBridge, steps) -> Any:
    async def _go() -> Any:
        async with TestClient(TestServer(bridge._create_aiohttp_app())) as cli:
            return await steps(cli)

    return asyncio.run(_go())


def _spy_tts(app: RaceEngineerApp, monkeypatch, accept: bool = True) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []

    def fake(text: str, **kwargs: Any) -> bool:
        calls.append({"text": text, **kwargs})
        return accept

    monkeypatch.setattr(app.audio, "enqueue_tts", fake)
    return calls


# ------------------------------------------------------------------ alertas/catalogo-unico


def test_catalogo_cobre_toda_regra_com_grupo_descricao_e_exemplo() -> None:
    """alertas/catalogo-unico: as chaves sao as de DEFAULT_ENABLED_RULES e do arquivo de padroes; nada falta."""
    assert set(ALERT_CATALOG) == set(DEFAULT_ENABLED_RULES)
    for game in ("iracing", "lmu"):  # cada grupo do arquivo so tem os avisos do jogo dele
        default = load_settings(DEFAULTS_FILE, game)["alerts"]["rules"]
        assert default == {r: on for r, on in DEFAULT_ENABLED_RULES.items() if rule_exists(r, game)}, game
    assert len(ALERT_CATALOG) == 23
    assert list(ALERT_GROUPS) == ["combustivel", "bandeiras", "clima", "rivais", "pilotagem"]
    for rule_id, info in ALERT_CATALOG.items():
        assert info.rule_id == rule_id and info.group in ALERT_GROUPS, rule_id
        assert info.label.strip() and len(info.when.strip()) >= 20 and info.when.endswith("."), rule_id
        assert isinstance(info.priority, AlertPriority), rule_id
    # todo grupo tem pelo menos uma regra, e cada regra esta em um grupo so
    by_group = {g: [i.rule_id for i in ALERT_CATALOG.values() if i.group == g] for g in ALERT_GROUPS}
    assert all(by_group.values()) and sum(map(len, by_group.values())) == 23
    assert by_group["combustivel"] == ["fuel_low", "fuel_critical", "energy_low", "energy_critical"]
    assert by_group["bandeiras"] == [
        "yellow_flag", "blue_flag", "white_flag", "black_flag", "full_course_yellow", "penalty_pending",
    ]
    assert by_group["clima"] == ["rain_starting", "track_wet", "track_drying"]
    assert by_group["rivais"] == ["rival_ahead_pit", "rival_behind_pit"]


def test_prioridade_do_catalogo_e_a_do_alerta_falado() -> None:
    """alertas/catalogo-unico: a prioridade vem de FIXED_ALERTS; so coach e Rejoin, que nao estao la, a declaram."""
    for rule_id, info in ALERT_CATALOG.items():
        if rule_id in FIXED_ALERTS:
            assert info.fixed_priority is None and info.priority == FIXED_ALERTS[rule_id].priority, rule_id
    outside = {r for r in ALERT_CATALOG if r not in FIXED_ALERTS}
    assert outside == {"corner_coaching", "rejoin_voice"}
    assert ALERT_CATALOG["corner_coaching"].priority == AlertPriority.LOW
    assert ALERT_CATALOG["rejoin_voice"].priority == AlertPriority.CRITICAL


@pytest.mark.parametrize("style", list(ENGINEER_STYLE_LABELS))
def test_exemplo_de_cada_alerta_e_frase_real_e_completa(style: str) -> None:
    """alertas/catalogo-unico: o exemplo e uma versao de PHRASES no estilo, com todas as lacunas preenchidas."""
    for rule_id, info in ALERT_CATALOG.items():
        versions = phrase_versions(info.phrase_key, style)
        for version in versions:
            gaps = {name for _, name, _, _ in string.Formatter().parse(version) if name}
            assert gaps == set(info.example_fields), (rule_id, version)  # nem lacuna sem valor, nem valor sem lacuna
            spoken = example_phrase(rule_id, lambda _key, v=version: v)
            assert spoken == version.format(**info.example_fields) and "{" not in spoken, rule_id
    with pytest.raises(KeyError):
        example_phrase("regra_que_nao_existe", lambda key: key)


def test_telas_nao_tem_lista_propria_de_alertas() -> None:
    """alertas/catalogo-unico: nem a tela React nem a interface antiga repetem rotulo ou grupo de alerta."""
    view, section = _source("views/SettingsView.tsx"), _source("components/AlertsSection.tsx")
    qt = (ROOT / "src/ui/desktop/settings_dialog.py").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert "RULE_LABELS" not in view and "RULE_LABELS" not in section
    for rule_id, info in ALERT_CATALOG.items():
        for text in (view, section):
            assert rule_id not in text and info.label not in text, rule_id
        assert f'"{info.label}"' not in qt and f'"{rule_id}"' not in qt, rule_id
    for group_label in ALERT_GROUPS.values():
        assert f">{group_label}<" not in section and f'"{group_label}' not in qt
    assert "RULE_LABELS: dict[str, str] = {rule_id: info.label for rule_id, info in ALERT_CATALOG.items()}" in qt
    assert "catalog.alerts.groups.filter((group) => group.rules.some((rule) => rule.id in rules)).map((group) => (" in section
    assert "group.rules.filter((rule) => rule.id in rules).map((rule) => {" in section
    assert "{rule.label}" in section and "{rule.when_in?.[game] ?? rule.when}" in section and "{group.label}" in section


def test_catalogo_publico_tem_grupos_regras_e_niveis() -> None:
    """alertas/catalogo-unico: o JSON servido a tela traz os 5 grupos na ordem, as 23 regras e os 3 niveis."""
    public = public_alert_catalog()
    assert [g["label"] for g in public["groups"]] == ["Combustível", "Bandeiras", "Clima", "Rivais", "Pilotagem"]
    rules = [r for g in public["groups"] for r in g["rules"]]
    assert [r["id"] for r in rules] == list(ALERT_CATALOG)
    for rule in rules:
        info = ALERT_CATALOG[rule["id"]]
        assert rule["label"] == info.label and rule["when"] == info.when
        assert rule["quiet_on_low_chatter"] is (rule["id"] in QUIET_ON_LOW), rule["id"]
    assert [l["value"] for l in public["chatter_levels"]] == ["pouco", "normal", "muito"]
    assert [l["label"] for l in public["chatter_levels"]] == ["Pouco", "Normal", "Muito"]
    assert all(l["effect"] for l in public["chatter_levels"]) and public["default_chatter"] == "normal"
    json.dumps(public)  # serializavel como esta


# ------------------------------------------------------------------ alertas/nivel-de-falacao


def test_nivel_de_falacao_de_fabrica_e_normal() -> None:
    """alertas/nivel-de-falacao: "normal" no arquivo de padroes; valor invalido ou ausente vale "normal"."""
    default = load_settings(DEFAULTS_FILE)
    assert default["alerts"]["chatter"] == "normal" == DEFAULT_CHATTER
    assert list(CHATTER_LEVELS) == ["pouco", "normal", "muito"]
    for bad in (None, "", "MUITO", "calado", 2, True, ["muito"], {"x": 1}):
        assert normalize_chatter(bad) == "normal"
    for good in CHATTER_LEVELS:
        assert normalize_chatter(good) == good


def test_nenhum_nivel_cala_critico_ou_alto() -> None:
    """alertas/nivel-de-falacao: critico e alto falam em todos os niveis; "pouco" cala so normal e baixo."""
    for level in CHATTER_LEVELS:
        assert chatter_speaks(level, AlertPriority.CRITICAL) and chatter_speaks(level, AlertPriority.HIGH), level
    assert not chatter_speaks("pouco", AlertPriority.NORMAL) and not chatter_speaks("pouco", AlertPriority.LOW)
    for level in ("normal", "muito"):
        assert chatter_speaks(level, AlertPriority.NORMAL) and chatter_speaks(level, AlertPriority.LOW)
    assert chatter_speaks("nivel-invalido", AlertPriority.LOW)  # invalido vale "normal"
    quiet = {r for r, info in ALERT_CATALOG.items() if not chatter_speaks("pouco", info.priority)}
    assert quiet == QUIET_ON_LOW
    for alert_id, alert in FIXED_ALERTS.items():
        if alert.priority in (AlertPriority.CRITICAL, AlertPriority.HIGH):
            assert chatter_speaks("pouco", alert.priority), alert_id


def test_intervalos_de_cada_nivel() -> None:
    """alertas/nivel-de-falacao: "muito" fala com metade do intervalo global e coach a 60%, nunca abaixo de 10 s."""
    assert chatter_global_cooldown("pouco", 4.0) == 4.0 and chatter_global_cooldown("normal", 4.0) == 4.0
    assert chatter_global_cooldown("muito", 4.0) == 2.0 and chatter_global_cooldown("muito", 0.0) == 0.0
    assert chatter_coach_interval("normal", 50.0) == 50.0 and chatter_coach_interval("pouco", 50.0) == 50.0
    assert chatter_coach_interval("muito", 50.0) == pytest.approx(30.0)
    assert chatter_coach_interval("muito", 16.0) == 10.0  # 9,6 s ficaria abaixo do piso
    assert chatter_coach_interval("muito", 17.0) == pytest.approx(10.2)  # o outro lado do piso


def _state(laps: float = 20.0, *, flags: tuple[str, ...] = (), incidents: int = 0) -> RaceState:
    s = RaceState(connected=True, is_on_track=True, session_type="Race", session_laps_remain=30, speed_kph=180.0)
    s.incidents.track_surface = TrackSurface.ON_TRACK
    s.incidents.my_incident_count = incidents
    s.incidents.incident_limit = 17
    s.timing.laps_completed = 3
    s.fuel.level_l = laps * 3.0
    s.fuel.avg_per_lap_l = 3.0
    s.fuel.laps_remaining = laps
    s.active_flags = list(flags)
    return s


class _Audio:
    def __init__(self) -> None:
        self.alerts: list[str] = []

    def enqueue_alert(self, alert_id: str, fields: dict[str, str] | None = None) -> bool:
        self.alerts.append(alert_id)
        return True


def _engine(level: str) -> tuple[RulesEngine, _Audio]:
    audio = _Audio()
    engine = RulesEngine(RulesConfig(enabled_rules={**DEFAULT_ENABLED_RULES, "white_flag": True}), audio_player=audio)
    engine.set_chatter(level)
    engine.evaluate(_state())
    return engine, audio


def _ids(engine: RulesEngine, state: RaceState) -> list[str]:
    return [e.alert_id for e in engine.evaluate(state)]


def test_pouco_cala_normal_e_baixo_e_deixa_o_essencial() -> None:
    """alertas/nivel-de-falacao: em "pouco" incidente e azul ficam calados; amarela e combustivel falam."""
    engine, audio = _engine("pouco")
    # normal: calados mesmo ligados; o evento segue para a Direcao de Prova, so a voz nao sai
    assert _ids(engine, _state(incidents=2, flags=("blue",))) == ["incident_warning", "blue_flag"]
    assert audio.alerts == []
    assert _ids(engine, _state(incidents=2, flags=("blue", "yellow"))) == ["yellow_flag"]
    assert _ids(engine, _state(2.5, incidents=2, flags=("blue", "yellow"))) == ["fuel_low"]
    assert _ids(engine, _state(1.2, incidents=15, flags=("blue", "yellow", "black"))) == [
        "fuel_critical", "incident_near_limit", "black_flag",
    ]
    assert audio.alerts == ["yellow_flag", "fuel_low", "fuel_critical", "incident_near_limit", "black_flag"]

    for level in ("normal", "muito"):
        engine, audio = _engine(level)
        assert _ids(engine, _state(incidents=2, flags=("blue",))) == ["incident_warning", "blue_flag"], level
        assert audio.alerts == ["incident_warning", "blue_flag"]


def test_pouco_nao_tira_a_bandeira_da_direcao_de_prova(app: RaceEngineerApp, monkeypatch) -> None:
    """alertas/nivel-de-falacao e interface/direcao-de-prova-so-bandeira-e-penalidade: calar a voz nao apaga o registro."""
    spoken: list[str] = []
    monkeypatch.setattr(app.audio, "enqueue_alert", lambda alert_id, fields=None: spoken.append(alert_id) or True)
    app.apply_settings_update({"alerts": {"chatter": "pouco"}, "_silent": True})
    app.rules.reset()
    app.rules.evaluate(_state())
    app._rules_stage(_state(flags=("blue", "yellow")))
    logged = " ".join(entry["text"] for entry in app.get_race_control_log()).upper()
    assert "AZUL" in logged and "AMARELA" in logged
    assert spoken == ["yellow_flag"]


def test_nivel_nao_liga_regra_desligada() -> None:
    """alertas/nivel-de-falacao e alertas/liga-desliga-por-regra: "muito" nao fala o que esta desligado."""
    audio = _Audio()
    engine = RulesEngine(RulesConfig(enabled_rules={**DEFAULT_ENABLED_RULES, "blue_flag": False}), audio_player=audio)
    engine.set_chatter("muito")
    engine.evaluate(_state())
    assert _ids(engine, _state(flags=("blue",))) == [] and audio.alerts == []


def test_subir_o_nivel_nao_traz_o_aviso_que_ja_passou() -> None:
    """alertas/nivel-de-falacao: armadilha regra-desligada-gasta-o-disparo, o aviso calado gasta o disparo."""
    engine, audio = _engine("pouco")
    assert _ids(engine, _state(incidents=2, flags=("blue",))) == ["incident_warning", "blue_flag"]
    assert audio.alerts == []  # calados: o disparo foi gasto sem fala
    engine.set_chatter("normal")
    assert _ids(engine, _state(incidents=2, flags=("blue",))) == []  # mesma situacao: nada volta
    assert _ids(engine, _state(incidents=3, flags=("blue",))) == ["incident_warning"]  # evento novo fala
    assert audio.alerts == ["incident_warning"]
    assert engine.set_chatter("qualquer") == "normal" and engine.chatter == "normal"


def test_app_aplica_o_nivel_na_hora_e_grava(app: RaceEngineerApp) -> None:
    """alertas/nivel-de-falacao e interface/config-ao-vivo: vale ao salvar, muda os intervalos e vai para o arquivo."""
    assert app.rules.chatter == "normal" and app.get_public_settings()["alerts"]["chatter"] == "normal"
    assert app.audio.global_cooldown_sec == 4.0 and app.lap_analyzer.min_callout_interval_sec == 50.0

    out = app.apply_settings_update({"alerts": {"chatter": "muito"}, "_silent": True})
    assert out["alerts"]["chatter"] == "muito" and app.rules.chatter == "muito"
    assert app.audio.global_cooldown_sec == 2.0
    assert app.lap_analyzer.min_callout_interval_sec == pytest.approx(30.0)
    assert load_settings(app.config_path)["alerts"]["chatter"] == "muito"

    app.apply_settings_update({"alerts": {"chatter": "pouco"}, "_silent": True})
    assert app.audio.global_cooldown_sec == 4.0 and app.lap_analyzer.min_callout_interval_sec == 50.0
    assert not app.rules.speaks(AlertPriority.LOW) and app.rules.speaks(AlertPriority.HIGH)

    # salvar outra coisa nao mexe no nivel nem nas regras
    rules_before = dict(app.rules.config.enabled_rules)
    app.apply_settings_update({"audio": {"volume": 55}, "alerts": {"rules": {"best_lap": True}}, "_silent": True})
    saved = load_settings(app.config_path)
    assert saved["alerts"]["chatter"] == "pouco" and app.rules.chatter == "pouco"
    assert app.rules.config.enabled_rules == {**rules_before, "best_lap": True}


@pytest.mark.parametrize("bad", ["", "MUITO", "calado", None, 1, True, ["muito"]])
def test_nivel_invalido_e_recusado_sem_aplicar_nada(app: RaceEngineerApp, bad: object) -> None:
    """alertas/nivel-de-falacao e interface/entrada-com-tipo-errado: recusa antes de aplicar qualquer parte."""
    with pytest.raises(ValueError, match="alerts.chatter"):
        _check_settings_patch({"alerts": {"chatter": bad}})
    with pytest.raises(ValueError):
        app.apply_settings_update({"audio": {"volume": 12}, "alerts": {"chatter": bad, "rules": {"best_lap": True}}})
    assert app.rules.chatter == "normal" and app.audio.volume_pct == 100
    assert app.rules.is_rule_enabled("best_lap") is False and not app.config_path.exists()


def test_nivel_invalido_no_arquivo_vale_normal(tmp_path: Path) -> None:
    """alertas/nivel-de-falacao: arquivo editado a mao com nivel invalido, ou sem a chave, abre em "normal"."""
    for value in ("gritando", None):
        cfg = load_settings(DEFAULTS_FILE)
        cfg["obs"] = {"enabled": False, "port": 14899}
        if value is None:
            del cfg["alerts"]["chatter"]
        else:
            cfg["alerts"]["chatter"] = value
        app = RaceEngineerApp(
            cfg, config_path=tmp_path / "s.yaml", env_path=tmp_path / ".env", mode="mock", dry_run_audio=True,
            enable_voice=False,
        )
        try:
            assert app.rules.chatter == "normal" and app.audio.global_cooldown_sec == 4.0
        finally:
            app.stop()


def test_pouco_cala_o_coach_de_curvas(app: RaceEngineerApp, monkeypatch) -> None:
    """alertas/nivel-de-falacao: a dica de curva (prioridade baixa) nao entra na fila em "pouco"."""
    calls = _spy_tts(app, monkeypatch)
    callout = SimpleNamespace(message="Perdeu 0.5 segundos na saída.", corner_id=4, timestamp_sec=10.0)
    monkeypatch.setattr(app.lap_analyzer, "record_frame", lambda _state, suppress_callout=False: callout)
    app._coach_stage(app.latest_state)
    assert [c["text"] for c in calls] == [callout.message] and calls[0]["priority"] == AlertPriority.LOW
    app.apply_settings_update({"alerts": {"chatter": "pouco"}, "_silent": True})
    app._coach_stage(app.latest_state)
    assert len(calls) == 1
    app.apply_settings_update({"alerts": {"chatter": "muito"}, "_silent": True})
    app._coach_stage(app.latest_state)
    assert len(calls) == 2


# ------------------------------------------------------------------ interface/alerta-com-quando-e-ouvir


def test_ouvir_toca_frase_real_no_estilo_fora_do_feed(app: RaceEngineerApp, monkeypatch) -> None:
    """interface/alerta-com-quando-e-ouvir: versao real de PHRASES no estilo escolhido, pela fila, com chave de teste."""
    calls = _spy_tts(app, monkeypatch)
    records: list[Any] = []
    monkeypatch.setattr(app.strategist, "record_radio_callout", lambda *a, **k: records.append(a))
    monkeypatch.setattr(PHRASE_BOOK, "style", PHRASE_BOOK.style)  # o estilo volta ao fim do teste
    for style in ENGINEER_STYLE_LABELS:
        app.apply_settings_update({"audio": {"engineer_style": style}, "_silent": True})
        for rule_id, info in ALERT_CATALOG.items():
            calls.clear()
            text = app.speak_alert_example(rule_id)
            expected = {v.format(**info.example_fields) for v in phrase_versions(info.phrase_key, style)}
            assert text in expected, (style, rule_id)
            assert len(calls) == 1 and calls[0]["text"] == text
            assert calls[0]["key"] == f"{VOICE_TEST_KEY_PREFIX}alert_{rule_id}"
            assert calls[0]["priority"] == AlertPriority.HIGH and calls[0]["cooldown_sec"] == 0.0
            assert calls[0]["category"] == "ai"  # pedido do usuario: nao espera o intervalo global
    # tocada, a fala de exemplo nao entra no feed, nao vira "ultima fala" nem contexto da IA
    before = app.get_recent_feed()
    app._on_radio_play(f"{VOICE_TEST_KEY_PREFIX}alert_fuel_low", "Combustível baixo. Dá pra menos de três voltas.")
    assert app.get_recent_feed() == before and records == []


def test_ouvir_funciona_com_a_regra_desligada_e_recusa_o_que_nao_conhece(app: RaceEngineerApp, monkeypatch) -> None:
    """interface/alerta-com-quando-e-ouvir: o exemplo nao depende da regra ligada nem do nivel; regra estranha e recusada."""
    calls = _spy_tts(app, monkeypatch)
    app.apply_settings_update({"alerts": {"rules": {"best_lap": False}, "chatter": "pouco"}, "_silent": True})
    assert app.speak_alert_example("best_lap") and len(calls) == 1
    for bad in ("nao_existe", "", None, 3, ["fuel_low"], "rejoin_hold"):
        with pytest.raises(ValueError):
            app.speak_alert_example(bad)
    assert len(calls) == 1
    # a fila recusou (o mesmo exemplo ainda esta tocando): devolve None e nada e marcado
    app._voice_test_used = False
    calls_busy = _spy_tts(app, monkeypatch, accept=False)
    assert app.speak_alert_example("fuel_low") is None and len(calls_busy) == 1 and not app._voice_test_used


def test_rota_de_ouvir_responde_200_400_e_409(app: RaceEngineerApp, monkeypatch) -> None:
    """interface/alerta-com-quando-e-ouvir: 200 com o texto, 400 para regra desconhecida ou corpo ruim, 409 ocupada."""
    calls = _spy_tts(app, monkeypatch)
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)

    async def steps(cli) -> list[tuple[int, Any]]:
        out = []
        for kwargs in (
            {"json": {"rule": "yellow_flag"}},
            {"json": {"rule": "nao_existe"}},
            {"json": {}},
            {"json": {"rule": 7}},
            {"json": ["yellow_flag"]},
            {"data": b"{isto nao e json"},
        ):
            r = await cli.post("/api/alerts/example", **kwargs)
            out.append((r.status, await r.json()))
        return out

    results = _run(bridge, steps)
    assert [status for status, _ in results] == [200, 400, 400, 400, 400, 400]
    ok = results[0][1]
    assert ok["ok"] is True and ok["text"] == calls[0]["text"] and len(calls) == 1
    assert ok["text"] in phrase_versions("yellow_flag", PHRASE_BOOK.style)
    assert all(body.get("error") for _, body in results[1:])

    _spy_tts(app, monkeypatch, accept=False)

    async def busy(cli) -> tuple[int, Any]:
        r = await cli.post("/api/alerts/example", json={"rule": "yellow_flag"})
        return r.status, await r.json()

    status, body = _run(bridge, busy)
    assert status == 409 and body["ok"] is False and "ocupada" in body["error"]


def test_rotas_novas_sao_so_do_pc_principal(app: RaceEngineerApp, monkeypatch) -> None:
    """interface/alerta-com-quando-e-ouvir e interface/lan-sem-administracao: pela rede local, 403 mesmo com PIN."""
    assert ("POST", "/api/alerts/example") in _LAN_ADMIN_ROUTES
    assert ("GET", "/api/settings/catalog") in _LAN_ADMIN_ROUTES
    calls = _spy_tts(app, monkeypatch)
    app.apply_settings_update({"companion": {"allow_controls": True}, "_silent": True})
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)
    pin = str(bridge._get_companion_cfg()["pin"])
    monkeypatch.setattr("src.ui.web_bridge.is_loopback_remote", lambda _remote: False)

    async def steps(cli) -> list[int]:
        headers = {"X-Apex-Pin": pin}
        listen = await cli.post("/api/alerts/example", json={"rule": "fuel_low"}, headers=headers)
        catalog = await cli.get("/api/settings/catalog", headers=headers)
        return [listen.status, catalog.status]

    assert _run(bridge, steps) == [403, 403] and calls == []


def test_aba_de_alertas_mostra_quando_e_ouvir() -> None:
    """interface/alerta-com-quando-e-ouvir: caixa, "quando dispara", botao Ouvir e a falha ao lado dele."""
    section = _source("components/AlertsSection.tsx")
    assert "fetch('/api/alerts/example', {" in section and "body: JSON.stringify({ rule })," in section
    assert "onChange={(e) => onToggleRule(rule.id, e.target.checked)}" in section
    assert "onClick={() => void listenTo(rule.id)}" in section and "'Ouvir'}" in section
    card = section[section.index("data-alert-rule={rule.id}"):]
    assert card.index("{rule.label}") < card.index("{rule.when_in?.[game] ?? rule.when}") < card.index("listenTo(rule.id)")
    assert card.index("mine?.kind === 'error'") > card.index("listenTo(rule.id)")  # o erro aparece no cartao do aviso
    assert 'role="alert"' in card and "var(--accent-bad)" in card
    assert "Clique em Ouvir para tentar de novo." in section  # interface/falha-de-chamada-aparece
    assert "console." not in section
    # nivel de falacao: os niveis e o efeito vem do catalogo
    assert "catalog.alerts.chatter_levels.map((l) => (" in section and "onClick={() => onChangeChatter(l.value)}" in section
    assert "{level?.effect ?? ''}" in section and "Calado no nível “Pouco”." in section
    view = _source("views/SettingsView.tsx")
    assert "onChangeChatter={(level) => updateSection('alerts', { chatter: level })}" in view
    assert "chatter: cfg.alerts?.chatter," in view  # entra no que e gravado (armadilha campo-novo-na-tela)


# ------------------------------------------------------------------ interface/restaurar-padrao-por-secao


def test_padroes_servidos_vem_do_arquivo_de_fabrica(app: RaceEngineerApp) -> None:
    """interface/restaurar-padrao-por-secao: `defaults` e um recorte de settings.default.yaml, sem segredo."""
    raw = load_settings(DEFAULTS_FILE)
    catalog = app.get_settings_catalog()
    defaults = catalog["defaults"]
    assert defaults == public_settings_defaults(raw)
    for section, fields in alert_catalog._DEFAULT_FIELDS.items():
        if section == "local_api":
            assert section not in defaults  # so o Le Mans Ultimate tem
            continue
        assert set(defaults[section]) <= set(fields)
        for name, value in defaults[section].items():
            assert value == raw[section][name], (section, name)
    assert defaults["alerts"] == {"rules": raw["alerts"]["rules"], "chatter": "normal"}
    assert defaults["voice"]["energy_threshold"] == 0.015 and defaults["audio"]["piper_speed"] == 1.18
    assert defaults["audio"]["edge_rate"] == "+40%" and defaults["ui"]["theme"] == "dark"
    # nada de PIN, atalho, flags de primeiro uso, overlays nem voz escolhida
    assert "pin" not in defaults["companion"] and "ptt_binding" not in defaults["voice"]
    assert "first_run_wizard_seen" not in defaults["ui"] and "overlays" not in defaults
    assert "piper_voice" not in defaults["audio"] and "tts_provider" not in defaults["audio"]
    assert catalog["alerts"] == public_alert_catalog()
    assert public_settings_defaults(None) == {} and public_settings_defaults({"voice": "x"}) == {}
    # quem recebe nao altera a copia guardada
    catalog["defaults"]["audio"]["volume"] = 1
    assert app.get_settings_catalog()["defaults"]["audio"]["volume"] == raw["audio"]["volume"]


def test_arquivo_de_padroes_e_lido_uma_vez_e_fora_do_laco(app: RaceEngineerApp, monkeypatch) -> None:
    """interface/restaurar-padrao-por-secao e interface/disco-fora-do-laco: a rota le o disco num executor, uma vez."""
    import threading

    import src.main as main_mod

    reads: list[str] = []
    real = main_mod.read_settings_raw

    def spy(path: Path) -> dict[str, Any]:
        reads.append(threading.current_thread().name)
        return real(path)

    monkeypatch.setattr(main_mod, "read_settings_raw", spy)
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)
    loop_thread: list[str] = []

    async def steps(cli) -> list[Any]:
        loop_thread.append(threading.current_thread().name)
        out = []
        for _ in range(3):
            r = await cli.get("/api/settings/catalog")
            out.append((r.status, await r.json()))
        return out

    results = _run(bridge, steps)
    assert [status for status, _ in results] == [200, 200, 200]
    assert results[0][1] == results[2][1] and set(results[0][1]) == {"defaults", "defaults_by_game", "groups", "alerts"}
    assert len(reads) == 1 and reads[0] != loop_thread[0]
    handler = (ROOT / "src/ui/web_bridge.py").read_text(encoding="utf-8").replace("\r\n", "\n")
    body = handler[handler.index("async def _handle_settings_catalog"):]
    assert "run_in_executor(None, self.app.get_settings_catalog)" in body[:body.index("\n    async def ", 10)]


CFG = {
    "voice": {
        "enabled": False, "mode": "ptt", "stt_provider": "google", "groq_whisper_auto": False,
        "wake_words": ["box"], "mic_device": "Headset", "energy_threshold": 0.05, "silence_timeout_sec": 2.0,
        "ptt_binding": "joy:0:5",
    },
    "audio": {
        "volume": 40, "engineer_style": "resenha", "radio_filter": False, "output_device": "Fones",
        "piper_speed": 1.5, "edge_rate": "+10%", "tts_provider": "edge", "active_voice_id": "edge:pt-BR-AntonioNeural",
    },
    "alerts": {"rules": {"fuel_low": False, "best_lap": True, "regra_futura": True}, "chatter": "muito"},
    "auto_fuel": {"enabled": True, "safety_margin_laps": 2.0, "trigger_mode": "continuous", "manual_override": True},
    "companion": {"enabled": True, "port": 5000, "allow_controls": True, "pin": "1234"},
    "obs": {"enabled": True, "port": 5001, "running": True},
    "ui": {"minimize_to_tray": True, "start_minimized_to_tray": True, "show_discord_card": False, "theme": "light"},
}


def _defaults() -> dict[str, Any]:
    return public_settings_defaults(load_settings(DEFAULTS_FILE))


@pytest.mark.parametrize(
    ("section", "changed", "kept"),
    [
        ("microfone", {"voice"}, {"ptt_binding": "joy:0:5"}),
        ("voz", {"audio"}, {"tts_provider": "edge", "active_voice_id": "edge:pt-BR-AntonioNeural"}),
        ("alertas", {"alerts"}, {}),
        ("falacao", {"alerts"}, {}),
        ("box", {"auto_fuel"}, {"manual_override": True}),
        ("celular", {"companion"}, {"pin": "1234"}),
        ("janela", {"obs", "ui"}, {"running": True, "theme": "light"}),
    ],
)
def test_restaurar_muda_so_a_secao_pedida(section: str, changed: set[str], kept: dict[str, Any]) -> None:
    """interface/restaurar-padrao-por-secao: so os campos da secao voltam ao padrao; o resto do rascunho fica."""
    defaults = _defaults()
    out = _ts(f"m.withSectionDefaults({_js(CFG)}, {_js(defaults)}, {_js(section)})")
    fields = _ts(f"m.SECTION_DEFAULT_FIELDS[{_js(section)}]")
    assert set(fields) == changed
    for group in CFG:
        if group not in changed:
            assert out[group] == CFG[group], group
            continue
        for name, value in out[group].items():
            if name in fields[group]:
                want = defaults[group][name]
                if isinstance(want, dict):
                    assert {k: value[k] for k in want} == want, name
                else:
                    assert value == want, (group, name)
            else:
                assert value == CFG[group][name], (group, name)  # fora da lista: intocado
    restored = {**out.get("voice", {}), **out.get("audio", {}), **out.get("auto_fuel", {}), **out.get("companion", {}), **out.get("obs", {}), **out.get("ui", {})}
    for name, value in kept.items():
        assert restored[name] == value, name
    assert _ts(f"m.sectionIsDefault({_js(CFG)}, {_js(defaults)}, {_js(section)})") is False
    assert _ts(f"m.sectionIsDefault({_js(out)}, {_js(defaults)}, {_js(section)})") is True
    # sem os padroes do app nada muda (a tela nao inventa valor de fabrica)
    for missing in (None, "x", [], {}):
        assert _ts(f"m.withSectionDefaults({_js(CFG)}, {_js(missing)}, {_js(section)})") == CFG


def test_restaurar_nao_desfaz_o_modo_economia_pela_metade() -> None:
    """interface/restaurar-padrao-por-secao: com o Modo Economia ligado, reconhecimento e coach ficam como ele deixou."""
    defaults = _defaults()
    eco = copy.deepcopy(CFG)
    eco["alerts"]["rules"]["corner_coaching"] = False
    out = _ts(f"m.withSectionDefaults({_js(eco)}, {_js(defaults)}, 'alertas', true)")
    assert out["alerts"]["rules"]["corner_coaching"] is False and out["alerts"]["rules"]["fuel_low"] is True
    assert out["alerts"]["chatter"] == "muito"  # o nivel e de outra secao, no grupo Geral
    out = _ts(f"m.withSectionDefaults({_js(eco)}, {_js(defaults)}, 'microfone', true)")
    assert out["voice"]["stt_provider"] == "google" and out["voice"]["mode"] == defaults["voice"]["mode"]
    assert _ts(f"m.sectionIsDefault({_js(out)}, {_js(defaults)}, 'microfone', true)") is True
    assert _ts(f"m.sectionIsDefault({_js(out)}, {_js(defaults)}, 'microfone', false)") is False
    # sem o Modo Economia os dois voltam ao padrao
    off = _ts(f"m.withSectionDefaults({_js(eco)}, {_js(defaults)}, 'alertas')")
    assert off["alerts"]["rules"]["corner_coaching"] is True
    view = _source("views/SettingsView.tsx")
    assert "const economyOn = Boolean(cfg.performance?.economy_mode);" in view
    assert "sectionIsDefault(draftForDefaults, defaults, section, economyOn)" in view


def test_restaurar_alertas_mescla_as_regras_e_o_nivel_volta_na_secao_dele() -> None:
    """interface/restaurar-padrao-por-secao: regra que o padrao nao cita fica; as citadas voltam; o nivel tem o botao dele."""
    defaults = _defaults()
    out = _ts(f"m.withSectionDefaults({_js(CFG)}, {_js(defaults)}, 'alertas')")
    level = _ts(f"m.withSectionDefaults({_js(CFG)}, {_js(defaults)}, 'falacao')")
    assert level["alerts"] == {"rules": CFG["alerts"]["rules"], "chatter": "normal"}
    assert out["alerts"]["chatter"] == "muito"
    assert out["alerts"]["rules"] == {**defaults["alerts"]["rules"], "regra_futura": True}


def test_campos_restauraveis_sao_os_que_o_app_serve_e_grava() -> None:
    """interface/restaurar-padrao-por-secao: todo campo da lista existe nos padroes servidos e no pedido da tela."""
    lmu = SettingsStore.from_raw(read_settings_raw(DEFAULTS_FILE)).view("lmu")
    defaults = {**public_settings_defaults(lmu), **_defaults()}
    fields = _ts("m.SECTION_DEFAULT_FIELDS")
    view = _source("views/SettingsView.tsx")
    payload = view[view.index("const buildSettingsPayload"):view.index("export const SettingsView")]
    for section, groups in fields.items():
        for group, names in groups.items():
            block = payload[payload.index(f"  {group}: {{"):]
            block = block[:block.index("\n  },")]
            for name in names:
                assert name in defaults[group], (section, group, name)
                assert f"    {name}: " in block, (section, group, name)  # restaurado e gravado pelo mesmo pedido
    never = {"ptt_binding", "pin", "api_key", "economy_mode", "first_run_wizard_seen", "piper_voice", "edge_voice", "tts_provider"}
    listed = {name for groups in fields.values() for names in groups.values() for name in names}
    assert not (listed & never)
    # sem valor de fabrica repetido no TypeScript das secoes
    sections_ts = _source("config/settingsSections.ts")
    for literal in ("1.18", "'+40%'", "0.015", "0.7", "4780", "4747", "'parceiro'", "'wake_word'", "'normal'"):
        assert literal not in sections_ts, literal


def test_restaurar_ia_nao_toca_nas_chaves() -> None:
    """interface/restaurar-padrao-por-secao e projeto/chave-so-no-env: ordem, ligado, modelo e endereco; chave nunca."""
    defaults = _defaults()
    draft = {
        "priority": ["ollama", "groq", "gemini", "openrouter", "xai", "openai"],
        "models": {"groq": "outro", "ollama": "meu"},
        "enabled": {"groq": False, "ollama": True},
        "urls": {"groq": "", "ollama": "http://127.0.0.1:9999/v1"},
    }
    out = _ts(f"m.aiDraftDefaults({_js(draft)}, {_js(defaults)})")
    raw = load_settings(DEFAULTS_FILE)["ai"]
    assert out["priority"] == raw["provider_priority"]
    assert out["models"] == {"groq": raw["providers"]["groq"]["model"], "ollama": raw["providers"]["ollama"]["model"]}
    assert out["enabled"] == {"groq": True, "ollama": False}
    assert out["urls"] == {"groq": "", "ollama": raw["providers"]["ollama"]["base_url"]}
    assert set(out) == {"priority", "models", "enabled", "urls"}  # nada de chave no rascunho restaurado
    assert _ts(f"m.aiDraftDefaults({_js(draft)}, null)") == draft
    view = _source("views/SettingsView.tsx")
    assert "onRestore={() => setAiDraft((prev) => aiDraftDefaults(prev, defaults))}" in view
    restore = view[view.index("const restoreSection"):view.index("const restoreButton")]
    assert "setAiNewKeys" not in restore and "setAiRemovedKeyIds" not in restore and "onPatchSettings" not in restore


def test_restaurar_pede_confirmacao_e_grava_pelo_salvamento_automatico() -> None:
    """interface/restaurar-padrao-por-secao: dois cliques em ate 4 s; so mexe no rascunho, sem pedido proprio."""
    parts = _source("components/SettingsParts.tsx")
    assert "export const RESTORE_CONFIRM_MS = 4000;" in parts
    button = parts[parts.index("export const RestoreDefaultsButton"):parts.index("export const Advanced")]
    click = button[button.index("const click = () => {"):button.index("<button")]
    assert click.index("if (!confirming) {") < click.index("setConfirming(true);") < click.index("return;") < click.index("onRestore();")
    assert "window.setTimeout(() => setConfirming(false), RESTORE_CONFIRM_MS)" in button
    assert "'Clique de novo para confirmar' : 'Restaurar padrão'" in button and "disabled={disabled || unavailable}" in button
    assert "'Os padrões de fábrica não foram carregados do app.'" in button  # apagado por falta dos padroes diz por que
    assert "fetch(" not in parts
    view = _source("views/SettingsView.tsx")
    restore = view[view.index("const restoreSection"):view.index("const restoreButton")]
    assert "setCfg((prev: any) => withSectionDefaults(prev, defaults, section, economyOn));" in restore
    assert "if (section === 'microfone' && defaultWakeText !== null) setWakeText(defaultWakeText);" in restore
    assert view.count("onPatchSettings(") == 4  # interface/salvar-so-o-que-mudou: nenhum caminho novo de gravacao
    # cada secao tem o seu botao
    for section in ("microfone", "voz", "box", "celular", "janela"):
        assert f"{{restoreButton('{section}'" in view, section
    assert "onRestore={() => restoreSection(game ? 'alertas' : 'falacao')}" in view
    assert "isDefault={isDefault(game ? 'alertas' : 'falacao')}" in view
    assert "if (defaultTheme) onSetTheme(defaultTheme);" in view
    assert "if (defaultFontScale !== null) onChangeFontScale(defaultFontScale);" in view
    assert "fetch('/api/settings/catalog')" in view and "readSettingsCatalog(r.ok, await r.json().catch(() => null))" in view


def test_catalogo_com_formato_errado_nao_e_usado() -> None:
    """interface/restaurar-padrao-por-secao e interface/falha-de-carga-aparece: resposta ruim vira erro com "tentar de novo"."""
    good = {"defaults": {"audio": {"volume": 100}}, "alerts": public_alert_catalog()}
    assert _ts(f"m.readSettingsCatalog(true, {_js(good)})") == good
    assert _ts(f"m.readSettingsCatalog(false, {_js(good)})") is None
    for bad in (
        None, [], "x", {}, {"defaults": {}}, {"alerts": good["alerts"]},
        {"defaults": [], "alerts": good["alerts"]},
        {"defaults": {}, "alerts": {**good["alerts"], "groups": "x"}},
        {"defaults": {}, "alerts": {**good["alerts"], "groups": [{"id": "a", "label": "A", "rules": [{"id": 1}]}]}},
        {"defaults": {}, "alerts": {**good["alerts"], "chatter_levels": [{"value": 1}]}},
        {"defaults": {}, "alerts": {**good["alerts"], "default_chatter": None}},
    ):
        assert _ts(f"m.readSettingsCatalog(true, {_js(bad)})") is None, bad
    view, section = _source("views/SettingsView.tsx"), _source("components/AlertsSection.tsx")
    assert "else setCatalogError('Não foi possível carregar a lista de alertas e os padrões de fábrica.');" in view
    assert "onRetryCatalog={() => setCatalogSeq((n) => n + 1)}" in view
    assert "onClick={onRetryCatalog}" in section and "Tentar de novo" in section


# ------------------------------------------------------------------ interface/velocidade-num-controle-so


def test_motor_da_voz_vem_do_id_da_voz() -> None:
    """interface/velocidade-num-controle-so: o motor e o prefixo do id da voz; o resto nao tem velocidade."""
    expr = "['piper:pt_BR-faber-medium','edge:pt-BR-AntonioNeural','gemini:Orus','auto:x','',null,7].map(m.voiceEngineOf)"
    assert _ts(expr) == ["piper", "edge", "other", "other", "other", "other", "other"]


@pytest.mark.parametrize(
    ("rate", "speed"),
    [("+40%", 1.4), ("-20%", 0.8), ("+0%", 1.0), ("0%", 1.0), (" +15% ", 1.15), ("+60%", 1.6),
     ("+90%", 1.9), ("-50%", 0.5), ("rápido", 1.0), ("", 1.0), (None, 1.0), (40, 1.0)],
)
def test_velocidade_da_voz_online_e_percentual_com_sinal(rate: object, speed: float) -> None:
    """interface/velocidade-num-controle-so: "+40%" = 1,40×; valor gravado fora da faixa aparece como e; lixo vale 1,00."""
    assert _ts(f"m.edgeRateToSpeed({_js(rate)})") == speed


def test_controle_unico_grava_no_campo_do_motor() -> None:
    """interface/velocidade-num-controle-so e interface/limites-das-configuracoes: um campo por motor, na faixa."""
    assert _ts("[m.SPEED_MIN, m.SPEED_MAX, m.SPEED_STEP]") == [0.8, 1.6, 0.05]
    assert _ts("[0.8, 1, 1.18, 1.4, 1.6].map((v) => m.speechSpeedPatch('piper', v))") == [
        {"piper_speed": 0.8}, {"piper_speed": 1}, {"piper_speed": 1.18}, {"piper_speed": 1.4}, {"piper_speed": 1.6},
    ]
    assert _ts("[0.8, 0.95, 1, 1.05, 1.4, 1.6].map((v) => m.speechSpeedPatch('edge', v))") == [
        {"edge_rate": "-20%"}, {"edge_rate": "-5%"}, {"edge_rate": "+0%"}, {"edge_rate": "+5%"},
        {"edge_rate": "+40%"}, {"edge_rate": "+60%"},
    ]
    # fora da faixa do controle: ajustado ao limite, dentro de 0,6 a 2,0 que o app aceita para a voz offline
    assert _ts("[0.1, 5].map((v) => m.speechSpeedPatch('piper', v))") == [{"piper_speed": 0.8}, {"piper_speed": 1.6}]
    assert _ts("[0.1, 5].map((v) => m.speechSpeedPatch('edge', v))") == [{"edge_rate": "-20%"}, {"edge_rate": "+60%"}]
    assert _ts("m.speechSpeedPatch('other', 1.2)") == {}
    audio = {"piper_speed": 1.18, "edge_rate": "+40%"}
    assert _ts(f"['piper','edge','other'].map((e) => m.speechSpeedOf(e, {_js(audio)}))") == [1.18, 1.4, None]
    assert _ts("[m.speechSpeedOf('piper', null), m.speechSpeedOf('edge', {}), m.speechSpeedOf('piper', {piper_speed: 1.9})]") == [1, 1, 1.9]
    # ida e volta em todos os passos do controle
    steps = [round(0.8 + 0.05 * i, 2) for i in range(17)]
    assert _ts(f"{_js(steps)}.map((v) => m.edgeRateToSpeed(m.speedToEdgeRate(v)))") == steps


def test_app_aceita_o_que_o_controle_grava(app: RaceEngineerApp) -> None:
    """interface/velocidade-num-controle-so e interface/limites-das-configuracoes: os extremos valem como estao."""
    for speed in (0.8, 1.6):
        out = app.apply_settings_update({"audio": {"piper_speed": speed}, "_silent": True})
        assert out["audio"]["piper_speed"] == speed
    for rate in ("-20%", "+0%", "+60%"):
        app.apply_settings_update({"audio": {"edge_rate": rate}, "_silent": True})
        assert app.settings["audio"]["edge_rate"] == rate
    assert app.settings["audio"]["piper_speed"] == 1.6  # gravar a velocidade de um motor nao mexe na do outro


def test_tela_tem_uma_velocidade_e_nenhum_seletor_de_motor() -> None:
    """interface/velocidade-num-controle-so: um controle, escondido para voz sem velocidade; sem seletor de motor."""
    view = _source("views/SettingsView.tsx")
    assert view.count("Velocidade da fala (") == 1 and "Velocidade Piper" not in view and "Velocidade Edge" not in view
    assert "const voiceEngine = voiceEngineOf(selectedVoiceId);" in view
    assert "const speechSpeed = speechSpeedOf(voiceEngine, cfg.audio);" in view
    control = view[view.index("{speechSpeed !== null && ("):view.index("Saída de áudio")]
    assert "min={SPEED_MIN}" in control and "max={SPEED_MAX}" in control and "step={SPEED_STEP}" in control
    assert "onChange={(e) => updateSection('audio', speechSpeedPatch(voiceEngine, Number(e.target.value)))}" in control
    assert 'type="range"' in control and 'type="text"' not in control  # a velocidade online deixou de ser texto livre
    assert "updateSection('audio', { tts_provider" not in view and "updateSection('audio', { edge_rate" not in view
    assert "updateSection('audio', { piper_speed" not in view
    # os dois campos seguem no pedido: o que o controle mudou e enviado, o outro fica igual e nao entra na diferenca
    assert "piper_speed: Number(cfg.audio.piper_speed ?? 1.18)," in view and "edge_rate: String(cfg.audio.edge_rate" in view


# ------------------------------------------------------------------ interface/configuracoes-por-assunto


def test_abas_por_assunto_com_voz_primeiro() -> None:
    """interface/configuracoes-por-assunto: seis abas, na ordem, e a de voz e microfone e a que abre."""
    tabs = _ts("m.SETTINGS_TABS")
    assert [t["id"] for t in tabs] == ["voz", "alertas", "ia", "box", "telas", "aparencia"]
    assert [t["label"] for t in tabs] == [
        "Voz e microfone", "Alertas", "Inteligência artificial", "Box e combustível", "Celular, OBS e janela",
        "Aparência e desempenho",
    ]
    assert _ts("m.tabsOfGroup(null)[0].id") == "voz"
    view = _source("views/SettingsView.tsx")
    assert "const [tab, setTab] = useState<SettingsTabId>(tabs[0].id);" in view
    assert "<SettingsTabs tabs={tabs} active={tab} onChange={setTab} />" in view
    parts = _source("components/SettingsParts.tsx")
    assert "{tabs.map((tab, index) => (" in parts and 'role="tab"' in parts and "onClick={() => onChange(tab.id)}" in parts


def test_cada_secao_aparece_so_na_sua_aba_e_na_ordem() -> None:
    """interface/configuracoes-por-assunto: so a aba escolhida aparece; microfone e voz vem antes de tudo."""
    view = _source("views/SettingsView.tsx")
    render = view[view.index("<SettingsTabs tabs={tabs} active={tab}"):]
    guards = re.findall(r"\n      \{tab === '([a-z]+)' && \(\n        <(\w+)", render)
    assert guards == [
        ("voz", "section"), ("voz", "section"), ("alertas", "AlertsSection"), ("ia", "AIProvidersCard"),
        ("box", "section"), ("telas", "section"), ("telas", "section"), ("aparencia", "section"), ("aparencia", "section"),
    ]
    # nenhuma secao fica fora de aba: todo bloco de primeiro nivel depois das abas e condicional
    assert len(re.findall(r"\n      <(?:section|AIProvidersCard|AlertsSection)", render)) == 0
    titles = ["Microfone e Push-to-Talk", "Voz do engenheiro", "<AlertsSection", "<AIProvidersCard",
              "Combustível automático no box", "Painel no celular, tablet ou segunda tela", "OBS e janela",
              ">Aparência<", "Desempenho e Modo Economia"]
    positions = [render.index(t) for t in titles]
    assert positions == sorted(positions)
    # o cabecalho (estado do salvamento e abas) fica fora de qualquer aba
    header = view[view.index("<h2"):view.index("<SettingsTabs tabs={tabs} active={tab}")]
    assert "tab ===" not in header and "saveStatus === 'pending'" in header


def test_trocar_de_aba_nao_descarta_nem_segura_o_pendente() -> None:
    """interface/configuracoes-por-assunto e interface/salvar-so-o-que-mudou: a aba nao entra no salvamento."""
    view = _source("views/SettingsView.tsx")
    assert "[changesKey, typing, saving, retrySeq]" in view  # a aba nao reagenda nem cancela a gravacao
    build = view[view.index("const buildPatch"):view.index("const pendingPatch")]
    save = view[view.index("const saveNow = async"):view.index("const saveNowRef")]
    assert "tab" not in re.findall(r"\b\w+\b", build) and "setTab" not in save
    # o rascunho vive na tela inteira, nao na aba: trocar de aba nao o desmonta
    assert view.index("const [cfg, setCfg] = useState<any>(null);") < view.index("const [tab, setTab]")
    # campo de texto que some com o foco (aba trocada) solta a gravacao
    assert "if (typing && !(document.activeElement && heldBy(document.activeElement))) {" in view


# ------------------------------------------------------------------ interface/opcao-descrita-pelo-efeito

JARGON = (
    "STT", "TTS", "Whisper", "Google Speech", "Wake Word", "Legacy", "legacy", "Piper", "Edge", "squelch",
    "ailover", "ooldown", "loopback", "Base URL", "base URL", ".env", "403", "LAN", "ONNX", "3400 Hz",
)


def _visible_outside_advanced(source: str) -> str:
    """Texto que o usuario le fora dos blocos "Avançado": sem comentarios, imports, codigo e atributos."""
    text = re.sub(r"<Advanced\b.*?</Advanced>", "", source, flags=re.DOTALL)
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    text = re.sub(r"^\s*//.*$", "", text, flags=re.MULTILINE)
    text = re.sub(r"^import .*?;$", "", text, flags=re.MULTILINE | re.DOTALL)
    # fica so o que vai para a tela: texto entre tags e os literais de texto com espaco (frases, dicas)
    between_tags = re.findall(r">([^<>{}]+)<", text)
    literals = re.findall(r"'((?:[^'\\\n]|\\.)*)'|`((?:[^`\\]|\\.)*)`|\"([^\"\n]*)\"", text)
    phrases = [re.sub(r"\$\{[^}]*\}", "", a or b or c) for a, b, c in literals]
    return "\n".join(between_tags + [p for p in phrases if " " in p.strip()])


def test_jargao_so_aparece_em_avancado() -> None:
    """interface/opcao-descrita-pelo-efeito: fora de "Avançado" nenhum termo tecnico, na tela e no cartao de IA."""
    for rel in ("views/SettingsView.tsx", "components/AIProvidersCard.tsx", "components/AlertsSection.tsx"):
        visible = _visible_outside_advanced(_source(rel))
        assert len(visible) > 400, rel  # o recorte achou o texto da tela
        for term in JARGON:
            assert term not in visible, (rel, term)
    # o termo tecnico continua disponivel, dentro de "Avançado"
    view, card = _source("views/SettingsView.tsx"), _source("components/AIProvidersCard.tsx")
    advanced = "\n".join(re.findall(r"<Advanced\b.*?</Advanced>", view + card, flags=re.DOTALL))
    for term in ("STT", "TTS", "Whisper", "Groq Whisper", "Google Speech", "Wake Word", "Piper", "Edge", "squelch",
                 "failover", "cooldown", "loopback", "base URL", ".env", "LAN"):
        assert term in advanced, term
    parts = _source("components/SettingsParts.tsx")
    block = parts[parts.index("export const Advanced"):]
    assert "<details data-advanced" in block and " open" not in block  # fechado por padrao
    assert "title = 'Avançado'," in block


def test_opcoes_dizem_o_efeito() -> None:
    """interface/opcao-descrita-pelo-efeito: os seletores dizem o que muda para o piloto."""
    view, card = _source("views/SettingsView.tsx"), _source("components/AIProvidersCard.tsx")
    for text in (
        "Como chamar o engenheiro</span>",
        '<option value="wake_word">Chamar pelo nome (“Apex” ou “Engenheiro”)</option>',
        '<option value="ptt">Apertar um botão para falar (Push-to-Talk)</option>',
        "Como o app entende a sua fala</span>",
        '<option value="whisper">Melhor entendimento, funciona sem internet</option>',
        '<option value="google">Mais leve para o PC, precisa de internet</option>',
        "Entender mais rápido pela internet, quando ela estiver disponível",
        "Nomes que chamam o engenheiro (separados por vírgula)</span>",
        "'funciona sem internet'", "'precisa de internet'",
        "Som de rádio de equipe (voz abafada, com o chiado do rádio)",
    ):
        assert text in view, text
    for old in ("Motor STT", "Motor TTS", "Groq Turbo", "Híbrido (PTT + Wake Word)", "Palavras Wake Word",
                "Filtro de rádio de equipe (300", "Multi-Provedor"):
        assert old not in view and old not in card, old
    for text in (
        "Se um serviço falhar ou atingir o limite, o próximo da lista responde",
        "guardadas só neste PC", "label: 'Em espera',", "Endereço do Ollama neste PC</span>",
    ):
        assert text in card, text
    # os valores gravados nao mudaram: so o texto
    for value in ('value="wake_word"', 'value="ptt"', 'value="both"', 'value="whisper"', 'value="google"'):
        assert view.count(value) == 1, value


# ------------------------------------------------------------------ interface/antiga-alertas-do-catalogo


def _old_cfg(chatter: str | None = "normal") -> dict[str, Any]:
    alerts: dict[str, Any] = {"rules": {rule_id: True for rule_id in ALERT_CATALOG}}
    if chatter is not None:
        alerts["chatter"] = chatter
    return {
        "ai": {"configured": False, "api_key_masked": ""},
        "voice": {
            "enabled": True, "mode": "ptt", "stt_provider": "whisper", "ptt_binding": "joy:0:5",
            "wake_words": ["apex", "engenheiro"], "mic_device": None, "energy_threshold": 0.015,
        },
        "audio": {
            "radio_filter": True, "engineer_style": "parceiro", "tts_provider": "piper", "piper_speed": 1.18,
            "edge_rate": "+40%", "output_device": None,
        },
        "alerts": alerts,
        "overlays": {"locked": True, "scale": 1.0, "opacity": 0.95, "standings_rows": 10, "relative_each_side": 4},
        "ui": {"minimize_to_tray": False, "start_minimized_to_tray": False},
        "auto_fuel": {"enabled": False, "safety_margin_laps": 0.7, "trigger_mode": "on_pit_entry"},
        "obs": {"enabled": False, "port": 4747},
    }


class _FakeApp:
    def __init__(self, cfg: dict[str, Any]) -> None:
        self.cfg = cfg
        self.patches: list[dict[str, Any]] = []
        self.obs_server = SimpleNamespace(preview_mode=False, set_preview_mode=lambda _on: None)
        self.strategist = SimpleNamespace(is_configured=False)

    def get_public_settings(self) -> dict[str, Any]:
        return copy.deepcopy(self.cfg)

    def apply_settings_update(self, patch: dict[str, Any]) -> dict[str, Any]:
        self.patches.append(patch)
        return {}


@pytest.fixture
def old_dialog(monkeypatch):
    from PySide6.QtWidgets import QApplication

    from src.audio.player import AudioPlayer
    from src.audio.voice_listener import WakeWordVoiceListener
    from src.ui.desktop.settings_dialog import LEGACY_OVERLAY_LABELS, SettingsDialog

    QApplication.instance() or QApplication([])
    monkeypatch.setattr(WakeWordVoiceListener, "list_input_devices", staticmethod(lambda: []))
    monkeypatch.setattr(AudioPlayer, "list_output_devices", staticmethod(lambda: []))

    def make(chatter: str | None = "normal"):
        cfg = _old_cfg(chatter)
        cfg["overlays"].update({oid: {"enabled": False} for oid, _label in LEGACY_OVERLAY_LABELS})
        fake = _FakeApp(cfg)
        return SettingsDialog(fake), fake

    return make


def test_interface_antiga_mostra_alertas_do_catalogo(old_dialog) -> None:
    """interface/antiga-alertas-do-catalogo: uma caixa por regra, com o rotulo e a dica do catalogo, e os 3 niveis."""
    dlg, _fake = old_dialog()
    shown = {r: info for r, info in ALERT_CATALOG.items() if rule_exists(r, "iracing")}
    assert list(dlg._rule_checks) == list(shown) and len(shown) == 18
    for rule_id, info in shown.items():
        assert dlg._rule_checks[rule_id].text() == info.label and dlg._rule_checks[rule_id].toolTip() == info.when
    assert [dlg.cb_chatter.itemData(i) for i in range(dlg.cb_chatter.count())] == list(CHATTER_LEVELS)
    assert dlg.cb_chatter.currentData() == "normal"
    assert dlg.cb_chatter.itemText(0).startswith("Pouco: ")
    source = (ROOT / "src/ui/desktop/settings_dialog.py").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert "for group_id, group_label in ALERT_GROUPS.items():" in source
    assert 'self._lbl(f"{group_label}:")' in source and 'self._lbl("Nível de falação:")' in source


def test_interface_antiga_nao_apaga_o_nivel_ao_salvar_outra_coisa(old_dialog) -> None:
    """interface/antiga-alertas-do-catalogo e interface/antiga-salva-a-diferenca: o nivel so vai quando muda."""
    dlg, fake = old_dialog("muito")
    assert dlg.cb_chatter.currentData() == "muito"
    dlg._save()
    assert fake.patches == []  # nada mudou: nada enviado
    dlg, fake = old_dialog("muito")
    dlg.chk_radio.setChecked(False)
    dlg._save()
    assert fake.patches == [{"audio": {"radio_filter": False}}]  # o nivel nao viaja junto
    dlg, fake = old_dialog("muito")
    dlg._select_combo(dlg.cb_chatter, "pouco")
    dlg._rule_checks["blue_flag"].setChecked(False)
    dlg._save()
    assert fake.patches == [{"alerts": {"rules": {"blue_flag": False}, "chatter": "pouco"}}]
    _check_settings_patch(fake.patches[0])  # o app aceita o pedido como veio
    # retrato sem a chave (arquivo antigo) ou com valor invalido abre em "normal" e nao inventa mudanca
    for odd in (None, "gritando"):
        dlg, fake = old_dialog(odd)
        assert dlg.cb_chatter.currentData() == "normal"
        dlg._save()
        assert fake.patches == []
