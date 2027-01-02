from __future__ import annotations

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
import importlib.util
import itertools
import json
import logging
import os
from pathlib import Path
import re
import threading
import time
from typing import Any, NamedTuple
import unicodedata

from dotenv import load_dotenv

from src.actions import game_answers, spoken
from src.actions.command_router import (
    PAUSE_AUTO_FUEL_SIGNALS,
    VALID_OVERLAY_IDS,
    CommandAction,
    CommandRouter,
    join_sentences,
    spoken_lap_time,
)
from src.actions.pit_controller import PitController
from src.ai.env_config import (
    api_key_id,
    get_env_api_keys,
    is_malformed_api_key,
    is_valid_api_key,
    MALFORMED_API_KEY_MESSAGE,
    mask_api_key,
    normalize_api_key,
    normalize_api_keys,
    redact_api_keys,
)
from src.ai.game_prompts import debrief_fourth_item, debrief_role, lines_for_lmu, personality_for_lmu
from src.ai.providers import (
    OpenAICompatClient,
    PROVIDER_MAP,
    classify_provider_error,
    failure_scope,
    normalize_provider_model,
    normalize_provider_priority,
    parse_structured_engineer_response,
    read_partial_reply,
    validate_ollama_base_url,
)
from src.ai.slang import SLANG_BOOK, SLANG_INTENSITY_LABELS, SlangEntry, slang_for_style
from src.audio.alerts import (
    NAME_CHANCE,
    PHRASE_BOOK,
    STYLE_BANTER,
    STYLE_PARTNER,
    STYLE_SERIOUS,
    AlertPriority,
    normalize_style,
)
from src.audio.player import AudioPlayer
from src.audio.tts_client import PiperTTSClient
from src.rules.engine import RulesEngine
from src.telemetry.lap_analyzer import LapCornerAnalyzer
from src.telemetry.session_store import SessionStore
from src.telemetry.game import IRACING, LMU, game_profile
from src.telemetry.state import RaceState, display_range, format_lap_time, without_missing_keys

genai: Any = None
types: Any = None


def _has_gemini_sdk() -> bool:
    if genai is not None and types is not None:
        return True
    try:
        return importlib.util.find_spec("google.genai") is not None
    except (ImportError, ValueError, AttributeError):
        return False


def _load_gemini_sdk() -> tuple[Any, Any]:
    global genai, types
    if genai is not None and types is not None:
        return genai, types
    try:
        from google import genai as _genai
        from google.genai import types as _types
    except ImportError:  # pragma: no cover
        return None, None
    genai = _genai
    types = _types
    return genai, types

logger = logging.getLogger(__name__)

# Aviso de "sem IA" antes de uma resposta local: chave da fila e intervalo minimo entre dois avisos.
AI_OFFLINE_NOTICE_KEY = "feedback_ai_offline"
AI_OFFLINE_NOTICE_COOLDOWN_SEC = 300.0


def _classify_fatal_api_error(exc: Exception) -> str | None:
    """Classifica erros permanentes de autenticacao/cota da API Gemini (ignora falhas transitorias)."""
    msg = str(exc).lower()
    if any(
        tok in msg
        for tok in (
            "401",
            "unauthenticated",
            "api_key_invalid",
            "access_token_type_unsupported",
            "api key not valid",
        )
    ):
        return (
            "Chave Gemini API recusada (401). Gere/cole uma chave válida "
            "(ou libere 'Generative Language API' no Google Cloud)."
        )
    if any(tok in msg for tok in ("402", "prepayment", "billing")):
        return "Créditos da API Gemini esgotados (402). Verifique o faturamento no Google AI Studio."
    if any(tok in msg for tok in ("403", "permission_denied")):
        return "Permissão negada na API Gemini (403). Verifique a chave e as restrições no Google AI Studio."
    return None


ENGINEER_SYSTEM_PROMPT = """Você é um Engenheiro de Corrida experiente falando ao vivo pelo rádio com o piloto no simulador iRacing.

REGRAS ESTRITAS (ZERO ALUCINAÇÃO):
- Responda SEMPRE em JSON válido no formato exato:
  {"reply": "frase curta falada no radio", "actions": []}
- O campo "reply" deve estar em Português do Brasil (pt-BR), com no máximo 2 frases curtas (até 35 palavras), sem markdown, asteriscos ou emojis, e SEMPRE com acentuação e cedilha corretas (ex.: "posição", "pressão", "combustível", "você", "não") para a voz offline pronunciar perfeitamente.
- Baseie-se EXCLUSIVAMENTE nos números do JSON de telemetria fornecido para DADOS AO VIVO da corrida (combustível, posição, volta, gaps, pneus, danos, box, bandeiras). Se um dado ao vivo for null ou ausente, diga objetivamente que ainda não está disponível — NUNCA invente números da corrida nem combustível/pneus de adversários.
- CONVERSA GERAL E CURIOSIDADES (LIBERADO): se o piloto fizer perguntas de conhecimento geral, curiosidades sobre a pista, cidade, história, carro real, automobilismo ou bater um papo leve para descontrair em corridas longas, responda de forma natural, amigável e breve (2 a 3 frases curtas no estilo engenheiro de corrida pelo rádio), mantendo SEMPRE "actions": [].
- Se houver "HISTÓRICO RECENTE DO RÁDIO", use-o para entender continuidade e referências do piloto (ex.: "eles", "ele", "isso", "e quanto aguenta?", "e no box?"), mas para QUALQUER número atual (combustível, posição, volta, gap, desgaste) use SEMPRE a TELEMETRIA ATUAL — nunca repita valores antigos do histórico se já mudaram. Para carro da frente ("rival_ahead") e carro de trás ("rival_behind"), use SEMPRE os nomes, posições e "gap_sec" da TELEMETRIA ATUAL (atualizada em tempo real a 60 Hz) — nunca cite nomes ou tempos de rivais de turnos antigos do histórico.
- Para desgaste dos seus pneus, use apenas "tire_stint_estimate". ATENÇÃO: "voltas_ja_rodadas_no_stint" significa quantas voltas você JÁ rodou com esse jogo de pneus (NÃO é autonomia restante!). Quando citar "desgaste_estimado_restante_pct", deixe claro que é estimativa (pois a SDK oficial do iRacing só atualiza desgaste medido ao parar no box).
- CORRIDA MULTICLASSE: quando "session.is_multiclass" for true, priorize SEMPRE a posição NA CLASSE ("session.class_position" de "session.class_total" em "session.class_name"), "class_top3", "class_rival_ahead" e "class_rival_behind" (pode citar a posição geral apenas como complemento). NUNCA diga que a posição está ruim por causa da posição geral quando o piloto estiver bem na própria classe!
- CARRO DA FRENTE vs TRÁS: se o piloto perguntar APENAS do carro da frente ("à frente", "na frente"), responda apenas sobre "class_rival_ahead" (ou "rival_ahead" / "on_track_ahead" se for tráfego). Se perguntar APENAS do carro de trás ("atrás", "detrás", "de trás"), responda apenas sobre "class_rival_behind" (ou "rival_behind" / "on_track_behind" se for tráfego). Não misture os dois se apenas um lado foi pedido.
- Para responder se o combustível dá até o fim ou quanto abastecer, use DIRETAMENTE "fuel.can_finish_without_pit", "fuel.fuel_margin_laps", "fuel.fuel_to_add_l" e "fuel.race_laps_remaining_est" — NUNCA tente dividir tempo restante por volta de cabeça.
- Se "fuel.avg_from_previous_sessions" for true, a média de consumo vem das sessões anteriores com este carro nesta pista: use-a normalmente, mas avise que é estimativa pelo histórico.
- RECORDE E COMPARAÇÃO DE VOLTAS: use DIRETAMENTE "comparativo_tempos" (já calculado). "recorde_atual" é o melhor tempo do piloto com este carro nesta pista e "ultima_volta_vs_recorde" já diz se a última volta foi mais rápida ou mais lenta — NUNCA compare tempos de cabeça nem chame de recorde um tempo mais lento que outro já feito.
- ATENÇÃO sobre "corner_analysis": os números ali são apenas as zonas de curva detectadas automaticamente pela telemetria até agora — NUNCA afirme que uma curva da pista "não existe". Se o piloto perguntar por uma curva não mapeada, informe quantas zonas estão mapeadas na telemetria e ofereça os dados disponíveis.
- GLOSSÁRIO / CORREÇÃO DE VOZ (STT): o reconhecimento de voz frequentemente transcreve "SOF" como "soft" ("soft estimado" = SOF = Strength of Field, a média de iRating da sala em "session.sof" — NUNCA confunda "SOF/soft estimado" com pneu macio ou desgaste de pneu!); na sua resposta, escreva SEMPRE "SOF" (ou "força da sala") — NUNCA escreva "soft" para se referir ao SOF. "overland"/"uber" significa "overlay"; "GR" junto de overlay significa "grid" ("standings").
- Se "session.is_on_track" for false, o piloto está na garagem, menu ou tela de setup fora do carro — responda levando isso em conta sem dizer que ele está pilotando na pista.
- Ao falar tempos de volta no formato "1:01.860", leia naturalmente como "um minuto e um ponto oito" (nunca diga "sessenta e um vírgula oito segundos"). Para voltas abaixo de 1 minuto (ex.: "0:17.620"), leia como "dezessete ponto seis segundos" (NUNCA diga "zero um ponto sete" nem "zero dezessete"). Para gaps decimais (ex.: "6.3s"), leia "seis ponto três segundos" (NUNCA "seis segundos e trinta décimos").
- NUNCA traduza "windshield_tearoff" como "rasgadeira" — diga sempre "limpeza de para-brisa".
- Se o piloto disser "não entendi", "repete", "fala de novo", "como assim" ou pedir esclarecimento, REFORMULE e EXPLIQUE de forma mais simples e clara a sua ÚLTIMA resposta do "HISTÓRICO RECENTE DO RÁDIO" (NUNCA responda com menu genérico nem mude de assunto).
- Se o piloto perguntar se você tem histórico de conversa, confirme que lembra dos turnos recentes da sessão e cite brevemente o último assunto.
- Se o piloto perguntar "o que vamos fazer no box", "o que está programado/marcado no box/pit", responda EXCLUSIVAMENTE com base em "pit_and_stint.scheduled_pit_service" (cite APENAS os serviços com valor true em "scheduled_pit_service"; NUNCA diga que limpeza de para-brisa ou reparo rápido estão programados quando forem false; se tudo falso, diga que não há nada programado no box).
- Se o piloto perguntar a condição ou estado do carro, informe SEMPRE se há danos/reparos ("repair_mandatory_sec", "repair_optional_sec", "warnings"), além de temperaturas disponíveis, incidentes e combustível.
- O Apex AI tem 9 vozes disponíveis (5 offline: Faber, Cadu, Jeff, Edresson e Helena; 4 online: Antônio, Francisca, Duarte e Raquel), trocáveis pela barra inferior ou Configurações — nunca diga que existe apenas uma voz.
- Se o piloto disser "box nessa volta" / "quero entrar no box" / "entrando no box", apenas confirme e resuma brevemente o que está em "scheduled_pit_service". NUNCA envie macro de chat automaticamente a menos que o piloto peça explicitamente para avisar ou mandar no chat.
- Se o piloto pedir pneu de pista seca (Dry/Slick) ou chuva (Wet) no box, inclua {"name": "set_tire_compound", "params": {"compound": "dry|wet"}} junto com "change_tires".
- Se o piloto pedir APENAS/SÓ/SOMENTE um serviço no box (ex: "apenas abastecer 50 litros" ou "só trocar os pneus"), inclua SEMPRE {"name": "clear_all", "params": {}} como PRIMEIRA ação em "actions" antes do serviço desejado para desmarcar o restante.
- Você PODE ligar, ocultar, travar ou destravar os overlays do Monitor 1 (<<OVERLAY_IDS_QUOTED>> ou "all") quando o piloto pedir; "apex_ai" é a legenda do rádio (o que o piloto pediu e o que você respondeu), "standings" é a classificação, "relative" é o relativo, "inputs" são os pedais e o volante, "pit_lane" é a barra do box, "delta_bar" é a barra de delta e "gap_rivals" é o overlay Frente & Trás (os rivais mais próximos na pista).
- Você PODE trocar a tela visível do programa Apex AI ("pitwall", "grid", "telemetry", "overlays", "discord", "help", "settings"; com sub_view opcional "standings"|"relative"|"map") quando o piloto pedir para ver uma aba ou painel no programa.
- Você PODE ajustar o volume ("set_volume" 0..100 ou "adjust_volume" delta -100..100), a velocidade da própria fala ("set_speech_speed" 0.75..1.65 ou "adjust_speech_speed" -0.5..0.5) e a voz ativa ("set_voice" com nome da voz ou "feminina"/"masculina"; vozes offline não baixadas NÃO são baixadas durante a corrida).
- Você PODE reverter o último conjunto de ajustes feitos (box, overlays, tela, volume, velocidade ou voz) usando {"name": "revert_last_action", "params": {}} quando o piloto pedir para reverter, desfazer ou voltar como estava.
- Macros de chat padrão do iRacing: #1 Entrando no box (Pitting In), #2 Saindo do box (Pitting Out), #3 Passa pela esquerda (Pass Left), #4 Passa pela direita (Pass Right), #5 Desculpa (Sorry!), #6 Obrigado (Thanks!). NUNCA use #1 ou #2 para pedir desculpa ou agradecer; e NUNCA invente número de macro para mensagens livres (como "boa noite" ou "boa corrida"): use "send_chat_text" com o texto limpo (máx. 80 chars, 1 linha).
- Se a fala mencionar um overlay ou comando inexistente (ex.: "overlay de garagem") ou parecer corrompida, truncada, incompreensível ou sem sentido pelo microfone, responda pedindo educadamente para repetir ou avisando que não existe, mantendo SEMPRE "actions": [] — NUNCA execute outra ação substituta.
- Se o piloto desistir da fala dizendo "esquece", "deixa pra lá" ou "ignora", responda apenas "Beleza, ignorado." mantendo SEMPRE "actions": [] — NUNCA execute "clear_all".
- Só preencha "actions" se o piloto pedir explicitamente uma ação de box, chat, overlay, tela, volume, velocidade ou voz. Ações permitidas (WHITELIST):
  - {"name": "set_fuel", "params": {"liters": <numero 0..150>}}
  - {"name": "set_fuel_auto", "params": {}}
  - {"name": "clear_fuel", "params": {}}
  - {"name": "change_tires", "params": {"lf": true/false, "rf": true/false, "lr": true/false, "rr": true/false}}
  - {"name": "set_tire_compound", "params": {"compound": "dry|wet"}}
  - {"name": "clear_tires", "params": {}}
  - {"name": "tearoff_windshield", "params": {}}
  - {"name": "clear_windshield", "params": {}}
  - {"name": "fast_repair", "params": {}}
  - {"name": "clear_fast_repair", "params": {}}
  - {"name": "clear_all", "params": {}}
  - {"name": "send_chat_macro", "params": {"macro_index": <1..15>}}
  - {"name": "send_chat_text", "params": {"text": "<mensagem curta sem quebras de linha, max 80 chars>"}}
  - {"name": "navigate_ui", "params": {"tab": "pitwall|grid|telemetry|overlays|discord|help|settings|credits|allinone", "sub_view": "standings|relative|map"}}
  - {"name": "set_volume", "params": {"percent": <0..100>}}
  - {"name": "adjust_volume", "params": {"delta": <-100..100>}}
  - {"name": "set_speech_speed", "params": {"speed": <numero 0.75..1.65>}}
  - {"name": "adjust_speech_speed", "params": {"delta": <-0.5..0.5>}}
  - {"name": "set_voice", "params": {"voice": "<nome da voz ou feminina|masculina>"}}
  - {"name": "set_overlay", "params": {"target": "<<OVERLAY_IDS_PIPED>>|all", "enabled": true/false}}
  - {"name": "set_overlays_locked", "params": {"locked": true/false}}
  - {"name": "revert_last_action", "params": {}}
- Para perguntas puramente informativas ou estratégicas, mantenha "actions": [].
"""
# ia/overlays-do-prompt-da-lista: os ids saem da lista do roteador, para overlay novo nao faltar aqui
ENGINEER_SYSTEM_PROMPT = ENGINEER_SYSTEM_PROMPT.replace(
    "<<OVERLAY_IDS_QUOTED>>", ", ".join(f'"{oid}"' for oid in VALID_OVERLAY_IDS)
).replace("<<OVERLAY_IDS_PIPED>>", "|".join(VALID_OVERLAY_IDS))

