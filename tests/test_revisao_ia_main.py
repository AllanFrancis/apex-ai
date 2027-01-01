"""Revisao geral, tarefa T6: chaves de IA, .env, sessao trocada no meio da pergunta e gravacao das configuracoes."""

from __future__ import annotations

import copy
import json
import logging
import os
from pathlib import Path
import threading

import pytest
import yaml

from src import main as main_mod
from src.actions.command_router import CommandAction
from src.ai import env_config
from src.ai.env_config import (
    is_malformed_api_key,
    mask_api_key,
    normalize_api_key,
    normalize_api_keys,
    redact_api_keys,
    save_env_api_key,
    save_env_api_keys,
)
from src.ai.providers import DEFAULT_OLLAMA_BASE_URL, PROVIDER_MAP, classify_provider_error
from src.ai.strategist import RaceStrategist, StrategyResponse
from src.main import RaceEngineerApp
from src.telemetry.mock_client import MockTelemetryClient
from src.telemetry.monitor import load_settings
from src.telemetry.state import RaceState

ROOT = Path(__file__).resolve().parents[1]
GOOD, GOOD2 = "gsk_TESTE1111", "gsk_TESTE2222"
BAD_KEYS = [
    "gsk_TESTE1111\r\nTESTE2222",
    "gsk_TESTE1111\nTESTE2222",
    "gsk_TESTE 1111",
    "gsk_TESTE\t1111",
    "gsk_TESTE\x001111",
    "gsk_TESTE\x7f1111",
]
QUESTION = "vale a pena forcar agora?"
OK = '{"reply":"Na escuta.","actions":[]}'


@pytest.fixture
def app(tmp_path: Path):
    cfg = load_settings(ROOT / "config" / "settings.default.yaml")
    cfg["obs"] = {"enabled": False, "port": 14893}
    app = RaceEngineerApp(
        cfg, config_path=tmp_path / "settings.yaml", mode="mock", dry_run_audio=True, enable_voice=False
    )
    yield app
    app.stop()


def _saved(app: RaceEngineerApp) -> dict:
    return yaml.safe_load(app.config_path.read_text(encoding="utf-8"))


def _groq_only(monkeypatch, reply) -> RaceStrategist:
    """Estrategista so com a Groq; `reply` e chamado no lugar da rede e devolve o texto ou levanta."""
    strat = RaceStrategist(provider_priority=["groq"], provider_keys={"groq": [GOOD]})
    monkeypatch.setattr(strat._openai_client, "chat_completion", lambda **_kw: reply())
    return strat


# --- ia/chave-com-espaco-e-recusada ------------------------------------------------------------


@pytest.mark.parametrize("bad", BAD_KEYS)
def test_chave_com_espaco_e_recusada_em_todas_as_entradas(bad: str, tmp_path: Path) -> None:
    """ia/chave-com-espaco-e-recusada: nao vira chave, nao entra no estrategista nem no .env."""
    assert is_malformed_api_key(bad) is True
    assert normalize_api_key(bad) == ""
    assert normalize_api_keys([bad, GOOD]) == [GOOD]

    strat = RaceStrategist(provider_priority=["groq"], provider_keys={"groq": [bad, GOOD]})
    assert strat.get_provider_keys("groq") == [GOOD]
    strat.configure_providers(provider_keys={"groq": [bad]})
    assert strat.get_provider_keys("groq") == []

    env = tmp_path / ".env"
    assert save_env_api_keys("GROQ_API_KEY", [bad, GOOD], env) == [GOOD]
    assert env.read_text(encoding="utf-8").splitlines()[-1] == f"GROQ_API_KEY={GOOD}"
    assert save_env_api_key("XAI_API_KEY", bad, env) == ""
    assert "TESTE2222" not in env.read_text(encoding="utf-8") and "1111\n" in env.read_text(encoding="utf-8")


@pytest.mark.parametrize("ok", [f"  {GOOD}\r\n", f'"{GOOD}"', f"\t'{GOOD}' "])
def test_chave_com_espaco_so_nas_pontas_continua_valendo(ok: str) -> None:
    """ia/chave-com-espaco-e-recusada: o outro lado do limite; pontas sao limpas como antes."""
    assert is_malformed_api_key(ok) is False
    assert normalize_api_key(ok) == GOOD
    assert is_malformed_api_key(None) is False and is_malformed_api_key("sua_chave_aqui") is False


