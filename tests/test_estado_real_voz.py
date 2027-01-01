"""Estado real da voz: uma fase por vez, igual em toda tela, com erro de microfone, frase ouvida, dica e dado antigo."""
from __future__ import annotations

import json
from pathlib import Path
import queue
import re
import shutil
import subprocess
import threading
import time
from types import SimpleNamespace
from typing import Any, Iterator

import pytest

from src.audio import voice_listener as vl_mod
from src.audio.voice_listener import WakeWordVoiceListener
from src.audio.voice_state import (
    MIC_ERROR_ACTION,
    MIC_MISSING_ACTION,
    VOICE_PHASE_LABELS,
    VOICE_PHASES,
    voice_phase,
    voice_problem,
    voice_view,
)
from src.main import RaceEngineerApp
from src.obs.overlay_server import _build_preview_state
from src.telemetry.monitor import load_settings
from src.telemetry.state import RaceState
from src.ui.overlay_host import apply_bridge_voice_phase
from src.ui.web_bridge import WebUIBridge

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend" / "src"

VOICE_SCREENS = {
    "barra inferior": "components/VoiceOrbDock.tsx",
    "Pit Wall": "views/PitWallView.tsx",
    "Modo Foco": "views/FocusModeView.tsx",
    "All-in-One": "views/AllInOneDashboardView.tsx",
    "painel do celular": "views/CompanionDashView.tsx",
}


def _ts(expr: str) -> Any:
    """Avalia `expr` com as funcoes puras de `voiceState.ts` em `v`."""
    node = shutil.which("node")
    assert node, "node e necessario para conferir as funcoes puras da interface"
    script = f"import * as v from './frontend/src/config/voiceState.ts';console.log(JSON.stringify({expr}))"
    out = subprocess.run(
        [node, "--no-warnings", "--input-type=module-typescript", "-e", script],
        capture_output=True, text=True, encoding="utf-8", cwd=ROOT, timeout=30,
    )
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def _js(value: object) -> str:
    return json.dumps(value, ensure_ascii=False)


def _source(rel: str) -> str:
    return (SRC / rel).read_text(encoding="utf-8").replace("\r\n", "\n")


class _Voice:
    """A escuta vista pela ponte: so os atributos que o estado publico le."""

    def __init__(self, status: str = "listening", *, running: bool = True, mode: str = "wake_word") -> None:
        self.status = status
        self.status_detail = ""
        self.mic_error = ""
        self.missing_mic: str | None = None
        self.is_running = running
        self.mode = mode
        self.stt_provider = "whisper"
        self.groq_whisper_auto = True
        self.whisper_model = "small"
        self.active_stt_engine = "whisper_local"
        self.wake_words = ["apex", "engenheiro"]
        self.mic_device = None
        self.energy_threshold = 0.015
        self.silence_timeout_sec = 0.9
        self.last_heard = ""
        self.last_heard_age_sec: float | None = None
        self.last_rms = 0.0

    def stop(self) -> None:
        self.is_running = False


@pytest.fixture
def app(tmp_path: Path) -> Iterator[RaceEngineerApp]:
    cfg = load_settings(ROOT / "config" / "settings.default.yaml")
    cfg["obs"] = {"enabled": False, "port": 14896}
    app = RaceEngineerApp(
        cfg, config_path=tmp_path / "settings.yaml", env_path=tmp_path / ".env", mode="mock", dry_run_audio=True,
        enable_voice=False,
    )
    app.latest_state.connected = True
    yield app
    app.voice = None
    app.stop()


def _use(app: RaceEngineerApp, voice: _Voice) -> None:
    """Troca a escuta do app pela de teste."""
    setattr(app, "voice", voice)


def _phase(**kw: Any) -> str:
    base = dict(status="listening", running=True, sim_connected=True, speaking=False, thinking=False, volume_pct=80)
    base.update(kw)
    return voice_phase(**base)


def _listener(mode: str = "wake_word", **kw: Any) -> tuple[WakeWordVoiceListener, list[str]]:
    commands: list[str] = []
    listener = WakeWordVoiceListener(mode=mode, stt_provider="google", on_command=commands.append, **kw)
    return listener, commands


def _hear(listener: WakeWordVoiceListener, text: str, *, is_ptt: bool = False) -> bool:
    return listener._handle_transcript(text, is_ptt=is_ptt, during_speech=False, speech_end_ts=time.monotonic())


# --- voz/fases-da-voz


def test_vocabulario_tem_as_quatorze_fases_na_ordem_de_prioridade() -> None:
    """voz/fases-da-voz: um vocabulario so, na ordem em que uma fase ganha da outra, cada uma com rotulo em portugues."""
    assert VOICE_PHASES == (
        "unavailable", "speaking", "thinking", "off", "mic_error", "reconnecting", "loading", "standby",
        "hearing", "transcribing", "armed", "muted", "ptt_ready", "listening",
    )
    assert VOICE_PHASE_LABELS["listening"] == "ESCUTANDO"
    assert VOICE_PHASE_LABELS["transcribing"] == "TRANSCREVENDO"
    assert VOICE_PHASE_LABELS["thinking"] == "PENSANDO"
    assert VOICE_PHASE_LABELS["speaking"] == "FALANDO"
    assert VOICE_PHASE_LABELS["muted"] == "ENGENHEIRO MUDO"
    assert VOICE_PHASE_LABELS["mic_error"] == "ERRO NO MICROFONE"
    assert len(set(VOICE_PHASE_LABELS.values())) == len(VOICE_PHASES)


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("listening", "listening"),
        ("ptt_idle", "ptt_ready"),
        ("armed", "armed"),
        ("hearing", "hearing"),
        ("ptt_recording", "hearing"),
        ("transcribing", "transcribing"),
        ("processing", "thinking"),
        ("loading", "loading"),
        ("reconnecting", "reconnecting"),
        ("error", "mic_error"),
        ("unavailable", "unavailable"),
        ("disabled", "off"),
    ],
)
def test_cada_status_da_escuta_vira_uma_fase(status: str, expected: str) -> None:
    """voz/fases-da-voz: todo status que a escuta emite tem a sua fase, e nenhum cai em "escutando" por falta de opcao."""
    assert _phase(status=status) == expected