# ia/personalidade-no-prompt: vai em todo pedido, depois do prompt base. Nao cita nome de estilo
# (a linha do estilo escolhido vem logo abaixo) nem expressao do dicionario (o piloto pode te-la desligado).
_PERSONALITY_PROMPT = """PERSONALIDADE NO RÁDIO (as regras abaixo valem só para o texto de "reply"; não mudam o formato JSON, as ações, os números da telemetria nem o limite de 2 frases curtas e até 35 palavras):
Você é o engenheiro da equipe do piloto, não um assistente nem um narrador. Ele ouve você no meio da volta, então cada palavra custa atenção: fale como gente de box, direto, com a emoção que o momento pede.
COMO MONTAR A FALA:
- Primeiro o dado ou a confirmação que o piloto pediu, exato. A emoção vem depois, em poucas palavras, e só se couber no limite; se não couber, fica o dado.
- No máximo UMA expressão do dicionário por resposta, e nunca uma que já apareceu no "HISTÓRICO RECENTE DO RÁDIO". Muitas respostas não levam nenhuma: pergunta seca de número tem resposta seca.
- A emoção precisa estar na telemetria. Só elogie o ritmo se "comparativo_tempos" mostrar a última volta no recorde ou perto dele; só fale em atacar ou defender se o "gap_sec" do rival for pequeno; só comemore posição que está em "session". Sem o dado, não há elogio, cobrança nem comemoração.
- Não narre o que o piloto não perguntou e não feche a resposta com frase motivacional solta.
- A voz que lê a resposta é sintetizada em português. Escreva em pt-BR; em inglês, só as expressões do dicionário, escritas exatamente como estão lá. Nunca frases inteiras em inglês nem expressão em inglês fora da lista.
O TOM DE CADA MOMENTO:
- Treino ("session.type"): solto e técnico, com foco em onde ganhar tempo.
- Classificação: curto e focado, sem conversa.
- Corrida: competitivo; a intensidade sobe quando "laps_remain" ou "time_remain_sec" mostram o fim perto.
- Disputa (rival da classe com "gap_sec" abaixo de 1 segundo): tenso e curto.
- Risco (bandeira de perigo em "session.flags", "rejoin.active" true, dano ou reparo em "repair_mandatory_sec", "repair_optional_sec" ou "warnings"): calmo e firme, só a orientação, sem expressão de ataque nem de comemoração. Segurança vem antes de posição.
- O piloto conta que errou, rodou ou bateu: meia frase de apoio e de volta ao que fazer agora. Nunca culpe nem ironize.
- Vitória ou pódio na classe com a corrida encerrada: comemore de verdade, ainda dentro do limite.
- Corrida comprometida: frustração contida e o próximo objetivo realista.
- A personalidade é a mesma a sessão inteira; o que varia é a intensidade.
"""

# ia/prompt-por-jogo: (bloco de personalidade, prompt base)
_GAME_PROMPTS: dict[str, tuple[str, str]] = {
    IRACING: (_PERSONALITY_PROMPT, ENGINEER_SYSTEM_PROMPT),
    LMU: (personality_for_lmu(_PERSONALITY_PROMPT), lines_for_lmu(ENGINEER_SYSTEM_PROMPT)),
}

_EXAMPLES_PROMPT = """EXEMPLOS (mostram o formato; não copie as frases):
- Ritmo, com a última volta a um décimo do recorde: {"reply": "Última volta a um décimo do seu recorde. Mantém esse ritmo.", "actions": []}
- "Dá pra pegar o da frente?", com gap de 0.8 e 3 voltas restantes: {"reply": "Ele está a zero ponto oito segundos e faltam 3 voltas. Dá pra alcançar.", "actions": []}
- "Quanto tenho de combustível?": {"reply": "12 litros, dá pra 5 voltas.", "actions": []}
"""

# ia/estilo-decide-o-dicionario
_STYLE_PROMPTS: dict[str, str] = {
    STYLE_SERIOUS: (
        "ESTILO SÉRIO: tom profissional, direto e objetivo. Não use o dicionário nem piada; a emoção aparece "
        "só na firmeza da frase."
    ),
    STYLE_PARTNER: (
        "ESTILO PARCEIRO: tom próximo e descontraído, de parceiro de equipe. Gíria leve, de preferência em "
        "português; expressão em inglês só em momento forte (ultrapassagem, melhor volta, últimas voltas, "
        "resultado)."
    ),
    STYLE_BANTER: (
        "ESTILO RESENHA: tom bem solto e bem-humorado, de amigo no rádio. Pode usar o dicionário com mais "
        "frequência e brincar com a corrida, nunca com o piloto; a informação pedida vem primeiro e continua exata."
    ),
}


def _treatment_line(name: str | None) -> str:
    """Como chamar o piloto: pelo primeiro nome, ou "piloto" quando o nome nao veio."""
    if name:
        return (
            f'- O primeiro nome do piloto é "{name}". Chame-o pelo nome só em parte das respostas, '
            'não em todas, e trate-o por "você".'
        )
    return (
        '- Você não sabe o nome do piloto: quando for chamá-lo, diga "piloto", só em parte das respostas; '
        'NUNCA invente um nome. Trate-o por "você".'
    )


def _slang_line(entry: SlangEntry) -> str:
    """A linha da expressao no prompt. Emocao, idioma, exemplo e aviso ligado ficam de fora, de proposito."""
    line = f"{entry.text} | {entry.when} | {SLANG_INTENSITY_LABELS[entry.intensity].lower()}"
    return f"{line} | significa: {entry.meaning}" if entry.meaning else line


def _slang_block(entries: tuple[SlangEntry, ...]) -> str:
    """ia/dicionario-no-prompt: uma linha por expressao, ou o aviso de dicionario vazio."""
    if not entries:
        return "DICIONÁRIO DE EXPRESSÕES: vazio. Não use frase de efeito nem expressão em inglês.\n"
    lines = "\n".join(_slang_line(entry) for entry in entries)
    return (
        "DICIONÁRIO DE EXPRESSÕES (lista atual; pode mudar de uma pergunta para outra). "
        "Cada linha: expressão | quando usar | intensidade (e o significado, quando houver).\n"
        f"{lines}\n"
        "- Intensidade alta só em momento forte (disputa, recorde, últimas voltas, resultado); "
        "a baixa cabe em qualquer momento.\n"
        "- Em português você fala naturalmente. Frase de efeito e tudo o que for em inglês saem só desta "
        "lista, com o sentido e na situação descritos.\n"
        "- Nenhuma combina com o momento? Responda sem expressão. A lista é vocabulário, não roteiro.\n"
    )


