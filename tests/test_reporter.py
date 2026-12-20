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


def test_snapshot_imediato_fica_pendente_ate_validacao_pos_reinicio() -> None:
    metricas = comparar_snapshots(
        {
            "stage": "baseline",
            "boot_event_timestamp": "2026-12-19T21:20:10",
            "boot_time_sec": 108.585,
            "cpu_usage_percent": 8.4,
            "ram_free_gb": 4.54,
        },
        {
            "stage": "after_immediate",
            "boot_event_timestamp": "2026-12-19T21:20:10",
            "boot_time_sec": 108.585,
            "cpu_usage_percent": 49.3,
            "ram_free_gb": 3.80,
        },
    )

    assert metricas["boot_time_sec"]["classification"] == "pending"
    assert metricas["boot_time_sec"]["delta"] is None
    assert metricas["cpu_usage_percent"]["classification"] == "pending"
    assert metricas["ram_free_gb"]["classification"] == "pending"


def test_boot_so_e_comparado_quando_evento_muda_apos_reinicio() -> None:
    metricas = comparar_snapshots(
        {
            "stage": "baseline",
            "boot_event_timestamp": "2026-12-19T21:20:10",
            "boot_time_sec": 108.585,
        },
        {
            "stage": "after_reboot",
            "boot_event_timestamp": "2026-12-19T23:40:00",
            "boot_time_sec": 90.0,
        },
    )

    assert metricas["boot_time_sec"]["classification"] == "improved"
    assert metricas["boot_time_sec"]["delta"] == -18.585


def test_boot_permanece_pendente_se_evento_nao_mudar() -> None:
    metricas = comparar_snapshots(
        {
            "stage": "baseline",
            "boot_event_timestamp": "2026-12-19T21:20:10",
            "boot_time_sec": 108.585,
        },
        {
            "stage": "after_reboot",
            "boot_event_timestamp": "2026-12-19T21:20:10",
            "boot_time_sec": 108.585,
        },
    )

    assert metricas["boot_time_sec"]["classification"] == "pending"
    assert metricas["boot_time_sec"]["delta"] is None


def test_report_generator_cria_json_e_html(tmp_path: Path) -> None:
    generator = ReportGenerator(sessions_dir=tmp_path)
    json_path, html_path = generator.generate(
        "2026-12-19_2217",
        {
            "stage": "baseline",
            "boot_event_timestamp": "2026-12-19T21:00:00",
            "boot_time_sec": 40.0,
            "cpu_usage_percent": 20.0,
            "ram_free_gb": 8.0,
        },
        {
            "stage": "after_immediate",
            "boot_event_timestamp": "2026-12-19T21:00:00",
            "boot_time_sec": 40.0,
            "cpu_usage_percent": 22.0,
            "ram_free_gb": 9.0,
        },
        task_results=[
            {
                "task_id": "temporarios_usuario",
                "task_name": "Limpeza de temporários",
                "status": "partial",
                "returncode": 1,
                "timed_out": False,
            }
        ],
    )

    assert json_path.exists()
    assert html_path.exists()
    html_content = html_path.read_text(encoding="utf-8")
    assert "Antes e Depois" in html_content
    assert "pending_reboot_check" in html_content
    assert "ganho de desempenho confirmado" in html_content
    assert "Limpeza de temporários" in html_content
    report = json_path.read_text(encoding="utf-8")
    assert '"status": "partial"' in report


def test_sessao_mantem_estado_e_resultados_ate_validacao_pos_reinicio(
    tmp_path: Path,
) -> None:
    manager = BenchmarkManager(
        runner=object(),  # type: ignore[arg-type]
        logger=logging.getLogger("test_optidesk"),
        sessions_dir=tmp_path,
    )
    tasks = [{"task_id": "sfc_reparo", "status": "completed"}]

    manager.save_pending_reboot(
        "session-one",
        baseline_boot_event_timestamp="2026-12-19T21:20:10",
        task_results=tasks,
    )

    pending = manager.get_latest_pending_session()
    assert pending is not None
    session_id, state = pending
    assert session_id == "session-one"
    assert state["task_results"] == tasks

    manager.mark_reboot_check_completed(
        session_id,
        "2026-12-19T23:40:00",
    )

    assert manager.get_latest_pending_session() is None
    saved_state = (tmp_path / session_id / "session_state.json").read_text(
        encoding="utf-8"
    )
    assert '"status": "reboot_check_completed"' in saved_state
    assert '"after_boot_event_timestamp": "2026-12-19T23:40:00"' in saved_state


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
