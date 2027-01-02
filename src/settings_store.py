"""O arquivo de configuracoes em grupos: `geral`, `iracing` e `lmu`.

O resto do app continua lendo um dict plano, a visao de um jogo: `geral` mais o grupo dele. So este modulo
sabe em que grupo cada chave mora, e a tabela `PATH_GROUPS` e o unico lugar que diz isso.
"""

from __future__ import annotations

import copy
import os
from pathlib import Path
from typing import Any
import uuid

from src.rules.alert_catalog import rule_exists
from src.telemetry.game import AUTO, GAMES, IRACING, LMU, normalize_choice

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

GENERAL = "geral"
PER_GAME = "jogo"
SCHEMA_VERSION = 3

# Caminho -> grupo. Vale para tudo o que esta embaixo, ate um caminho mais longo dizer o contrario;
# o que nao aparece aqui e geral.
PATH_GROUPS: dict[str, str] = {
    "telemetry.reconnect_interval_sec": PER_GAME,
    "telemetry.fuel_avg_window_laps": PER_GAME,
    "mock": PER_GAME,
    "alerts.low_fuel_laps_warning": PER_GAME,
    "alerts.low_fuel_laps_critical": PER_GAME,
    "alerts.low_energy_laps_warning": PER_GAME,
    "alerts.low_energy_laps_critical": PER_GAME,
    "alerts.incident_warning_delta": PER_GAME,
    "alerts.rules": PER_GAME,
    "coaching": PER_GAME,
    "hotkeys": PER_GAME,
    "auto_fuel": PER_GAME,
    "local_api": PER_GAME,
    "overlays": PER_GAME,
    "overlays.locked": GENERAL,
    "overlays.scale": GENERAL,
    "overlays.opacity": GENERAL,
}

# O que so o iRacing tem: nao entra no grupo dos outros jogos. Dos avisos, quem diz e o catalogo (`rule_exists`).
IRACING_ONLY: tuple[str, ...] = (
    "alerts.incident_warning_delta",
    "auto_fuel",
)


def group_of(path: str) -> str:
    """Grupo de um caminho (`overlays.radar.x`), pelo prefixo mais longo da tabela."""
    parts = path.split(".")
    for end in range(len(parts), 0, -1):
        group = PATH_GROUPS.get(".".join(parts[:end]))
        if group is not None:
            return group
    return GENERAL


def _has_rules_below(path: str) -> bool:
    return any(known.startswith(path + ".") for known in PATH_GROUPS)


