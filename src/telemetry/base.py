from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import Any

from src.telemetry.game import IRACING, game_profile
from src.telemetry.state import RaceState


class TelemetryClient(ABC):
    """Interface comum para leitura de telemetria: um leitor por jogo, real ou simulado."""

    game: str = IRACING  # jogo que este leitor le ou simula

    # (carro, pista, ambiente) -> consumo medio salvo; ligado pelo app ao SessionStore
    fuel_history_lookup: Callable[[str, str, str], float | None] | None = None

    @property
    def raw_sdk(self) -> Any:
        """Canal de comandos do jogo para o PitController; None quando o leitor nao tem."""
        return None

    def supports(self, capability: str) -> bool:
        return capability in game_profile(self.game).capabilities

    @property
    @abstractmethod
    def is_connected(self) -> bool:
        """Indica se a fonte de telemetria esta ativa e conectada."""

    @abstractmethod
    def connect(self) -> bool:
        """Tenta iniciar a conexao com a fonte de telemetria."""

    @abstractmethod
    def disconnect(self) -> None:
        """Encerra a conexao de forma limpa."""

    @abstractmethod
    def read_state(self) -> RaceState:
        """Le o snapshot mais recente de telemetria e retorna um RaceState."""
