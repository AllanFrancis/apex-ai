"""Salvar confiavel: Configuracoes grava sozinha, mostra o estado e toda chamada que falha avisa."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
import shutil
import subprocess
from typing import Any, Iterator

import aiohttp
import pytest

from src.main import RaceEngineerApp
from src.telemetry.monitor import load_settings
from src.ui.web_bridge import WebUIBridge

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend" / "src"
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="node nao instalado")

SETTINGS = {"voice": {"enabled": True}, "audio": {"volume": 80}}
PROVIDERS = [
    {"id": "groq", "model": "llama", "enabled": True, "base_url": ""},
    {"id": "ollama", "model": "qwen", "enabled": False, "base_url": "http://localhost:11434"},
]
AI = {"providers": PROVIDERS, "provider_priority": ["groq", "ollama"]}


def _ts(expr: str) -> Any:
    script = (
        "import * as d from './frontend/src/config/settingsDraft.ts';"
        "import * as g from './frontend/src/config/uiGuards.ts';"
        f"console.log(JSON.stringify({expr}))"
    )
    out = subprocess.run(
        [NODE, "--no-warnings", "--input-type=module-typescript", "-e", script],
        capture_output=True, text=True, encoding="utf-8", cwd=ROOT, timeout=30,
    )
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def _js(value: object) -> str:
    return json.dumps(value)


def _source(rel: str) -> str:
    return (SRC / rel).read_text(encoding="utf-8").replace("\r\n", "\n")


@pytest.fixture
def served(tmp_path: Path) -> Iterator[tuple[RaceEngineerApp, str]]:
    cfg = load_settings(ROOT / "config" / "settings.default.yaml")
    cfg["obs"] = {"enabled": False, "port": 14895}
    app = RaceEngineerApp(
        cfg, config_path=tmp_path / "settings.yaml", mode="mock", dry_run_audio=True, enable_voice=False
    )
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)
    url = bridge.start()
    try:
        yield app, url
    finally:
        bridge.stop()
        app.stop()


def _patch(url: str, patch: dict[str, Any]) -> tuple[int, Any]:
    async def _go() -> tuple[int, Any]:
        async with aiohttp.ClientSession() as session:
            async with session.patch(f"{url}api/settings", json=patch) as r:
                return r.status, await r.json()

    return asyncio.run(_go())


# --- interface/salvar-so-o-que-mudou


@needs_node
@pytest.mark.parametrize(
    ("tag", "kind", "typed"),
    [
        ("INPUT", "text", True),
        ("INPUT", "number", True),
        ("INPUT", "password", True),
        ("input", None, True),
        ("TEXTAREA", None, True),
        ("INPUT", "checkbox", False),
        ("INPUT", "range", False),
        ("SELECT", None, False),
        ("BUTTON", "button", False),
    ],
)
def test_typed_fields_are_the_ones_that_wait_for_the_blur(tag: str, kind: str | None, typed: bool) -> None:
    """interface/salvar-so-o-que-mudou: texto, numero e chave gravam ao sair do campo; caixa, seletor e slider nao esperam."""
    assert _ts(f"d.isTypedField({_js(tag)}, {_js(kind)})") is typed


@needs_node
@pytest.mark.parametrize(
    ("key", "typing", "saving", "blocked", "step"),
    [
        ("", False, False, None, "idle"),
        ("", True, False, None, "idle"),
        ('{"a":1}', False, False, None, "schedule"),
        ('{"a":1}', True, False, None, "wait"),  # digitando: nunca a cada tecla
        ('{"a":1}', False, True, None, "wait"),  # um envio por vez
        ('{"a":1}', False, False, '{"a":1}', "wait"),  # recusada: nao reenvia sozinha
        ('{"a":2}', False, False, '{"a":1}', "schedule"),  # nova edicao destrava
    ],
)
def test_autosave_schedules_only_when_nothing_holds_it(
    key: str, typing: bool, saving: bool, blocked: str | None, step: str
) -> None:
    """interface/salvar-so-o-que-mudou + interface/estado-do-salvamento: quando a mudanca pendente e gravada."""
    assert _ts(f"d.autosaveStep({_js(key)}, {_js(typing)}, {_js(saving)}, {_js(blocked)})") == step


@needs_node
def test_autosave_waits_six_tenths_of_a_second() -> None:
    """interface/salvar-so-o-que-mudou: 0,6 s depois da ultima mudanca."""
    assert _ts("d.AUTOSAVE_DELAY_MS") == 600
    view = _source("views/SettingsView.tsx")
    assert "window.setTimeout(() => void saveNowRef.current(), AUTOSAVE_DELAY_MS)" in view
    assert "[changesKey, typing, saving, retrySeq]" in view


def test_settings_screen_has_no_save_button_and_one_way_to_save() -> None:
    """interface/salvar-so-o-que-mudou: sem botao; tudo passa pelo mesmo pedido, feito da diferenca para o app."""
    view = _source("views/SettingsView.tsx")
    card = _source("components/AIProvidersCard.tsx")
    for old in ("Salvar e Aplicar", "handleSave", "salvas e aplicadas imediatamente"):
        assert old not in view and old not in card
    assert "Tudo é salvo sozinho e vale na hora" in view
    # So o salvamento automatico, o Modo Economia (acao propria, com resposta conferida) e a saida da tela gravam
    assert view.count("onPatchSettings(") == 4
    assert "const request = { ...pendingPatch, ...target, _silent: true };" in view  # sem linha "CONFIG" no feed a cada gravacao
    assert "await onPatchSettings(request, true)" in view
    assert "onPatchSettings({ performance: { economy_mode: next } }, true)" in view
    build = view[view.index("const buildPatch"):view.index("const pendingPatch")]
    assert "onlyChanges(" in build and "buildAiPatch(" in build and "theme" not in build
    root = view[view.index('className="h-full overflow-auto space-y-3.5 pr-1 pb-6"'):view.index("<h2")]
    assert "onFocus={(e) => heldBy(e.target) && setTyping(true)}" in root
    assert "if (held && !(e.relatedTarget instanceof Node && held.contains(e.relatedTarget))) leaveField();" in root
    assert "e.key === 'Enter' && typedTarget(e.target)?.blur()" in root
    # Sair do campo grava na hora, sem depender de `typing`: o foco pode ir direto para outro campo de texto
    leave = view[view.index("const leaveField"):view.index("const typedTarget")]
    assert "autosaveStep(changesKey, false, saving, blockedKey.current) === 'schedule') void saveNowRef.current();" in leave


def test_new_key_row_is_saved_only_when_the_row_is_left() -> None:
    """interface/salvar-so-o-que-mudou: mostrar, colar e testar a chave nova nao a gravam; sair da linha grava."""
    card = _source("components/AIProvidersCard.tsx")
    row = card[card.index("data-hold-save"):card.index("Adicionar chave")]
    for inside in ("type={showKeyIds[p.id] ? 'text' : 'password'}", "Mostrar / ocultar", "Colar", "renderTestButton(", "renderTestResult(rowId)"):
        assert inside in row, inside
    view = _source("views/SettingsView.tsx")
    held = view[view.index("const heldBy"):view.index("const replaceCfg")]
    assert "target.closest('[data-hold-save]')" in held and "isTypedField(" in held


def test_leaving_the_screen_sends_what_is_pending() -> None:
    """interface/salvar-so-o-que-mudou: trocar de aba nao descarta a mudanca; a falha vai para o aviso do topo."""
    view = _source("views/SettingsView.tsx")
    leave = view[view.index("const leaveRef"):view.index("const retrySave")]
    assert "leaveRef.current = { patch: pendingPatch, key: changesKey };" in leave
    # Nem o pedido em voo nem a mudanca recusada sao repetidos; sem `quiet`, a falha vira aviso do topo
    assert "if (patch && key !== inFlightKey.current && key !== blockedKey.current) {" in leave
    assert "void onPatchSettings({ ...patch, ...target, _silent: true });" in leave
    cleanup = leave[leave.index("return () => {"):]
    assert "sendPending();" in cleanup and "mounted.current = false;" in cleanup
    assert "window.addEventListener('pagehide', sendPending);" in leave  # fechar a janela tambem envia
    save = view[view.index("const saveNow = async"):view.index("const saveNowRef")]
    gone = save[save.index("if (!mounted.current) {"):save.index("blockedKey.current = sent.key;")]
    assert "void onPatchSettings(request);" in gone  # recusa que chega com a tela fechada vai para o topo


# --- ia/salvar-limpa-esperas


@needs_node
def test_ai_is_sent_only_when_the_ai_card_changed() -> None:
    """ia/salvar-limpa-esperas: salvar outra coisa nao envia a IA; mudou algo dela, vao todos os provedores."""
    base = _ts(f"d.aiDraftOf({_js(AI)})")
    assert base == {
        "priority": ["groq", "ollama"],
        "models": {"groq": "llama", "ollama": "qwen"},
        "enabled": {"groq": True, "ollama": False},
        "urls": {"groq": "", "ollama": "http://localhost:11434"},
    }
    args = f"{_js(PROVIDERS)}, {_js(base)}, {_js(base)}"
    assert _ts(f"d.buildAiPatch({args}, {{}}, {{}})") is None
    assert _ts(f"d.buildAiPatch({args}, {_js({'groq': ['', '  ']})}, {_js({'groq': []})})") is None

    edited = {**base, "enabled": {"groq": True, "ollama": True}}
    patch = _ts(f"d.buildAiPatch({_js(PROVIDERS)}, {_js(edited)}, {_js(base)}, {{}}, {{}})")
    assert patch == {
        "provider_priority": ["groq", "ollama"],
        "providers": {
            "groq": {"enabled": True, "model": "llama"},
            "ollama": {"enabled": True, "model": "qwen", "base_url": "http://localhost:11434"},
        },
    }

    keys = _ts(f"d.buildAiPatch({args}, {_js({'groq': [' k1 ', '']})}, {_js({'ollama': ['id9']})})")
    assert keys["providers"]["groq"] == {"enabled": True, "model": "llama", "add_keys": ["k1"]}
    assert keys["providers"]["ollama"]["remove_key_ids"] == ["id9"]


@needs_node
def test_ai_priority_falls_back_to_the_default_order() -> None:
    """ia/salvar-limpa-esperas: sem prioridade vinda do app, tela e base usam a mesma ordem e nada fica pendente."""
    empty = _ts("d.aiDraftOf({providers: [], provider_priority: []})")
    assert empty["priority"] == _ts("d.DEFAULT_AI_PRIORITY") == _ts("d.aiDraftOf(null)")["priority"]


# --- interface/estado-do-salvamento


@needs_node
@pytest.mark.parametrize(
    ("key", "saving", "error", "confirmed", "status"),
    [
        ("", False, "", False, "idle"),
        ('{"a":1}', False, "", False, "pending"),
        ('{"a":1}', False, "", True, "pending"),  # "Salvo" antigo nao encobre mudanca nova
        ('{"a":1}', True, "", False, "saving"),
        ("", False, "", True, "saved"),
        ('{"a":1}', False, "porta invalida", False, "error"),
        ("", False, "nao gravou o .env", True, "error"),
    ],
)
def test_header_status(key: str, saving: bool, error: str, confirmed: bool, status: str) -> None:
    """interface/estado-do-salvamento: pendente, salvando, salvo (so confirmado) e erro."""
    assert _ts(f"d.saveStatusOf({_js(key)}, {_js(saving)}, {_js(error)}, {_js(confirmed)})") == status


def test_saved_is_announced_only_after_the_app_confirms() -> None:
    """interface/estado-do-salvamento: recusa bloqueia o reenvio e nao limpa nada; "Salvo" so depois da resposta."""
    view = _source("views/SettingsView.tsx")
    save = view[view.index("const saveNow = async"):view.index("const saveNowRef")]
    refused = save.index("if (result.kind === 'error')")
    assert save.index("readSaveResult(rawSave)") < refused
    refusal = save[refused:save.index("const saved = result.data")]
    assert "blockedKey.current = sent.key;" in refusal and "showSaveError(result.message);" in refusal
    assert "return;" in refusal and "setCfg" not in refusal and "setAiNewKeys" not in refusal
    for confirmed_only in ("setCfg(", "withoutSentKeys(prev, sent.newKeys)", "withoutSentKeys(prev, sent.removed)", "setSavedMsg('Salvo')"):
        assert save.count(confirmed_only) == 1 and save.index(confirmed_only) > refused, confirmed_only
    assert "refreshDraft(prev, sent.cfg, saved)" in save

    header = view[view.index("<h2"):view.index("Aparência")]
    for text in ("Alterações pendentes", "Salvando...", "Tentar de novo", "{saveError}"):
        assert text in header
    assert "onClick={retrySave}" in header
    retry = view[view.index("const retrySave"):view.index("const saveStatus")]
    assert "blockedKey.current = null;" in retry and "setRetrySeq((n) => n + 1);" in retry
    # O Modo Economia nao apaga o motivo de uma recusa pendente; desfazer a edicao recusada apaga
    eco = view[view.index("const toggleEconomyMode"):view.index("const showSaveError")]
    assert "if (!blockedKey.current) setSaveError('');" in eco and eco.count("setSaveError('')") == 1
    assert "if (!changesKey && refusalShown.current) {" in view


@needs_node
def test_sent_keys_leave_the_draft_and_typed_ones_stay() -> None:
    """interface/estado-do-salvamento: a chave digitada durante o envio fica; so a enviada sai, e so depois de gravada."""
    sent = {"groq": [" k1 "], "gemini": ["g1"]}
    current = {"groq": ["k1", "k2", ""], "gemini": ["g1"]}
    assert _ts(f"d.withoutSentKeys({_js(current)}, {_js(sent)})") == {"groq": ["k2"]}
    assert _ts(f"d.withoutSentKeys({_js(current)}, {{}})") == {"groq": ["k1", "k2"], "gemini": ["g1"]}


@needs_node
def test_refusal_from_the_app_reaches_the_screen_with_the_reason(served) -> None:
    """interface/estado-do-salvamento: o 400 do app vira erro com o motivo dele, e nada foi aplicado."""
    app, url = served
    before = app.get_public_settings()["audio"]["volume"]
    status, body = _patch(url, {"audio": {"volume": 31}, "obs": {"port": 70000}})
    assert status == 400 and body["ok"] is False and body["error"]
    assert app.get_public_settings()["audio"]["volume"] == before

    outcome = _ts(f"g.patchOutcome(false, {_js(body)})")
    assert _ts(f"g.readSaveResult({_js(outcome)})") == {"kind": "error", "message": body["error"]}


@needs_node
def test_value_adjusted_by_the_app_replaces_the_typed_one(served) -> None:
    """interface/estado-do-salvamento + interface/limites-das-configuracoes: margem 9 volta 5 e a tela mostra 5."""
    app, url = served
    status, body = _patch(url, {"auto_fuel": {"safety_margin_laps": 9}, "_silent": True})
    assert status == 200 and body["ok"] is not False
    saved = body["settings"]
    assert saved["auto_fuel"]["safety_margin_laps"] == 5.0

    sent = {"auto_fuel": {"safety_margin_laps": 9, "enabled": False}}
    typed_meanwhile = {"auto_fuel": {"safety_margin_laps": 9, "enabled": True}}
    server = {"auto_fuel": {"safety_margin_laps": 5.0, "enabled": False}}
    got = _ts(f"d.refreshDraft({_js(typed_meanwhile)}, {_js(sent)}, {_js(server)})")
    assert got == {"auto_fuel": {"safety_margin_laps": 5.0, "enabled": True}}
    # Rascunho igual ao app: nada pendente, entao o valor ajustado nao e reenviado em laco
    assert _ts(f"d.onlyChanges({_js(server)}, {_js(server)})") == {}


def test_partial_save_warning_does_not_loop() -> None:
    """interface/estado-do-salvamento + ia/env-gravado-inteiro: com aviso, as chaves ficam e o pedido nao se repete sozinho."""
    view = _source("views/SettingsView.tsx")
    save = view[view.index("const saveNow = async"):view.index("const saveNowRef")]
    warned = save[save.index("if (saveWarning) {"):]
    assert "blockedKey.current = 'warning';" in warned and "showSaveError(saveWarning);" in warned
    assert warned.index("showSaveError(saveWarning);") < warned.index("setSavedMsg('Salvo')")
    assert "if (blockedKey.current === 'warning' && !saving) blockedKey.current = changesKey || null;" in view


# --- interface/falha-de-chamada-aparece


@needs_node
def test_patch_outcome_is_always_an_answer() -> None:
    """interface/falha-de-chamada-aparece: HTTP de erro, corpo estranho e `ok: false` viram `{ok: false, error}`."""
    good = {"ok": True, "settings": SETTINGS}
    assert _ts(f"g.patchOutcome(true, {_js(good)})") == good
    assert _ts(f"g.patchOutcome(true, {_js({'settings': SETTINGS})})") == {"settings": SETTINGS}
    assert _ts(f"g.patchOutcome(false, {_js({'ok': False, 'error': 'porta fora da faixa'})})") == {
        "ok": False, "error": "porta fora da faixa"}
    for http_ok, body in ((False, good), (True, None), (True, [1]), (True, "x"), (True, {"ok": False})):
        got = _ts(f"g.patchOutcome({_js(http_ok)}, {_js(body)})")
        assert got["ok"] is False and got["error"], (http_ok, body)
    assert _ts("g.NO_ANSWER_ERROR")


@needs_node
def test_top_notice_keeps_the_failed_request_until_it_is_redone() -> None:
    """interface/falha-de-chamada-aparece: o aviso guarda o pedido para "Tentar de novo" e so sai quando ele e refeito."""
    volume = {"audio": {"volume": 40}, "_silent": True}
    failed = _ts(f"g.nextSaveFailure(null, {_js(volume)}, {_js({'ok': False, 'error': 'Sem resposta do app.'})})")
    assert failed == {"message": "Sem resposta do app.", "patch": volume}

    ok = {"ok": True, "settings": SETTINGS}
    other = {"overlays": {"locked": True}, "_silent": True}
    assert _ts(f"g.nextSaveFailure({_js(failed)}, {_js(other)}, {_js(ok)})") == failed  # outra gravacao nao apaga
    same_section = {"audio": {"piper_speed": 1.2}, "_silent": True}
    assert _ts(f"g.nextSaveFailure({_js(failed)}, {_js(same_section)}, {_js(ok)})") == failed  # outro campo da secao tambem nao
    assert _ts(f"g.nextSaveFailure({_js(failed)}, {_js({'audio': {'volume': 70}})}, {_js(ok)})") is None
    assert _ts(f"g.nextSaveFailure(null, {_js(other)}, {_js(ok)})") is None

    # Segunda falha: o "Tentar de novo" leva as duas, e a mais nova vence no mesmo campo
    newer = _ts(f"g.nextSaveFailure({_js(failed)}, {_js(other)}, {_js({'ok': False})})")
    assert newer["patch"] == {"audio": {"volume": 40}, "overlays": {"locked": True}, "_silent": True} and newer["message"]
    again = _ts(f"g.nextSaveFailure({_js(newer)}, {_js({'audio': {'volume': 55}})}, {_js({'ok': False})})")
    assert again["patch"]["audio"] == {"volume": 55} and again["patch"]["overlays"] == {"locked": True}
    assert _ts(f"g.nextSaveFailure({_js(newer)}, {_js(volume)}, {_js(ok)})") == newer  # falta refazer os overlays


def test_bridge_never_rejects_and_app_shows_the_notice() -> None:
    """interface/falha-de-chamada-aparece: tema, fonte, volume, overlays e OBS nao conferem a resposta; o aviso do topo confere."""
    hook = _source("hooks/useApexBridge.ts")
    patch = hook[hook.index("const patchSettings"):hook.index("const retrySave")]
    assert "patchOutcome(res.ok, await res.json().catch(() => null))" in patch
    assert "outcome = { ok: false, error: NO_ANSWER_ERROR };" in patch
    assert "if (!quiet || outcome.ok !== false) setSaveFailure((current) => nextSaveFailure(current, patch, outcome));" in patch
    assert "if (saveFailure) void patchSettings(saveFailure.patch);" in hook

    app = _source("App.tsx")
    assert "<SaveFailureBanner failure={saveFailure} onRetry={retrySave} onDismiss={dismissSaveFailure} />" in app
    assert app.count("{saveBanner}") == 3  # painel principal e as duas formas do All-in-One
    banner = _source("components/SaveFailureBanner.tsx")
    assert "{failure.message}" in banner and "Tentar de novo" in banner and "var(--accent-bad)" in banner

    link = app[app.index("const handleOpenUrl"):app.index("const handleVideoWatched")]
    assert "patchOutcome(res.ok, await res.json().catch(() => null))" in link and "NO_ANSWER_ERROR" in link
    assert "setLinkFailure(outcome.ok === false ? { message: String(outcome.error), url } : null);" in link
    assert 'title="O link não abriu"' in app and "handleOpenUrl(linkFailure.url)" in app


def test_notices_never_show_what_was_sent() -> None:
    """projeto/chave-so-no-env: o aviso mostra so o motivo; o pedido (que pode levar chave) nao vai para a tela nem para o console."""
    banner = _source("components/SaveFailureBanner.tsx")
    assert "failure.patch" not in banner and "JSON.stringify" not in banner
    view = _source("views/SettingsView.tsx")
    render = view[view.index("<h2"):]
    assert "pendingPatch" not in render and "changesKey}" not in render
    for rel in ("views/SettingsView.tsx", "hooks/useApexBridge.ts", "components/AIProvidersCard.tsx"):
        assert "console." not in _source(rel), rel
    card = _source("components/AIProvidersCard.tsx")
    assert "type={showKeyIds[p.id] ? 'text' : 'password'}" in card and "{k.masked}" in card


def test_overlay_screen_shows_failures_in_the_error_color() -> None:
    """interface/falha-de-chamada-aparece: "nao foi possivel resetar" em cor de erro; previa e copia avisam."""
    view = _source("views/OverlaysObsView.tsx")
    assert "color: resetMsg.ok ? 'var(--accent-good)' : 'var(--accent-bad)'" in view
    reset = view[view.index("const resetPositions"):view.index("const togglePreview")]
    assert reset.count("ok: false") == 2 and reset.count("RETRY_RESET") == 2
    assert "Clique em Resetar Posições para tentar de novo." in view
    preview = view[view.index("const togglePreview"):view.index("const copyText")]
    assert "catch {" in preview and preview.count("setPreviewError(") == 3  # limpa, recusa e falha de rede
    copy = view[view.index("const copyText"):view.index("const specs")]
    assert "catch {" in copy and copy.index("setCopyError('Não foi possível copiar") < copy.index("setCopiedId(id)")
    assert "{previewError || copyError}" in view


def test_help_audio_and_list_tell_when_they_fail() -> None:
    """interface/falha-de-chamada-aparece: audio da Ajuda que nao toca avisa no cartao; parar nao conta como falha."""
    view = _source("views/HelpView.tsx")
    play = view[view.index("const togglePlay"):view.index("const renderDemoCards")]
    assert "if (audioRef.current !== el) return;" in play and "setAudioErrorId(id);" in play
    assert "audio.onerror = () => failed(audio);" in play and "audio.play().catch(() => failed(audio));" in play
    stop = play[play.index("if (playingId === id || loadingId === id)"):play.index("const failed")]
    assert stop.index("audioRef.current = null;") < stop.index("current?.pause();")
    assert "Clique em Ouvir para tentar de novo." in view
    assert "Não foi possível carregar os exemplos e comandos da Ajuda." in view and "onClick={loadDemos}" in view


def test_paste_button_and_settings_actions_tell_when_they_fail() -> None:
    """interface/falha-de-chamada-aparece: Colar, controles, PIN, atalho, voz e copia de link avisam no proprio lugar."""
    card = _source("components/AIProvidersCard.tsx")
    paste = card[card.index("const pasteKey"):card.index("const runTest")]
    assert "catch {" in paste and paste.count("fail('") == 2  # area vazia e leitura bloqueada
    assert "use Ctrl+V" in paste and "{pasteErrors[rowId]}" in card

    view = _source("views/SettingsView.tsx")
    for where, how in (
        ("controllers", "Clique em Atualizar para tentar de novo."),
        ("pin", "Clique em Novo PIN para tentar de novo."),
        ("voice", "Escolha de novo para tentar."),
        ("copy", "use Ctrl+C."),
    ):
        assert f"setInlineError('{where}', '" in view and how in view, where
        assert f"{{inlineError('{where}')}}" in view, where
    ptt = view[view.index("const capturePtt"):view.index("const regeneratePin")]
    assert "if (!res.ok || !data)" in ptt and ptt.count("Clique em Gravar para tentar de novo.") == 2
    assert ptt.count("failed: true,") == 2  # as duas falhas em cor de erro; "nenhum botao em 10s" segue como aviso
    assert "pttMsg.failed ? 'var(--accent-bad)' : 'var(--accent-warn)'" in view
    assert "Atalho gravado e aplicado" not in view  # so o cabecalho diz que salvou
    voice = view[view.index("const pickVoice"):view.index("const copyUrl")]
    assert "setSelectedVoiceId(voiceIdOf(serverCfg.current));" in voice