def test_prioridade_entre_fases_que_valem_juntas() -> None:
    """voz/fases-da-voz: quando mais de uma vale, ganha a que vem antes no vocabulario."""
    # falando ganha de tudo, menos de voz indisponivel; vale ate com o microfone desligado (alerta falado)
    assert _phase(status="disabled", running=False, speaking=True) == "speaking"
    assert _phase(status="error", speaking=True) == "speaking"
    assert _phase(status="unavailable", running=False, speaking=True) == "unavailable"
    # pensando vale para o comando digitado, com o microfone desligado
    assert _phase(status="disabled", running=False, thinking=True) == "thinking"
    assert _phase(status="listening", speaking=True, thinking=True) == "speaking"
    # escuta parada nao e "pensando" so porque o ultimo status ficou em processing
    assert _phase(status="processing", running=False) == "off"
    # erro de microfone aparece mesmo sem simulador; sem erro, sem simulador e espera
    assert _phase(status="error", sim_connected=False) == "mic_error"
    assert _phase(status="reconnecting", sim_connected=False) == "reconnecting"
    assert _phase(status="listening", sim_connected=False) == "standby"
    assert _phase(status="hearing", sim_connected=False) == "standby"
    # mudo so no repouso: ouvindo, transcrevendo e armado continuam aparecendo com volume zero
    assert _phase(status="listening", volume_pct=0) == "muted"
    assert _phase(status="ptt_idle", volume_pct=0) == "muted"
    assert _phase(status="listening", volume_pct=1) == "listening"
    assert _phase(status="armed", volume_pct=0) == "armed"
    assert _phase(status="transcribing", volume_pct=0) == "transcribing"


def test_comando_digitado_fica_em_pensando_ate_a_resposta(app: RaceEngineerApp, monkeypatch: pytest.MonkeyPatch) -> None:
    """voz/fases-da-voz: `thinking` cobre o comando digitado enquanto a resposta e montada, e acaba mesmo se ela falhar."""
    monkeypatch.setattr(app, "_append_radio_audit", lambda record: None)
    seen: list[str] = []

    def ask(cmd: str, state: Any, **kw: Any) -> Any:
        seen.append(app.get_voice_view()["phase"])
        return SimpleNamespace(
            text="ok", source="local", latency_ms=1, context_bytes=0, pauses_auto_fuel=False, executed_actions=[]
        )

    monkeypatch.setattr(app.strategist, "ask", ask)
    assert app.get_voice_view()["phase"] == "off"
    app.handle_command("como esta o combustivel?")
    assert seen == ["thinking"]
    assert app.get_voice_view()["phase"] == "off"

    def broken(cmd: str, state: Any, **kw: Any) -> Any:
        raise RuntimeError("provedor caiu")

    monkeypatch.setattr(app.strategist, "ask", broken)
    with pytest.raises(RuntimeError):
        app.handle_command("e os pneus?")
    assert app.get_voice_view()["phase"] == "off"


def test_armado_acaba_quando_a_janela_da_chamada_fecha() -> None:
    """voz/fases-da-voz + voz/palavra-de-chamada: passada a janela de 8,5 s, a tela nao continua dizendo PODE FALAR."""
    listener, _ = _listener()
    listener._armed_until = time.monotonic() + 5.0
    listener._set_status("armed", "Aguardando seu comando...")
    assert listener.status == "armed"
    listener._armed_until = time.monotonic() - 0.01
    assert listener.status == "listening"
    ptt, _ = _listener(mode="ptt")
    ptt._set_status("armed", "x")
    assert ptt.status == "ptt_idle"
    # so o armado expira sozinho
    listener._set_status("transcribing", "x")
    assert listener.status == "transcribing"


def test_ouvindo_voce_nao_fica_preso_depois_de_fala_descartada(monkeypatch: pytest.MonkeyPatch) -> None:
    """voz/fases-da-voz: gravacao que comecou em silencio e terminou por cima do engenheiro volta ao repouso, aceita ou nao."""
    monkeypatch.setattr(
        vl_mod, "sr", SimpleNamespace(AudioData=lambda *a: a, UnknownValueError=LookupError, Recognizer=lambda: None)
    )
    for heard in ("que calor hoje", ""):
        listener = WakeWordVoiceListener(
            mode="wake_word", stt_provider="google", on_command=lambda _c: None, should_listen=lambda: True
        )
        setattr(listener, "_recognizer", SimpleNamespace(recognize_google=lambda *a, **k: heard))
        listener._stop_event.clear()
        q: queue.Queue = queue.Queue()
        q.put((b"\x01\x00" * 16000, False, time.monotonic(), 0, True))
        q.put(None)
        started = threading.Event()
        original = listener._restore_idle_status

        def restore_then_hear() -> None:
            original()
            if not started.is_set():
                started.set()
                listener._set_status("hearing", "Captando voz...")

        monkeypatch.setattr(listener, "_restore_idle_status", restore_then_hear)
        listener._stt_loop(threading.Event(), q)
        assert listener.status == "listening", heard