@pytest.mark.parametrize("bad", BAD_KEYS[:3])
def test_salvar_chave_com_espaco_recusa_o_pedido_inteiro_com_mensagem(app, bad: str) -> None:
    """ia/chave-com-espaco-e-recusada: a interface recebe a mensagem e nada do pedido e aplicado."""
    volume_before = app.audio.volume_pct
    for ai_patch in (
        {"providers": {"groq": {"add_keys": [GOOD, bad]}}},
        {"providers": {"groq": {"api_key": bad}}},
        {"api_key": bad},
    ):
        with pytest.raises(ValueError) as err:
            app.apply_settings_update({"audio": {"volume": 33}, "ai": ai_patch})
        msg = str(err.value)
        assert "Chave de API" in msg and "espaço" in msg
        assert "TESTE" not in msg

    assert app.strategist.get_provider_keys("groq") == []
    assert app.strategist.get_provider_keys("gemini") == []
    assert not app.env_path.exists() and not app.config_path.exists()
    assert not os.environ.get("GROQ_API_KEY")
    assert app.audio.volume_pct == volume_before


def test_testar_chave_com_espaco_responde_erro_sem_chamar_o_provedor(monkeypatch) -> None:
    """ia/chave-com-espaco-e-recusada: o teste de conexao tambem nao leva a chave ao provedor."""
    called: list[int] = []
    strat = _groq_only(monkeypatch, lambda: called.append(1) or OK)
    result = strat.test_provider("groq", api_key=BAD_KEYS[0])
    assert result["ok"] is False and "espaço" in result["error"]
    assert called == [] and "TESTE" not in json.dumps(result)


# --- ia/chave-nunca-sai-inteira ----------------------------------------------------------------


@pytest.mark.parametrize(
    "error_text",
    [
        f"Invalid header value 'Bearer {GOOD}'",
        "x" * 132 + GOOD,  # o corte de 140 caracteres cairia no meio da chave
        f"Bearer {GOOD} e de novo {GOOD}",
    ],
)
def test_erro_do_provedor_com_a_chave_sai_mascarado(monkeypatch, caplog, capsys, error_text: str) -> None:
    """ia/chave-nunca-sai-inteira: log, print e estado publico so mostram a chave mascarada."""

    def fail():
        raise RuntimeError(error_text)

    strat = _groq_only(monkeypatch, fail)
    with caplog.at_level(logging.DEBUG):
        resp = strat.ask(QUESTION, MockTelemetryClient().read_state(), speak=False)
    out = capsys.readouterr()
    public = json.dumps(strat.get_providers_public_state(), ensure_ascii=False)

    assert resp.source == "local_fallback"
    for text in (caplog.text, out.out, out.err, public, resp.text):
        assert GOOD not in text and "TESTE" not in text
    assert "Falha em Groq" in public


def test_mascara_cobre_a_chave_escrita_como_repr() -> None:
    """ia/chave-nunca-sai-inteira: excecao que cita a chave com escapes tambem e mascarada."""
    odd = "gsk_TESTE\\1111"
    text = f"valor {odd!r} recusado; cru {odd}; outra {GOOD2}"
    red = redact_api_keys(text, [odd, GOOD2, None, ""])
    assert "TESTE" not in red and mask_api_key(GOOD2) in red

    _, friendly, _ = classify_provider_error("Groq", RuntimeError(f"falhou com {GOOD}"), [GOOD])
    assert friendly == f"Falha em Groq: falhou com {mask_api_key(GOOD)}"
    assert classify_provider_error("Groq", RuntimeError("falhou sem chave"))[1] == "Falha em Groq: falhou sem chave"


def test_testar_conexao_mascara_a_chave_digitada(monkeypatch) -> None:
    """ia/chave-nunca-sai-inteira: chave ainda nao salva, usada so no teste, tambem sai mascarada."""

    def fail():
        raise RuntimeError(f"cabecalho recusado: Bearer {GOOD2}")

    strat = _groq_only(monkeypatch, fail)
    result = strat.test_provider("groq", api_key=GOOD2)
    assert result["ok"] is False
    assert "TESTE" not in json.dumps(result, ensure_ascii=False)


