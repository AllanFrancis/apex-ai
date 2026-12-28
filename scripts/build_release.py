from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.updater.integrity import (
    OFFICIAL_PUBLIC_KEY_B64,
    sha256_file,
    sign_manifest,
    verify_file_integrity,
    verify_manifest_signature,
)
from src.version import __version__


def _run(cmd: list[str], cwd: Path = ROOT) -> None:
    print(f"\n>>> {' '.join(cmd)}", flush=True)
    subprocess.run(cmd, cwd=str(cwd), check=True)


def _zip_directory(src_dir: Path, zip_path: Path) -> None:
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for file_path in sorted(src_dir.rglob("*")):
            if file_path.is_file():
                zf.write(file_path, file_path.relative_to(src_dir))


def _stage_default_models(models_dir: Path, staged_dir: Path) -> Path:
    """Copia apenas os modelos offline padrao (faber + whisper base), ignorando vozes extras e cache."""
    piper_dst = staged_dir / "piper"
    whisper_dst = staged_dir / "whisper" / "base"
    piper_dst.mkdir(parents=True, exist_ok=True)
    whisper_dst.mkdir(parents=True, exist_ok=True)

    for name in ("pt_BR-faber-medium.onnx", "pt_BR-faber-medium.onnx.json"):
        src = models_dir / "piper" / name
        if not src.is_file():
            raise FileNotFoundError(f"Modelo Piper padrao ausente: {src}")
        shutil.copy2(src, piper_dst / name)

    for name in ("config.json", "model.bin", "tokenizer.json", "vocabulary.txt"):
        src = models_dir / "whisper" / "base" / name
        if not src.is_file():
            raise FileNotFoundError(f"Arquivo Whisper base ausente: {src}")
        shutil.copy2(src, whisper_dst / name)

    return staged_dir


def _dir_size(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    if path.is_dir():
        return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())
    return 0


def _prune_frozen_app(apex_dir: Path) -> int:
    """Remove dados/binarios nao utilizados no bundle congelado (Windows pt-BR)."""
    internal = apex_dir / "_internal"
    targets: list[Path] = [
        internal / "speech_recognition" / "pocketsphinx-data",
        internal / "speech_recognition" / "flac-linux-x86",
        internal / "speech_recognition" / "flac-linux-x86_64",
        internal / "speech_recognition" / "flac-mac",
        internal / "piper_tts" / "hebrew",
        internal / "piper_tts" / "tashkeel",
        internal / "piper_tts" / "lithuanian",
        internal / "piper_tts" / "espeak-ng-data" / "ru_dict",
        internal / "piper_tts" / "espeak-ng-data" / "cmn_dict",
        internal / "piper_tts" / "espeak-ng-data" / "yue_dict",
        internal / "piper_tts" / "espeak-ng-data" / "lb_dict",
        internal / "PySide6" / "opengl32sw.dll",
        internal / "hf_xet",
    ]
    targets.extend(sorted((internal / "PIL").glob("_avif*.pyd")))

    removed_bytes = 0
    for target in targets:
        if not target.exists():
            continue
        size = _dir_size(target)
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()
        removed_bytes += size
        print(f"  [PRUNE] -{size / (1024 * 1024):5.1f} MB  {target.relative_to(apex_dir)}", flush=True)
    return removed_bytes


