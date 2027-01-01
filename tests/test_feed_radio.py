"""Feed de radio: etiqueta por tipo, ouvir de novo, avisos de sistema fora da conversa e descarte com motivo."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
import shutil
import subprocess
import time
from types import SimpleNamespace
from typing import Any, Iterator

from aiohttp.test_utils import TestClient, TestServer
import pytest

from src.audio.alerts import PHRASE_BOOK, AlertPriority
from src.audio.voice_listener import DISCARD_REASONS, WakeWordVoiceListener
from src.main import RaceEngineerApp, _TelemetryLoopState
from src.rules.engine import RuleEvent
from src.telemetry.monitor import load_settings
from src.telemetry.state import RaceState
from src.ui import radio_feed
from src.ui.overlay_host import bridge_feed_items
from src.ui.web_bridge import _LAN_CONTROL_ROUTES, WebUIBridge

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend" / "src"


@pytest.fixture
def app(tmp_path: Path, monkeypatch) -> Iterator[RaceEngineerApp]:
    cfg = load_settings(ROOT / "config" / "settings.default.yaml")
    cfg["obs"] = {"enabled": False, "port": 14897}
    app = RaceEngineerApp(
        cfg, config_path=tmp_path / "settings.yaml", env_path=tmp_path / ".env", mode="mock", dry_run_audio=True,
        enable_voice=False,
    )
    app.latest_state.connected = True
    monkeypatch.setattr(app, "_current_radio_log_path", lambda: tmp_path / "radio.jsonl")
    yield app
    app.voice = None
    app.stop()


def _disk(tmp_path: Path) -> list[dict[str, Any]]:
    path = tmp_path / "radio.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _state(app: RaceEngineerApp) -> dict[str, Any]:
    return WebUIBridge(app, host="127.0.0.1", port=0).build_state_payload()


def _source(rel: str) -> str:
    return (SRC / rel).read_text(encoding="utf-8").replace("\r\n", "\n")


def _ts(expr: str) -> Any:
    """Avalia `expr` com as funcoes puras de `radioFeed.ts` em `r`."""
    node = shutil.which("node")
    assert node, "node e necessario para conferir as funcoes puras da interface"
    script = f"import * as r from './frontend/src/config/radioFeed.ts';console.log(JSON.stringify({expr}))"
    out = subprocess.run(
        [node, "--no-warnings", "--input-type=module-typescript", "-e", script],
        capture_output=True, text=True, encoding="utf-8", cwd=ROOT, timeout=30,
    )
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def _js(value: object) -> str:
    return json.dumps(value, ensure_ascii=False)


# --- interface/feed-etiqueta-por-tipo ----------------------------------------------------------


@pytest.mark.parametrize(
    ("kind", "key", "expected"),
    [
        ("pilot", None, "pilot"),
        ("radio", "ai_reply_12", "engineer"),
        ("radio", "feedback_not_understood", "engineer"),
        ("radio", "feedback_ai_offline", "engineer"),
        ("radio", "voice_sample_faber", "engineer"),
        ("radio", "replay_last", "engineer"),
        ("radio", "fuel_low", "alert"),
        ("radio", "coach_c3_120", "alert"),
        ("radio", None, "alert"),
        ("radio", "my_ai_reply_1", "alert"),  # so o prefixo conta
        ("pit", None, "system"),
        ("qualquer", "ai_reply_1", "system"),
    ],
)
def test_tipo_sai_do_kind_e_da_chave_da_fila(kind: str, key: str | None, expected: str) -> None:
    """interface/feed-etiqueta-por-tipo: Engenheiro, Piloto, Alerta ou Sistema."""
    assert radio_feed.feed_type(kind, key) == expected
    assert radio_feed.FEED_LABELS[expected] in ("Engenheiro", "Piloto", "Alerta", "Sistema")


def test_fala_tocada_entra_no_feed_sem_a_chave_interna(app, tmp_path: Path) -> None:
    """interface/feed-etiqueta-por-tipo: a tela recebe etiqueta e tipo; a chave fica so no arquivo."""
    app._on_radio_play("ai_reply_12", "Box nesta volta.")
    app._on_radio_play("fuel_low", "Combustível baixo.")
    app._on_radio_play("feedback_not_understood", "Não peguei, repete?")

    feed = app.get_recent_feed()
    assert [(f["type"], f["label"], f["tag"]) for f in feed] == [
        ("engineer", "Engenheiro", "ENGENHEIRO"),
        ("alert", "Alerta", "ALERTA"),
        ("engineer", "Engenheiro", "ENGENHEIRO"),
    ]
    shown = json.dumps(_state(app)["feed"], ensure_ascii=False)
    assert "ai_reply" not in shown and "fuel_low" not in shown and "feedback_" not in shown
    assert "RÁDIO" not in shown
    assert [r["key"] for r in _disk(tmp_path)] == ["ai_reply_12", "fuel_low", "feedback_not_understood"]
    assert [r["type"] for r in _disk(tmp_path)] == ["engineer", "alert", "engineer"]


def _ask(app: RaceEngineerApp, turn: int | None, key: str) -> None:
    """O que `handle_command(feed_turn=turn)` faz quando o estrategista gera a resposta `key`."""
    app._turn_local.feed_turn = turn
    try:
        app.strategist.on_reply_key(key)
    finally:
        del app._turn_local.feed_turn


def test_pergunta_e_resposta_levam_o_mesmo_turno_e_o_alerta_nenhum(app) -> None:
    """interface/feed-etiqueta-por-tipo: `turn` liga o pedido do piloto a resposta; `id` so cresce."""
    app._on_radio_play("ai_reply_1", "Fala sem pedido.")  # resposta sem pedido: sem turno
    first = app._add_feed("pilot", "PILOTO (VOZ)", "quanto combustível?")
    second = app._add_feed("pilot", "PILOTO", "e os pneus?")  # segunda pergunta antes de a primeira resposta tocar
    _ask(app, first, "ai_reply_2")
    _ask(app, second, "ai_reply_3")
    app._on_radio_play("yellow_flag", "Amarela na pista.")
    app._on_radio_play("feedback_wake_ack", "Fala, piloto.")
    app._on_radio_play("ai_reply_3", "Pneus bons.")  # as respostas tocam fora de ordem
    app._on_radio_play("ai_reply_2", "Dá pra 12 voltas.")
    app._add_feed("pit", "PIT", "Serviços de box limpos.")
    _ask(app, None, "ai_reply_4")  # pedido sem fala do piloto no feed (console)
    app._on_radio_play("ai_reply_4", "Outra fala solta.")
    app._on_radio_play("ai_reply_2", "Chave repetida.")  # o turno ja foi entregue

    assert (first, second) == (1, 2)
    feed = app.get_recent_feed()
    assert [f["turn"] for f in feed] == [None, 1, 2, None, None, 2, 1, None, None, None]
    ids = [f["id"] for f in feed]
    assert ids == sorted(ids) and len(set(ids)) == len(ids)
    assert [f["type"] for f in feed][7] == "system"


def test_resposta_que_nunca_tocou_nao_deixa_turno_para_a_proxima(app) -> None:
    """interface/feed-etiqueta-por-tipo: resposta cortada nao passa o turno dela a outra fala."""
    turn = app._add_feed("pilot", "PILOTO", "quanto combustível?")
    _ask(app, turn, "ai_reply_1")  # cortada por outra fala: nunca chega a `_on_radio_play`
    app._on_radio_play("ai_reply_2", "Resposta de outro pedido, sem fala do piloto.")
    assert app.get_recent_feed()[-1]["turn"] is None
    for n in range(40):  # o que nunca tocou nao se acumula
        _ask(app, turn, f"ai_reply_{100 + n}")
    assert len(app._turn_by_reply_key) == 16 and "ai_reply_139" in app._turn_by_reply_key


def test_pedido_inteiro_leva_o_turno_ate_a_resposta_falada(app) -> None:
    """interface/feed-etiqueta-por-tipo: do `handle_command` a fala tocada, passando pelo estrategista."""
    app._latest_state = RaceState(connected=True)
    turn = app._add_feed("pilot", "PILOTO", "limpa o box")
    assert app.handle_command("limpa o box", feed_turn=turn) is True
    replies = [(key, text) for key, text in _queued(app) if key.startswith("ai_reply_")]
    assert len(replies) == 1
    app._on_radio_play(*replies[0])
    last = app.get_recent_feed()[-1]
    assert (last["type"], last["turn"]) == ("engineer", turn)
    assert not hasattr(app._turn_local, "feed_turn")


def test_nome_do_piloto_fica_na_tela_e_fora_do_arquivo(app, tmp_path: Path) -> None:
    """alertas/nome-fora-do-disco: o campo novo do registro nao leva o nome para o disco."""
    previous = PHRASE_BOOK.driver_name
    PHRASE_BOOK.driver_name = "Allan"
    try:
        app._on_radio_play("ai_reply_7", "Allan, box configurado.")
        app._add_feed("pilot", "PILOTO (VOZ)", "aqui é o Allan")
    finally:
        PHRASE_BOOK.driver_name = previous
    written = (tmp_path / "radio.jsonl").read_text(encoding="utf-8")
    assert "Allan" not in written
    assert [r["text"] for r in _disk(tmp_path)] == ["piloto, box configurado.", "aqui é o piloto"]
    assert [f["text"] for f in _state(app)["feed"]] == ["Allan, box configurado.", "aqui é o Allan"]


def test_interface_antiga_usa_a_mesma_etiqueta() -> None:
    """interface/feed-etiqueta-por-tipo: o prefixo da janela PySide6 sai do tipo, nao da chave."""
    assert radio_feed.feed_prefix({"kind": "radio", "type": "engineer"}) == "ENGENHEIRO"
    assert radio_feed.feed_prefix({"kind": "radio", "type": "alert"}) == "ALERTA"
    assert radio_feed.feed_prefix({"kind": "pilot"}) == "PILOTO"
    assert radio_feed.feed_prefix({"kind": "pit"}) == "SISTEMA"
    window = (ROOT / "src" / "ui" / "desktop" / "window.py").read_text(encoding="utf-8")
    assert 'prefix = f"[{feed_prefix(item)}]"' in window and '"[ENG]"' not in window


def test_etiquetas_iguais_no_python_e_na_interface() -> None:
    """interface/feed-etiqueta-por-tipo: as duas listas de etiquetas e de chaves do engenheiro sao iguais."""
    assert _ts("r.FEED_LABELS") == radio_feed.FEED_LABELS
    source = _source("config/radioFeed.ts")
    for prefix in radio_feed.ENGINEER_KEY_PREFIXES:
        assert f"'{prefix}'" in source


def test_etiqueta_na_interface_inclusive_de_registro_antigo() -> None:
    """interface/feed-etiqueta-por-tipo: "RÁDIO · chave" gravado antes vira Engenheiro ou Alerta na tela."""
    rows = [
        {"kind": "radio", "type": "engineer", "tag": "ENGENHEIRO"},
        {"kind": "radio", "type": "alert", "tag": "ALERTA"},
        {"kind": "radio", "tag": "RÁDIO · ai_reply_12"},
        {"kind": "radio", "tag": "RÁDIO · feedback_wake_ack"},
        {"kind": "radio", "tag": "RÁDIO · fuel_low"},
        {"kind": "radio", "tag": "RADIO"},
        {"kind": "radio", "tag": "ALERTA", "key": "ai_reply_3"},
        {"kind": "pilot", "tag": "PILOTO (VOZ)"},
        {"kind": "pit", "tag": "AUTO-FUEL"},
        {"kind": "radio", "type": "inventado", "tag": "RÁDIO · replay_last"},
        {},
    ]
    assert _ts(f"{_js(rows)}.map(r.feedLabel)") == [
        "Engenheiro", "Alerta", "Engenheiro", "Engenheiro", "Alerta", "Alerta", "Engenheiro", "Piloto", "Sistema",
        "Engenheiro", "Sistema",
    ]
    assert _ts("r.feedLabel(null)") == "Sistema"
    audit = {"kind": "qa_audit", "source": "local", "question": "a", "reply": "b"}
    assert _ts(f"r.recordLabel({_js(audit)})") == "Pergunta e resposta · local"
    assert _ts(f"r.recordLabel({_js(rows[2])})") == "Engenheiro"


@pytest.mark.parametrize("view", ["views/PitWallView.tsx", "views/FocusModeView.tsx"])
def test_telas_mostram_a_etiqueta_e_nao_a_tag(view: str) -> None:
    """interface/feed-etiqueta-por-tipo: Pit Wall e historico do Modo Foco."""
    source = _source(view)
    assert "feedLabel(item)" in source
    assert "item.tag" not in source


def test_aba_radio_da_telemetria_mostra_a_etiqueta() -> None:
    """interface/feed-etiqueta-por-tipo: o registro salvo da sessao tambem nao mostra a chave."""
    source = _source("views/TelemetryView.tsx")
    assert "recordLabel(row)" in source and "row.tag" not in source


def test_previa_do_obs_nao_traz_chave_interna(app) -> None:
    """interface/feed-etiqueta-por-tipo: os dados do overlay do OBS levam a etiqueta."""
    app._add_feed("pilot", "PILOTO (VOZ)", "box?")
    app._on_radio_play("ai_reply_5", "Box limpo.")
    snap = app.get_apex_live_snapshot()
    assert snap["last_reply"] == {
        "tag": "ENGENHEIRO", "text": "Box limpo.", "time": snap["last_reply"]["time"], "type": "engineer", "id": 2,
        "turn": None,
    }
    assert (snap["last_pilot"]["type"], snap["last_pilot"]["turn"], snap["last_pilot"]["id"]) == ("pilot", 1, 1)
    server = (ROOT / "src" / "obs" / "overlay_server.py").read_text(encoding="utf-8")
    assert "RÁDIO · ai_reply" not in server


# --- interface/ouvir-de-novo -------------------------------------------------------------------


def _queued(app: RaceEngineerApp) -> list[tuple[str, str]]:
    return [(item.key, item.text) for item in list(app.audio._queue.queue) if item is not None]


def test_ouvir_de_novo_poe_a_ultima_fala_do_engenheiro_na_fila(app) -> None:
    """interface/ouvir-de-novo e voz/chave-sem-repeticao: chave fixa, segundo pedido recusado."""
    assert app.audio._worker is None  # a fila nao anda sozinha neste teste
    assert app.replay_last_engineer() == "empty" and _queued(app) == []

    app._add_feed("pilot", "PILOTO", "quanto combustível?")
    app._add_feed("pit", "PIT", "Serviços de box limpos.")
    app._on_radio_play("fuel_low", "Combustível baixo.")
    assert app.replay_last_engineer() == "empty"  # alerta e aviso de sistema nao sao fala do engenheiro

    app._on_radio_play("ai_reply_1", "Dá pra 12 voltas.")
    app._on_radio_play("yellow_flag", "Amarela na pista.")  # alerta depois nao muda a fala repetida
    assert app.replay_last_engineer() == "ok"
    assert _queued(app) == [("replay_last", "Dá pra 12 voltas.")]

    assert app.replay_last_engineer() == "busy"  # a repeticao ainda esta na fila
    assert _queued(app) == [("replay_last", "Dá pra 12 voltas.")]


def test_repeticao_tocada_entra_no_feed_e_fica_fora_do_contexto_da_ia(app, monkeypatch) -> None:
    """interface/ouvir-de-novo: o feed prova a fala; a IA nao ganha o texto de novo como aviso do radio."""
    callouts: list[str] = []
    monkeypatch.setattr(app.strategist, "record_radio_callout", lambda _s, key, _t: callouts.append(key))
    app._on_radio_play("fuel_low", "Combustível baixo.")
    app._on_radio_play(radio_feed.REPLAY_KEY, "Dá pra 12 voltas.")

    last = app.get_recent_feed()[-1]
    assert (last["type"], last["label"], last["replay"], last["turn"]) == ("engineer", "Engenheiro", True, None)
    assert "replay" not in app.get_recent_feed()[0]
    assert callouts == ["fuel_low"]


def test_pedido_de_repeticao_usa_resposta_ao_piloto_na_fila(app, monkeypatch) -> None:
    """interface/ouvir-de-novo: categoria `ai`, sem cooldown proprio, para nao cair no cooldown global."""
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(app.audio, "enqueue_tts", lambda **kw: calls.append(kw) or True)
    app._on_radio_play("feedback_wake_ack", "Fala, piloto.")
    assert app.replay_last_engineer() == "ok"
    assert calls == [
        {
            "text": "Fala, piloto.", "key": "replay_last", "priority": AlertPriority.NORMAL, "cooldown_sec": 0.0,
            "category": "ai",
        }
    ]


def test_rota_de_repeticao_responde_404_200_e_409(app) -> None:
    """interface/ouvir-de-novo: sem fala 404, aceita 200, repetida na fila 409."""
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)

    async def _go() -> list[tuple[int, bool]]:
        out: list[tuple[int, bool]] = []
        async with TestClient(TestServer(bridge._create_aiohttp_app())) as cli:
            for step in ("vazio", "ok", "repetido"):
                if step == "ok":
                    app._on_radio_play("ai_reply_1", "Box nesta volta.")
                r = await cli.post("/api/radio/replay")
                out.append((r.status, bool((await r.json()).get("ok"))))
        return out

    assert asyncio.run(_go()) == [(404, False), (200, True), (409, False)]
    assert _queued(app) == [("replay_last", "Box nesta volta.")]


def test_repeticao_pela_rede_local_exige_controles_e_pin(app, monkeypatch) -> None:
    """interface/ouvir-de-novo e interface/lan-comanda-com-pin: a rota nova esta na lista de controle."""
    assert ("POST", "/api/radio/replay") in _LAN_CONTROL_ROUTES
    app._on_radio_play("ai_reply_1", "Box nesta volta.")
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)
    monkeypatch.setattr("src.ui.web_bridge.is_loopback_remote", lambda _remote: False)

    async def _go() -> None:
        async with TestClient(TestServer(bridge._create_aiohttp_app())) as cli:
            r = await cli.post("/api/radio/replay")
            assert r.status == 403 and (await r.json()).get("read_only") is True

            app.apply_settings_update({"companion": {"allow_controls": True}, "_silent": True})
            pin = str(bridge._get_companion_cfg()["pin"])
            assert len(pin) == 4
            r = await cli.post("/api/radio/replay")
            assert r.status == 403
            wrong = "0000" if pin != "0000" else "9999"
            r = await cli.post("/api/radio/replay", headers={"X-Apex-Pin": wrong})
            assert r.status == 403
            assert _queued(app) == []  # toda recusa deixou a fila como estava

            r = await cli.post("/api/radio/replay", headers={"X-Apex-Pin": pin})
            assert r.status == 200

    asyncio.run(_go())
    assert _queued(app) == [("replay_last", "Box nesta volta.")]


def test_botao_fica_so_na_ultima_fala_do_engenheiro() -> None:
    """interface/ouvir-de-novo: a posicao do botao, com alerta e piloto depois da fala."""
    feed = [
        {"kind": "radio", "type": "engineer", "text": "primeira"},
        {"kind": "pilot", "type": "pilot", "text": "pergunta"},
        {"kind": "radio", "type": "engineer", "text": "segunda"},
        {"kind": "radio", "type": "alert", "text": "amarela"},
        {"kind": "radio", "type": "engineer", "text": "  "},
    ]
    assert _ts(f"r.lastEngineerIndex({_js(feed)})") == 2
    assert _ts(f"r.lastEngineerIndex({_js(feed[3:])})") == -1
    assert _ts("[r.lastEngineerIndex([]), r.lastEngineerIndex(null)]") == [-1, -1]
    assert _ts("[r.REPLAY_LABEL, r.REPLAY_HINT]") == ["Ouvir de novo", "ou diga “repete”"]
    assert _ts(f"r.replayTarget({_js(feed)})") == feed[2]
    assert _ts(f"[r.replayTarget({_js(feed[3:])}), r.replayTarget(null)]") == [None, None]


def test_telas_tem_o_botao_e_a_dica_de_voz() -> None:
    """interface/ouvir-de-novo: Pit Wall e historico do Modo Foco; o erro aparece no proprio lugar."""
    pit_wall, focus = _source("views/PitWallView.tsx"), _source("views/FocusModeView.tsx")
    assert "{idx === replayIdx && <ReplayButton />}" in pit_wall
    assert "const replayIdx = lastEngineerIndex(feed);" in pit_wall
    assert "{item === replayItem && <ReplayButton getPin={getPin} disabled={!allowControls} />}" in focus
    # a fala entra no historico do Modo Foco mesmo com mais de 12 mensagens depois dela
    assert "const replayItem = replayTarget(feed);" in focus
    assert (
        "const historyRows = replayItem && !historyFeed.includes(replayItem) ? [replayItem, ...historyFeed] : historyFeed;"
        in focus
    )
    assert "historyRows.map((item, idx) => (" in focus
    button = _source("components/RadioFeedExtras.tsx")
    assert "{REPLAY_LABEL}" in button and "{REPLAY_HINT}" in button
    assert "requestRadioReplay(getPin?.())" in button
    assert 'role="alert"' in button and "var(--accent-bad)" in button
    assert "'/api/radio/replay'" in _source("config/radioFeed.ts")


# --- interface/aviso-de-sistema-fora-da-conversa -----------------------------------------------


def test_aviso_de_sistema_sai_em_system_notices_e_nao_no_feed(app) -> None:
    """interface/aviso-de-sistema-fora-da-conversa: `feed` guarda so Piloto, Engenheiro e Alerta."""
    app._add_feed("pilot", "PILOTO", "limpa o box")
    app.apply_settings_update({"audio": {"volume": 41}})  # sem `_silent`: gera "Configurações atualizadas"
    app._add_feed("pit", "PIT", "Serviços de box limpos.")
    app._on_radio_play("ai_reply_1", "Box limpo.")
    app._on_radio_play("fuel_low", "Combustível baixo.")

    state = _state(app)
    assert [f["type"] for f in state["feed"]] == ["pilot", "engineer", "alert"]
    assert [f["text"] for f in state["system_notices"]] == [
        "Configurações atualizadas e salvas.", "Serviços de box limpos.",
    ]
    assert all(f["type"] == "system" and f["label"] == "Sistema" for f in state["system_notices"])
    assert state["race_control"] == []


def test_avisos_de_sistema_nao_empurram_a_conversa_e_ficam_nos_12_ultimos(app) -> None:
    """interface/aviso-de-sistema-fora-da-conversa: os dois lados do limite de 12."""
    app._on_radio_play("ai_reply_1", "Box limpo.")
    for n in range(12):
        app.add_system_notice("PIT", f"aviso {n}")
    assert len(_state(app)["system_notices"]) == 12 and _state(app)["system_notices"][0]["text"] == "aviso 0"
    app.add_system_notice("PIT", "aviso 12")
    state = _state(app)
    assert [f["text"] for f in state["system_notices"]][0::11] == ["aviso 1", "aviso 12"]
    assert [f["text"] for f in state["feed"]] == ["Box limpo."]
    for n in range(80):  # fila propria: nem 80 avisos tiram a conversa nem o alvo do "Ouvir de novo"
        app.add_system_notice("PIT", f"mais {n}")
    assert [f["text"] for f in _state(app)["feed"]] == ["Box limpo."]
    assert radio_feed.last_engineer(app.get_recent_feed())["text"] == "Box limpo."


def test_simulador_conectado_e_encerrado_viram_aviso_de_sistema(app, tmp_path: Path, monkeypatch) -> None:
    """interface/aviso-de-sistema-fora-da-conversa: sairam da Direcao de Prova; nao gravam no laco da telemetria."""
    monkeypatch.setattr(app, "_warmup_local_voice_async", lambda: None)
    loop = _TelemetryLoopState()
    app._session_stage(loop, RaceState(connected=True, track_name="Interlagos"), 1.0)
    app._session_stage(loop, RaceState(connected=False), 2.0)

    notices = _state(app)["system_notices"]
    assert [(n["tag"], n["text"]) for n in notices] == [
        ("SIMULADOR", "Simulador conectado · Interlagos"),
        ("SIMULADOR", "Simulador encerrado · aguardando a próxima sessão"),
    ]
    assert app.get_race_control_log() == [] and _disk(tmp_path) == []
    # nao e acao do piloto nem do box: o overlay do Apex AI nao mostra como ultima acao nem acorda
    snap = app.get_apex_live_snapshot()
    assert snap["last_action"] is None and snap["last_activity_ts"] == 0.0
    app._add_feed("pit", "PIT", "Serviços de box limpos.")
    assert app.get_apex_live_snapshot()["last_action"]["text"] == "Serviços de box limpos."


def test_destaque_do_modo_foco_e_resposta_ao_lado_da_frase_ignoram_aviso_de_sistema(app) -> None:
    """interface/aviso-de-sistema-fora-da-conversa: a ultima mensagem nunca e um aviso de sistema."""
    focus = _source("views/FocusModeView.tsx")
    assert (
        "() => [...feed].reverse().find((m) => feedTypeOf(m) === 'engineer' || feedTypeOf(m) === 'alert') ?? null,"
        in focus
    )
    assert "m.kind !== 'pilot'" not in focus
    # a legenda de voz (voiceState.replyLine) le o ultimo item de `feed`, que ja vem sem os avisos
    app._on_radio_play("ai_reply_1", "Box limpo.")
    app.add_system_notice("CONFIG", "Configurações atualizadas e salvas.")
    assert _state(app)["feed"][-1]["text"] == "Box limpo."


def test_telas_mostram_a_linha_sistema_fora_da_conversa() -> None:
    """interface/aviso-de-sistema-fora-da-conversa: Pit Wall e historico do Modo Foco."""
    pit_wall, focus = _source("views/PitWallView.tsx"), _source("views/FocusModeView.tsx")
    line = "<SystemNoticeLine notices={state?.system_notices}"
    assert line in pit_wall and line in focus
    # no Pit Wall a linha vem depois de fechar a lista da conversa, nao dentro dela
    assert pit_wall.index(line) > pit_wall.index("feed.map((item, idx) => {")
    assert pit_wall.index(line) < pit_wall.index("{QUICK_PROMPTS.map((q) => (")
    notices = [{"text": "a", "time": "1"}, {"text": "b", "time": "2"}]
    assert _ts(f"r.latestSystemNotice({_js(notices)})") == {"text": "b", "time": "2"}
    assert _ts("[r.latestSystemNotice([]), r.latestSystemNotice(undefined)]") == [None, None]


def test_processo_dos_overlays_le_a_ultima_acao_dos_avisos() -> None:
    """interface/aviso-de-sistema-fora-da-conversa e projeto/fluxo-estado-na-tela: o overlay nao perde a acao."""
    msg = {"feed": [{"kind": "pilot", "text": "a"}], "system_notices": [{"kind": "pit", "text": "b"}]}
    assert [it["kind"] for it in bridge_feed_items(msg) or []] == ["pilot", "pit"]
    assert bridge_feed_items({"feed": [{"kind": "pilot"}]}) == [{"kind": "pilot"}]
    assert bridge_feed_items({"feed": [], "system_notices": "x"}) == []
    assert bridge_feed_items({"type": "fast"}) is None


# --- interface/direcao-de-prova-so-bandeira-e-penalidade ---------------------------------------


def test_direcao_de_prova_recebe_so_bandeira_e_incidentes(app, monkeypatch) -> None:
    """interface/direcao-de-prova-so-bandeira-e-penalidade: os outros alertas das regras ficam de fora."""
    ids = [
        "yellow_flag", "fuel_low", "blue_flag", "best_lap", "white_flag", "rain_starting", "black_flag",
        "pit_limiter_off", "incident_warning", "rival_ahead_pit", "incident_near_limit", "rejoin_hold", "fuel_critical",
    ]
    events = [RuleEvent(i, AlertPriority.NORMAL, f"motivo {i}", 0.0) for i in ids]
    monkeypatch.setattr(app.rules, "evaluate", lambda _state: events)
    app._rules_stage(RaceState(connected=True))
    assert [e["text"] for e in app.get_race_control_log()] == [
        "MOTIVO YELLOW_FLAG", "MOTIVO BLUE_FLAG", "MOTIVO WHITE_FLAG", "MOTIVO BLACK_FLAG",
        "MOTIVO INCIDENT_WARNING", "MOTIVO INCIDENT_NEAR_LIMIT",
    ]


def test_box_chat_e_configuracao_nao_entram_na_direcao_de_prova(app, monkeypatch) -> None:
    """interface/direcao-de-prova-so-bandeira-e-penalidade: comando de box, macro e configuracao viram aviso de sistema."""
    app._latest_state = RaceState(connected=True)
    monkeypatch.setattr(app.pit, "send_chat_macro", lambda _n: object())
    assert app.handle_command("/chat 3") is True
    assert app.handle_command("/pit clear") is True
    app.apply_settings_update({"audio": {"volume": 33}})
    assert app.get_race_control_log() == []
    texts = [n["text"] for n in _state(app)["system_notices"]]
    assert "Macro de chat 3 enviada." in texts and "Configurações atualizadas e salvas." in texts
    assert len(texts) == 3


def test_clique_de_box_da_interface_nao_entra_na_direcao_de_prova(app) -> None:
    """interface/direcao-de-prova-so-bandeira-e-penalidade: `POST /api/pit` so gera aviso de sistema."""
    app._latest_state = RaceState(connected=True)
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)

    async def _go() -> dict[str, Any]:
        async with TestClient(TestServer(bridge._create_aiohttp_app())) as cli:
            r = await cli.post("/api/pit", json={"action": "clear"})
            assert r.status == 200
            return (await r.json())["state"]

    state = asyncio.run(_go())
    assert state["race_control"] == [] and state["feed"] == []
    assert [n["text"] for n in state["system_notices"]] == ["Serviços de box limpos."]


def test_so_as_regras_escrevem_na_direcao_de_prova() -> None:
    """interface/direcao-de-prova-so-bandeira-e-penalidade: nenhuma tela grava nela, nem a interface antiga."""
    callers = []
    for path in (ROOT / "src").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        callers += [path.name] * text.count(".add_race_control_event(")
    assert callers == ["main.py"]
    window = (ROOT / "src" / "ui" / "desktop" / "window.py").read_text(encoding="utf-8")
    assert 'self.app._add_feed("pit", "PIT", f"Box confirmado: {liters_txt} e quatro pneus.")' in window


def test_pit_wall_mantem_a_direcao_de_prova_lendo_race_control() -> None:
    """interface/direcao-de-prova-so-bandeira-e-penalidade: o painel continua lendo so `race_control`."""
    source = _source("views/PitWallView.tsx")
    panel = source[source.index("Direção de Prova"):]
    panel = panel[: panel.index("</section>")]
    assert "state?.race_control" in panel and "system_notices" not in panel and "feed" not in panel


# --- interface/descarte-discreto-com-motivo ----------------------------------------------------


# A escuta vista pela ponte: so os atributos que o estado publico le
_FAKE_VOICE: dict[str, Any] = dict(
    status="listening", status_detail="", mic_error="", missing_mic=None, is_running=True, mode="wake_word",
    stt_provider="whisper", groq_whisper_auto=True, whisper_model="small", active_stt_engine="whisper_local",
    wake_words=["apex"], mic_device=None, energy_threshold=0.015, silence_timeout_sec=0.9, last_heard="",
    last_heard_age_sec=None, last_rms=0.0, stop=lambda: None,
)


def _voice(reason: str = "sem_palavra_de_chamada", heard: str = "vamos almoçar", at: float | None = None) -> Any:
    return SimpleNamespace(last_discard={"reason": reason, "heard": heard, "at": time.time() if at is None else at})


def test_todo_motivo_da_escuta_tem_texto_por_extenso() -> None:
    """interface/descarte-discreto-com-motivo: a lista da escuta e a dos textos sao a mesma."""
    assert set(radio_feed.DISCARD_REASON_LABELS) == set(DISCARD_REASONS)
    assert radio_feed.DISCARD_REASON_LABELS == {
        "sem_palavra_de_chamada": "sem a palavra de chamada",
        "audio_curto": "áudio curto demais",
        "transcricao_vazia": "não deu para entender",
        "eco": "eco da fala do engenheiro",
    }


@pytest.mark.parametrize(("age", "visible"), [(0.0, True), (29.9, True), (30.0, True), (30.2, False), (-5.0, False)])
def test_descarte_aparece_por_30_segundos(age: float, visible: bool) -> None:
    """interface/descarte-discreto-com-motivo: os dois lados do prazo."""
    now = 1_000_000.0
    view = radio_feed.discard_view(_voice(at=now - age), now=now)
    assert (view is not None) is visible
    if view is not None:
        assert view == {
            "reason": "sem_palavra_de_chamada", "reason_label": "sem a palavra de chamada",
            "heard": "vamos almoçar", "age_sec": age,
        }


@pytest.mark.parametrize(
    ("heard_age", "visible"), [(None, True), (25.0, True), (10.0, True), (9.9, False), (0.0, False), (True, True)]
)
def test_descarte_some_quando_uma_frase_e_aceita_depois(heard_age: Any, visible: bool) -> None:
    """interface/descarte-discreto-com-motivo: repetiu com a palavra de chamada e valeu, a linha sai."""
    now = 1_000.0
    voice = _voice(at=now - 10.0)
    voice.last_heard_age_sec = heard_age
    assert (radio_feed.discard_view(voice, now=now) is not None) is visible


def test_texto_descartado_fica_fora_do_estado_com_o_painel_da_rede_ligado(app) -> None:
    """interface/descarte-discreto-com-motivo: com o Companion ligado o `state` sai sem PIN; vai so o motivo."""
    assert radio_feed.discard_view(_voice(), share_heard=False)["heard"] == ""
    fake = SimpleNamespace(**{**_FAKE_VOICE, "last_discard": _voice().last_discard})
    setattr(app, "voice", fake)
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)
    assert bridge.build_state_payload()["voice"]["last_discard"]["heard"] == "vamos almoçar"
    app.settings.setdefault("companion", {})["enabled"] = True
    got = bridge.build_state_payload()["voice"]["last_discard"]
    assert (got["heard"], got["reason_label"]) == ("", "sem a palavra de chamada")
    assert "vamos almoçar" not in json.dumps(bridge.build_state_payload(), ensure_ascii=False)


@pytest.mark.parametrize(
    "voice",
    [
        None,
        SimpleNamespace(),
        SimpleNamespace(last_discard=None),
        SimpleNamespace(last_discard="eco"),
        SimpleNamespace(last_discard={"reason": "inventado", "heard": "x", "at": 10.0}),
        SimpleNamespace(last_discard={"reason": "eco", "heard": "x", "at": "ontem"}),
        SimpleNamespace(last_discard={"reason": "eco", "heard": "x", "at": True}),
    ],
)
def test_descarte_ausente_ou_malformado_nao_aparece(voice: Any) -> None:
    """interface/descarte-discreto-com-motivo: sem descarte, motivo desconhecido ou hora invalida."""
    assert radio_feed.discard_view(voice, now=10.0) is None


def test_descarte_da_escuta_real_chega_ao_estado_e_nao_ao_feed_nem_ao_arquivo(app, tmp_path: Path) -> None:
    """interface/descarte-discreto-com-motivo: `voice.last_discard` no `state`; fora do feed e do disco."""
    listener = WakeWordVoiceListener(mode="wake_word", stt_provider="google", on_command=lambda _c: None)
    assert radio_feed.discard_view(listener) is None
    listener._discard("audio_curto")
    view = radio_feed.discard_view(listener)
    assert view is not None and (view["reason_label"], view["heard"]) == ("áudio curto demais", "")

    fake = SimpleNamespace(**{**_FAKE_VOICE, "last_discard": _voice().last_discard})
    setattr(app, "voice", fake)
    state = _state(app)
    got = state["voice"]["last_discard"]
    assert (got["reason"], got["reason_label"], got["heard"]) == (
        "sem_palavra_de_chamada", "sem a palavra de chamada", "vamos almoçar",
    )
    assert 0.0 <= got["age_sec"] <= 5.0
    assert state["feed"] == [] and state["system_notices"] == [] and _disk(tmp_path) == []
    assert state["voice"]["last_heard"] == ""  # interface/frase-ouvida-com-a-resposta: o aceito segue separado

    fake.last_discard["at"] = time.time() - 31.0
    assert _state(app)["voice"]["last_discard"] is None


def test_sem_escuta_o_estado_traz_descarte_nulo(app) -> None:
    """interface/descarte-discreto-com-motivo: voz desligada nao quebra o estado."""
    assert _state(app)["voice"]["last_discard"] is None  # escuta criada e sem nenhum descarte
    setattr(app, "voice", None)
    assert _state(app)["voice"]["last_discard"] is None


def test_linha_do_descarte_na_interface() -> None:
    """interface/descarte-discreto-com-motivo: texto entre aspas quando houver, e o motivo que o app mandou."""
    cases = [
        {"reason": "sem_palavra_de_chamada", "reason_label": "sem a palavra de chamada", "heard": " vamos almoçar "},
        {"reason": "audio_curto", "reason_label": "áudio curto demais", "heard": ""},
        {"reason": "eco", "reason_label": "", "heard": "box"},
        None,
    ]
    assert _ts(f"{_js(cases)}.map(r.discardLine)") == [
        "Ouvi “vamos almoçar” e descartei: sem a palavra de chamada",
        "Ouvi algo e descartei: áudio curto demais",
        None,
        None,
    ]


def test_telas_mostram_o_descarte_discreto() -> None:
    """interface/descarte-discreto-com-motivo: Pit Wall e Modo Foco, fora da lista da conversa."""
    line = "<DiscardNote discard={state?.voice.last_discard}"
    assert line in _source("views/PitWallView.tsx") and line in _source("views/FocusModeView.tsx")
    note = _source("components/RadioFeedExtras.tsx")
    assert "const line = discardLine(discard);" in note and "if (!line) return null;" in note
    assert "italic text-app-muted" in note
