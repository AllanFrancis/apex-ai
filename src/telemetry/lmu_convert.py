"""Do que o Le Mans Ultimate publica para as unidades e a numeracao do Apex (telemetria/lmu-conversoes).

Funcoes puras, uma por duvida: se a conferencia com o jogo aberto mostrar outra unidade ou outro eixo, muda so aqui.
Os numeros de superficie, umidade, estado de sessao e bandeiras sao os do irsdk, que o resto do app ja usa.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import math
import re
from typing import Any
import zlib

from src.telemetry.state import TrackSurface, TrackWetness

KELVIN = 273.15
NO_LAP_LIMIT = 10_000  # o jogo manda o maior inteiro quando a corrida e so por tempo

OFF_TRACK_MARGIN_M = 1.0
SIDE_MAX_LONG_M = 5.0
SIDE_MIN_LAT_M = 1.0
SIDE_MAX_LAT_M = 5.5

# Fases de `mGamePhase`
PHASE_GREEN = 5
PHASE_FULL_COURSE_YELLOW = 6
PHASE_STOPPED = 7
PHASE_OVER = 8
PHASE_PAUSED = 9

FLAG_CHECKERED = 0x0001
FLAG_GREEN = 0x0004
FLAG_YELLOW = 0x0008
FLAG_RED = 0x0010
FLAG_BLUE = 0x0020
FLAG_CAUTION = 0x4000

COMPOUNDS = {0: "S", 1: "M", 2: "H", 3: "W"}

_FCY_STATES = {
    1: "pending",
    2: "pits_closed",
    3: "pit_lead_lap",
    4: "pits_open",
    5: "last_lap",
    6: "resume",
    7: "race_halt",
}

# (trecho do nome da classe, nome na tela, cor)
_CLASSES = (
    ("hyper", "Hypercar", "#e5383b"),
    ("lmp2", "LMP2", "#3a86ff"),
    ("lmp3", "LMP3", "#9d4edd"),
    ("gte", "LMGTE", "#ff9f1c"),
    ("gt3", "LMGT3", "#2dc653"),
)

_SKIES = {
    0: "Céu limpo",
    1: "Poucas nuvens",
    2: "Parcialmente nublado",
    3: "Nublado",
    4: "Encoberto",
    5: "Garoa",
    6: "Chuva leve",
    7: "Chuva leve",
    8: "Chuva",
    9: "Chuva forte",
    10: "Tempestade",
}
_RUBBER = {0: "Pista verde", 1: "Borracha baixa", 2: "Borracha média", 3: "Borracha alta", 4: "Borracha saturada"}


def text(raw: bytes) -> str:
    """Texto de um campo de tamanho fixo; o jogo escreve em UTF-8 (suposto), com volta para a pagina do Windows."""
    data = raw.split(b"\0", 1)[0]
    try:
        return data.decode("utf-8").strip()
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace").strip()


def kelvin_to_c(value: float) -> float | None:
    """Temperatura de pneu e de freio; zero e sem leitura."""
    return round(value - KELVIN, 1) if math.isfinite(value) and value > 1.0 else None


def fraction_to_pct(value: float) -> float | None:
    """Fracao de 0 a 1 em porcentagem: `mWear` (1 = pneu novo), `mVirtualEnergy`, bateria."""
    return round(max(0.0, min(1.0, value)) * 100.0, 2) if math.isfinite(value) else None


def positive(value: float) -> float | None:
    """Tempo de volta: zero ou negativo e sem tempo."""
    return float(value) if math.isfinite(value) and value > 0.0 else None


def session_type(session: int) -> str:
    """Nome com que o resto do app ja reconhece cada sessao (o do iRacing)."""
    if session >= 10:
        return "Race"
    if session == 9:
        return "Warmup"
    if session >= 5:
        return "Open Qualify"
    return "Practice" if session >= 1 else "Offline Testing"


def session_environment(game_mode: int) -> str:
    """Cliente de um servidor e online; o LMU nao diz se a corrida e oficial."""
    return "online_unofficial" if game_mode == 2 else "offline"


def session_state(phase: int, previous: int, race_won: bool) -> int:
    """`irsdk_SessionState`: 1 no carro, 2 aquecendo, 3 apresentacao, 4 valendo, 5 bandeirada."""
    if phase == PHASE_PAUSED:
        return previous
    if phase == PHASE_OVER or (race_won and phase >= PHASE_GREEN):
        return 5
    if phase >= PHASE_GREEN:
        return 4
    return {0: 1, 1: 2, 2: 2}.get(phase, 3)


def session_flags(phase: int, state: int, sector_flags: list[int], primary_flag: int, previous: int = 0) -> int:
    """Bits de `irsdk_Flags`. Cada setor manda 1 com amarela local e 11 quando limpo. A pausa guarda os de antes."""
    if phase == PHASE_PAUSED:
        return previous
    bits = 0
    if state == 5:
        bits |= FLAG_CHECKERED
    elif phase == PHASE_GREEN:
        bits |= FLAG_GREEN
    if phase == PHASE_FULL_COURSE_YELLOW:
        bits |= FLAG_CAUTION
    elif 1 in sector_flags:
        bits = (bits & ~FLAG_GREEN) | FLAG_YELLOW
    if phase == PHASE_STOPPED:
        bits |= FLAG_RED
    if primary_flag == 6:
        bits |= FLAG_BLUE
    return bits


def fcy_state(phase: int, yellow_state: int, previous: str = "none") -> str:
    """Estado da amarela geral: `none`, `active` (sem detalhe) ou a etapa dela. A pausa guarda o de antes."""
    if phase == PHASE_PAUSED:
        return previous
    return _FCY_STATES.get(yellow_state) or ("active" if phase == PHASE_FULL_COURSE_YELLOW else "none")


def signed_byte(raw: bytes | int) -> int:
    """`mYellowFlagState` e um `char` com sinal."""
    return int.from_bytes(raw, "little", signed=True) if isinstance(raw, bytes) else int(raw)


def laps_remaining(max_laps: int, leader_laps: int) -> int | None:
    return max(0, max_laps - leader_laps) if 0 < max_laps < NO_LAP_LIMIT else None


def time_remaining(end_et: float, current_et: float) -> float | None:
    return max(0.0, end_et - current_et) if math.isfinite(end_et) and 0.0 < end_et < 604_800.0 else None


def wetness(avg: float) -> TrackWetness:
    """Umidade media do tracado, de 0 a 1, nas faixas do app (limites supostos)."""
    if not math.isfinite(avg):
        return TrackWetness.UNKNOWN
    for limit, level in (
        (0.01, TrackWetness.DRY),
        (0.05, TrackWetness.MOSTLY_DRY),
        (0.15, TrackWetness.VERY_LIGHTLY_WET),
        (0.30, TrackWetness.LIGHTLY_WET),
        (0.50, TrackWetness.MODERATELY_WET),
        (0.75, TrackWetness.VERY_WET),
    ):
        if avg < limit:
            return level
    return TrackWetness.EXTREMELY_WET


def wind(vector: Any) -> tuple[float | None, float | None]:
    """(km/h, de onde vem em graus). Parado em zero e sem leitura: o jogo costuma mandar zero sempre."""
    speed = math.hypot(vector.x, vector.z)
    if not math.isfinite(speed) or speed < 0.01:
        return None, None
    return round(speed * 3.6, 1), round(math.degrees(math.atan2(-vector.x, -vector.z)) % 360.0, 1)


def skies(code: int) -> str | None:
    return _SKIES.get(code)


def rubber(code: int) -> str | None:
    return _RUBBER.get(code)


@lru_cache(maxsize=256)
def car_number(vehicle_name: str) -> str:
    """Numero no nome da inscricao ("Equipe 2025 #91:WEC"); nao ha campo proprio (suposto)."""
    found = re.search(r"#\s*(\d{1,3})", vehicle_name)
    return found.group(1) if found else ""


@dataclass(frozen=True, slots=True)
class CarClass:
    id: int
    name: str
    color: str
    is_pace_car: bool = False


@lru_cache(maxsize=64)
def car_class(raw_name: str) -> CarClass:
    """Classe de um carro pelo nome dela na pontuacao, com um numero que nao muda entre leituras."""
    compact = re.sub(r"[^a-z0-9]", "", raw_name.lower())
    if "pace" in compact or "safety" in compact:
        return CarClass(-1, raw_name, "#ffffff", is_pace_car=True)
    for key, name, color in _CLASSES:
        if key in compact:
            return CarClass(zlib.crc32(name.encode()) & 0x7FFFFFFF, name, color)
    return CarClass((zlib.crc32(compact.encode()) & 0x7FFFFFFF) or 1, raw_name or "Classe", "#ffffff")


def track_surface(
    *, in_garage: bool, in_pits: bool, stopped_in_pit: bool, path_lateral: float, track_edge: float
) -> TrackSurface:
    if in_garage or (in_pits and stopped_in_pit):
        return TrackSurface.IN_PIT_STALL
    if in_pits:
        return TrackSurface.APPROACHING_PITS
    edge = abs(track_edge)
    if edge > 0.0 and abs(path_lateral) > edge + OFF_TRACK_MARGIN_M:
        return TrackSurface.OFF_TRACK
    return TrackSurface.ON_TRACK


# Eixos do jogo. Mundo: y para cima, e visto de cima x vai para a direita e z para o alto da folha.
# Carro: x para a esquerda, y para o teto, z para tras. As linhas de `mOri` levam do carro para o mundo.


def body_velocity(local_vel: Any) -> tuple[float, float]:
    """(para a frente, para a esquerda) em m/s, como o `VelocityX`/`VelocityY` do irsdk."""
    return -float(local_vel.z), float(local_vel.x)


def heading_rad(ori: Any) -> float:
    """Rumo anti-horario visto de cima, como o `Yaw` do irsdk."""
    return math.atan2(-ori[2].z, -ori[0].z)


def offset_from(pos: Any, ori: Any, other_pos: Any) -> tuple[float, float]:
    """(metros a frente, metros a esquerda) do outro carro, no referencial deste."""
    dx, dy, dz = other_pos.x - pos.x, other_pos.y - pos.y, other_pos.z - pos.z
    left = ori[0].x * dx + ori[1].x * dy + ori[2].x * dz
    back = ori[0].z * dx + ori[1].z * dy + ori[2].z * dz
    return -back, left


def cars_alongside(offsets: list[tuple[float, float]]) -> int:
    """`irsdk_CarLeftRight`: 1 livre, 2 esquerda, 3 direita, 4 os dois, 5 dois a esquerda, 6 dois a direita."""
    near = [lat for ahead, lat in offsets if abs(ahead) <= SIDE_MAX_LONG_M and SIDE_MIN_LAT_M <= abs(lat) <= SIDE_MAX_LAT_M]
    left = sum(1 for lat in near if lat > 0)
    right = len(near) - left
    if left and right:
        return 4
    if left:
        return 5 if left > 1 else 2
    if right:
        return 6 if right > 1 else 3
    return 1


def steering_rad(raw: float, wheel_range_deg: float) -> float:
    """Volante de -1 (esquerda) a 1 (direita) em radianos, positivo para a esquerda como no irsdk."""
    full = wheel_range_deg if 90.0 <= wheel_range_deg <= 1440.0 else 540.0
    return -raw * math.radians(full) / 2.0