def test_carregando_nao_e_atropelado_pela_abertura_do_microfone() -> None:
    """voz/fases-da-voz: enquanto o reconhecimento local carrega, voltar ao repouso mantem CARREGANDO VOZ."""
    listener, _ = _listener()
    listener._stop_event.clear()
    listener._warming = True
    listener._restore_idle_status()
    assert listener.status == "loading"
    listener._warming = False
    listener._restore_idle_status()
    assert listener.status == "listening"


def test_fase_usa_o_estado_que_o_payload_ja_guardou(app: RaceEngineerApp) -> None:
    """projeto/estado-lido-por-copia-unica: a fase sai do mesmo estado que o resto do payload, nao de uma releitura."""
    _use(app, _Voice("listening"))
    assert app.get_voice_view()["phase"] == "listening"
    assert app.get_voice_view(RaceState())["phase"] == "standby"
    src = (ROOT / "src" / "ui" / "web_bridge.py").read_text(encoding="utf-8")
    assert src.count("self.app.get_voice_view(s)") == 2 and "get_voice_view()" not in src


# --- interface/fase-da-voz-em-toda-tela


@pytest.mark.parametrize(
    ("status", "running", "expected"),
    [("transcribing", True, "transcribing"), ("armed", True, "armed"), ("error", True, "mic_error"), ("disabled", False, "off")],
)
def test_fase_sai_igual_no_state_no_fast_e_no_apex_live(
    app: RaceEngineerApp, status: str, running: bool, expected: str
) -> None:
    """interface/fase-da-voz-em-toda-tela: os dois serializadores (interface e OBS) levam a mesma fase."""
    _use(app, _Voice(status, running=running))
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)
    state = bridge.build_state_payload()
    assert state["voice"]["phase"] == expected
    assert state["voice"]["status"] == status
    assert bridge.build_fast_payload()["voice_phase"] == expected
    assert app.get_apex_live_snapshot()["voice_phase"] == expected


def test_sem_escuta_o_estado_publico_diz_microfone_desligado(app: RaceEngineerApp) -> None:
    """interface/fase-da-voz-em-toda-tela: app sem escuta nenhuma ainda entrega fase e problema."""
    app.voice = None
    voice = WebUIBridge(app, host="127.0.0.1", port=0).build_state_payload()["voice"]
    assert (voice["phase"], voice["problem"], voice["wake_words"], voice["last_heard_age_sec"]) == ("off", None, [], None)


def test_processo_dos_overlays_recebe_a_fase_pelo_fast_e_pelo_state() -> None:
    """interface/fase-da-voz-em-toda-tela: o `apex_live` dos overlays acompanha os dois quadros e ignora fase desconhecida."""
    live: dict[str, Any] = {"voice_phase": "off", "voice_problem": None}
    apply_bridge_voice_phase(live, {"type": "fast", "voice_phase": "hearing"})
    assert live == {"voice_phase": "hearing", "voice_problem": None}
    problem = {"code": "mic_error", "text": "Erro no microfone: x", "action": MIC_ERROR_ACTION}
    apply_bridge_voice_phase(live, {"type": "state", "voice": {"phase": "mic_error", "problem": problem}})
    assert live == {"voice_phase": "mic_error", "voice_problem": problem}
    # o quadro rapido nao traz o problema: ele fica como veio do ultimo state
    apply_bridge_voice_phase(live, {"type": "fast", "voice_phase": "inventada"})
    assert live == {"voice_phase": "mic_error", "voice_problem": problem}
    apply_bridge_voice_phase(live, {"type": "state", "voice": {"phase": "listening", "problem": None}})
    assert live == {"voice_phase": "listening", "voice_problem": None}
    apply_bridge_voice_phase(live, {"type": "outro", "voice_phase": "speaking"})
    assert live["voice_phase"] == "listening"


def test_previa_do_obs_traz_a_fase() -> None:
    """interface/fase-da-voz-em-toda-tela: o serializador do OBS entrega a fase tambem na previa."""
    live = _build_preview_state()["apex_live"]
    assert live["voice_phase"] == "speaking" and live["voice_phase"] in VOICE_PHASES
    assert live["voice_problem"] is None


def test_mapa_de_rotulos_do_frontend_e_igual_ao_do_python() -> None:
    """interface/fase-da-voz-em-toda-tela: um mapa unico de rotulos, com as mesmas fases e textos do Python (projeto/listas-gemeas)."""
    assert _ts("v.VOICE_PHASE_LABELS") == VOICE_PHASE_LABELS
    assert _ts("Object.keys(v.VOICE_PHASE_LABELS)") == list(VOICE_PHASES)
    assert sorted(_ts("Object.keys(v.VOICE_PHASE_TONES)")) == sorted(VOICE_PHASES)


