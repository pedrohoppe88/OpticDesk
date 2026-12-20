"""Testes de deadzones e geração de relatórios."""

from __future__ import annotations

from pathlib import Path
import logging

from src.core.benchmark import BenchmarkManager
from src.core.reporter import ReportGenerator, classificar_variacao, comparar_snapshots
from src.core.runner import ExecutionResult


def test_variacao_dentro_da_deadzone_e_stable() -> None:
    classificacao, delta = classificar_variacao(
        100.0,
        103.0,
        deadzone_percent=5.0,
    )

    assert classificacao == "stable"
    assert delta == 3.0


def test_metrica_ausente_e_unavailable() -> None:
    classificacao, delta = classificar_variacao(None, None)

    assert classificacao == "unavailable"
    assert delta is None


def test_metrica_menor_e_melhor_improved() -> None:
    classificacao, delta = classificar_variacao(
        60.0,
        50.0,
        higher_is_better=False,
        deadzone_percent=5.0,
        deadzone_absolute=1.0,
    )

    assert classificacao == "improved"
    assert delta == -10.0


def test_metrica_menor_e_melhor_regressed() -> None:
    classificacao, delta = classificar_variacao(
        50.0,
        60.0,
        higher_is_better=False,
        deadzone_percent=5.0,
    )

    assert classificacao == "regressed"
    assert delta == 10.0


def test_comparar_snapshots_cria_metricas_principais() -> None:
    metricas = comparar_snapshots(
        {"boot_time_sec": 40.0, "cpu_usage_percent": 20.0, "ram_free_gb": 8.0},
        {"boot_time_sec": 35.0, "cpu_usage_percent": 22.0, "ram_free_gb": 9.0},
    )

    assert metricas["boot_time_sec"]["classification"] == "improved"
    assert metricas["cpu_usage_percent"]["classification"] == "stable"
    assert metricas["ram_free_gb"]["classification"] == "improved"


def test_comparar_snapshots_nao_marca_boot_ausente_como_stable() -> None:
    metricas = comparar_snapshots(
        {"boot_time_sec": None},
        {"boot_time_sec": None},
    )

    assert metricas["boot_time_sec"]["classification"] == "unavailable"


def test_report_generator_cria_json_e_html(tmp_path: Path) -> None:
    generator = ReportGenerator(sessions_dir=tmp_path)
    json_path, html_path = generator.generate(
        "2026-12-19_2217",
        {"boot_time_sec": 40.0, "cpu_usage_percent": 20.0, "ram_free_gb": 8.0},
        {"boot_time_sec": 35.0, "cpu_usage_percent": 22.0, "ram_free_gb": 9.0},
    )

    assert json_path.exists()
    assert html_path.exists()
    assert "Antes e Depois" in html_path.read_text(encoding="utf-8")


def test_collect_cpu_average_usa_um_unico_script(tmp_path: Path) -> None:
    calls: list[str] = []

    class FakeRunner:
        def run(self, command: str, **kwargs) -> ExecutionResult:
            calls.append(command)
            return ExecutionResult(
                command=command,
                returncode=0,
                stdout='{"average": 25.5}',
                dry_run=False,
            )

    manager = BenchmarkManager(
        runner=FakeRunner(),  # type: ignore[arg-type]
        logger=logging.getLogger("test_optidesk"),
        sessions_dir=tmp_path,
    )

    average = manager.collect_cpu_average(samples=10, delay_sec=1.0)

    assert average == 25.5
    assert len(calls) == 1
    assert "1..10" in calls[0]
    assert "Start-Sleep -Seconds 1" in calls[0]


def test_get_boot_event_converte_boot_time_ms_para_segundos(tmp_path: Path) -> None:
    calls: list[str] = []

    class FakeRunner:
        def run(self, command: str, **kwargs) -> ExecutionResult:
            calls.append(command)
            return ExecutionResult(
                command=command,
                returncode=0,
                stdout='{"boot_event_timestamp":"2026-12-19T22:40:00","boot_time_sec":12.5}',
                dry_run=False,
            )

    manager = BenchmarkManager(
        runner=FakeRunner(),  # type: ignore[arg-type]
        logger=logging.getLogger("test_optidesk"),
        sessions_dir=tmp_path,
    )

    event = manager.get_boot_event()

    assert event["boot_time_sec"] == 12.5
    assert len(calls) == 1
    assert "$_.Name -eq 'BootTime'" in calls[0]
    assert "[double]$boot / 1000" in calls[0]
