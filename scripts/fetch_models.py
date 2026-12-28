from __future__ import annotations

import argparse
from pathlib import Path
import sys
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
MODELS_DIR = ROOT / "models"

PIPER_BASE_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/pt/pt_BR/faber/medium"
PIPER_FILES = (
    ("pt_BR-faber-medium.onnx", 50 * 1024 * 1024),
    ("pt_BR-faber-medium.onnx.json", 1024),
)

WHISPER_REPO_ID = "Systran/faster-whisper-base"
WHISPER_DIR = MODELS_DIR / "whisper" / "base"


def _download_file(url: str, dest: Path, min_bytes: int) -> None:
    if dest.is_file() and dest.stat().st_size >= min_bytes:
        print(f"[OK] {dest.relative_to(ROOT)} ja existe ({dest.stat().st_size / (1024 * 1024):.2f} MB).")
        return

    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    print(f"[BAIXANDO] {url} -> {dest.relative_to(ROOT)}...", flush=True)
    req = urllib.request.Request(url, headers={"User-Agent": "ApexAI-ModelFetcher/1.2.0"})
    with urllib.request.urlopen(req, timeout=180) as resp, tmp.open("wb") as fh:
        while True:
            chunk = resp.read(1024 * 1024)
            if not chunk:
                break
            fh.write(chunk)
    size = tmp.stat().st_size
    if size < min_bytes:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"Arquivo baixado incompleto ({size} bytes < {min_bytes}): {dest.name}")
    tmp.replace(dest)
    print(f"[OK] {dest.relative_to(ROOT)} salvo ({size / (1024 * 1024):.2f} MB).", flush=True)


def fetch_piper_model(force: bool = False) -> Path:
    piper_dir = MODELS_DIR / "piper"
    for filename, min_bytes in PIPER_FILES:
        dest = piper_dir / filename
        if force and dest.exists():
            dest.unlink()
        _download_file(f"{PIPER_BASE_URL}/{filename}", dest, min_bytes=min_bytes)
    return piper_dir / "pt_BR-faber-medium.onnx"


def fetch_whisper_model(force: bool = False) -> Path:
    model_bin = WHISPER_DIR / "model.bin"
    if not force and model_bin.is_file() and model_bin.stat().st_size >= 100 * 1024 * 1024:
        print(
            f"[OK] {model_bin.relative_to(ROOT)} ja existe "
            f"({model_bin.stat().st_size / (1024 * 1024):.2f} MB)."
        )
        return WHISPER_DIR

    from huggingface_hub import snapshot_download

    WHISPER_DIR.mkdir(parents=True, exist_ok=True)
    print(f"[BAIXANDO] {WHISPER_REPO_ID} -> {WHISPER_DIR.relative_to(ROOT)}...", flush=True)
    snapshot_download(
        repo_id=WHISPER_REPO_ID,
        local_dir=str(WHISPER_DIR),
        ignore_patterns=["*.md", ".gitattributes"],
        force_download=force,
    )
    if not model_bin.is_file() or model_bin.stat().st_size < 100 * 1024 * 1024:
        raise RuntimeError(f"model.bin ausente ou incompleto em {WHISPER_DIR}")
    print(
        f"[OK] {WHISPER_DIR.relative_to(ROOT)} pronto "
        f"(model.bin = {model_bin.stat().st_size / (1024 * 1024):.2f} MB).",
        flush=True,
    )
    return WHISPER_DIR


def ensure_all_models(force: bool = False) -> tuple[Path, Path]:
    piper_onnx = fetch_piper_model(force=force)
    whisper_dir = fetch_whisper_model(force=force)
    return piper_onnx, whisper_dir


def main() -> int:
    parser = argparse.ArgumentParser(description="Baixa modelos offline Piper TTS e faster-whisper para o Apex AI")
    parser.add_argument("--force", action="store_true", help="Rebaixa todos os arquivos mesmo se ja existirem")
    args = parser.parse_args()
    piper_onnx, whisper_dir = ensure_all_models(force=args.force)
    print(f"\nModelos prontos:\n  Piper  : {piper_onnx}\n  Whisper: {whisper_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