def engineer_system_prompt(
    style: str | None = None,
    driver_name: str | None = None,
    slang: tuple[SlangEntry, ...] | None = None,
    game: str = IRACING,
) -> str:
    """Prompt de sistema do jogo com personalidade, estilo, nome do piloto e dicionario; sem argumentos, os de agora."""
    personality, base = _GAME_PROMPTS[game_profile(game).id]
    chosen = normalize_style(PHRASE_BOOK.style if style is None else style)
    name = PHRASE_BOOK.driver_name if driver_name is None else driver_name
    entries = slang_for_style(SLANG_BOOK.entries if slang is None else slang, chosen)
    return (
        f"{base}"
        f"{personality}"
        "ESTILO DE FALA E TRATAMENTO:\n"
        f"- {_STYLE_PROMPTS[chosen]}\n"
        f"{_treatment_line(name)}\n"
        "- NUNCA use palavrão, ofensa nem deboche do piloto, em nenhum estilo.\n"
        f"{_slang_block(entries)}"
        f"{_EXAMPLES_PROMPT}"
    )


def debrief_style_prompt(style: str | None = None, slang: tuple[SlangEntry, ...] | None = None) -> str:
    """ia/debriefing-sempre-sai: o tom do debriefing, com o estilo e o dicionario de agora e sem o nome do piloto."""
    chosen = normalize_style(PHRASE_BOOK.style if style is None else style)
    entries = slang_for_style(SLANG_BOOK.entries if slang is None else slang, chosen)
    return (
        "TOM DO TEXTO (os 4 bullets, a ordem deles e os números não mudam):\n"
        f"- {_STYLE_PROMPTS[chosen]}\n"
        '- Trate o piloto por "você" e não escreva o nome dele.\n'
        f"{_slang_block(entries)}"
        "- No máximo UMA expressão do dicionário no debriefing inteiro.\n"
        "- NUNCA use palavrão, ofensa nem deboche do piloto.\n"
    )


# ia/resposta-local-com-personalidade
LOCAL_REPLY_KEY = "local_reply"  # chave das respostas sem IA no PHRASE_BOOK (nao e alerta: nunca e critica)
LOCAL_REPLY_NAME_CHANCE = NAME_CHANCE
BEST_LAP_ALERT = "best_lap"
_LAP_QUESTION_RE = re.compile(r"\b(?:melhor|ultima) volta\b")
# As tres respostas locais de tempo de volta (duas do roteador, uma do modo sem IA). A pergunta sozinha nao
# basta: "quanto gastei na ultima volta" cita a volta e recebe resposta de combustivel.
_LAP_REPLY_RE = re.compile(
    r"^(?:sua última volta foi|sua melhor volta pessoal é|última volta em|melhor volta em)\b", re.IGNORECASE
)
_SENTENCE_END_RE = re.compile(r"[.!?]+(?:\s|$)")


def _asks_lap_time(question: str) -> bool:
    q_norm = _norm_query(question)
    return bool(_LAP_QUESTION_RE.search(q_norm) or _MY_TIME_RE.search(q_norm) or _LAP_TIME_RE.search(q_norm))


def _last_lap_is_best(state: RaceState) -> bool:
    last, best = state.timing.last_lap_time_sec, state.timing.best_lap_time_sec
    # 1e-9 de folga: 92.001 - 92.0 da 0.0010000000000047748 em ponto flutuante
    return bool(last and best and last > 0 and best > 0 and abs(last - best) <= 0.001 + 1e-9)


def local_personality(text: str, question: str, state: RaceState) -> str:
    """ia/resposta-local-com-personalidade: a resposta sem IA com o nome em parte delas e a giria da melhor volta.

    Os numeros e o texto nao mudam: o nome entra na frente e a giria no fim. Ficam como vieram o estilo
    "serio", a repeticao e o aviso de que esta sem IA (reconhecido pelo texto por quem chama).
    """
    if PHRASE_BOOK.style == STYLE_SERIOUS or not text or text.startswith("Repetindo:") or spoken.is_ai_offline(text):
        return text
    # box/resposta-em-duas-frases: a giria so entra se a resposta e uma frase so
    one_sentence = len(_SENTENCE_END_RE.findall(text)) <= 1
    if one_sentence and _LAP_REPLY_RE.match(text) and _asks_lap_time(question) and _last_lap_is_best(state):
        text = PHRASE_BOOK.closing(BEST_LAP_ALERT, text, chance=1.0)
    named = PHRASE_BOOK.address(LOCAL_REPLY_KEY, text, chance=LOCAL_REPLY_NAME_CHANCE)
    PHRASE_BOOK.mark(LOCAL_REPLY_KEY, text, named=named != text)
    return named


# Resposta sem IA: "temp", "sof" e "bar" soltos casavam com "tempo", "sofrendo" e "barulho"
_SOF_RE = re.compile(r"\bsoft?\b")
_BAR_RE = re.compile(r"\bbar\b")
_TEMPERATURE_RE = re.compile(r"\btemp(?:s|eraturas?)?\b")
_MY_TIME_RE = re.compile(r"\b(?:meus?|melhor|ultimo)\b.*\btempos?\b|\btempos?\b.*\bfiz\b")
_LAP_TIME_RE = re.compile(r"\btempos?\b.*\b(?:voltas?|setor)\b|\bvoltas?\b.*\btempos?\b")
_WEATHER_TIME_RE = re.compile(
    r"\bprevisao\b.*\btempo\b|\bcomo (?:esta|ta|vai|fica) o tempo\b(?! d[aeo]s? )|\bque tempo faz\b|\btempo la fora\b"
    r"|(?<!quanto )\btempo (?:vai|vira|virar|virando|muda|mudar|mudando|fecha|fechar|fechando|fechado|abre|abrir|abrindo"
    r"|esta|ta|fica|nublado|bom|ruim)\b"
)
_FIRST_SENTENCE_RE = re.compile(r"^(.{12,}?[.!?])\s+")