def test_fase_desconhecida_ou_ausente_aparece_como_microfone_desligado() -> None:
    """interface/fase-da-voz-em-toda-tela: a tela nunca inventa "escutando" para o que nao conhece."""
    got = _ts(
        "[v.voicePhaseOf(null), v.voicePhaseOf({}), v.voicePhaseOf({phase:'inventada'}), v.voicePhaseOf({phase:'toString'}),"
        " v.voicePhaseOf({phase:'thinking'}), v.voicePhaseLabel({phase:'transcribing'}), v.voicePhaseLabel(undefined)]"
    )
    assert got == ["off", "off", "off", "off", "thinking", "TRANSCREVENDO", "MICROFONE DESLIGADO"]


@pytest.mark.parametrize("screen", sorted(VOICE_SCREENS))
def test_cada_tela_mostra_a_fase_pelo_mapa_unico(screen: str) -> None:
    """interface/fase-da-voz-em-toda-tela: as cinco telas usam o mapa unico e nenhuma escreve rotulo de fase a mao."""
    src = _source(VOICE_SCREENS[screen])
    assert re.search(r"from '\.\./(config/voiceState|components/VoiceStatus)'", src), screen
    assert re.search(r"voicePhaseOf\(state\?\.voice\)|<VoicePhaseChip voice=\{state\?\.voice\}|<VoiceStatusStrip\s+voice=\{state\?\.voice\}", src), screen
    for label in VOICE_PHASE_LABELS.values():
        assert f"'{label}'" not in src, (screen, label)
    assert "'PAUSADO'" not in src and "'PTT ATIVO'" not in src, screen


def test_onda_do_modo_foco_le_a_fase_do_quadro_rapido() -> None:
    """interface/fase-da-voz-em-toda-tela: o "thinking" que o Modo Foco espera vem de `voice_phase`, que o Python emite."""
    src = _source("views/FocusModeView.tsx")
    assert "status: f.voice_phase || 'off'," in src and "f.voice_status" not in src
    assert "f.status === 'thinking'" in src and "voice_phase?: string;" in _source("types/telemetry.ts")


def test_etiqueta_e_faixa_de_voz_saem_do_mapa() -> None:
    """interface/fase-da-voz-em-toda-tela: o componente comum tira rotulo e cor do mapa, sem texto proprio."""
    src = _source("components/VoiceStatus.tsx")
    assert "voicePhaseLabel(voice)" in src and "VOICE_TONE_STYLES[VOICE_PHASE_TONES[voicePhaseOf(voice)]]" in src
    assert "<VoicePhaseChip voice={voice} />" in src and re.search(r"<VoiceCaptionText\s+voice=\{voice\}\s+feed=\{feed\}", src)


# --- interface/microfone-com-erro-diz-o-que-fazer


def test_problema_do_microfone_tem_texto_e_o_que_fazer() -> None:
    """interface/microfone-com-erro-diz-o-que-fazer: erro, microfone salvo ausente e voz indisponivel; sem problema, None."""
    err = voice_problem(
        status="error", detail="Erro no microfone: Device unavailable (tentando reconectar...)", running=True, missing_mic=None
    )
    assert err == {"code": "mic_error", "text": "Erro no microfone: Device unavailable", "action": MIC_ERROR_ACTION}
    assert "Configurações > Voz" in MIC_ERROR_ACTION

    gone = voice_problem(status="listening", detail="", running=True, missing_mic="Mesa USB")
    assert gone is not None and gone["code"] == "mic_missing" and gone["action"] == MIC_MISSING_ACTION
    assert "Mesa USB" in gone["text"] and "padrão do Windows" in gone["text"]

    # o erro de abertura ganha do aviso de microfone ausente
    both = voice_problem(status="error", detail="", running=True, missing_mic="Mesa USB")
    assert both is not None and both["code"] == "mic_error" and both["text"] == "Erro no microfone."

    off = voice_problem(status="unavailable", detail="Instale sounddevice e SpeechRecognition", running=False, missing_mic=None)
    assert off is not None and off["code"] == "unavailable" and off["action"]

    assert voice_problem(status="listening", detail="", running=True, missing_mic=None) is None
    assert voice_problem(status="reconnecting", detail="Reconectando microfone...", running=True, missing_mic=None) is None
    # escuta desligada nao reclama de microfone
    assert voice_problem(status="error", detail="x", running=False, missing_mic="Mesa USB") is None


def test_mensagem_do_erro_da_escuta_chega_ao_payload(app: RaceEngineerApp) -> None:
    """interface/microfone-com-erro-diz-o-que-fazer: a mensagem "Erro no microfone: ..." entra em `voice.problem`."""
    listener, _ = _listener()
    listener._set_status("error", "Erro no microfone: Invalid device [PaErrorCode -9996] (tentando reconectar...)")
    assert listener.status_detail.startswith("Erro no microfone: Invalid device")
    view = voice_view(listener, sim_connected=True, speaking=False, thinking=False, volume_pct=80)
    assert view["phase"] == "off" and view["problem"] is None  # escuta nao iniciada: sem thread, sem problema

    voice = _Voice("error")
    voice.status_detail = listener.status_detail
    _use(app, voice)
    payload = WebUIBridge(app, host="127.0.0.1", port=0).build_state_payload()["voice"]
    assert payload["phase"] == "mic_error"
    assert payload["problem"] == {
        "code": "mic_error",
        "text": "Erro no microfone: Invalid device [PaErrorCode -9996]",
        "action": MIC_ERROR_ACTION,
    }
    assert app.get_apex_live_snapshot()["voice_problem"] == payload["problem"]

    voice.status, voice.status_detail = "listening", "Ouvindo 'apex'..."
    assert WebUIBridge(app, host="127.0.0.1", port=0).build_state_payload()["voice"]["problem"] is None


