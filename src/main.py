"""Ponto de entrada do OptiDesk."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from tkinter import messagebox

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.utils.admin import is_admin, request_elevation
from src.ui.app import OptiDeskApp


def main() -> int:
    """Solicita UAC quando necessário e inicia a interface."""
    if os.name == "nt" and not is_admin():
        if not request_elevation():
            messagebox.showerror(
                "Privilégios de Administrador",
                "A elevação UAC foi cancelada ou não pôde ser iniciada.\n\n"
                "Execute o OptiDesk como Administrador para usar tarefas "
                "SISTEMA e HKLM.",
            )
            return 1
        return 0

    app = OptiDeskApp()
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
