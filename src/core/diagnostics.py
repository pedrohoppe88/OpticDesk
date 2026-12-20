"""Diagnóstico somente leitura do sistema Windows (independente de idioma)."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import asdict, dataclass, field
from typing import Any

from src.core.runner import TIMEOUT_RAPIDO, TIMEOUT_REPARO, ExecutionResult, PowerShellRunner

GUID_RE = re.compile(r"([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})")
TRIM_VALUE_RE = re.compile(r"=\s*(\d+)")


@dataclass
class DiagnosticsSnapshot:
    """Snapshot completo do diagnóstico somente leitura."""

    disks: list[dict[str, Any]] = field(default_factory=list)
    disk_activity: list[dict[str, Any]] = field(default_factory=list)
    has_ssd: bool = False
    has_hdd: bool = False
    ram_total_gb: float = 0.0
    ram_free_gb: float = 0.0
    ram_used_gb: float = 0.0
    top_ram_processes: list[dict[str, Any]] = field(default_factory=list)
    top_cpu_processes: list[dict[str, Any]] = field(default_factory=list)
    uptime_str: str = ""
    trim_disabled: int | None = None
    active_power_scheme_guid: str | None = None
    automatic_pagefile: bool | None = None
    startup_items: list[dict[str, Any]] = field(default_factory=list)
    is_laptop: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Converte o diagnóstico para dicionário serializável."""
        return asdict(self)


