"""Testes de persistência de logs por execução."""

from __future__ import annotations

import logging
from pathlib import Path

from src.core.logger import create_execution_file_handler


def test_execution_file_handler_persists_session_logs(tmp_path: Path) -> None:
    logger = logging.getLogger("test_execution_log")
    logger.setLevel(logging.INFO)
    handler = create_execution_file_handler("2026-12-19_230000_123456", tmp_path)
    logger.addHandler(handler)
    try:
        logger.info("execução de teste")
    finally:
        logger.removeHandler(handler)
        handler.close()

    log_path = tmp_path / "execution_2026-12-19_230000_123456.log"
    assert log_path.exists()
    assert "execução de teste" in log_path.read_text(encoding="utf-8")


def test_execution_file_handler_rejects_empty_session_id(tmp_path: Path) -> None:
    try:
        create_execution_file_handler("///", tmp_path)
    except ValueError as exc:
        assert "identificador" in str(exc)
    else:
        raise AssertionError("Esperava-se rejeição de identificador vazio.")
