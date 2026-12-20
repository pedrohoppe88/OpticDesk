"""Gerenciamento de Ponto de Restauração, exportação HKCU e backup de estado real."""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any

from src.core.runner import TIMEOUT_LIMPEZA, TIMEOUT_RAPIDO, ExecutionResult, PowerShellRunner
from src.utils.paths import get_backups_dir

HKCU_BACKUP_KEYS: dict[str, str] = {
    "desktop": r"HKCU\Control Panel\Desktop",
    "explorer_advanced": r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced",
}


class BackupManager:
    """Cria pontos de restauração, exporta chaves HKCU e persiste estado prévio em JSON."""

    def __init__(
        self,
        runner: PowerShellRunner,
        logger: logging.Logger | None = None,
        backups_dir: Path | None = None,
    ) -> None:
        self.runner = runner
        self.logger = logger or logging.getLogger("optidesk")
        self.backups_dir = backups_dir or get_backups_dir()
        self.backups_dir.mkdir(parents=True, exist_ok=True)

    def create_restore_point(
        self,
        description: str = "OptiDesk-Pre-Otimizacao",
        *,
        dry_run: bool = False,
    ) -> ExecutionResult:
        """Tenta criar um Ponto de Restauração do Windows (não-bloqueante se falhar)."""
        cmd = (
            f'Checkpoint-Computer -Description "{description}" '
            '-RestorePointType "MODIFY_SETTINGS"'
        )
        result = self.runner.run(cmd, dry_run=dry_run, timeout=TIMEOUT_LIMPEZA)
        if not result.success:
            self.logger.warning(
                "Não foi possível criar Ponto de Restauração (Restauração pode estar "
                "desativada ou bloqueada pelo limite de 24h). Prosseguindo com backup JSON/REG."
            )
        return result

    def export_hkcu_keys(
        self,
        session_id: str,
        *,
        dry_run: bool = False,
    ) -> list[Path]:
        """Exporta chaves HKCU críticas para arquivos ``.reg`` na pasta de backups."""
        exported: list[Path] = []
        for label, reg_key in HKCU_BACKUP_KEYS.items():
            target = self.backups_dir / f"hkcu_{label}_{session_id}.reg"
            cmd = f'reg export "{reg_key}" "{target}" /y'
            result = self.runner.run(cmd, dry_run=dry_run, timeout=TIMEOUT_RAPIDO)
            if result.success:
                exported.append(target)
            else:
                self.logger.warning("Falha ao exportar chave %s: %s", reg_key, result.stdout)
        return exported

    def capture_registry_property(
        self,
        path: str,
        name: str,
        *,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        """Lê uma propriedade de registro salvando ``existed: false`` caso não exista."""
        if dry_run:
            return {"kind": "registry", "path": path, "name": name, "existed": False, "dry_run": True}

        ps_cmd = (
            f"$p = '{path}'; $n = '{name}'; "
            "if (Test-Path $p) { "
            "$item = Get-ItemProperty -Path $p -Name $n -ErrorAction SilentlyContinue; "
            "if ($null -ne $item -and ($item.PSObject.Properties.Name -contains $n)) { "
            "$val = $item.$n; "
            "$rk = Get-Item -Path $p; "
            "$kind = $rk.GetValueKind($n).ToString(); "
            "@{ existed = $true; value = $val; type = $kind } | ConvertTo-Json -Compress "
            "} else { @{ existed = $false } | ConvertTo-Json -Compress } "
            "} else { @{ existed = $false } | ConvertTo-Json -Compress }"
        )
        res = self.runner.run(ps_cmd, dry_run=False, timeout=TIMEOUT_RAPIDO)
        if res.success and res.stdout.strip():
            try:
                parsed = json.loads(res.stdout.strip().splitlines()[-1])
                return {"kind": "registry", "path": path, "name": name, **parsed}
            except json.JSONDecodeError:
                pass
        return {"kind": "registry", "path": path, "name": name, "existed": False}

    def capture_service_state(self, service_name: str, *, dry_run: bool = False) -> dict[str, Any]:
        """Lê ``{StartType, Status}`` de um serviço do Windows antes de alterá-lo."""
        if dry_run:
            return {"kind": "service", "name": service_name, "existed": False, "dry_run": True}

        ps_cmd = (
            f"$s = Get-Service -Name '{service_name}' -ErrorAction SilentlyContinue; "
            "if ($s) { @{ existed = $true; start_type = $s.StartType.ToString(); "
            "status = $s.Status.ToString() } | ConvertTo-Json -Compress } "
            "else { @{ existed = $false } | ConvertTo-Json -Compress }"
        )
        res = self.runner.run(ps_cmd, dry_run=False, timeout=TIMEOUT_RAPIDO)
        if res.success and res.stdout.strip():
            try:
                parsed = json.loads(res.stdout.strip().splitlines()[-1])
                return {"kind": "service", "name": service_name, **parsed}
            except json.JSONDecodeError:
                pass
        return {"kind": "service", "name": service_name, "existed": False}

    def capture_active_power_scheme(self, *, dry_run: bool = False) -> dict[str, Any]:
        """Lê o GUID do plano de energia ativo usando padrão hexadecimal."""
        if dry_run:
            return {"kind": "power_scheme", "guid": None, "dry_run": True}

        ps_cmd = (
            "$out = powercfg /getactivescheme; "
            "if ($out -match '([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})') "
            "{ @{ existed = $true; guid = $matches[1] } | ConvertTo-Json -Compress } "
            "else { @{ existed = $false } | ConvertTo-Json -Compress }"
        )
        res = self.runner.run(ps_cmd, dry_run=False, timeout=TIMEOUT_RAPIDO)
        if res.success and res.stdout.strip():
            try:
                parsed = json.loads(res.stdout.strip().splitlines()[-1])
                return {"kind": "power_scheme", **parsed}
            except json.JSONDecodeError:
                pass
        return {"kind": "power_scheme", "existed": False, "guid": None}

    def capture_task_state(
        self,
        task_id: str,
        verify_command: str | None,
        *,
        dry_run: bool = False,
    ) -> dict[str, Any] | None:
        """Executa o comando de verificação da tarefa e retorna o estado estruturado."""
        if not verify_command:
            return None
        if dry_run:
            self.logger.info("[DRY-RUN] Leitura prévia (%s): %s", task_id, verify_command)
            return None

        result = self.runner.run(verify_command, dry_run=False, timeout=TIMEOUT_RAPIDO)
        if not result.success or not result.stdout.strip():
            self.logger.warning("Não foi possível ler estado prévio de %s", task_id)
            return None

        last_line = result.stdout.strip().splitlines()[-1]
        try:
            parsed = json.loads(last_line)
            if isinstance(parsed, dict):
                return parsed
            return {"raw": parsed}
        except json.JSONDecodeError:
            return {"raw": result.stdout.strip()}

    def restore_registry_entry(
        self,
        entry: dict[str, Any],
        *,
        dry_run: bool = False,
    ) -> ExecutionResult:
        """Restaura uma propriedade de registro ou a remove se ``existed`` for False."""
        path = entry["path"]
        name = entry["name"]
        if not entry.get("existed", False):
            cmd = (
                f"$p = '{path}'; $n = '{name}'; "
                "if (Test-Path $p) { Remove-ItemProperty -Path $p -Name $n -ErrorAction SilentlyContinue }"
            )
            return self.runner.run(cmd, dry_run=dry_run, timeout=TIMEOUT_RAPIDO)

        value = entry.get("value")
        reg_type = entry.get("type", "DWord")
        ps_val = f"'{value}'" if isinstance(value, str) else str(value)
        cmd = (
            f"$p = '{path}'; "
            "if (-not (Test-Path $p)) { New-Item -Path $p -Force | Out-Null }; "
            f"Set-ItemProperty -Path $p -Name '{name}' -Value {ps_val} -Type {reg_type}"
        )
        return self.runner.run(cmd, dry_run=dry_run, timeout=TIMEOUT_RAPIDO)

    def restore_service_entry(
        self,
        entry: dict[str, Any],
        *,
        dry_run: bool = False,
    ) -> ExecutionResult | None:
        """Restaura ``StartType`` e ``Status`` originais de um serviço."""
        if not entry.get("existed", False):
            return None
        name = entry["name"]
        start_type = entry.get("start_type", "Manual")
        status = entry.get("status", "Stopped")
        cmd = f"Set-Service -Name '{name}' -StartupType {start_type}"
        if status == "Running":
            cmd += f"; Start-Service -Name '{name}' -ErrorAction SilentlyContinue"
        elif status == "Stopped":
            cmd += f"; Stop-Service -Name '{name}' -Force -ErrorAction SilentlyContinue"
        return self.runner.run(cmd, dry_run=dry_run, timeout=TIMEOUT_RAPIDO)

    def save_state_backup(
        self,
        session_id: str,
        states: dict[str, Any],
        *,
        dry_run: bool = False,
    ) -> Path:
        """Salva o estado original capturado em ``state_backup_<session_id>.json``."""
        target = self.backups_dir / f"state_backup_{session_id}.json"
        if dry_run:
            self.logger.info("[DRY-RUN] Backup de estado seria salvo em: %s", target)
            return target

        payload = {
            "session_id": session_id,
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "states": states,
        }
        target.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        self.logger.info("Backup de estado salvo em: %s", target)
        return target

    def load_state_backup(self, session_id: str) -> dict[str, Any]:
        """Carrega os estados originais salvos de uma sessão."""
        target = self.backups_dir / f"state_backup_{session_id}.json"
        if not target.exists():
            return {}
        data = json.loads(target.read_text(encoding="utf-8"))
        return dict(data.get("states", {}))