def test_microfone_salvo_ausente_vira_problema_e_some_quando_volta(
    app: RaceEngineerApp, monkeypatch: pytest.MonkeyPatch
) -> None:
    """interface/microfone-com-erro-diz-o-que-fazer + voz/microfone-salvo-ausente: a escuta segue no padrao e a tela avisa."""
    listener, _ = _listener(mic_device="Mesa USB que saiu")
    found: dict[str, int | None] = {"index": None}
    monkeypatch.setattr(vl_mod, "resolve_device_index", lambda sd, name, kind: found["index"])
    assert listener.missing_mic is None
    assert listener._mic_target() is None
    assert listener.missing_mic == "Mesa USB que saiu"
    assert listener.mic_device == "Mesa USB que saiu"

    voice = _Voice("listening")
    voice.missing_mic = listener.missing_mic
    _use(app, voice)
    payload = WebUIBridge(app, host="127.0.0.1", port=0).build_state_payload()["voice"]
    assert payload["phase"] == "listening"  # a escuta funciona; o aviso vai no problema
    assert payload["problem"]["code"] == "mic_missing" and "Mesa USB que saiu" in payload["problem"]["text"]

    found["index"] = 3
    assert listener._mic_target() == 3
    assert listener.missing_mic is None
    listener.mic_device = None
    listener._missing_mic = "resto"
    assert listener._mic_target() is None and listener.missing_mic is None


def test_legenda_mostra_o_problema_como_erro_com_o_que_fazer() -> None:
    """interface/microfone-com-erro-diz-o-que-fazer: o erro ganha da frase ouvida, da resposta e da dica."""
    feed = [{"kind": "radio", "text": "Copiado."}]
    broken = {"code": "mic_error", "text": "Erro no microfone: sumiu", "action": MIC_ERROR_ACTION}
    voice = {"phase": "mic_error", "problem": broken, "last_heard": "apex box", "last_heard_age_sec": 1}
    assert _ts(f"v.voiceCaption({_js(voice)}, {_js(feed)})") == {
        "heard": None, "text": f"Erro no microfone: sumiu {MIC_ERROR_ACTION}", "isError": True,
    }
    # microfone salvo ausente: a escuta funciona, entao o aviso cede a vez a frase recente e volta quando ela vence
    gone = {"code": "mic_missing", "text": "Microfone “Mesa” não encontrado.", "action": MIC_MISSING_ACTION}
    fresh = {"phase": "listening", "problem": gone, "last_heard": "apex box", "last_heard_age_sec": 30}
    assert _ts(f"v.voiceCaption({_js(fresh)}, {_js(feed)})") == {"heard": "apex box", "text": "Copiado.", "isError": False}
    stale = dict(fresh, last_heard_age_sec=30.1)
    assert _ts(f"v.voiceCaption({_js(stale)}, {_js(feed)})") == {
        "heard": None, "text": f"Microfone “Mesa” não encontrado. {MIC_MISSING_ACTION}", "isError": True,
    }
    assert "desligue e ligue o MIC" in MIC_MISSING_ACTION
    assert _ts(f"v.voiceProblemText({_js({'problem': {'code': 'x', 'text': 'Só o texto', 'action': ''}})})") == "Só o texto"
    assert _ts("[v.voiceProblemText({problem:null}), v.voiceProblemText({problem:{code:'x',text:'  ',action:'a'}}), v.voiceProblemText(null)]") == [None, None, None]


def test_as_cinco_telas_mostram_o_problema_em_cor_de_erro() -> None:
    """interface/microfone-com-erro-diz-o-que-fazer: cada tela tem o aviso com `role="alert"` e a cor de erro."""
    strip = _source("components/VoiceStatus.tsx")
    assert "caption.isError" in strip and 'role="alert"' in strip and "var(--accent-bad)" in strip
    dock = _source("components/VoiceOrbDock.tsx")
    assert "voiceCap.isError" in dock and "role={captionIsError ? 'alert' : undefined}" in dock
    assert "color: captionIsError ? 'var(--accent-bad)'" in dock
    for rel in ("views/PitWallView.tsx", "views/FocusModeView.tsx"):
        src = _source(rel)
        assert "voiceProblemText(state?.voice)" in src and 'role="alert"' in src and "style={VOICE_TONE_STYLES.bad}" in src, rel
    for rel in ("views/AllInOneDashboardView.tsx", "views/CompanionDashView.tsx"):
        assert re.search(r"<VoiceStatusStrip\s+voice=\{state\?\.voice\}\s+feed=\{state\?\.feed\}", _source(rel)), rel


def test_o_que_fazer_nao_e_cortado_nas_telas_estreitas() -> None:
    """interface/microfone-com-erro-diz-o-que-fazer: na faixa do celular e do All-in-One o problema quebra em linhas; na barra, duas linhas e o texto inteiro no `title`."""
    strip = _source("components/VoiceStatus.tsx")
    err_class = re.search(r'errorClassName="([^"]+)"', strip)
    assert err_class and "truncate" not in err_class.group(1)
    assert "whitespace-normal" in err_class.group(1) and "basis-full" in err_class.group(1)
    assert "className={`${errorClassName ?? className} font-semibold`}" in strip and "title={caption.text}" in strip
    assert "flex flex-wrap" in strip
    dock = _source("components/VoiceOrbDock.tsx")
    assert "captionIsError ? 'line-clamp-2 font-semibold' : 'truncate'" in dock and "title={captionHeard ?" in dock