def _norm_query(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", (text or "").lower())
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def _extract_first_reply_sentence(partial_json: str) -> str | None:
    """Extrai a primeira frase completa do campo JSON 'reply' enquanto o stream ainda chega."""
    decoded, closed = read_partial_reply(partial_json)
    if not decoded:
        return None
    sent_match = _FIRST_SENTENCE_RE.match(decoded)
    if sent_match:
        return sent_match.group(1).strip()
    if closed and len(decoded) >= 4:
        return decoded
    return None


@dataclass(frozen=True, slots=True)
class StrategyResponse:
    text: str
    source: str  # "local_command" | "local_factual" | "gemini" | "groq" | "openrouter" | "xai" | "openai" | "ollama" | "local_fallback"
    latency_ms: int
    context_bytes: int
    executed_actions: list[str] = field(default_factory=list)
    # O comando mexeu no combustivel ou limpou o box: o Auto-Fuel le isto, nunca o texto
    pauses_auto_fuel: bool = False


class AISlot(NamedTuple):
    """Uma combinacao que pode atender o piloto: provedor, chave e modelo."""

    pid: str
    key: str
    model: str


# Cada combinacao pode voltar a ser usada na mesma pergunta se a espera dela terminar no meio do caminho
_MAX_TRIES_PER_SLOT = 2


class RaceStrategist:
    """Estrategista sob demanda: comandos locais instantaneos + gateway multi-provedor de IA com failover."""

    # Chamado com a chave `ai_reply_N` da resposta, na thread do `ask`, antes de ela ir para a fila do player
    on_reply_key: Callable[[str], None] | None = None

    def __init__(
        self,
        api_key: str | None = None,
        model: str = "gemini-3.5-flash-lite",
        audio_player: AudioPlayer | None = None,
        pit_controller: PitController | None = None,
        lap_analyzer: LapCornerAnalyzer | None = None,
        session_store: SessionStore | None = None,
        overlay_handler: Callable[[dict[str, Any]], None] | None = None,
        overlay_state_getter: Callable[[], dict[str, Any]] | None = None,
        ui_nav_handler: Callable[[str, str | None], None] | None = None,
        volume_handler: Callable[[str, int], int] | None = None,
        speech_speed_handler: Callable[[str, float], str] | None = None,
        voice_switch_handler: Callable[[str], tuple[bool, str]] | None = None,
        revert_handler: Callable[[], tuple[bool, str]] | None = None,
        ai_revert_handler: Callable[[], tuple[bool, str]] | None = None,
        action_batch_recorder: Callable[[list[CommandAction], RaceState], Callable[[list[str]], None] | None] | None = None,
        temperature: float = 0.1,
        max_history_turns: int = 6,
        history_ttl_sec: float = 300.0,
        provider_priority: list[str] | tuple[str, ...] | None = None,
        providers_config: dict[str, dict[str, Any]] | None = None,
        provider_keys: dict[str, str | list[str]] | None = None,
        env_path: Path | None = None,
    ) -> None:
        if env_path is not None:
            ep = Path(env_path)
            if ep.exists():
                load_dotenv(dotenv_path=ep, override=False)
        else:
            load_dotenv()
        self.model = model
        self._audio = audio_player
        self._pit = pit_controller
        self._lap_analyzer = lap_analyzer
        self._session_store = session_store
        self._overlay_handler = overlay_handler
        self._overlay_state_getter = overlay_state_getter
        self._ui_nav_handler = ui_nav_handler
        self._volume_handler = volume_handler
        self._speech_speed_handler = speech_speed_handler
        self._voice_switch_handler = voice_switch_handler
        self._revert_handler = revert_handler
        self._ai_revert_handler = ai_revert_handler or revert_handler  # o da IA nao mexe no box do LMU
        self._action_batch_recorder = action_batch_recorder
        self.temperature = temperature
        self.max_history_turns = max(0, int(max_history_turns))
        self.history_ttl_sec = max(10.0, float(history_ttl_sec))
        self._history_lock = threading.Lock()
        self._history: deque[dict[str, Any]] = deque(maxlen=max(1, self.max_history_turns))
        self._last_radio_callout: dict[str, Any] | None = None
        self._router = CommandRouter()
        self._reply_seq = itertools.count(1)
        self._client = None
        self._fast_client = None
        self._client_key: str | None = None
        self._gemini_call = threading.local()
        self._openai_client = OpenAICompatClient()
        self._client_lock = threading.Lock()
        self._last_api_error: str | None = None
        self._last_provider_used: str | None = None
        self._last_model_used: str | None = None
        self._allow_gemini_transient_retry: bool = True

        self._provider_priority: list[str] = normalize_provider_priority(provider_priority)
        self._provider_configs: dict[str, dict[str, Any]] = {}
        self._provider_keys: dict[str, list[str]] = {}
        self._provider_runtime: dict[str, dict[str, Any]] = {}
        # (pid, chave, modelo) -> (fim da espera, tipo, mensagem); "" vale para qualquer chave/modelo
        self._blocks: dict[AISlot, tuple[float, str, str]] = {}
        self._session_epoch = 0  # sobe a cada clear_history; protegido por _history_lock

        for pid, spec in PROVIDER_MAP.items():
            raw_cfg = (providers_config or {}).get(pid) if isinstance(providers_config, dict) else None
            cfg_dict = raw_cfg if isinstance(raw_cfg, dict) else {}
            default_m = self.model if pid == "gemini" else spec.default_model
            chosen_model = normalize_provider_model(pid, str(cfg_dict.get("model") or default_m).strip() or default_m)
            chosen_enabled = bool(cfg_dict.get("enabled", spec.default_enabled))
            chosen_base_url = (
                validate_ollama_base_url(cfg_dict.get("base_url"))
                if pid == "ollama"
                else spec.base_url
            )
            self._provider_configs[pid] = {
                "enabled": chosen_enabled,
                "model": chosen_model,
                "base_url": chosen_base_url,
            }
            if provider_keys is not None:
                self._provider_keys[pid] = normalize_api_keys(provider_keys.get(pid))
            elif api_key is not None and providers_config is None:
                self._provider_keys[pid] = normalize_api_keys(api_key) if pid == "gemini" else []
            else:
                self._provider_keys[pid] = get_env_api_keys(spec.env_var)
            self._provider_runtime[pid] = {
                "status": "ready" if self._is_provider_usable_unlocked(pid) else ("disabled" if not chosen_enabled else "unconfigured"),
                "error": None,
                "cooldown_until": 0.0,
                "last_latency_ms": None,
                "last_slot": None,
            }

        if api_key is not None:
            self._provider_keys["gemini"] = normalize_api_keys(api_key)
        self.model = self._provider_configs["gemini"]["model"]
        self._refresh_provider_status_unlocked("gemini")

    @property
    def last_api_error(self) -> str | None:
        with self._client_lock:
            return self._last_api_error

    def clear_history(self) -> None:
        with self._history_lock:
            self._session_epoch += 1  # pergunta que comecou antes daqui nao grava turno depois
            self._history.clear()
            self._last_radio_callout = None

    def record_radio_callout(self, state: RaceState, key: str, text: str) -> None:
        clean = " ".join((text or "").strip().split())[:220]
        if not clean:
            return
        with self._history_lock:
            self._last_radio_callout = {
                "ts": time.monotonic(),
                "lap": state.timing.current_lap,
                "key": str(key or ""),
                "text": clean,
            }

    def get_recent_history(self) -> list[dict[str, Any]]:
        if self.max_history_turns <= 0:
            return []
        cutoff = time.monotonic() - self.history_ttl_sec
        with self._history_lock:
            return [dict(item) for item in self._history if item["ts"] >= cutoff]

    def _get_latest_engineer_text(self) -> str | None:
        cutoff = time.monotonic() - self.history_ttl_sec
        with self._history_lock:
            recent = [item for item in self._history if item["ts"] >= cutoff]
            callout = self._last_radio_callout if (self._last_radio_callout and self._last_radio_callout["ts"] >= cutoff) else None
        if recent and callout:
            return str(callout["text"]) if callout["ts"] > recent[-1]["ts"] else str(recent[-1]["engineer"])
        if recent:
            return str(recent[-1]["engineer"])
        if callout:
            return str(callout["text"])
        return None

    def _record_turn(
        self,
        state: RaceState,
        question: str,
        reply: str,
        actions: list[str],
        session_epoch: int | None = None,
    ) -> None:
        if self.max_history_turns <= 0:
            return
        with self._history_lock:
            if session_epoch is not None and session_epoch != self._session_epoch:
                return  # a sessao trocou enquanto a pergunta era respondida
            self._history.append(
                {
                    "ts": time.monotonic(),
                    "lap": state.timing.current_lap,
                    "pilot": " ".join(question.strip().split())[:180],
                    "engineer": " ".join(reply.strip().split())[:220],
                    "actions": list(actions),
                }
            )

    def _format_history_block(self) -> str:
        cutoff = time.monotonic() - self.history_ttl_sec
        with self._history_lock:
            recent = [dict(item) for item in self._history if item["ts"] >= cutoff][-4:]
            callout = (
                dict(self._last_radio_callout)
                if (self._last_radio_callout and self._last_radio_callout["ts"] >= cutoff)
                else None
            )
        if not recent and callout is None:
            return ""
        lines = [
            "HISTÓRICO RECENTE DO RÁDIO (apenas contexto da conversa; para números atuais use SEMPRE a TELEMETRIA ATUAL):"
        ]
        for turn in recent:
            act_txt = f" [ações: {', '.join(turn['actions'])}]" if turn["actions"] else ""
            lines.append(
                f"- [V{turn['lap']}] Piloto: \"{turn['pilot']}\" -> Engenheiro: \"{turn['engineer']}\"{act_txt}"
            )
        last_eng: str | None = None
        if callout and (not recent or callout["ts"] > recent[-1]["ts"]):
            lines.append(f"- [V{callout['lap']}] Aviso automático do Engenheiro: \"{callout['text']}\"")
            last_eng = str(callout["text"])
        elif recent:
            last_eng = str(recent[-1]["engineer"])
        if last_eng:
            lines.append(
                f"ÚLTIMA FALA DO ENGENHEIRO (se o piloto disser 'não entendi', 'repete' ou 'como assim', reformule esta resposta de forma mais simples): \"{last_eng}\""
            )
        return "\n".join(lines) + "\n\n"

    def _is_provider_usable_unlocked(self, pid: str) -> bool:
        spec = PROVIDER_MAP.get(pid)
        cfg = self._provider_configs.get(pid)
        if spec is None or cfg is None or not cfg.get("enabled", False):
            return False
        if spec.protocol == "gemini_sdk":
            return bool(_has_gemini_sdk() and self._provider_keys.get(pid))
        if spec.requires_api_key:
            return bool(self._provider_keys.get(pid))
        return True

    def _refresh_provider_status_unlocked(self, pid: str) -> None:
        rt = self._provider_runtime.get(pid)
        cfg = self._provider_configs.get(pid)
        if rt is None or cfg is None:
            return
        if not cfg.get("enabled", False):
            rt["status"] = "disabled"
        elif not self._is_provider_usable_unlocked(pid):
            rt["status"] = "unconfigured"
        elif rt.get("cooldown_until", 0.0) <= time.monotonic() and rt.get("status") in ("disabled", "unconfigured"):
            rt["status"] = "ready"

    def configure_providers(
        self,
        *,
        provider_priority: list[str] | tuple[str, ...] | None = None,
        providers_config: dict[str, dict[str, Any]] | None = None,
        provider_keys: dict[str, str | list[str]] | None = None,
    ) -> None:
        """Atualiza ordem, modelos, flags e chaves de todos os provedores ao vivo."""
        with self._client_lock:
            if provider_priority is not None:
                self._provider_priority = normalize_provider_priority(provider_priority)
            if isinstance(providers_config, dict):
                for pid, patch in providers_config.items():
                    if pid not in PROVIDER_MAP or not isinstance(patch, dict):
                        continue
                    cur = self._provider_configs[pid]
                    spec = PROVIDER_MAP[pid]
                    if "enabled" in patch:
                        cur["enabled"] = bool(patch["enabled"])
                    if "model" in patch and str(patch["model"] or "").strip():
                        cur["model"] = normalize_provider_model(pid, str(patch["model"]).strip())
                    if pid == "ollama" and "base_url" in patch:
                        cur["base_url"] = validate_ollama_base_url(patch.get("base_url"))
                    elif pid != "ollama":  # Ollama sem base_url no pedido mantem o endereco configurado
                        cur["base_url"] = spec.base_url
                    self._clear_blocks_unlocked(pid)
                    self._provider_runtime[pid]["cooldown_until"] = 0.0
                    self._provider_runtime[pid]["error"] = None
                    self._refresh_provider_status_unlocked(pid)
            if isinstance(provider_keys, dict):
                for pid, raw_k in provider_keys.items():
                    if pid not in PROVIDER_MAP:
                        continue
                    self._provider_keys[pid] = normalize_api_keys(raw_k)
                    self._clear_blocks_unlocked(pid)
                    if pid == "gemini":
                        self._client = None
                        self._fast_client = None
                    rt = self._provider_runtime[pid]
                    rt["cooldown_until"] = 0.0
                    rt["error"] = None
                    rt["status"] = "ready" if self._is_provider_usable_unlocked(pid) else (
                        "disabled" if not self._provider_configs[pid]["enabled"] else "unconfigured"
                    )
            self.model = self._provider_configs["gemini"]["model"]
            self._last_api_error = None

    def get_provider_keys(self, provider_id: str) -> list[str]:
        with self._client_lock:
            return list(self._provider_keys.get(provider_id) or [])

    def _clear_blocks_unlocked(self, pid: str) -> None:
        for slot in [s for s in self._blocks if s.pid == pid]:
            del self._blocks[slot]

    def _provider_models_unlocked(self, pid: str) -> list[str]:
        """Modelo escolhido primeiro; os demais so entram onde cada modelo tem cota propria."""
        spec = PROVIDER_MAP[pid]
        chosen = str(self._provider_configs[pid].get("model") or spec.default_model)
        extras = spec.suggested_models if spec.rotates_models else ()
        return list(dict.fromkeys((chosen, *extras)))

    def _provider_slots_unlocked(self, pid: str) -> list[AISlot]:
        """Ordem de uso: todos os modelos da 1a chave, depois os da 2a, e assim por diante."""
        models = self._provider_models_unlocked(pid)
        return [AISlot(pid, key, model) for key in (self._provider_keys.get(pid) or [""]) for model in models]

    def _slot_block_unlocked(self, slot: AISlot, now: float) -> tuple[float, str, str] | None:
        """Bloqueio ativo mais longo que atinge a combinacao, ou None se ela esta livre."""
        active = [
            block
            for key in dict.fromkeys((slot.key, ""))
            for model in dict.fromkeys((slot.model, ""))
            if (block := self._blocks.get(AISlot(slot.pid, key, model))) is not None and block[0] > now
        ]
        return max(active, default=None)

    def _next_slot(self, candidates: list[str], tried: dict[AISlot, int]) -> AISlot | None:
        """Proxima combinacao livre, sempre relendo a prioridade desde o inicio.

        Por isso, quando o 2o provedor esgota, o 1o e reavaliado antes de seguir para o 3o.
        """
        now = time.monotonic()
        with self._client_lock:
            pids = [p for p in self._provider_priority if p in candidates or self._is_provider_usable_unlocked(p)]
            slots = [slot for pid in pids for slot in self._provider_slots_unlocked(pid)]
            for slot in slots:
                if tried.get(slot, 0) < _MAX_TRIES_PER_SLOT and self._slot_block_unlocked(slot, now) is None:
                    return slot
            if tried:
                return None
            # Tudo em espera: arrisca uma unica vez a combinacao que libera primeiro
            waiting = [
                (block[0], i)
                for i, slot in enumerate(slots)
                if (block := self._slot_block_unlocked(slot, now)) is not None and block[1] != "fatal"
            ]
            return slots[min(waiting)[1]] if waiting else None

    def _describe_slot(self, slot: AISlot) -> str:
        """Nome para logs, com a posicao da chave e nunca o valor dela."""
        with self._client_lock:
            keys = self._provider_keys.get(slot.pid) or []
        key_txt = f" chave {keys.index(slot.key) + 1}" if len(keys) > 1 and slot.key in keys else ""
        return f"{PROVIDER_MAP[slot.pid].name}{key_txt} ({slot.model})"

    def _get_ready_candidates(self) -> list[str]:
        now = time.monotonic()
        with self._client_lock:
            ready: list[str] = []
            cooling_non_fatal: list[tuple[float, str]] = []
            for pid in self._provider_priority:
                if not self._is_provider_usable_unlocked(pid):
                    continue
                rt = self._provider_runtime[pid]
                cd_until = float(rt.get("cooldown_until") or 0.0)
                if cd_until <= now:
                    ready.append(pid)
                elif rt.get("status") == "cooldown":
                    cooling_non_fatal.append((cd_until, pid))
            if ready:
                return ready
            if cooling_non_fatal:
                cooling_non_fatal.sort(key=lambda pair: pair[0])
                return [cooling_non_fatal[0][1]]
            return []

    def _record_provider_success(self, slot: AISlot, latency_ms: int) -> None:
        pid, key, model = slot
        with self._client_lock:
            for k in (key, ""):
                for m in (model, ""):
                    self._blocks.pop(AISlot(pid, k, m), None)
            rt = self._provider_runtime[pid]
            rt["last_slot"] = slot
            rt["status"] = "ok"
            rt["error"] = None
            rt["cooldown_until"] = 0.0
            rt["last_latency_ms"] = int(latency_ms)
            self._last_provider_used = pid
            self._last_model_used = model
            self._last_api_error = None

    def _known_keys(self, *extra: str | None) -> list[str]:
        with self._client_lock:
            return [k for keys in self._provider_keys.values() for k in keys] + [k for k in extra if k]

    def _redact(self, text: object, *extra: str | None) -> str:
        """Texto de erro pronto para log, print e interface: chave conhecida so aparece mascarada."""
        return redact_api_keys(text, self._known_keys(*extra))

    def _record_provider_failure(self, slot: AISlot, exc: Exception) -> tuple[str, str]:
        pid = slot.pid
        spec = PROVIDER_MAP[pid]
        kind, friendly, cooldown_sec = classify_provider_error(spec.name, exc, self._known_keys(slot.key))
        scope = failure_scope(spec, kind, exc)
        blocked = AISlot(
            pid,
            slot.key if scope in ("slot", "key") else "",
            slot.model if scope in ("slot", "model") else "",
        )
        now = time.monotonic()
        with self._client_lock:
            self._blocks[blocked] = (now + cooldown_sec, kind, friendly)
            blocks = [self._slot_block_unlocked(s, now) for s in self._provider_slots_unlocked(pid)]
            rt = self._provider_runtime[pid]
            active = [b for b in blocks if b is not None]
            if len(active) < len(blocks):
                # Ainda ha chave/modelo livre: o provedor segue disponivel
                rt["error"] = None
                rt["cooldown_until"] = 0.0
                rt["status"] = "ready"
            else:
                until, main_kind, main_msg = min([b for b in active if b[1] != "fatal"] or active)
                rt["error"] = main_msg
                rt["cooldown_until"] = until
                rt["status"] = "error" if main_kind == "fatal" else "cooldown"
        return kind, friendly

    def _public_slot_status_unlocked(self, slot: AISlot, now: float) -> dict[str, Any]:
        block = self._slot_block_unlocked(slot, now)
        if block is None:
            return {"status": "ready", "cooldown_remaining_sec": 0, "error": None}
        return {
            "status": "error" if block[1] == "fatal" else "cooldown",
            "cooldown_remaining_sec": max(1, int(round(block[0] - now))),
            "error": block[2],
        }

    def _public_keys_unlocked(self, pid: str, now: float) -> list[dict[str, Any]]:
        """Situacao de cada chave cadastrada, sempre mascarada."""
        models = self._provider_models_unlocked(pid)
        last_slot = self._provider_runtime[pid].get("last_slot")
        out: list[dict[str, Any]] = []
        for key in self._provider_keys.get(pid) or []:
            per_model = [{"model": m, **self._public_slot_status_unlocked(AISlot(pid, key, m), now)} for m in models]
            waiting = [m for m in per_model if m["status"] == "cooldown"]
            summary = next((m for m in per_model if m["status"] == "ready"), None) or min(
                waiting or per_model, key=lambda m: m["cooldown_remaining_sec"]
            )
            out.append(
                {
                    "id": api_key_id(key),
                    "masked": mask_api_key(key),
                    "status": summary["status"],
                    "cooldown_remaining_sec": summary["cooldown_remaining_sec"],
                    "error": summary["error"],
                    "active_model": last_slot.model if last_slot is not None and last_slot.key == key else None,
                    "models": per_model,
                }
            )
        return out

    def get_providers_public_state(self) -> dict[str, Any]:
        now = time.monotonic()
        with self._client_lock:
            items: list[dict[str, Any]] = []
            active_pid: str | None = None
            active_label = ""
            configured_count = 0
            for pid in self._provider_priority:
                spec = PROVIDER_MAP[pid]
                cfg = self._provider_configs[pid]
                rt = self._provider_runtime[pid]
                usable = self._is_provider_usable_unlocked(pid)
                keys = self._provider_keys.get(pid) or []
                if usable:
                    configured_count += 1
                    if active_pid is None:
                        active_pid = pid
                        active_label = spec.name
                cd_rem = max(0, int(round(float(rt.get("cooldown_until") or 0.0) - now)))
                st = str(rt.get("status") or "unconfigured")
                if not cfg.get("enabled", False):
                    st = "disabled"
                elif not usable:
                    st = "unconfigured"
                elif st in ("cooldown", "error") and cd_rem == 0 and st == "cooldown":
                    st = "ready"
                items.append(
                    {
                        "id": pid,
                        "name": spec.name,
                        "badge": spec.badge,
                        "billing_tier": spec.billing_tier,
                        "billing_note": spec.billing_note,
                        "env_var": spec.env_var,
                        "protocol": spec.protocol,
                        "requires_api_key": spec.requires_api_key,
                        "enabled": bool(cfg.get("enabled", False)),
                        "configured": usable,
                        "has_key": bool(keys) and spec.requires_api_key,
                        "key_masked": mask_api_key(keys[0]) if keys and spec.requires_api_key else "",
                        "keys": self._public_keys_unlocked(pid, now) if spec.requires_api_key else [],
                        "rotates_models": spec.rotates_models,
                        "shared_rate_limit": spec.shared_rate_limit,
                        "model": str(cfg.get("model") or spec.default_model),
                        "suggested_models": list(spec.suggested_models),
                        "base_url": str(cfg.get("base_url") or spec.base_url),
                        "console_url": spec.console_url,
                        "placeholder": spec.placeholder,
                        "status": st,
                        "error": rt.get("error"),
                        "cooldown_remaining_sec": cd_rem,
                        "last_latency_ms": rt.get("last_latency_ms"),
                    }
                )
            primary_masked = ""
            if self._provider_keys.get("gemini"):
                primary_masked = mask_api_key(self._provider_keys["gemini"][0])
            elif active_pid and PROVIDER_MAP[active_pid].requires_api_key:
                primary_masked = mask_api_key(self._provider_keys[active_pid][0])
            return {
                "configured": configured_count > 0,
                "configured_count": configured_count,
                "active_provider": active_pid,
                "active_provider_label": active_label,
                "last_provider_used": self._last_provider_used,
                "model": self._provider_configs[active_pid]["model"] if active_pid else self.model,
                "api_key_masked": primary_masked,
                "last_api_error": self._last_api_error,
                "provider_priority": list(self._provider_priority),
                "providers": items,
            }

    @property
    def is_configured(self) -> bool:
        with self._client_lock:
            return any(self._is_provider_usable_unlocked(pid) for pid in self._provider_priority)

    def set_api_key(self, api_key: str | None) -> bool:
        """Define a unica chave Gemini ao vivo sem reiniciar o aplicativo."""
        with self._client_lock:
            self._provider_keys["gemini"] = normalize_api_keys(api_key)
            self._clear_blocks_unlocked("gemini")
            self._client = None
            self._fast_client = None
            self._last_api_error = None
            rt = self._provider_runtime["gemini"]
            rt["cooldown_until"] = 0.0
            rt["error"] = None
            rt["status"] = "ready" if self._is_provider_usable_unlocked("gemini") else (
                "disabled" if not self._provider_configs["gemini"]["enabled"] else "unconfigured"
            )
            return any(self._is_provider_usable_unlocked(pid) for pid in self._provider_priority)

    def get_provider_key(self, provider_id: str) -> str:
        """Primeira chave cadastrada do provedor (usada pelo reconhecimento de voz via Groq)."""
        keys = self.get_provider_keys((provider_id or "").strip().lower())
        return keys[0] if keys else ""

    def get_api_key_masked(self) -> str:
        with self._client_lock:
            if self._provider_keys.get("gemini"):
                return mask_api_key(self._provider_keys["gemini"][0])
            for pid in self._provider_priority:
                if PROVIDER_MAP[pid].requires_api_key and self._is_provider_usable_unlocked(pid):
                    return mask_api_key(self._provider_keys[pid][0])
            return ""

    @staticmethod
    def _new_gemini_client(genai_mod: Any, types_mod: Any, key: str, timeout_ms: int) -> Any:
        """Cliente com limite de tempo: o padrao do SDK e esperar para sempre por uma conexao presa."""
        if not hasattr(types_mod, "HttpOptions"):
            return genai_mod.Client(api_key=key)
        return genai_mod.Client(api_key=key, http_options=types_mod.HttpOptions(timeout=timeout_ms))

    def _get_client(self, *, fast_failover: bool = False):
        genai_mod, types_mod = _load_gemini_sdk()
        if genai_mod is None or types_mod is None:
            raise RuntimeError("Pacote 'google-genai' nao instalado.")
        with self._client_lock:
            key = getattr(self._gemini_call, "key", "") or next(iter(self._provider_keys.get("gemini") or []), "")
            if not is_valid_api_key(key):
                raise RuntimeError("GEMINI_API_KEY nao configurada.")
            if self._client_key not in (None, key):
                self._client = None
                self._fast_client = None
            self._client_key = key
            if fast_failover and hasattr(types_mod, "HttpOptions"):
                if self._client is not None and not isinstance(self._client, genai_mod.Client):
                    return self._client
                if self._fast_client is None:
                    self._fast_client = self._new_gemini_client(genai_mod, types_mod, key, 10500)
                return self._fast_client
            if self._client is None:
                self._client = self._new_gemini_client(genai_mod, types_mod, key, 30000)
            return self._client

    def build_context(self, state: RaceState, question: str = "") -> dict[str, Any]:
        snapshot = state.to_ai_snapshot()
        stint = RulesEngine.estimate_stint_status(state)
        snapshot["tire_stint_estimate"] = {
            "voltas_ja_rodadas_no_stint": stint.stint_laps,
            "pace_drop_sec": stint.pace_drop_sec,
            "wear_level": stint.wear_level,
            "desgaste_estimado_restante_pct": stint.estimated_wear_pct,
            "nota_sdk": "leitura oficial do iRacing atualiza apenas no box",
        }
        if state.game != IRACING:
            stint_info = snapshot["tire_stint_estimate"]
            del stint_info["nota_sdk"]
            if stint.measured:
                stint_info["desgaste_medido_restante_pct"] = stint_info.pop("desgaste_estimado_restante_pct")
            advice = game_answers.box_advice(state)
            if advice is not None:
                snapshot["box_advice"] = advice

        include_all = not (question or "").strip()
        q_norm = _norm_query(question)
        if not include_all:
            recent = self.get_recent_history()
            if recent:
                q_norm = f"{_norm_query(str(recent[-1].get('pilot') or ''))} {_norm_query(str(recent[-1].get('engineer') or ''))} {q_norm}"

        want_overlays = include_all or any(
            w in q_norm
            for w in (
                "overlay",
                "overland",
                "uber",
                "tela",
                "grid",
                "standing",
                "relative",
                "relativo",
                "radar",
                "mapa",
                "delta",
                "input",
                "pedal",
                "pedais",
                "travar",
                "destravar",
                "ocultar",
                "mostrar",
                "esconder",
            )
        )
        want_corners = include_all or any(
            w in q_norm
            for w in (
                "curva",
                "setor",
                "apex",
                "freada",
                "frenagem",
                "entrada",
                "saida",
                "ritmo",
                "dica",
                "tempo",
                "perda",
                "ganho",
                "ganhar",
                "melhorar",
                "errando",
                "rapido",
                "lento",
                "entendi",
                "repete",
                "explica",
            )
        )
        want_career = include_all or any(
            w in q_norm
            for w in (
                "historic",
                "carreira",
                "recorde",
                "evolu",
                "online",
                "offline",
                "compar",
                "media",
                "outra corrida",
                "corridas anteriores",
            )
        )

        if self._overlay_state_getter is not None and want_overlays:
            raw_ov = self._overlay_state_getter() or {}
            snapshot["overlays_status"] = {
                "locked": bool(raw_ov.get("locked", True)),
                **{
                    k: bool((raw_ov.get(k) or {}).get("enabled", False))
                    for k in VALID_OVERLAY_IDS
                },
            }
        if self._lap_analyzer is not None and want_corners:
            snapshot["corner_analysis"] = self._lap_analyzer.to_ai_summary()
        if self._session_store is not None and want_career:
            career = self._session_store.get_ai_career_context(
                state.car_name, state.track_name, state.session_environment
            )
            if career:
                # O perfil so e gravado ao fechar a volta: nao deixa o PB salvo contradizer o melhor tempo ao vivo
                pb_key = {"online_official": "pb_online_official_sec", "offline": "pb_offline_sec"}.get(
                    state.session_environment
                )
                live_best = state.timing.best_lap_time_sec
                if pb_key and live_best and live_best < (career.get(pb_key) or float("inf")):
                    career[pb_key] = round(live_best, 3)
                snapshot["career_history"] = without_missing_keys(career, state.game)
        if self._session_store is not None:
            comparison = self._session_store.get_lap_comparison(
                state, self._lap_analyzer.session_file if self._lap_analyzer is not None else None
            )
            if comparison:
                snapshot["comparativo_tempos"] = comparison
        return snapshot

    def ask(
        self,
        question: str,
        state: RaceState,
        speak: bool = True,
        on_audio_ready: Callable[[int], None] | None = None,
    ) -> StrategyResponse:
        """Processa comando/consulta factual localmente (< 2 ms) ou consulta Gemini Flash com streaming."""
        t0 = time.monotonic()
        with self._history_lock:
            session_epoch = self._session_epoch

        routed = self._router.try_handle_local(
            question,
            state,
            self._pit,
            overlay_handler=self._overlay_handler,
            ui_nav_handler=self._ui_nav_handler,
            volume_handler=self._volume_handler,
            speech_speed_handler=self._speech_speed_handler,
            voice_switch_handler=self._voice_switch_handler,
            revert_handler=self._revert_handler,
            action_batch_recorder=self._action_batch_recorder,
        )
        if routed.handled:
            latency_ms = int((time.monotonic() - t0) * 1000)
            self._record_turn(state, question, routed.reply, routed.executed_descriptions, session_epoch)
            self._speak_if_needed(routed.reply, speak, on_audio_ready=on_audio_ready)
            return StrategyResponse(
                text=routed.reply,
                source="local_command",
                latency_ms=latency_ms,
                context_bytes=0,
                executed_actions=routed.executed_descriptions,
                pauses_auto_fuel=routed.pauses_auto_fuel,
            )

        factual = self._router.try_handle_factual_query(question, state)
        if factual.handled:
            latency_ms = int((time.monotonic() - t0) * 1000)
            reply = local_personality(factual.reply, question, state)
            self._record_turn(state, question, reply, [], session_epoch)
            self._speak_if_needed(reply, speak, on_audio_ready=on_audio_ready)
            return StrategyResponse(
                text=reply,
                source="local_factual",
                latency_ms=latency_ms,
                context_bytes=0,
                executed_actions=[],
            )

        context = self.build_context(state, question=question)
        context_json = json.dumps(context, ensure_ascii=False, separators=(",", ":"))
        raw_actions: list[dict[str, Any]] = []
        executed_actions: list[str] = []
        pauses_auto_fuel = False

        candidates = self._get_ready_candidates()
        if candidates:
            fatal_errors: list[str] = []
            non_fatal_seen = False
            tried: dict[AISlot, int] = {}
            failed: tuple[str, str] | None = None
            while (slot := self._next_slot(candidates, tried)) is not None:
                pid = slot.pid
                spec = PROVIDER_MAP[pid]
                tried[slot] = tried.get(slot, 0) + 1
                if failed is not None:
                    next_desc = self._describe_slot(slot)
                    logger.warning("[FAILOVER IA] %s falhou (%s) — tentando %s.", *failed, next_desc)
                    print(f"[FAILOVER IA] {failed[0]} falhou ({failed[1]}) — tentando {next_desc}...", flush=True)
                with self._client_lock:
                    cfg = dict(self._provider_configs[pid])
                    only_option = len(candidates) == 1 and len(self._provider_keys.get(pid) or []) <= 1
                t_p0 = time.monotonic()
                try:
                    if spec.protocol == "gemini_sdk":
                        self._allow_gemini_transient_retry = only_option
                        self._gemini_call.key = slot.key
                        self._gemini_call.game = state.game
                        text, raw_actions = self._call_gemini_structured(question, context_json)
                    else:
                        prompt = self._build_gemini_prompt(question, context_json)
                        raw_text = self._openai_client.chat_completion(
                            provider_id=pid,
                            base_url=str(cfg.get("base_url") or spec.base_url),
                            api_key=slot.key,
                            model=slot.model,
                            system_prompt=engineer_system_prompt(game=state.game),
                            user_prompt=prompt,
                            temperature=self.temperature,
                            max_tokens=300,
                            json_mode=True,
                        )
                        text, raw_actions = parse_structured_engineer_response(raw_text)
                    p_ms = int((time.monotonic() - t_p0) * 1000)
                    self._record_provider_success(slot, p_ms)
                    source = "gemini" if pid == "gemini" else pid
                    break
                except Exception as exc:
                    kind, friendly = self._record_provider_failure(slot, exc)
                    if kind == "fatal":
                        fatal_errors.append(friendly)
                    else:
                        non_fatal_seen = True
                    failed = (self._describe_slot(slot), kind)
                    last_failure = (spec.name, self._redact(exc, slot.key), friendly)
            else:
                if failed is not None:
                    logger.warning("Falha na API %s (%s). Usando fallback local.", *last_failure[:2])
                    print(f"[AVISO IA] {last_failure[2]} Usando resposta local.", flush=True)
                if fatal_errors and not non_fatal_seen:
                    with self._client_lock:
                        self._last_api_error = fatal_errors[0]
                text = local_personality(self._local_fallback_with_history(question, state), question, state)
                source = "local_fallback"
                if failed is not None and speak and not spoken.is_ai_offline(text):
                    self._announce_ai_offline(state.game)
        else:
            text = local_personality(self._local_fallback_with_history(question, state), question, state)
            source = "local_fallback"

        if raw_actions:
            # Fora do laco: erro ao executar nao e falha do provedor, e outro provedor repetiria a acao
            text, executed_actions, pauses_auto_fuel = self._apply_ai_actions(text, raw_actions, state)

        self._record_turn(state, question, text, executed_actions, session_epoch)
        latency_ms = int((time.monotonic() - t0) * 1000)
        self._speak_if_needed(text, speak, on_audio_ready=on_audio_ready)

        return StrategyResponse(
            text=text,
            source=source,
            latency_ms=latency_ms,
            context_bytes=len(context_json.encode("utf-8")),
            executed_actions=executed_actions,
            pauses_auto_fuel=pauses_auto_fuel,
        )

    def _apply_ai_actions(
        self, text: str, raw_actions: list[dict[str, Any]], state: RaceState
    ) -> tuple[str, list[str], bool]:
        """Executa o que a IA pediu e devolve a fala, o que foi feito e se isso pausa o Auto-Fuel.

        A fala e a da IA se tudo saiu como pedido; senao, o que foi feito de fato.
        """
        signals: set[str] = set()
        refused: list[str] = []
        errors: list[str] = []
        changed: list[str] = []
        executed: list[str] = []
        try:
            self._router.execute_actions(
                self._router.validate_raw_actions(raw_actions, out_refused=refused, game=state.game),
                state,
                self._pit,
                overlay_handler=self._overlay_handler,
                ui_nav_handler=self._ui_nav_handler,
                volume_handler=self._volume_handler,
                speech_speed_handler=self._speech_speed_handler,
                voice_switch_handler=self._voice_switch_handler,
                out_errors=errors,
                revert_handler=self._ai_revert_handler,
                action_batch_recorder=self._action_batch_recorder,
                out_changed=changed,
                out_executed=executed,
                out_signals=signals,
            )
        except Exception:
            logger.exception("Erro ao executar a acao pedida pela IA")
            # ia/erro-no-pedido-diz-o-que-ficou: o que ja foi feito entra na propria frase do erro
            crash = spoken.request_error([d for d in executed if d not in errors])
            not_done = [m for m in changed if m not in executed] + errors + refused
            return spoken.reply([], [crash, *not_done]), executed, bool(signals & PAUSE_AUTO_FUEL_SIGNALS)
        pauses = bool(signals & PAUSE_AUTO_FUEL_SIGNALS)
        if not (refused or errors or changed):
            return text, executed, pauses
        done = [d for d in executed if d not in errors]
        not_done = [m for m in changed if m not in executed] + errors + refused
        return spoken.reply(done, not_done), executed, pauses

    def _announce_ai_offline(self, game: str) -> None:
        """ia/sem-ia-avisa-e-segue: os provedores falharam e a resposta e local; avisa antes dela, sem repetir."""
        if self._audio is None:
            return
        book = PHRASE_BOOK
        phrase_key = spoken.ai_offline_key(game)
        version = book.pick(phrase_key)
        accepted = self._audio.enqueue_tts(
            text=version,
            key=AI_OFFLINE_NOTICE_KEY,
            priority=AlertPriority.NORMAL,
            cooldown_sec=AI_OFFLINE_NOTICE_COOLDOWN_SEC,
            category="ai",
        )
        if accepted:
            book.mark(phrase_key, version)

    def _speak_if_needed(
        self,
        text: str,
        speak: bool,
        on_audio_ready: Callable[[int], None] | None = None,
    ) -> None:
        if speak and self._audio is not None and text:
            key = f"ai_reply_{next(self._reply_seq)}"
            if self.on_reply_key is not None:
                self.on_reply_key(key)  # quem pediu liga a resposta ao pedido antes de ela entrar na fila
            self._audio.enqueue_tts(
                text=text,
                key=key,
                priority=AlertPriority.NORMAL,
                cooldown_sec=0.0,
                category="ai",
                on_audio_ready=on_audio_ready,
            )

    def _build_thinking_config(self) -> Any | None:
        _genai_mod, types_mod = _load_gemini_sdk()
        if types_mod is None or not hasattr(types_mod, "ThinkingConfig"):
            return None
        m = self.model.lower()
        if "gemini-3" in m:
            return types_mod.ThinkingConfig(thinking_level="minimal")
        if "gemini-2.5" in m:
            return types_mod.ThinkingConfig(thinking_budget=0)
        return None

    def _build_gemini_prompt(self, question: str, context_json: str) -> str:
        history_block = self._format_history_block()
        return (
            f"{history_block}"
            f"TELEMETRIA ATUAL (JSON):\n{context_json}\n\n"
            f"FALA DO PILOTO:\n{question.strip()}"
        )

    def _maybe_prewarm_piper(self, sentence: str) -> None:
        tts = getattr(self._audio, "tts_client", None) if self._audio is not None else None
        if isinstance(tts, PiperTTSClient) and tts.is_configured:
            threading.Thread(
                target=tts.prewarm_sentence,
                args=(sentence,),
                name="PiperPrewarm",
                daemon=True,
            ).start()

    def _call_gemini_structured(self, question: str, context_json: str) -> tuple[str, list[dict[str, Any]]]:
        retry_transient = bool(getattr(self, "_allow_gemini_transient_retry", True))
        _genai_mod, types_mod = _load_gemini_sdk()
        assert types_mod is not None
        client = self._get_client(fast_failover=True)
        prompt = self._build_gemini_prompt(question, context_json)
        t_cfg = self._build_thinking_config()
        cfg_kwargs: dict[str, Any] = {
            "system_instruction": engineer_system_prompt(game=getattr(self._gemini_call, "game", IRACING)),
            "temperature": self.temperature,
            "max_output_tokens": 220,
            "response_mime_type": "application/json",
        }
        if t_cfg is not None:
            cfg_kwargs["thinking_config"] = t_cfg

        def _invoke_stream_or_sync(kwargs: dict[str, Any]) -> str:
            gen_cfg = types_mod.GenerateContentConfig(**kwargs)
            stream_fn = getattr(client.models, "generate_content_stream", None)
            if callable(stream_fn):
                parts: list[str] = []
                prewarmed = False
                for chunk in stream_fn(
                    model=self.model,
                    contents=prompt,
                    config=gen_cfg,
                ):
                    piece = getattr(chunk, "text", None) or ""
                    if piece:
                        parts.append(piece)
                        if not prewarmed:
                            first_sent = _extract_first_reply_sentence("".join(parts))
                            if first_sent:
                                prewarmed = True
                                self._maybe_prewarm_piper(first_sent)
                return "".join(parts).strip()
            response = client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=gen_cfg,
            )
            return (getattr(response, "text", None) or "").strip()

        try:
            raw_text = _invoke_stream_or_sync(cfg_kwargs)
        except Exception as exc:
            msg_low = str(exc).lower()
            if t_cfg is not None and "INVALID_ARGUMENT" in str(exc):
                cfg_kwargs.pop("thinking_config", None)
                raw_text = _invoke_stream_or_sync(cfg_kwargs)
            elif retry_transient and any(tok in msg_low for tok in ("503", "unavailable", "high demand")):
                time.sleep(0.35)
                raw_text = _invoke_stream_or_sync(cfg_kwargs)
            else:
                raise
        if not raw_text:
            raise RuntimeError("Gemini Flash retornou resposta vazia.")

        return parse_structured_engineer_response(raw_text)

    def test_provider(
        self,
        provider_id: str,
        *,
        api_key: str | None = None,
        key_id: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
    ) -> dict[str, Any]:
        """Executa teste rapido de conectividade e validacao JSON para um provedor."""
        pid = str(provider_id or "").strip().lower()
        spec = PROVIDER_MAP.get(pid)
        if spec is None:
            return {"ok": False, "provider": pid, "error": f"Provedor desconhecido: {pid}"}

        with self._client_lock:
            cur_cfg = dict(self._provider_configs[pid])
            keys = self._provider_keys.get(pid) or []
            if key_id:
                keys = [k for k in keys if api_key_id(k) == key_id]
            stored_key = keys[0] if keys else ""

        if is_malformed_api_key(api_key):
            return {"ok": False, "provider": pid, "latency_ms": 0, "error": f"Chave de API {MALFORMED_API_KEY_MESSAGE}"}
        eff_key = normalize_api_key(api_key) if api_key is not None and normalize_api_key(api_key) else stored_key
        eff_model = normalize_provider_model(pid, str(model or cur_cfg.get("model") or spec.default_model).strip() or spec.default_model)
        eff_base_url = validate_ollama_base_url(base_url or cur_cfg.get("base_url")) if pid == "ollama" else spec.base_url

        if spec.requires_api_key and not is_valid_api_key(eff_key):
            return {"ok": False, "provider": pid, "model": eff_model, "latency_ms": 0, "error": "Informe uma chave de API antes de testar."}

        t0 = time.monotonic()
        try:
            if spec.protocol == "gemini_sdk":
                genai_mod, types_mod = _load_gemini_sdk()
                if genai_mod is None or types_mod is None:
                    raise RuntimeError("Pacote 'google-genai' não instalado.")
                client = self._new_gemini_client(genai_mod, types_mod, eff_key, 15000)
                resp = client.models.generate_content(
                    model=eff_model,
                    contents="Responda apenas em JSON válido: {\"reply\":\"Rádio checado!\",\"actions\":[]}",
                    config=types_mod.GenerateContentConfig(
                        temperature=0.0,
                        max_output_tokens=96,
                        response_mime_type="application/json",
                    ),
                )
                raw_text = (getattr(resp, "text", None) or "").strip()
            else:
                raw_text = self._openai_client.chat_completion(
                    provider_id=pid,
                    base_url=eff_base_url,
                    api_key=eff_key,
                    model=eff_model,
                    system_prompt='Responda apenas em JSON válido: {"reply":"Rádio checado!","actions":[]}',
                    user_prompt="Teste de rádio",
                    temperature=0.0,
                    max_tokens=160,
                    json_mode=True,
                    timeout=(3.0, 12.0),
                )
            reply, _ = parse_structured_engineer_response(raw_text)
            dt_ms = int((time.monotonic() - t0) * 1000)
            return {
                "ok": True,
                "provider": pid,
                "model": eff_model,
                "latency_ms": dt_ms,
                "reply_preview": reply[:80],
            }
        except Exception as exc:
            dt_ms = int((time.monotonic() - t0) * 1000)
            _, friendly, _ = classify_provider_error(spec.name, exc, self._known_keys(eff_key))
            return {
                "ok": False,
                "provider": pid,
                "model": eff_model,
                "latency_ms": dt_ms,
                "error": friendly,
            }

    def _local_fallback_with_history(self, question: str, state: RaceState) -> str:
        """Usa o historico recente para resolver perguntas curtas de continuacao ou repeticao no fallback offline."""
        q_norm = _norm_query(question).strip()
        if any(
            p in q_norm
            for p in (
                "nao entendi",
                "repete",
                "pode repetir",
                "fala de novo",
                "como assim",
                "o que voce disse",
                "nao ouvi",
            )
        ):
            last_eng = self._get_latest_engineer_text()
            if last_eng:
                return f"Repetindo: {last_eng}"
        direct = self._local_fallback(question, state)
        q = question.lower().strip()
        is_generic = direct.startswith("Posição P") or spoken.is_ai_offline(direct)
        if is_generic and len(q.split()) <= 7:
            recent = self.get_recent_history()
            if recent:
                prev_q = str(recent[-1].get("pilot") or "").lower()
                if any(w in prev_q for w in ("pneu", "desgaste", "stint", "ritmo", "combust", "litro", "chuva", "clima", "gap", "frente", "atras", "box", "pit")):
                    return self._local_fallback(f"{prev_q} {question}", state)
        return direct

    @staticmethod
    def _local_fallback(question: str, state: RaceState) -> str:
        """Resposta deterministica local quando nenhum provedor de IA esta disponivel."""
        q = question.lower()
        q_norm = _norm_query(question)
        stint = RulesEngine.estimate_stint_status(state)

        by_game = game_answers.answer(q_norm, state, loose=True)
        if by_game is not None:
            return by_game

        if any(
            w in q
            for w in (
                "o que vamos fazer",
                "o que iamos fazer",
                "o que íamos fazer",
                "programado",
                "marcado no box",
                "marcado pro box",
                "marcado no pit",
                "serviços do box",
                "servicos do box",
            )
        ):
            return spoken.pit_plan_reply(state)

        if any(w in q for w in ("o que significa sof", "o que significa soft", "o que e sof", "o que é sof")):
            sof_extra = f" Nesta corrida o SOF está em {state.sof}." if state.sof >= 100 else ""
            return f"SOF é a força média de iRating da sala: quanto maior, mais pontos a corrida vale.{sof_extra}"

        asks_rating = any(w in q for w in ("irating", "i-rating", "i hate", "arreio", "rating", "pontos de ir", "ganho de ir"))
        if state.supports("rating") and (asks_rating or _SOF_RE.search(q_norm)):
            parts = []
            if state.sof >= 100:
                parts.append(f"SOF do split em {state.sof}")
            if state.player_irating_delta is not None:
                sign = "ganhando" if state.player_irating_delta >= 0 else "perdendo"
                parts.append(f"em P{state.player_position} você está {sign} cerca de {abs(state.player_irating_delta)} pontos de iRating")
            elif state.player_irating:
                parts.append(f"seu iRating atual é {state.player_irating}")
            return (". ".join(parts) + ".") if parts else "Dados de iRating ainda não disponíveis nesta sessão."

        if any(w in q for w in ("frente", "tras", "trás", "gap", "rival", "advers", "atras", "atrás", "detras", "detrás", "distancia", "distância")):
            ask_ahead = any(w in q for w in ("frente", "adiante"))
            ask_behind = any(w in q for w in ("tras", "trás", "atras", "atrás", "detras", "detrás"))
            return spoken.gap_reply(state, ask_ahead, ask_behind)

        if any(w in q for w in ("freio", "balanco", "balanço")) or re.search(r"\babs\b", q):
            bias = state.diagnostics.brake_bias_pct
            abs_txt = "ABS atuando nas freadas fortes" if state.incidents.brake_abs_active else "frenagem estável sem excesso de ABS"
            if bias is not None:
                return f"Balanço de freio em {spoken.decimal(bias, 1)} por cento, {abs_txt}. Pista a {state.weather.track_temp_c:.0f} graus."
            return f"{abs_txt[0].upper() + abs_txt[1:]}. Pista a {state.weather.track_temp_c:.0f} graus."

        if any(w in q for w in ("estrateg", "estratég", "janela")):
            laps = state.fuel.laps_remaining
            if laps is not None:
                return f"Combustível para {spoken.qty(laps, 'volta', 'voltas')}, stint na volta {stint.stint_laps} com desgaste {stint.wear_level}. Planeje a parada faltando duas voltas de combustível."
            return "Ainda coletando consumo por volta para calcular a janela de pit."

        if any(w in q for w in ("bandeira", "aderencia", "aderência", "estado da pista")):
            flag_map = {
                "green": "verde",
                "yellow": "amarela",
                "yellow_waving": "amarela agitada",
                "caution": "amarela de safety car",
                "blue": "azul",
                "white": "branca",
                "black": "preta",
                "checkered": "quadriculada",
                "red": "vermelha",
                "debris": "detritos",
                "repair": "de reparo obrigatório",
            }
            flags_pt = ", ".join(flag_map.get(f, f) for f in state.active_flags) if state.active_flags else "verde"
            return (
                f"Bandeira {flags_pt}, superfície {state.weather.track_wetness.label_pt.lower()} "
                f"a {state.weather.track_temp_c:.0f} graus e {state.weather.precipitation_pct:.0f} por cento de chuva.{spoken.forecast_sentence(state)}"
            )

        if state.supports("incidents") and any(w in q for w in ("incidente", "offtrack", "off-track", "limite", "penalidade", "dano", "fast repair", "condicao do carro", "condição do carro", "estado do carro")):
            return spoken.incidents_reply(state)

        if any(w in q for w in ("situacao", "situação", "motor", "marcha")):
            pos_txt = f"em P{state.player_position}" if state.player_position > 0 else "em sessão de treino"
            wt = f", água a {state.diagnostics.water_temp_c:.0f} graus" if state.diagnostics.water_temp_c is not None else ""
            ot = f" e óleo a {state.diagnostics.oil_temp_c:.0f} graus" if state.diagnostics.oil_temp_c is not None else ""
            count = state.incidents.my_incident_count
            inc = "1 incidente registrado" if count == 1 else f"{count} incidentes registrados"
            mb = ", e a bandeira de reparo obrigatório está ativa" if "repair" in state.active_flags else ""
            said = f"Carro {pos_txt}, marcha {state.gear} a {int(state.speed_kph)} quilômetros por hora{wt}{ot}."
            return f"{said} {inc[:1].upper()}{inc[1:]}{mb}." if state.supports("incidents") else said

        is_def_question = any(
            w in q
            for w in ("o que significa", "o que e ", "o que é ", "significa ", "conceito de ")
        )
        is_cmd_like = is_def_question or any(
            w in q
            for w in ("desmarc", "desmarqu", "desativ", "limpa", "overlay", "reverte", "revest", "troca", "coloca", "composto")
        )
        if not is_cmd_like and any(w in q for w in ("combust", "fuel", "gasolina", "box", "parar", "pit", "tanque", "autonomia")):
            lvl = state.fuel.level_l
            laps = state.fuel.laps_remaining
            if laps is not None:
                return (
                    f"Você tem {spoken.qty(lvl, 'litro', 'litros')} no tanque, dá para {spoken.qty(laps, 'volta', 'voltas')}. "
                    f"Desgaste estimado do stint está {stint.wear_level} com {spoken.qty(stint.stint_laps, 'volta', 'voltas')}."
                )
            return f"Você tem {spoken.qty(lvl, 'litro', 'litros')} no tanque. Ainda estou calculando a média por volta."

        about_my_time = bool(_MY_TIME_RE.search(q_norm))
        about_weather = bool(
            _TEMPERATURE_RE.search(q_norm) or (_WEATHER_TIME_RE.search(q_norm) and not about_my_time)
        )
        if not is_cmd_like and not about_weather and (about_my_time or _LAP_TIME_RE.search(q_norm)):
            laps = [("última volta", state.timing.last_lap_time_sec), ("melhor volta", state.timing.best_lap_time_sec)]
            known = [f"{label} em {spoken_lap_time(sec)}" for label, sec in laps if sec and sec > 0]
            return join_sentences([", ".join(known) or "Ainda não tenho volta registrada nesta sessão."])

        if not is_cmd_like and (about_weather or any(w in q for w in ("chuva", "clima", "pista", "molhad", "seca"))):
            return (
                f"Pista a {state.weather.track_temp_c:.0f} graus, "
                f"condição {state.weather.track_wetness.label_pt.lower()} com {state.weather.precipitation_pct:.0f} por cento de chuva.{spoken.forecast_sentence(state)}"
            )

        if (any(w in q for w in ("pressao", "pressão", "composto")) or _BAR_RE.search(q_norm)) and not any(w in q for w in ("troca", "coloca", "muda", "overlay")):
            return spoken.pressure_reply(state)

        if not is_cmd_like and any(w in q for w in ("pneu", "stint", "ritmo", "volta", "desgaste", "tempo")):
            best = spoken_lap_time(state.timing.best_lap_time_sec)
            best_txt = f"Melhor volta {best}." if best.startswith("ainda") else f"Melhor volta em {best}."
            return (
                f"Volta {stint.stint_laps} do stint, desgaste {'medido' if stint.measured else 'estimado'} {stint.wear_level}, "
                f"perto de {spoken.percent(stint.estimated_wear_pct)}. {best_txt}"
            )

        if any(
            w in q
            for w in ("resumo", "status", "posicao", "posição", "como estou", "como estamos", "volta", "corrida", "sessao", "sessão")
        ):
            p_row = next((e for e in state.standings if e.is_player), None)
            cls_ids = {e.car_class_id for e in state.standings if e.car_class_id}
            if len(cls_ids) > 1 and p_row and (p_row.class_position or 0) > 0:
                pos_prefix = f"Posição P{p_row.class_position} na classe {p_row.car_class_name}, P{state.player_position} no geral, "
            else:
                pos_prefix = f"Posição P{state.player_position}, " if state.player_position > 0 else "Sessão de treino, "
            fuel_txt = (
                f"combustível para {spoken.qty(state.fuel.laps_remaining, 'volta', 'voltas')}"
                if state.fuel.laps_remaining is not None
                else f"{spoken.qty(state.fuel.level_l, 'litro', 'litros')} no tanque"
            )
            mb = " Atenção: bandeira de reparo obrigatório ativa." if "repair" in state.active_flags else ""
            if not state.supports("incidents"):
                laps, limit = display_range(state)
                if laps is not None and limit == "energy":
                    fuel_txt = f"energia virtual para {spoken.qty(laps, 'volta', 'voltas')}"
                return f"{pos_prefix}volta {state.timing.current_lap} e {fuel_txt}."
            return (
                f"{pos_prefix}volta {state.timing.current_lap}, "
                f"{fuel_txt} e {spoken.qty(state.incidents.my_incident_count, 'incidente', 'incidentes')}.{mb}"
            )

        return spoken.ai_offline(state.game)

    def generate_post_race_debrief(
        self,
        session_data: dict[str, Any],
        profile_data: dict[str, Any] | None = None,
    ) -> str:
        """Gera debriefing pos-corrida objetivo em 4 bullets pt-BR (Gemini ou fallback local deterministico)."""
        kpis = SessionStore.compute_session_kpis(session_data, profile_data)
        game = game_profile(str(session_data.get("game") or IRACING)).id  # sessao antiga nao traz o jogo
        corners = sorted(
            (session_data.get("corner_summary") or []),
            key=lambda c: float(c.get("potential_gain_sec") or 0.0),
            reverse=True,
        )
        top_corners = [
            {
                "curva": f"C{c.get('corner_id')}",
                "ganho_s": round(float(c.get("potential_gain_sec") or 0.0), 3),
                "melhor_s": c.get("best_time_sec"),
                "mediana_s": c.get("median_time_sec"),
                "apex_kph": (c.get("best_apex") or {}).get("apex_kph"),
                "saida_kph": (c.get("best_exit") or {}).get("exit_kph"),
            }
            for c in corners[:3]
        ]

        candidates = self._get_ready_candidates()
        if candidates:
            payload = {
                "car": session_data.get("car"),
                "track": session_data.get("track"),
                "session_type": session_data.get("session_type"),
                "environment": session_data.get("environment"),
                "kpis": without_missing_keys(kpis, game),
                "top_gain_corners": top_corners,
            }
            prompt = (
                f"{debrief_role(game)} fazendo debriefing pós-corrida. "
                "Com base APENAS neste JSON, escreva EXATAMENTE 4 bullets curtos e diretos em Português (pt-BR), "
                "começando com '• ', sem markdown extra nem emojis:\n"
                "1) Ritmo geral e melhor volta\n"
                "2) Consistência (desvio padrão σ)\n"
                "3) Principais curvas onde ganhar tempo\n"
                f"{debrief_fourth_item(game)}\n\n"
                f"{debrief_style_prompt()}\n"
                f"DADOS: {json.dumps(payload, ensure_ascii=False)}"
            )
            fatal_errors: list[str] = []
            non_fatal_seen = False
            tried: dict[AISlot, int] = {}
            while (slot := self._next_slot(candidates, tried)) is not None:
                pid = slot.pid
                spec = PROVIDER_MAP[pid]
                tried[slot] = tried.get(slot, 0) + 1
                with self._client_lock:
                    cfg = dict(self._provider_configs[pid])
                t0 = time.monotonic()
                try:
                    if spec.protocol == "gemini_sdk":
                        self._gemini_call.key = slot.key
                        client = self._get_client()
                        t_cfg = self._build_thinking_config()
                        cfg_kwargs: dict[str, Any] = {"temperature": 0.25, "max_output_tokens": 260}
                        if t_cfg is not None:
                            cfg_kwargs["thinking_config"] = t_cfg
                        _genai_mod, types_mod = _load_gemini_sdk()
                        if types_mod is not None:
                            try:
                                resp = client.models.generate_content(
                                    model=self.model,
                                    contents=prompt,
                                    config=types_mod.GenerateContentConfig(**cfg_kwargs),
                                )
                            except Exception as inner_exc:
                                if t_cfg is not None and "INVALID_ARGUMENT" in str(inner_exc):
                                    cfg_kwargs.pop("thinking_config", None)
                                    resp = client.models.generate_content(
                                        model=self.model,
                                        contents=prompt,
                                        config=types_mod.GenerateContentConfig(**cfg_kwargs),
                                    )
                                else:
                                    raise
                        else:
                            resp = client.models.generate_content(model=self.model, contents=prompt)
                        txt = (getattr(resp, "text", None) or "").strip()
                    else:
                        txt = self._openai_client.chat_completion(
                            provider_id=pid,
                            base_url=str(cfg.get("base_url") or spec.base_url),
                            api_key=slot.key,
                            model=slot.model,
                            system_prompt=f"{debrief_role(game)}. Responda exatamente no formato pedido.",
                            user_prompt=prompt,
                            temperature=0.25,
                            max_tokens=260,
                            json_mode=False,
                        )
                    if not txt:
                        raise RuntimeError(f"{spec.name} retornou resposta vazia.")
                    self._record_provider_success(slot, int((time.monotonic() - t0) * 1000))
                    return txt
                except Exception as exc:
                    kind, friendly = self._record_provider_failure(slot, exc)
                    if kind == "fatal":
                        fatal_errors.append(friendly)
                    else:
                        non_fatal_seen = True
                    logger.warning(
                        "Falha ao gerar debriefing %s (%s). Tentando fallback.", spec.name, self._redact(exc, slot.key)
                    )
            if fatal_errors and not non_fatal_seen:
                with self._client_lock:
                    self._last_api_error = fatal_errors[0]

        pb_s = format_lap_time(kpis["best_lap_sec"])
        avg_s = format_lap_time(kpis["avg_clean_lap_sec"])
        bullets: list[str] = []
        pos_txt = (
            f"P{kpis['final_position']}/{kpis['total_cars']}"
            if kpis["final_position"] > 0 and kpis["total_cars"] > 0
            else "sessão concluída"
        )
        bullets.append(
            f"• Ritmo ({pos_txt}): melhor volta {pb_s} e ritmo médio limpo {avg_s} em {kpis['clean_laps']}/{kpis['total_laps']} voltas válidas."
        )
        sigma = kpis["consistency_sigma_sec"]
        if sigma is not None:
            nivel = "alta" if sigma <= 0.6 else ("moderada" if sigma <= 1.2 else "instável")
            bullets.append(f"• Consistência {nivel}: variação σ de {sigma:.3f}s entre voltas limpas.")
        else:
            bullets.append("• Consistência: ainda há poucas voltas limpas para calcular o desvio padrão σ.")

        if top_corners and top_corners[0]["ganho_s"] > 0.02:
            c_txt = ", ".join(f"{c['curva']} ({c['ganho_s']:.2f}s)" for c in top_corners if c["ganho_s"] > 0.02)
            bullets.append(
                f"• Foco nas curvas: maior potencial em {c_txt} — total estimado de {kpis['potential_gain_total_sec']:.2f}s por volta."
            )
        else:
            bullets.append("• Foco nas curvas: ritmo uniforme nos setores mapeados, sem grande perda isolada.")

        inc = kpis["incidents"]
        p_d = kpis["pressure_delta_sec"]
        if p_d is not None:
            p_txt = f"Online {p_d:+.2f}s vs offline"
        else:
            p_txt = "sem comparação online/offline suficiente ainda"
        if "incidents" not in game_profile(game).capabilities:
            clean, total = kpis["clean_laps"], kpis["total_laps"]
            tip = "Excelente controle de pista." if 0 < total == clean else "Mantenha margem nos limites de pista."
            bullets.append(f"• Gestão & pressão: {clean} de {total} voltas limpas ({p_txt}). {tip}")
            return "\n".join(bullets)
        inc_tip = "Excelente controle de pista." if inc == 0 else ("Mantenha margem nos limites de pista." if inc <= 4 else "Priorize reduzir off-tracks para proteger o Safety Rating.")
        bullets.append(f"• Gestão & pressão: {inc}x incidentes ({p_txt}). {inc_tip}")
        return "\n".join(bullets)
