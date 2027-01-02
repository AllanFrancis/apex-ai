"""A Ajuda ensina so o que o app faz: cada exemplo passa pelo roteador local, sem IA e sem rede."""

from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.actions.command_router import VALID_OVERLAY_IDS, CommandRouter
from src.ai import strategist as strategist_mod
from src.ai.providers import PROVIDER_CATALOG
from src.ai.strategist import RaceStrategist
from src.audio import alerts
from src.audio.tts_client import VOICE_CATALOG
from src.obs.overlay_text import OVERLAY_NAMES
from src.rules.alert_catalog import ALERT_CATALOG
from src.telemetry.mock_client import MockTelemetryClient
from src.ui import help_content as hc

ROOT = Path(__file__).resolve().parents[1]
TIRES, FUEL, WINDSHIELD, REPAIR = 0x0F, 0x10, 0x20, 0x40
WHEEL_BITS = {"lf": 0x01, "rf": 0x02, "lr": 0x04, "rr": 0x08}
EXAMPLES = hc.all_examples()
STYLES = tuple(alerts.ENGINEER_STYLE_LABELS)


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def _by_route(route: str) -> list[hc.HelpExample]:
    return [ex for ex in EXAMPLES if ex.route == route]


def _state():
    client = MockTelemetryClient()
    client.connect()
    return client.read_state()


def _check_box(example: hc.HelpExample, client: MockTelemetryClient, before: int) -> None:
    """O box de mentira ficou como as acoes do exemplo mandam."""
    names = [name for name, _ in example.actions]
    flags = client._pit_sv_flags
    for name, params in example.actions:
        if name == "set_fuel":
            assert flags & FUEL and client._pit_sv_fuel_l == pytest.approx(params["liters"], abs=1.0)
        elif name == "set_fuel_auto":
            assert flags & FUEL and client._pit_sv_fuel_l > 0
        elif name == "change_tires":
            wanted = sum(bit for wheel, bit in WHEEL_BITS.items() if params[wheel])
            assert flags & TIRES == wanted  # o box nasce com os quatro: os outros tem de sair
        elif name == "fast_repair":
            assert flags & REPAIR
        elif name == "set_tire_compound":
            assert client._pit_sv_tire_compound == (1 if params["compound"] == "wet" else 0)
    if names and names[0] == "clear_all":
        kept = FUEL if "set_fuel" in names else 0
        assert flags & (WINDSHIELD | REPAIR) == 0 and flags & FUEL == kept
        if "change_tires" not in names:
            assert flags & TIRES == 0
        if len(names) == 1:
            assert flags == 0 and before != 0


def _check_handlers(example: hc.HelpExample, effects: list[tuple]) -> None:
    """Overlay, tela, volume, velocidade, voz e desfazer receberam o que o exemplo promete."""
    for name, params in example.actions:
        if name == "set_overlay":
            targets = VALID_OVERLAY_IDS if params["target"] == "all" else (params["target"],)
            assert ("overlay", {oid: {"enabled": params["enabled"]} for oid in targets}) in effects
        elif name == "set_overlays_locked":
            assert ("overlay", {"locked": params["locked"]}) in effects
        elif name == "navigate_ui":
            assert ("ui", params["tab"], params.get("sub_view")) in effects
        elif name == "set_volume":
            assert ("volume", "set", params["percent"]) in effects
        elif name == "adjust_speech_speed":
            assert ("speed", "adjust", params["delta"]) in effects
        elif name == "set_voice":
            assert ("voice", params["voice"]) in effects
        elif name == "revert_last_action":
            assert ("revert",) in effects


# --- interface/ajuda-exemplos-atendidos