def test_erro_do_microfone_continua_na_tela_ate_o_microfone_abrir() -> None:
    """interface/microfone-com-erro-diz-o-que-fazer: apertar o Push-to-Talk ou salvar um ajuste nao apaga o erro que persiste."""
    voice = _Voice("error")
    voice.mic_error = "Erro no microfone: Device unavailable"
    voice.status_detail = "Reconectando microfone..."  # detalhe de outro status nao vira texto do erro
    for status in ("ptt_recording", "listening", "ptt_idle", "error", "reconnecting"):
        voice.status = status
        view = voice_view(voice, sim_connected=True, speaking=False, thinking=False, volume_pct=80)
        assert view["phase"] == "mic_error", status
        assert view["problem"] == {
            "code": "mic_error", "text": "Erro no microfone: Device unavailable", "action": MIC_ERROR_ACTION,
        }, status
    voice.mic_error = ""  # o microfone abriu
    voice.status = "listening"
    view = voice_view(voice, sim_connected=True, speaking=False, thinking=False, volume_pct=80)
    assert (view["phase"], view["problem"]) == ("listening", None)
    # escuta desligada: o erro antigo nao aparece
    voice.mic_error, voice.status, voice.is_running = "Erro no microfone: x", "disabled", False
    view = voice_view(voice, sim_connected=True, speaking=False, thinking=False, volume_pct=80)
    assert (view["phase"], view["problem"]) == ("off", None)

    listener, _ = _listener()
    assert listener.mic_error == ""


# --- interface/frase-ouvida-com-a-resposta


def test_so_o_que_foi_aceito_entra_na_ultima_frase_ouvida() -> None:
    """interface/frase-ouvida-com-a-resposta: conversa sem a palavra de chamada fica em `last_discard`, nao em `last_heard`."""
    listener, commands = _listener()
    assert listener.last_heard == "" and listener.last_heard_age_sec is None

    assert _hear(listener, "vamos almoçar depois da corrida") is False
    assert listener.last_heard == "" and listener.last_heard_age_sec is None
    assert (listener.last_discard or {})["heard"] == "vamos almoçar depois da corrida"

    assert _hear(listener, "apex coloca trinta litros") is True
    assert listener.last_heard == "apex coloca trinta litros"
    assert commands == ["coloca trinta litros"]
    age = listener.last_heard_age_sec
    assert age is not None and 0.0 <= age < 5.0

    assert _hear(listener, "que calor hoje") is False
    assert listener.last_heard == "apex coloca trinta litros"


def test_push_to_talk_e_janela_armada_tambem_marcam_a_frase() -> None:
    """interface/frase-ouvida-com-a-resposta: a frase do botao e o comando dito na janela da chamada contam como ouvidos."""
    ptt, ptt_cmds = _listener(mode="ptt")
    assert _hear(ptt, "troca os quatro pneus", is_ptt=True) is True
    assert ptt.last_heard == "troca os quatro pneus" and ptt_cmds == ["troca os quatro pneus"]

    wake, wake_cmds = _listener()
    wake._armed_until = time.monotonic() + 5.0
    assert _hear(wake, "limpa o para-brisa") is True
    assert wake.last_heard == "limpa o para-brisa" and wake_cmds == ["limpa o para-brisa"]


def test_idade_da_frase_vai_no_payload(app: RaceEngineerApp) -> None:
    """interface/frase-ouvida-com-a-resposta: `last_heard_age_sec` acompanha `last_heard`; sem frase, e `null`."""
    voice = _Voice("listening")
    _use(app, voice)
    bridge = WebUIBridge(app, host="127.0.0.1", port=0)
    assert bridge.build_state_payload()["voice"]["last_heard_age_sec"] is None
    voice.last_heard, voice.last_heard_age_sec = "apex box", 12.3456
    got = bridge.build_state_payload()["voice"]
    assert (got["last_heard"], got["last_heard_age_sec"]) == ("apex box", 12.3)


def test_frase_aparece_por_trinta_segundos() -> None:
    """interface/frase-ouvida-com-a-resposta: os dois lados do limite de 30 s, e nada sem idade ou sem texto."""
    def heard(text: Any, age: Any) -> Any:
        return _ts(f"v.heardLine({_js({'last_heard': text, 'last_heard_age_sec': age})})")

    assert _ts("v.HEARD_FRESH_SEC") == 30
    assert heard("apex box", 0) == "apex box"
    assert heard("  apex box ", 30) == "apex box"
    assert heard("apex box", 30.1) is None
    assert heard("apex box", None) is None
    assert heard("apex box", -1) is None
    assert heard("   ", 1) is None
    assert _ts("v.heardLine(null)") is None