def build_release() -> Path:
    version = __version__
    priv_key = ROOT / ".signing_keys" / "apex_ai_release.pem"
    if not priv_key.is_file():
        raise FileNotFoundError(
            f"Chave privada Ed25519 ausente em {priv_key}. Gere-a antes de assinar a release oficial."
        )

    ico_path = ROOT / "assets" / "branding" / "apex_ai.ico"
    banner_path = ROOT / "assets" / "branding" / "apex_ai_banner.png"
    if not ico_path.is_file() or not banner_path.is_file():
        raise FileNotFoundError("Logo (.ico) ou banner (.png) nao encontrados em assets/branding/.")

    out_dir = ROOT / "builds" / f"v{version}"
    work_dir = ROOT / "build" / f"release_v{version}"
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    py = sys.executable

    # Garante modelos offline (Piper pt-BR + faster-whisper base) presentes antes do empacotamento
    models_dir = ROOT / "models"
    if not (models_dir / "piper" / "pt_BR-faber-medium.onnx").is_file() or not (
        models_dir / "whisper" / "base" / "model.bin"
    ).is_file():
        print("\n>>> Baixando modelos offline obrigatorios para embutir no instalador...", flush=True)
        _run([py, str(ROOT / "scripts" / "fetch_models.py")])

    staged_models = _stage_default_models(models_dir, work_dir / "models")

    # Usa sempre a configuracao padrao limpa versionada (evita empacotar preferencias pessoais do dev)
    clean_settings = work_dir / "config" / "settings.default.yaml"
    clean_settings.parent.mkdir(parents=True, exist_ok=True)
    default_cfg_src = ROOT / "config" / "settings.default.yaml"
    if default_cfg_src.is_file():
        shutil.copy2(default_cfg_src, clean_settings)
    else:
        try:
            raw_cfg = subprocess.check_output(
                ["git", "show", "HEAD:config/settings.yaml"],
                cwd=str(ROOT),
            )
            clean_settings.write_bytes(raw_cfg)
        except Exception:
            shutil.copy2(ROOT / "config" / "settings.yaml", clean_settings)

    frontend_dist = ROOT / "frontend" / "dist"
    if not (frontend_dist / "index.html").is_file():
        raise FileNotFoundError(
            f"Build do frontend ausente em {frontend_dist}. Execute 'npm run build' em frontend/ antes de gerar a release."
        )

    # 1) Empacota o aplicativo principal standalone (ApexAI.exe + _internal com Python + libs + modelos offline + UI v2)
    app_dist = work_dir / "app_dist"
    app_build = work_dir / "app_build"
    _run(
        [
            py,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--onedir",
            "--windowed",
            "--name",
            "ApexAI",
            "--icon",
            str(ico_path),
            "--distpath",
            str(app_dist),
            "--workpath",
            str(app_build),
            "--specpath",
            str(work_dir),
            "--add-data",
            f"{ROOT / 'assets'};assets",
            "--add-data",
            f"{ROOT / 'docs' / 'images'};docs/images",
            "--add-data",
            f"{clean_settings};config",
            "--add-data",
            f"{ROOT / 'obs'};obs",
            "--add-data",
            f"{frontend_dist};frontend/dist",
            "--add-data",
            f"{staged_models};models",
            "--exclude-module",
            "hf_xet",
            "--hidden-import",
            "pynput.keyboard._win32",
            "--hidden-import",
            "pynput.mouse._win32",
            "--hidden-import",
            "speech_recognition",
            "--hidden-import",
            "edge_tts",
            "--hidden-import",
            "av",
            "--hidden-import",
            "irsdk",
            "--hidden-import",
            "piper",
            "--hidden-import",
            "piper_tts",
            "--hidden-import",
            "faster_whisper",
            "--hidden-import",
            "onnxruntime",
            "--hidden-import",
            "ctranslate2",
            "--hidden-import",
            "tokenizers",
            "--hidden-import",
            "webview",
            "--hidden-import",
            "webview.platforms.winforms",
            "--hidden-import",
            "webview.platforms.edgechromium",
            "--hidden-import",
            "clr",
            "--hidden-import",
            "proxy_tools",
            "--hidden-import",
            "bottle",
            "--hidden-import",
            "aiohttp",
            "--hidden-import",
            "pydantic",
            "--hidden-import",
            "requests",
            "--collect-all",
            "av",
            "--collect-all",
            "sounddevice",
            "--collect-all",
            "certifi",
            "--collect-all",
            "piper_tts",
            "--collect-all",
            "onnxruntime",
            "--collect-all",
            "faster_whisper",
            "--collect-all",
            "ctranslate2",
            "--collect-all",
            "tokenizers",
            "--collect-all",
            "webview",
            "--collect-all",
            "pythonnet",
            "--collect-all",
            "clr_loader",
            "--collect-all",
            "pydantic",
            "--collect-all",
            "pydantic_core",
            "--collect-all",
            "aiohttp",
            str(ROOT / "src" / "main.py"),
        ]
    )

    apex_dir = app_dist / "ApexAI"
    apex_exe = apex_dir / "ApexAI.exe"
    if not apex_exe.is_file():
        raise RuntimeError(f"ApexAI.exe nao foi gerado em {apex_exe}")

    print("\n>>> Aplicando cortes de tamanho no bundle congelado...", flush=True)
    pruned_bytes = _prune_frozen_app(apex_dir)
    print(f">>> Total removido pelo prune: {pruned_bytes / (1024 * 1024):.1f} MB (descomprimido)", flush=True)

    # 2) Assina build_integrity.json (verificado pelo proprio ApexAI.exe ao abrir)
    exe_sha256 = sha256_file(apex_exe)
    built_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    build_integrity = sign_manifest(
        {
            "app": "Apex AI",
            "version": version,
            "exe_filename": "ApexAI.exe",
            "exe_sha256": exe_sha256,
            "built_at": built_at,
        },
        priv_key,
    )
    (apex_dir / "build_integrity.json").write_text(
        json.dumps(build_integrity, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    # 3) Compacta o aplicativo assinado em apex_ai_payload.zip
    payload_zip = work_dir / "apex_ai_payload.zip"
    print(f"\n>>> Compactando {apex_dir} -> {payload_zip}...", flush=True)
    _zip_directory(apex_dir, payload_zip)
    ver_txt = work_dir / "payload_version.txt"
    ver_txt.write_text(version, encoding="utf-8")

    # 4) Empacota o Instalador grafico standalone (ApexAI-Setup-<version>.exe)
    setup_name = f"ApexAI-Setup-{version}"
    setup_build = work_dir / "setup_build"
    _run(
        [
            py,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--onefile",
            "--windowed",
            "--name",
            setup_name,
            "--icon",
            str(ico_path),
            "--distpath",
            str(out_dir),
            "--workpath",
            str(setup_build),
            "--specpath",
            str(work_dir),
            "--add-data",
            f"{payload_zip};.",
            "--add-data",
            f"{ver_txt};.",
            "--add-data",
            f"{ico_path};.",
            "--add-data",
            f"{banner_path};.",
            str(ROOT / "scripts" / "installer_gui.py"),
        ]
    )

    installer_exe = out_dir / f"{setup_name}.exe"
    if not installer_exe.is_file():
        raise RuntimeError(f"Instalador nao foi gerado em {installer_exe}")

    # 5) Gera release_manifest.json assinado com Ed25519 + SHA256SUMS.txt
    installer_sha256 = sha256_file(installer_exe)
    release_manifest = sign_manifest(
        {
            "app": "Apex AI",
            "version": version,
            "installer_filename": installer_exe.name,
            "installer_size_bytes": installer_exe.stat().st_size,
            "installer_sha256": installer_sha256,
            "exe_sha256": exe_sha256,
            "built_at": built_at,
        },
        priv_key,
    )
    manifest_path = out_dir / "release_manifest.json"
    manifest_path.write_text(
        json.dumps(release_manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    sums_path = out_dir / "SHA256SUMS.txt"
    sums_path.write_text(
        f"{installer_sha256}  {installer_exe.name}\n"
        f"{exe_sha256}  ApexAI.exe\n",
        encoding="utf-8",
    )

    # 6) Auto-validacao criptografica final
    sig_ok, sig_msg = verify_manifest_signature(release_manifest, OFFICIAL_PUBLIC_KEY_B64)
    assert sig_ok, f"Falha na verificacao da assinatura: {sig_msg}"
    assert verify_file_integrity(installer_exe, installer_sha256), "Falha no SHA-256 do instalador!"
    assert verify_file_integrity(apex_exe, exe_sha256), "Falha no SHA-256 do ApexAI.exe!"

    size_mb = installer_exe.stat().st_size / (1024 * 1024)
    print("\n============================================================")
    print(f"  BUILD OFICIAL CONCLUIDA E ASSINADA (v{version})")
    print("============================================================")
    print(f"  Instalador : {installer_exe} ({size_mb:.1f} MB)")
    print(f"  Manifesto  : {manifest_path}")
    print(f"  Checksums  : {sums_path}")
    print(f"  Assinatura : {sig_msg}")
    print("============================================================")
    return installer_exe


if __name__ == "__main__":
    build_release()
