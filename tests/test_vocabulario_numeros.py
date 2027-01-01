"""Vocabulario e numeros das telas: rotulos de piloto, um formato por grandeza, "--" com motivo,
botao desabilitado com motivo e um campo so para desgaste e margem."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
import re
import shutil
import subprocess
from typing import Any, Iterator

from aiohttp.test_utils import TestClient, TestServer
import pytest

from src.main import RaceEngineerApp
from src.telemetry.monitor import load_settings
from src.telemetry.state import (
    RaceState,
    decode_pit_service_plan,
    display_fuel_margin_laps,
    display_tire_wear,
)
from src.ui import vocabulary
from src.ui.overlay_host import apply_bridge_messages_to_state
from src.ui.web_bridge import WebUIBridge, pit_no_sim_error

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend" / "src"
DEFAULTS_FILE = ROOT / "config" / "settings.default.yaml"

# Telas que mostram numeros de corrida: todas usam o modulo de formato
NUMBER_SCREENS = (
    "views/PitWallView.tsx",
    "views/FocusModeView.tsx",
    "views/CompanionDashView.tsx",
    "views/AllInOneDashboardView.tsx",
    "views/TelemetryView.tsx",
    "components/TopBar.tsx",
    "components/StandingsTable.tsx",
)
# Telas que desenham as quatro rodas (o Modo Foco usa a celula do Pit Wall)
TIRE_SCREENS = (
    "views/PitWallView.tsx",
    "views/FocusModeView.tsx",
    "views/CompanionDashView.tsx",
    "views/AllInOneDashboardView.tsx",
)


def _source(rel: str) -> str:
    return (SRC / rel).read_text(encoding="utf-8").replace("\r\n", "\n")


def _ts(expr: str) -> Any:
    """Avalia `expr` com as funcoes puras de `frontend/src/config/format.ts` em `m`."""
    node = shutil.which("node")
    assert node, "node e necessario para conferir as funcoes puras da interface"
    script = f"import * as m from './frontend/src/config/format.ts';console.log(JSON.stringify({expr}))"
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


def _payload(app: RaceEngineerApp, state: RaceState) -> dict[str, Any]:
    app._latest_state = state
    return json.loads(json.dumps(WebUIBridge(app).build_state_payload()))


def _post_pit(app: RaceEngineerApp, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)

    async def _go() -> tuple[int, dict[str, Any]]:
        async with TestClient(TestServer(bridge._create_aiohttp_app())) as cli:
            r = await cli.post("/api/pit", json=body)
            return r.status, await r.json()

    return asyncio.run(_go())


# --- interface/vocabulario-de-piloto


def test_abreviacoes_da_tela_e_do_python_sao_as_mesmas() -> None:
    """interface/vocabulario-de-piloto: `format.ts` e `src/ui/vocabulary.py` tem as mesmas tabelas."""
    ts = _ts(
        "{c: m.TIRE_CORNERS, k: m.TIRE_COMPOUNDS, u: m.UNITS, d: m.DIGITS, e: m.ENVIRONMENT_LABELS,"
        " demo: m.DEMO_MODE_LABEL, nd: m.NO_DATA}"
    )
    assert ts["c"] == vocabulary.TIRE_CORNERS
    assert ts["k"] == vocabulary.TIRE_COMPOUNDS
    assert ts["u"] == vocabulary.UNITS
    assert ts["d"] == vocabulary.DIGITS
    assert ts["e"] == vocabulary.ENVIRONMENT_LABELS
    assert ts["demo"] == vocabulary.DEMO_MODE_LABEL and ts["nd"] == vocabulary.NO_DATA


def test_rodas_sao_de_dd_te_td_com_o_nome_por_extenso() -> None:
    """interface/vocabulario-de-piloto: as quatro rodas, na ordem do `state`."""
    corners = _ts("m.TIRE_CORNERS")
    assert [corners[k]["short"] for k in ("fl", "fr", "rl", "rr")] == ["DE", "DD", "TE", "TD"]
    assert corners["fr"]["full"] == "Dianteiro direito" and corners["rl"]["full"] == "Traseiro esquerdo"


@pytest.mark.parametrize("rel", TIRE_SCREENS)
def test_nenhuma_tela_escreve_fl_fr_rl_rr(rel: str) -> None:
    """interface/vocabulario-de-piloto: a roda vem da chave do `state`, nunca de um rotulo em ingles."""
    source = _source(rel)
    assert not re.search(r'label="(FL|FR|RL|RR)"', source)
    assert not re.search(r">\s*(FL|FR|RL|RR)\s*<", source)
    for key in ("fl", "fr", "rl", "rr"):
        assert f'cornerKey="{key}"' in source


def test_celulas_de_pneu_mostram_a_sigla_com_title() -> None:
    """interface/vocabulario-de-piloto: sigla na tela, nome inteiro no `title`."""
    for rel in ("views/PitWallView.tsx", "views/CompanionDashView.tsx", "views/AllInOneDashboardView.tsx"):
        source = _source(rel)
        assert "title={TIRE_CORNERS[cornerKey].full}" in source, rel
        assert "{TIRE_CORNERS[cornerKey].short}" in source, rel


def test_botoes_do_pit_wall_tem_rotulo_por_extenso_e_dizem_o_que_fazem() -> None:
    """interface/vocabulario-de-piloto: nenhum "Comb.", "Diant." ou "FR"; todo botao tem `title`."""
    buttons = _ts("m.PIT_BUTTONS")
    assert [b["label"] for b in buttons] == [
        "Abastecer", "4 pneus", "Dianteiros", "Sem pneus", "Para-brisa", "Reparo rápido", "Limpar",
    ]
    assert [b["action"] for b in buttons] == [
        "fuel_auto", "tires_all", "tires_front", "tires_none", "windshield", "fast_repair", "clear",
    ]
    assert all(len(b["title"]) > 20 and b["title"].endswith(".") for b in buttons)
    macros = _ts("m.CHAT_MACROS")
    assert [m["label"] for m in macros] == ["1 Box", "2 Saindo", "3 Esquerda", "4 Direita", "5 Desculpa", "6 Obrigado"]
    assert [m["macro"] for m in macros] == [1, 2, 3, 4, 5, 6]
    assert all(f"nº {m['macro']} do iRacing" in m["title"] for m in macros)

    pitwall = _source("views/PitWallView.tsx")
    for old in ("Comb.", "Diant.", "Sai #2", "Esq #3", "Desc #5", "Obrig #6", "> FR\n", "'Fuel'", "obr. ", "opc. "):
        assert old not in pitwall, old
    assert "title={reason ?? spec.title}" in pitwall
    assert "title={pitReason('chat') ?? m.title}" in pitwall
    # cada acao da grade existe na tabela de botoes (ou e o aviso vermelho)
    order = re.search(r"const PIT_GRID_ORDER = \[(.*?)\];", pitwall).group(1)
    keys = re.findall(r"'(\w+)'", order)
    assert sorted(keys) == sorted([b["action"] for b in buttons] + ["call"])


def test_volta_e_v_e_litro_e_l() -> None:
    """interface/vocabulario-de-piloto: "V12" e "4,2 v" para volta; "L" so depois de litros."""
    assert _ts("[m.fmtLapNumber(12), m.fmtLaps(4.24), m.fmtLapCount(3), m.fmtLiters(42.5)]") == [
        "V12", "4,2 v", "3 v", "42,5 L",
    ]
    table = _source("components/StandingsTable.tsx")
    assert "`L${r.lap}`" not in table and "L{r.stint}" not in table
    assert "standingsGapCell(r, mode)" in table and "fmtLapCount(r.stint)" in table
    for rel in NUMBER_SCREENS:
        # numero de volta colado a um "L", ou quantidade de voltas colada a um "v" solto
        assert not re.search(r"[`>]L\$?\{", _source(rel)), rel
        assert not re.search(r"\}v[`<]", _source(rel)), rel


def test_pneu_seco_generico_nao_se_confunde_com_o_macio() -> None:
    """interface/vocabulario-de-piloto: "D" da SDK e "SC" (Seco); macio e "S"."""
    labels = _ts("['S','M','H','D','W','d',null,'X'].map((k) => m.compoundLabel(k))")
    shorts = [x["short"] for x in labels]
    assert shorts == ["S", "M", "H", "SC", "CH", "SC", "SC", "SC"]
    assert labels[0]["full"] == "Macio" and labels[3]["full"] == "Seco"
    table = _source("components/StandingsTable.tsx")
    assert "tireKey === 'D' ? 'S'" not in table and "{tire.short}" in table
    # cores diferentes para o seco generico e o macio, nos dois temas
    for palette in re.findall(r"TIRE_BADGE_\w+: Record<string, string> = \{(.*?)\};", table, re.S):
        colors = dict(re.findall(r"(\w): '([^']+)'", palette))
        assert colors["D"] != colors["S"]
    assert "{compoundLabel(r.tire).short}" in _source("views/AllInOneDashboardView.tsx")


def test_programacao_de_box_fala_as_rodas_em_portugues() -> None:
    """interface/vocabulario-de-piloto: a tela traduz a combinacao solta de rodas; o Python (IA, voz) nao muda."""
    loose = decode_pit_service_plan(0x01 | 0x08, 0.0)["tires_summary"]
    three = decode_pit_service_plan(0x02 | 0x04 | 0x08, 0.0)["tires_summary"]
    front = decode_pit_service_plan(0x01 | 0x02, 0.0)["tires_summary"]
    assert (loose, three, front) == ("LF, RR", "RF, LR, RR", "pneus dianteiros")
    got = _ts(f"{_js([loose, three, front, 'LF', '', None])}.map(m.tiresSummaryLabel)")
    assert got == ["DE, TD", "DD, TE, TD", "pneus dianteiros", "DE", "", ""]
    assert _ts("m.SDK_WHEELS") == vocabulary.SDK_WHEELS
    for rel in ("views/PitWallView.tsx", "views/FocusModeView.tsx"):
        assert "tiresSummaryLabel(sched.tires_summary)" in _source(rel), rel


def test_lider_mostra_a_volta_e_os_outros_o_gap() -> None:
    """interface/vocabulario-de-piloto: a SDK manda o gap do lider como 0; a linha dele mostra "V12"."""
    rows = [
        {"pos": 1, "lap": 12, "gap_leader": 0.0, "gap_player": -3.21},
        {"pos": 1, "lap": 12, "gap_leader": None, "gap_player": None},
        {"pos": 2, "lap": 12, "gap_leader": 1.24, "gap_player": 0.0},
        {"pos": 3, "lap": 11, "gap_leader": None, "gap_player": 4.06},
        {"pos": 2, "lap": 12, "gap_leader": 0.0, "gap_player": None},
    ]
    standings = _ts(f"{_js(rows)}.map((r) => m.standingsGapCell(r, 'standings'))")
    assert [c["text"] for c in standings] == ["V12", "V12", "+1,2", "--", "--"]
    assert standings[0]["title"] == "Líder, na volta 12" and standings[2]["title"] is None
    assert standings[3]["title"] == "sem diferença medida ainda"
    relative = _ts(f"{_js(rows)}.map((r) => m.standingsGapCell(r, 'relative'))")
    assert [c["text"] for c in relative] == ["-3,2", "--", "0,0", "+4,1", "--"]
    assert "standingsGapCell(r, mode)" in _source("components/StandingsTable.tsx")


def test_tabelas_e_avisos_de_clique_sem_sigla_em_ingles(app: RaceEngineerApp) -> None:
    """interface/vocabulario-de-piloto: BOX e GUINCHO nas duas tabelas; o aviso do clique usa o nome do botao."""
    for rel in ("components/StandingsTable.tsx", "views/AllInOneDashboardView.tsx"):
        source = _source(rel)
        assert not re.search(r">\s*(PIT|TOW|OUT)\s*<", source), rel
        assert re.search(r">\s*BOX\s*<", source) and re.search(r">\s*GUINCHO\s*<", source), rel
    assert "SOF ${" not in _source("views/AllInOneDashboardView.tsx") + _source("views/GridMapView.tsx")
    pitwall = _source("views/PitWallView.tsx")
    for title in ("Nível do controle de tração", "Nível do ABS", "Carga da bateria do sistema híbrido"):
        assert title in pitwall
    app._latest_state = RaceState(connected=True)
    for name in ("fast_repair", "send_chat_macro"):
        setattr(app.pit, name, lambda *a, **k: None)
    assert _post_pit(app, {"action": "fast_repair"})[1]["message"] == "Reparo rápido marcado."
    assert _post_pit(app, {"action": "box_this_lap"})[1]["message"] == "Mensagem de chat nº 1 enviada (aviso de box)."
    assert _post_pit(app, {"action": "chat", "macro": 4})[1]["message"] == "Mensagem de chat nº 4 enviada."


def test_telemetria_fala_portugues_e_filtra_os_tres_ambientes() -> None:
    """interface/vocabulario-de-piloto: ambiente por extenso, filtro para online nao oficial, sem PB, KPIs, P: e R:."""
    assert _ts("['online_official','online_unofficial','offline','mock','outro_tipo'].map(m.environmentLabel)") == [
        "Online oficial", "Online não oficial", "Offline", "Demonstração", "outro tipo",
    ]
    filters = _ts("m.ENVIRONMENT_FILTERS")
    assert [f[0] for f in filters] == ["all", "online_official", "online_unofficial", "offline"]
    assert dict(map(tuple, filters))["online_unofficial"] == "Não oficial"
    view = _source("views/TelemetryView.tsx")
    assert "ENVIRONMENT_FILTERS.map(" in view and "environmentLabel(s.environment)" in view
    assert "s.environment.replace(" not in view
    for old in (">PB ", "KPIs", "σ", ">P:<", ">R:<", " ms)", "Ganho Est.", "Ganho Pot.", ">C{c.corner_id"):
        assert old not in view, old
    for new in ("Melhor volta {fmtLap(", "Regularidade", ">Pergunta:<", ">Resposta:<", "fmtResponseTime("):
        assert new in view, new
    assert _ts("[m.fmtResponseTime(2340), m.fmtResponseTime(null)]") == ["2,3 s", "--"]


# --- interface/modo-demonstracao


def test_usuario_final_nao_le_mock_em_nenhuma_tela() -> None:
    """interface/modo-demonstracao: "Mock" e "MOCK" nao aparecem em `frontend/src`."""
    hits = []
    for path in sorted(SRC.rglob("*.ts*")):
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"\bMock\b|MOCK", line):
                hits.append(f"{path.relative_to(SRC)}:{n}")
    assert hits == []


def test_modo_demonstracao_na_barra_do_topo_e_nas_telas_vazias() -> None:
    """interface/modo-demonstracao: etiqueta DEMONSTRAÇÃO e o convite com "modo demonstração"."""
    assert _ts("[m.DEMO_BADGE, m.DEMO_MODE_LABEL]") == ["DEMONSTRAÇÃO", "modo demonstração"]
    topbar = _source("components/TopBar.tsx")
    assert "{DEMO_BADGE}" in topbar and "abra o app no ${DEMO_MODE_LABEL}" in topbar
    assert "sess?.source === 'mock'" in topbar  # a chave interna continua a mesma
    assert "abra o app no ${DEMO_MODE_LABEL}" in _source("views/PitWallView.tsx")
    assert "abra o app no ${DEMO_MODE_LABEL}" in _source("views/AllInOneDashboardView.tsx")
    assert "modo demonstração" in _source("views/HelpView.tsx")


def test_aviso_de_espera_da_ponte_fala_em_demonstracao(app: RaceEngineerApp) -> None:
    """interface/modo-demonstracao: o banner sem sessao, que vem do Python, tambem."""
    banner = _payload(app, RaceState(connected=False))["banner"]
    assert banner["sub"] == "Entre na pista ou abra o app no modo demonstração"
    assert "mock" not in json.dumps(banner).lower()


# --- interface/formato-unico-por-grandeza

FORMATS = [
    ("m.fmtLiters(42.46)", "42,5 L"),
    ("m.fmtLiters(42.46, false)", "42,5"),
    ("m.fmtLiters(0)", "0,0 L"),
    ("m.fmtLitersSigned(12.5)", "+12,5 L"),
    ("m.fmtFuelPerLap(2.346)", "2,35 L"),
    ("m.fmtLaps(4.25)", "4,3 v"),
    ("m.fmtLapsSigned(1.3)", "+1,3 v"),
    ("m.fmtLapsSigned(-0.84)", "-0,8 v"),
    ("m.fmtLapsSigned(0)", "0,0 v"),
    ("m.fmtLapsSigned(-0.04)", "0,0 v"),
    ("m.fmtLapCount(5)", "5 v"),
    ("m.fmtLapNumber(12)", "V12"),
    ("m.fmtPressure(1.724)", "1,72 bar"),
    ("m.fmtPressure(1.724, false)", "1,72"),
    ("m.fmtTemp(31.6)", "32 °C"),
    ("m.fmtTrackAir(31.6, 24.2)", "32 °C / 24 °C"),
    ("m.fmtWind(12.4)", "12 km/h"),
    ("m.fmtSpeed(187.6)", "188"),
    ("m.fmtGap(1.24)", "1,2"),
    ("m.fmtGap(1.24, true)", "+1,2"),
    ("m.fmtGap(-0.84, true)", "-0,8"),
    ("m.fmtGapToLeader(12.34)", "+12,3"),
    ("m.fmtGapToLeader(0)", "--"),
    ("m.fmtGapSeconds(1.24)", "+1,2 s"),
    ("m.fmtGapSeconds(-0.84)", "-0,8 s"),
    ("m.fmtGapSeconds(null)", "--"),
    ("m.fmtDelta(0.1234)", "+0,123 s"),
    ("m.fmtDelta(-0.5)", "-0,500 s"),
    ("m.fmtDelta(0)", "0,000 s"),
    ("m.fmtSeconds(0.4123)", "0,412 s"),
    ("m.fmtWholeSeconds(45)", "45 s"),
    ("m.fmtPercent(45.4)", "45%"),
    ("m.fmtBrakeBias(54.25)", "54,3%"),
    ("m.fmtLapTime(83.456)", "1:23.456"),
    ("m.fmtLapTime(59.9)", "0:59.900"),
    ("m.fmtLapClock(83.456)", "1:23.46"),
    ("m.fmtNumber(1234.5, 1)", "1234,5"),
]


def test_cada_grandeza_tem_um_formato_com_virgula() -> None:
    """interface/formato-unico-por-grandeza: casas, virgula e unidade de cada grandeza."""
    got = _ts("[" + ",".join(expr for expr, _ in FORMATS) + "]")
    assert got == [want for _, want in FORMATS]
    # so o tempo de volta leva ponto
    dotted = [expr for (expr, _), text in zip(FORMATS, got) if "." in text]
    assert dotted and all("LapTime" in expr or "LapClock" in expr for expr in dotted)


@pytest.mark.parametrize(
    "fn",
    [
        "fmtLiters", "fmtLitersSigned", "fmtFuelPerLap", "fmtLaps", "fmtLapsSigned", "fmtLapCount", "fmtLapNumber",
        "fmtPressure", "fmtTemp", "fmtWind", "fmtSpeed", "fmtGap", "fmtGapToLeader", "fmtGapSeconds", "fmtDelta", "fmtSeconds",
        "fmtWholeSeconds", "fmtPercent", "fmtBrakeBias", "fmtResponseTime", "fmtNumber",
    ],
)
def test_valor_ausente_vira_dois_tracos_sem_unidade(fn: str) -> None:
    """interface/formato-unico-por-grandeza: nulo, indefinido, NaN e infinito nunca viram "NaN L" nem "-- L"."""
    assert _ts(f"[null, undefined, NaN, Infinity].map((v) => m.{fn}(v))") == ["--"] * 4


def test_tempo_de_volta_ausente_e_temperatura_pela_metade() -> None:
    """interface/formato-unico-por-grandeza: tempo de volta sem dado e pista antes do ar."""
    assert _ts("[m.fmtLapTime(null), m.fmtLapTime(0), m.fmtLapTime(-1), m.fmtLapClock(0)]") == [
        "-:--.---", "-:--.---", "-:--.---", "--:--",
    ]
    assert _ts("[m.fmtTrackAir(null, null), m.fmtTrackAir(30, null), m.TRACK_AIR_LABEL]") == [
        "--", "30 °C / --", "Pista / Ar",
    ]


@pytest.mark.parametrize("rel", NUMBER_SCREENS)
def test_telas_nao_formatam_numero_por_conta_propria(rel: str) -> None:
    """interface/formato-unico-por-grandeza: nessas telas nao ha `toFixed`; tudo passa pelo modulo."""
    source = _source(rel)
    assert "toFixed(" not in source
    assert "from '../config/format'" in source


def test_telas_usam_a_mesma_funcao_para_a_mesma_grandeza() -> None:
    """interface/formato-unico-por-grandeza: vento, pressao, temperatura da pista e margem, tela a tela."""
    by_fn = {
        "fmtWind(weather?.wind_vel_kph)": ("views/PitWallView.tsx", "views/FocusModeView.tsx", "views/AllInOneDashboardView.tsx"),
        "fmtTrackAir(weather?.track_temp_c, weather?.air_temp_c)": (
            "views/PitWallView.tsx", "views/FocusModeView.tsx", "views/AllInOneDashboardView.tsx",
        ),
        "{TRACK_AIR_LABEL}": ("views/PitWallView.tsx", "views/FocusModeView.tsx", "views/AllInOneDashboardView.tsx"),
        "fmtPressure(": ("views/PitWallView.tsx", "views/CompanionDashView.tsx", "views/AllInOneDashboardView.tsx"),
        "{UNITS.pressure.short}": ("views/PitWallView.tsx", "views/CompanionDashView.tsx", "views/AllInOneDashboardView.tsx"),
        "fmtLapsSigned(fuel?.margin_laps)": TIRE_SCREENS,
        "fmtDelta(": ("views/PitWallView.tsx", "views/CompanionDashView.tsx", "views/AllInOneDashboardView.tsx"),
    }
    for needle, files in by_fn.items():
        for rel in files:
            assert needle in _source(rel), f"{needle} em {rel}"
    aio = _source("views/AllInOneDashboardView.tsx")
    assert "Ar / Pista" not in aio and ">\n          b\n" not in aio


def test_python_formata_o_numero_como_a_tela() -> None:
    """interface/formato-unico-por-grandeza: `format_number` do Python e `fmtNumber` dao o mesmo texto."""
    samples = [(42.46, 1), (2.346, 2), (-0.84, 1), (-0.04, 1), (0.0, 3), (1234.5, 1), (31.6, 0), (-12.0, 0)]
    # empates exatos em binario: a tela sobe, e o Python tem de subir junto
    samples += [(4.25, 1), (2.5, 0), (0.125, 2), (-4.25, 1), (-2.5, 0), (0.5, 0), (-0.5, 0), (1.005, 2)]
    ts = _ts("[" + ",".join(f"m.fmtNumber({v}, {d})" for v, d in samples) + "]")
    assert ts == [vocabulary.format_number(v, d) for v, d in samples]
    assert [vocabulary.format_number(4.25, 1), vocabulary.format_number(2.5), vocabulary.format_number(-4.25, 1)] == [
        "4,3", "3", "-4,3",
    ]
    assert vocabulary.format_number(None, 1) == "--" and vocabulary.format_number(float("nan")) == "--"
    assert vocabulary.format_number(float("inf"), 2) == "--"


# --- interface/sem-dado-com-motivo


def test_motivo_de_cada_numero_de_combustivel_ausente() -> None:
    """interface/sem-dado-com-motivo: sem simulador, sem volta e margem sem limite de voltas."""
    cases = [
        ({"connected": False, "avg": None, "range": None, "margin": None}, ["sem simulador conectado"] * 3),
        ({"connected": True, "avg": None, "range": None, "margin": None}, ["complete uma volta"] * 3),
        # treino sem limite de voltas: ha media e autonomia, so a margem falta
        ({"connected": True, "avg": 2.1, "range": 12.0, "margin": None}, [None, "sessão sem limite de voltas", None]),
        ({"connected": True, "avg": 2.1, "range": 12.0, "margin": 0.0}, [None, None, None]),
        ({"connected": True, "avg": 2.1, "range": None, "margin": None}, ["complete uma volta", "complete uma volta", None]),
    ]
    for ctx, want in cases:
        got = _ts(f"['range','margin','avg'].map((f) => m.fuelMissingReason(f, {_js(ctx)}))")
        assert got == want, ctx


def test_linha_visivel_junta_o_que_falta_pelo_motivo() -> None:
    """interface/sem-dado-com-motivo: a linha abaixo do bloco diz o que falta e por que; nada faltando, some."""
    hint = "m.fuelMissingHint"
    assert _ts(f"{hint}({_js({'connected': True, 'avg': None, 'range': None, 'margin': None})})") == (
        "Sem autonomia, margem, média: complete uma volta"
    )
    assert _ts(f"{hint}({_js({'connected': True, 'avg': 2.0, 'range': 9.0, 'margin': None})})") == (
        "Sem margem: sessão sem limite de voltas"
    )
    assert _ts(f"{hint}({_js({'connected': False, 'avg': None, 'range': None, 'margin': None})})") == (
        "Sem autonomia, margem, média: sem simulador conectado"
    )
    assert _ts(f"{hint}({_js({'connected': True, 'avg': 2.0, 'range': 9.0, 'margin': -0.4})})") is None
    # Modo Foco e celular nao mostram a media: a linha deles nao fala dela
    no_lap = _js({"connected": True, "avg": None, "range": None, "margin": None})
    assert _ts(f"{hint}({no_lap}, ['range', 'margin'])") == "Sem autonomia, margem: complete uma volta"
    only_avg = _js({"connected": True, "avg": None, "range": 9.0, "margin": 1.0})
    assert _ts(f"{hint}({only_avg}, ['range', 'margin'])") is None
    assert _ts(f"{hint}({only_avg})") == "Sem média: complete uma volta"
    for rel in ("views/FocusModeView.tsx", "views/CompanionDashView.tsx"):
        assert "fuelMissingHint(fuelCtx, ['range', 'margin'])" in _source(rel), rel


def test_delta_e_tempo_de_volta_dizem_por_que_faltam() -> None:
    """interface/sem-dado-com-motivo: delta zero e um valor; tempo de volta zero e ausencia."""
    assert _ts(
        "[m.deltaMissingReason(null, true), m.deltaMissingReason(undefined, false), m.deltaMissingReason(0, true),"
        " m.deltaMissingReason(-0.2, false)]"
    ) == ["complete uma volta", "sem simulador conectado", None, None]
    assert _ts(
        "[m.lapMissingReason(null, true), m.lapMissingReason(0, true), m.lapMissingReason(null, false),"
        " m.lapMissingReason(83.4, true)]"
    ) == ["complete uma volta", "complete uma volta", "sem simulador conectado", None]


def test_dois_tracos_levam_o_motivo_no_title_e_numa_linha_visivel() -> None:
    """interface/sem-dado-com-motivo: componente com `title`, e linha visivel no Pit Wall e no celular."""
    comp = _source("components/NoData.tsx")
    assert "title={reason ?? undefined}" in comp and "aria-label={reason ? `sem dado: ${reason}` : undefined}" in comp
    assert "data-no-data-hint" in comp
    for rel in ("views/PitWallView.tsx", "views/CompanionDashView.tsx"):
        source = _source(rel)
        assert "<NoDataHint text={fuelMissingHint(fuelCtx, ['range', 'margin'])}" in source or "<NoDataHint text={fuelHint}" in source, rel
        assert "`Sem delta: ${deltaReason}`" in source, rel
        for field in ("range", "margin"):
            assert f"<NoData reason={{fuelMissingReason('{field}', fuelCtx)}} />" in source, (rel, field)
        assert "<NoData reason={lastLapReason}" in source and "<NoData reason={bestLapReason}" in source, rel
    pitwall = _source("views/PitWallView.tsx")
    assert "const fuelHint = fuelMissingHint(fuelCtx);" in pitwall
    assert "<NoData reason={fuelMissingReason('avg', fuelCtx)} />" in pitwall
    assert "<NoData reason={deltaReason} />" in pitwall
    for rel in ("views/FocusModeView.tsx", "views/AllInOneDashboardView.tsx"):
        assert "<NoData reason={fuelMissingReason('margin', fuelCtx)} />" in _source(rel), rel
    # tempos de volta do All-in-One: motivo no title e o mesmo formato das outras telas
    aio = _source("views/AllInOneDashboardView.tsx")
    for field in ("best_lap_sec", "last_lap_sec"):
        assert f"<NoData reason={{lapMissingReason(timing?.{field}, connected)}} text={{fmtLapTime(null)}} />" in aio
        assert f"fmtLapTime(timing?.{field})" in aio
    for rel in NUMBER_SCREENS:
        assert "best_lap_str" not in _source(rel) and "last_lap_str" not in _source(rel), rel


# --- interface/botao-sem-acao-desabilitado


def test_motivo_do_botao_de_box_desabilitado() -> None:
    """interface/botao-sem-acao-desabilitado: sem simulador, tudo; sem media, so o Abastecer."""
    no_sim = {"connected": False, "avg": 2.0}
    no_avg = {"connected": True, "avg": None}
    zero_avg = {"connected": True, "avg": 0}
    ready = {"connected": True, "avg": 2.0}
    actions = ["fuel_auto", "tires_all", "clear", "box_this_lap", "chat"]
    reason = "(a) => m.pitDisabledReason(a, {ctx})"
    sim_msg = "Sem simulador conectado: entre numa sessão do iRacing"
    avg_msg = "Sem média de consumo: complete uma volta"
    assert _ts(f"{_js(actions)}.map({reason.format(ctx=_js(no_sim))})") == [sim_msg] * 5
    assert _ts(f"{_js(actions)}.map({reason.format(ctx=_js(no_avg))})") == [avg_msg, None, None, None, None]
    assert _ts(f"{_js(actions)}.map({reason.format(ctx=_js(zero_avg))})") == [avg_msg, None, None, None, None]
    assert _ts(f"{_js(actions)}.map({reason.format(ctx=_js(ready))})") == [None] * 5
    # a tela e o servidor dizem o mesmo motivo
    assert pit_no_sim_error("iracing") == sim_msg + "."


def test_botoes_de_box_ficam_desabilitados_com_o_motivo_no_title() -> None:
    """interface/botao-sem-acao-desabilitado: Pit Wall e celular, servico e mensagem de chat."""
    pitwall = _source("views/PitWallView.tsx")
    assert "disabled={reason !== null}" in pitwall and "title={reason ?? spec.title}" in pitwall
    assert "disabled={pitReason('chat') !== null}" in pitwall
    assert "const pitReason = (action: string) => pitDisabledReason(action, fuelCtx);" in pitwall
    # nenhum botao de box sobrou fora da grade gerada
    assert pitwall.count("onPitAction({") == 2
    companion = _source("views/CompanionDashView.tsx")
    assert "disabled={reason !== null}" in companion and "title={reason ?? b.spec.title}" in companion
    assert companion.count("executePit(") == 2  # o reenvio com PIN e a grade; nenhum botao avulso
    assert "{pitHint}" in companion


def test_servidor_recusa_box_sem_simulador_e_nao_grava_aviso(app: RaceEngineerApp) -> None:
    """interface/botao-sem-acao-desabilitado: 409, `ok:false`, motivo em `error`, nada enviado, feed intacto."""
    app._latest_state = RaceState(connected=False)
    sent: list[Any] = []
    setattr(app.pit, "clear_all", lambda: sent.append("clear"))
    setattr(app.pit, "send_chat_macro", lambda n: sent.append(n))
    for body in ({"action": "clear"}, {"action": "chat", "macro": 2}, {"action": "box_this_lap"}):
        status, data = _post_pit(app, body)
        assert status == 409, body
        assert data == {"ok": False, "error": pit_no_sim_error("iracing"), "reason": "disconnected"}
    assert sent == []
    state = _payload(app, RaceState(connected=False))
    assert state["system_notices"] == [] and state["feed"] == []


def test_servidor_continua_recusando_entrada_invalida_antes_de_tudo(app: RaceEngineerApp) -> None:
    """interface/botao-sem-acao-desabilitado: tipo errado e 400 mesmo sem simulador; conectado, a acao sai."""
    app._latest_state = RaceState(connected=False)
    assert _post_pit(app, {"action": 7})[0] == 400
    assert _post_pit(app, {"action": "chat", "macro": "2"})[0] == 400
    app._latest_state = RaceState(connected=True)
    sent: list[str] = []
    setattr(app.pit, "clear_all", lambda: sent.append("clear"))
    status, data = _post_pit(app, {"action": "clear"})
    assert status == 200 and data["ok"] is True and data["message"] == "Serviços de box limpos."
    assert sent == ["clear"]
    assert [n["text"] for n in data["state"]["system_notices"]] == ["Serviços de box limpos."]


# --- interface/box-diz-o-que-faz


def test_botao_vermelho_se_chama_avisar_box_e_diz_o_que_faz() -> None:
    """interface/box-diz-o-que-faz: nome e `title` fieis ao que ele executa."""
    btn = _ts("m.BOX_CALL_BUTTON")
    assert btn["label"] == "Avisar box" and btn["action"] == "box_this_lap"
    assert "mensagem de chat nº 1 do iRacing aos outros pilotos" in btn["title"]
    assert "Não marca nenhum serviço" in btn["title"]
    pitwall = _source("views/PitWallView.tsx")
    assert "key === 'call' ? BOX_CALL_BUTTON" in pitwall
    assert "/> Box\n" not in pitwall


def test_avisar_box_so_envia_a_macro_um(app: RaceEngineerApp) -> None:
    """interface/box-diz-o-que-faz + box/chat-so-com-pedido: o botao envia a macro 1 e nao marca servico."""
    app._latest_state = RaceState(connected=True)
    calls: list[tuple[str, Any]] = []
    setattr(app.pit, "send_chat_macro", lambda n: calls.append(("macro", n)))
    for name in ("set_fuel", "change_all_tires", "change_tires", "clear_all", "clear_tires", "fast_repair", "tearoff_windshield"):
        setattr(app.pit, name, lambda *a, _n=name, **k: calls.append((_n, a)))
    status, data = _post_pit(app, {"action": "box_this_lap"})
    assert status == 200 and data["ok"] is True
    assert calls == [("macro", 1)]
    calls.clear()
    status, _ = _post_pit(app, {"action": "chat", "macro": 1})
    assert status == 200 and calls == [("macro", 1)]  # igual ao "1 Box"


# --- telemetria/desgaste-num-campo-so


@pytest.mark.parametrize(
    ("pit", "est", "stint", "want"),
    [
        (None, None, 0, (None, False)),
        (None, 87.4, 0, (87, True)),  # sem leitura: vale a estimativa
        (None, 87.6, 5, (88, True)),
        (82.0, 60.0, 9, (82, False)),  # leitura real do box ganha da estimativa
        (100.0, 91.0, 3, (91, True)),  # leitura de pneu novo ja gasto na pista
        (99.5, 98.9, 1, (99, True)),  # os dois limites, do lado que estima
        (99.4, 90.0, 5, (99, False)),  # leitura abaixo de 99,5 e leitura de verdade
        (100.0, 99.0, 5, (100, False)),  # estimativa em 99 ainda nao substitui
        (100.0, 91.0, 0, (100, False)),  # stint sem volta: pneu novo de fato
        (100.0, None, 5, (100, False)),
        (100.0, float("nan"), 5, (100, False)),
    ],
)
def test_desgaste_mostrado_leitura_do_box_ou_estimativa(pit, est, stint, want) -> None:
    """telemetria/desgaste-num-campo-so: quando vale a leitura e quando vale a estimativa."""
    assert display_tire_wear(pit, est, stint) == want


def test_ponte_manda_o_desgaste_pronto_em_cada_roda(app: RaceEngineerApp) -> None:
    """telemetria/desgaste-num-campo-so: `wear_pct` e `wear_estimated` nas quatro rodas, pela mesma conta."""
    state = RaceState(connected=True, is_on_track=True)
    state.tires.fl.last_pit_wear_pct = 80.0
    state.tires.fr.last_pit_wear_pct = 71.6
    tires = _payload(app, state)["tires"]
    for key in ("fl", "fr", "rl", "rr"):
        corner = getattr(state.tires, key)
        want = display_tire_wear(corner.last_pit_wear_pct, tires["estimated_wear_pct"], tires["stint_laps"])
        assert (tires[key]["wear_pct"], tires[key]["wear_estimated"]) == want, key
    assert (tires["fl"]["wear_pct"], tires["fl"]["wear_estimated"]) == (80, False)
    assert (tires["fr"]["wear_pct"], tires["fr"]["wear_estimated"]) == (72, False)
    # roda sem leitura do box: a estimativa do stint, marcada como estimativa
    assert tires["rl"]["wear_estimated"] is True and tires["rl"]["wear_pct"] == tires["estimated_wear_pct"]
    assert tires["rl"]["last_pit_wear_pct"] is None


def test_sem_simulador_a_roda_fica_sem_desgaste(app: RaceEngineerApp) -> None:
    """telemetria/desgaste-num-campo-so: desconectado nao ha stint para estimar; a tela mostra "--" com o motivo."""
    tires = _payload(app, RaceState(connected=False))["tires"]
    for key in ("fl", "fr", "rl", "rr"):
        assert (tires[key]["wear_pct"], tires[key]["wear_estimated"]) == (None, False), key
    assert _ts(f"m.tireWearView({_js(tires['fl'])}).text") == "--"
    # a ultima leitura do box continua valendo mesmo desconectado
    parked = RaceState(connected=False)
    parked.tires.fl.last_pit_wear_pct = 73.0
    fl = _payload(app, parked)["tires"]["fl"]
    assert (fl["wear_pct"], fl["wear_estimated"]) == (73, False)


def test_processo_dos_overlays_recebe_o_mesmo_desgaste(app: RaceEngineerApp) -> None:
    """telemetria/desgaste-num-campo-so + projeto/fluxo-estado-na-tela: o campo chega pela ponte."""
    state = RaceState(connected=True, is_on_track=True)
    state.tires.rr.last_pit_wear_pct = 64.0
    payload = _payload(app, state)
    host = RaceState()
    assert host.tires.fl.wear_pct is None and host.tires.fl.wear_estimated is False
    apply_bridge_messages_to_state(host, payload)
    assert (host.tires.rr.wear_pct, host.tires.rr.wear_estimated) == (64.0, False)
    assert host.tires.fl.wear_pct == float(payload["tires"]["fl"]["wear_pct"]) and host.tires.fl.wear_estimated is True
    assert host.tires.rr.last_pit_wear_pct == 64.0


def test_tela_mostra_a_estimativa_como_estimativa() -> None:
    """telemetria/desgaste-num-campo-so + alertas/desgaste-estimado: "~" e "est." no texto, e o `title` explica."""
    views = _ts(
        "[{wear_pct: 78.4, wear_estimated: true}, {wear_pct: 64, wear_estimated: false}, {wear_pct: null},"
        " {}, null, {wear_pct: 0, wear_estimated: false}].map(m.tireWearView)"
    )
    assert [v["text"] for v in views] == ["~78% est.", "64%", "--", "--", "--", "0%"]
    assert [v["short"] for v in views] == ["~78%", "64%", "--", "--", "--", "0%"]
    assert [v["estimated"] for v in views] == [True, False, False, False, False, False]
    assert views[0]["title"].startswith("Estimativa") and "só mede o desgaste quando o carro para no box" in views[0]["title"]
    assert views[1]["title"].startswith("Última leitura medida no box")
    assert views[2]["title"].startswith("Sem leitura ainda")


@pytest.mark.parametrize("rel", TIRE_SCREENS)
def test_telas_leem_so_o_desgaste_pronto(rel: str) -> None:
    """telemetria/desgaste-num-campo-so: nenhuma tela decide entre leitura e estimativa."""
    source = _source(rel)
    assert "estimated_wear_pct" not in source and "estimatedWearPct" not in source
    # a leitura crua so aparece no objeto vazio usado antes do primeiro estado
    assert source.count("last_pit_wear_pct") == source.count("last_pit_wear_pct: null")
    assert ".last_pit_wear_pct" not in source
    if rel != "views/FocusModeView.tsx":
        assert "tireWearView(corner)" in source and "{wearView.text}" in source
    else:
        assert "import { TireCell } from './PitWallView';" in source


# --- telemetria/margem-num-campo-so


def _race(level_l: float, laps_remain: int) -> RaceState:
    s = RaceState(connected=True, is_on_track=True, session_type="Race", session_laps_remain=laps_remain)
    s.session_state = 4
    s.timing.current_lap = 5
    s.timing.lap_dist_pct = 0.0
    s.timing.best_lap_time_sec = 90.0
    s.fuel.level_l = level_l
    s.fuel.avg_per_lap_l = 2.0
    s.fuel.laps_remaining = level_l / 2.0
    return s


def test_ponte_manda_a_margem_num_campo_so(app: RaceEngineerApp) -> None:
    """telemetria/margem-num-campo-so + overlays/margem-de-combustivel: em corrida, ate a bandeirada."""
    state = _race(level_l=26.0, laps_remain=10)
    fuel = _payload(app, state)["fuel"]
    assert "fuel_margin_laps" not in fuel
    assert fuel["margin_laps"] == round(display_fuel_margin_laps(state), 1) == 3.0
    short = _race(level_l=16.0, laps_remain=10)
    assert _payload(app, short)["fuel"]["margin_laps"] == -2.0


def test_margem_fora_de_corrida_segue_a_mesma_regra_em_todas_as_telas(app: RaceEngineerApp) -> None:
    """telemetria/margem-num-campo-so + overlays/margem-de-combustivel: treino com e sem limite de voltas."""
    practice = _race(level_l=26.0, laps_remain=32767)
    practice.session_type = "Practice"
    fuel = _payload(app, practice)["fuel"]
    assert fuel["margin_laps"] is None and "fuel_margin_laps" not in fuel
    quali = _race(level_l=10.0, laps_remain=2)
    quali.session_type = "Lone Qualify"
    fuel = _payload(app, quali)["fuel"]
    assert fuel["margin_laps"] == 3.0 == display_fuel_margin_laps(quali)


@pytest.mark.parametrize("rel", TIRE_SCREENS)
def test_telas_leem_a_margem_do_mesmo_campo(rel: str) -> None:
    """telemetria/margem-num-campo-so: Pit Wall, Modo Foco, celular e All-in-One leem `fuel.margin_laps`."""
    source = _source(rel)
    assert "fuel_margin_laps" not in source
    assert "fmtLapsSigned(fuel?.margin_laps)" in source
    assert "margin: fuel?.margin_laps," in source
    assert "fuel_margin_laps" not in _source("types/telemetry.ts")
