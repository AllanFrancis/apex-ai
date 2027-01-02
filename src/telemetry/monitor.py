from __future__ import annotations

import argparse
from collections.abc import Callable
import logging
import os
from pathlib import Path
import time
from typing import Any

from src.settings_store import SettingsStore, is_grouped, preferred_game
from src.telemetry.base import TelemetryClient
from src.telemetry.game import AUTO, GAMES, IRACING, LMU, GameSelector, game_name
from src.telemetry.iracing_client import IRacingClient
from src.telemetry.lmu_client import LMUClient
from src.telemetry.lmu_local_api import DEFAULT_PORT, LMULocalApi
from src.telemetry.lmu_mock import LMUMockClient
from src.telemetry.mock_client import MockTelemetryClient
from src.telemetry.state import RaceState, format_lap_time
from src.version import get_resource_path

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

try:
    from rich.console import Console
    from rich.live import Live
    from rich.panel import Panel
    from rich.table import Table
except ImportError:  # pragma: no cover
    Console = None
    Live = None
    Panel = None
    Table = None

logger = logging.getLogger(__name__)

# Aviso para o piloto quando o settings.yaml foi recriado dos padroes nesta abertura
LAST_SETTINGS_RECOVERY: str | None = None


def _read_settings_map(path: Path) -> dict[str, Any] | None:
    """O mapa do arquivo; None quando o conteudo nao e YAML ou nao e um mapa. Arquivo vazio vale {}.

    Erro de leitura (arquivo em uso, sem permissao) sobe: nao diz nada sobre o conteudo.
    """
    try:
        with path.open("r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
    except (yaml.YAMLError, UnicodeDecodeError):
        return None
    if data is None:
        return {}
    return data if isinstance(data, dict) else None


def _recover_invalid_settings(config_path: Path) -> dict[str, Any]:
    """Guarda o arquivo ruim como `<nome>.corrompido`, recria do padrao e devolve os padroes."""
    default_path = get_resource_path("config", "settings.default.yaml")
    try:
        is_default_itself = config_path.resolve() == default_path.resolve()
    except OSError:
        is_default_itself = False
    if is_default_itself:
        logger.warning("O arquivo de padroes %s esta invalido; abrindo sem configuracao.", config_path)
        return {}

    backup = config_path.with_name(config_path.name + ".corrompido")
    # Sem a copia guardada nada e recriado: o erro sobe e o arquivo do usuario fica como esta
    os.replace(config_path, backup)
    defaults = (_read_settings_map(default_path) if default_path.is_file() else None) or {}
    try:
        if default_path.is_file():
            config_path.write_bytes(default_path.read_bytes())
    except OSError:
        logger.warning("Nao consegui recriar %s a partir dos padroes.", config_path, exc_info=True)
    logger.warning(
        "Configuracao invalida em %s: guardada como %s e o app abriu com os padroes.", config_path, backup.name
    )
    global LAST_SETTINGS_RECOVERY
    LAST_SETTINGS_RECOVERY = (
        f"O arquivo de configurações estava ilegível e foi guardado como {backup.name}. "
        "O app abriu com as configurações padrão."
    )
    return defaults


def ensure_settings_file(config_path: Path) -> bool:
    """Cria o arquivo de configuracao a partir de `settings.default.yaml` quando ele falta.

    Devolve True so quando criou. Arquivo que ja existe nunca e substituido, e sem o padrao nada e criado.
    """
    if config_path.exists():
        return False
    default_path = get_resource_path("config", "settings.default.yaml")
    if not default_path.is_file():
        return False
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_bytes(default_path.read_bytes())
    logger.info("Configuracao criada em %s a partir dos padroes.", config_path)
    return True


def read_settings_raw(config_path: Path) -> dict[str, Any]:
    """O conteudo do arquivo como esta gravado (em grupos ou no formato plano antigo); {} se ele falta."""
    if yaml is None or not config_path.exists():
        return {}
    settings = _read_settings_map(config_path)
    if settings is None:
        return _recover_invalid_settings(config_path)
    return settings


def load_settings(config_path: Path, game: str | None = None) -> dict[str, Any]:
    """As configuracoes no formato plano que o codigo le: a visao de `game`, ou a do jogo preferido no arquivo."""
    raw = read_settings_raw(config_path)
    if not is_grouped(raw):
        return raw
    store = SettingsStore.from_raw(raw)
    return store.view(game or preferred_game(store.general))


def _iracing_reader(settings: dict[str, Any]) -> TelemetryClient:
    tel_cfg = settings.get("telemetry", {})
    return IRacingClient(
        reconnect_interval_sec=float(tel_cfg.get("reconnect_interval_sec", 2.0)),
        fuel_avg_window_laps=int(tel_cfg.get("fuel_avg_window_laps", 5)),
    )


def _iracing_mock(settings: dict[str, Any]) -> TelemetryClient:
    mock_cfg = settings.get("mock", {})
    return MockTelemetryClient(
        track_name=mock_cfg.get("track_name", "Autodromo Jose Carlos Pace (Interlagos)"),
        car_name=mock_cfg.get("car_name", "Ferrari 296 GT3"),
        base_lap_time_sec=float(mock_cfg.get("base_lap_time_sec", 93.5)),
        speed_multiplier=float(mock_cfg.get("speed_multiplier", 6.0)),
        initial_fuel_l=float(mock_cfg.get("initial_fuel_l", 22.0)),
        fuel_per_lap_l=float(mock_cfg.get("fuel_per_lap_l", 2.85)),
    )


def _lmu_reader(settings: dict[str, Any]) -> TelemetryClient:
    tel_cfg = settings.get("telemetry", {})
    return LMUClient(
        reconnect_interval_sec=float(tel_cfg.get("reconnect_interval_sec", 2.0)),
        fuel_avg_window_laps=int(tel_cfg.get("fuel_avg_window_laps", 5)),
        local_api=_lmu_local_api(settings),
    )


def _lmu_local_api(settings: dict[str, Any]) -> LMULocalApi:
    enabled, port, write = local_api_config(settings)
    return LMULocalApi(enabled, port, write=write)


def local_api_config(settings: dict[str, Any]) -> tuple[bool, int, bool]:
    """(leitura ligada, porta, alteracao do box ligada). Valor estranho no arquivo vale o de fabrica: tudo desligado."""
    raw = settings.get("local_api")
    cfg = raw if isinstance(raw, dict) else {}
    port = cfg.get("port")
    valid = type(port) is int and 1 <= port <= 65535
    return cfg.get("enabled") is True, port if valid else DEFAULT_PORT, cfg.get("write") is True


def _lmu_mock(settings: dict[str, Any]) -> TelemetryClient:
    # Pista, carro e consumo de `mock` descrevem a corrida do iRacing; aqui so o ritmo do relogio se aproveita
    return LMUMockClient(speed_multiplier=float(settings.get("mock", {}).get("speed_multiplier", 6.0)))


# Jogo -> (leitor do simulador de verdade, simulado)
CLIENT_FACTORIES: dict[str, tuple[Callable[[dict[str, Any]], TelemetryClient], Callable[[dict[str, Any]], TelemetryClient]]] = {
    IRACING: (_iracing_reader, _iracing_mock),
    LMU: (_lmu_reader, _lmu_mock),
}

# `iracing` e o nome antigo de `real`: diz a fonte, nao o jogo (telemetria/modo-auto)
SOURCE_MODES = ("auto", "real", "iracing", "mock")


def create_client(mode: str, settings: dict[str, Any], game: str = IRACING) -> TelemetryClient:
    """O leitor do jogo, ja com a primeira tentativa de conexao feita."""
    make_reader, make_mock = CLIENT_FACTORIES[game]
    if mode != "mock":
        reader = make_reader(settings)
        if reader.connect() or mode in ("real", "iracing"):
            return reader
    mock = make_mock(settings)
    mock.connect()
    return mock


def _format_gap(gap: float | None) -> str:
    if gap is None:
        return "--"
    sign = "+" if gap >= 0 else ""
    return f"{sign}{gap:.2f}s"


def render_plain(state: RaceState) -> str:
    if not state.connected and state.notice:
        return f"[{state.source.upper()}] {state.notice}"
    if not state.connected:
        return f"[{state.source.upper()}] Aguardando conexao com o {game_name(state.game)}..."

    fuel_laps = f"{state.fuel.laps_remaining:.1f}" if state.fuel.laps_remaining is not None else "--"
    fuel_avg = f"{state.fuel.avg_per_lap_l:.2f} L/v" if state.fuel.avg_per_lap_l is not None else "--"
    inc_limit = f"/{state.incidents.incident_limit}x" if state.incidents.incident_limit else "x"

    lines = [
        f"=== ENGENHEIRO DE CORRIDA [{state.source.upper()}] ===",
        f"Pista: {state.track_name} | Carro: {state.car_name} | Sessao: {state.session_type}",
        f"Pos: P{state.player_position}/{state.total_cars} | Volta: {state.timing.current_lap} ({state.timing.lap_dist_pct * 100:4.1f}%) | Vel: {state.speed_kph:5.1f} km/h (M{state.gear})",
        f"Combustivel: {state.fuel.level_l:5.2f} L | Media: {fuel_avg} | Restam: {fuel_laps} voltas",
        f"Ritmo: Melhor {format_lap_time(state.timing.best_lap_time_sec)} | Ultima {format_lap_time(state.timing.last_lap_time_sec)} | Delta {_format_gap(state.timing.delta_to_best_sec)}",
        f"Incidentes: {state.incidents.my_incident_count}{inc_limit} | Superficie: {state.incidents.track_surface.label_pt} | ABS: {'ATIVO' if state.incidents.brake_abs_active else 'off'}",
        f"Clima: Pista {state.weather.track_temp_c:.1f}C | {state.weather.track_wetness.label_pt} | Chuva {state.weather.precipitation_pct:.0f}% | Stint: {state.pit.stint_laps}v",
        "Rivais proximos:",
    ]
    for label, rival in (("Frente", state.rival_ahead), ("Atras ", state.rival_behind)):
        if rival:
            pit_tag = " [PIT]" if rival.on_pit_road else ""
            lines.append(
                f"  {label}: P{rival.position} #{rival.car_number} {rival.driver_name} | Gap {_format_gap(rival.gap_to_player_sec)} | Melhor {format_lap_time(rival.best_lap_time_sec)}{pit_tag}"
            )
        else:
            lines.append(f"  {label}: --")
    return "\n".join(lines)


def render_rich(state: RaceState) -> Any:
    assert Table is not None and Panel is not None

    if not state.connected:
        return Panel(
            f"Aguardando sessao ativa no {game_name(state.game)}...\nDica: rode com --mode mock para testar offline.",
            title=f"Engenheiro de Corrida [{game_name(state.game)}]",
            border_style="yellow",
        )

    fuel_laps = f"{state.fuel.laps_remaining:.1f} voltas" if state.fuel.laps_remaining is not None else "--"
    fuel_avg = f"{state.fuel.avg_per_lap_l:.2f} L/volta" if state.fuel.avg_per_lap_l is not None else "--"
    inc_limit = f"/{state.incidents.incident_limit}x" if state.incidents.incident_limit else "x"

    summary = Table.grid(expand=True, padding=(0, 2))
    summary.add_column(style="bold cyan", ratio=1)
    summary.add_column(ratio=2)
    summary.add_row("Pista / Carro", f"{state.track_name}  |  {state.car_name} ({state.session_type})")
    summary.add_row(
        "Posicao / Volta",
        f"P{state.player_position}/{state.total_cars}  |  Volta {state.timing.current_lap} ({state.timing.lap_dist_pct * 100:4.1f}%)  |  {state.speed_kph:5.1f} km/h (M{state.gear})",
    )
    summary.add_row(
        "Combustivel",
        f"{state.fuel.level_l:5.2f} L  |  Media: {fuel_avg}  |  Autonomia: [bold]{fuel_laps}[/bold]",
    )
    summary.add_row(
        "Ritmo",
        f"Melhor: {format_lap_time(state.timing.best_lap_time_sec)}  |  Ultima: {format_lap_time(state.timing.last_lap_time_sec)}  |  Delta: {_format_gap(state.timing.delta_to_best_sec)}",
    )
    summary.add_row(
        "Incidentes / Pista",
        f"{state.incidents.my_incident_count}{inc_limit}  |  {state.incidents.track_surface.label_pt}  |  ABS: {'[red]ATIVO[/red]' if state.incidents.brake_abs_active else 'off'}",
    )
    summary.add_row(
        "Clima / Stint",
        f"Pista {state.weather.track_temp_c:.1f} C  |  {state.weather.track_wetness.label_pt} ({state.weather.precipitation_pct:.0f}%)  |  Voltas no stint: {state.pit.stint_laps}",
    )

    rivals_table = Table(title="Rivais Proximos", expand=True)
    rivals_table.add_column("Pos", justify="right", style="bold")
    rivals_table.add_column("#", justify="right")
    rivals_table.add_column("Piloto")
    rivals_table.add_column("Gap", justify="right")
    rivals_table.add_column("Melhor Volta", justify="right")
    rivals_table.add_column("Status", justify="center")

    nearby = [r for r in (state.rival_ahead, state.rival_behind) if r is not None]
    if not nearby:
        rivals_table.add_row("-", "-", "Sem carros proximos", "-", "-", "-")
    else:
        for rival in nearby:
            status = "[bold yellow]PIT[/bold yellow]" if rival.on_pit_road else "[green]Pista[/green]"
            rivals_table.add_row(
                f"P{rival.position}",
                rival.car_number or "-",
                rival.driver_name,
                _format_gap(rival.gap_to_player_sec),
                format_lap_time(rival.best_lap_time_sec),
                status,
            )

    outer = Table.grid(expand=True)
    outer.add_row(summary)
    outer.add_row(rivals_table)

    return Panel(
        outer,
        title=f"Engenheiro de Corrida {game_name(state.game)}  [{state.source.upper()}]",
        border_style="blue" if state.simulated else "green",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Monitor de telemetria em tempo real")
    parser.add_argument(
        "--mode",
        choices=SOURCE_MODES,
        default=None,
        help="Fonte de telemetria (padrao: settings.yaml)",
    )
    parser.add_argument(
        "--game", choices=(AUTO, *GAMES), default=None, help="Jogo desta abertura (padrao: settings.yaml)"
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("config/settings.yaml"),
        help="Caminho para o arquivo settings.yaml",
    )
    parser.add_argument(
        "--duration",
        type=float,
        default=0.0,
        help="Se > 0, encerra automaticamente apos N segundos (util para testes)",
    )
    parser.add_argument(
        "--hz",
        type=float,
        default=4.0,
        help="Frequencia de atualizacao do terminal em Hz (padrao: 4)",
    )
    args = parser.parse_args()

    ensure_settings_file(args.config)
    settings = load_settings(args.config)
    tel_cfg = settings.get("telemetry", {})
    mode = args.mode or tel_cfg.get("mode", "auto")
    game = GameSelector(args.game or tel_cfg.get("game", AUTO), tel_cfg.get("last_game")).decide().game
    client = create_client(mode, settings, game)

    def read() -> RaceState:
        state = client.read_state()
        state.game = game
        return state

    interval = 1.0 / max(1.0, args.hz)
    start = time.monotonic()

    try:
        if Console is not None and Live is not None:
            console = Console()
            with Live(render_rich(read()), console=console, refresh_per_second=max(1, int(args.hz))) as live:
                while True:
                    state = read()
                    live.update(render_rich(state))
                    if args.duration > 0 and (time.monotonic() - start) >= args.duration:
                        break
                    time.sleep(interval)
        else:
            while True:
                state = read()
                print("\033[2J\033[H" + render_plain(state), flush=True)
                if args.duration > 0 and (time.monotonic() - start) >= args.duration:
                    break
                time.sleep(interval)
    except KeyboardInterrupt:
        pass
    finally:
        client.disconnect()


if __name__ == "__main__":
    main()
