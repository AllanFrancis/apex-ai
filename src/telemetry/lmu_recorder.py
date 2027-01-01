"""Grava fotografias do `LMU_Data` para virarem dado de teste (telemetria/fotografia-do-lmu).

    python -m src.telemetry.lmu_recorder --out data/lmu_frames --count 20 --interval 1

Use so em sessao offline contra a IA. O repositorio e publico: o que identifica alguem sai antes de ir ao disco.
"""

from __future__ import annotations

import argparse
import ctypes
import gzip
from pathlib import Path
import time

from src.telemetry.lmu_client import LMUMemory, UnknownLayout, check_frame
from src.telemetry.lmu_shared_memory import LMUObjectOut


def anonymize(data: LMUObjectOut) -> LMUObjectOut:
    """Tira da fotografia, no lugar, nomes de pessoas, SteamID, servidor, caminhos do disco e o texto de resultados."""
    ctypes.memset(ctypes.byref(data.paths), 0, ctypes.sizeof(data.paths))
    scoring, info = data.scoring, data.scoring.scoringInfo
    ctypes.memset(ctypes.byref(scoring, type(scoring).scoringStream.offset), 0, type(scoring).scoringStream.size)
    info.mPlayerName = b""
    info.mPlrFileName = b""
    info.mServerName = b"Servidor" if info.mServerName else b""
    info.mServerPublicIP = 0
    info.mServerPort = 0
    for number, car in enumerate(scoring.vehScoringInfo, start=1):
        if car.mDriverName:
            car.mDriverName = f"Piloto {number:02d}".encode()
        if car.mIsPlayer:
            info.mPlayerName = car.mDriverName
        car.mSteamID = 0
    # Texto menor que o antigo deixa o resto do antigo depois do zero: zera a sobra
    for struct in (info, *scoring.vehScoringInfo):
        for name in ("mPlayerName", "mPlrFileName", "mServerName", "mDriverName"):
            if hasattr(struct, name):
                field = getattr(type(struct), name)
                used = len(getattr(struct, name))
                ctypes.memset(ctypes.byref(struct, field.offset + used), 0, field.size - used)
    return data


def save_frame(data: LMUObjectOut, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(gzip.compress(bytes(anonymize(data)), mtime=0))


def load_frame(path: Path) -> LMUObjectOut:
    return LMUObjectOut.from_buffer_copy(gzip.decompress(path.read_bytes()))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Grava fotografias anonimas da telemetria do Le Mans Ultimate")
    parser.add_argument("--out", type=Path, default=Path("data/lmu_frames"))
    parser.add_argument("--count", type=int, default=10)
    parser.add_argument("--interval", type=float, default=1.0, help="Segundos entre uma e outra")
    args = parser.parse_args(argv)
    try:
        memory = LMUMemory.open()
        if memory is None:
            print('O LMU nao esta publicando a telemetria: abra o jogo com "Enable Plugins" ligado.')
            return 1
        try:
            for index in range(max(1, args.count)):
                data = memory.read()
                if not check_frame(data):
                    print("Entre numa sessao antes de gravar.")
                    return 1
                target = args.out / f"{time.strftime('%Y%m%d_%H%M%S')}_{index:03d}.bin.gz"
                save_frame(data, target)
                print(target)
                time.sleep(max(0.0, args.interval))
        finally:
            memory.close()
    except UnknownLayout as exc:
        print(f"Memoria do LMU nao reconhecida ({exc}).")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
