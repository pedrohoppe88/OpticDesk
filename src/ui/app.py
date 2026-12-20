"""Interface principal do OptiDesk usando CustomTkinter."""

from __future__ import annotations

import json
import queue
import threading
import webbrowser
from pathlib import Path
from tkinter import StringVar
from time import monotonic
from typing import cast

import customtkinter as ctk

from src.core.backup import BackupManager
from src.core.benchmark import BenchmarkManager
from src.core.diagnostics import DiagnosticsCollector
from src.core.logger import create_execution_file_handler, setup_logger
from src.core.reporter import ReportGenerator
from src.core.runner import ExecutionResult, PowerShellRunner
from src.core.tasks import Perfil, Tarefa, obter_tarefas_por_perfil
from src.utils.admin import check_hkcu_user_mismatch, is_admin
from src.utils.paths import get_logs_dir, get_resource_path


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
        self._viewing_historical_log = False
        self._current_run_messages: list[str] = []
        self._execution_log_path: Path | None = None
        self._log_history_files: dict[str, Path] = {}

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
        frame.grid_columnconfigure(1, weight=1)

        ctk.CTkButton(
            frame,
            text="Coletar diagnóstico",
            command=self._collect_diagnostics,
        ).grid(row=0, column=0, padx=12, pady=12, sticky="w")
        ctk.CTkButton(
            frame,
            text="Analisar Component Store (DISM)",
            command=self._analyze_component_store,
        ).grid(row=0, column=1, padx=12, pady=12, sticky="w")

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
        frame.grid_rowconfigure(1, weight=1)

        toolbar = ctk.CTkFrame(frame)
        toolbar.grid(row=0, column=0, padx=12, pady=(12, 4), sticky="ew")
        toolbar.grid_columnconfigure(0, weight=1)
        self.log_history_var = StringVar(value="Nenhum log salvo")
        self.log_history_menu = ctk.CTkOptionMenu(
            toolbar,
            variable=self.log_history_var,
            values=["Nenhum log salvo"],
        )
        self.log_history_menu.grid(row=0, column=0, padx=8, pady=8, sticky="ew")
        ctk.CTkButton(
            toolbar,
            text="Atualizar histórico",
            command=self._refresh_log_history,
            width=140,
        ).grid(row=0, column=1, padx=4, pady=8)
        ctk.CTkButton(
            toolbar,
            text="Exibir selecionado",
            command=self._show_selected_log,
            width=140,
        ).grid(row=0, column=2, padx=4, pady=8)
        ctk.CTkButton(
            toolbar,
            text="Execução atual",
            command=self._show_current_execution_log,
            width=120,
        ).grid(row=0, column=3, padx=4, pady=8)
        ctk.CTkButton(
            toolbar,
            text="Limpar tela",
            command=self._clear_log_view,
            width=100,
        ).grid(row=0, column=4, padx=8, pady=8)
        ctk.CTkButton(
            toolbar,
            text="Validar pós-reinício",
            command=self._validate_latest_pending_reboot,
            width=150,
        ).grid(row=0, column=5, padx=4, pady=8)

        self.logs_text = ctk.CTkTextbox(frame, wrap="word")
        self.logs_text.grid(row=1, column=0, padx=12, pady=(4, 12), sticky="nsew")
        self._refresh_log_history()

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
            if self._execution_log_path is not None:
                self._current_run_messages.append(message)
            if not self._viewing_historical_log:
                self.logs_text.insert("end", message + "\n")
                self.logs_text.see("end")
        self.after(100, self._drain_log_queue)

    def _refresh_log_history(self) -> None:
        """Atualiza a lista de arquivos de log sem remover registros antigos."""
        files = list(get_logs_dir().glob("execution_*.log"))
        files.extend(get_logs_dir().glob("optidesk_*.log"))
        unique_files = {path.resolve(): path for path in files}
        ordered_files = sorted(
            unique_files.values(),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )
        self._log_history_files = {
            path.name: path for path in ordered_files
        }
        labels = list(self._log_history_files) or ["Nenhum log salvo"]
        selected = self.log_history_var.get()
        self.log_history_menu.configure(values=labels)
        self.log_history_var.set(selected if selected in labels else labels[0])

    def _show_selected_log(self) -> None:
        """Carrega o arquivo selecionado na tela, sem alterar o arquivo salvo."""
        path = self._log_history_files.get(self.log_history_var.get())
        if path is None:
            return
        try:
            with path.open("r", encoding="utf-8", errors="replace") as log_file:
                content = log_file.read()
        except OSError as exc:
            self.logger.error("Não foi possível abrir o log %s: %s", path, exc)
            return
        self._viewing_historical_log = True
        self.logs_text.delete("1.0", "end")
        self.logs_text.insert("1.0", content or "[Arquivo de log vazio]")
        self.logs_text.see("end")

    def _show_current_execution_log(self) -> None:
        """Volta à visualização do log da execução atual."""
        self._viewing_historical_log = False
        self.logs_text.delete("1.0", "end")
        if self._current_run_messages:
            self.logs_text.insert("1.0", "\n".join(self._current_run_messages))
            self.logs_text.see("end")

    def _clear_log_view(self) -> None:
        """Limpa somente a visualização atual; os arquivos persistidos são mantidos."""
        self.logs_text.delete("1.0", "end")
        self._viewing_historical_log = False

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
            f"Atividade pontual dos discos: {data['disk_activity']}\n"
            f"Notebook: {data['is_laptop']}\n"
            f"Top processos RAM: {data['top_ram_processes']}\n"
            f"Top processos CPU acumulada (segundos): {data['top_cpu_processes']}\n"
        )
        self.after(0, lambda: self._finish_diagnostics(text))

    def _analyze_component_store(self) -> None:
        if self._busy:
            return
        self._set_busy(True)
        self.diagnostics_text.delete("1.0", "end")
        self.diagnostics_text.insert(
            "1.0",
            "Analisando o Component Store com DISM. Isso pode levar alguns minutos...\n",
        )
        threading.Thread(
            target=self._component_store_worker,
            daemon=True,
        ).start()

    def _component_store_worker(self) -> None:
        result = self.diagnostics.analyze_component_store()
        self.after(0, lambda: self._finish_component_store_analysis(result))

    def _finish_component_store_analysis(self, result: ExecutionResult) -> None:
        output = result.stdout.strip() or "(DISM não retornou texto.)"
        status = "concluída" if result.success else "falhou"
        text = (
            f"Análise do Component Store {status} "
            f"(código {result.returncode}, {result.duration_sec:.1f}s):\n{output}"
        )
        self.diagnostics_text.delete("1.0", "end")
        self.diagnostics_text.insert("1.0", text)
        self._set_busy(False)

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

        while True:
            try:
                self.log_queue.get_nowait()
            except queue.Empty:
                break
        session_id, session_dir = self.benchmark.create_session()
        dry_run = bool(self.dry_run.get())
        perfil = cast(Perfil, self.profile.get())
        self._current_run_messages = []
        self._execution_log_path = get_logs_dir() / f"execution_{session_id}.log"
        self._viewing_historical_log = False
        self.logs_text.delete("1.0", "end")
        self.logs_text.insert(
            "1.0",
            f"Iniciando execução {session_id}...\n",
        )
        self._show_logs()
        self._set_busy(True)
        threading.Thread(
            target=self._tasks_worker,
            args=(selected, session_id, session_dir, dry_run, perfil),
            daemon=True,
        ).start()

    def _tasks_worker(
        self,
        selected: list[Tarefa],
        session_id: str,
        session_dir: Path,
        dry_run: bool,
        perfil: Perfil,
    ) -> None:
        session_log_handler = create_execution_file_handler(session_id)
        self.logger.addHandler(session_log_handler)
        task_results: list[dict[str, object]] = []
        try:
            self.logger.info(
                "Iniciando execução %s | perfil=%s | dry_run=%s | tarefas=%s",
                session_id,
                perfil,
                dry_run,
                ", ".join(tarefa.id for tarefa in selected),
            )
            baseline = self.benchmark.collect_snapshot("baseline")
            self.benchmark.save_snapshot(session_id, "baseline", baseline)

            states: dict[str, object] = {}
            self.backup.create_restore_point(session_id, dry_run=dry_run)
            self.backup.export_hkcu_keys(session_id, dry_run=dry_run)

            for tarefa in selected:
                if tarefa.propriedades_registro:
                    try:
                        entries = [
                            self.backup.capture_registry_property(
                                path,
                                name,
                                dry_run=dry_run,
                            )
                            for path, name in tarefa.propriedades_registro
                        ]
                    except RuntimeError as exc:
                        self.logger.error(
                            "Execução cancelada antes de alterar %s: "
                            "não foi possível capturar o estado original (%s).",
                            tarefa.nome,
                            exc,
                        )
                        return
                    states[tarefa.id] = {
                        "kind": "registry_group",
                        "entries": entries,
                    }
                elif tarefa.id == "plano_energia_alto_desempenho":
                    try:
                        states[tarefa.id] = self.backup.capture_active_power_scheme(
                            dry_run=dry_run,
                        )
                    except RuntimeError as exc:
                        self.logger.error(
                            "Execução cancelada antes de alterar o plano de energia: %s",
                            exc,
                        )
                        return

            for tarefa in selected:
                self.logger.info("Executando: %s", tarefa.nome)
                result = self.runner.run(
                    tarefa.comando_aplicar,
                    dry_run=dry_run,
                    timeout=1200
                    if tarefa.id in {"dism_reparo", "sfc_reparo", "winsxs_cleanup"}
                    else 300,
                )
                task_status = "simulated" if dry_run else (
                    "completed" if result.success else "failed"
                )
                if tarefa.id == "temporarios_usuario" and not dry_run:
                    try:
                        task_output = json.loads(result.stdout.strip().splitlines()[-1])
                    except (json.JSONDecodeError, IndexError):
                        self.logger.warning(
                            "A limpeza de temporários não retornou o resumo JSON esperado."
                        )
                        task_status = "failed"
                    else:
                        if not isinstance(task_output, dict) or task_output.get(
                            "status"
                        ) not in {"completed", "partial", "skipped"}:
                            self.logger.warning(
                                "A limpeza de temporários retornou um status JSON inválido."
                            )
                            task_status = "failed"
                        else:
                            reported_status = str(task_output["status"])
                            task_status = (
                                "failed"
                                if not result.success and reported_status == "completed"
                                else reported_status
                            )
                if (
                    tarefa.id == "plano_energia_alto_desempenho"
                    and not dry_run
                ):
                    try:
                        task_output = json.loads(result.stdout.strip().splitlines()[-1])
                    except (json.JSONDecodeError, IndexError):
                        self.logger.warning(
                            "A tarefa de plano de energia não retornou o resumo JSON esperado."
                        )
                        task_status = "failed"
                    else:
                        if (
                            isinstance(task_output, dict)
                            and task_output.get("status") in {"completed", "skipped"}
                        ):
                            task_status = str(task_output["status"])
                        else:
                            self.logger.warning(
                                "A tarefa de plano de energia retornou um status JSON inválido."
                            )
                            task_status = "failed"

                task_results.append(
                    {
                        "task_id": tarefa.id,
                        "task_name": tarefa.nome,
                        "status": task_status,
                        "returncode": result.returncode,
                        "timed_out": result.timed_out,
                    }
                )
                if not result.success and not dry_run:
                    self.logger.error(
                        "Falha em %s (rc=%s, timeout=%s): %s",
                        tarefa.nome,
                        result.returncode,
                        result.timed_out,
                        result.stdout,
                    )
                elif task_status in {"partial", "skipped"}:
                    self.logger.warning(
                        "Tarefa %s terminou parcialmente: %s",
                        tarefa.nome,
                        result.stdout,
                    )
                else:
                    self.logger.info("Resultado de %s: %s", tarefa.nome, task_status)

            if not dry_run:
                states_path = self.backup.save_state_backup(session_id, states)
                immediate = self.benchmark.collect_snapshot("after_immediate")
                self.benchmark.save_snapshot(session_id, "after_immediate", immediate)
                self.benchmark.save_pending_reboot(
                    session_id,
                    baseline_boot_event_timestamp=baseline.boot_event_timestamp,
                    task_results=task_results,
                )
                self.reporter.generate(
                    session_id,
                    baseline.to_dict(),
                    immediate.to_dict(),
                    task_results=task_results,
                )
                self.logger.info("Sessão criada em: %s", session_dir)
                self.logger.info("Backup de estado: %s", states_path)
                statuses = [str(result["status"]) for result in task_results]
                completed_count = statuses.count("completed")
                partial_count = statuses.count("partial") + statuses.count("skipped")
                failed_count = statuses.count("failed")
                if partial_count or failed_count:
                    self.logger.warning(
                        "Execução %s finalizada com pendências: %s concluídas, "
                        "%s parciais/ignoradas, %s falharam.",
                        session_id,
                        completed_count,
                        partial_count,
                        failed_count,
                    )
                else:
                    self.logger.info(
                        "Execução %s concluída: %s tarefas concluídas.",
                        session_id,
                        completed_count,
                    )
            else:
                self.logger.info(
                    "Dry-Run concluído: nenhuma alteração foi aplicada; "
                    "%s tarefas simuladas.",
                    len(task_results),
                )
        finally:
            self.logger.removeHandler(session_log_handler)
            session_log_handler.close()
            self.after(0, self._finish_task_run)

    def _validate_latest_pending_reboot(self) -> None:
        """Inicia a validação da sessão mais recente após uma reinicialização."""
        if self._busy:
            return
        pending = self.benchmark.get_latest_pending_session()
        if pending is None:
            self.logger.info("Não há sessão aguardando validação pós-reinício.")
            return

        session_id, state = pending
        if not state.get("baseline_boot_event_timestamp"):
            baseline = self.benchmark.load_snapshot(session_id, "baseline")
            baseline_boot = baseline.get("boot_event_timestamp")
            if baseline_boot:
                state["baseline_boot_event_timestamp"] = baseline_boot
                self.logger.info(
                    "Usando o timestamp do snapshot baseline para validar a sessão %s.",
                    session_id,
                )
            else:
                self.logger.warning(
                    "A sessão %s não possui timestamp de boot inicial; "
                    "não é possível confirmar o reinício.",
                    session_id,
                )
                return

        self._execution_log_path = get_logs_dir() / f"execution_{session_id}.log"
        self._current_run_messages = []
        self._viewing_historical_log = False
        self.logs_text.delete("1.0", "end")
        self.logs_text.insert(
            "1.0",
            f"Validando sessão {session_id} após reinício...\n",
        )
        self._show_logs()
        self._set_busy(True)
        threading.Thread(
            target=self._reboot_validation_worker,
            args=(session_id, state),
            daemon=True,
        ).start()

    def _reboot_validation_worker(
        self,
        session_id: str,
        state: dict[str, object],
    ) -> None:
        """Coleta e salva o snapshot quando um novo evento de boot é confirmado."""
        session_log_handler = create_execution_file_handler(session_id)
        self.logger.addHandler(session_log_handler)
        try:
            baseline_boot = state.get("baseline_boot_event_timestamp")
            current_boot = self.benchmark.get_boot_event()
            current_timestamp = current_boot.get("boot_event_timestamp")
            if not current_timestamp:
                self.logger.error(
                    "Não foi possível ler um evento de boot para validar a sessão %s.",
                    session_id,
                )
                return
            if current_timestamp == baseline_boot:
                self.logger.warning(
                    "Nenhum novo boot detectado para a sessão %s. "
                    "Reinicie o Windows e aguarde a inicialização estabilizar.",
                    session_id,
                )
                return

            baseline = self.benchmark.load_snapshot(session_id, "baseline")
            if not baseline:
                self.logger.error(
                    "Snapshot baseline ausente para a sessão %s; "
                    "não é possível gerar a comparação pós-reinício.",
                    session_id,
                )
                return

            after_reboot = self.benchmark.collect_snapshot("after_reboot")
            if (
                not after_reboot.boot_event_timestamp
                or after_reboot.boot_event_timestamp == baseline_boot
            ):
                self.logger.warning(
                    "O evento de boot mudou durante a validação da sessão %s; "
                    "nenhum snapshot pós-reinício foi confirmado.",
                    session_id,
                )
                return

            task_results = state.get("task_results", [])
            if not isinstance(task_results, list) or not all(
                isinstance(item, dict) for item in task_results
            ):
                self.logger.warning(
                    "Resultados de tarefas inválidos no estado da sessão %s; "
                    "o relatório pós-reinício não incluirá esse resumo.",
                    session_id,
                )
                task_results = []

            self.benchmark.save_snapshot(session_id, "after_reboot", after_reboot)
            self.reporter.generate(
                session_id,
                baseline,
                after_reboot.to_dict(),
                task_results=task_results,
            )
            self.benchmark.mark_reboot_check_completed(
                session_id,
                after_reboot.boot_event_timestamp or current_timestamp,
            )
            self.logger.info(
                "Validação pós-reinício concluída para a sessão %s. "
                "Relatório atualizado.",
                session_id,
            )
        finally:
            self.logger.removeHandler(session_log_handler)
            session_log_handler.close()
            self.after(0, self._finish_task_run)

    def _finish_task_run(self) -> None:
        """Atualiza o histórico depois de finalizar a execução."""
        self._set_busy(False)
        self._refresh_log_history()
        if self._execution_log_path is not None:
            self.log_history_var.set(self._execution_log_path.name)

    def _open_latest_report(self) -> None:
        sessions_dir = self.reporter.sessions_dir
        candidates = list(sessions_dir.glob("*/report.html"))
        if not candidates:
            self.logger.warning("Nenhum relatório foi encontrado.")
            self._show_logs()
            return
        report = max(candidates, key=lambda path: path.stat().st_mtime)
        webbrowser.open(report.resolve().as_uri())
