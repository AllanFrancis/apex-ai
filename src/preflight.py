from __future__ import annotations

import importlib.util
import sys

MIN_PYTHON = (3, 11)

REQUIRED_PACKAGES: tuple[tuple[str, str], ...] = (
    ("yaml", "pyyaml"),
    ("dotenv", "python-dotenv"),
    ("rich", "rich"),
    ("google.genai", "google-genai"),
    ("edge_tts", "edge-tts"),
    ("av", "av"),
    ("sounddevice", "sounddevice"),
    ("numpy", "numpy"),
    ("PySide6", "PySide6"),
    ("speech_recognition", "SpeechRecognition"),
    ("pynput", "pynput"),
    ("onnxruntime", "onnxruntime"),
    ("piper", "piper-tts"),
    ("faster_whisper", "faster-whisper"),
    ("webview", "pywebview"),
    ("pydantic", "pydantic"),
    ("requests", "requests"),
    ("aiohttp", "aiohttp"),
    ("cryptography", "cryptography"),
)

# So o iRacing depende dela: sem ela o app abre no Le Mans Ultimate e no modo simulado
IRACING_PACKAGES: tuple[tuple[str, str], ...] = (("irsdk", "pyirsdk"),)


def find_missing_packages(packages: tuple[tuple[str, str], ...] = REQUIRED_PACKAGES) -> list[str]:
    missing: list[str] = []
    for module_name, pip_name in packages:
        try:
            spec = importlib.util.find_spec(module_name)
        except ModuleNotFoundError:
            spec = None
        if spec is None:
            missing.append(pip_name)
    return missing


def main(argv: list[str] | None = None) -> int:
    """Com `--iracing`, so responde se falta o pacote do iRacing (1), para o .bat tentar instala-lo."""
    if "--iracing" in (sys.argv[1:] if argv is None else argv):
        return 1 if find_missing_packages(IRACING_PACKAGES) else 0
    if sys.version_info < MIN_PYTHON:
        ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
        print(f"[ERRO] Python 3.11+ obrigatorio (encontrado: {ver}).")
        return 1

    missing = find_missing_packages()
    if missing:
        print("[ERRO] Dependencias ausentes na .venv: " + ", ".join(missing))
        return 2

    if find_missing_packages(IRACING_PACKAGES):
        print("[AVISO] pyirsdk ausente: o iRacing fica indisponivel; o Le Mans Ultimate e o modo simulado funcionam.")
        print("        Para usar o iRacing: .venv\\Scripts\\python.exe -m pip install -r requirements.txt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