@pytest.mark.parametrize("example", _by_route(hc.ROUTE_LOCAL), ids=lambda ex: ex.say)
def test_exemplo_local_da_ajuda_vira_a_acao_prometida(example: hc.HelpExample) -> None:
    """interface/ajuda-exemplos-atendidos: o roteador tira da frase as acoes da Ajuda, executa e responde."""
    parsed = [(a.name, a.params) for a in CommandRouter.parse_local_actions(example.say)]
    assert parsed == list(example.actions)
    effects: list[tuple] = []
    client = MockTelemetryClient()
    before = client._pit_sv_flags
    routed = hc.run_example(example.say, effects, client)
    assert routed.handled is True
    for piece in example.reply_has:
        assert piece in routed.reply, routed.reply
    _check_box(example, client, before)
    _check_handlers(example, effects)
    if not example.actions:  # "esquece": responde e nao mexe em nada
        assert effects == [] and client._pit_sv_flags == before and routed.executed_descriptions == []
    # projeto/fluxo-comando: quem mexe no combustivel ou limpa o box pausa o Auto-Fuel pelo sinal
    touches_fuel = any(name in ("set_fuel", "set_fuel_auto", "clear_all") for name, _ in example.actions)
    assert routed.pauses_auto_fuel is touches_fuel


@pytest.mark.parametrize("example", _by_route(hc.ROUTE_FACTUAL), ids=lambda ex: ex.say)
def test_pergunta_da_ajuda_e_respondida_sem_ia(example: hc.HelpExample) -> None:
    """interface/ajuda-exemplos-atendidos: a pergunta nao vira acao e sai respondida pela telemetria."""
    assert CommandRouter.parse_local_actions(example.say) == []
    client = MockTelemetryClient()
    before = (client._pit_sv_flags, client._pit_sv_fuel_l)
    effects: list[tuple] = []
    routed = hc.run_example(example.say, effects, client)
    assert routed.handled is True and routed.executed_descriptions == [] and effects == []
    assert (client._pit_sv_flags, client._pit_sv_fuel_l) == before
    for piece in example.reply_has:
        assert piece in routed.reply, routed.reply
    assert example.reply_has, "pergunta sem pedaço de resposta conferido"


@pytest.mark.parametrize("example", _by_route(hc.ROUTE_AI), ids=lambda ex: ex.say)
def test_exemplo_so_com_ia_nao_e_pego_pelo_roteador_local(example: hc.HelpExample) -> None:
    """interface/ajuda-exemplos-atendidos: o que a Ajuda poe em "com IA" o roteador local deixa passar."""
    effects: list[tuple] = []
    assert hc.run_example(example.say, effects).handled is False and effects == []


def test_ajuda_percorre_todos_os_exemplos_e_nao_guarda_os_que_o_app_nao_atende() -> None:
    """interface/ajuda-exemplos-atendidos: nenhuma rota fica de fora, e as frases que falhavam sairam."""
    assert {ex.route for ex in EXAMPLES} == {hc.ROUTE_LOCAL, hc.ROUTE_FACTUAL, hc.ROUTE_AI}
    assert len(EXAMPLES) == len({ex.say for ex in EXAMPLES}) >= 35
    said = " | ".join(ex.say.lower() for ex in EXAMPLES)
    for gone in ("tela de pneus", "+ fast repair", "quanto combustível até o fim", "quanto falta de combustível"):
        assert gone not in said
    # o que cada uma faz de verdade: por isso a Ajuda deixou de ensinar
    assert hc.run_example("abrir tela de pneus").handled is False
    assert [a.name for a in CommandRouter.parse_local_actions("pneu de chuva + fast repair")] == ["fast_repair"]
    assert hc.run_example("quanto falta de combustível?").handled is False
    assert "até o fim" not in hc.run_example("quanto combustível até o fim?").reply
    # box/chat-so-com-pedido: "apenas abastecer" nao manda macro de chat, e a Ajuda diz isso
    box_only = next(d.example for d in hc.HELP_DEMOS if d.id == "offline_box_exclusive")
    assert box_only is not None and all("chat" not in name for name, _ in box_only.actions)
    assert "Não envia nada no chat" in box_only.does
    # "voz feminina" sem verbo vai a IA; a Ajuda ensina a frase com verbo
    assert CommandRouter.parse_local_actions("voz feminina") == []


