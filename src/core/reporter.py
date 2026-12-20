"""Gerador de comparações Antes/Depois e relatórios HTML autocontidos."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any, Literal

from src.utils.paths import get_sessions_dir

Classificacao = Literal["improved", "stable", "regressed", "unavailable", "pending"]


def classificar_variacao(
    antes: float | None,
    depois: float | None,
    *,
    higher_is_better: bool = False,
    deadzone_percent: float = 5.0,
    deadzone_absolute: float = 0.0,
) -> tuple[Classificacao, float | None]:
    """Classifica uma variação usando margens percentuais e absolutas de ruído."""
    if antes is None or depois is None:
        return "unavailable", None

    delta = depois - antes
    noise = max(abs(antes) * deadzone_percent / 100.0, deadzone_absolute)
    if abs(delta) <= noise:
        return "stable", round(delta, 3)

    if higher_is_better:
        classificacao: Classificacao = "improved" if delta > 0 else "regressed"
    else:
        classificacao = "improved" if delta < 0 else "regressed"
    return classificacao, round(delta, 3)


def comparar_snapshots(
    baseline: dict[str, Any],
    depois: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    """Compara as métricas principais e normalizadas dos snapshots."""
    metricas: dict[str, dict[str, Any]] = {}
    immediate_snapshot = depois.get("stage") == "after_immediate"
    boot_event_changed = (
        baseline.get("boot_event_timestamp") is not None
        and depois.get("boot_event_timestamp") is not None
        and baseline.get("boot_event_timestamp") != depois.get("boot_event_timestamp")
    )
    regras = {
        "boot_time_sec": {"higher_is_better": False, "deadzone_percent": 5.0, "deadzone_absolute": 1.0},
        "cpu_usage_percent": {"higher_is_better": False, "deadzone_percent": 10.0, "deadzone_absolute": 2.0},
        "ram_free_gb": {"higher_is_better": True, "deadzone_percent": 5.0, "deadzone_absolute": 0.25},
    }

    for nome, regra in regras.items():
        antes = baseline.get(nome)
        atual = depois.get(nome)
        classificacao, delta = classificar_variacao(
            float(antes) if antes is not None else None,
            float(atual) if atual is not None else None,
            **regra,
        )
        boot_validation_pending = (
            depois.get("stage") == "after_reboot"
            and nome == "boot_time_sec"
            and not boot_event_changed
        )
        if classificacao != "unavailable" and (
            immediate_snapshot or boot_validation_pending
        ):
            classificacao = "pending"
            if nome == "boot_time_sec" and (
                immediate_snapshot or not boot_event_changed
            ):
                delta = None
        metricas[nome] = {
            "before": antes,
            "after": atual,
            "delta": delta,
            "classification": classificacao,
        }

    manual_antes = baseline.get("manual_metrics", {}) or {}
    manual_depois = depois.get("manual_metrics", {}) or {}
    for nome in sorted(set(manual_antes) | set(manual_depois)):
        antes = manual_antes.get(nome)
        atual = manual_depois.get(nome)
        classificacao, delta = classificar_variacao(
            float(antes) if antes is not None else None,
            float(atual) if atual is not None else None,
        )
        if classificacao != "unavailable" and immediate_snapshot:
            classificacao = "pending"
        metricas[f"manual_{nome}"] = {
            "before": antes,
            "after": atual,
            "delta": delta,
            "classification": classificacao,
        }
    return metricas


class ReportGenerator:
    """Gera report.json e report.html dentro da pasta da sessão."""

    def __init__(self, sessions_dir: Path | None = None) -> None:
        self.sessions_dir = sessions_dir or get_sessions_dir()

    def generate(
        self,
        session_id: str,
        baseline: dict[str, Any],
        after: dict[str, Any],
        *,
        task_results: list[dict[str, Any]] | None = None,
    ) -> tuple[Path, Path]:
        """Gera os formatos JSON e HTML de um relatório da sessão."""
        session_dir = self.sessions_dir / session_id
        session_dir.mkdir(parents=True, exist_ok=True)
        metricas = comparar_snapshots(baseline, after)
        stage = after.get("stage")
        validation_status = (
            "pending_reboot_check"
            if stage == "after_immediate"
            else "reboot_check_completed"
            if stage == "after_reboot"
            else "unverified"
        )
        payload = {
            "session_id": session_id,
            "baseline": baseline,
            "after": after,
            "metrics": metricas,
            "validation_status": validation_status,
            "task_results": task_results or [],
        }

        json_path = session_dir / "report.json"
        json_path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        html_path = session_dir / "report.html"
        html_path.write_text(
            self._render_html(payload),
            encoding="utf-8",
        )
        return json_path, html_path

    def _render_html(self, payload: dict[str, Any]) -> str:
        linhas = []
        for nome, metrica in payload["metrics"].items():
            classificacao = metrica["classification"]
            linhas.append(
                "<tr>"
                f"<td>{html.escape(nome)}</td>"
                f"<td>{html.escape(str(metrica['before']))}</td>"
                f"<td>{html.escape(str(metrica['after']))}</td>"
                f"<td>{html.escape(str(metrica['delta']))}</td>"
                f"<td class=\"{html.escape(classificacao)}\">{html.escape(classificacao)}</td>"
                "</tr>"
            )

        tarefas = []
        for tarefa in payload.get("task_results", []):
            tarefas.append(
                "<tr>"
                f"<td>{html.escape(str(tarefa.get('task_name', tarefa.get('task_id', ''))))}</td>"
                f"<td>{html.escape(str(tarefa.get('status', 'unknown')))}</td>"
                f"<td>{html.escape(str(tarefa.get('returncode', '')))}</td>"
                "</tr>"
            )

        validation_note = (
            "Medição imediata: valores coletados logo após as tarefas. "
            "As classificações ficam pendentes até a validação pós-reinício; "
            "não representam ganho de desempenho confirmado."
            if payload.get("validation_status") == "pending_reboot_check"
            else "A comparação de CPU e RAM depende da carga de trabalho no momento da coleta."
            if payload.get("validation_status") == "reboot_check_completed"
            else "Este relatório não possui validação pós-reinício confirmada."
        )
        tabela = "\n".join(linhas)
        tabela_tarefas = "\n".join(tarefas)
        return f"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<title>OptiDesk - Relatorio da sessao {html.escape(payload['session_id'])}</title>
<style>
body {{ font-family: Segoe UI, Arial, sans-serif; margin: 32px; background: #17191d; color: #f4f4f4; }}
table {{ border-collapse: collapse; width: 100%; }}
th, td {{ border: 1px solid #4b4f58; padding: 10px; text-align: left; }}
th {{ background: #24272d; }}
.improved {{ color: #6ee7a8; }}
.stable {{ color: #e5e7eb; }}
.regressed {{ color: #f87171; }}
.unavailable {{ color: #fbbf24; }}
.pending {{ color: #fbbf24; }}
</style>
</head>
<body>
<h1>OptiDesk - Antes e Depois</h1>
<p>Sessao: {html.escape(payload['session_id'])}</p>
<p><strong>Status da validação:</strong> {html.escape(payload['validation_status'])}</p>
<p>{html.escape(validation_note)}</p>
<table>
<thead><tr><th>Metrica</th><th>Antes</th><th>Depois</th><th>Delta</th><th>Resultado</th></tr></thead>
<tbody>{tabela}</tbody>
</table>
<h2>Resultado das tarefas</h2>
<table>
<thead><tr><th>Tarefa</th><th>Status</th><th>Código de saída</th></tr></thead>
<tbody>{tabela_tarefas}</tbody>
</table>
</body>
</html>
"""
