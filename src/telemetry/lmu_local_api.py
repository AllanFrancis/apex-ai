"""API HTTP local do Le Mans Ultimate: a lista fechada do que o app le, e as travas da leitura.

telemetria/lmu-api-local: so 127.0.0.1, so GET, so `PATHS`, uma consulta por segundo. A conta do piloto depende disto:
endereco novo so entra depois da conferencia de trafego com o jogo aberto.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
import http.client
import json
import logging
import math
import re
import threading
import time
from types import MappingProxyType
from typing import Any

from src.telemetry.state import ForecastPoint, PitMenuPlan

logger = logging.getLogger(__name__)

DEFAULT_PORT = 6397
PATHS: Mapping[str, str] = MappingProxyType({
    "plan": "/rest/garage/PitMenu/receivePitMenu",
    "stop": "/rest/strategy/pitstop-estimate",
    "usage": "/rest/strategy/usage",
    "weather": "/rest/sessions/weather",
})
PERIOD_SEC: Mapping[str, float] = MappingProxyType({"plan": 3.0, "stop": 5.0, "usage": 30.0, "weather": 30.0})
MIN_GAP_SEC = 1.0
PLAN_MAX_AGE_SEC = 10.0
MAX_BODY = 2_000_000
MAX_FAILURES = 3
USAGE_LAPS = 5
_TIMEOUT_SEC = 3.0

BLOCKED_NOTICE = "O Le Mans Ultimate recusou a leitura do plano de box: ela fica desligada até o fim desta sessão."
FAILING_NOTICE = "Não consegui ler o plano de box do Le Mans Ultimate: a leitura fica desligada até o fim desta sessão."

_CORNERS = {"FL TIRE:": "fl", "FR TIRE:": "fr", "RL TIRE:": "rl", "RR TIRE:": "rr"}
_NODES = (("START", 0), ("NODE_25", 25), ("NODE_50", 50), ("NODE_75", 75), ("FINISH", 100))
_NEW_RE = re.compile(r"^(?:novos?|new)\s+", re.I)
_NO_REPAIR_RE = re.compile(r"^(?:n/?[ad]\b|n[aã]o\b|sem\b|no\b|none\b|do not\b|don't\b)", re.I)


def http_get(port: int, path: str) -> tuple[int, bytes]:
    """Um GET ao jogo. `http.client` nao segue redirecionamento nem usa proxy."""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=_TIMEOUT_SEC)
    try:
        conn.request("GET", path)
        response = conn.getresponse()
        return response.status, response.read(MAX_BODY + 1)
    finally:
        conn.close()


# --- O que se aproveita de cada resposta. Formato que nao se entende e ValueError.


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value)


def _leading_number(text: str) -> float | None:
    match = re.match(r"\s*(\d+(?:[.,]\d+)?)", text)
    return float(match[1].replace(",", ".")) if match else None


def _menu_choices(raw: object) -> dict[str, tuple[int, str]]:
    """Linha do menu -> (posicao escolhida, texto dela). O nome da linha vem em ingles; o texto, no idioma do jogo."""
    if not isinstance(raw, list):
        raise ValueError("plano de box")
    choices: dict[str, tuple[int, str]] = {}
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError("plano de box")
        name, at, options = item.get("name"), item.get("currentSetting"), item.get("settings")
        if not isinstance(name, str) or type(at) is not int or not isinstance(options, list) or not 0 <= at < len(options):
            continue
        text = options[at].get("text") if isinstance(options[at], dict) else None
        if isinstance(text, str):
            choices[name.strip().upper()] = (at, text.strip())
    if not choices:
        raise ValueError("plano de box")
    return choices


def parse_plan(raw: object) -> PitMenuPlan:
    choices = _menu_choices(raw)

    def amount(name: str) -> float | None:
        return _leading_number(choices[name][1]) if name in choices else None

    damage = choices.get("DAMAGE:", (0, ""))[1]
    return PitMenuPlan(
        energy_pct=amount("VIRTUAL ENERGY:"),
        fuel_l=amount("FUEL:"),
        fuel_ratio=amount("FUEL RATIO:"),
        # A primeira opcao de pneu e "sem alteracao"
        tires={c: _NEW_RE.sub("", choices[n][1]).lower() for n, c in _CORNERS.items() if n in choices and choices[n][0] > 0},
        repair=damage if damage and not _NO_REPAIR_RE.match(damage) else None,
        brakes=choices.get("REPLACE BRAKES:", (0, ""))[0] > 0,
    )


def parse_stop(raw: object) -> float:
    total = _number(raw.get("total")) if isinstance(raw, dict) else None
    if total is None or total < 0.0:
        raise ValueError("estimativa de parada")
    return total


def parse_weather(raw: object) -> dict[str, list[ForecastPoint]]:
    if not isinstance(raw, dict):
        raise ValueError("previsao do tempo")
    sessions: dict[str, list[ForecastPoint]] = {}
    for name, nodes in raw.items():
        points = []
        for node, pct in _NODES:
            data = nodes.get(node) if isinstance(nodes, dict) else None
            fields = {k: v for k, v in data.items() if isinstance(v, dict)} if isinstance(data, dict) else {}
            rain = _number(fields.get("WNV_RAIN_CHANCE", {}).get("currentValue"))
            if rain is not None:
                sky = fields.get("WNV_SKY", {}).get("stringValue")
                temp = _number(fields.get("WNV_TEMPERATURE", {}).get("currentValue"))
                points.append(ForecastPoint(pct, min(100.0, max(0.0, rain)), sky if isinstance(sky, str) else "", temp))
        if points:
            sessions[str(name).upper()] = points
    if not sessions:
        raise ValueError("previsao do tempo")
    return sessions


def parse_usage(raw: object, driver: str) -> tuple[float | None, float | None]:
    """(energia, combustivel) por volta do proprio piloto, em fracao do cheio. As linhas dos outros nem sao olhadas."""
    if not isinstance(raw, dict):
        raise ValueError("consumo por volta")
    rows = raw.get(driver)
    laps = [r for r in rows if isinstance(r, dict) and type(r.get("lap")) is int] if isinstance(rows, list) else []
    laps.sort(key=lambda r: r["lap"])

    def average(key: str) -> float | None:
        used = []
        for before, after in zip(laps, laps[1:]):
            a, b = _number(before.get(key)), _number(after.get(key))
            # `pit` marca a volta em que parou: o que vem depois dela inclui o que foi posto no carro
            if after["lap"] == before["lap"] + 1 and not before.get("pit") and a is not None and b is not None and a > b:
                used.append(a - b)
        used = used[-USAGE_LAPS:]
        return sum(used) / len(used) if used else None

    return average("ve"), average("fuel")


# --- A leitura


@dataclass(slots=True)
class LocalData:
    """O que ja foi lido nesta sessao; o que falta fica None."""

    plan: PitMenuPlan | None = None
    forecast: dict[str, list[ForecastPoint]] = field(default_factory=dict)
    energy_per_lap: float | None = None  # fracao do cheio
    fuel_per_lap: float | None = None


class LMULocalApi:
    """Consulta a API numa thread propria. Quem le a telemetria so diz como esta a sessao e busca o que ja chegou."""

    def __init__(
        self,
        enabled: bool = False,
        port: int = DEFAULT_PORT,
        get: Callable[[int, str], tuple[int, bytes]] = http_get,
        clock: Callable[[], float] = time.monotonic,
        threaded: bool = True,
    ) -> None:
        self.enabled = enabled
        self.port = port
        self._get = get
        self._clock = clock
        self._threaded = threaded
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._thread: threading.Thread | None = None
        self._active = False
        self._driver = ""
        self._session: tuple[Any, float] | None = None
        self._notice = ""
        self._last_request = -math.inf
        self._forget()

    def _forget(self) -> None:
        self._epoch = getattr(self, "_epoch", 0) + 1  # resposta pedida antes disto nao vale mais
        self._read: dict[str, tuple[float, Any]] = {}
        self._asked: dict[str, float] = {}
        self._failures = 0
        self._stopped = False

    def configure(self, enabled: bool, port: int) -> None:
        """interface/lmu-api-local-chave: vale na hora. Mudar a porta ou religar nao passa por cima do bloqueio do jogo."""
        with self._lock:
            if (enabled, port) == (self.enabled, self.port):
                return
            stopped = self._stopped
            self._forget()
            self.enabled, self.port, self._stopped = enabled, port, stopped
        self._wake.set()

    def follow(self, session: Any, elapsed_sec: float, active: bool, driver: str) -> None:
        """A sessao lida da memoria. Outra sessao, ou a mesma reiniciada, libera a leitura desligada por falha."""
        with self._lock:
            if self._session is not None and (session != self._session[0] or elapsed_sec < self._session[1] - 1.0):
                self._forget()
            self._session = (session, elapsed_sec)
            self._active, self._driver = active, driver
            run = self._threaded and self._may_ask() and (self._thread is None or not self._thread.is_alive())
            if run:
                self._thread = threading.Thread(target=self._loop, name="LMULocalApi", daemon=True)
        if run:
            self._wake.clear()
            self._thread.start()

    def pause(self) -> None:
        """Desconectou: nada mais e pedido, e o que foi lido nao volta a tela."""
        with self._lock:
            self._active = False
            self._read.clear()
            self._asked.clear()
        self._wake.set()

    def _may_ask(self) -> bool:
        return self.enabled and self._active and not self._stopped

    def _loop(self) -> None:
        while True:
            with self._lock:
                if not self._may_ask():
                    return
            self.step()
            self._wake.wait(MIN_GAP_SEC)
            self._wake.clear()

    def step(self) -> None:
        """No maximo uma consulta: a mais atrasada das que venceram."""
        now = self._clock()
        with self._lock:
            if not self._may_ask() or now - self._last_request < MIN_GAP_SEC:
                return
            late = {n: now - self._asked.get(n, -math.inf) - every for n, every in PERIOD_SEC.items()}
            name = max(late, key=late.__getitem__)
            if late[name] < 0.0:
                return
            self._last_request = self._asked[name] = now
            epoch, port, driver = self._epoch, self.port, self._driver
        status, value = 0, None
        try:
            status, body = self._get(port, PATHS[name])
            if status == 200 and len(body) <= MAX_BODY:
                value = self._parse(name, json.loads(body), driver)
        except (OSError, http.client.HTTPException, ValueError, ArithmeticError, RecursionError) as exc:
            logger.info("API local do LMU, %s: %s", name, type(exc).__name__)
        with self._lock:
            if epoch == self._epoch:
                self._settle(name, status, value)

    @staticmethod
    def _parse(name: str, raw: object, driver: str) -> Any:
        if name == "usage":
            return parse_usage(raw, driver)
        return {"plan": parse_plan, "stop": parse_stop, "weather": parse_weather}[name](raw)

    def _settle(self, name: str, status: int, value: Any) -> None:
        if value is not None:
            self._read[name] = (self._clock(), value)
            self._failures = 0
            return
        self._failures += 1
        blocked = status in (403, 429)
        if blocked or self._failures >= MAX_FAILURES:
            self._stopped = True
            self._read.clear()
            self._notice = BLOCKED_NOTICE if blocked else FAILING_NOTICE
            logger.warning("API local do LMU desligada nesta sessao (%s, codigo %d).", name, status)

    def take_notice(self) -> str:
        with self._lock:
            notice, self._notice = self._notice, ""
        return notice

    def data(self) -> LocalData:
        now = self._clock()
        with self._lock:
            read = dict(self._read)
        out = LocalData(forecast=read["weather"][1] if "weather" in read else {})
        if "usage" in read:
            out.energy_per_lap, out.fuel_per_lap = read["usage"][1]
        if "plan" in read and now - read["plan"][0] <= PLAN_MAX_AGE_SEC:
            plan: PitMenuPlan = read["plan"][1]
            fresh = "stop" in read and now - read["stop"][0] <= PLAN_MAX_AGE_SEC
            out.plan = replace(plan, stop_sec=read["stop"][1] if fresh else None)
        return out
