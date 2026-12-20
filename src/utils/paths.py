"""Resolução de caminhos para recursos empacotados e diretórios graváveis."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DIR_NAME = "OptiDesk"


def get_project_root() -> Path:
    """Retorna o diretório raiz do projeto em modo de desenvolvimento."""
    return Path(__file__).resolve().parents[2]


def get_resource_path(relative_path: str) -> Path:
    """Resolve o caminho de um recurso empacotado (PyInstaller) ou em dev.

    Args:
        relative_path: Caminho relativo a partir da raiz do projeto.

    Returns:
        Caminho absoluto para o recurso.
    """
    base_path = Path(getattr(sys, "_MEIPASS", get_project_root()))
    return base_path / relative_path


def _is_dir_writable(directory: Path) -> bool:
    """Verifica se é possível criar e remover um arquivo temporário no diretório."""
    try:
        directory.mkdir(parents=True, exist_ok=True)
        probe = directory / ".write_test.tmp"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def get_writable_base_dir() -> Path:
    """Retorna o diretório base gravável para logs, backups e sessões.

    Tenta usar a pasta do executável (ou raiz do projeto em dev). Caso não haja
    permissão de escrita, faz fallback para ``%LOCALAPPDATA%\\OptiDesk``.
    """
    candidate = (
        Path(sys.executable).resolve().parent
        if getattr(sys, "frozen", False)
        else get_project_root()
    )
    if _is_dir_writable(candidate):
        return candidate

    local_app_data = Path(os.environ.get("LOCALAPPDATA", str(Path.home())))
    fallback = local_app_data / APP_DIR_NAME
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


def get_logs_dir() -> Path:
    """Retorna e garante a existência do diretório de logs."""
    path = get_writable_base_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_backups_dir() -> Path:
    """Retorna e garante a existência do diretório de backups."""
    path = get_writable_base_dir() / "backups"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_sessions_dir() -> Path:
    """Retorna e garante a existência do diretório de sessões de benchmark."""
    path = get_writable_base_dir() / "sessions"
    path.mkdir(parents=True, exist_ok=True)
    return path
