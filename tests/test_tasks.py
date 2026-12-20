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


def test_novas_tarefas_elegiveis_por_perfil() -> None:
    gamer_ids = {tarefa.id for tarefa in obter_tarefas_por_perfil("gamer")}
    modesto_ids = {tarefa.id for tarefa in obter_tarefas_por_perfil("modesto")}
    corporativo_ids = {tarefa.id for tarefa in obter_tarefas_por_perfil("corporativo")}

    assert "game_mode" in gamer_ids
    assert "game_mode" not in modesto_ids
    assert "game_dvr_off" in gamer_ids | modesto_ids
    assert "apps_segundo_plano_off" in gamer_ids & modesto_ids
    assert "fast_startup_off" in gamer_ids
    assert "fast_startup_off" not in modesto_ids | corporativo_ids
    assert "plano_energia_alto_desempenho" in gamer_ids
    assert "winsxs_cleanup" in gamer_ids & modesto_ids & corporativo_ids
    winsxs = obter_tarefa_por_id("winsxs_cleanup")
    assert winsxs is not None
    assert winsxs.perfis == []


def test_tarefas_multichave_definem_todas_as_propriedades_para_backup() -> None:
    game_mode = obter_tarefa_por_id("game_mode")
    game_dvr = obter_tarefa_por_id("game_dvr_off")

    assert game_mode is not None
    assert len(game_mode.propriedades_registro) == 2
    assert "AllowAutoGameMode" in game_mode.comando_aplicar
    assert "AutoGameModeEnabled" in game_mode.comando_aplicar
    assert game_dvr is not None
    assert len(game_dvr.propriedades_registro) == 2
    assert "GameDVR_Enabled" in game_dvr.comando_aplicar
    assert "AppCaptureEnabled" in game_dvr.comando_aplicar


def test_transparencia_nao_tem_barra_dupla_no_caminho() -> None:
    tarefa = obter_tarefa_por_id("transparencia")

    assert tarefa is not None
    assert r"Microsoft\\Windows" not in (tarefa.comando_reverter or "")


def test_plano_energia_nao_rebaixa_desempenho_maximo() -> None:
    tarefa = obter_tarefa_por_id("plano_energia_alto_desempenho")

    assert tarefa is not None
    assert "already_ultimate_performance" in tarefa.comando_aplicar
    assert "e9a42b02-d5df-448d-aa00-03f14749eb61" in tarefa.comando_aplicar
    assert "1a8a1584-" in tarefa.comando_aplicar
    assert "powercfg /list" in tarefa.comando_aplicar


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
    assert "exit 0" in tarefa.comando_aplicar
    assert "exit 1" not in tarefa.comando_aplicar
