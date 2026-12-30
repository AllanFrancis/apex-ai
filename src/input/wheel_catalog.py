from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import threading
import time
from typing import Any

from src.input.ptt import list_ptt_controllers
from src.version import get_resource_path


@dataclass(frozen=True, slots=True)
class WheelModelSpec:
    model_id: str
    label: str
    brand: str
    style: str  # "round" | "d_shape" | "formula"
    vid_pids: tuple[str, ...] = ()
    keywords: tuple[str, ...] = ()
    vendor_ids: tuple[str, ...] = ()


WHEEL_CATALOG: tuple[WheelModelSpec, ...] = (
    WheelModelSpec(
        model_id="logitech_g920",
        label="Logitech G920",
        brand="Logitech",
        style="round",
        vid_pids=("046d:c262", "046d:c261"),
        keywords=("g920", "driving force g920"),
    ),
    WheelModelSpec(
        model_id="logitech_g29",
        label="Logitech G29 / G923",
        brand="Logitech",
        style="round",
        vid_pids=("046d:c24f", "046d:c266", "046d:c267", "046d:c26e", "046d:c26d"),
        keywords=("g29", "g923", "driving force gt", "g27", "g25"),
        vendor_ids=("046d",),
    ),
    WheelModelSpec(
        model_id="logitech_gpro",
        label="Logitech G PRO Racing",
        brand="Logitech",
        style="d_shape",
        vid_pids=("046d:c272", "046d:c273"),
        keywords=("g pro", "pro racing wheel"),
    ),
    WheelModelSpec(
        model_id="thrustmaster_sf1000",
        label="Thrustmaster SF1000 / Formula",
        brand="Thrustmaster",
        style="formula",
        keywords=("sf1000", "ferrari f1", "open wheel", "formula wheel"),
    ),
    WheelModelSpec(
        model_id="thrustmaster_t300",
        label="Thrustmaster T300 / TX / T248 / T-GT",
        brand="Thrustmaster",
        style="round",
        vid_pids=("044f:b66e", "044f:b669", "044f:b677", "044f:b681", "044f:b696", "044f:b66d"),
        keywords=("t300", "t248", "t150", "t128", "tx racing", "t-gt", "ts-pc", "ts-xw", "t500", "t818", "thrustmaster"),
        vendor_ids=("044f",),
    ),
    WheelModelSpec(
        model_id="moza_ks",
        label="MOZA KS / FSR / GS (GT3)",
        brand="MOZA",
        style="formula",
        keywords=("moza ks", "moza fsr", "moza gs", "ks wheel", "fsr wheel", "gs wheel"),
    ),
    WheelModelSpec(
        model_id="moza_es",
        label="MOZA R5 / R9 / ES / CS",
        brand="MOZA",
        style="d_shape",
        keywords=("moza", "r3", "r5", "r9", "r12", "r16", "r21", "es wheel", "cs wheel", "rs wheel"),
        vendor_ids=("346e",),
    ),
    WheelModelSpec(
        model_id="fanatec_formula",
        label="Fanatec Formula V2.5 / McLaren GT3",
        brand="Fanatec",
        style="formula",
        keywords=("formula v2", "mclaren", "f1 esports", "clubsport formula"),
    ),
    WheelModelSpec(
        model_id="fanatec_csl",
        label="Fanatec CSL DD / ClubSport GT",
        brand="Fanatec",
        style="round",
        keywords=("fanatec", "csl dd", "csl elite", "clubsport", "podium", "p1", "bmw gt2"),
        vendor_ids=("0eb7",),
    ),
    WheelModelSpec(
        model_id="simagic_gt",
        label="Simagic GT Neo / FX / Alpha",
        brand="Simagic",
        style="formula",
        keywords=("simagic", "gt neo", "fx pro", "fx-c", "gts", "alpha mini", "alpha"),
        vendor_ids=("3670",),
    ),
    WheelModelSpec(
        model_id="generic_gt",
        label="GT Esportivo (Padrão)",
        brand="Genérico",
        style="round",
    ),
)

WHEEL_SPECS_BY_ID: dict[str, WheelModelSpec] = {s.model_id: s for s in WHEEL_CATALOG}
DEFAULT_WHEEL_MODEL_ID = "generic_gt"

_DETECT_LOCK = threading.Lock()
_DETECT_CACHE: tuple[float, dict[str, Any]] | None = None
_DETECT_TTL_SEC = 15.0