def split_settings(view: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Separa um dict plano em (geral, do jogo). Nenhuma chave some, nem a desconhecida."""
    parts: dict[str, dict[str, Any]] = {GENERAL: {}, PER_GAME: {}}

    def walk(node: dict[str, Any], path: str, targets: dict[str, dict[str, Any]]) -> None:
        for key, value in node.items():
            here = f"{path}.{key}" if path else str(key)
            if isinstance(value, dict) and value and _has_rules_below(here):
                inner: dict[str, dict[str, Any]] = {GENERAL: {}, PER_GAME: {}}
                walk(value, here, inner)
                for group, content in inner.items():
                    if content:
                        targets[group][key] = content
            else:
                targets[group_of(here)][key] = copy.deepcopy(value)

    walk(view, "", parts)
    return parts[GENERAL], parts[PER_GAME]


def merge_settings(general: dict[str, Any], game: dict[str, Any]) -> dict[str, Any]:
    """Desfaz `split_settings`: mescla profunda, em copia."""
    merged = copy.deepcopy(general)
    for key, value in game.items():
        mine = merged.get(key)
        merged[key] = merge_settings(mine, value) if isinstance(mine, dict) and isinstance(value, dict) else copy.deepcopy(value)
    return merged


def _without_iracing_only(group: dict[str, Any]) -> dict[str, Any]:
    """O grupo de um jogo que nao e o iRacing, com o combustivel automatico desligado."""
    out = copy.deepcopy(group)
    for path in IRACING_ONLY:
        *parents, last = path.split(".")
        node: Any = out
        for name in parents:
            node = node.get(name) if isinstance(node, dict) else None
        if isinstance(node, dict):
            node.pop(last, None)
    alerts = out.get("alerts")
    if isinstance(alerts, dict) and isinstance(alerts.get("rules"), dict):
        alerts["rules"] = {rid: on for rid, on in alerts["rules"].items() if rule_exists(rid, LMU)}
    out["auto_fuel"] = {"enabled": False}
    return out


def is_grouped(raw: object) -> bool:
    return isinstance(raw, dict) and GENERAL in raw


def preferred_game(general: dict[str, Any]) -> str:
    """Jogo cuja visao vale antes de haver deteccao: o fixado, ou o ultimo usado."""
    tel = general.get("telemetry")
    tel = tel if isinstance(tel, dict) else {}
    choice = normalize_choice(tel.get("game"))
    if choice != AUTO:
        return choice
    return str(tel["last_game"]) if tel.get("last_game") in GAMES else IRACING


class SettingsStore:
    """As configuracoes dos dois jogos, no formato do arquivo."""

    def __init__(self, doc: dict[str, Any], *, migrated: bool = False) -> None:
        self.doc = doc
        self.migrated = migrated  # veio do formato plano: o arquivo antigo ainda nao tem copia guardada
        doc["settings_schema_version"] = SCHEMA_VERSION
        for name in (GENERAL, IRACING):
            if not isinstance(doc.get(name), dict):
                doc[name] = {}
        for gid in GAMES:
            if not isinstance(doc.get(gid), dict):
                doc[gid] = _without_iracing_only(doc[IRACING])

    @classmethod
    def from_raw(cls, raw: dict[str, Any]) -> SettingsStore:
        """Do conteudo do arquivo, nos dois formatos; o plano e convertido so na memoria."""
        if is_grouped(raw):
            return cls(copy.deepcopy(raw))
        flat = copy.deepcopy(raw)
        flat.pop("settings_schema_version", None)
        tel = flat.get("telemetry")
        if isinstance(tel, dict) and "mode" in tel:
            tel["mode"] = "mock" if tel["mode"] == "mock" else "real"
            tel.setdefault("game", AUTO)
        general, iracing = split_settings(flat)
        return cls({"settings_schema_version": SCHEMA_VERSION, GENERAL: general, IRACING: iracing}, migrated=True)

    @property
    def general(self) -> dict[str, Any]:
        return self.doc[GENERAL]

    def view(self, game: str) -> dict[str, Any]:
        """O dict plano que o codigo le, para aquele jogo."""
        return merge_settings(self.general, self.doc[game])

    def absorb(self, view: dict[str, Any], game: str) -> None:
        """Guarda uma visao editada: troca `geral` e o grupo daquele jogo; o outro fica intacto."""
        general, mine = split_settings(view)
        self.doc[GENERAL] = general
        self.doc[game] = mine if game == IRACING else _without_iracing_only(mine)

    def update_game(self, game: str, patch: dict[str, Any]) -> None:
        """Mescla chaves de um jogo direto no grupo dele, sem passar pela visao do jogo ativo."""
        mine = merge_settings(self.doc[game], patch)
        self.doc[game] = mine if game == IRACING else _without_iracing_only(mine)

    def to_yaml(self) -> str:
        ordered = {"settings_schema_version": SCHEMA_VERSION, GENERAL: self.general, **{g: self.doc[g] for g in GAMES}}
        ordered.update({k: v for k, v in self.doc.items() if k not in ordered})
        return yaml.safe_dump(ordered, sort_keys=False, allow_unicode=True)


def backup_path(config_path: Path) -> Path:
    return config_path.with_name(f"{config_path.stem}.v2.bak{config_path.suffix}")


def backup_flat_file(config_path: Path) -> Path | None:
    """Guarda o arquivo no formato antigo, uma vez. Devolve a copia, ou None se nao havia o que guardar.

    Erro de disco sobe: sem a copia, quem chama nao pode gravar por cima do arquivo do usuario.
    """
    target = backup_path(config_path)
    if target.exists() or not config_path.exists():
        return target if target.exists() else None
    tmp = target.with_name(f"{target.name}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        tmp.write_bytes(config_path.read_bytes())
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)
    return target


__all__ = ["GENERAL", "IRACING", "LMU", "SettingsStore", "backup_flat_file", "backup_path", "split_settings"]
