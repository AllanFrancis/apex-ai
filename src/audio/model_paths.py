from __future__ import annotations

import os
from pathlib import Path
import sys
import urllib.request

from src.version import get_resource_path, get_user_data_dir, is_frozen

DEFAULT_PIPER_VOICE = "pt_BR-faber-medium"
DEFAULT_WHISPER_MODEL = "base"

PIPER_VOICE_URLS: dict[str, tuple[str, str]] = {
    "pt_BR-faber-medium": (
        "https://huggingface.co/rhasspy/piper-voices/resolve/main/pt/pt_BR/faber/medium/pt_BR-faber-medium.onnx",
        "https://huggingface.co/rhasspy/piper-voices/resolve/main/pt/pt_BR/faber/medium/pt_BR-faber-medium.onnx.json",
    ),
    "pt_BR-cadu-medium": (
        "https://huggingface.co/rhasspy/piper-voices/resolve/main/pt/pt_BR/cadu/medium/pt_BR-cadu-medium.onnx",
        "https://huggingface.co/rhasspy/piper-voices/resolve/main/pt/pt_BR/cadu/medium/pt_BR-cadu-medium.onnx.json",
    ),
    "pt_BR-jeff-medium": (
        "https://huggingface.co/rhasspy/piper-voices/resolve/main/pt/pt_BR/jeff/medium/pt_BR-jeff-medium.onnx",
        "https://huggingface.co/rhasspy/piper-voices/resolve/main/pt/pt_BR/jeff/medium/pt_BR-jeff-medium.onnx.json",
    ),
    "pt_BR-edresson-medium": (
        "https://huggingface.co/rhasspy/piper-voices/resolve/main/pt/pt_BR/edresson/medium/pt_BR-edresson-medium.onnx",
        "https://huggingface.co/rhasspy/piper-voices/resolve/main/pt/pt_BR/edresson/medium/pt_BR-edresson-medium.onnx.json",
    ),
}


def get_writable_piper_dir() -> Path:
    """Diretorio gravavel para baixar vozes Piper extras sob demanda."""
    if is_frozen():
        return get_user_data_dir() / "models" / "piper"
    return Path("models") / "piper"


def get_piper_model_paths(voice_name: str = DEFAULT_PIPER_VOICE) -> tuple[Path, Path]:
    """Retorna (model.onnx, model.onnx.json) da voz Piper (prioriza diretorio gravavel)."""
    clean = (voice_name or DEFAULT_PIPER_VOICE).strip()
    user_dir = get_writable_piper_dir()
    user_onnx = user_dir / f"{clean}.onnx"
    user_cfg = user_dir / f"{clean}.onnx.json"
    if user_onnx.is_file() and user_cfg.is_file():
        return user_onnx, user_cfg
    onnx_path = get_resource_path("models", "piper", f"{clean}.onnx")
    cfg_path = get_resource_path("models", "piper", f"{clean}.onnx.json")
    return onnx_path, cfg_path


def download_piper_voice(voice_name: str, timeout_sec: float = 45.0) -> tuple[Path, Path]:
    """Baixa uma voz oficial pt_BR do Piper com whitelist e escrita atomica."""
    clean = (voice_name or "").strip()
    urls = PIPER_VOICE_URLS.get(clean)
    if urls is None:
        raise ValueError(f"Voz Piper não autorizada: {clean}")
    onnx_url, cfg_url = urls
    target_dir = get_writable_piper_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    onnx_path = target_dir / f"{clean}.onnx"
    cfg_path = target_dir / f"{clean}.onnx.json"

    for url, dest in ((cfg_url, cfg_path), (onnx_url, onnx_path)):
        if dest.is_file() and dest.stat().st_size > 0:
            continue
        tmp = dest.with_suffix(dest.suffix + ".tmp")
        req = urllib.request.Request(url, headers={"User-Agent": "ApexAI"})
        try:
            with urllib.request.urlopen(req, timeout=timeout_sec) as resp, tmp.open("wb") as out:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    out.write(chunk)
            os.replace(tmp, dest)
        except Exception:
            if tmp.exists():
                try:
                    tmp.unlink()
                except OSError:
                    pass
            raise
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
