"""Verificação de privilégios UAC e detecção de discrepância de usuário HKCU."""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
from pathlib import Path

CREATE_NO_WINDOW = 0x08000000
PS_UTF8_PREFIX = (
    "[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false); "
    "$ProgressPreference = 'SilentlyContinue'; "
)


def is_admin() -> bool:
    """Retorna True se o processo atual estiver rodando com privilégios de Administrador."""
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def request_elevation() -> bool:
    """Solicita elevação UAC relançando o executável ou script atual.

    Returns:
        True se a solicitação foi iniciada com sucesso (código > 32), False caso contrário.
    """
    if getattr(sys, "frozen", False):
        executable = sys.executable
        params = subprocess.list2cmdline(sys.argv[1:])
        working_directory = os.getcwd()
    else:
        executable = sys.executable
        script_path = str(Path(os.path.abspath(sys.argv[0])))
        params = subprocess.list2cmdline([script_path, *sys.argv[1:]])
        working_directory = str(Path(script_path).resolve().parent.parent)

    try:
        result = ctypes.windll.shell32.ShellExecuteW(
            None,
            "runas",
            executable,
            params,
            working_directory,
            1,
        )
        return int(result) > 32
    except (AttributeError, OSError):
        return False


def get_current_process_user() -> str:
    """Retorna o nome do usuário dono do processo atual (CurrentProcessUser)."""
    return os.environ.get("USERNAME", "").strip()


def get_interactive_session_user() -> str | None:
    """Obtém o usuário da sessão interativa verificando o dono de ``explorer.exe``.

    Returns:
        Nome do usuário (InteractiveUser) sem domínio, ou None se indisponível.
    """
    ps_script = (
        PS_UTF8_PREFIX
        + "$p = Get-CimInstance Win32_Process -Filter \"Name='explorer.exe'\" | Select-Object -First 1; "
        "if ($p) { ($p | Invoke-CimMethod -MethodName GetOwner).User }"
    )
    try:
        completed = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                ps_script,
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            creationflags=CREATE_NO_WINDOW,
        )
        raw = completed.stdout.strip()
        if not raw:
            return None
        return raw.splitlines()[0].split("\\")[-1].strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def check_hkcu_user_mismatch() -> tuple[bool, str, str | None]:
    """Compara ``InteractiveUser`` (explorer.exe) com ``CurrentProcessUser``.

    Quando há discrepância, tarefas de ``escopo="HKCU"`` devem ser avisadas ou puladas
    para não alterar o registro da conta administrativa errada.

    Returns:
        Tupla ``(has_mismatch, current_process_user, interactive_user)``.
    """
    process_user = get_current_process_user()
    interactive_user = get_interactive_session_user()
    if not process_user or not interactive_user:
        return False, process_user, interactive_user
    mismatch = process_user.casefold() != interactive_user.casefold()
    return mismatch, process_user, interactive_user
