"""Vocabulario das telas: rodas, compostos, unidades e ambientes, como o piloto le.

Espelho de `frontend/src/config/format.ts` (interface/vocabulario-de-piloto); um teste confere a igualdade.
Overlays nativos e paginas do OBS reutilizam estas tabelas em vez de escrever as suas.
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

NO_DATA = "--"

# Rodas: a chave e a do `state` (`tires.fl`...)
TIRE_CORNERS: dict[str, dict[str, str]] = {
    "fl": {"short": "DE", "full": "Dianteiro esquerdo"},
    "fr": {"short": "DD", "full": "Dianteiro direito"},
    "rl": {"short": "TE", "full": "Traseiro esquerdo"},
    "rr": {"short": "TD", "full": "Traseiro direito"},
}

# Compostos: "D" e o seco generico da SDK e nao pode se confundir com o macio
TIRE_COMPOUNDS: dict[str, dict[str, str]] = {
    "S": {"short": "S", "full": "Macio"},
    "M": {"short": "M", "full": "Médio"},
    "H": {"short": "H", "full": "Duro"},
    "D": {"short": "SC", "full": "Seco"},
    "W": {"short": "CH", "full": "Chuva"},
}

# "L" e so litro; volta e "v" depois da quantidade e "V" antes do numero da volta
UNITS: dict[str, dict[str, str]] = {
    "liters": {"short": "L", "full": "litros"},
    "laps": {"short": "v", "full": "voltas"},
    "lap_number": {"short": "V", "full": "Volta"},
    "pressure": {"short": "bar", "full": "bar"},
    "temperature": {"short": "°C", "full": "graus Celsius"},
    "speed": {"short": "km/h", "full": "quilômetros por hora"},
    "seconds": {"short": "s", "full": "segundos"},
    "percent": {"short": "%", "full": "por cento"},
}

# Casas decimais de cada grandeza
DIGITS: dict[str, int] = {
    "liters": 1,
    "fuel_per_lap": 2,
    "laps": 1,
    "pressure": 2,
    "temperature": 0,
    "wind": 0,
    "speed": 0,
    "gap": 1,
    "delta": 3,
    "percent": 0,
    "brake_bias": 1,
    "response_time": 1,
}

ENVIRONMENT_LABELS: dict[str, str] = {
    "online_official": "Online oficial",
    "online_unofficial": "Online não oficial",
    "offline": "Offline",
    "mock": "Demonstração",
}

# Rodas como a SDK as chama na programação do box, para traduzir "LF, RR" em "DE, TD"
SDK_WHEELS: dict[str, str] = {"LF": "fl", "RF": "fr", "LR": "rl", "RR": "rr"}

DEMO_MODE_LABEL = "modo demonstração"


def format_number(value: float | None, digits: int = 0) -> str:
    """Numero com virgula decimal; ausente vira "--" e zero nunca sai como "-0"."""
    if value is None or value != value or value in (float("inf"), float("-inf")):
        return NO_DATA
    # Empate exato se afasta do zero, como o `toFixed` da tela (4,25 com 1 casa e "4,3"; -4,25 e "-4,3")
    fixed = str(Decimal(float(value)).quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP))
    if float(fixed) == 0:
        fixed = fixed.replace("-", "")
    return fixed.replace(".", ",")
