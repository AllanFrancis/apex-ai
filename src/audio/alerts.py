from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import IntEnum
import random


class AlertPriority(IntEnum):
    """Prioridade na fila de radio (menor numero = maior prioridade)."""

    CRITICAL = 0  # Combustivel critico, aviso de box imediato
    HIGH = 1      # Combustivel baixo, chuva, limite de incidentes, confirmacao de pit
    NORMAL = 2    # Rival nos boxes, resposta sob demanda da IA
    LOW = 3       # Melhor volta pessoal, dicas de ritmo/ABS


@dataclass(frozen=True, slots=True)
class FixedAlert:
    alert_id: str
    text: str
    priority: AlertPriority
    cooldown_sec: float = 20.0
    category: str = "general"
    one_shot: bool = False  # a regra nao dispara de novo: interromper a fala adia o aviso em vez de descarta-lo


FIXED_ALERTS: dict[str, FixedAlert] = {
    "fuel_low": FixedAlert(
        alert_id="fuel_low",
        text="Atenção, combustível baixo.",
        priority=AlertPriority.HIGH,
        cooldown_sec=45.0,
        category="fuel",
        one_shot=True,
    ),
    "fuel_critical": FixedAlert(
        alert_id="fuel_critical",
        text="Combustível crítico! Box nesta volta.",
        priority=AlertPriority.CRITICAL,
        cooldown_sec=25.0,
        category="fuel",
    ),
    "best_lap": FixedAlert(
        alert_id="best_lap",
        text="Melhor volta pessoal! Excelente ritmo.",
        priority=AlertPriority.LOW,
        cooldown_sec=30.0,
        category="pace",
    ),
    "incident_warning": FixedAlert(
        alert_id="incident_warning",
        text="Mais um incidente registrado. Mantenha o carro limpo.",
        priority=AlertPriority.NORMAL,
        cooldown_sec=20.0,
        category="incidents",
    ),
    "incident_near_limit": FixedAlert(
        alert_id="incident_near_limit",
        text="Atenção, você está perto do limite de incidentes. Evite off-tracks.",
        priority=AlertPriority.CRITICAL,
        cooldown_sec=45.0,
        category="incidents",
    ),
    "rain_starting": FixedAlert(
        alert_id="rain_starting",
        text="Começando a garoar na pista. Atenção à aderência.",
        priority=AlertPriority.HIGH,
        cooldown_sec=60.0,
        category="weather",
        one_shot=True,
    ),
    "track_wet": FixedAlert(
        alert_id="track_wet",
        text="Pista ficando molhada. Avalie troca para pneus de chuva.",
        priority=AlertPriority.HIGH,
        cooldown_sec=60.0,
        category="weather",
        one_shot=True,
    ),
    "track_drying": FixedAlert(
        alert_id="track_drying",
        text="Pista secando. Fique atento ao momento de voltar para slicks.",
        priority=AlertPriority.NORMAL,
        cooldown_sec=60.0,
        category="weather",
        one_shot=True,
    ),
    "rival_ahead_pit": FixedAlert(
        alert_id="rival_ahead_pit",
        text="Carro da frente entrou nos boxes. Ar limpo, acelera!",
        priority=AlertPriority.NORMAL,
        cooldown_sec=45.0,
        category="rivals",
    ),
    "rival_behind_pit": FixedAlert(
        alert_id="rival_behind_pit",
        text="Carro de trás entrou nos boxes.",
        priority=AlertPriority.LOW,
        cooldown_sec=45.0,
        category="rivals",
    ),
    "pit_confirmed": FixedAlert(
        alert_id="pit_confirmed",
        text="Configuração de box confirmada.",
        priority=AlertPriority.HIGH,
        cooldown_sec=5.0,
        category="pit",
    ),
    "pit_cleared": FixedAlert(
        alert_id="pit_cleared",
        text="Serviços de box limpos.",
        priority=AlertPriority.HIGH,
        cooldown_sec=5.0,
        category="pit",
    ),
    "abs_heavy": FixedAlert(
        alert_id="abs_heavy",
        text="ABS atuando forte nas freadas. Cuide dos pneus dianteiros.",
        priority=AlertPriority.LOW,
        cooldown_sec=45.0,
        category="pace",
    ),
    "yellow_flag": FixedAlert(
        alert_id="yellow_flag",
        text="Bandeira amarela à frente. Atenção na pista.",
        priority=AlertPriority.HIGH,
        cooldown_sec=20.0,
        category="flags",
        one_shot=True,
    ),
    "blue_flag": FixedAlert(
        alert_id="blue_flag",
        text="Bandeira azul. Carro mais rápido se aproximando.",
        priority=AlertPriority.NORMAL,
        cooldown_sec=25.0,
        category="flags",
    ),
    "white_flag": FixedAlert(
        alert_id="white_flag",
        text="Última volta! Mantenha o foco até a bandeirada.",
        priority=AlertPriority.HIGH,
        cooldown_sec=120.0,
        category="flags",
        one_shot=True,
    ),
    "black_flag": FixedAlert(
        alert_id="black_flag",
        text="Atenção, bandeira preta recebida! Verifique a penalidade.",
        priority=AlertPriority.CRITICAL,
        cooldown_sec=30.0,
        category="flags",
    ),
    "pit_limiter_off": FixedAlert(
        alert_id="pit_limiter_off",
        text="Atenção! Limitador de box desligado, reduza a velocidade!",
        priority=AlertPriority.CRITICAL,
        cooldown_sec=12.0,
        category="pit",
    ),
}


