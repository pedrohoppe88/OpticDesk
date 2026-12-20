"""Testes do catálogo de tarefas do OptiDesk."""

from __future__ import annotations

from src.core.tasks import CATALOGO_TAREFAS, Tarefa, obter_tarefa_por_id, obter_tarefas_por_perfil


def test_catalogo_contem_tarefas_unicas() -> None:
    ids = [tarefa.id for tarefa in CATALOGO_TAREFAS]

    assert ids
    assert len(ids) == len(set(ids))


def test_tarefas_de_registro_garantem_criacao_da_chave() -> None:
    registro = [
        tarefa
        for tarefa in CATALOGO_TAREFAS
        if tarefa.escopo in {"HKLM", "HKCU"}
    ]

    assert registro
    for tarefa in registro:
        assert "New-Item" in tarefa.comando_aplicar
        assert "Set-ItemProperty" in tarefa.comando_aplicar


def test_perfil_gamer_retorna_tarefas_compativeis() -> None:
    tarefas = obter_tarefas_por_perfil("gamer")
    ids = {tarefa.id for tarefa in tarefas}

    assert "dism_reparo" in ids
    assert "defrag_otimizado" in ids
    assert "servicos_jogos" not in ids


def test_obter_tarefa_por_id() -> None:
    tarefa = obter_tarefa_por_id("sfc_reparo")

    assert isinstance(tarefa, Tarefa)
    assert tarefa.nome == "Verificação dos arquivos protegidos"


def test_catalogo_nao_contem_comandos_proibidos() -> None:
    texto = "\n".join(
        " ".join(
            [
                tarefa.comando_aplicar,
                tarefa.comando_verificar or "",
                tarefa.comando_reverter or "",
            ]
        )
        for tarefa in CATALOGO_TAREFAS
    ).lower()

    proibidos = (
        "emptyworkingset",
        "compact.exe",
        "dism /resetbase",
        "-encodedcommand",
        "disablememoryintegrity",
        "bcdedit",
        "hpet",
    )
    for proibido in proibidos:
        assert proibido not in texto


def test_otimizacao_unidades_separa_ssd_e_hdd() -> None:
    tarefa = obter_tarefa_por_id("defrag_otimizado")

    assert tarefa is not None
    assert "defrag.exe" in tarefa.comando_aplicar
    assert "$env:SystemDrive" in tarefa.comando_aplicar
    assert "/O" in tarefa.comando_aplicar


def test_limpeza_temporarios_informa_bytes_liberados_e_falhas() -> None:
    tarefa = obter_tarefa_por_id("temporarios_usuario")

    assert tarefa is not None
    assert "bytes_freed" in tarefa.comando_aplicar
    assert "net_change_bytes" in tarefa.comando_aplicar
    assert "deleted_count" in tarefa.comando_aplicar
    assert "skipped_count" in tarefa.comando_aplicar
    assert "failed_count" in tarefa.comando_aplicar
    assert "status = $status" in tarefa.comando_aplicar
    assert "$item.Name -eq '.net'" in tarefa.comando_aplicar
    assert "$item.Name -like '_MEI*'" in tarefa.comando_aplicar
    assert "exit 1" in tarefa.comando_aplicar
