"""Testes unitários para PowerShellRunner e BackupManager."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest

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


def test_restore_saved_states_restores_all_registry_properties_in_dry_run(
    tmp_path: Path,
) -> None:
    runner = PowerShellRunner(logger=logging.getLogger("test_optidesk"))
    manager = BackupManager(runner=runner, backups_dir=tmp_path)
    manager.save_state_backup(
        "game-mode-session",
        {
            "game_mode": {
                "kind": "registry_group",
                "entries": [
                    {
                        "kind": "registry",
                        "path": r"HKCU:\Software\Microsoft\GameBar",
                        "name": "AllowAutoGameMode",
                        "existed": True,
                        "value": 0,
                        "type": "DWord",
                    },
                    {
                        "kind": "registry",
                        "path": r"HKCU:\Software\Microsoft\GameBar",
                        "name": "AutoGameModeEnabled",
                        "existed": False,
                    },
                ],
            },
            "game_dvr_off": {
                "kind": "registry_group",
                "entries": [
                    {
                        "kind": "registry",
                        "path": r"HKCU:\System\GameConfigStore",
                        "name": "GameDVR_Enabled",
                        "existed": True,
                        "value": 1,
                        "type": "DWord",
                    },
                    {
                        "kind": "registry",
                        "path": r"HKCU:\Software\Microsoft\Windows\CurrentVersion\GameDVR",
                        "name": "AppCaptureEnabled",
                        "existed": False,
                    },
                ],
            },
        },
    )

    results = manager.restore_saved_states("game-mode-session", dry_run=True)

    assert results["game_mode"].success
    assert results["game_mode"].dry_run
    assert "AllowAutoGameMode" in results["game_mode"].command
    assert "AutoGameModeEnabled" in results["game_mode"].command
    assert "New-ItemProperty" in results["game_mode"].command
    assert "-PropertyType DWord" in results["game_mode"].command
    assert "Remove-ItemProperty" in results["game_mode"].command
    assert results["game_dvr_off"].success
    assert "GameDVR_Enabled" in results["game_dvr_off"].command
    assert "AppCaptureEnabled" in results["game_dvr_off"].command


def test_capture_registry_property_does_not_treat_read_failure_as_absent(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runner = PowerShellRunner(logger=logging.getLogger("test_optidesk"))

    def failed_read(*args, **kwargs) -> ExecutionResult:
        return ExecutionResult(
            command="Get-ItemProperty",
            returncode=1,
            stdout="Access denied",
            dry_run=False,
        )

    monkeypatch.setattr(runner, "run", failed_read)
    manager = BackupManager(runner=runner, backups_dir=tmp_path)

    with pytest.raises(RuntimeError, match="Access denied"):
        manager.capture_registry_property(
            r"HKCU:\Software\Microsoft\GameBar",
            "AllowAutoGameMode",
        )


@pytest.mark.parametrize(
    ("stdout", "expected"),
    [
        (
            '{"existed":true,"value":0,"type":"DWord"}',
            {"existed": True, "value": 0, "type": "DWord"},
        ),
        ('{"existed":false}', {"existed": False}),
    ],
)
def test_capture_registry_property_preserves_actual_state(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    stdout: str,
    expected: dict[str, object],
) -> None:
    runner = PowerShellRunner(logger=logging.getLogger("test_optidesk"))
    monkeypatch.setattr(
        runner,
        "run",
        lambda command, **kwargs: ExecutionResult(
            command=command,
            returncode=0,
            stdout=stdout,
            dry_run=False,
        ),
    )
    manager = BackupManager(runner=runner, backups_dir=tmp_path)

    state = manager.capture_registry_property(
        r"HKCU:\Software\Microsoft\GameBar",
        "AllowAutoGameMode",
    )

    assert {key: state[key] for key in expected} == expected


def test_restore_power_scheme_validates_guid_and_uses_previous_scheme(
    tmp_path: Path,
) -> None:
    runner = PowerShellRunner(logger=logging.getLogger("test_optidesk"))
    manager = BackupManager(runner=runner, backups_dir=tmp_path)

    restored = manager.restore_task_state(
        {
            "kind": "power_scheme",
            "existed": True,
            "guid": "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c",
        },
        dry_run=True,
    )

    assert restored.success
    assert restored.command == "powercfg /setactive 8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
    with pytest.raises(ValueError, match="GUID inválido"):
        manager.restore_task_state(
            {"kind": "power_scheme", "existed": True, "guid": "not-a-guid"},
            dry_run=True,
        )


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
