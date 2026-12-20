"""Coleta de benchmarks e gerenciamento das sessões Antes/Depois."""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from src.core.diagnostics import DiagnosticsCollector
from src.core.runner import TIMEOUT_RAPIDO, TIMEOUT_WINSAT, PowerShellRunner
from src.utils.paths import get_sessions_dir


@dataclass
class BenchmarkSnapshot:
    """Snapshot de métricas coletadas em uma etapa da sessão."""

    captured_at: str
    stage: str
    boot_event_timestamp: str | None = None
    boot_time_sec: float | None = None
    cpu_usage_percent: float | None = None
    ram_free_gb: float = 0.0
    uptime_str: str = ""
    winsat_disk_mbps: float | None = None
    manual_metrics: dict[str, float] = field(default_factory=dict)
    diagnostics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Converte o snapshot em um dicionário serializável."""
        return asdict(self)


class BenchmarkManager:
    """Cria sessões e salva snapshots baseline, imediato e pós-reinício."""

    def __init__(
        self,
        runner: PowerShellRunner,
        diagnostics: DiagnosticsCollector | None = None,
        logger: logging.Logger | None = None,
        sessions_dir: Path | None = None,
    ) -> None:
        self.runner = runner
        self.diagnostics = diagnostics or DiagnosticsCollector(runner)
        self.logger = logger or logging.getLogger("optidesk")
        self.sessions_dir = sessions_dir or get_sessions_dir()
        self.sessions_dir.mkdir(parents=True, exist_ok=True)

    def create_session(self, session_id: str | None = None) -> tuple[str, Path]:
        """Cria uma pasta de sessão e retorna seu identificador e caminho."""
        if session_id is None:
            session_id = datetime.now().strftime("%Y-%m-%d_%H%M%S_%f")
        session_dir = self.sessions_dir / session_id
        session_dir.mkdir(parents=True, exist_ok=True)
        return session_id, session_dir

    def collect_cpu_average(self, samples: int = 10, delay_sec: float = 1.0) -> float | None:
        """Calcula a média de amostras de uso da CPU via Win32_Processor."""
        ps_cmd = (
            f"$values = @(); "
            f"foreach ($i in 1..{samples}) {{ "
            "$loads = @(Get-CimInstance Win32_Processor | "
            "Select-Object -ExpandProperty LoadPercentage); "
            "foreach ($load in $loads) { "
            "if ($null -ne $load) { $values += [double]$load } }; "
            f"if ($i -lt {samples}) {{ Start-Sleep -Seconds {delay_sec} }} "
            "}; "
            "if ($values.Count -gt 0) { "
            "@{ average = [math]::Round(($values | Measure-Object -Average).Average, 2) } "
            "| ConvertTo-Json -Compress "
            "} else { @{ average = $null } | ConvertTo-Json -Compress }"
        )
        result = self.runner.run(ps_cmd, dry_run=False, timeout=TIMEOUT_RAPIDO)
        if not result.success or not result.stdout.strip():
            return None
        try:
            data = json.loads(result.stdout.strip().splitlines()[-1])
            value = data.get("average")
            return float(value) if value is not None else None
        except (json.JSONDecodeError, AttributeError, TypeError, ValueError) as exc:
            self.logger.warning("Não foi possível calcular média da CPU: %s", exc)
            return None

    def get_boot_event(self) -> dict[str, Any]:
        """Consulta o último tempo de boot pelo XML do evento 100."""
        ps_cmd = (
            "$e = Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-Diagnostics-Performance/Operational'; Id=100} "
            "-MaxEvents 1 -ErrorAction SilentlyContinue; "
            "if ($e) { "
            "$xml = [xml]$e.ToXml(); "
            "$boot = $xml.Event.EventData.Data | Where-Object { $_.Name -eq 'BootTime' } | Select-Object -First 1 -ExpandProperty '#text'; "
            "@{ boot_event_timestamp = $e.TimeCreated.ToString('o'); boot_time_sec = if ($boot -and [double]$boot -gt 0) { [math]::Round([double]$boot / 1000, 3) } else { $null } } | ConvertTo-Json -Compress "
            "} else { @{ boot_event_timestamp = $null; boot_time_sec = $null } | ConvertTo-Json -Compress }"
        )
        result = self.runner.run(ps_cmd, dry_run=False, timeout=TIMEOUT_RAPIDO)
        if not result.success or not result.stdout.strip():
            return {"boot_event_timestamp": None, "boot_time_sec": None}
        try:
            data = json.loads(result.stdout.strip().splitlines()[-1])
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            pass
        return {"boot_event_timestamp": None, "boot_time_sec": None}

    def collect_winsat_disk(self) -> float | None:
        """Executa winsat disk opcionalmente e retorna a pontuação em MB/s."""
        ps_cmd = (
            "$r = winsat disk -v -xml \"$env:TEMP\\optidesk_winsat.xml\" 2>&1; "
            "if (Test-Path \"$env:TEMP\\optidesk_winsat.xml\") { "
            "[xml]$x = Get-Content \"$env:TEMP\\optidesk_winsat.xml\" -Raw; "
            "$n = $x.SelectSingleNode('//*[local-name()=\"DiskScore\"]'); "
            "if ($n) { @{ winsat_disk_mbps = [double]$n.InnerText } | ConvertTo-Json -Compress } "
            "else { @{ winsat_disk_mbps = $null } | ConvertTo-Json -Compress } "
            "} else { @{ winsat_disk_mbps = $null } | ConvertTo-Json -Compress }"
        )
        result = self.runner.run(ps_cmd, dry_run=False, timeout=TIMEOUT_WINSAT)
        if not result.success or not result.stdout.strip():
            return None
        try:
            data = json.loads(result.stdout.strip().splitlines()[-1])
            value = data.get("winsat_disk_mbps")
            return float(value) if value is not None else None
        except (json.JSONDecodeError, TypeError, ValueError):
            return None

    def collect_snapshot(
        self,
        stage: str,
        *,
        include_winsat: bool = False,
        manual_metrics: dict[str, float] | None = None,
    ) -> BenchmarkSnapshot:
        """Coleta um snapshot completo da etapa informada."""
        diagnostics = self.diagnostics.collect_all()
        boot = self.get_boot_event()
        snapshot = BenchmarkSnapshot(
            captured_at=datetime.now().isoformat(timespec="seconds"),
            stage=stage,
            boot_event_timestamp=boot.get("boot_event_timestamp"),
            boot_time_sec=boot.get("boot_time_sec"),
            cpu_usage_percent=self.collect_cpu_average(),
            ram_free_gb=diagnostics.ram_free_gb,
            uptime_str=diagnostics.uptime_str,
            winsat_disk_mbps=self.collect_winsat_disk() if include_winsat else None,
            manual_metrics=dict(manual_metrics or {}),
            diagnostics=diagnostics.to_dict(),
        )
        return snapshot

    def save_snapshot(
        self,
        session_id: str,
        stage: str,
        snapshot: BenchmarkSnapshot,
    ) -> Path:
        """Persiste um snapshot da sessão."""
        _, session_dir = self.create_session(session_id)
        filename = f"{stage}.json"
        target = session_dir / filename
        target.write_text(
            json.dumps(snapshot.to_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        self.logger.info("Snapshot %s salvo em: %s", stage, target)
        return target

    def save_pending_reboot(
        self,
        session_id: str,
        *,
        baseline_boot_event_timestamp: str | None,
        task_results: list[dict[str, Any]],
    ) -> Path:
        """Marca uma sessão aguardando a validação pós-reinício."""
        _, session_dir = self.create_session(session_id)
        target = session_dir / "session_state.json"
        target.write_text(
            json.dumps(
                {
                    "status": "pending_reboot_check",
                    "baseline_boot_event_timestamp": baseline_boot_event_timestamp,
                    "task_results": task_results,
                    "updated_at": datetime.now().isoformat(timespec="seconds"),
                },
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        return target

    def get_latest_pending_session(self) -> tuple[str, dict[str, Any]] | None:
        """Retorna a sessão mais recente que aguarda validação pós-reinício."""
        pending: list[tuple[float, str, dict[str, Any]]] = []
        for state_path in self.sessions_dir.glob("*/session_state.json"):
            try:
                state = json.loads(state_path.read_text(encoding="utf-8"))
                modified_at = state_path.stat().st_mtime
            except (OSError, json.JSONDecodeError) as exc:
                self.logger.warning(
                    "Não foi possível ler o estado da sessão %s: %s",
                    state_path.parent.name,
                    exc,
                )
                continue
            if isinstance(state, dict) and state.get("status") == "pending_reboot_check":
                pending.append((modified_at, state_path.parent.name, state))

        if not pending:
            return None
        _, session_id, state = max(pending, key=lambda item: item[0])
        return session_id, state

    def mark_reboot_check_completed(
        self,
        session_id: str,
        after_boot_event_timestamp: str,
    ) -> Path:
        """Registra que a sessão foi medida depois de um novo evento de inicialização."""
        _, session_dir = self.create_session(session_id)
        target = session_dir / "session_state.json"
        state = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(state, dict):
            raise ValueError(f"Estado inválido para a sessão {session_id}.")
        state.update(
            {
                "status": "reboot_check_completed",
                "after_boot_event_timestamp": after_boot_event_timestamp,
                "updated_at": datetime.now().isoformat(timespec="seconds"),
            }
        )
        target.write_text(
            json.dumps(state, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        return target

    def load_snapshot(self, session_id: str, stage: str) -> dict[str, Any]:
        """Carrega um snapshot salvo."""
        _, session_dir = self.create_session(session_id)
        target = session_dir / f"{stage}.json"
        if not target.exists():
            return {}
        return json.loads(target.read_text(encoding="utf-8"))
