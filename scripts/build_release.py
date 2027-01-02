from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

from PIL import Image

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
from scripts import fetch_models


def _run(cmd: list[str], cwd: Path = ROOT) -> None:
    print(f"\n>>> {' '.join(cmd)}", flush=True)
    subprocess.run(cmd, cwd=str(cwd), check=True)


def _zip_directory(src_dir: Path, zip_path: Path, *, root_folder: str | None = None) -> None:
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for file_path in sorted(src_dir.rglob("*")):
            if file_path.is_file():
                rel = file_path.relative_to(src_dir)
                arcname = Path(root_folder) / rel if root_folder else rel
                zf.write(file_path, arcname)


def _find_inno_setup_compiler() -> Path:
    in_path = shutil.which("ISCC") or shutil.which("ISCC.exe")
    if in_path:
        return Path(in_path)
    local_app = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    candidates = [
        local_app / "Programs" / "Inno Setup 6" / "ISCC.exe",
        Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
        Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
    ]
    for cand in candidates:
        if cand.is_file():
            return cand
    raise FileNotFoundError(
        "Inno Setup 6 (ISCC.exe) nao encontrado. Instale com: winget install JRSoftware.InnoSetup"
    )


def _parse_version_tuple(version: str) -> tuple[int, int, int, int]:
    parts = [int(p) for p in version.split(".") if p.isdigit()]
    while len(parts) < 4:
        parts.append(0)
    return (parts[0], parts[1], parts[2], parts[3])