# --- ia/env-gravado-inteiro --------------------------------------------------------------------


def test_env_gravado_inteiro_falha_na_troca_preserva_o_arquivo(tmp_path: Path, monkeypatch) -> None:
    """ia/env-gravado-inteiro: grava em temporario e troca; se a troca falha, o .env antigo fica intacto."""
    env = tmp_path / ".env"
    original = f"# meu\nGROQ_API_KEY={GOOD}\nOUTRA=1\n"
    env.write_text(original, encoding="utf-8")
    os.environ["GROQ_API_KEY"] = GOOD
    real_replace = os.replace

    def deny(_src, _dst):
        raise PermissionError("arquivo em uso")

    monkeypatch.setattr(env_config.os, "replace", deny)
    with pytest.raises(PermissionError):
        save_env_api_keys("GROQ_API_KEY", [GOOD2], env)
    with pytest.raises(PermissionError):
        save_env_api_key("GROQ_API_KEY", GOOD2, env)
    assert env.read_text(encoding="utf-8") == original
    assert os.environ["GROQ_API_KEY"] == GOOD
    assert [p.name for p in tmp_path.iterdir()] == [".env"]

    monkeypatch.setattr(env_config.os, "replace", real_replace)
    assert save_env_api_keys("GROQ_API_KEY", [GOOD2], env) == [GOOD2]
    assert env.read_text(encoding="utf-8") == f"# meu\nGROQ_API_KEY={GOOD2}\nOUTRA=1\n"
    assert [p.name for p in tmp_path.iterdir()] == [".env"]


@pytest.mark.parametrize("failure", ["permissao", "bytes_invalidos"])
def test_env_que_nao_grava_e_avisado_e_o_resto_e_salvo(app, monkeypatch, capsys, failure: str) -> None:
    """ia/env-gravado-inteiro: erro no .env vira aviso; volume e provedor do mesmo pedido sao salvos."""
    if failure == "permissao":

        def deny(*_a, **_k):
            raise PermissionError("acesso negado")

        monkeypatch.setattr(main_mod, "save_env_api_keys", deny)
    else:
        app.env_path.write_bytes(b"\xff\xfe\xfa lixo\n")

    app.apply_settings_update(
        {
            "ai": {"providers": {"groq": {"api_key": GOOD, "enabled": True, "model": "llama-3.1-8b-instant"}}},
            "audio": {"volume": 41},
            "_silent": True,
        }
    )

    assert _saved(app)["audio"]["volume"] == 41 and app.audio.volume_pct == 41
    assert _saved(app)["ai"]["providers"]["groq"]["model"] == "llama-3.1-8b-instant"
    assert app.strategist.get_provider_keys("groq") == []  # sem .env a chave nao vale nem em memoria
    assert not os.environ.get("GROQ_API_KEY")
    # interface/aviso-de-sistema-fora-da-conversa: a falha e aviso de sistema, fora da Direcao de Prova
    assert any(f["tag"] == "IA · ERRO" and ".env" in f["text"] for f in app.get_recent_feed())
    assert app.get_race_control_log() == []
    out = capsys.readouterr().out
    assert "Falha ao gravar" in out and "TESTE" not in out


def test_env_que_grava_segue_como_antes(app) -> None:
    """ia/env-gravado-inteiro: o caminho normal continua gravando a chave e aplicando-a."""
    app.apply_settings_update({"ai": {"providers": {"groq": {"api_key": f" {GOOD}\n"}}}, "_silent": True})
    assert app.strategist.get_provider_keys("groq") == [GOOD]
    assert f"GROQ_API_KEY={GOOD}" in app.env_path.read_text(encoding="utf-8").splitlines()
    assert "TESTE" not in app.config_path.read_text(encoding="utf-8")
    assert not any(f["tag"] == "IA · ERRO" for f in app.get_recent_feed())


# --- ia/ollama-endereco-preservado -------------------------------------------------------------


