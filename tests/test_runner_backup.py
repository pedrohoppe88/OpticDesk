"""Testes unitários para PowerShellRunner e BackupManager."""

from __future__ import annotations

import logging
from pathlib import Path

from src.core.backup import BackupManager
from src.core.runner import ExecutionResult, PowerShellRunner, decode_output_line


def test_runner_dry_run_does_not_execute() -> None:
    captured: list[str] = []
    runner = PowerShellRunner(logger=logging.getLogger("test_optidesk"))

    result = runner.run(
        "Remove-Item C:\\nao_existe",
        dry_run=True,
        on_output=captured.append,
    )

    assert result.dry_run is True
    assert result.success is True
    assert result.returncode == 0
    assert captured == ["[DRY-RUN] Remove-Item C:\\nao_existe"]


def test_runner_executes_simple_powershell_command() -> None:
    runner = PowerShellRunner(logger=logging.getLogger("test_optidesk"))
    result = runner.run("Write-Output 'optidesk-ok'", dry_run=False, timeout=15)

    assert result.dry_run is False
    assert result.success is True
    assert "optidesk-ok" in result.stdout


def test_backup_save_and_load_state(tmp_path: Path) -> None:
    runner = PowerShellRunner(logger=logging.getLogger("test_optidesk"))
    manager = BackupManager(runner=runner, backups_dir=tmp_path)

    states = {"transparencia": "1", "hags": "2", "limpeza_temp": None}
    saved_path = manager.save_state_backup("2026-12-19_2210", states, dry_run=False)

    assert saved_path.exists()
    loaded = manager.load_state_backup("2026-12-19_2210")
    assert loaded == states


def test_backup_dry_run_does_not_write_file(tmp_path: Path) -> None:
    runner = PowerShellRunner(logger=logging.getLogger("test_optidesk"))
    manager = BackupManager(runner=runner, backups_dir=tmp_path)

    target = manager.save_state_backup("2026-12-19_2210", {"a": "1"}, dry_run=True)
    assert not target.exists()


def test_restore_point_failure_is_non_blocking(tmp_path: Path, monkeypatch) -> None:
    runner = PowerShellRunner(logger=logging.getLogger("test_optidesk"))

    def fake_run(*args, **kwargs) -> ExecutionResult:
        return ExecutionResult(
            command="Checkpoint-Computer",
            returncode=1,
            stdout="",
            dry_run=False,
        )

    monkeypatch.setattr(runner, "run", fake_run)
    manager = BackupManager(runner=runner, backups_dir=tmp_path)
    res = manager.create_restore_point(dry_run=False)

    assert res.success is False


def test_decode_output_line_falls_back_to_cp850() -> None:
    original = "Permissões e execução".encode("cp850")

    assert decode_output_line(original) == "Permissões e execução"
