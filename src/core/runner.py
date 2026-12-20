"""Executor seguro de comandos PowerShell com leitura em bytes e suporte a Dry-Run."""

from __future__ import annotations

import logging
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

CREATE_NO_WINDOW = 0x08000000
PS_SCRIPT_PREFIX = (
    "[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false); "
    "$ProgressPreference = 'SilentlyContinue'; "
)

# Timeouts padrão (em segundos) por tipo de operação
TIMEOUT_RAPIDO = 30        # Leitura, registro e energia
TIMEOUT_WINSAT = 180       # winsat disk
TIMEOUT_LIMPEZA = 300      # Limpeza e defrag
TIMEOUT_REPARO = 1200      # DISM, sfc e chkdsk


def decode_output_line(raw: bytes) -> str:
    """Decodifica uma linha em bytes tratando saída UTF-16LE (ex: sfc /scannow).

    Args:
        raw: Linha bruta lida de stdout.

    Returns:
        Texto limpo sem caracteres nulos ou quebras de linha finais.
    """
    stripped = raw.rstrip(b"\r\n")
    if not stripped:
        return ""

    if b"\x00" in stripped:
        candidate = stripped
        # Quando readline() divide UTF-16LE no byte 0x0A, o 0x00 do \n\x00 pode sobrar no início
        if len(candidate) % 2 == 1 and candidate.startswith(b"\x00"):
            candidate = candidate[1:]
        if len(candidate) % 2 == 1:
            candidate = candidate + b"\x00"
        try:
            decoded = candidate.decode("utf-16-le", errors="strict").replace("\x00", "")
            return decoded.strip("\r\n")
        except UnicodeDecodeError:
            no_nulls = stripped.replace(b"\x00", b"")
            return no_nulls.decode("utf-8", errors="replace").strip("\r\n")

    try:
        return stripped.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        try:
            return stripped.decode("cp850", errors="strict")
        except UnicodeDecodeError:
            return stripped.decode("utf-8", errors="replace")


@dataclass
class ExecutionResult:
    """Resultado padronizado da execução de um comando PowerShell."""

    command: str
    returncode: int
    stdout: str
    dry_run: bool
    timed_out: bool = False
    duration_sec: float = 0.0

    @property
    def success(self) -> bool:
        """Indica se o comando finalizou com código 0 e sem timeout."""
        return not self.timed_out and self.returncode == 0


class PowerShellRunner:
    """Executa comandos PowerShell sem janela visível, com suporte a Dry-Run."""

    def __init__(self, logger: logging.Logger | None = None) -> None:
        self.logger = logger or logging.getLogger("optidesk")

    def run(
        self,
        command: str,
        *,
        dry_run: bool = False,
        timeout: int | None = TIMEOUT_RAPIDO,
        on_output: Callable[[str], None] | None = None,
    ) -> ExecutionResult:
        """Executa um script PowerShell via ``subprocess.Popen``.

        Args:
            command: Comando PowerShell em texto claro (nunca usar ``-EncodedCommand``).
            dry_run: Quando True, apenas registra o comando sem alterar o sistema.
            timeout: Limite em segundos (use constantes ``TIMEOUT_*``).
            on_output: Callback opcional chamado a cada linha decodificada.

        Returns:
            ``ExecutionResult`` com saída combinada, código de retorno e duração.
        """
        if dry_run:
            self.logger.info("[DRY-RUN] %s", command)
            if on_output:
                on_output(f"[DRY-RUN] {command}")
            return ExecutionResult(
                command=command,
                returncode=0,
                stdout="",
                dry_run=True,
                timed_out=False,
                duration_sec=0.0,
            )

        start = time.monotonic()
        script = f"{PS_SCRIPT_PREFIX}{command}"
        self.logger.info("Executando PowerShell: %s", command)

        cmd = [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            script,
        ]

        output_lines: list[str] = []
        timed_out = False

        try:
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                creationflags=CREATE_NO_WINDOW,
            )
        except OSError as exc:
            self.logger.error("Falha ao iniciar PowerShell: %s", exc)
            return ExecutionResult(
                command=command,
                returncode=-1,
                stdout=str(exc),
                dry_run=False,
                timed_out=False,
                duration_sec=round(time.monotonic() - start, 3),
            )

        def _read_stdout_bytes() -> None:
            if process.stdout is None:
                return
            for raw_line in iter(process.stdout.readline, b""):
                text_line = decode_output_line(raw_line)
                if text_line:
                    output_lines.append(text_line)
                    self.logger.info("[PS] %s", text_line)
                    if on_output:
                        on_output(text_line)
            process.stdout.close()

        reader = threading.Thread(target=_read_stdout_bytes, daemon=True)
        reader.start()

        try:
            returncode = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            process.kill()
            returncode = -1
            self.logger.error("Timeout (%ss) ao executar comando: %s", timeout, command)

        reader.join(timeout=2)
        duration = round(time.monotonic() - start, 3)

        self.logger.info(
            "Finalizado (rc=%s, duracao=%.2fs, timeout=%s)",
            returncode,
            duration,
            timed_out,
        )

        return ExecutionResult(
            command=command,
            returncode=returncode,
            stdout="\n".join(output_lines),
            dry_run=False,
            timed_out=timed_out,
            duration_sec=duration,
        )
