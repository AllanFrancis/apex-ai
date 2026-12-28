from __future__ import annotations

import os
from pathlib import Path
import sys

from src.version import get_resource_path

DEFAULT_PIPER_VOICE = "pt_BR-faber-medium"
DEFAULT_WHISPER_MODEL = "base"


def get_piper_model_paths(voice_name: str = DEFAULT_PIPER_VOICE) -> tuple[Path, Path]:
    """Retorna (model.onnx, model.onnx.json) da voz Piper em dev ou no bundle PyInstaller."""
    clean = (voice_name or DEFAULT_PIPER_VOICE).strip()
    onnx_path = get_resource_path("models", "piper", f"{clean}.onnx")
    cfg_path = get_resource_path("models", "piper", f"{clean}.onnx.json")
    return onnx_path, cfg_path


def is_piper_model_available(voice_name: str = DEFAULT_PIPER_VOICE) -> bool:
    onnx_path, cfg_path = get_piper_model_paths(voice_name)
    return onnx_path.is_file() and cfg_path.is_file()


def get_whisper_model_dir(model_name: str = DEFAULT_WHISPER_MODEL) -> Path:
    """Retorna o diretorio do modelo faster-whisper empacotado em dev ou no bundle PyInstaller."""
    clean = (model_name or DEFAULT_WHISPER_MODEL).strip()
    return get_resource_path("models", "whisper", clean)


def is_whisper_model_available(model_name: str = DEFAULT_WHISPER_MODEL) -> bool:
    model_dir = get_whisper_model_dir(model_name)
    return (model_dir / "model.bin").is_file()


def get_silero_vad_model_path() -> Path | None:
    """Localiza silero_vad_v6.onnx (ou silero_vad*.onnx) dentro de faster_whisper/assets."""
    candidates: list[Path] = []
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        meipass = Path(getattr(sys, "_MEIPASS"))
        candidates.append(meipass / "faster_whisper" / "assets")
    try:
        import faster_whisper

        candidates.append(Path(faster_whisper.__file__).resolve().parent / "assets")
    except Exception:
        pass

    for assets_dir in candidates:
        if not assets_dir.is_dir():
            continue
        exact = assets_dir / "silero_vad_v6.onnx"
        if exact.is_file():
            return exact
        for found in sorted(assets_dir.glob("silero_vad*.onnx")):
            if found.is_file():
                return found
    return None


def configure_espeak_data_env() -> Path | None:
    """Localiza espeak-ng-data (dev ou PyInstaller) e configura ESPEAK_DATA_PATH."""
    candidates: list[Path] = []
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        meipass = Path(getattr(sys, "_MEIPASS"))
        candidates.append(meipass / "piper_tts" / "espeak-ng-data")
        candidates.append(meipass / "espeak-ng-data")
    try:
        import piper_tts

        candidates.append(Path(piper_tts.__file__).resolve().parent / "espeak-ng-data")
    except Exception:
        pass

    for path in candidates:
        if path.is_dir() and (path / "phontab").is_file():
            os.environ["ESPEAK_DATA_PATH"] = str(path)
            return path
    return None