STYLE_SERIOUS = "serio"
STYLE_PARTNER = "parceiro"
DEFAULT_STYLE = STYLE_PARTNER

# Palavra-chave que abre toda versao sorteada de um alerta critico, e o tamanho maximo dela.
# O estilo "serio" fica de fora: guarda a frase unica de antes.
CRITICAL_KEYWORDS: dict[str, tuple[str, ...]] = {
    "fuel_critical": ("Box", "Tanque", "Combustível"),
    "incident_near_limit": ("Incidentes", "Limite"),
    "black_flag": ("Bandeira preta",),
    "pit_limiter_off": ("Limitador",),
    "rejoin_hold": ("Aguarde", "Segura", "Espera"),
}
CRITICAL_MAX_WORDS = 8

# fala -> estilo -> versoes. Nos alertas de FIXED_ALERTS o estilo "serio" e o `text` do catalogo;
# aqui ele so aparece nas falas com lacuna ({voltas}, {chegada}, {ganho}, {saida}, {perda}).
# Estilo novo entra como mais uma chave em cada fala, sem mexer em quem sorteia.
PHRASES: dict[str, dict[str, tuple[str, ...]]] = {
    "fuel_low": {
        STYLE_SERIOUS: ("Atenção, combustível baixo. Menos de {voltas}.",),
        STYLE_PARTNER: (
            "Combustível baixo. Dá pra menos de {voltas}.",
            "Tanque baixando. Menos de {voltas} de combustível.",
            "Fica ligado no combustível: menos de {voltas}.",
        ),
    },
    "fuel_critical": {
        STYLE_PARTNER: (
            "Tanque no osso! Box nesta volta.",
            "Box, box! Combustível no fim.",
            "Box nesta volta! Tanque secando.",
            "Combustível crítico! Box agora.",
        ),
    },
    "best_lap": {
        STYLE_PARTNER: (
            "Voltaça! Melhor volta sua.",
            "Aí sim, tá voando!",
            "Melhor volta pessoal! Ritmo bonito.",
            "Boa! Baixou o seu melhor tempo.",
        ),
    },
    "incident_warning": {
        STYLE_PARTNER: (
            "Mais um incidente. Segura a onda aí.",
            "Mais um incidente na conta. Carro limpo agora.",
            "Opa, mais um incidente. Vamos com calma.",
        ),
    },
    "incident_near_limit": {
        STYLE_PARTNER: (
            "Incidentes quase no limite! Segura na pista.",
            "Incidentes! Tá perto do limite, cuidado.",
            "Limite de incidentes chegando! Pista limpa agora.",
        ),
    },
    "rain_starting": {
        STYLE_PARTNER: (
            "Começou a garoar. Olho na aderência.",
            "Tá pingando na pista. Cuidado com a aderência.",
            "Garoa chegando. Vai sentindo a aderência.",
        ),
    },
    "track_wet": {
        STYLE_PARTNER: (
            "Pista molhando. Pensa no pneu de chuva.",
            "A pista tá ficando molhada. Vale pensar em pneu de chuva.",
            "Molhou a pista. Avalia o pneu de chuva.",
        ),
    },
    "track_drying": {
        STYLE_PARTNER: (
            "Pista secando. Fica de olho na hora do slick.",
            "Tá secando. Daqui a pouco é hora de slick.",
            "A pista tá secando. Vai pensando no slick.",
        ),
    },
    "rival_ahead_pit": {
        STYLE_PARTNER: (
            "O da frente foi pro box. Pista limpa, senta a bota!",
            "Carro da frente entrou no box. Ar limpo, acelera!",
            "O da frente parou. Aproveita a pista livre!",
        ),
    },
    "rival_behind_pit": {
        STYLE_PARTNER: (
            "O de trás foi pro box.",
            "Carro de trás entrou no box.",
            "O de trás parou no box.",
        ),
    },
    "pit_confirmed": {
        STYLE_PARTNER: (
            "Box configurado.",
            "Fechado, box no jeito.",
            "Box ajustado.",
            "Beleza, box confirmado.",
        ),
    },
    "pit_cleared": {
        STYLE_PARTNER: (
            "Box limpo, nada marcado.",
            "Limpei os serviços do box.",
            "Pronto, box zerado.",
        ),
    },
    "abs_heavy": {
        STYLE_PARTNER: (
            "ABS trabalhando muito na freada. Poupa os pneus da frente.",
            "Tá entrando forte no ABS. Alivia um pouco a freada.",
            "Muito ABS nas freadas. Cuida dos dianteiros.",
        ),
    },
    "yellow_flag": {
        STYLE_PARTNER: (
            "Bandeira amarela à frente. Fica esperto.",
            "Amarela à frente. Atenção na pista.",
            "Bandeira amarela. Olho aberto aí na frente.",
        ),
    },
    "blue_flag": {
        STYLE_PARTNER: (
            "Bandeira azul. Vem carro mais rápido.",
            "Azul pra você. Carro mais rápido chegando.",
            "Bandeira azul. Tem carro rápido encostando.",
        ),
    },
    "white_flag": {
        STYLE_PARTNER: (
            "Última volta! Traz esse carro pra casa.",
            "Última volta! Foco até a bandeirada.",
            "Última volta! Capricha que tá acabando.",
        ),
    },
    "black_flag": {
        STYLE_PARTNER: (
            "Bandeira preta! Confere a penalidade.",
            "Bandeira preta pra você! Olha a penalidade.",
            "Bandeira preta! Veja a punição.",
        ),
    },
    "pit_limiter_off": {
        STYLE_PARTNER: (
            "Limitador! Tira o pé!",
            "Limitador desligado! Reduz!",
            "Limitador! Olha a velocidade do box!",
        ),
    },
    "rejoin_hold": {
        STYLE_SERIOUS: ("Aguarde! Tráfego chegando {chegada}. Segure fora da pista.",),
        STYLE_PARTNER: (
            "Aguarde! Tráfego chegando {chegada}.",
            "Segura aí! Vem carro {chegada}.",
            "Espera! Carro chegando {chegada}.",
        ),
    },
    "rejoin_caution": {
        STYLE_SERIOUS: ("Atenção ao retornar, carro chegando {chegada}.",),
        STYLE_PARTNER: (
            "Atenção na volta pra pista, carro chegando {chegada}.",
            "Cuidado ao voltar, vem carro {chegada}.",
            "Volta com atenção, tem carro {chegada}.",
        ),
    },
    "rejoin_clear": {
        STYLE_SERIOUS: ("Pista livre, pode retornar com segurança.",),
        STYLE_PARTNER: (
            "Pista livre, pode voltar.",
            "Limpou, pode voltar pra pista.",
            "Pista livre. Volta tranquilo.",
        ),
    },
    "coach_gain_exit": {
        STYLE_SERIOUS: ("Ótima passagem nessa curva! Ganhou {ganho} segundos saindo a {saida} por hora.",),
        STYLE_PARTNER: (
            "Que curva! Ganhou {ganho} segundos saindo a {saida} por hora.",
            "Mandou bem nessa curva! {ganho} segundos mais rápido, saindo a {saida} por hora.",
            "Aí sim! Ganhou {ganho} segundos nessa curva, saída a {saida} por hora.",
        ),
    },
    "coach_gain": {
        STYLE_SERIOUS: ("Boa passagem nessa curva! {ganho} segundos mais rápido que o seu padrão.",),
        STYLE_PARTNER: (
            "Boa curva! {ganho} segundos melhor que o seu padrão.",
            "Mandou bem! Ganhou {ganho} segundos nessa curva.",
            "Curva redonda! {ganho} segundos abaixo do seu padrão.",
        ),
    },
    "coach_loss_abs": {
        STYLE_SERIOUS: ("Nessa última curva perdeu {perda} segundos, entrou forte no ABS na freada.",),
        STYLE_PARTNER: (
            "Perdeu {perda} segundos nessa curva, pegou muito ABS na freada.",
            "Foram {perda} segundos nessa curva. Entrou forte no ABS.",
            "Nessa curva ficaram {perda} segundos, freada com muito ABS.",
        ),
    },
    "coach_loss_apex": {
        STYLE_SERIOUS: ("Nessa última curva perdeu {perda} segundos no apex, dá para carregar mais velocidade.",),
        STYLE_PARTNER: (
            "Perdeu {perda} segundos no apex, dá pra levar mais velocidade.",
            "Foram {perda} segundos no apex dessa curva. Cabe mais velocidade.",
            "Nessa curva ficaram {perda} segundos no apex, pode carregar mais.",
        ),
    },
    "coach_loss_exit": {
        STYLE_SERIOUS: ("Nessa última curva perdeu {perda} segundos na saída, atrase menos o acelerador.",),
        STYLE_PARTNER: (
            "Perdeu {perda} segundos na saída, pisa mais cedo.",
            "Foram {perda} segundos na saída dessa curva. Acelera antes.",
            "Nessa curva ficaram {perda} segundos na saída, dá pra acelerar mais cedo.",
        ),
    },
    "coach_loss": {
        STYLE_SERIOUS: ("Nessa última curva saiu do seu padrão, perdeu {perda} segundos.",),
        STYLE_PARTNER: (
            "Perdeu {perda} segundos nessa curva, fugiu do seu padrão.",
            "Foram {perda} segundos nessa última curva. Bola pra frente.",
            "Nessa curva ficaram {perda} segundos fora do seu padrão.",
        ),
    },
}


