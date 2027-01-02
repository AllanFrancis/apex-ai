"""Ajuda, preflight e textos do pacote nos dois jogos: cada exemplo do LMU passa pelo roteador com o simulado do LMU."""

from __future__ import annotations

from pathlib import Path
import re
from types import SimpleNamespace

import pytest

from src import preflight
from src.actions import spoken
from src.actions.command_router import CommandRouter
from src.audio import alerts
from src.telemetry import iracing_client
from src.telemetry.game import IRACING, LMU, game_profile
from src.ui import help_content as hc
from src.ui.web_bridge import WebUIBridge

ROOT = Path(__file__).resolve().parents[1]
LMU_EXAMPLES = hc.all_examples(LMU)
ONLY_IRACING = re.compile(r"iracing|irating|±ir|\bsof\b|\bchat\b|reparo r[áa]pido|incidente|auto-fuel|para-brisa", re.IGNORECASE)


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


@pytest.fixture(autouse=True)
def _serious_voice(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(alerts, "PHRASE_BOOK", alerts.PhraseBook(style="serio"))


# --- interface/ajuda-exemplos-atendidos e interface/ajuda-por-jogo


@pytest.mark.parametrize("example", LMU_EXAMPLES, ids=lambda ex: ex.say)
def test_exemplo_da_ajuda_do_lmu_e_atendido(example: hc.HelpExample) -> None:
    """interface/ajuda-exemplos-atendidos: rota, acoes, efeito e resposta contra o simulado do LMU."""
    parsed = [(a.name, a.params) for a in CommandRouter.parse_local_actions(example.say)]
    assert parsed == list(example.actions)
    effects: list[tuple] = []
    routed = hc.run_example(example.say, effects, game=LMU)
    assert routed.handled is (example.route != hc.ROUTE_AI)
    assert bool(effects) is bool(example.actions)
    for piece in example.reply_has:
        assert piece in routed.reply, routed.reply
    assert routed.reply not in (spoken.LMU_NO_BOX, spoken.LMU_NO_CHAT) and not routed.pauses_auto_fuel
    if example.route == hc.ROUTE_FACTUAL:
        assert example.reply_has, "pergunta sem pedaço de resposta conferido"


def test_ajuda_do_lmu_so_tem_o_que_o_jogo_tem() -> None:
    """interface/ajuda-por-jogo: nada do iRacing no que a tela recebe, e o que so o LMU tem entra."""
    shown = {"demos": hc.public_demos(LMU), "groups": hc.public_groups(LMU), "notes": hc.help_facts(LMU)["game_notes"]}
    assert ONLY_IRACING.search(str(shown)) is None, ONLY_IRACING.search(str(shown))
    said = [ex.say for ex in LMU_EXAMPLES]
    for taught in ("quanto coloco de combustível?", "como está a energia virtual?", "tem punição?", "quem está ao volante?"):
        assert taught in said and taught not in [ex.say for ex in hc.all_examples()]
    notes = " ".join(shown["notes"])
    assert "“Enable Plugins”" in notes and "aconselha e você marca" in notes
    assert "Marque você no menu do box" in next(d["text"] for d in shown["demos"] if d["id"] == "offline_box_advice")
    assert len({d["id"] for d in shown["demos"]}) == len(shown["demos"])


def test_ajuda_do_iracing_e_a_de_sempre() -> None:
    """interface/ajuda-por-jogo: sem jogo, com o iRacing ou com jogo desconhecido, a fonte e a mesma."""
    for game in (IRACING, "outro"):
        assert hc.help_groups(game) is hc.HELP_GROUPS and hc.help_demos(game) is hc.HELP_DEMOS
        assert hc.help_facts(game)["game_notes"] == [] and hc.help_facts(game)["game_name"] == "iRacing"
    says = [ex.say for ex in hc.all_examples()]
    assert "manda boa noite no chat" in says and "tenho reparo rápido?" in says
    assert spoken.nothing_to_undo(IRACING) == spoken.NOTHING_TO_UNDO
    assert "'esconde o mapa'" in spoken.nothing_to_undo(LMU) and "litros" not in spoken.nothing_to_undo(LMU)


def test_ponte_entrega_a_ajuda_do_jogo_ativo_e_troca_com_ele() -> None:
    """interface/ajuda-por-jogo; interface/ajuda-demonstracao-fala-real: o texto guardado e por jogo e estilo."""
    app = SimpleNamespace(active_game=IRACING, tts=SimpleNamespace(is_configured=True))
    bridge = SimpleNamespace(app=app, _help_demo_style="", _help_demo_texts={}, _active_voice_id=lambda: "piper:x")
    first = WebUIBridge._help_payload(bridge)
    assert [d["id"] for d in first["demos"]] == [d.id for d in hc.HELP_DEMOS] and first["facts"]["game_notes"] == []
    app.active_game = LMU
    second = WebUIBridge._help_payload(bridge)
    assert [g["id"] for g in second["groups"]] == [g.id for g in hc.help_groups(LMU)]
    assert set(bridge._help_demo_texts) == {d.id for d in hc.help_demos(LMU)}
    assert second["facts"]["game_name"] == "Le Mans Ultimate"
    # interface/ajuda-demonstracao-fala-real: o audio de um cartao do outro jogo nao faz sortear as frases de novo
    bridge._help_demo_texts["intro"] = "a que esta na tela"
    WebUIBridge._help_demo_text(bridge, next(d for d in hc.HELP_DEMOS if d.id == "offline_fuel_tires"))
    assert WebUIBridge._help_payload(bridge)["demos"][0]["text"] == "a que esta na tela"
    app.active_game = IRACING
    assert WebUIBridge._help_payload(bridge)["groups"] == first["groups"]


def test_audio_de_demonstracao_acha_a_do_outro_jogo() -> None:
    """interface/ajuda-por-jogo: quem tinha o cartao na tela quando o jogo trocou ainda o ouve."""
    advice = hc.find_demo("offline_box_advice", IRACING)
    assert advice is not None and "Marque você" in hc.demo_text(advice)
    shared = hc.find_demo("intro", LMU)
    assert shared is not None and shared.game == LMU and hc.find_demo("inexistente", LMU) is None


def test_tela_react_acompanha_o_jogo() -> None:
    """interface/ajuda-por-jogo; interface/atalhos-na-ajuda: recarrega na troca e descarta a resposta antiga."""
    view = _read("frontend/src/views/HelpView.tsx")
    assert "}, [game]);" in view and "if (seq !== loadSeq.current) return;" in view
    assert view.count("iRacing") == 1  # o desgaste estimado, que so aparece onde nao ha leitura na pista
    assert "{facts.game_notes.map((note) => (" in view and "...(facts?.game_notes ?? [])," in view
    assert "boxByApp ? 'Auto-Fuel, alertas de bandeira, comandos de box/chat' : 'alertas de bandeira, conselho de box'" in view
    overlays = _read("frontend/src/views/OverlaysObsView.tsx")
    assert "overlays sobre o {gameName(state)}" in overlays
    # interface/so-mostra-o-que-o-jogo-tem: a descricao troca quando o jogo nao tem o recurso
    assert "without && !hasCap(state, without.cap) ? without.desc : item.desc" in overlays
    without = re.findall(r"\w+: \{ cap: '([^']+)', desc: '([^']+)' \}", overlays)
    assert [cap for cap, _ in without] == ["rating", "pit.repair_time", "delta_optimal"]
    assert all(cap in game_profile(IRACING).capabilities and cap not in game_profile(LMU).capabilities for cap, _ in without)
    assert not re.search("iRating|reparo|ótima", " ".join(desc for _, desc in without))


def test_ajuda_antiga_por_jogo_e_na_troca_com_ela_aberta() -> None:
    """interface/ajuda-por-jogo; interface/ajuda-antiga-mesma-fonte: a troca redesenha na mesma pagina."""
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QLabel

    from src.ui.desktop.help_dialog import HelpGuideDialog

    qapp = QApplication.instance() or QApplication([])
    app = SimpleNamespace(
        active_game=LMU, speak_help_demo=lambda *_a: True,
        strategist=SimpleNamespace(is_configured=False),
    )

    def page_texts() -> str:
        pages = [dlg._pages.widget(i) for i in range(dlg._pages.count())]
        return "\n".join(label.text() for page in pages for label in page.findChildren(QLabel))

    dlg = HelpGuideDialog(app)
    try:
        texts = page_texts()
        assert dlg._pages.count() == 5 and ONLY_IRACING.search(texts) is None, ONLY_IRACING.search(texts)
        assert "“Enable Plugins”" in texts and "nativo para Le Mans Ultimate" in texts
        for group in hc.help_groups(LMU):
            assert all(f"“{ex.say}”" in texts for ex in group.examples)
        assert len(dlg._audio_buttons) == len(hc.help_demos(LMU))
        assert dlg._audio_buttons[0].findChildren(QTimer) == []
        dlg._audio_buttons[0].click()
        assert len(dlg._audio_buttons[0].findChildren(QTimer)) == 1  # morre com o botao na troca de jogo
        dlg._select_page(3)
        app.active_game = IRACING
        dlg.sync_game()
        qapp.processEvents()
        texts = page_texts()
        assert dlg._pages.count() == 5 and dlg._pages.currentIndex() == 3
        assert "nativo para iRacing" in texts and "Enable Plugins" not in texts and "Le Mans" not in texts
        assert len(dlg._audio_buttons) == len(hc.HELP_DEMOS)
        kept = dlg._pages.widget(0)
        dlg.sync_game()
        assert dlg._pages.widget(0) is kept  # sem troca, nada e refeito
        assert dlg._game_timer.isActive()
        dlg.accept()
        assert not dlg._game_timer.isActive()  # fechada, para de olhar o jogo
    finally:
        dlg.close()


# --- distribuicao/codigos-do-preflight


@pytest.mark.parametrize(("missing", "code"), [((), 0), (("irsdk",), 0), (("yaml",), 2), (("irsdk", "yaml"), 2)])
def test_preflight_so_nao_barra_a_falta_da_pyirsdk(
    missing: tuple[str, ...], code: int, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """distribuicao/codigos-do-preflight"""
    monkeypatch.setattr(preflight.importlib.util, "find_spec", lambda name: None if name in missing else object())
    assert preflight.main([]) == code
    assert preflight.main(["--iracing"]) == int("irsdk" in missing)
    out = capsys.readouterr().out
    assert ("o iRacing fica indisponivel" in out) is (missing == ("irsdk",))
    assert ("[ERRO]" in out) is (code == 2)


def test_python_antigo_continua_saindo_com_um(monkeypatch: pytest.MonkeyPatch) -> None:
    """distribuicao/codigos-do-preflight: a versao vem antes dos pacotes."""
    monkeypatch.setattr(preflight, "MIN_PYTHON", (99, 0))
    monkeypatch.setattr(preflight.importlib.util, "find_spec", lambda _name: None)
    assert preflight.main([]) == 1


def test_sem_pyirsdk_o_cliente_do_iracing_so_nao_conecta(monkeypatch: pytest.MonkeyPatch) -> None:
    """distribuicao/codigos-do-preflight: a falta dela impede o iRacing, e nao derruba o app."""
    monkeypatch.setattr(iracing_client, "irsdk", None)
    client = iracing_client.IRacingClient()
    assert client.connect() is False and client.read_state().connected is False
    assert "pyirsdk" in _read("requirements.txt")


# --- distribuicao/textos-dos-dois-jogos e distribuicao/creditos-de-terceiros


def test_pacote_se_apresenta_para_os_dois_jogos() -> None:
    """distribuicao/textos-dos-dois-jogos"""
    both = "iRacing e Le Mans Ultimate"
    assert f"'Apex AI — Engenheiro de Corrida para {both}'" in _read("scripts/build_release.py")
    iss = _read("scripts/apex_ai_installer.iss")
    assert f"VersionInfoDescription=Instalador Oficial do Apex AI ({both})" in iss
    assert iss.count(f"Engenheiro de Corrida para {both}") == 2 and iss.count("iRacing") == 3
    assert "iRacing and Le Mans Ultimate" in _read("pyproject.toml")
    readme = _read("README.md")
    assert "**iRacing** e **Le Mans Ultimate** no Windows" in readme
    lmu = readme[readme.index("## Conformidade com o Le Mans Ultimate"):readme.index("## Recursos Principais")]
    for said in ("`LMU_Data`", "**Enable Plugins**", "nenhum outro comando enviado ao jogo", "nenhuma DLL"):
        assert said in lmu, said
    assert "`PitCommand` e `ChatCommand`" in readme


def test_creditos_citam_o_sdk_de_cada_jogo() -> None:
    """distribuicao/creditos-de-terceiros: tela Creditos e README; a licenca inteira vai com as estruturas."""
    for rel in ("frontend/src/views/CreditsView.tsx", "README.md"):
        text = _read(rel)
        for cited in ("pyirsdk", "Studio 397", "TinyPedal/pyLMUSharedMemory", "MIT"):
            assert cited in text, (rel, cited)
    assert "Permission is hereby granted" in _read("src/telemetry/lmu_shared_memory.py")


# --- interface/assistente-de-primeiro-uso


def test_assistente_comeca_pelo_jogo_e_avisa_do_enable_plugins() -> None:
    """interface/assistente-de-primeiro-uso: o passo do jogo vem antes do microfone e diz o que o LMU exige."""
    steps = re.findall(r"\{ id: '(\w+)', title: '[^']+', optional: (true|false) \}", _read("frontend/src/config/firstRun.ts"))
    assert steps == [("game", "false"), ("mic", "false"), ("ptt", "true"), ("voice", "false"), ("ai", "true"), ("test", "false")]
    wizard = _read("frontend/src/components/FirstRunWizard.tsx")
    step = wizard[wizard.index("cur.id === 'game'"):wizard.index("cur.id === 'mic'")]
    assert "gameOptions(cfg).map" in step and "ligue “Enable Plugins” em Settings, Gameplay" in step
