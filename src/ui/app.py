"""Interface principal do OptiDesk usando CustomTkinter."""

from __future__ import annotations

import queue
import threading
import webbrowser
from tkinter import StringVar
from time import monotonic
from typing import cast

import customtkinter as ctk

from src.core.backup import BackupManager
from src.core.benchmark import BenchmarkManager
from src.core.diagnostics import DiagnosticsCollector
from src.core.logger import setup_logger
from src.core.reporter import ReportGenerator
from src.core.runner import PowerShellRunner
from src.core.tasks import Perfil, Tarefa, obter_tarefas_por_perfil
from src.utils.admin import check_hkcu_user_mismatch, is_admin
from src.utils.paths import get_resource_path


class OptiDeskApp(ctk.CTk):
    """Janela principal do aplicativo."""

    def __init__(self) -> None:
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title("OptiDesk - TI Optimizer")
        self.geometry("1120x720")
        self.minsize(900, 600)

        icon_path = get_resource_path("assets/icon.ico")
        if icon_path.exists():
            try:
                self.iconbitmap(str(icon_path))
            except (OSError, RuntimeError):
                pass

        self.log_queue: queue.Queue[str] = queue.Queue()
        self.logger = setup_logger(log_queue=self.log_queue)
        self.runner = PowerShellRunner(logger=self.logger)
        self.diagnostics = DiagnosticsCollector(self.runner, logger=self.logger)
        self.backup = BackupManager(self.runner, logger=self.logger)
        self.benchmark = BenchmarkManager(self.runner, self.diagnostics, logger=self.logger)
        self.reporter = ReportGenerator()
        self.dry_run = ctk.BooleanVar(value=False)
        self.profile = StringVar(value="modesto")
        self._busy = False
        self._diagnostics_cache: tuple[float, str] | None = None
        self._diagnostics_cache_ttl_sec = 30.0

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._create_sidebar()
        self._create_content()
        self.after(100, self._drain_log_queue)

    def _create_sidebar(self) -> None:
        sidebar = ctk.CTkFrame(self, width=220, corner_radius=0)
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_rowconfigure(8, weight=1)

        title = ctk.CTkLabel(
            sidebar,
            text="OptiDesk",
            font=ctk.CTkFont(size=22, weight="bold"),
        )
        title.grid(row=0, column=0, padx=20, pady=(24, 8), sticky="w")

        ctk.CTkLabel(sidebar, text="TI Optimizer", text_color="gray").grid(
            row=1, column=0, padx=20, pady=(0, 20), sticky="w"
        )

        ctk.CTkButton(sidebar, text="Diagnóstico", command=self._show_diagnostics).grid(
            row=2, column=0, padx=16, pady=6
        )
        ctk.CTkButton(sidebar, text="Otimização", command=self._show_optimization).grid(
            row=3, column=0, padx=16, pady=6
        )
        ctk.CTkButton(sidebar, text="Logs", command=self._show_logs).grid(
            row=4, column=0, padx=16, pady=6
        )

        ctk.CTkSwitch(
            sidebar,
            text="Modo Dry-Run",
            variable=self.dry_run,
        ).grid(row=5, column=0, padx=16, pady=(18, 8), sticky="w")

        ctk.CTkLabel(sidebar, text="Perfil").grid(
            row=6, column=0, padx=16, pady=(10, 4), sticky="w"
        )
        ctk.CTkOptionMenu(
            sidebar,
            values=["corporativo", "modesto", "gamer"],
            variable=self.profile,
            command=lambda _value: self._refresh_tasks(),
        ).grid(row=7, column=0, padx=16, pady=4, sticky="ew")

        ctk.CTkButton(
            sidebar,
            text="Abrir relatório",
            fg_color="#3f4a56",
            hover_color="#505d6b",
            command=self._open_latest_report,
        ).grid(row=9, column=0, padx=16, pady=16)

    def _create_content(self) -> None:
        self.content = ctk.CTkTabview(self)
        self.content.grid(row=0, column=1, padx=18, pady=18, sticky="nsew")
        self.tab_diagnostics = self.content.add("Diagnóstico")
        self.tab_optimization = self.content.add("Otimização")
        self.tab_logs = self.content.add("Logs")

        self._create_diagnostics_tab()
        self._create_optimization_tab()
        self._create_logs_tab()

    def _create_diagnostics_tab(self) -> None:
        frame = self.tab_diagnostics
        frame.grid_columnconfigure(0, weight=1)

        ctk.CTkButton(
            frame,
            text="Coletar diagnóstico",
            command=self._collect_diagnostics,
        ).grid(row=0, column=0, padx=12, pady=12, sticky="w")

        self.diagnostics_text = ctk.CTkTextbox(frame, wrap="word")
        self.diagnostics_text.grid(row=1, column=0, padx=12, pady=(4, 12), sticky="nsew")
        frame.grid_rowconfigure(1, weight=1)
        self.diagnostics_text.insert("1.0", "Clique em \"Coletar diagnóstico\" para iniciar.")

    def _create_optimization_tab(self) -> None:
        frame = self.tab_optimization
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(
            frame,
            text="Rotinas disponíveis",
            font=ctk.CTkFont(size=16, weight="bold"),
        ).grid(row=0, column=0, padx=12, pady=(12, 6), sticky="w")

        self.tasks_frame = ctk.CTkScrollableFrame(frame)
        self.tasks_frame.grid(row=1, column=0, padx=12, pady=6, sticky="nsew")
        self.task_vars: dict[str, ctk.BooleanVar] = {}

        ctk.CTkButton(
            frame,
            text="Executar tarefas selecionadas",
            command=self._run_selected_tasks,
            fg_color="#1f7a4d",
            hover_color="#299963",
        ).grid(row=2, column=0, padx=12, pady=12, sticky="e")
        self._refresh_tasks()

    def _create_logs_tab(self) -> None:
        frame = self.tab_logs
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(0, weight=1)
        self.logs_text = ctk.CTkTextbox(frame, wrap="word")
        self.logs_text.grid(row=0, column=0, padx=12, pady=12, sticky="nsew")

    def _show_diagnostics(self) -> None:
        self.content.set("Diagnóstico")

    def _show_optimization(self) -> None:
        self.content.set("Otimização")

    def _show_logs(self) -> None:
        self.content.set("Logs")

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy

    def _drain_log_queue(self) -> None:
        while True:
            try:
                message = self.log_queue.get_nowait()
            except queue.Empty:
                break
            self.logs_text.insert("end", message + "\n")
            self.logs_text.see("end")
        self.after(100, self._drain_log_queue)

    def _refresh_tasks(self) -> None:
        for widget in self.tasks_frame.winfo_children():
            widget.destroy()
        self.task_vars.clear()

        perfil = cast(Perfil, self.profile.get())
        for index, tarefa in enumerate(obter_tarefas_por_perfil(perfil)):
            var = ctk.BooleanVar(value=False)
            self.task_vars[tarefa.id] = var
            text = f"{tarefa.nome}\n{tarefa.descricao}"
            if tarefa.aviso:
                text += f"\nAviso: {tarefa.aviso}"
            ctk.CTkCheckBox(
                self.tasks_frame,
                text=text,
                variable=var,
            ).grid(row=index, column=0, padx=8, pady=8, sticky="w")

    def _collect_diagnostics(self) -> None:
        if self._busy:
            return
        if self._diagnostics_cache is not None:
            cached_at, cached_text = self._diagnostics_cache
            if monotonic() - cached_at <= self._diagnostics_cache_ttl_sec:
                self.diagnostics_text.delete("1.0", "end")
                self.diagnostics_text.insert(
                    "1.0",
                    cached_text + "\n[Resultado reutilizado da coleta recente.]",
                )
                return
        self._set_busy(True)
        self.diagnostics_text.delete("1.0", "end")
        self.diagnostics_text.insert("1.0", "Coletando diagnóstico...\n")
        threading.Thread(target=self._diagnostics_worker, daemon=True).start()

    def _diagnostics_worker(self) -> None:
        snapshot = self.diagnostics.collect_all()
        data = snapshot.to_dict()
        text = (
            f"Discos: {data['disks']}\n"
            f"SSD: {data['has_ssd']} | HDD: {data['has_hdd']}\n"
            f"RAM total: {data['ram_total_gb']} GB\n"
            f"RAM livre: {data['ram_free_gb']} GB\n"
            f"RAM em uso: {data['ram_used_gb']} GB\n"
            f"Tempo ligado: {data['uptime_str']}\n"
            f"TRIM desativado: {data['trim_disabled']}\n"
            f"Plano ativo: {data['active_power_scheme_guid']}\n"
            f"Pagefile automático: {data['automatic_pagefile']}\n"
            f"Notebook: {data['is_laptop']}\n"
            f"Top processos RAM: {data['top_ram_processes']}\n"
        )
        self.after(0, lambda: self._finish_diagnostics(text))

    def _finish_diagnostics(self, text: str) -> None:
        self.diagnostics_text.delete("1.0", "end")
        self.diagnostics_text.insert("1.0", text)
        self._diagnostics_cache = (monotonic(), text)
        self._set_busy(False)

    def _run_selected_tasks(self) -> None:
        if self._busy:
            return
        perfil = cast(Perfil, self.profile.get())
        selected = [
            tarefa
            for tarefa in obter_tarefas_por_perfil(perfil)
            if self.task_vars.get(tarefa.id, ctk.BooleanVar(value=False)).get()
        ]
        if not selected:
            self.logger.warning("Nenhuma tarefa selecionada.")
            self._show_logs()
            return

        if not is_admin():
            privileged_tasks = [
                tarefa
                for tarefa in selected
                if tarefa.escopo in {"SISTEMA", "HKLM"}
            ]
            if privileged_tasks:
                names = ", ".join(tarefa.nome for tarefa in privileged_tasks)
                self.logger.warning(
                    "Privilégios de Administrador ausentes. Tarefas SISTEMA/HKLM bloqueadas: %s",
                    names,
                )
                selected = [
                    tarefa
                    for tarefa in selected
                    if tarefa.escopo not in {"SISTEMA", "HKLM"}
                ]

        mismatch, process_user, interactive_user = check_hkcu_user_mismatch()
        if mismatch:
            hkcu_tasks = [tarefa for tarefa in selected if tarefa.escopo == "HKCU"]
            if hkcu_tasks:
                names = ", ".join(tarefa.nome for tarefa in hkcu_tasks)
                self.logger.warning(
                    "Tarefas HKCU puladas: usuário do processo %s difere do usuário interativo %s: %s",
                    process_user,
                    interactive_user,
                    names,
                )
                selected = [tarefa for tarefa in selected if tarefa.escopo != "HKCU"]

        if not selected:
            self._show_logs()
            return

        self._set_busy(True)
        threading.Thread(
            target=self._tasks_worker,
            args=(selected,),
            daemon=True,
        ).start()

    def _tasks_worker(self, selected: list[Tarefa]) -> None:
        session_id, session_dir = self.benchmark.create_session()
        dry_run = bool(self.dry_run.get())

        baseline = self.benchmark.collect_snapshot("baseline")
        self.benchmark.save_snapshot(session_id, "baseline", baseline)

        states: dict[str, object] = {}
        self.backup.create_restore_point(session_id, dry_run=dry_run)
        self.backup.export_hkcu_keys(session_id, dry_run=dry_run)

        registry_targets = {
            "animacoes": (
                r"HKCU:\Control Panel\Desktop\WindowMetrics",
                "MinAnimate",
            ),
            "transparencia": (
                r"HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
                "EnableTransparency",
            ),
            "sugestoes_inicio": (
                r"HKCU:\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager",
                "SubscribedContent-338388Enabled",
            ),
        }

        for tarefa in selected:
            target = registry_targets.get(tarefa.id)
            if target is not None:
                path, name = target
                states[tarefa.id] = self.backup.capture_registry_property(
                    path,
                    name,
                    dry_run=dry_run,
                )

        for tarefa in selected:
            self.logger.info("Executando: %s", tarefa.nome)
            result = self.runner.run(
                tarefa.comando_aplicar,
                dry_run=dry_run,
                timeout=1200 if tarefa.id in {"dism_reparo", "sfc_reparo"} else 300,
            )
            if not result.success and not dry_run:
                self.logger.error("Falha em %s: %s", tarefa.nome, result.stdout)

        if not dry_run:
            states_path = self.backup.save_state_backup(session_id, states)
            immediate = self.benchmark.collect_snapshot("after_immediate")
            self.benchmark.save_snapshot(session_id, "after_immediate", immediate)
            self.benchmark.save_pending_reboot(session_id)
            self.reporter.generate(
                session_id,
                baseline.to_dict(),
                immediate.to_dict(),
            )
            self.logger.info("Sessão criada em: %s", session_dir)
            self.logger.info("Backup de estado: %s", states_path)
        else:
            self.logger.info("Dry-Run concluído: nenhuma alteração foi aplicada.")

        self.after(0, lambda: self._set_busy(False))

    def _open_latest_report(self) -> None:
        sessions_dir = self.reporter.sessions_dir
        candidates = list(sessions_dir.glob("*/report.html"))
        if not candidates:
            self.logger.warning("Nenhum relatório foi encontrado.")
            self._show_logs()
            return
        report = max(candidates, key=lambda path: path.stat().st_mtime)
        webbrowser.open(report.resolve().as_uri())
