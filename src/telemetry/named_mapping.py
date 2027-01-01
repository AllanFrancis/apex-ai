"""Leitura de memoria compartilhada nomeada do Windows, so de mapeamento que ja existe.

`mmap.mmap` com nome CRIA o mapeamento quando ele falta; `OpenFileMapping` falha, e e isso que diz se o jogo
publicou o dele.
"""

from __future__ import annotations

import ctypes
import sys

_FILE_MAP_READ = 0x0004


class NamedMapping:
    """Vista somente leitura de um mapeamento publicado por outro programa."""

    def __init__(self, handle: int, view: int, size: int) -> None:
        self._handle = handle
        self._view = view
        self.size = size

    @classmethod
    def open(cls, name: str, size: int) -> NamedMapping | None:
        """Abre os primeiros `size` bytes; None quando ninguem o publicou ou ele e menor que isso."""
        if sys.platform != "win32":
            return None
        k32 = _kernel32()
        handle = k32.OpenFileMappingW(_FILE_MAP_READ, False, name)
        if not handle:
            return None
        view = k32.MapViewOfFile(handle, _FILE_MAP_READ, 0, 0, size)
        if not view:
            k32.CloseHandle(handle)
            return None
        return cls(handle, view, size)

    def read(self, offset: int = 0, size: int | None = None) -> bytes:
        """Copia de um trecho; fora da vista aberta e erro de quem chama."""
        length = self.size - offset if size is None else size
        if not self._view or offset < 0 or length < 0 or offset + length > self.size:
            raise ValueError("trecho fora do mapeamento aberto")
        return ctypes.string_at(self._view + offset, length)

    def close(self) -> None:
        if self._view:
            k32 = _kernel32()
            k32.UnmapViewOfFile(self._view)
            k32.CloseHandle(self._handle)
            self._view = self._handle = 0


def read_named_mapping(name: str, size: int) -> bytes | None:
    """Uma copia dos primeiros `size` bytes, ou None se o mapeamento nao existe."""
    mapping = NamedMapping.open(name, size)
    if mapping is None:
        return None
    try:
        return mapping.read()
    finally:
        mapping.close()


def _kernel32() -> ctypes.WinDLL:
    from ctypes import wintypes as wt

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenFileMappingW.argtypes = [wt.DWORD, wt.BOOL, wt.LPCWSTR]
    k32.OpenFileMappingW.restype = wt.HANDLE
    k32.MapViewOfFile.argtypes = [wt.HANDLE, wt.DWORD, wt.DWORD, wt.DWORD, ctypes.c_size_t]
    k32.MapViewOfFile.restype = ctypes.c_void_p
    k32.UnmapViewOfFile.argtypes = [ctypes.c_void_p]
    k32.CloseHandle.argtypes = [wt.HANDLE]
    return k32
