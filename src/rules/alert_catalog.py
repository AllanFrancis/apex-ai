"""Catalogo dos alertas para as telas: grupo, rotulo, quando dispara, exemplo e nivel de falacao.

Fonte unica (alertas/catalogo-unico): a tela React recebe `public_alert_catalog()` pela ponte e a
interface antiga le `ALERT_CATALOG` direto. Regra nova entra aqui e em `DEFAULT_ENABLED_RULES`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from src.audio.alerts import FIXED_ALERTS, AlertPriority, is_critical_phrase
from src.telemetry.game import GAMES, LMU, game_profile

# id -> titulo, na ordem em que as telas mostram
ALERT_GROUPS: dict[str, str] = {
    "combustivel": "Combustível",
    "bandeiras": "Bandeiras",
    "clima": "Clima",
    "rivais": "Rivais",
    "pilotagem": "Pilotagem",
}

PRIORITY_LABELS: dict[AlertPriority, str] = {
    AlertPriority.CRITICAL: "crítica",
    AlertPriority.HIGH: "alta",
    AlertPriority.NORMAL: "normal",
    AlertPriority.LOW: "baixa",
}


@dataclass(frozen=True, slots=True)
class AlertInfo:
    rule_id: str
    group: str
    label: str
    when: str
    example_key: str = ""  # fala de PHRASES tocada pelo botao "Ouvir"; vazio = a propria regra
    example_fields: dict[str, str] = field(default_factory=dict)  # lacunas da fala, com valores de exemplo
    fixed_priority: AlertPriority | None = None  # so para regra que nao esta em FIXED_ALERTS
    needs: str = ""  # capacidade do jogo sem a qual o aviso nao existe (alertas/cada-aviso-no-seu-jogo)
    when_in: dict[str, str] = field(default_factory=dict)  # jogo -> "quando dispara" diferente do geral

    @property
    def phrase_key(self) -> str:
        return self.example_key or self.rule_id

    @property
    def priority(self) -> AlertPriority:
        if self.fixed_priority is not None:
            return self.fixed_priority
        return FIXED_ALERTS[self.rule_id].priority

    def when_for(self, game: str) -> str:
        return self.when_in.get(game, self.when)


def _catalog(*items: AlertInfo) -> dict[str, AlertInfo]:
    return {item.rule_id: item for item in items}


ALERT_CATALOG: dict[str, AlertInfo] = _catalog(
    AlertInfo(
        "fuel_low", "combustivel", "Combustível baixo",
        "Quando o tanque dá para poucas voltas (3 ou menos, de fábrica) e não chega até a bandeirada.",
        example_fields={"voltas": "três voltas"},
    ),
    AlertInfo(
        "fuel_critical", "combustivel", "Combustível crítico",
        "Quando o tanque dá para 1 volta e meia ou menos: é para entrar no box nesta volta.",
    ),
    AlertInfo(
        "energy_low", "combustivel", "Energia virtual baixa",
        "Quando a energia virtual dá para poucas voltas (3 ou menos, de fábrica) e acaba antes do combustível.",
        example_fields={"voltas": "três voltas"},
        needs="virtual_energy",
    ),
    AlertInfo(
        "energy_critical", "combustivel", "Energia virtual crítica",
        "Quando a energia virtual dá para 1 volta e meia ou menos e acaba antes do combustível: box nesta volta.",
        needs="virtual_energy",
    ),
    AlertInfo(
        "yellow_flag", "bandeiras", "Bandeira amarela",
        "Quando a amarela aparece e você está na pista, acima de 25 km/h.",
        when_in={LMU: "Quando há amarela em algum setor e você está na pista, acima de 25 km/h. A geral tem aviso próprio."},
    ),
    AlertInfo(
        "blue_flag", "bandeiras", "Bandeira azul",
        "Quando você recebe a azul (na corrida, só depois da primeira volta). O iRacing também avisa.",
        when_in={LMU: "Quando você recebe a azul (na corrida, só depois da primeira volta)."},
    ),
    AlertInfo(
        "white_flag", "bandeiras", "Última volta",
        "Quando a bandeira branca abre a última volta. O iRacing também avisa.",
        needs="flag.white",
    ),
    AlertInfo(
        "black_flag", "bandeiras", "Bandeira preta",
        "Quando você recebe bandeira preta: há punição a cumprir.",
        needs="flag.black",
    ),
    AlertInfo(
        "full_course_yellow", "bandeiras", "Amarela geral (Full Course Yellow)",
        "Quando a amarela geral começa, quando o box fecha e abre, na última volta dela e na volta da verde.",
        needs="fcy",
    ),
    AlertInfo(
        "penalty_pending", "bandeiras", "Punição a cumprir",
        "Quando aparece uma punição nova para você cumprir.",
        needs="track_limits",
    ),
    AlertInfo(
        "rain_starting", "clima", "Início de chuva",
        "Quando começa a chover ou a pista começa a umedecer.",
    ),
    AlertInfo(
        "track_wet", "clima", "Pista molhada",
        "Quando a pista passa de úmida para molhada.",
    ),
    AlertInfo(
        "track_drying", "clima", "Pista secando",
        "Quando a pista molhada volta a ficar seca ou quase seca.",
    ),
    AlertInfo(
        "rival_ahead_pit", "rivais", "Rival da frente no box",
        "Na corrida, quando o carro logo à sua frente entra nos boxes.",
    ),
    AlertInfo(
        "rival_behind_pit", "rivais", "Rival de trás no box",
        "Na corrida, quando o carro logo atrás de você entra nos boxes.",
    ),
    AlertInfo(
        "incident_warning", "pilotagem", "Aumento de incidentes",
        "Quando o seu contador de incidentes sobe.",
        needs="incidents",
    ),
    AlertInfo(
        "incident_near_limit", "pilotagem", "Perto do limite de incidentes",
        "Quando faltam 3 incidentes ou menos para o limite da sessão.",
        needs="incidents",
    ),
    AlertInfo(
        "track_limits", "pilotagem", "Limites de pista",
        "Quando você passa do limite da pista e falta 1 ponto ou menos para a punição.",
        needs="track_limits",
    ),
    AlertInfo(
        "pit_limiter_off", "pilotagem", "Limitador de box desligado",
        "Quando você anda no pit lane acima do limite sem o limitador ligado.",
        when_in={LMU: "Quando você anda no pit lane sem o limitador ligado."},
    ),
    AlertInfo(
        "rejoin_voice", "pilotagem", "Retorno à pista (Rejoin)",
        "Quando você sai da pista ou roda: avisa se vem carro, quando esperar e quando a pista está livre.",
        example_key="rejoin_hold",
        example_fields={"chegada": "em 2.3 segundos"},
        fixed_priority=AlertPriority.CRITICAL,
    ),
    AlertInfo(
        "abs_heavy", "pilotagem", "ABS em excesso",
        "Quando o ABS atua em boa parte das freadas seguidas.",
    ),
    AlertInfo(
        "best_lap", "pilotagem", "Melhor volta pessoal",
        "Quando você bate a sua melhor volta da sessão.",
    ),
    AlertInfo(
        "corner_coaching", "pilotagem", "Coach de curvas",
        "Depois de uma curva em que você ganhou ou perdeu bastante tempo em relação ao seu padrão.",
        example_key="coach_loss_exit",
        example_fields={"perda": "0.5"},
        fixed_priority=AlertPriority.LOW,
    ),
)


def rule_exists(rule_id: str, game: str) -> bool:
    """alertas/cada-aviso-no-seu-jogo: o jogo tem o que este aviso precisa? Regra desconhecida vale nos dois."""
    info = ALERT_CATALOG.get(rule_id)
    return info is None or not info.needs or info.needs in game_profile(game).capabilities


# --- nivel geral de falacao (alertas/nivel-de-falacao)


@dataclass(frozen=True, slots=True)
class ChatterLevel:
    label: str
    effect: str
    max_priority: AlertPriority  # fala o que tem esta prioridade ou mais urgente (numero menor)
    global_cooldown_factor: float = 1.0
    coach_interval_factor: float = 1.0


DEFAULT_CHATTER = "normal"
MIN_COACH_INTERVAL_SEC = 10.0

CHATTER_LEVELS: dict[str, ChatterLevel] = {
    "pouco": ChatterLevel(
        "Pouco",
        "Só o essencial: combustível e energia, chuva, bandeiras amarela, branca e preta, amarela geral, "
        "limite de incidentes ou de pista, punição, limitador de box e retorno à pista.",
        AlertPriority.HIGH,
    ),
    "normal": ChatterLevel("Normal", "Tudo o que está ligado abaixo.", AlertPriority.LOW),
    "muito": ChatterLevel(
        "Muito",
        "Tudo o que está ligado, com metade do intervalo entre os avisos e dicas de curva mais frequentes.",
        AlertPriority.LOW,
        global_cooldown_factor=0.5,
        coach_interval_factor=0.6,
    ),
}


def normalize_chatter(value: object) -> str:
    """Nivel valido ou o de fabrica: arquivo editado a mao nao derruba o app."""
    return value if isinstance(value, str) and value in CHATTER_LEVELS else DEFAULT_CHATTER


def chatter_speaks(level: str, priority: AlertPriority) -> bool:
    """O nivel deixa falar um aviso desta prioridade? Critico e alto falam em todos."""
    return int(priority) <= int(CHATTER_LEVELS[normalize_chatter(level)].max_priority)


def chatter_global_cooldown(level: str, base_sec: float) -> float:
    return max(0.0, base_sec * CHATTER_LEVELS[normalize_chatter(level)].global_cooldown_factor)


def chatter_coach_interval(level: str, base_sec: float) -> float:
    return max(MIN_COACH_INTERVAL_SEC, base_sec * CHATTER_LEVELS[normalize_chatter(level)].coach_interval_factor)


# alertas/giria-ligada-ao-aviso: os avisos que aceitam giria sao os alertas fixos nao criticos. Ficam de
# fora o Rejoin e o coach de curvas, cuja fala nao e um alerta fixo.
SLANG_ALERT_KEYS: tuple[str, ...] = tuple(
    rule_id for rule_id in ALERT_CATALOG if rule_id in FIXED_ALERTS and not is_critical_phrase(rule_id)
)


# --- o que as telas recebem


def example_phrase(rule_id: str, pick: Callable[[str], str]) -> str:
    """Frase real do catalogo de falas para o botao "Ouvir", com as lacunas preenchidas.

    `pick` sorteia a versao no estilo escolhido (`PHRASE_BOOK.pick`). Regra desconhecida: KeyError.
    """
    info = ALERT_CATALOG[rule_id]
    return pick(info.phrase_key).format(**info.example_fields)


def public_alert_catalog() -> dict[str, Any]:
    """Grupos, regras e niveis de falacao em JSON, na ordem de exibicao."""
    return {
        "groups": [
            {
                "id": group_id,
                "label": group_label,
                "rules": [
                    {
                        "id": info.rule_id,
                        "label": info.label,
                        "when": info.when,
                        "when_in": dict(info.when_in),
                        "games": [gid for gid in GAMES if rule_exists(info.rule_id, gid)],
                        "priority": PRIORITY_LABELS[info.priority],
                        "quiet_on_low_chatter": not chatter_speaks("pouco", info.priority),
                        "slang_ok": info.rule_id in SLANG_ALERT_KEYS,
                    }
                    for info in ALERT_CATALOG.values()
                    if info.group == group_id
                ],
            }
            for group_id, group_label in ALERT_GROUPS.items()
        ],
        "chatter_levels": [
            {"value": level_id, "label": level.label, "effect": level.effect}
            for level_id, level in CHATTER_LEVELS.items()
        ],
        "default_chatter": DEFAULT_CHATTER,
    }


# Secoes e campos do arquivo de padroes que a tela pode restaurar (interface/restaurar-padrao-por-secao).
# Fica de fora o que nao e preferencia da tela: chaves, PIN, atalho, flags de primeiro uso, overlays.
_DEFAULT_FIELDS: dict[str, tuple[str, ...]] = {
    "voice": (
        "enabled", "mode", "stt_provider", "groq_whisper_auto", "wake_words", "mic_device",
        "energy_threshold", "silence_timeout_sec",
    ),
    "audio": (
        "volume", "engineer_style", "engineer_slang", "radio_filter", "output_device", "piper_speed", "edge_rate",
    ),
    "alerts": ("rules", "chatter"),
    "auto_fuel": ("enabled", "safety_margin_laps", "trigger_mode"),
    "companion": ("enabled", "port", "allow_controls"),
    "obs": ("enabled", "port"),
    "ui": ("theme", "font_scale", "minimize_to_tray", "start_minimized_to_tray", "show_discord_card"),
    "ai": ("provider_priority", "providers"),
    "local_api": ("enabled", "port", "write"),  # so o grupo do LMU tem
}


def public_settings_defaults(raw: object) -> dict[str, Any]:
    """Recorte de `settings.default.yaml` que a tela usa no "Restaurar padrão"."""
    source = raw if isinstance(raw, dict) else {}
    out: dict[str, Any] = {}
    for section, fields in _DEFAULT_FIELDS.items():
        values = source.get(section)
        if isinstance(values, dict):
            out[section] = {name: values[name] for name in fields if name in values}
    return out