def phrase_versions(key: str, style: str = DEFAULT_STYLE) -> tuple[str, ...]:
    """Versoes de uma fala no estilo pedido; sem elas, as do parceiro e, por fim, a do serio."""
    by_style = PHRASES.get(key, {})
    wanted = (STYLE_SERIOUS,) if style == STYLE_SERIOUS else (style, STYLE_PARTNER, STYLE_SERIOUS)
    for candidate in wanted:
        if by_style.get(candidate):
            return by_style[candidate]
    if key in FIXED_ALERTS:
        return (FIXED_ALERTS[key].text,)
    raise KeyError(f"Fala desconhecida: {key}")


class PhraseBook:
    """Sorteia a versao de cada fala sem repetir a ultima que foi marcada como dita."""

    def __init__(self, style: str = DEFAULT_STYLE, rng: random.Random | None = None) -> None:
        self.style = style
        self._rng = rng or random.Random()
        self._last: dict[str, str] = {}

    def pick(self, key: str) -> str:
        versions = phrase_versions(key, self.style)
        fresh = [v for v in versions if v != self._last.get(key)]
        return self._rng.choice(fresh or list(versions))

    def mark(self, key: str, version: str) -> None:
        self._last[key] = version

    def say(self, key: str, enqueue: Callable[[str], bool], **fields: str) -> str:
        """Sorteia, preenche as lacunas e entrega a `enqueue`; so marca como dita se a fila aceitou."""
        version = self.pick(key)
        text = version.format(**fields)
        if enqueue(text):
            self.mark(key, version)
        return text


PHRASE_BOOK = PhraseBook()