def test_as_duas_ajudas_nao_escrevem_comando_fora_da_fonte() -> None:
    """interface/ajuda-exemplos-atendidos: a tela desenha os grupos recebidos e o dialogo antigo os importa."""
    groups = hc.public_groups()
    assert [g["id"] for g in groups] == [g.id for g in hc.HELP_GROUPS]
    assert [ex["say"] for g in groups for ex in g["examples"]] == [ex.say for g in hc.HELP_GROUPS for ex in g.examples]
    assert [g["id"] for g in groups if g["needs_ai"]] == ["ai"]
    view = _read("frontend/src/views/HelpView.tsx")
    assert "const DEMO_DETAILS" not in view
    assert "“{ex.say}”</span>: {ex.does}" in view and "{g.note && " in view
    assert "{demosError ? renderLoadError() : renderGroups(false)}" in view and "renderGroups(true)" in view
    # o que sobra entre aspas curvas no JSX nao e comando: botao, palavras de chamada e campos da fonte
    allowed = {"Ouvir", "Apex", "Engenheiro"}
    quoted = set(re.findall(r"“([^”]+)”", view))
    assert {q for q in quoted if "{" not in q and "$" not in q} <= allowed
    old = _read("src/ui/desktop/help_dialog.py")
    assert 'pilot_says="' not in old and 'engineer_reply="' not in old
    assert "help_content.help_groups(self._game)" in old and "help_content.help_demos(self._game)" in old
    for gone in ("quanto falta de combustível", "macro de chat 1 enviada", "tela de pneus"):
        assert gone not in old and gone not in view


# --- interface/ajuda-demonstracao-fala-real


def _real_versions(demo: hc.HelpDemo, style: str) -> set[str]:
    if demo.kind == hc.KIND_PHRASE:
        return {v.format(**demo.fields) for v in alerts.phrase_versions(demo.phrase_key, style)}
    info = ALERT_CATALOG[demo.rule_id]
    return {v.format(**info.example_fields) for v in alerts.phrase_versions(info.phrase_key, style)}


