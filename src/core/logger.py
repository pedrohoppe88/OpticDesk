"""Configuração centralizada de logs em arquivo e fila thread-safe para a UI."""

from __future__ import annotations

import logging
import queue
from datetime import datetime
from pathlib import Path

from src.utils.paths import get_logs_dir


class QueueLogHandler(logging.Handler):
    """Handler de logging que encaminha registros formatados para uma ``queue.Queue``."""

    def __init__(self, log_queue: queue.Queue[str]) -> None:
        super().__init__()
        self.log_queue = log_queue

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = self.format(record)
            self.log_queue.put_nowait(msg)
        except Exception:
            self.handleError(record)


def create_execution_file_handler(
    session_id: str,
    logs_dir: Path | None = None,
) -> logging.FileHandler:
    """Cria um handler de arquivo exclusivo para uma execução."""
    safe_session_id = "".join(
        character
        for character in session_id
        if character.isalnum() or character in {"-", "_"}
    )
    if not safe_session_id:
        raise ValueError("O identificador da execução não pode ser vazio.")

    directory = logs_dir or get_logs_dir()
    directory.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(
        directory / f"execution_{safe_session_id}.log",
        mode="a",
        encoding="utf-8",
    )
    handler.setFormatter(
        logging.Formatter(
            fmt="%(asctime)s [%(levelname)s] %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )
    return handler


def setup_logger(
    name: str = "optidesk",
    log_queue: queue.Queue[str] | None = None,
    level: int = logging.INFO,
) -> logging.Logger:
    """Configura e retorna o logger principal com saída em arquivo e fila opcional.

    Args:
        name: Nome do logger.
        log_queue: Fila opcional consumida pela interface gráfica.
        level: Nível mínimo de log.

    Returns:
        Instância configurada de ``logging.Logger``.
    """
    logger = logging.getLogger(name)
    logger.setLevel(level)
    logger.propagate = False

    if logger.handlers:
        logger.handlers.clear()

    formatter = logging.Formatter(
        fmt="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    log_file = get_logs_dir() / f"optidesk_{datetime.now():%Y-%m-%d}.log"
    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    if log_queue is not None:
        queue_handler = QueueLogHandler(log_queue)
        queue_handler.setFormatter(formatter)
        logger.addHandler(queue_handler)

    return logger