def _write_pyinstaller_version_file(dest: Path, version: str) -> Path:
    """Gera metadados PE oficiais (VS_VERSION_INFO) embutidos no ApexAI.exe."""
    v = _parse_version_tuple(version)
    v_str = f"{v[0]}.{v[1]}.{v[2]}.{v[3]}"
    content = f"""# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={v},
    prodvers={v},
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo(
      [
        StringTable(
          '040904B0',
          [
            StringStruct('CompanyName', 'Paddock 47 / Apex AI'),
            StringStruct('FileDescription', 'Apex AI — Engenheiro de Corrida para iRacing e Le Mans Ultimate'),
            StringStruct('FileVersion', '{v_str}'),
            StringStruct('InternalName', 'ApexAI'),
            StringStruct('LegalCopyright', 'Copyright (C) 2026 Paddock 47 / Apex AI (MIT)'),
            StringStruct('OriginalFilename', 'ApexAI.exe'),
            StringStruct('ProductName', 'Apex AI'),
            StringStruct('ProductVersion', '{version}'),
          ]
        )
      ]
    ),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(content, encoding="utf-8")
    return dest


def _generate_wizard_bmps(logo_path: Path, work_dir: Path) -> tuple[Path, Path]:
    """Gera bitmaps modernos escuros do assistente Inno Setup a partir da logo oficial."""
    bg = (9, 12, 16)
    with Image.open(logo_path) as raw:
        logo = raw.convert("RGBA")

        large_w, large_h = 164, 314
        large = Image.new("RGB", (large_w, large_h), bg)
        l_copy = logo.copy()
        l_copy.thumbnail((128, 128), Image.Resampling.LANCZOS)
        large.paste(l_copy, ((large_w - l_copy.width) // 2, (large_h - l_copy.height) // 2 - 20), l_copy)
        large_path = work_dir / "wizard_large.bmp"
        large.save(large_path, format="BMP")

        small_w, small_h = 55, 58
        small = Image.new("RGB", (small_w, small_h), bg)
        s_copy = logo.copy()
        s_copy.thumbnail((48, 48), Image.Resampling.LANCZOS)
        small.paste(s_copy, ((small_w - s_copy.width) // 2, (small_h - s_copy.height) // 2), s_copy)
        small_path = work_dir / "wizard_small.bmp"
        small.save(small_path, format="BMP")

    return large_path, small_path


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

    # O que vai para o instalador e conferido pelo SHA-256 da revisao fixada, nao pelo tamanho.
    fetch_models.verify_models(staged_dir)
    return staged_dir


def _stage_default_settings(work_dir: Path) -> Path:
    """Copia para o pacote so a configuracao padrao versionada; o settings.yaml da maquina nunca entra."""
    default_cfg_src = ROOT / "config" / "settings.default.yaml"
    if not default_cfg_src.is_file():
        raise FileNotFoundError(
            f"Configuracao padrao ausente em {default_cfg_src}. Sem ela a build nao tem o que empacotar: "
            "o config/settings.yaml da maquina guarda preferencias pessoais e nao serve de reserva."
        )
    clean_settings = work_dir / "config" / "settings.default.yaml"
    clean_settings.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(default_cfg_src, clean_settings)
    return clean_settings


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


def build_release(*, local: bool = False) -> Path:
    """Gera a release oficial assinada ou, com local=True, so o instalador sem assinatura para uso proprio.

    A build local nao leva build_integrity.json: o app a identifica como "Build nao oficial".
    """
    version = __version__
    priv_key = ROOT / ".signing_keys" / "apex_ai_release.pem"
    if not local and not priv_key.is_file():
        raise FileNotFoundError(
            f"Chave privada Ed25519 ausente em {priv_key}. Gere-a antes de assinar a release oficial. "
            "Para um instalador de uso proprio, sem assinatura, use --local."
        )

    ico_path = ROOT / "assets" / "branding" / "apex_ai.ico"
    logo_path = ROOT / "assets" / "branding" / "apex_ai_logo.png"
    banner_path = ROOT / "assets" / "branding" / "apex_ai_banner.png"
    if not ico_path.is_file() or not banner_path.is_file() or not logo_path.is_file():
        raise FileNotFoundError("Logo (.ico/.png) ou banner (.png) nao encontrados em assets/branding/.")

    iscc_exe = _find_inno_setup_compiler()
    iss_script = ROOT / "scripts" / "apex_ai_installer.iss"
    if not iss_script.is_file():
        raise FileNotFoundError(f"Script Inno Setup ausente em {iss_script}")

    out_dir = ROOT / "builds" / f"v{version}"
    work_dir = ROOT / "build" / (f"local_v{version}" if local else f"release_v{version}")
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    py = sys.executable

    # Garante modelos offline (Piper pt-BR + faster-whisper base) presentes antes do empacotamento
    models_dir = ROOT / "models"
    stale = fetch_models.stale_models(models_dir)
    if stale:
        print(f"\n>>> Baixando modelos da revisao fixada (ausentes ou diferentes: {', '.join(stale)})...", flush=True)
        _run([py, str(ROOT / "scripts" / "fetch_models.py")])

    staged_models = _stage_default_models(models_dir, work_dir / "models")

    clean_settings = _stage_default_settings(work_dir)

    frontend_dist = ROOT / "frontend" / "dist"
    if not (frontend_dist / "index.html").is_file():
        raise FileNotFoundError(
            f"Build do frontend ausente em {frontend_dist}. Execute 'npm run build' em frontend/ antes de gerar a release."
        )

    # 1) Empacota o aplicativo principal standalone (ApexAI.exe + _internal com Python + libs + modelos offline + UI v2)
    app_dist = work_dir / "app_dist"
    app_build = work_dir / "app_build"
    version_file = _write_pyinstaller_version_file(work_dir / "apex_ai_version_info.txt", version)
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
            "--version-file",
            str(version_file),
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

    if not local:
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

        # 3) Gera pacote portatil oficial (ApexAI-Portable-<version>.zip) como alternativa sem instalador .exe
        portable_zip = out_dir / f"ApexAI-Portable-{version}.zip"
        print(f"\n>>> Gerando pacote portatil {apex_dir} -> {portable_zip}...", flush=True)
        _zip_directory(apex_dir, portable_zip, root_folder="ApexAI")

    # 4) Compila instalador nativo profissional com Inno Setup 6 (zero PyInstaller --onefile / zero PowerShell)
    setup_name = f"ApexAI-Setup-{version}" + ("-local" if local else "")
    icon_hash = hashlib.sha256(ico_path.read_bytes()).hexdigest()[:8]
    wizard_large, wizard_small = _generate_wizard_bmps(logo_path, work_dir)
    _run(
        [
            str(iscc_exe),
            f"/DAppVersion={version}",
            f"/DSourceDir={apex_dir}",
            f"/DOutputDir={out_dir}",
            f"/DOutputBaseFilename={setup_name}",
            f"/DIconFile={ico_path}",
            f"/DIconHash={icon_hash}",
            f"/DWizardImageFile={wizard_large}",
            f"/DWizardSmallImageFile={wizard_small}",
            str(iss_script),
        ]
    )

    installer_exe = out_dir / f"{setup_name}.exe"
    if not installer_exe.is_file():
        raise RuntimeError(f"Instalador nao foi gerado em {installer_exe}")

    if local:
        size_mb = installer_exe.stat().st_size / (1024 * 1024)
        print(f"\n>>> BUILD LOCAL CONCLUIDA, SEM ASSINATURA (v{version}): {installer_exe} ({size_mb:.1f} MB)")
        return installer_exe

    # 5) Gera release_manifest.json assinado com Ed25519 + SHA256SUMS.txt
    installer_sha256 = sha256_file(installer_exe)
    portable_sha256 = sha256_file(portable_zip)
    release_manifest = sign_manifest(
        {
            "app": "Apex AI",
            "version": version,
            "installer_filename": installer_exe.name,
            "installer_size_bytes": installer_exe.stat().st_size,
            "installer_sha256": installer_sha256,
            "portable_filename": portable_zip.name,
            "portable_size_bytes": portable_zip.stat().st_size,
            "portable_sha256": portable_sha256,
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
        f"{portable_sha256}  {portable_zip.name}\n"
        f"{exe_sha256}  ApexAI.exe\n",
        encoding="utf-8",
    )

    # 6) Auto-validacao criptografica final
    sig_ok, sig_msg = verify_manifest_signature(release_manifest, OFFICIAL_PUBLIC_KEY_B64)
    assert sig_ok, f"Falha na verificacao da assinatura: {sig_msg}"
    assert verify_file_integrity(installer_exe, installer_sha256), "Falha no SHA-256 do instalador!"
    assert verify_file_integrity(portable_zip, portable_sha256), "Falha no SHA-256 do pacote portatil!"
    assert verify_file_integrity(apex_exe, exe_sha256), "Falha no SHA-256 do ApexAI.exe!"

    size_mb = installer_exe.stat().st_size / (1024 * 1024)
    port_mb = portable_zip.stat().st_size / (1024 * 1024)
    print("\n============================================================")
    print(f"  BUILD OFICIAL CONCLUIDA E ASSINADA (v{version})")
    print("============================================================")
    print(f"  Instalador : {installer_exe} ({size_mb:.1f} MB)")
    print(f"  Portatil   : {portable_zip} ({port_mb:.1f} MB)")
    print(f"  Manifesto  : {manifest_path}")
    print(f"  Checksums  : {sums_path}")
    print(f"  Assinatura : {sig_msg}")
    print("============================================================")
    return installer_exe


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Gera o instalador do Apex AI.")
    parser.add_argument(
        "--local",
        action="store_true",
        help="gera so o instalador, sem assinatura oficial, para uso proprio",
    )
    build_release(local=parser.parse_args().local)