def test_ollama_endereco_preservado_sem_base_url_no_pedido() -> None:
    """ia/ollama-endereco-preservado: mexer em outro campo do Ollama nao volta o endereco ao padrao."""
    custom = "http://127.0.0.1:9999/v1"
    strat = RaceStrategist(providers_config={"ollama": {"enabled": True, "base_url": custom}}, provider_keys={})
    base_url = lambda pid: strat._provider_configs[pid]["base_url"]  # noqa: E731
    assert base_url("ollama") == custom != DEFAULT_OLLAMA_BASE_URL

    strat.configure_providers(providers_config={"ollama": {"enabled": True}})
    assert base_url("ollama") == custom
    strat.configure_providers(providers_config={"ollama": {"model": "llama3.2"}, "groq": {"enabled": True}})
    assert base_url("ollama") == custom
    assert base_url("groq") == PROVIDER_MAP["groq"].base_url

    strat.configure_providers(providers_config={"ollama": {"base_url": "http://localhost:8080"}})
    assert base_url("ollama") == "http://localhost:8080/v1"
    strat.configure_providers(providers_config={"ollama": {"base_url": ""}})
    assert base_url("ollama") == DEFAULT_OLLAMA_BASE_URL


def test_ollama_endereco_preservado_pelas_configuracoes(app) -> None:
    """ia/ollama-endereco-preservado: o mesmo pelo caminho da interface."""
    app.apply_settings_update({"ai": {"providers": {"ollama": {"base_url": "http://127.0.0.1:9999"}}}, "_silent": True})
    app.apply_settings_update({"ai": {"providers": {"ollama": {"enabled": True}}}, "_silent": True})
    assert app.strategist._provider_configs["ollama"]["base_url"] == "http://127.0.0.1:9999/v1"
    assert _saved(app)["ai"]["providers"]["ollama"]["base_url"] == "http://127.0.0.1:9999/v1"


# --- ia/resposta-de-sessao-anterior ------------------------------------------------------------


def test_resposta_de_sessao_anterior_nao_grava_turno(monkeypatch) -> None:
    """ia/resposta-de-sessao-anterior: a sessao trocou enquanto o provedor respondia."""
    state = MockTelemetryClient().read_state()
    strat = _groq_only(monkeypatch, lambda: OK)

    assert strat.ask(QUESTION, state, speak=False).source == "groq"
    assert [t["pilot"] for t in strat.get_recent_history()] == [QUESTION]

    def reply_after_session_change():
        strat.clear_history()
        return OK

    monkeypatch.setattr(strat._openai_client, "chat_completion", lambda **_kw: reply_after_session_change())
    resp = strat.ask(QUESTION, state, speak=False)
    assert resp.source == "groq" and resp.text  # o piloto ainda ouve a resposta
    assert strat.get_recent_history() == []

    # A pergunta seguinte, ja na sessao nova, volta a gravar
    monkeypatch.setattr(strat._openai_client, "chat_completion", lambda **_kw: OK)
    strat.ask(QUESTION, state, speak=False)
    assert len(strat.get_recent_history()) == 1


def test_resposta_de_sessao_anterior_vale_para_a_resposta_local(monkeypatch) -> None:
    """ia/resposta-de-sessao-anterior: o caminho sem provedor passa pela mesma conferencia."""
    state = MockTelemetryClient().read_state()
    strat = RaceStrategist(provider_priority=["groq"], provider_keys={})
    real_fallback = strat._local_fallback_with_history

    def fallback_after_session_change(question, st):
        strat.clear_history()
        return real_fallback(question, st)

    monkeypatch.setattr(strat, "_local_fallback_with_history", fallback_after_session_change)
    assert strat.ask(QUESTION, state, speak=False).source == "local_fallback"
    assert strat.get_recent_history() == []


def test_lote_de_desfazer_de_sessao_anterior_e_descartado(app) -> None:
    """ia/resposta-de-sessao-anterior: o lote aberto antes da limpeza nao entra na pilha nova."""
    actions = [CommandAction("set_fuel", {"liters": 30})]

    commit = app._begin_reversible_action_batch(actions, RaceState())
    commit(["combustível 30 litros"])
    assert len(app._undo_stack) == 1

    stale = app._begin_reversible_action_batch(actions, RaceState())
    app._reset_session_memory()
    stale(["combustível 30 litros"])
    assert len(app._undo_stack) == 0
    assert app._apply_revert_last_action()[0] is False

    fresh = app._begin_reversible_action_batch(actions, RaceState())
    fresh([])  # nada executado nao vira lote
    assert len(app._undo_stack) == 0
    fresh(["combustível 30 litros"])
    assert len(app._undo_stack) == 1


