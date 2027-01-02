"""Configuracoes em grupos (geral, iracing, lmu): arquivo, migracao, gravacao, troca de jogo e tela."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterator
import copy
from dataclasses import replace
import json
from pathlib import Path
import shutil
import subprocess
from typing import Any

from aiohttp.test_utils import TestClient, TestServer
import pytest
import yaml

from src import main as main_mod
from src import settings_store
from src.main import RaceEngineerApp, open_settings_store
from src.rules.alert_catalog import public_settings_defaults
from src.settings_store import SettingsStore, backup_path, is_grouped, merge_settings, split_settings
from src.telemetry import game as game_mod
from src.telemetry import monitor as monitor_mod
from src.telemetry.mock_client import MockTelemetryClient
from src.telemetry.monitor import load_settings, read_settings_raw
from src.ui.overlay_host import moved_overlay_patch
from src.ui.web_bridge import WebUIBridge

ROOT = Path(__file__).resolve().parents[1]
DEFAULTS = ROOT / "config" / "settings.default.yaml"

# Um arquivo do formato plano, com chaves que o padrao de fabrica nao tem
FLAT: dict[str, Any] = {
    "settings_schema_version": 2,
    "telemetry": {"mode": "auto", "capture_hz": 30, "reconnect_interval_sec": 7, "chave_nova": 1},
    "mock": {"lap_length_km": 4.2, "seed": 3},
    "alerts": {
        "global_cooldown_sec": 9.0, "chatter": "pouco", "low_fuel_laps_warning": 4.5, "incident_warning_delta": 2,
        "rules": {"fuel_low": False, "incident_warning": True, "incident_near_limit": True, "corner_coaching": True},
    },
    "audio": {"volume": 33, "radio_filter": False},
    "voice": {"ptt_binding": "joy:0:5"},
    "coaching": {"gain_threshold_sec": -0.5},
    "hotkeys": {"enabled": False, "bindings": {"ctrl+1": "box"}},
    "auto_fuel": {"enabled": True, "safety_margin_laps": 1.5, "trigger_mode": "continuous"},
    "overlays": {
        "locked": True, "scale": 1.2, "opacity": 0.7, "standings_rows": 9,
        "radar": {"enabled": True, "x": 10, "y": 20, "opacity": 0.4},
        "inputs": {"enabled": False, "wheel_model": "gt3"},
        "so_meu": {"x": 1},
    },
    "ui": {"all_in_one": {"theme": "azul"}},
    "secao_desconhecida": {"a": [1, 2]},
}


def _write(path: Path, data: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return path


@pytest.fixture
def open_game(monkeypatch: pytest.MonkeyPatch) -> set[str]:
    """Os dois jogos com leitor; o conjunto diz quais estao abertos."""
    is_open: set[str] = set()
    monkeypatch.setitem(game_mod.GAMES, "lmu", replace(game_mod.GAMES["lmu"], has_reader=True))
    for gid in ("iracing", "lmu"):
        monkeypatch.setitem(game_mod.GAME_PROBES, gid, lambda gid=gid: gid in is_open)
        factory = (lambda _s: MockTelemetryClient(), lambda _s: MockTelemetryClient())
        monkeypatch.setitem(monitor_mod.CLIENT_FACTORIES, gid, factory)
    return is_open


@pytest.fixture
def make_app(tmp_path: Path, open_game: set[str]) -> Iterator[Callable[..., RaceEngineerApp]]:
    apps: list[RaceEngineerApp] = []

    def build(game: str = "iracing", **changes: Any) -> RaceEngineerApp:
        flat = merge_settings(load_settings(DEFAULTS), {"obs": {"enabled": False}, **changes})
        cfg = tmp_path / "settings.yaml"
        store = SettingsStore.from_raw(flat)
        store.migrated = False
        cfg.write_text(store.to_yaml(), encoding="utf-8")
        apps.append(RaceEngineerApp(
            store.view(game), config_path=cfg, env_path=tmp_path / ".env", mode="mock", game=game,
            dry_run_audio=True, enable_voice=False, store=store,
        ))
        return apps[-1]

    yield build
    for a in apps:
        a.stop()


def _file(app: RaceEngineerApp) -> dict[str, Any]:
    return yaml.safe_load(app.config_path.read_text(encoding="utf-8"))


# --- distribuicao/configuracao-em-grupos


def test_cada_chave_mora_no_grupo_da_tabela() -> None:
    """distribuicao/configuracao-em-grupos: alerts e overlays tem chaves dos dois tipos no mesmo dict."""
    general, game = split_settings(FLAT)
    assert general["telemetry"] == {"mode": "auto", "capture_hz": 30, "chave_nova": 1}
    assert game["telemetry"] == {"reconnect_interval_sec": 7}
    assert general["alerts"] == {"global_cooldown_sec": 9.0, "chatter": "pouco"}
    assert set(game["alerts"]) == {"low_fuel_laps_warning", "incident_warning_delta", "rules"}
    assert general["overlays"] == {"locked": True, "scale": 1.2, "opacity": 0.7}
    assert game["overlays"] == {k: FLAT["overlays"][k] for k in ("standings_rows", "radar", "inputs", "so_meu")}
    for name in ("mock", "coaching", "hotkeys", "auto_fuel"):
        assert game[name] == FLAT[name] and name not in general
    for name in ("audio", "voice", "ui", "secao_desconhecida"):
        assert general[name] == FLAT[name] and name not in game
    assert merge_settings(general, game) == FLAT


def test_secao_vazia_ou_de_outro_tipo_nao_se_perde() -> None:
    """distribuicao/configuracao-em-grupos: dict vazio e valor escalar onde se espera secao atravessam a separacao."""
    odd = {"alerts": {}, "overlays": None, "telemetry": "x", "coaching": {}}
    assert merge_settings(*split_settings(odd)) == odd


def test_padrao_de_fabrica_em_grupos_tem_a_mesma_visao_para_o_iracing() -> None:
    """distribuicao/configuracao-em-grupos: o arquivo de fabrica ja nasce em grupos, e o LMU sem o que e do iRacing."""
    raw = read_settings_raw(DEFAULTS)
    assert list(raw) == ["settings_schema_version", "geral", "iracing", "lmu"] and raw["settings_schema_version"] == 3
    assert SettingsStore.from_raw(raw).doc == raw
    assert raw["lmu"]["auto_fuel"] == {"enabled": False}
    assert "incident_warning_delta" not in raw["lmu"]["alerts"]
    assert set(raw["iracing"]["alerts"]["rules"]) - set(raw["lmu"]["alerts"]["rules"]) == {
        "incident_warning", "incident_near_limit", "white_flag", "black_flag",
    }
    assert set(raw["lmu"]["alerts"]["rules"]) - set(raw["iracing"]["alerts"]["rules"]) == {
        "energy_low", "energy_critical", "full_course_yellow", "penalty_pending", "track_limits",
    }
    assert raw["lmu"]["overlays"] == raw["iracing"]["overlays"]
    assert load_settings(DEFAULTS, "lmu")["auto_fuel"] == {"enabled": False}


def test_gravar_com_um_jogo_nao_toca_no_outro(make_app: Callable[..., RaceEngineerApp]) -> None:
    """distribuicao/configuracao-em-grupos + interface/config-ao-vivo + alertas/liga-desliga-por-regra: so o grupo do ativo."""
    app = make_app()
    before = _file(app)
    app.apply_settings_update({
        "alerts": {"rules": {"fuel_low": False}}, "overlays": {"radar": {"x": 77}, "scale": 1.3}, "audio": {"volume": 12},
    })
    saved = _file(app)
    assert saved["lmu"] == before["lmu"]
    assert saved["iracing"]["alerts"]["rules"]["fuel_low"] is False and saved["iracing"]["overlays"]["radar"]["x"] == 77
    assert saved["geral"]["overlays"]["scale"] == 1.3 and saved["geral"]["audio"]["volume"] == 12
    assert app.rules.is_rule_enabled("fuel_low") is False  # vale na hora
    assert not backup_path(app.config_path).exists()  # arquivo que ja era em grupos nao ganha copia


def test_padrao_nao_e_mesclado_ao_arquivo_do_usuario(tmp_path: Path) -> None:
    """distribuicao/configuracao-em-grupos: chave que falta no arquivo continua faltando na visao."""
    cfg = _write(tmp_path / "settings.yaml", {"geral": {"audio": {"volume": 5}}, "iracing": {}})
    assert load_settings(cfg) == {"audio": {"volume": 5}}


# --- distribuicao/migracao-em-grupos


def test_migracao_preserva_tudo_e_guarda_a_copia(tmp_path: Path) -> None:
    """distribuicao/migracao-em-grupos: toda chave e todo valor de antes aparecem depois, no grupo certo."""
    cfg = _write(tmp_path / "settings.yaml", FLAT)
    original = cfg.read_bytes()
    store, notice = open_settings_store(cfg)
    assert notice == "" and (tmp_path / "settings.v2.bak.yaml").read_bytes() == original

    saved = yaml.safe_load(cfg.read_text(encoding="utf-8"))
    assert saved["settings_schema_version"] == 3 and saved == store.doc
    expected = copy.deepcopy(FLAT)
    del expected["settings_schema_version"]
    expected["telemetry"].update(mode="real", game="auto")
    assert store.view("iracing") == expected  # o dict que o app lia antes, menos a fonte
    lmu = saved["lmu"]
    assert lmu["auto_fuel"] == {"enabled": False} and lmu["overlays"] == saved["iracing"]["overlays"]
    assert lmu["alerts"] == {"low_fuel_laps_warning": 4.5, "rules": {"fuel_low": False, "corner_coaching": True}}


def test_migracao_roda_uma_vez_e_a_copia_tambem(tmp_path: Path) -> None:
    """distribuicao/migracao-em-grupos: abrir de novo nao muda nada, e a primeira copia nunca e trocada."""
    cfg = _write(tmp_path / "settings.yaml", FLAT)
    open_settings_store(cfg)
    after, bak = cfg.read_bytes(), backup_path(cfg).read_bytes()
    open_settings_store(cfg)
    assert cfg.read_bytes() == after and backup_path(cfg).read_bytes() == bak
    _write(cfg, {**FLAT, "audio": {"volume": 99}})  # versao antiga do app regravou no formato plano
    store, _ = open_settings_store(cfg)
    assert store.view("iracing")["audio"]["volume"] == 99 and backup_path(cfg).read_bytes() == bak


@pytest.mark.parametrize(("old", "new"), [("mock", "mock"), ("iracing", "real"), ("auto", "real"), ("real", "real")])
def test_fonte_da_telemetria_na_migracao(old: str, new: str) -> None:
    """distribuicao/migracao-em-grupos: `mock` continua simulado; o resto vira o simulador de verdade, jogo automatico."""
    tel = SettingsStore.from_raw({"telemetry": {"mode": old}}).general["telemetry"]
    assert tel == {"mode": new, "game": "auto"}
    kept = SettingsStore.from_raw({"telemetry": {"mode": old, "game": "iracing", "last_game": "iracing"}}).general
    assert kept["telemetry"]["game"] == "iracing" and kept["telemetry"]["last_game"] == "iracing"


def test_migracao_antiga_da_voz_roda_antes(tmp_path: Path) -> None:
    """distribuicao/migracao-em-grupos: arquivo da versao 1 passa pela migracao da voz offline e depois pelos grupos."""
    flat = {"settings_schema_version": 1, "audio": {"tts_provider": "auto"}, "voice": {"stt_provider": "auto"}}
    expected = copy.deepcopy(flat)
    assert main_mod.migrate_settings_for_offline_voice(expected) is True
    store, _ = open_settings_store(_write(tmp_path / "settings.yaml", flat))
    assert store.general["audio"] == expected["audio"] and store.general["voice"] == expected["voice"]


@pytest.mark.parametrize("broken", ["copia", "gravacao"])
def test_falha_na_migracao_deixa_o_original(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, broken: str) -> None:
    """distribuicao/migracao-em-grupos: sem copia ou sem gravacao, o arquivo fica igual e o app abre em memoria."""
    cfg = _write(tmp_path / "settings.yaml", FLAT)
    original = cfg.read_bytes()

    def refuse(*_a: Any) -> None:
        raise OSError("disco cheio")

    if broken == "copia":
        monkeypatch.setattr(settings_store.os, "replace", refuse)
    else:
        monkeypatch.setattr(RaceEngineerApp, "_write_config_atomic", staticmethod(lambda *_a: False))
    store, notice = open_settings_store(cfg)
    assert cfg.read_bytes() == original and "formato novo" in notice
    assert store.migrated and store.view("iracing")["audio"]["volume"] == 33
    assert sorted(p.name for p in tmp_path.iterdir()) == (
        ["settings.yaml"] if broken == "copia" else ["settings.v2.bak.yaml", "settings.yaml"]
    )


def test_sem_copia_a_gravacao_seguinte_tambem_nao_troca_o_arquivo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, open_game: set[str]
) -> None:
    """distribuicao/migracao-em-grupos: salvar uma preferencia nao apaga o arquivo antigo que ainda nao tem copia."""
    cfg = _write(tmp_path / "settings.yaml", FLAT)
    original = cfg.read_bytes()
    app = RaceEngineerApp(
        load_settings(cfg), config_path=cfg, env_path=tmp_path / ".env", mode="mock", dry_run_audio=True, enable_voice=False,
    )
    try:
        def refuse(_path: Path) -> None:
            raise OSError("sem espaco")

        monkeypatch.setattr(main_mod, "backup_flat_file", refuse)
        app.apply_settings_update({"audio": {"volume": 50}})
        assert cfg.read_bytes() == original and app.audio.volume_pct == 50
        monkeypatch.setattr(main_mod, "backup_flat_file", settings_store.backup_flat_file)
        app.apply_settings_update({"audio": {"volume": 51}})
        assert is_grouped(read_settings_raw(cfg)) and backup_path(cfg).read_bytes() == original
        assert load_settings(cfg)["audio"]["volume"] == 51
    finally:
        app.stop()


def test_grupo_geral_vazio_nao_e_formato_antigo(tmp_path: Path) -> None:
    """distribuicao/migracao-em-grupos: arquivo que ja tem `geral`, mesmo vazio, nao e convertido."""
    cfg = tmp_path / "settings.yaml"
    cfg.write_text("geral:\niracing:\n  alerts:\n    low_fuel_laps_warning: 5\n", encoding="utf-8")
    store, _ = open_settings_store(cfg)
    assert store.view("iracing") == {"alerts": {"low_fuel_laps_warning": 5}} and not backup_path(cfg).exists()


# --- interface/troca-de-jogo-troca-configuracoes


def test_troca_de_jogo_aplica_as_configuracoes_dele(make_app: Callable[..., RaceEngineerApp], monkeypatch) -> None:
    """interface/troca-de-jogo-troca-configuracoes + interface/config-que-pede-reinicio: ida e volta sem reabrir o app."""
    app = make_app()
    app.apply_settings_update({
        "auto_fuel": {"enabled": True}, "alerts": {"rules": {"best_lap": True, "fuel_low": True}}, "audio": {"volume": 21},
    })
    app._store.update_game("lmu", {
        "alerts": {"low_fuel_laps_warning": 6.0, "rules": {"fuel_low": False, "corner_coaching": False}},
        "coaching": {"gain_threshold_sec": -0.9, "min_baseline_laps": 5},
        "hotkeys": {"enabled": True, "bindings": {"ctrl+9": "combustivel"}},
        "overlays": {"radar": {"x": 555}},
    })
    seen: list[dict[str, Any]] = []
    app._overlay_callbacks.append(seen.append)
    limit = app.rules.config.low_fuel_laps_warning

    app._switch_game("lmu")
    assert app.active_game == "lmu" and app.auto_fuel.config.enabled is False
    assert app.rules.config.low_fuel_laps_warning == 6.0 and app.rules.is_rule_enabled("fuel_low") is False
    assert app.lap_analyzer.enabled is False and app.lap_analyzer.gain_threshold_sec == -0.9
    assert app.lap_analyzer.min_baseline_laps == 5
    assert app.hotkeys is not None and app.hotkeys.bindings == {"ctrl+9": "combustivel"}
    assert seen[-1]["radar"]["x"] == 555 and app.audio.volume_pct == 21  # o que e geral fica

    app._switch_game("iracing")
    assert app.auto_fuel.config.enabled is True and app.rules.config.low_fuel_laps_warning == limit
    assert app.rules.is_rule_enabled("fuel_low") is True and app.rules.is_rule_enabled("best_lap") is True
    assert seen[-1]["radar"]["x"] != 555


def test_valor_invalido_no_grupo_novo_nao_deixa_a_troca_pela_metade(make_app: Callable[..., RaceEngineerApp]) -> None:
    """interface/troca-de-jogo-troca-configuracoes: a troca que falha deixa jogo, leitor e regras como estavam."""
    app = make_app()
    app._store.update_game("lmu", {"alerts": {"rules": {"fuel_low": False}}, "coaching": {"gain_threshold_sec": "muito"}})
    reader = app.telemetry
    with pytest.raises(ValueError):
        app._switch_game("lmu")
    assert app.active_game == "iracing" and app.telemetry is reader and app.rules.is_rule_enabled("fuel_low") is True


# --- overlays/posicao-salva-ao-soltar


def test_arraste_cai_no_jogo_da_janela_arrastada(make_app: Callable[..., RaceEngineerApp]) -> None:
    """overlays/posicao-salva-ao-soltar: o pedido que chega depois da troca vai para o jogo de onde saiu."""
    app = make_app()
    patch = moved_overlay_patch("radar", 321, 654, app.active_game)
    app._switch_game("lmu")
    lmu_before = copy.deepcopy(app._store.doc["lmu"]["overlays"]["radar"])
    calls: list[Any] = []
    app._overlay_callbacks.append(calls.append)
    app.apply_settings_update(patch)
    saved = _file(app)
    assert (saved["iracing"]["overlays"]["radar"]["x"], saved["iracing"]["overlays"]["radar"]["y"]) == (321, 654)
    assert saved["lmu"]["overlays"]["radar"] == lmu_before and calls == []
    app.apply_settings_update(moved_overlay_patch("radar", 1, 2, "lmu"))
    assert _file(app)["lmu"]["overlays"]["radar"]["x"] == 1 and _file(app)["iracing"]["overlays"]["radar"]["x"] == 321


# --- interface/modo-economia-restaura


def _on(app: RaceEngineerApp, game: str) -> set[str]:
    overlays = app.get_public_settings(game)["overlays"]
    return {oid for oid, conf in overlays.items() if isinstance(conf, dict) and conf.get("enabled")}


def test_modo_economia_guarda_e_devolve_por_jogo(make_app: Callable[..., RaceEngineerApp]) -> None:
    """interface/modo-economia-restaura + overlays/modo-economia-desliga-tudo: ligar num jogo e desligar no outro."""
    app = make_app()
    app.apply_settings_update({"_game": "iracing", "overlays": {"radar": {"enabled": True}, "track_map": {"enabled": False}}})
    app.apply_settings_update({
        "_game": "lmu", "overlays": {"radar": {"enabled": False}, "track_map": {"enabled": True}},
        "alerts": {"rules": {"corner_coaching": False}},
    })
    before = {gid: _on(app, gid) for gid in ("iracing", "lmu")}
    assert "radar" in before["iracing"] and "radar" not in before["lmu"]
    app.apply_settings_update({"performance": {"economy_mode": True}})
    assert _on(app, "iracing") == _on(app, "lmu") == set() and app.lap_analyzer.enabled is False
    app._switch_game("lmu")
    app.apply_settings_update({"performance": {"economy_mode": False}})
    assert {gid: _on(app, gid) for gid in ("iracing", "lmu")} == before
    assert app.get_public_settings("lmu")["alerts"]["rules"]["corner_coaching"] is False
    assert app.get_public_settings("iracing")["alerts"]["rules"]["corner_coaching"] is True


def test_economia_ligada_antes_dos_grupos_restaura_nos_dois(make_app: Callable[..., RaceEngineerApp]) -> None:
    """interface/modo-economia-restaura: a lista guardada no formato antigo vale para todos os jogos."""
    app = make_app()
    app.apply_settings_update({"performance": {"economy_mode": True}})
    saved = app.settings["performance"]["saved_before_economy"]
    saved.pop("games")
    saved.update(enabled_overlays=["radar"], corner_coaching=True)
    app.apply_settings_update({"performance": {"economy_mode": False}})
    assert _on(app, "iracing") == _on(app, "lmu") == {"radar"}


# --- interface/configuracoes-por-jogo


def _http(app: RaceEngineerApp, steps: Callable[[TestClient], Any]) -> Any:
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)

    async def go() -> Any:
        async with TestClient(TestServer(bridge._create_aiohttp_app())) as cli:
            return await steps(cli)

    return asyncio.run(go())


def test_ler_e_gravar_o_grupo_do_outro_jogo(make_app: Callable[..., RaceEngineerApp]) -> None:
    """interface/configuracoes-por-jogo: GET ?game= e PATCH _game, no mesmo contrato plano, sem mexer no jogo ativo."""
    app = make_app()

    async def steps(cli: TestClient) -> Any:
        async def send(body: dict[str, Any]) -> tuple[int, Any]:
            r = await cli.patch("/api/settings", json=body)
            body = await r.json()
            return r.status, body.get("settings", body)

        plain = await (await cli.get("/api/settings")).json()
        other = await (await cli.get("/api/settings?game=lmu")).json()
        unknown = (await cli.get("/api/settings?game=rf2")).status
        saved = await send({"_game": "lmu", "alerts": {"rules": {"fuel_low": False}}, "audio": {"volume": 8}})
        refused = [
            await send({"_game": "lmu", "auto_fuel": {"enabled": True}, "audio": {"volume": 1}}),
            await send({"_game": "rf2", "audio": {"volume": 1}}),
            await send({"_game": 3, "audio": {"volume": 1}}),
        ]
        return plain, other, unknown, saved, refused

    plain, other, unknown, (status, saved), refused = _http(app, steps)
    assert plain["game"] == "iracing" and other["game"] == "lmu" and set(plain) == set(other) and unknown == 400
    assert [g["id"] for g in plain["telemetry"]["all_games"]] == ["iracing", "lmu"]
    assert [g["box"] for g in plain["telemetry"]["all_games"]] == [True, False]
    assert status == 200 and saved["game"] == "lmu" and saved["alerts"]["rules"]["fuel_low"] is False
    assert app.rules.is_rule_enabled("fuel_low") is True and app.audio.volume_pct == 8
    assert [code for code, _ in refused] == [400, 400, 400]
    doc = _file(app)
    assert doc["geral"]["audio"]["volume"] == 8 and doc["lmu"]["auto_fuel"] == {"enabled": False}
    assert doc["lmu"]["alerts"]["rules"]["fuel_low"] is False and doc["iracing"]["alerts"]["rules"]["fuel_low"] is True


def test_pedido_de_outro_jogo_so_grava_o_que_a_interface_grava(make_app: Callable[..., RaceEngineerApp]) -> None:
    """interface/config-que-pede-reinicio: limites, coach e atalhos nao tem gravacao pela interface, em jogo nenhum."""
    app = make_app()
    before = _file(app)["lmu"]
    app.apply_settings_update({
        "_game": "lmu", "alerts": {"low_fuel_laps_warning": None}, "coaching": {"gain_threshold_sec": "x"}, "hotkeys": {},
    })
    assert _file(app)["lmu"] == before
    assert "incident_warning" not in app.get_public_settings("lmu")["alerts"]["rules"]  # a tela nao mostra o que nao existe
    assert "incident_warning" in app.get_public_settings("iracing")["alerts"]["rules"]


def test_combustivel_automatico_de_outro_jogo_respeita_os_limites(make_app: Callable[..., RaceEngineerApp]) -> None:
    """interface/configuracoes-por-jogo: com o LMU ativo, o grupo do iRacing aceita o box, com a faixa de sempre."""
    app = make_app("lmu")
    with pytest.raises(ValueError, match="Le Mans Ultimate"):
        app.apply_settings_update({"auto_fuel": {"enabled": True}})
    pub = app.apply_settings_update({"_game": "iracing", "auto_fuel": {"enabled": True, "safety_margin_laps": 99}})
    limit = app.auto_fuel.update_config(safety_margin_laps=99).safety_margin_laps
    assert pub["auto_fuel"]["enabled"] is True and pub["auto_fuel"]["safety_margin_laps"] == limit < 99
    assert app.auto_fuel.config.enabled is False and _file(app)["iracing"]["auto_fuel"]["enabled"] is True


def test_catalogo_traz_os_padroes_de_cada_jogo(make_app: Callable[..., RaceEngineerApp]) -> None:
    """interface/restaurar-padrao-por-secao: `defaults_by_game` vem do arquivo de fabrica; `defaults`, do jogo ativo."""
    app = make_app("lmu")
    catalog = app.get_settings_catalog()
    for gid in ("iracing", "lmu"):
        assert catalog["defaults_by_game"][gid] == public_settings_defaults(load_settings(DEFAULTS, gid))
    assert catalog["defaults"] == catalog["defaults_by_game"]["lmu"] and catalog["groups"]["alerts.rules"] == "jogo"


def _ts(module: str, expr: str) -> Any:
    node = shutil.which("node")
    assert node, "node faz parte do ambiente de desenvolvimento"
    script = f"import * as m from './frontend/src/config/{module}.ts';console.log(JSON.stringify({expr}) ?? 'null')"
    done = subprocess.run(
        [node, "--experimental-strip-types", "--no-warnings", "--input-type=module", "-e", script],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=60,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_abas_de_cada_grupo() -> None:
    """interface/configuracoes-por-jogo + interface/configuracoes-por-assunto: so as abas que tem conteudo no grupo."""
    iracing, lmu = '{id:"iracing",name:"iRacing",box:true}', '{id:"lmu",name:"Le Mans Ultimate",box:false}'
    got = _ts("settingsSections", f"[null,{iracing},{lmu}].map((g) => m.tabsOfGroup(g).map((t) => t.id))")
    assert got == [["voz", "alertas", "ia", "telas", "aparencia"], ["alertas", "box"], ["alertas"]]


def test_restaurar_usa_os_padroes_do_grupo_aberto() -> None:
    """interface/restaurar-padrao-por-secao: o grupo de um jogo restaura com os valores dele, e so as regras."""
    catalog = {"defaults": {"n": 0}, "defaults_by_game": {"iracing": {"n": 1}, "lmu": {"n": 2}}}
    js = json.dumps(catalog)
    got = _ts("settingsSections", f"[m.defaultsOfGroup({js}, {{id:'lmu'}}), m.defaultsOfGroup({js}, null), m.defaultsOfGroup(null, null)]")
    assert got == [{"n": 2}, {"n": 0}, None]
    cfg = {"alerts": {"rules": {"fuel_low": False}, "chatter": "muito"}}
    defaults = {"alerts": {"rules": {"fuel_low": True}, "chatter": "normal"}}
    args = f"{json.dumps(cfg)}, {json.dumps(defaults)}"
    rules = _ts("settingsSections", f"m.withSectionDefaults({args}, 'alertas')")
    level = _ts("settingsSections", f"m.withSectionDefaults({args}, 'falacao')")
    assert rules["alerts"] == {"rules": {"fuel_low": True}, "chatter": "muito"}
    assert level["alerts"] == {"rules": {"fuel_low": False}, "chatter": "normal"}


def test_tentar_de_novo_nao_mistura_jogos() -> None:
    """interface/configuracoes-por-jogo: pedido que falhou num jogo nao se junta ao de outro."""
    fail, first_patch = "{ok:false,error:'x'}", {"_game": "iracing", "overlays": {"a": 1}}
    first = f"m.nextSaveFailure(null, {{_game:'iracing',overlays:{{a:1}}}}, {fail})"
    same = _ts("uiGuards", f"m.nextSaveFailure({first}, {{_game:'iracing',overlays:{{b:2}}}}, {fail})")
    other = _ts("uiGuards", f"m.nextSaveFailure({first}, {{_game:'lmu',overlays:{{b:2}}}}, {fail})")
    assert same["patch"] == {"_game": "iracing", "overlays": {"a": 1, "b": 2}}
    assert other["patch"] == first_patch and other["more"] == [{"_game": "lmu", "overlays": {"b": 2}}]
    # gravar o mesmo campo no outro jogo so resolve o pendente dele
    left = _ts("uiGuards", f"m.nextSaveFailure({json.dumps(other)}, {{_game:'lmu',overlays:{{b:3}}}}, {{ok:true}})")
    assert left == {"message": "x", "patch": first_patch}


def test_tela_monta_por_grupo_e_manda_o_jogo() -> None:
    """interface/configuracoes-por-jogo: seletor fora da tela, remontada por grupo; o jogo ativo abre e leva o selo."""
    screen = (ROOT / "frontend/src/views/SettingsScreen.tsx").read_text(encoding="utf-8")
    assert "<SettingsView key={game?.id ?? GENERAL_GROUP} {...view} game={game} groupPicker={picker} />" in screen
    assert "const saved = readGameInfo(result?.settings);" in screen  # o PATCH responde {ok, settings}
    assert "setPicked((prev) => prev ?? loaded.active);" in screen and "info.selectable.length > 1" in screen
    view = (ROOT / "frontend/src/views/SettingsView.tsx").read_text(encoding="utf-8")
    assert "const target = game ? { _game: game.id } : {};" in view and view.count("...target, _silent: true }") == 2
    assert "`/api/settings?game=${game.id}`" in view and "fetch('/api/settings')" not in view
    parts = (ROOT / "frontend/src/components/SettingsParts.tsx").read_text(encoding="utf-8")
    assert "{ id: GENERAL_GROUP, name: 'Geral' }" in parts and "em uso" in parts
