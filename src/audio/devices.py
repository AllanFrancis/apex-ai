"""Dispositivos de audio pelo nome: lista, nome -> indice do PortAudio e migracao do indice salvo.

O indice do PortAudio muda quando um aparelho entra ou sai; o nome nao. Tudo aqui recebe o modulo
`sounddevice` de quem chama (player e escuta), para os testes trocarem a lista de dispositivos.
"""

from __future__ import annotations

import threading
from typing import Any

# O PortAudio nao aceita abrir/fechar streams nem consultar dispositivos em paralelo no Windows.
PORTAUDIO_LOCK = threading.Lock()

# Ordem em que o nome e procurado; a lista das Configuracoes mostra so a primeira que tiver dispositivos.
HOSTAPI_ORDER = ("mme", "directsound", "wasapi")
MME_NAME_LIMIT = 31  # o MME corta o nome do dispositivo neste tamanho
MAX_DEVICE_NAME = 200


def _candidates(sd: Any, kind: str) -> list[tuple[int, int, str, float]]:
    """(ordem da host API, indice, nome, taxa padrao) dos dispositivos com canais de `kind`, ja ordenados."""
    channels_key = "max_input_channels" if kind == "input" else "max_output_channels"
    with PORTAUDIO_LOCK:
        devices = [dict(dev) for dev in sd.query_devices()]
        hostapis = [dict(api) for api in sd.query_hostapis()]

    def rank(hostapi: Any) -> int:
        name = ""
        if isinstance(hostapi, int) and 0 <= hostapi < len(hostapis):
            name = str(hostapis[hostapi].get("name", "")).lower().replace(" ", "")
        return next((pos for pos, key in enumerate(HOSTAPI_ORDER) if key in name), len(HOSTAPI_ORDER))

    found = [
        (rank(dev.get("hostapi")), idx, str(dev.get("name", "")).strip(), float(dev.get("default_samplerate") or 0))
        for idx, dev in enumerate(devices)
        if (dev.get(channels_key) or 0) > 0
    ]
    return sorted(item for item in found if item[2])


def list_devices(sd: Any, kind: str) -> list[dict[str, object]]:
    """Dispositivos de `kind` ("input" ou "output") da host API preferida, um por nome."""
    if sd is None:
        return []
    try:
        candidates = _candidates(sd, kind)
    except Exception:
        return []
    listed: dict[str, dict[str, object]] = {}
    for rank, _idx, name, rate in candidates:
        if rank != candidates[0][0]:
            break
        listed.setdefault(name, {"name": name, "default_samplerate": rate})
    return list(listed.values())


def resolve_device_index(sd: Any, name: str, kind: str) -> int | None:
    """Indice atual do dispositivo com esse nome, ou None se ele nao esta entre os dispositivos."""
    if sd is None:
        return None
    wanted = str(name).strip()
    try:
        return next((idx for _rank, idx, dev_name, _rate in _candidates(sd, kind) if dev_name == wanted), None)
    except Exception:
        return None


def canonical_name(raw: str, listed: list[str]) -> str:
    """O nome da lista que corresponde a `raw`: igual, ou o mesmo aparelho com o nome cortado pelo MME."""
    if raw in listed:
        return raw
    for name in listed:
        shorter, longer = sorted((name, raw), key=len)
        if len(shorter) >= MME_NAME_LIMIT and longer.startswith(shorter):
            return name
    return raw


def check_device_value(value: Any) -> bool:
    """O que a configuracao aceita como dispositivo: None (padrao do Windows) ou um nome."""
    if value is None:
        return True
    return isinstance(value, str) and bool(value.strip()) and len(value) <= MAX_DEVICE_NAME


def migrate_saved_device(sd: Any, saved: Any, kind: str) -> tuple[str | None, bool]:
    """Valor salvo -> (nome ou None, mudou?). Indice antigo vira o nome do dispositivo, se ainda resolve."""
    if saved is None:
        return None, False
    if isinstance(saved, str):
        name = saved.strip()[:MAX_DEVICE_NAME]
        return (name or None), name != saved
    if isinstance(saved, bool) or not isinstance(saved, int) or sd is None:
        return None, True
    channels_key = "max_input_channels" if kind == "input" else "max_output_channels"
    try:
        with PORTAUDIO_LOCK:
            devices = [dict(dev) for dev in sd.query_devices()]
    except Exception:
        return None, True
    if not 0 <= saved < len(devices) or (devices[saved].get(channels_key) or 0) <= 0:
        return None, True
    raw = str(devices[saved].get("name", "")).strip()
    if not raw:
        return None, True
    return canonical_name(raw, [str(dev["name"]) for dev in list_devices(sd, kind)]), True