def test_frase_ouvida_vem_junto_da_resposta_quando_ela_chega() -> None:
    """interface/frase-ouvida-com-a-resposta: antes da resposta so a frase; depois, a frase e a resposta; vencida, so a resposta."""
    voice = {"phase": "speaking", "mode": "wake_word", "last_heard": "apex coloca trinta litros", "last_heard_age_sec": 2}
    waiting = [{"kind": "radio", "text": "Antigo."}, {"kind": "pilot", "text": "coloca trinta litros"}]
    answered = waiting + [{"kind": "radio", "text": "Trinta litros no box."}]
    assert _ts(f"v.voiceCaption({_js(voice)}, {_js(waiting)})") == {
        "heard": "apex coloca trinta litros", "text": "", "isError": False,
    }
    assert _ts(f"v.voiceCaption({_js(voice)}, {_js(answered)})") == {
        "heard": "apex coloca trinta litros", "text": "Trinta litros no box.", "isError": False,
    }
    # enquanto a resposta nao veio (chamada sozinha, transcrevendo, pensando), o item antigo do feed nao posa de resposta
    old_feed = [{"kind": "radio", "text": "Marquei 42 litros pro box."}]
    for pending in ("armed", "hearing", "transcribing", "thinking"):
        called = dict(voice, phase=pending, last_heard="apex")
        assert _ts(f"v.voiceCaption({_js(called)}, {_js(old_feed)})") == {"heard": "apex", "text": "", "isError": False}, pending
    old = dict(voice, phase="listening", last_heard_age_sec=31)
    assert _ts(f"v.voiceCaption({_js(old)}, {_js(answered)})") == {
        "heard": None, "text": "Trinta litros no box.", "isError": False,
    }
    assert _ts(f"[v.replyLine([]), v.replyLine(null), v.replyLine({_js(waiting)})]") == [None, None, None]


def test_barra_e_modo_foco_mostram_a_frase_entre_aspas() -> None:
    """interface/frase-ouvida-com-a-resposta: a frase nao depende mais de o Push-to-Talk estar apertado."""
    dock = _source("components/VoiceOrbDock.tsx")
    assert "“{captionHeard}”" in dock and "last_heard && isPtt" not in dock
    assert "heardLine(state?.voice) ?? lastPilot?.text" in _source("views/FocusModeView.tsx")
    assert "“{caption.heard}”" in _source("components/VoiceStatus.tsx")


# --- interface/dica-segue-a-ativacao


@pytest.mark.parametrize(
    ("voice", "expected"),
    [
        ({"mode": "wake_word", "wake_words": ["apex", "engenheiro"]}, "Diga “Apex” e o comando"),
        ({"mode": "wake_word", "wake_words": ["chefe"], "ptt_binding": "joy:0:5", "ptt_formatted": "Botão 6"}, "Diga “Chefe” e o comando"),
        ({"mode": "ptt", "wake_words": ["apex"], "ptt_binding": "joy:0:5", "ptt_formatted": "Botão 6"}, "Segure Botão 6 e fale"),
        ({"mode": "ptt", "wake_words": ["apex"], "ptt_binding": "key:f13", "ptt_formatted": ""}, "Segure key:f13 e fale"),
        ({"mode": "ptt", "wake_words": ["apex"], "ptt_binding": None, "ptt_formatted": ""}, "Grave um atalho de Push-to-Talk em Configurações > Voz"),
        ({"mode": "both", "wake_words": ["engenheiro"], "ptt_binding": "joy:0:5", "ptt_formatted": "Botão 6"}, "Diga “Engenheiro” e o comando, ou segure Botão 6 e fale"),
        ({"mode": "both", "wake_words": ["apex"], "ptt_binding": None}, "Diga “Apex” e o comando, ou grave um atalho de Push-to-Talk em Configurações > Voz"),
        ({"mode": "both", "wake_words": [], "ptt_binding": None}, "Diga “Apex” e o comando, ou grave um atalho de Push-to-Talk em Configurações > Voz"),
        ({}, "Diga “Apex” e o comando"),
        ({"mode": "outro", "wake_words": ["  "]}, "Diga “Apex” e o comando"),
    ],
)
def test_dica_segue_modo_atalho_e_palavra_de_chamada(voice: dict[str, Any], expected: str) -> None:
    """interface/dica-segue-a-ativacao: so chamada, so atalho ou os dois; sem atalho gravado, manda gravar."""
    assert _ts(f"v.voiceHint({_js(voice)})") == expected


def test_dica_e_a_legenda_quando_nao_ha_frase_nem_resposta() -> None:
    """interface/dica-segue-a-ativacao: sem nada no radio, a legenda e a dica; em espera e desligado ela nao promete escuta."""
    voice = {"phase": "ptt_ready", "mode": "ptt", "ptt_binding": "joy:0:5", "ptt_formatted": "Botão 6"}
    assert _ts(f"v.voiceCaption({_js(voice)}, [])")["text"] == "Segure Botão 6 e fale"
    assert "iRacing" in _ts(f"v.voiceCaption({_js(dict(voice, phase='standby'))}, [])")["text"]
    off = dict(voice, phase="off")
    assert _ts(f"v.voiceCaption({_js(off)}, [])")["text"] == "Microfone desligado: ligue o MIC ou digite o pedido"
    # sem sessao no simulador ninguem e mandado falar nem digitar, e resposta antiga nao aparece
    old_feed = [{"kind": "radio", "text": "Antigo."}]
    assert _ts(f"[v.voiceCaption({_js(off)}, {_js(old_feed)}, false).text, v.voiceCaption({_js(voice)}, [], false).text]") == [
        "Aguardando sessão do iRacing (chat e voz em espera)"
    ] * 2


