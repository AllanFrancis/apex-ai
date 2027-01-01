"""Vocabulario das telas: rodas, compostos, unidades e ambientes, como o piloto le.

Espelho de `frontend/src/config/format.ts` (interface/vocabulario-de-piloto); um teste confere a igualdade.
Overlays nativos e paginas do OBS reutilizam estas tabelas em vez de escrever as suas.
Mora fora de `src/ui` porque `src/obs` o importa, e `src/ui/__init__` importa `src/obs` (import circular);
`src/ui/vocabulary.py` o reexporta.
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


def format_signed(value: float | None, digits: int = 0) -> str:
    """Como `format_number`, com "+" quando o valor arredondado e positivo; zero sai sem sinal."""
    text = format_number(value, digits)
    if text == NO_DATA:
        return NO_DATA
    return f"+{text}" if float(text.replace(",", ".")) > 0 else text


def with_unit(text: str, unit: str, glue: str = " ") -> str:
    return NO_DATA if text == NO_DATA else f"{text}{glue}{unit}"


def format_liters(value: float | None) -> str:
    """Combustivel no tanque: "42,5 L"."""
    return with_unit(format_number(value, DIGITS["liters"]), UNITS["liters"]["short"])


def format_liters_signed(value: float | None) -> str:
    """Litros a abastecer: "+12,5 L"."""
    return with_unit(format_signed(value, DIGITS["liters"]), UNITS["liters"]["short"])


def format_fuel_per_lap(value: float | None) -> str:
    """Consumo por volta: "2,35 L"."""
    return with_unit(format_number(value, DIGITS["fuel_per_lap"]), UNITS["liters"]["short"])


def format_laps(value: float | None) -> str:
    """Autonomia: "4,2 v"."""
    return with_unit(format_number(value, DIGITS["laps"]), UNITS["laps"]["short"])


def format_laps_signed(value: float | None) -> str:
    """Margem de combustivel: "+1,3 v"."""
    return with_unit(format_signed(value, DIGITS["laps"]), UNITS["laps"]["short"])


def format_lap_count(value: float | None) -> str:
    """Contagem inteira de voltas (stint): "5 v"."""
    return with_unit(format_number(value, 0), UNITS["laps"]["short"])


def format_lap_number(value: float | None) -> str:
    """Numero da volta: "V12"."""
    if format_number(value, 0) == NO_DATA or value is None:
        return NO_DATA
    return f"{UNITS['lap_number']['short']}{int(value)}"


def format_gap(value: float | None, signed: bool = False) -> str:
    """Gap em segundos, sem unidade: "1,2"; com `signed`, "+1,2" e "-0,8"."""
    return format_signed(value, DIGITS["gap"]) if signed else format_number(value, DIGITS["gap"])


def format_gap_to_leader(value: float | None) -> str:
    """Gap para o lider, sempre atras dele: "+1,2"; sem gap, "--"."""
    text = format_number(value, DIGITS["gap"])
    return f"+{text}" if text != NO_DATA and value is not None and value > 0 else NO_DATA


def format_gap_seconds(value: float | None) -> str:
    """Gap para o carro vizinho, com sinal e unidade: "+1,2 s"."""
    return with_unit(format_signed(value, DIGITS["gap"]), UNITS["seconds"]["short"])


def format_delta(value: float | None) -> str:
    """Delta de volta: "+0,123 s"."""
    return with_unit(format_signed(value, DIGITS["delta"]), UNITS["seconds"]["short"])


def format_whole_seconds(value: float | None) -> str:
    """Segundos inteiros (reparo): "45 s"."""
    return with_unit(format_number(value, 0), UNITS["seconds"]["short"])


def format_percent(value: float | None, digits: int = DIGITS["percent"]) -> str:
    """Porcentagem colada ao numero: "45%"."""
    return with_unit(format_number(value, digits), UNITS["percent"]["short"], "")
