from __future__ import annotations

import json
import time
from types import SimpleNamespace

import numpy as np

from src.actions.command_router import CommandRouter
from src.ai.strategist import RaceStrategist, _extract_first_reply_sentence
from src.audio.local_stt import LocalWhisperSTT, SileroVADDetector
from src.audio.tts_client import PiperTTSClient, create_tts_client, split_sentences
from src.main import migrate_settings_for_offline_voice
from src.telemetry.mock_client import MockTelemetryClient


def _resample_int16(pcm_bytes: bytes, src_rate: int, dst_rate: int) -> bytes:
    arr = np.frombuffer(pcm_bytes, dtype=np.int16)
    if src_rate == dst_rate or arr.size == 0:
        return pcm_bytes
    n_out = max(1, int(round(arr.size * dst_rate / src_rate)))
    x_old = np.linspace(0.0, 1.0, arr.size, endpoint=False)
    x_new = np.linspace(0.0, 1.0, n_out, endpoint=False)
    return np.interp(x_new, x_old, arr.astype(np.float32)).astype(np.int16).tobytes()


def test_split_sentences_preserves_decimals_and_lap_times() -> None:
    text = "Você tem 22.5 litros no tanque. Sua melhor volta é 1:33.412! Atenção ao tráfego."
    parts = split_sentences(text)
    assert parts == [
        "Você tem 22.5 litros no tanque.",
        "Sua melhor volta é 1:33.412!",
        "Atenção ao tráfego.",
    ]


def test_piper_tts_real_offline_synthesis_stream_and_lru() -> None:
    tts = PiperTTSClient(voice_name="pt_BR-faber-medium", speed=1.18, cache_max_entries=8)
    assert tts.is_configured is True

    tts.warmup()
    phrase = "Você tem 22.5 litros no tanque. Autonomia para 7 voltas."

    t0 = time.monotonic()
    chunks = list(tts.stream_pcm(phrase))
    first_pass_ms = int(round((time.monotonic() - t0) * 1000))
    assert len(chunks) == 2
    assert all(len(c) > 2000 for c in chunks)
    assert tts.sample_rate in (16000, 22050, 24000)

    t1 = time.monotonic()
    cached_pcm = tts.synthesize_pcm(phrase)
    cache_ms = int(round((time.monotonic() - t1) * 1000))
    assert cached_pcm == b"".join(chunks)
    assert cache_ms < 50
    print(f"\n[BENCH] Piper TTS pt_BR-faber-medium: 2 frases = {first_pass_ms} ms | cache = {cache_ms} ms | sr={tts.sample_rate} Hz")


def test_local_whisper_stt_and_silero_vad_end_to_end_offline() -> None:
    tts = PiperTTSClient(voice_name="pt_BR-faber-medium", speed=1.05)
    assert tts.is_configured is True
    tts.warmup()

    vad = SileroVADDetector()
    assert vad.is_available is True

    stt = LocalWhisperSTT(model_name="base")
    assert stt.is_configured is True
    stt.warmup()

    cases = [
        ("Apex, quanto combustível eu tenho?", ("combust", "tenho")),
        ("Coloca 40 litros e troca os quatro pneus.", ("40", "pneu")),
        ("Você tem 22.5 litros no tanque.", ("22", "litro")),
    ]
    for spoken_text, expected_tokens in cases:
        pcm_src = tts.synthesize_pcm(spoken_text)
        pcm_16k = _resample_int16(pcm_src, tts.sample_rate, 16000)

        vad.reset()
        speech_prob = vad.speech_probability(np.frombuffer(pcm_16k, dtype=np.int16), sample_rate=16000)
        assert speech_prob >= 0.5, f"Silero VAD nao detectou fala real ({speech_prob:.3f})"

        t0 = time.monotonic()
        transcript = stt.transcribe_pcm16(pcm_16k, sample_rate=16000, language="pt")
        stt_ms = int(round((time.monotonic() - t0) * 1000))
        low = transcript.lower()
        print(f"[BENCH] Whisper base INT8: '{spoken_text}' -> '{transcript}' ({stt_ms} ms | VAD={speech_prob:.2f})")
        for tok in expected_tokens:
            assert tok in low, f"Esperava '{tok}' em '{transcript}'"
        if "22.5" in spoken_text:
            assert "225" not in low, f"Piper leu 22.5 como 225 em vez de 22,5: '{transcript}'"

    vad.reset()
    silence = np.zeros(16000, dtype=np.int16)
    silence_prob = vad.speech_probability(silence, sample_rate=16000)
    assert silence_prob < 0.25, f"Silero VAD deu falso positivo em silencio ({silence_prob:.3f})"