def test_dica_nao_manda_falar_com_a_escuta_fora_do_ar() -> None:
    """interface/dica-segue-a-ativacao: desligado, em erro, reconectando, carregando ou indisponivel, a dica nao diz "Diga Apex"."""
    base = {"mode": "wake_word", "wake_words": ["apex"]}
    got = {p: _ts(f"v.voiceHowTo({_js(dict(base, phase=p))})") for p in VOICE_PHASES}
    assert got["off"] == "Microfone desligado: ligue o MIC ou digite o pedido"
    for phase in ("unavailable", "mic_error", "reconnecting", "loading"):
        assert got[phase] == "Voz fora do ar por enquanto: digite o pedido", phase
    for phase in ("listening", "armed", "hearing", "transcribing", "thinking", "speaking", "muted", "ptt_ready", "standby"):
        assert got[phase] == "Diga “Apex” e o comando", phase


def test_palavra_de_chamada_configurada_vai_no_payload(app: RaceEngineerApp) -> None:
    """interface/dica-segue-a-ativacao: `voice.wake_words` leva o que esta configurado, na ordem."""
    voice = _Voice("listening", mode="both")
    voice.wake_words = ["chefe", "apex"]
    _use(app, voice)
    got = WebUIBridge(app, host="127.0.0.1", port=0).build_state_payload()["voice"]
    assert got["wake_words"] == ["chefe", "apex"] and got["mode"] == "both"
    assert got["wake_words"] is not voice.wake_words


def test_nenhuma_tela_guarda_a_dica_fixa() -> None:
    """interface/dica-segue-a-ativacao: a frase fixa "Diga Apex ou segure seu PTT" saiu das telas."""
    for rel in VOICE_SCREENS.values():
        src = _source(rel)
        assert "segure seu PTT" not in src, rel
    assert "voiceHowTo(state?.voice)" in _source("views/PitWallView.tsx")
    assert "voiceHowTo(state?.voice)" in _source("views/FocusModeView.tsx")


# --- interface/dado-antigo-sem-conexao


def test_aviso_de_dado_antigo_so_depois_de_perder_a_conexao() -> None:
    """interface/dado-antigo-sem-conexao: conectado ou antes do primeiro dado nao ha faixa; caiu, ela diz de quando e o dado."""
    t0 = 1_800_000_000_000
    assert _ts(f"[v.staleNotice(true, {t0}, {t0 + 5000}), v.staleNotice(false, null, {t0}), v.staleNotice(true, null, {t0})]") == [None, None, None]

    got = _ts(f"v.staleNotice(false, {t0}, {t0 + 12_400})")
    assert got["title"] == "SEM CONEXÃO COM O APP"
    assert re.fullmatch(r"dados de \d\d:\d\d:\d\d, parados há 12 s · reconectando…", got["detail"]), got

    assert "parados há 0 s" in _ts(f"v.staleNotice(false, {t0}, {t0 - 3000})")["detail"]
    assert "parados há 59 s" in _ts(f"v.staleNotice(false, {t0}, {t0 + 59_999})")["detail"]
    assert "parados há 1 min 00 s" in _ts(f"v.staleNotice(false, {t0}, {t0 + 60_000})")["detail"]
    assert "parados há 1 min 15 s" in _ts(f"v.staleNotice(false, {t0}, {t0 + 75_000})")["detail"]
    assert "parados há 2 h 05 min" in _ts(f"v.staleNotice(false, {t0}, {t0 + 7_500_000})")["detail"]


def test_tela_guarda_a_hora_do_ultimo_dado_ao_cair() -> None:
    """interface/dado-antigo-sem-conexao + interface/reconexao-da-tela: a queda registra o ultimo quadro e a tela segue tentando a cada 1 s."""
    hook = _source("hooks/useApexBridge.ts")
    assert "lastDataAtRef.current = Date.now();" in hook
    close = hook[hook.index("ws.onclose = () => {"): hook.index("ws.onerror")]
    assert "setWsConnected(false);" in close and "setLastDataAt(lastDataAtRef.current);" in close
    assert "window.setTimeout(connect, 1000)" in close
    assert re.search(r"return \{\n    state,\n    wsConnected,\n    lastDataAt,", hook)


def test_faixa_legivel_e_veu_em_todas_as_telas() -> None:
    """interface/dado-antigo-sem-conexao: faixa em 12 px ou mais, veu acinzentado, e a faixa montada em toda rota da tela."""
    banner = _source("components/StaleDataBanner.tsx")
    assert "staleNotice(wsConnected, lastDataAt, now)" in banner and "if (!notice) return null;" in banner
    # interface/texto-segue-escala-de-fonte: a medida e em rem, e os 12 px valem ate na menor escala (85%)
    sizes = [float(n) * 16 for n in re.findall(r"text-\[(\d*\.?\d+)rem\]", banner)]
    assert len(sizes) == 2 and min(sizes) * 0.85 >= 12 and "px]" not in banner
    assert "backdropFilter: 'grayscale(1)'" in banner and 'role="alert"' in banner
    # nem o veu nem a faixa seguram o clique: os botoes do cabecalho continuam alcancaveis durante a queda
    assert banner.count("pointer-events-none") == 2

    app_src = _source("App.tsx")
    assert "const staleBanner = <StaleDataBanner wsConnected={wsConnected} lastDataAt={lastDataAt} />;" in app_src
    # painel do celular, Foco avulso, All-in-One (janela e dentro do painel), Foco do painel e painel principal
    assert app_src.count("{staleBanner}") == 6

    top = _source("components/TopBar.tsx")
    assert "RECONECTANDO" not in top
    chip = top[top.index("{!wsConnected && (") :][:400]
    assert "text-[0.75rem]" in chip and "SEM CONEXÃO" in chip
