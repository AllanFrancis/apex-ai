from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
MODELS_DIR = ROOT / "models"

# Os modelos embutidos vem de um commit fixo de cada repositorio, nunca de `main`.
# Para trocar de revisao: mude o commit e os SHA-256 juntos (API do Hugging Face,
# `.../api/models/<repo>/tree/<commit>`, campo `lfs.oid`, ou `sha256sum` do arquivo baixado).
PIPER_REPO_ID = "rhasspy/piper-voices"
PIPER_REVISION = "8d2c956a41f53fda9e69322732b123196795ab29"
PIPER_BASE_URL = f"https://huggingface.co/{PIPER_REPO_ID}/resolve/{PIPER_REVISION}/pt/pt_BR/faber/medium"
PIPER_FILES = ("pt_BR-faber-medium.onnx", "pt_BR-faber-medium.onnx.json")

WHISPER_REPO_ID = "Systran/faster-whisper-base"
WHISPER_REVISION = "ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66"
WHISPER_DIR = MODELS_DIR / "whisper" / "base"
WHISPER_FILES = ("config.json", "model.bin", "tokenizer.json", "vocabulary.txt")

# Caminho relativo a `models/` -> SHA-256 do arquivo naquela revisao.
MODEL_SHA256: dict[str, str] = {
    "piper/pt_BR-faber-medium.onnx": "75e913eb463db0b6ac7ddf68d3e4c9ac19ace36dc3b710a81039b448352b8ffc",
    "piper/pt_BR-faber-medium.onnx.json": "6b6801319e5a70aa4d75c63343515f55d1cd671ecd1ac511586bc16216812261",
    "whisper/base/config.json": "56a6d8110d311f19c8f0471e562832c7527f146b567275bfca59fcf7c184da9a",
    "whisper/base/model.bin": "d01c3014881c9c6f3133c182f3d2887eb6ca1c789a7538c5c007196857a0a6a9",
    "whisper/base/tokenizer.json": "fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab",
    "whisper/base/vocabulary.txt": "34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913",
}


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def model_matches(path: Path, expected_sha256: str) -> bool:
    """True so se o arquivo existe e tem exatamente o SHA-256 esperado."""
    return path.is_file() and file_sha256(path) == expected_sha256.lower()


def stale_models(models_dir: Path = MODELS_DIR) -> list[str]:
    """Arquivos de modelo que faltam ou diferem da revisao fixada, como caminhos relativos a `models_dir`."""
    return [rel for rel, sha in MODEL_SHA256.items() if not model_matches(models_dir / rel, sha)]


def verify_models(models_dir: Path = MODELS_DIR) -> None:
    """Recusa a pasta de modelos se algum dos arquivos fixados falta ou tem outro conteudo."""
    stale = stale_models(models_dir)
    if stale:
        raise RuntimeError(
            "Modelo ausente ou diferente da revisao fixada (SHA-256 nao confere): "
            + ", ".join(stale)
            + f" em {models_dir}"
        )


def _rel(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def _download_file(url: str, dest: Path, sha256: str) -> None:
    if model_matches(dest, sha256):
        print(f"[OK] {_rel(dest)} ja existe e confere ({dest.stat().st_size / (1024 * 1024):.2f} MB).")
        return

    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    print(f"[BAIXANDO] {url} -> {_rel(dest)}...", flush=True)
    req = urllib.request.Request(url, headers={"User-Agent": "ApexAI-ModelFetcher/2.0.0"})
    with urllib.request.urlopen(req, timeout=180) as resp, tmp.open("wb") as fh:
        while True:
            chunk = resp.read(1024 * 1024)
            if not chunk:
                break
            fh.write(chunk)
    size = tmp.stat().st_size
    got = file_sha256(tmp)
    if got != sha256.lower():
        tmp.unlink(missing_ok=True)
        raise RuntimeError(
            f"Arquivo baixado nao confere com a revisao fixada ({size} bytes, SHA-256 {got}, esperado {sha256}): "
            f"{dest.name}"
        )
    tmp.replace(dest)
    print(f"[OK] {_rel(dest)} salvo ({size / (1024 * 1024):.2f} MB).", flush=True)


def fetch_piper_model(force: bool = False, models_dir: Path = MODELS_DIR) -> Path:
    piper_dir = models_dir / "piper"
    for filename in PIPER_FILES:
        dest = piper_dir / filename
        if force and dest.exists():
            dest.unlink()
        _download_file(f"{PIPER_BASE_URL}/{filename}", dest, MODEL_SHA256[f"piper/{filename}"])
    return piper_dir / "pt_BR-faber-medium.onnx"


def fetch_whisper_model(force: bool = False, models_dir: Path = MODELS_DIR) -> Path:
    whisper_dir = models_dir / "whisper" / "base"
    expected = {name: MODEL_SHA256[f"whisper/base/{name}"] for name in WHISPER_FILES}
    wrong = [name for name, sha in expected.items() if force or not model_matches(whisper_dir / name, sha)]
    if not wrong:
        print(f"[OK] {_rel(whisper_dir)} ja existe e confere.")
        return whisper_dir

    from huggingface_hub import snapshot_download

    whisper_dir.mkdir(parents=True, exist_ok=True)
    # Arquivo que difere sai antes: com ele no lugar o hub pode dar o download como ja feito.
    for name in wrong:
        (whisper_dir / name).unlink(missing_ok=True)
    print(f"[BAIXANDO] {WHISPER_REPO_ID}@{WHISPER_REVISION[:12]} -> {_rel(whisper_dir)}...", flush=True)
    snapshot_download(
        repo_id=WHISPER_REPO_ID,
        revision=WHISPER_REVISION,
        local_dir=str(whisper_dir),
        allow_patterns=list(WHISPER_FILES),
        force_download=True,
    )
    still_wrong = [name for name, sha in expected.items() if not model_matches(whisper_dir / name, sha)]
    if still_wrong:
        for name in still_wrong:
            (whisper_dir / name).unlink(missing_ok=True)
        raise RuntimeError(
            f"Whisper baixado nao confere com a revisao fixada (SHA-256): {', '.join(still_wrong)} em {whisper_dir}"
        )
    print(f"[OK] {_rel(whisper_dir)} pronto e conferido.", flush=True)
    return whisper_dir


def ensure_all_models(force: bool = False) -> tuple[Path, Path]:
    piper_onnx = fetch_piper_model(force=force)
    whisper_dir = fetch_whisper_model(force=force)
    verify_models(MODELS_DIR)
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