class DiagnosticsCollector:
    """Coleta métricas e informações de hardware/sistema usando CIM/WMI e JSON."""

    def __init__(
        self,
        runner: PowerShellRunner,
        logger: logging.Logger | None = None,
    ) -> None:
        self.runner = runner
        self.logger = logger or logging.getLogger("optidesk")

    def _run_json_list(self, ps_cmd: str) -> list[dict[str, Any]]:
        res = self.runner.run(ps_cmd, dry_run=False, timeout=TIMEOUT_RAPIDO)
        if not res.success or not res.stdout.strip():
            return []
        try:
            data = json.loads(res.stdout.strip())
            if isinstance(data, list):
                return data
            if isinstance(data, dict):
                return [data]
        except json.JSONDecodeError as exc:
            self.logger.warning("Erro ao decodificar JSON de diagnóstico: %s", exc)
        return []

    def _run_json_obj(self, ps_cmd: str) -> dict[str, Any]:
        res = self.runner.run(ps_cmd, dry_run=False, timeout=TIMEOUT_RAPIDO)
        if not res.success or not res.stdout.strip():
            return {}
        try:
            data = json.loads(res.stdout.strip())
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError as exc:
            self.logger.warning("Erro ao decodificar objeto JSON de diagnóstico: %s", exc)
        return {}

    def get_disks(self) -> list[dict[str, Any]]:
        """Retorna lista de discos físicos (Nome, MediaType SSD/HDD, HealthStatus)."""
        return self._run_json_list(
            "@(Get-PhysicalDisk | Select-Object FriendlyName, MediaType, HealthStatus) | ConvertTo-Json -Depth 3"
        )

    def get_disk_activity(self) -> list[dict[str, Any]]:
        """Retorna atividade e fila por disco usando contadores numéricos do Windows."""
        return self._run_json_list(
            "@(Get-CimInstance Win32_PerfFormattedData_PerfDisk_PhysicalDisk "
            "| Where-Object { $_.Name -ne '_Total' } "
            "| Select-Object Name, PercentDiskTime, AvgDiskQueueLength, DiskBytesPersec) "
            "| ConvertTo-Json -Depth 3"
        )

    def get_ram_info(self) -> tuple[float, float, float]:
        """Retorna ``(total_gb, free_gb, used_gb)``."""
        data = self._run_json_obj(
            "Get-CimInstance Win32_OperatingSystem | "
            "Select-Object TotalVisibleMemorySize, FreePhysicalMemory | ConvertTo-Json -Depth 3"
        )
        total_kb = float(data.get("TotalVisibleMemorySize", 0) or 0)
        free_kb = float(data.get("FreePhysicalMemory", 0) or 0)
        total_gb = round(total_kb / (1024 * 1024), 2)
        free_gb = round(free_kb / (1024 * 1024), 2)
        used_gb = round(max(0.0, total_gb - free_gb), 2)
        return total_gb, free_gb, used_gb

    def get_top_ram_processes(self) -> list[dict[str, Any]]:
        """Retorna os 10 processos com maior consumo de RAM."""
        return self._run_json_list(
            "@(Get-Process | Sort-Object WorkingSet64 -Descending | Select-Object -First 10 "
            "Name, Id, @{Name='RAM_MB';Expression={[math]::Round($_.WorkingSet64/1MB,1)}}) "
            "| ConvertTo-Json -Depth 3"
        )

    def get_top_cpu_processes(self) -> list[dict[str, Any]]:
        """Retorna os cinco processos com maior uso acumulado de CPU em segundos."""
        return self._run_json_list(
            "@(Get-Process | Sort-Object CPU -Descending | Select-Object -First 5 "
            "Name, Id, @{Name='CPU_s';Expression={[math]::Round($_.CPU,1)}}) "
            "| ConvertTo-Json -Depth 3"
        )

    def analyze_component_store(self, *, dry_run: bool = False) -> ExecutionResult:
        """Analisa o Component Store sob demanda, sem executar uma limpeza."""
        return self.runner.run(
            "DISM.exe /Online /Cleanup-Image /AnalyzeComponentStore",
            dry_run=dry_run,
            timeout=TIMEOUT_REPARO,
        )

    def get_uptime(self) -> str:
        """Retorna tempo ligado desde o último boot."""
        res = self.runner.run(
            "((Get-Date) - (Get-CimInstance Win32_OperatingSystem).LastBootUpTime).ToString('dd\\.hh\\:mm\\:ss')",
            dry_run=False,
            timeout=TIMEOUT_RAPIDO,
        )
        return res.stdout.strip() if res.success else ""

    def get_trim_disabled(self) -> int | None:
        """Retorna o valor numérico de ``DisableDeleteNotify`` (0 = TRIM ativo, 1 = desativado)."""
        res = self.runner.run(
            "fsutil behavior query DisableDeleteNotify",
            dry_run=False,
            timeout=TIMEOUT_RAPIDO,
        )
        if not res.success:
            return None
        match = TRIM_VALUE_RE.search(res.stdout)
        return int(match.group(1)) if match else None

    def get_active_power_scheme_guid(self) -> str | None:
        """Retorna o GUID do plano de energia ativo."""
        res = self.runner.run("powercfg /getactivescheme", dry_run=False, timeout=TIMEOUT_RAPIDO)
        if not res.success:
            return None
        match = GUID_RE.search(res.stdout)
        return match.group(1).lower() if match else None

    def get_automatic_pagefile(self) -> bool | None:
        """Retorna se o Pagefile está gerenciado automaticamente pelo Windows."""
        data = self._run_json_obj(
            "@{ AutomaticManagedPagefile = (Get-CimInstance Win32_ComputerSystem).AutomaticManagedPagefile } "
            "| ConvertTo-Json -Depth 3"
        )
        val = data.get("AutomaticManagedPagefile")
        return bool(val) if val is not None else None

    def get_startup_items(self) -> list[dict[str, Any]]:
        """Retorna itens configurados na inicialização do sistema."""
        return self._run_json_list(
            "@(Get-CimInstance Win32_StartupCommand "
            "| Where-Object { $_.Location -notmatch 'S-1-5-(18|19|20)' } "
            "| Select-Object Name, Command, Location) "
            "| ConvertTo-Json -Depth 3"
        )

    def is_laptop(self) -> bool:
        """Detecta presença de bateria via ``Win32_Battery``."""
        batteries = self._run_json_list(
            "@(Get-CimInstance Win32_Battery | Select-Object Name, BatteryStatus) | ConvertTo-Json -Depth 3"
        )
        return len(batteries) > 0

    def collect_all(self) -> DiagnosticsSnapshot:
        """Executa toda a bateria de diagnóstico somente leitura."""
        disks = self.get_disks()
        media_types = {str(d.get("MediaType", "")).upper() for d in disks}
        ram_total, ram_free, ram_used = self.get_ram_info()

        return DiagnosticsSnapshot(
            disks=disks,
            disk_activity=self.get_disk_activity(),
            has_ssd="SSD" in media_types,
            has_hdd="HDD" in media_types,
            ram_total_gb=ram_total,
            ram_free_gb=ram_free,
            ram_used_gb=ram_used,
            top_ram_processes=self.get_top_ram_processes(),
            top_cpu_processes=self.get_top_cpu_processes(),
            uptime_str=self.get_uptime(),
            trim_disabled=self.get_trim_disabled(),
            active_power_scheme_guid=self.get_active_power_scheme_guid(),
            automatic_pagefile=self.get_automatic_pagefile(),
            startup_items=self.get_startup_items(),
            is_laptop=self.is_laptop(),
        )
