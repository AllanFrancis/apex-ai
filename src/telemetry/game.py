"""O jogo ativo: quais jogos o app conhece, o que cada um oferece e como se escolhe um.

Nao confundir com a fonte (simulador de verdade ou simulado), que e outra informacao: `RaceState.simulated`.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from src.telemetry.named_mapping import process_is_running, read_named_mapping

IRACING = "iracing"
LMU = "lmu"
AUTO = "auto"

_IRSDK_MAPPING = "Local\\IRSDKMemMapFileName"
LMU_EXE = "Le Mans Ultimate.exe"


@dataclass(frozen=True, slots=True)
class GameProfile:
    id: str
    name: str
    capabilities: frozenset[str]
    has_reader: bool = True  # sem leitor, o jogo nao e detectado nem oferecido ao piloto


# Tabela unica do que cada jogo tem. Quem mostra, fala ou comanda algo que nao existe nos dois consulta aqui.
GAMES: dict[str, GameProfile] = {
    IRACING: GameProfile(
        id=IRACING,
        name="iRacing",
        capabilities=frozenset({
            "pit.commands",  # combustivel, pneus e limpar, pela SDK
            "pit.windshield",
            "pit.fast_repair",
            "pit.chat",
            "pit.plan",  # o servico marcado no jogo pode ser lido
            "pit.speed_limit",
            "pit.repair_time",
            "rating",  # iRating, ganho de iRating, licenca e SOF
            "country",  # pais do piloto, para a bandeira
            "incidents",
            "towing",
            "repair_flag",
            "flag.white",
            "flag.black",
            "official_sessions",
            "delta_optimal",
        }),
    ),
    LMU: GameProfile(
        id=LMU,
        name="Le Mans Ultimate",
        capabilities=frozenset({
            "virtual_energy",
            "live_tires",  # composto, desgaste e temperatura por roda, na pista
            "fcy",
            "track_limits",
            "driver_swap",
            "damage",
        }),
    ),
}


def game_profile(game: str) -> GameProfile:
    return GAMES.get(game) or GAMES[IRACING]


def game_name(game: str) -> str:
    return game_profile(game).name


def available_games() -> list[GameProfile]:
    return [g for g in GAMES.values() if g.has_reader]


def normalize_choice(choice: object) -> str:
    """A preferencia do piloto: um jogo com leitor ou `auto` (qualquer outra coisa vale `auto`)."""
    return choice if isinstance(choice, str) and choice in {g.id for g in available_games()} else AUTO


def iracing_is_open() -> bool:
    """O iRacing publicou a memoria da SDK e ela se diz conectada (bit 0 de `status`, no cabecalho)."""
    header = read_named_mapping(_IRSDK_MAPPING, 8)
    return header is not None and bool(int.from_bytes(header[4:8], "little") & 1)


def lmu_is_open() -> bool:
    """Pelo processo, e nao pela memoria: sem "Enable Plugins" ela nao existe, e outro programa pode segura-la aberta."""
    return process_is_running(LMU_EXE)


GAME_PROBES: dict[str, Callable[[], bool]] = {IRACING: iracing_is_open, LMU: lmu_is_open}


@dataclass(frozen=True, slots=True)
class GameDecision:
    game: str
    both_open: bool = False


class GameSelector:
    """Decide o jogo ativo. Nao troca nada: quem chama so o consulta com o app desconectado."""

    def __init__(
        self, choice: object = AUTO, last_used: object = None, probes: Mapping[str, Callable[[], bool]] | None = None
    ) -> None:
        self.choice = normalize_choice(choice)
        self.last_used = last_used if isinstance(last_used, str) and last_used in GAMES else IRACING
        self._probes = GAME_PROBES if probes is None else probes

    def decide(self) -> GameDecision:
        ids = [g.id for g in available_games()]
        if self.choice in ids:
            return GameDecision(self.choice)
        if len(ids) == 1:
            return GameDecision(ids[0])
        open_now = [gid for gid in ids if gid in self._probes and self._probes[gid]()]
        if len(open_now) == 1:
            return GameDecision(open_now[0])
        fallback = self.last_used if self.last_used in ids else IRACING
        return GameDecision(str(fallback), both_open=len(open_now) > 1)