@pytest.mark.parametrize("style", STYLES)
def test_demonstracao_mostra_a_fala_do_catalogo_no_estilo_escolhido(style: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """interface/ajuda-demonstracao-fala-real: o texto sai de PHRASES, de ALERT_CATALOG ou do roteador."""
    monkeypatch.setattr(alerts, "PHRASE_BOOK", alerts.PhraseBook(style=style))
    openers = alerts.phrase_versions("confirm_open", style)
    shown = {d["id"]: d for d in hc.public_demos()}
    assert list(shown) == [d.id for d in hc.HELP_DEMOS]
    for demo in hc.HELP_DEMOS:
        text = shown[demo.id]["text"]
        if demo.kind in (hc.KIND_PHRASE, hc.KIND_ALERT):
            assert text in _real_versions(demo, style), (demo.id, text)
        elif demo.kind == hc.KIND_COMMAND:
            assert demo.example is not None
            opener, rest = text.split(": ", 1)
            assert opener in openers, (demo.id, text)
            assert rest.rstrip(".") in demo.example.reply_has[0] and shown[demo.id]["prompt"] == f"“{demo.example.say}”"
        assert shown[demo.id]["illustrative"] is (demo.kind == hc.KIND_AI)
    # alertas/catalogo-unico: o "quando dispara" da demonstracao e o do catalogo de alertas
    assert shown["offline_fuel_low"]["effect"] == ALERT_CATALOG["fuel_low"].when
    assert shown["offline_rejoin_hold"]["effect"] == ALERT_CATALOG["rejoin_voice"].when


def test_estilos_dao_textos_diferentes_e_ia_vai_marcada_como_exemplo(monkeypatch: pytest.MonkeyPatch) -> None:
    """interface/ajuda-demonstracao-fala-real: trocar o estilo troca a frase; resposta de IA e exemplo escrito."""
    texts = {}
    for style in STYLES:
        monkeypatch.setattr(alerts, "PHRASE_BOOK", alerts.PhraseBook(style=style))
        texts[style] = {d["id"]: d["text"] for d in hc.public_demos()}
    assert texts["serio"]["offline_fuel_low"] == "Atenção, combustível baixo. Menos de três voltas."
    assert texts["serio"]["offline_fuel_tires"] == "Confirmado: 40 litros e quatro pneus."
    assert texts["serio"]["offline_fuel_low"] != texts["resenha"]["offline_fuel_low"]
    ai = [d for d in hc.HELP_DEMOS if d.kind == hc.KIND_AI]
    assert [d.id for d in ai] == [d.id for d in hc.HELP_DEMOS if d.category == "ai"] and len(ai) == 4
    assert all(texts["serio"][d.id] == texts["resenha"][d.id] == d.ai_text for d in ai)
    assert hc.help_facts()["ai_example_note"].startswith("Exemplo de resposta")
    view = _read("frontend/src/views/HelpView.tsx")
    assert "{d.illustrative && (" in view and "{facts?.ai_example_note}" in view
    assert "“{d.text}”" in view and "→ {d.effect}" in view
    assert "help_content.AI_EXAMPLE_NOTE" in _read("src/ui/desktop/help_dialog.py")


def test_frases_inventadas_e_mp3_gravado_sairam() -> None:
    """interface/ajuda-demonstracao-fala-real: nada de frase que o app nao diz, nem de gravacao pronta."""
    sources = ("src/ui/help_content.py", "src/ui/web_bridge.py", "src/ui/desktop/help_dialog.py",
               "frontend/src/views/HelpView.tsx")
    invented = ("Três voltas restantes", "Segure! Tráfego se aproximando", "40 litros de combustível, troca dos quatro",
                "demais serviços desmarcados", "composto chuva", "engenheiro de corrida offline e com IA",
                "Rádio checado, piloto! Apex AI pronto")
    for rel in sources:
        text = _read(rel)
        for phrase in invented:
            assert phrase not in text, f"{phrase} em {rel}"
    assert not (ROOT / "assets" / "audio" / "help_demos").exists()
    for rel in ("src/ui/web_bridge.py", "src/ui/desktop/help_dialog.py", "scripts/build_release.py"):
        text = _read(rel)
        assert '"help_demos"' not in text and ".mp3" not in text, rel
    view = _read("frontend/src/views/HelpView.tsx")
    # sem voz configurada o botao fica indisponivel e diz por que (interface/botao-sem-acao-desabilitado)
    assert view.count("title={d.available ? undefined : NO_VOICE}") == 1
    assert "disabled={!intro?.available}" in view and "{!d.available && " in view


# --- interface/ajuda-antiga-mesma-fonte


class _FakeHelpApp:
    def __init__(self, accept: bool = True) -> None:
        self.spoken: list[tuple[str, str]] = []
        self.accept = accept
        self.strategist = SimpleNamespace(
            is_configured=True,
            get_api_key_masked=lambda: "gsk_...cdef",
            get_providers_public_state=lambda: {"active_provider_label": "Groq"},
        )

    def speak_help_demo(self, text: str, demo_id: str) -> bool:
        self.spoken.append((text, demo_id))
        return self.accept


def _dialog_texts(dlg) -> str:
    from PySide6.QtWidgets import QLabel, QPushButton

    return "\n".join(w.text() for w in dlg.findChildren(QLabel) + dlg.findChildren(QPushButton))


def test_ajuda_antiga_desenha_a_mesma_fonte_e_toca_a_frase_real(monkeypatch: pytest.MonkeyPatch) -> None:
    """interface/ajuda-antiga-mesma-fonte: mesmos comandos e demonstracoes; o Ouvir entrega a frase mostrada."""
    from PySide6.QtWidgets import QApplication

    from src.ui.desktop.help_dialog import HelpGuideDialog

    qapp = QApplication.instance() or QApplication([])
    monkeypatch.setattr(alerts, "PHRASE_BOOK", alerts.PhraseBook(style="serio"))  # uma versao por fala
    app = _FakeHelpApp()
    dlg = HelpGuideDialog(app)
    qapp.processEvents()
    try:
        texts = _dialog_texts(dlg)
        for group in hc.HELP_GROUPS:
            for example in group.examples:
                assert f"“{example.say}”" in texts, example.say
        assert "diga “Apex” por cima dela ou aperte o Push-to-Talk" in texts
        for demo in hc.public_demos():
            if demo["id"] != "intro":
                assert f'"{demo["text"]}"' in texts, demo["id"]
        assert hc.AI_EXAMPLE_NOTE in texts
        assert "IA ATIVA · Groq" in dlg._lbl_side_status.text()
        assert "Gemini API" not in texts and "IA Gemini" not in texts and "pausa a escuta" not in texts
        # o Ouvir fala o texto do cartao, com o id do exemplo
        assert len(dlg._audio_buttons) == len(hc.HELP_DEMOS)
        for button in dlg._audio_buttons:
            button.click()
        assert sorted(demo_id for _, demo_id in app.spoken) == sorted(d.id for d in hc.HELP_DEMOS)
        listed = {d["id"]: d["text"] for d in hc.public_demos()}
        assert {demo_id: text for text, demo_id in app.spoken} == listed
        assert "Tocando no rádio" in dlg._lbl_audio_status.text()
        # voz ocupada ou sem voz: avisa em vez de fingir que tocou
        app.accept = False
        assert dlg.play_audio_sample("Teste.", demo_id="intro") is False
        assert "Não toquei o exemplo" in dlg._lbl_audio_status.text()
    finally:
        dlg.close()


def test_ajuda_antiga_nao_fura_a_fila_nem_entra_na_conversa() -> None:
    """interface/ajuda-antiga-mesma-fonte: HIGH e chave de teste, fora do feed e da IA (era CRITICAL)."""
    main_src = _read("src/main.py")
    body = main_src[main_src.index("    def speak_help_demo("):main_src.index("    def get_settings_catalog(")]
    assert 'key=f"{VOICE_TEST_KEY_PREFIX}help_{demo_id}"' in body and "priority=AlertPriority.HIGH" in body
    assert "CRITICAL" not in body
    old = _read("src/ui/desktop/help_dialog.py")
    assert "AlertPriority" not in old and "enqueue_" not in old and "self.app.speak_help_demo(text" in old


def test_ajuda_antiga_fala_na_fila_com_a_chave_de_teste() -> None:
    """interface/ajuda-antiga-mesma-fonte: a frase entra em HIGH com a chave de teste; sem voz, nao toca."""
    from src.main import VOICE_TEST_KEY_PREFIX, RaceEngineerApp

    calls: list[dict] = []
    fake = SimpleNamespace(
        tts=SimpleNamespace(is_configured=True),
        audio=SimpleNamespace(enqueue_tts=lambda **kw: calls.append(kw) or True),
        _voice_test_used=False,
    )
    assert RaceEngineerApp.speak_help_demo(fake, "Fechado: 40 litros.", "offline_fuel_tires") is True
    assert calls[0]["text"] == "Fechado: 40 litros." and calls[0]["priority"] == alerts.AlertPriority.HIGH
    assert calls[0]["key"] == f"{VOICE_TEST_KEY_PREFIX}help_offline_fuel_tires" and fake._voice_test_used is True
    fake.tts = SimpleNamespace(is_configured=False)
    assert RaceEngineerApp.speak_help_demo(fake, "x", "intro") is False and len(calls) == 1


# --- interface/ajuda-numeros-da-lista


def test_numeros_e_nomes_da_ajuda_vem_das_listas() -> None:
    """interface/ajuda-numeros-da-lista: overlays, provedores e vozes sao lidos das listas do app."""
    facts = hc.help_facts()
    # overlays/nomes-em-portugues: os nomes da tabela, na ordem da lista do roteador
    assert facts["overlays"] == [OVERLAY_NAMES[oid][0] for oid in VALID_OVERLAY_IDS] and len(facts["overlays"]) == 11
    assert "Frente & Trás" in facts["overlays"] and "Legenda do Rádio" in facts["overlays"]
    assert facts["providers"] == [spec.name for spec in PROVIDER_CATALOG] and len(facts["providers"]) > 1
    assert set(facts["free_providers"]) < set(facts["providers"]) and facts["free_providers"]
    assert len(facts["offline_voices"]) + len(facts["online_voices"]) == len(VOICE_CATALOG)
    assert facts["first_question"] == hc.FIRST_QUESTION.say
    assert hc.join_names(["A", "B", "C"], "ou") == "A, B ou C" and hc.join_names(["A"]) == "A"
    view = _read("frontend/src/views/HelpView.tsx")
    old = _read("src/ui/desktop/help_dialog.py")
    assert not re.search(r"\b\d+\s+overlays?\b", view, re.IGNORECASE)
    assert not re.search(r"\b\d+\s+overlays?\b", old, re.IGNORECASE)
    names = [*facts["offline_voices"], *facts["online_voices"], "OpenRouter", "xAI", "Ollama"]
    for name in names:
        assert name not in view, name
    for name in (*facts["offline_voices"], *facts["online_voices"], "OpenRouter"):
        assert name not in old, name
    for used in ("facts.providers", "facts.free_providers", "facts.offline_voices", "overlayNames.length", "facts.first_question"):
        assert used in view, used
    assert "len(facts['overlays'])" in old and "facts['providers']" in old


# --- interface/ajuda-ensina-aceitos


def test_ajuda_ensina_os_comandos_que_o_app_ja_aceitava() -> None:
    """interface/ajuda-ensina-aceitos: os dez comandos entram nos grupos, cada um com a rota que tem."""
    by_say = {ex.say: ex for group in hc.HELP_GROUPS for ex in group.examples}
    taught = {
        "esquece": hc.ROUTE_LOCAL,
        "repete": hc.ROUTE_AI,
        "o que tem no box?": hc.ROUTE_FACTUAL,
        "tenho reparo rápido?": hc.ROUTE_FACTUAL,
        "qual a pressão dos pneus?": hc.ROUTE_FACTUAL,
        "qual o balanço de freio?": hc.ROUTE_FACTUAL,
        "esconde todos os overlays": hc.ROUTE_LOCAL,
        "troca para voz feminina": hc.ROUTE_LOCAL,
        "tira do mudo": hc.ROUTE_LOCAL,
        "coloca 10 galões": hc.ROUTE_LOCAL,
    }
    assert {say: by_say[say].route for say in taught} == taught
    # galoes viram litros: 10 galoes sao 37,9 L, arredondados para cima no box (box/litros-inteiros-para-cima)
    client = MockTelemetryClient()
    assert "38 litros" in hc.run_example("coloca 10 galões", client=client).reply and client._pit_sv_fuel_l == 38.0
    undo = next(g for g in hc.HELP_GROUPS if g.id == "undo")
    assert "“Apex”" in undo.note and "Push-to-Talk" in undo.note


def test_repete_por_voz_reformula_e_o_botao_repete_o_texto() -> None:
    """interface/ajuda-ensina-aceitos: a Ajuda separa o "repete" falado do botao "Ouvir de novo"."""
    repeat = next(ex for ex in EXAMPLES if ex.say == "repete")
    assert "com outras palavras" in repeat.does and "sem IA, repete a última fala" in repeat.does
    assert f"botão “{hc.REPEAT_BUTTON_LABEL}”" in repeat.does
    assert f"export const REPLAY_LABEL = '{hc.REPEAT_BUTTON_LABEL}';" in _read("frontend/src/config/radioFeed.ts")
    # sem IA: a ultima fala volta com "Repetindo:", como a Ajuda diz
    strat = RaceStrategist()
    state = _state()
    strat.record_radio_callout(state, "fuel_low", "Combustível baixo. Dá pra menos de três voltas.")
    assert strat._local_fallback_with_history("repete", state) == "Repetindo: Combustível baixo. Dá pra menos de três voltas."
    # com IA: o prompt manda reformular, nao repetir
    assert '"repete"' in strategist_mod.ENGINEER_SYSTEM_PROMPT and "REFORMULE" in strategist_mod.ENGINEER_SYSTEM_PROMPT


# --- interface/vocabulario-fora-do-react


def test_vocabulario_antigo_saiu_de_fora_das_telas_react() -> None:
    """interface/vocabulario-fora-do-react: reparo rapido, demonstracao e os nomes novos das listas."""
    from src.ui.desktop import window

    main_src = _read("src/main.py")
    assert 'msg = "Reparo rápido marcado."' in main_src and "Fast Repair" not in main_src
    assert window.DEMO_TAG == "DEMONSTRAÇÃO"
    win_src = _read("src/ui/desktop/window.py")
    assert "MOCK DATA" not in win_src and win_src.count("DEMO_TAG") == 3
    grid = _read("frontend/src/views/GridMapView.tsx")
    assert "{mode === 'standings' ? 'Classificação' : 'Relativo'}" in grid
    assert "Projeção ao vivo e saída do box" in grid
    for old in ("Standings BO2", "Relative ao Redor", "Pit Exit Ghost"):
        assert old not in grid
    assert "no {DEMO_MODE_LABEL} antes de entrar" in _read("src/ui/desktop/help_dialog.py")


# --- box/diferenca-para-o-carro


@pytest.mark.parametrize(
    ("text", "piece"),
    [
        ("qual a diferença pro carro da frente?", "Carro da frente em P"),
        ("diferença para o carro da frente", "Carro da frente em P"),
        ("Apex, qual a diferença pro carro de trás?", "Carro de trás em P"),
        ("qual é a diferença para o carro de trás", "Carro de trás em P"),
    ],
)
def test_diferenca_para_o_carro_e_respondida_sem_ia(text: str, piece: str) -> None:
    """box/diferenca-para-o-carro: a distancia em segundos, como em "qual o gap"."""
    routed = CommandRouter.try_handle_factual_query(text, _state())
    assert routed.handled is True and piece in routed.reply and "segundo" in routed.reply
    other = "trás" if "frente" in text else "frente"
    assert other not in routed.reply.lower()


@pytest.mark.parametrize(
    "text",
    [
        "qual a diferença entre pneu macio e duro?",
        "qual a diferença de ritmo pro carro da frente?",
        "qual a diferença pro carro da frente e vale a pena atacar?",
        "que diferença tem pro líder?",
        "a diferença pro carro da frente tá aumentando?",
        "quantas voltas pra tirar a diferença pro carro da frente?",
        "a diferença pro carro da frente é grande, ataco?",
        "qual a diferença pro carro da frente em tempo de volta?",
        "qual a diferença pro carro da frente e qual o SOF?",
        "qual a diferença pro carro da frente e quanto combustível eu tenho?",
        "vale a pena atacar o carro da frente?",
    ],
)
def test_diferenca_em_outra_pergunta_continua_indo_a_ia(text: str) -> None:
    """box/diferenca-para-o-carro: so a pergunta de distancia e local; comparacao e estrategia vao a IA."""
    assert CommandRouter.try_handle_factual_query(text, _state()).handled is False
    assert hc.run_example(text).handled is False


def test_exemplo_da_ajuda_nao_conta_como_fala_dita(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """interface/ajuda-demonstracao-fala-real: montar a Ajuda nao mexe na abertura nem no log do box."""
    book = alerts.PhraseBook()
    monkeypatch.setattr(alerts, "PHRASE_BOOK", book)
    book.mark("confirm_open", "Fechado", named=True)
    with caplog.at_level("INFO"):
        hc.public_demos()
    assert book._last["confirm_open"] == "Fechado" and book._named_last is True
    assert "MOCK PIT" not in caplog.text


# --- box/all-in-one-com-hifen


@pytest.mark.parametrize("text", ["abrir painel All-in-One", "abrir painel all in one", "abre o all-in-one", "mostra o allinone"])
def test_painel_all_in_one_abre_com_hifen_ou_espaco(text: str) -> None:
    """box/all-in-one-com-hifen: as duas grafias abrem o Painel All-in-One."""
    assert [(a.name, a.params) for a in CommandRouter.parse_local_actions(text)] == [("navigate_ui", {"tab": "allinone"})]
    effects: list[tuple] = []
    routed = hc.run_example(text, effects)
    assert effects == [("ui", "allinone", None)] and "Painel All-in-One" in routed.reply


def test_all_in_one_sem_pedido_nao_troca_de_tela() -> None:
    """box/all-in-one-com-hifen: falar do painel sem pedir para abrir nao navega."""
    assert CommandRouter.parse_local_actions("o all-in-one ficou bonito") == []
    # box/overlay-desconhecido: com a palavra overlay o pedido e de overlay, nao de tela
    assert all(a.name != "navigate_ui" for a in CommandRouter.parse_local_actions("abre o overlay all-in-one"))


# --- ia/overlays-do-prompt-da-lista


def test_prompt_da_ia_lista_os_overlays_da_lista_do_roteador() -> None:
    """ia/overlays-do-prompt-da-lista: os 11 ids, com gap_rivals, nas duas listas do prompt."""
    prompt = strategist_mod.engineer_system_prompt()
    assert len(VALID_OVERLAY_IDS) == 11 and "gap_rivals" in VALID_OVERLAY_IDS
    quoted = ", ".join(f'"{oid}"' for oid in VALID_OVERLAY_IDS)
    assert f'overlays do Monitor 1 ({quoted} ou "all")' in prompt
    assert f'"target": "{"|".join(VALID_OVERLAY_IDS)}|all"' in prompt
    assert "<<" not in prompt and ">>" not in prompt
    assert '"gap_rivals" é o overlay Frente & Trás' in prompt
    # projeto/listas-gemeas: o arquivo nao guarda outra copia da lista
    source = _read("src/ai/strategist.py")
    assert '"delta_bar", "mini_fuel"' not in source and "delta_bar|mini_fuel" not in source


def test_contexto_da_ia_traz_o_estado_de_todos_os_overlays() -> None:
    """ia/overlays-do-prompt-da-lista: `overlays_status` cobre a lista inteira, inclusive o Frente & Trás."""
    raw = {"locked": False, "gap_rivals": {"enabled": True}, "radar": {"enabled": False}}
    strat = RaceStrategist(overlay_state_getter=lambda: raw)
    status = strat.build_context(_state(), "quais overlays estão ligados?")["overlays_status"]
    assert set(status) == {"locked", *VALID_OVERLAY_IDS}
    assert status["gap_rivals"] is True and status["radar"] is False and status["locked"] is False
    # o Frente & Trás nunca cai na mensagem de overlay nao encontrado, e os exemplos dela funcionam
    assert "Não achei esse overlay" in hc.run_example("mostra o overlay de garagem").reply
    for text in ("ativa o overlay frente e trás", "mostra o radar", "esconde o mapa"):
        routed = hc.run_example(text)
        assert routed.handled is True and "Não achei" not in routed.reply, text