def test_factual_router_handles_direct_queries_and_blocks_strategy() -> None:
    client = MockTelemetryClient()
    client.connect()
    state = client.read_state()
    router = CommandRouter()

    factual_queries = [
        "quanto combustível eu tenho?",
        "o que está programado no box?",
        "qual minha posição?",
        "qual o gap pro carro da frente?",
        "como tá o clima?",
        "quantos incidentes eu tenho?",
        "qual o SOF da sala?",
        "pressão dos pneus",
        "qual meu balanço de freio?",
        "qual minha melhor volta?",
    ]
    for q in factual_queries:
        res = router.try_handle_factual_query(q, state)
        assert res.handled is True, f"Deveria responder localmente: {q}"
        assert res.reply

    open_queries = [
        "vale a pena parar agora ou estender o stint?",
        "devo fazer undercut no P3?",
        "qual a melhor estratégia para a chuva?",
        "como estou na curva 3?",
        "como está a corrida?",
        "quais overlays eu tenho?",
        "estou mais rápido que o carro da frente?",
        "analisa meu histórico nessa pista",
        "por que meu ritmo caiu?",
        "o que você acha de economizar combustível?",
    ]
    for q in open_queries:
        res = router.try_handle_factual_query(q, state)
        assert res.handled is False, f"NAO deveria interceptar pergunta aberta: {q}"


def test_strategist_local_factual_context_trimming_and_stream_prewarm(monkeypatch) -> None:
    client = MockTelemetryClient()
    client.connect()
    state = client.read_state()

    fake_lap = SimpleNamespace(session_file=None, to_ai_summary=lambda: {"zones": [{"corner_id": 1, "loss_s": 0.42}]})
    fake_store = SimpleNamespace(get_lap_comparison=lambda *_: None, get_ai_career_context=lambda *_: {"races": 12, "pb": "1:32.100"})
    fake_ov = lambda: {"locked": True, "standings": {"enabled": True}}

    strat = RaceStrategist(
        api_key="AIzaFakeKeyForUnitTest1234567890",
        lap_analyzer=fake_lap,  # type: ignore[arg-type]
        session_store=fake_store,  # type: ignore[arg-type]
        overlay_state_getter=fake_ov,
    )

    # 1) Consulta factual nao chama Gemini e retorna local_factual em < 10 ms
    def _fail_if_called(*_args, **_kwargs):
        raise AssertionError("Gemini nao deveria ser chamado para pergunta factual direta!")

    monkeypatch.setattr(strat, "_call_gemini_structured", _fail_if_called)
    resp = strat.ask("quanto combustivel eu tenho?", state, speak=False)
    assert resp.source == "local_factual"
    assert resp.context_bytes == 0
    assert resp.latency_ms < 50

    # 2) Contexto enxuto omite blocos irrelevantes e inclui quando pertinente
    ctx_full = strat.build_context(state)
    ctx_fuel = strat.build_context(state, question="vale a pena parar agora ou estender o stint?")
    ctx_corner = strat.build_context(state, question="onde estou perdendo tempo na curva 3?")
    ctx_career = strat.build_context(state, question="como estou no historico comparado a outras corridas?")
    ctx_ov = strat.build_context(state, question="quais overlays estao ativos?")

    assert "corner_analysis" in ctx_full and "career_history" in ctx_full and "overlays_status" in ctx_full
    assert "corner_analysis" not in ctx_fuel and "career_history" not in ctx_fuel and "overlays_status" not in ctx_fuel
    assert "corner_analysis" in ctx_corner
    assert "career_history" in ctx_career
    assert "overlays_status" in ctx_ov

    bytes_full = len(json.dumps(ctx_full, ensure_ascii=False))
    bytes_fuel = len(json.dumps(ctx_fuel, ensure_ascii=False))
    assert bytes_fuel < bytes_full

    # 3) Extracao segura da 1a frase durante streaming JSON
    partial = '{"reply": "Fique na pista por mais 2.5 voltas. Depois entre no box'
    assert _extract_first_reply_sentence(partial) == "Fique na pista por mais 2.5 voltas."
    assert _extract_first_reply_sentence('{"reply": "Fique na pista por mais 2.5') is None
    assert _extract_first_reply_sentence('{"reply": "Entendido, piloto."}') == "Entendido, piloto."


def test_settings_migration_and_create_tts_defaults_to_piper() -> None:
    legacy_cfg = {
        "audio": {"tts_provider": "edge", "edge_voice": "pt-BR-AntonioNeural", "edge_rate": "+40%"},
        "voice": {"enabled": True, "mode": "ptt"},
    }
    changed = migrate_settings_for_offline_voice(legacy_cfg)
    assert changed is True
    assert legacy_cfg["settings_schema_version"] == 2
    assert legacy_cfg["audio"]["tts_provider"] == "edge"
    assert legacy_cfg["audio"]["piper_voice"] == "pt_BR-faber-medium"
    assert legacy_cfg["voice"]["stt_provider"] == "whisper"
    assert legacy_cfg["voice"]["whisper_model"] == "base"

    # Se o usuario trocar manualmente para Edge depois da migracao, respeita a escolha
    legacy_cfg["audio"]["tts_provider"] = "edge"
    assert migrate_settings_for_offline_voice(legacy_cfg) is False
    assert legacy_cfg["audio"]["tts_provider"] == "edge"

    tts = create_tts_client({"audio": {"tts_provider": "piper", "piper_voice": "pt_BR-faber-medium"}})
    assert isinstance(tts, PiperTTSClient)
