"""Leitura de memoria compartilhada nomeada do Windows, so de mapeamento que ja existe.

`mmap.mmap` com nome CRIA o mapeamento quando ele falta; `OpenFileMapping` falha, e e isso que diz se o jogo
publicou o dele.
"""

from __future__ import annotations

import ctypes
import sys

_FILE_MAP_READ = 0x0004
_PAGE = 4096


def page_rounded(size: int) -> int:
    """Tamanho que o Windows reserva de fato: paginas inteiras."""
    return (size + _PAGE - 1) // _PAGE * _PAGE


class NamedMapping:
    """Vista somente leitura de um mapeamento publicado por outro programa."""

    def __init__(self, handle: int, view: int, size: int) -> None:
        self._handle = handle
        self._view = view
        self.size = size

    @classmethod
    def open(cls, name: str, size: int) -> NamedMapping | None:
        """Abre os primeiros `size` bytes (0 = tudo, e `size` vira o tamanho publicado, em paginas).

        None quando ninguem o publicou ou ele e menor que isso.
        """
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
        return cls(handle, view, size or _region_size(k32, view))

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


def process_is_running(exe_name: str) -> bool:
    """Ha um processo com esse nome?"""
    return bool(process_ids(exe_name))


def process_ids(exe_name: str) -> set[int]:
    """Os processos com esse nome. Le so a lista de processos do Windows, sem abrir nenhum."""
    if sys.platform != "win32":
        return set()
    from ctypes import wintypes as wt

    class ProcessEntry(ctypes.Structure):
        _fields_ = [
            ("dwSize", wt.DWORD),
            ("cntUsage", wt.DWORD),
            ("th32ProcessID", wt.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wt.DWORD),
            ("cntThreads", wt.DWORD),
            ("th32ParentProcessID", wt.DWORD),
            ("pcPriClassBase", wt.LONG),
            ("dwFlags", wt.DWORD),
            ("szExeFile", wt.WCHAR * 260),
        ]

    k32 = _kernel32()
    k32.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
    k32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    k32.Process32FirstW.argtypes = [ctypes.c_void_p, ctypes.POINTER(ProcessEntry)]
    k32.Process32NextW.argtypes = [ctypes.c_void_p, ctypes.POINTER(ProcessEntry)]
    snapshot = k32.CreateToolhelp32Snapshot(0x2, 0)
    if snapshot is None or snapshot == ctypes.c_void_p(-1).value:
        return set()
    found: set[int] = set()
    try:
        entry = ProcessEntry(dwSize=ctypes.sizeof(ProcessEntry))
        more = k32.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            if entry.szExeFile.lower() == exe_name.lower():
                found.add(int(entry.th32ProcessID))
            more = k32.Process32NextW(snapshot, ctypes.byref(entry))
        return found
    finally:
        k32.CloseHandle(snapshot)


def _region_size(k32: ctypes.WinDLL, view: int) -> int:
    from ctypes import wintypes as wt

    class MemoryInfo(ctypes.Structure):
        _fields_ = [
            ("BaseAddress", ctypes.c_void_p),
            ("AllocationBase", ctypes.c_void_p),
            ("AllocationProtect", wt.DWORD),
            ("PartitionId", wt.WORD),
            ("RegionSize", ctypes.c_size_t),
            ("State", wt.DWORD),
            ("Protect", wt.DWORD),
            ("Type", wt.DWORD),
        ]

    k32.VirtualQuery.argtypes = [ctypes.c_void_p, ctypes.POINTER(MemoryInfo), ctypes.c_size_t]
    k32.VirtualQuery.restype = ctypes.c_size_t
    info = MemoryInfo()
    return int(info.RegionSize) if k32.VirtualQuery(view, ctypes.byref(info), ctypes.sizeof(info)) else 0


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