def match_wheel_from_controllers(controllers: list[dict[str, Any]]) -> dict[str, Any]:
    """Identifica o modelo de volante mais provavel a partir dos controles Windows conectados."""
    if not controllers:
        spec = WHEEL_SPECS_BY_ID[DEFAULT_WHEEL_MODEL_ID]
        return {
            "model_id": spec.model_id,
            "label": spec.label,
            "device_name": "",
            "detected": False,
        }

    # 1) Match exato por VID:PID
    for ctrl in controllers:
        vid = str(ctrl.get("vid") or "").strip().lower()
        pid = str(ctrl.get("pid") or "").strip().lower()
        dev_id = str(ctrl.get("id") or "").strip().lower()
        name = str(ctrl.get("name") or "").strip()
        vp = f"{vid}:{pid}" if (vid and pid) else ""
        for spec in WHEEL_CATALOG:
            if not spec.vid_pids:
                continue
            if (vp and vp in spec.vid_pids) or any(k in dev_id for k in spec.vid_pids):
                return {
                    "model_id": spec.model_id,
                    "label": spec.label,
                    "device_name": name or spec.label,
                    "detected": True,
                }

    # 2) Match por palavra-chave no nome do dispositivo (modelos especificos antes dos genericos da marca)
    for ctrl in controllers:
        name = str(ctrl.get("name") or "").strip()
        low = name.lower()
        if not low:
            continue
        for spec in WHEEL_CATALOG:
            if spec.keywords and any(kw in low for kw in spec.keywords):
                return {
                    "model_id": spec.model_id,
                    "label": spec.label,
                    "device_name": name,
                    "detected": True,
                }

    # 3) Match por Vendor ID conhecido (Logitech, Thrustmaster, Moza, Fanatec, Simagic)
    for ctrl in controllers:
        vid = str(ctrl.get("vid") or "").strip().lower()
        dev_id = str(ctrl.get("id") or "").strip().lower()
        name = str(ctrl.get("name") or "").strip()
        for spec in WHEEL_CATALOG:
            if spec.vendor_ids and ((vid and vid in spec.vendor_ids) or any(f"vid_{v}" in dev_id or f":{v}:" in dev_id for v in spec.vendor_ids)):
                return {
                    "model_id": spec.model_id,
                    "label": spec.label,
                    "device_name": name or spec.label,
                    "detected": True,
                }

    spec = WHEEL_SPECS_BY_ID[DEFAULT_WHEEL_MODEL_ID]
    first_name = str(controllers[0].get("name") or "").strip()
    return {
        "model_id": spec.model_id,
        "label": spec.label,
        "device_name": first_name,
        "detected": False,
    }


def detect_connected_wheel(force_refresh: bool = False) -> dict[str, Any]:
    """Retorna o volante detectado no Windows (com cache curto para zero impacto a 60 Hz)."""
    global _DETECT_CACHE
    now = time.monotonic()
    with _DETECT_LOCK:
        if not force_refresh and _DETECT_CACHE is not None and (now - _DETECT_CACHE[0]) < _DETECT_TTL_SEC:
            return dict(_DETECT_CACHE[1])
    try:
        controllers = list_ptt_controllers()
    except Exception:
        controllers = []
    result = match_wheel_from_controllers(controllers)
    with _DETECT_LOCK:
        _DETECT_CACHE = (now, dict(result))
    return result


def resolve_wheel_model(override: str | None = None) -> str:
    """Resolve model_id efetivo respeitando selecao manual ou deteccao automatica + fallback."""
    ov = str(override or "").strip().lower()
    if ov and ov != "auto" and ov in WHEEL_SPECS_BY_ID:
        return ov
    return str(detect_connected_wheel().get("model_id") or DEFAULT_WHEEL_MODEL_ID)


def get_wheel_image_path(model_id: str) -> Path:
    """Retorna o caminho do PNG transparente do volante (com fallback garantido para generic_gt.png)."""
    mid = model_id if model_id in WHEEL_SPECS_BY_ID else DEFAULT_WHEEL_MODEL_ID
    path = get_resource_path("assets", "wheels", f"{mid}.png")
    if path.is_file():
        return path
    return get_resource_path("assets", "wheels", f"{DEFAULT_WHEEL_MODEL_ID}.png")


get_wheel_svg_path = get_wheel_image_path


def list_wheel_catalog_dicts() -> list[dict[str, str]]:
    return [
        {
            "id": s.model_id,
            "label": s.label,
            "brand": s.brand,
            "style": s.style,
        }
        for s in WHEEL_CATALOG
    ]
