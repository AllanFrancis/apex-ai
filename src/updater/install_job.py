from __future__ import annotations

from collections.abc import Callable
import logging
import threading
from typing import Any

from src.updater import updater
from src.updater.updater import ReleaseInfo
from src.version import is_frozen

logger = logging.getLogger(__name__)


def can_install(release: ReleaseInfo | None) -> bool:
    """So o app empacotado se atualiza; do codigo-fonte, o instalador criaria outra copia."""
    return bool(is_frozen() and release is not None and release.installer_url and release.manifest_url)


class UpdateInstallJob:
    """Baixa, confere e abre o instalador em segundo plano, uma vez por vez, contando o andamento."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._status: dict[str, Any] = {"phase": "idle", "stage": "", "progress_pct": None, "error": None}

    def status(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._status)

    def _set(self, **changes: Any) -> None:
        with self._lock:
            self._status.update(changes)

    def start(self, on_installer_open: Callable[[], None] | None) -> bool:
        """False se ja houver uma instalacao em andamento ou concluida."""
        with self._lock:
            if self._status["phase"] in ("running", "done"):
                return False
            self._status = {"phase": "running", "stage": "Procurando a versão nova...", "progress_pct": None, "error": None}
        threading.Thread(target=self._run, args=(on_installer_open,), name="ApexAIUpdater", daemon=True).start()
        return True

    def _run(self, on_installer_open: Callable[[], None] | None) -> None:
        try:
            # A versao vem da release oficial, consultada agora, nunca de quem pediu
            found = updater.check_for_updates()
            if found.error:
                raise RuntimeError(found.error)
            if not found.update_available or found.release is None:
                raise RuntimeError("Você já está na versão mais recente.")
            if not can_install(found.release):
                raise RuntimeError("Esta release não pode ser instalada por aqui. Baixe pela página do GitHub.")
            installer = updater.download_and_verify_update(
                found.release,
                on_stage=lambda text: self._set(stage=text, progress_pct=None),
                on_progress=lambda done, total: self._set(progress_pct=min(100, done * 100 // total) if total else None),
            )
            self._set(stage="Assinatura confirmada. Abrindo o instalador...", progress_pct=100)
            updater.launch_verified_installer(installer)
        except Exception as exc:
            logger.warning("Atualizacao nao instalada: %s", exc)
            self._set(phase="error", error=str(exc), progress_pct=None)
            return
        self._set(phase="done", stage="O app vai fechar e reabrir atualizado.")
        if on_installer_open is not None:
            on_installer_open()
