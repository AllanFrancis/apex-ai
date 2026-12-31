"""O que o dialogo antigo de Configuracoes decide sem Qt: faixas dos campos, itens de dispositivo e o que salvar."""

from __future__ import annotations

from typing import Any

# Faixa de cada campo numerico, igual a que o app aceita (apply_settings_update e o gerenciador de overlays)
FIELD_RANGES: dict[str, tuple[float, float]] = {
    "voice.energy_threshold": (0.002, 1.0),
    "audio.piper_speed": (0.6, 2.0),
    "auto_fuel.safety_margin_laps": (0.0, 5.0),
    "obs.port": (1, 65535),
    "overlays.scale": (0.75, 1.50),
    "overlays.opacity": (0.35, 1.0),
    "overlays.standings_rows": (6, 20),
    "overlays.relative_each_side": (2, 6),
}

UNAVAILABLE_SUFFIX = "(indisponível)"


def device_items(devices: list[dict[str, Any]], saved: Any, default_label: str) -> list[tuple[str, Any]]:
    """Itens (rotulo, valor) do seletor de dispositivo; o salvo que sumiu da lista entra como indisponivel."""
    items: list[tuple[str, Any]] = [(default_label, None)]
    items += [(f"[{dev['index']}] {dev['name']}", dev["index"]) for dev in devices]
    if saved is not None and all(value != saved for _label, value in items):
        items.append((f"{saved} {UNAVAILABLE_SUFFIX}", saved))
    return items


def diff_settings(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """So as chaves de `after` cujo valor difere de `before`, descendo nos dicionarios."""
    changed: dict[str, Any] = {}
    for key, value in after.items():
        old = before.get(key)
        if isinstance(value, dict) and isinstance(old, dict):
            inner = diff_settings(old, value)
            if inner:
                changed[key] = inner
        elif key not in before or value != old or type(value) is not type(old):
            changed[key] = value
    return changed