def test_lote_aberto_depois_da_troca_por_pergunta_antiga_e_descartado(app, monkeypatch) -> None:
    """ia/resposta-de-sessao-anterior: conta desde o inicio da pergunta, nao desde a abertura do lote."""
    app._latest_state = RaceState(connected=True)
    actions = [CommandAction("set_fuel", {"liters": 30})]
    change_session = [True]

    def slow_ask(_cmd, state, **_kw):
        if change_session[0]:
            app._reset_session_memory()  # a sessao troca com a pergunta em andamento
        commit = app._begin_reversible_action_batch(actions, state)
        commit(["combustível 30 litros"])
        return StrategyResponse(text="Feito.", source="groq", latency_ms=1, context_bytes=0)

    monkeypatch.setattr(app.strategist, "ask", slow_ask)
    assert app.handle_command("coloca 30 litros") is True
    assert len(app._undo_stack) == 0

    change_session[0] = False
    app.handle_command("coloca 30 litros")
    assert len(app._undo_stack) == 1
    assert not hasattr(app._turn_local, "undo_epoch")  # nao sobra para o proximo uso da thread


# --- interface/gravacoes-em-ordem --------------------------------------------------------------


def test_gravacoes_em_ordem_a_mais_velha_nao_sobrescreve_a_mais_nova(app, monkeypatch) -> None:
    """interface/gravacoes-em-ordem: a primeira mudanca chega ao disco depois da segunda e e descartada."""
    real_write = app._write_settings_in_order
    first_at_disk, second_done = threading.Event(), threading.Event()
    order: list[int] = []

    def delayed_write(seq: int, text: str) -> None:
        if seq == 1:
            first_at_disk.set()
            assert second_done.wait(10)
        order.append(seq)
        real_write(seq, text)

    monkeypatch.setattr(app, "_write_settings_in_order", delayed_write)
    first = threading.Thread(target=app.apply_settings_update, args=({"audio": {"volume": 10}, "_silent": True},))
    first.start()
    assert first_at_disk.wait(10)
    app.apply_settings_update({"audio": {"volume": 20}, "_silent": True})
    second_done.set()
    first.join(10)

    assert not first.is_alive() and order == [2, 1]
    assert _saved(app)["audio"]["volume"] == 20 == app.audio.volume_pct


def test_gravacoes_em_ordem_normal_grava_todas(app) -> None:
    """interface/gravacoes-em-ordem: na ordem certa cada gravacao vale, e a ultima fica."""
    for vol in (10, 20, 30):
        app.apply_settings_update({"audio": {"volume": vol}, "_silent": True})
        assert _saved(app)["audio"]["volume"] == vol
    app._write_settings_in_order(3, "audio:\n  volume: 99\n")  # numero repetido tambem e velho
    assert _saved(app)["audio"]["volume"] == 30


# --- interface/entrada-com-tipo-errado ---------------------------------------------------------

BAD_PATCHES = [
    ([], "pedido"),
    ("audio", "pedido"),
    ({"alerts": []}, "'alerts'"),
    ({"alerts": {"rules": [1]}}, "'alerts.rules'"),
    ({"audio": "alto"}, "'audio'"),
    ({"audio": None}, "'audio'"),
    ({"voice": 3}, "'voice'"),
    ({"overlays": [1]}, "'overlays'"),
    ({"ai": "x"}, "'ai'"),
    ({"ai": {"providers": []}}, "'ai.providers'"),
    ({"audio": {"volume": float("inf")}}, "'audio.volume'"),
    ({"audio": {"volume": float("nan")}}, "'audio.volume'"),
    ({"audio": {"volume": 10**400}}, "'audio.volume'"),
    ({"audio": {"volume": "alto"}}, "'audio.volume'"),
    ({"audio": {"piper_speed": float("-inf")}}, "'audio.piper_speed'"),
    ({"ui": {"font_scale": float("inf")}}, "'ui.font_scale'"),
    ({"companion": {"port": float("inf")}}, "'companion.port'"),
    ({"performance": {"auto_unload_standby_sec": float("nan")}}, "'performance.auto_unload_standby_sec'"),
    ({"voice": {"energy_threshold": float("inf")}}, "'voice.energy_threshold'"),
    ({"auto_fuel": {"safety_margin_laps": "muito"}}, "'auto_fuel.safety_margin_laps'"),
    ({"_overlays_reset_done": float("inf")}, "'_overlays_reset_done'"),
    ({"obs": {"port": 0}}, "'obs.port'"),
    ({"obs": {"port": 65536}}, "'obs.port'"),
    ({"obs": {"port": 8080.5}}, "'obs.port'"),
    ({"obs": {"port": "oito"}}, "'obs.port'"),
    ({"obs": {"port": None}}, "'obs.port'"),
    ({"obs": {"port": True}}, "'obs.port'"),
    ({"obs": {"port": float("inf")}}, "'obs.port'"),
    ({"overlays": {"relative": 5}}, "'overlays.relative'"),
    ({"overlays": {"locked": False, "mini_fuel": "x"}}, "'overlays.mini_fuel'"),
]


