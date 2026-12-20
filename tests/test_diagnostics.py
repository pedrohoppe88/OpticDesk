"""Testes dos ajustes de coleta de diagnóstico."""

from __future__ import annotations

from src.core.diagnostics import DiagnosticsCollector
from src.core.runner import ExecutionResult


def test_startup_items_filtra_contas_de_servico() -> None:
    commands: list[str] = []

    class FakeRunner:
        def run(self, command: str, **kwargs) -> ExecutionResult:
            commands.append(command)
            return ExecutionResult(
                command=command,
                returncode=0,
                stdout="[]",
                dry_run=False,
            )

    collector = DiagnosticsCollector(runner=FakeRunner())  # type: ignore[arg-type]

    assert collector.get_startup_items() == []
    assert len(commands) == 1
    assert "S-1-5-(18|19|20)" in commands[0]


def test_disk_activity_uses_numeric_windows_performance_counters() -> None:
    commands: list[str] = []

    class FakeRunner:
        def run(self, command: str, **kwargs) -> ExecutionResult:
            commands.append(command)
            return ExecutionResult(
                command=command,
                returncode=0,
                stdout='[{"Name":"0 C:","PercentDiskTime":18,"AvgDiskQueueLength":0.2,"DiskBytesPersec":1024}]',
                dry_run=False,
            )

    collector = DiagnosticsCollector(runner=FakeRunner())  # type: ignore[arg-type]

    activity = collector.get_disk_activity()

    assert activity[0]["PercentDiskTime"] == 18
    assert "Win32_PerfFormattedData_PerfDisk_PhysicalDisk" in commands[0]
    assert "AvgDiskQueueLength" in commands[0]
    assert "_Total" in commands[0]


def test_top_cpu_processes_reports_cumulative_seconds() -> None:
    commands: list[str] = []

    class FakeRunner:
        def run(self, command: str, **kwargs) -> ExecutionResult:
            commands.append(command)
            return ExecutionResult(
                command=command,
                returncode=0,
                stdout='[{"Name":"game.exe","Id":42,"CPU_s":123.4}]',
                dry_run=False,
            )

    collector = DiagnosticsCollector(runner=FakeRunner())  # type: ignore[arg-type]

    processes = collector.get_top_cpu_processes()

    assert processes[0]["CPU_s"] == 123.4
    assert "Sort-Object CPU -Descending" in commands[0]
    assert "Select-Object -First 5" in commands[0]
    assert "CPU_s" in commands[0]


def test_component_store_analysis_is_on_demand_and_supports_dry_run() -> None:
    calls: list[tuple[str, dict[str, object]]] = []

    class FakeRunner:
        def run(self, command: str, **kwargs) -> ExecutionResult:
            calls.append((command, kwargs))
            return ExecutionResult(
                command=command,
                returncode=0,
                stdout="analysis-result",
                dry_run=bool(kwargs.get("dry_run")),
            )

    collector = DiagnosticsCollector(runner=FakeRunner())  # type: ignore[arg-type]

    result = collector.analyze_component_store(dry_run=True)

    assert result.dry_run
    assert calls == [
        (
            "DISM.exe /Online /Cleanup-Image /AnalyzeComponentStore",
            {"dry_run": True, "timeout": 1200},
        )
    ]
