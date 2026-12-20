"""Gerenciamento de Ponto de Restauração, exportação HKCU e backup de estado real."""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from src.core.runner import TIMEOUT_LIMPEZA, TIMEOUT_RAPIDO, ExecutionResult, PowerShellRunner
from src.utils.paths import get_backups_dir

HKCU_BACKUP_KEYS: dict[str, str] = {
    "desktop": r"HKCU\Control Panel\Desktop",
    "explorer_advanced": r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced",
}
POWER_SCHEME_GUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)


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
            "$ErrorActionPreference = 'Stop'; "
            f"$p = '{path}'; $n = '{name}'; "
            "if (Test-Path -LiteralPath $p) { "
            "$rk = Get-Item -LiteralPath $p -ErrorAction Stop; "
            "if ($rk.GetValueNames() -contains $n) { "
            "$val = $rk.GetValue($n, $null, "
            "[Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames); "
            "$kind = $rk.GetValueKind($n).ToString(); "
            "@{ existed = $true; value = $val; type = $kind } | ConvertTo-Json -Compress "
            "} else { @{ existed = $false } | ConvertTo-Json -Compress } "
            "} else { @{ existed = $false } | ConvertTo-Json -Compress }"
        )
        res = self.runner.run(ps_cmd, dry_run=False, timeout=TIMEOUT_RAPIDO)
        if not res.success or not res.stdout.strip():
            raise RuntimeError(
                f"Não foi possível capturar o estado de Registro de {path}\\{name}: "
                f"{res.stdout.strip() or 'sem saída do PowerShell'}"
            )
        try:
            parsed = json.loads(res.stdout.strip().splitlines()[-1])
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                f"Resposta inválida ao capturar o estado de Registro de {path}\\{name}."
            ) from exc
        if not isinstance(parsed, dict) or not isinstance(parsed.get("existed"), bool):
            raise RuntimeError(
                f"Resposta incompleta ao capturar o estado de Registro de {path}\\{name}."
            )
        if parsed["existed"] and ("value" not in parsed or "type" not in parsed):
            raise RuntimeError(
                f"Estado real de Registro incompleto para {path}\\{name}."
            )
        return {"kind": "registry", "path": path, "name": name, **parsed}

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
            "if (($out -join ' ') -match "
            "'([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})') "
            "{ @{ existed = $true; guid = $matches[1] } | ConvertTo-Json -Compress } "
            "else { @{ existed = $false } | ConvertTo-Json -Compress }"
        )
        res = self.runner.run(ps_cmd, dry_run=False, timeout=TIMEOUT_RAPIDO)
        if not res.success or not res.stdout.strip():
            raise RuntimeError(
                "Não foi possível capturar o plano de energia ativo: "
                f"{res.stdout.strip() or 'sem saída do PowerShell'}"
            )
        try:
            parsed = json.loads(res.stdout.strip().splitlines()[-1])
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                "Resposta inválida ao capturar o plano de energia ativo."
            ) from exc
        if (
            not isinstance(parsed, dict)
            or parsed.get("existed") is not True
            or not isinstance(parsed.get("guid"), str)
            or not POWER_SCHEME_GUID_RE.fullmatch(parsed["guid"])
        ):
            raise RuntimeError(
                "Não foi possível identificar com segurança o plano de energia ativo."
            )
        return {"kind": "power_scheme", **parsed}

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
        if not isinstance(entry.get("existed"), bool):
            raise ValueError("Backup de Registro não contém o estado existed válido.")
        path = entry["path"]
        name = entry["name"]
        path_literal = self._powershell_string(str(path))
        name_literal = self._powershell_string(str(name))
        if not entry.get("existed", False):
            cmd = (
                "$ErrorActionPreference = 'Stop'; "
                f"$p = {path_literal}; $n = {name_literal}; "
                "if (Test-Path -LiteralPath $p -ErrorAction Stop) { "
                "$item = Get-ItemProperty -Path $p -ErrorAction Stop; "
                "if ($item.PSObject.Properties.Name -contains $n) { "
                "Remove-ItemProperty -Path $p -Name $n -ErrorAction Stop } }"
            )
            return self.runner.run(cmd, dry_run=dry_run, timeout=TIMEOUT_RAPIDO)

        value = entry.get("value")
        reg_type = entry.get("type")
        if not isinstance(reg_type, str) or "value" not in entry:
            raise ValueError("Backup de Registro não contém value e type para restauração.")
        if reg_type not in {
            "String",
            "ExpandString",
            "Binary",
            "DWord",
            "MultiString",
            "QWord",
        }:
            raise ValueError(f"Tipo de Registro não suportado para reversão: {reg_type}")
        ps_val = self._powershell_value(value)
        cmd = (
            "$ErrorActionPreference = 'Stop'; "
            f"$p = {path_literal}; $n = {name_literal}; "
            "if (-not (Test-Path -LiteralPath $p -ErrorAction Stop)) { "
            "New-Item -Path $p -Force -ErrorAction Stop | Out-Null }; "
            "New-ItemProperty -Path $p -Name $n "
            f"-Value {ps_val} -PropertyType {reg_type} -Force -ErrorAction Stop | Out-Null"
        )
        return self.runner.run(cmd, dry_run=dry_run, timeout=TIMEOUT_RAPIDO)

    @staticmethod
    def _powershell_string(value: str) -> str:
        """Escapa uma string para uso como literal entre aspas simples no PowerShell."""
        return "'" + value.replace("'", "''") + "'"

    @classmethod
    def _powershell_value(cls, value: Any) -> str:
        """Converte valores JSON de Registro em literais PowerShell simples e tipados."""
        if isinstance(value, str):
            return cls._powershell_string(value)
        if isinstance(value, bool):
            return "$true" if value else "$false"
        if isinstance(value, list):
            return "@(" + ", ".join(cls._powershell_value(item) for item in value) + ")"
        if value is None:
            raise ValueError("Não é possível restaurar um valor de Registro nulo.")
        if isinstance(value, (int, float)):
            return str(value)
        raise ValueError(f"Tipo de valor de Registro não suportado: {type(value).__name__}")

    def restore_task_state(
        self,
        state: dict[str, Any],
        *,
        dry_run: bool = False,
    ) -> ExecutionResult:
        """Restaura todas as entradas de estado capturadas para uma tarefa."""
        kind = state.get("kind")
        if kind == "registry":
            return self.restore_registry_entry(state, dry_run=dry_run)
        if kind == "registry_group":
            entries = state.get("entries")
            if not isinstance(entries, list) or not entries:
                raise ValueError("Backup de grupo de Registro sem propriedades válidas.")
            results = [
                self.restore_registry_entry(entry, dry_run=dry_run)
                for entry in entries
            ]
            return ExecutionResult(
                command="; ".join(result.command for result in results),
                returncode=0 if all(result.success for result in results) else 1,
                stdout="\n".join(result.stdout for result in results if result.stdout),
                dry_run=dry_run,
                timed_out=any(result.timed_out for result in results),
                duration_sec=sum(result.duration_sec for result in results),
            )
        if kind == "power_scheme":
            guid = state.get("guid")
            if not state.get("existed", False) or not isinstance(guid, str):
                raise ValueError("Backup não contém o GUID do plano de energia anterior.")
            if not POWER_SCHEME_GUID_RE.fullmatch(guid):
                raise ValueError("GUID inválido no backup do plano de energia.")
            return self.runner.run(
                f"powercfg /setactive {guid}",
                dry_run=dry_run,
                timeout=TIMEOUT_RAPIDO,
            )
        raise ValueError(f"Tipo de estado não suportado para reversão: {kind!r}")

    def restore_saved_states(
        self,
        session_id: str,
        *,
        dry_run: bool = False,
    ) -> dict[str, ExecutionResult]:
        """Restaura cada estado de tarefa salvo no backup JSON da sessão."""
        states = self.load_state_backup(session_id)
        if not states:
            raise FileNotFoundError(
                f"Nenhum backup de estado foi encontrado para a sessão {session_id}."
            )
        results: dict[str, ExecutionResult] = {}
        for task_id, state in states.items():
            if not isinstance(state, dict):
                raise ValueError(f"Estado inválido no backup da tarefa {task_id}.")
            results[task_id] = self.restore_task_state(state, dry_run=dry_run)
        return results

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