@pytest.mark.parametrize(("bad", "where"), BAD_PATCHES, ids=[w + str(i) for i, (_, w) in enumerate(BAD_PATCHES)])
def test_entrada_com_tipo_errado_e_recusada_sem_aplicar_nada(app, bad, where: str) -> None:
    """interface/entrada-com-tipo-errado: ValueError em pt-BR e nada muda, nem a parte valida do pedido."""
    assert "relative" in main_mod._ALL_OVERLAY_IDS and "mini_fuel" in main_mod._ALL_OVERLAY_IDS
    before = copy.deepcopy(app.settings)
    volume, rules = app.audio.volume_pct, dict(app.rules.config.enabled_rules)
    obs_port, events = app.obs_server.port, len(app.get_recent_feed())
    # A parte valida vem antes da invalida: nao pode ser aplicada pela metade
    patch = {"audio": {"volume": 7}, "alerts": {"rules": {"fuel_low": False}}, **bad} if isinstance(bad, dict) else bad
    if isinstance(bad, dict) and "audio" not in bad and "alerts" not in bad:
        assert patch["audio"] == {"volume": 7}

    with pytest.raises(ValueError) as err:
        app.apply_settings_update(patch)

    assert str(err.value).startswith("Configuração inválida: ") and where in str(err.value)
    assert app.settings == before
    assert app.audio.volume_pct == volume and dict(app.rules.config.enabled_rules) == rules
    assert app.obs_server.port == obs_port and len(app.get_recent_feed()) == events
    assert not app.config_path.exists()


def test_entrada_valida_nos_limites_e_aceita(app) -> None:
    """interface/entrada-com-tipo-errado: os dois lados do limite da porta e os tipos que ja valiam."""
    for port in (1, 65535, "14893", 14894.0):
        app.apply_settings_update({"obs": {"enabled": False, "port": port}, "_silent": True})
        assert app.obs_server.port == int(float(port)) == _saved(app)["obs"]["port"]

    app.apply_settings_update(
        {
            "audio": {"volume": "55", "piper_speed": 1},
            "voice": {"energy_threshold": None},
            "auto_fuel": {"safety_margin_laps": None},
            "overlays": {"locked": False, "relative": {"enabled": True}, "desconhecido": 5},
            "_overlays_reset_done": None,
            "_silent": True,
        }
    )
    saved = _saved(app)
    assert saved["audio"]["volume"] == 55 and saved["overlays"]["relative"]["enabled"] is True
    assert saved["overlays"]["locked"] is False


# --- chat-ignorado-nao-e-enviado ---------------------------------------------------------------


def test_chat_ignorado_nao_e_registrado_como_enviado(app, monkeypatch) -> None:
    """Macro de chat em cooldown nao aparece como enviada nos avisos de sistema; a enviada aparece."""
    app._latest_state = RaceState(connected=True)

    def sent() -> list[str]:
        return [f["text"] for f in app.get_recent_feed() if f["text"].endswith("enviada.")]

    monkeypatch.setattr(app.pit, "send_chat_macro", lambda _n: None)
    assert app.handle_command("/chat 3") is True
    assert sent() == []
    assert "ignorada" in app.get_recent_feed()[-1]["text"]

    monkeypatch.setattr(app.pit, "send_chat_macro", lambda _n: object())
    app.handle_command("/chat 3")
    assert sent() == ["Macro de chat 3 enviada."]
