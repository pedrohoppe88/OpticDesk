"""Catálogo de tarefas seguras e reversíveis do OptiDesk."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Categoria = Literal[
    "manutencao_segura",
    "desempenho",
    "privacidade",
    "gamer",
    "armazenamento",
    "atualizacao",
]
Perfil = Literal["corporativo", "modesto", "gamer"]
Escopo = Literal["HKLM", "HKCU", "SISTEMA"]


@dataclass
class Tarefa:
    """Representa uma operação opcional do catálogo do aplicativo."""

    id: str
    nome: str
    descricao: str
    categoria: Categoria
    escopo: Escopo
    comando_aplicar: str
    perfis: list[Perfil] = field(default_factory=list)
    comando_verificar: str | None = None
    comando_reverter: str | None = None
    requer_reinicio: bool = False
    apenas_ssd: bool = False
    apenas_hd: bool = False
    apenas_desktop: bool = False
    aviso: str | None = None
    risco: Literal["baixo", "medio"] = "baixo"
    propriedades_registro: tuple[tuple[str, str], ...] = ()


def _garantir_registro(path: str, name: str, value: str, reg_type: str) -> str:
    """Gera um comando PowerShell que cria a chave antes de alterar a propriedade."""
    return (
        f"$p = '{path}'; "
        "if (-not (Test-Path $p)) { New-Item -Path $p -Force | Out-Null }; "
        f"Set-ItemProperty -Path $p -Name '{name}' -Value {value} -Type {reg_type}"
    )


def _verificar_registro(path: str, name: str) -> str:
    """Gera JSON com a presença e o valor atual de uma propriedade de Registro."""
    return (
        f"$p = '{path}'; $n = '{name}'; "
        "if (Test-Path $p) { "
        "$item = Get-ItemProperty -Path $p -Name $n -ErrorAction SilentlyContinue; "
        "if ($null -ne $item -and ($item.PSObject.Properties.Name -contains $n)) { "
        "@{ existe = $true; value = $item.$n } | ConvertTo-Json -Compress "
        "} else { @{ existe = $false } | ConvertTo-Json -Compress } "
        "} else { @{ existe = $false } | ConvertTo-Json -Compress }"
    )


CATALOGO_TAREFAS: tuple[Tarefa, ...] = (
    Tarefa(
        id="dism_reparo",
        nome="Reparo da imagem do Windows",
        descricao="Verifica e repara arquivos da imagem do Windows.",
        categoria="manutencao_segura",
        escopo="SISTEMA",
        comando_aplicar="DISM.exe /Online /Cleanup-Image /RestoreHealth",
        comando_verificar="DISM.exe /Online /Cleanup-Image /ScanHealth",
        requer_reinicio=False,
        risco="medio",
        aviso="Pode levar vários minutos e requer acesso à internet em alguns ambientes.",
    ),
    Tarefa(
        id="sfc_reparo",
        nome="Verificação dos arquivos protegidos",
        descricao="Executa o verificador de arquivos do sistema.",
        categoria="manutencao_segura",
        escopo="SISTEMA",
        comando_aplicar="SFC.exe /SCANNOW",
        comando_verificar="SFC.exe /VERIFYONLY",
        requer_reinicio=False,
        risco="medio",
    ),
    Tarefa(
        id="defrag_otimizado",
        nome="Otimização de unidades",
        descricao="Executa a otimização nativa apropriada para SSD ou HDD.",
        categoria="desempenho",
        escopo="SISTEMA",
        comando_aplicar="defrag.exe $env:SystemDrive /O",
        comando_verificar="defrag.exe $env:SystemDrive /A",
        requer_reinicio=False,
        risco="baixo",
    ),
    Tarefa(
        id="dns_limpar_cache",
        nome="Limpar cache DNS",
        descricao="Limpa o cache de resolução DNS do Windows.",
        categoria="manutencao_segura",
        escopo="SISTEMA",
        comando_aplicar="Clear-DnsClientCache",
        comando_verificar="@((Get-DnsClientCache | Select-Object -First 1 Entry, Status) | ConvertTo-Json -Depth 3)",
        risco="baixo",
    ),
    Tarefa(
        id="temporarios_usuario",
        nome="Limpeza de temporários do usuário",
        descricao="Remove apenas arquivos temporários da pasta do usuário atual.",
        categoria="manutencao_segura",
        escopo="SISTEMA",
        comando_aplicar=(
            "function Get-TempItemBytes { param($Entry); "
            "if (-not $Entry.PSIsContainer) { return [long]$Entry.Length }; "
            "$measure = Get-ChildItem -LiteralPath $Entry.FullName -File -Recurse -Force -ErrorAction Stop "
            "| Measure-Object -Property Length -Sum; "
            "if ($null -ne $measure.Sum) { return [long]$measure.Sum }; return [long]0 }; "
            "$tmp = [Environment]::GetEnvironmentVariable('TEMP', 'User'); "
            "if (-not $tmp -or -not (Test-Path -LiteralPath $tmp)) { "
            "@{ status = 'skipped'; reason = 'temp_path_unavailable'; bytes_freed = 0; "
            "deleted_count = 0; skipped_count = 0; failed_count = 0 } "
            "| ConvertTo-Json -Compress; exit 0 }; "
            "$items = @(Get-ChildItem -LiteralPath $tmp -Force -ErrorAction SilentlyContinue); "
            "$beforeMeasure = Get-ChildItem -LiteralPath $tmp -File -Recurse -Force -ErrorAction SilentlyContinue "
            "| Measure-Object -Property Length -Sum; "
            "$before = if ($null -ne $beforeMeasure.Sum) { [long]$beforeMeasure.Sum } else { 0 }; "
            "$errors = @(); $skipped = @(); $freed = [long]0; "
            "$deletedCount = 0; $skippedCount = 0; $failedCount = 0; "
            "foreach ($item in $items) { "
            "if ($item.PSIsContainer -and ($item.Name -eq '.net' -or $item.Name -like '_MEI*')) { "
            "$skippedCount++; $skipped += ('{0}: runtime_temp_protected' -f $item.FullName); continue }; "
            "$itemBytes = [long]0; "
            "try { "
            "$itemBytes = Get-TempItemBytes $item; "
            "Remove-Item -LiteralPath $item.FullName -Recurse -Force -ErrorAction Stop; "
            "$freed += $itemBytes; $deletedCount++ "
            "} catch { "
            "$failedCount++; $errors += ('{0}: {1}' -f $item.FullName, $_.Exception.Message); "
            "if (Test-Path -LiteralPath $item.FullName) { "
            "try { $remainingBytes = Get-TempItemBytes (Get-Item -LiteralPath $item.FullName -Force -ErrorAction Stop); "
            "$freed += [math]::Max([long]0, $itemBytes - $remainingBytes) } "
            "catch { $errors += ('{0}: size_after_failure: {1}' -f $item.FullName, $_.Exception.Message) } } "
            "} }; "
            "$afterMeasure = Get-ChildItem -LiteralPath $tmp -File -Recurse -Force -ErrorAction SilentlyContinue "
            "| Measure-Object -Property Length -Sum; "
            "$after = if ($null -ne $afterMeasure.Sum) { [long]$afterMeasure.Sum } else { 0 }; "
            "$netChange = $before - $after; "
            "$status = if ($failedCount -eq 0 -and $skippedCount -eq 0) { 'completed' } else { 'partial' }; "
            "@{ status = $status; "
            "path = $tmp; bytes_before = $before; bytes_after = $after; net_change_bytes = $netChange; "
            "bytes_freed = $freed; item_count = $items.Count; deleted_count = $deletedCount; "
            "skipped_count = $skippedCount; failed_count = $failedCount; "
            "skipped = @($skipped | Select-Object -First 10); errors = @($errors | Select-Object -First 10) } "
            "| ConvertTo-Json -Depth 3 -Compress; "
            "exit 0"
        ),
        comando_verificar="@{ TempPath = [Environment]::GetEnvironmentVariable('TEMP', 'User') } | ConvertTo-Json -Compress",
        requer_reinicio=False,
        risco="baixo",
        aviso="Arquivos em uso serão preservados.",
    ),
    Tarefa(
        id="lixeira",
        nome="Esvaziar lixeira",
        descricao="Remove permanentemente os itens da lixeira dos usuários ativos.",
        categoria="manutencao_segura",
        escopo="SISTEMA",
        comando_aplicar="Clear-RecycleBin -Force -ErrorAction SilentlyContinue",
        risco="medio",
        aviso="Os itens removidos não poderão ser restaurados pela lixeira.",
    ),
    Tarefa(
        id="animacoes",
        nome="Reduzir animações",
        descricao="Desativa os efeitos de animação das janelas no usuário atual.",
        categoria="desempenho",
        escopo="HKCU",
        perfis=["modesto", "gamer"],
        comando_aplicar=_garantir_registro(
            r"HKCU:\Control Panel\Desktop\WindowMetrics",
            "MinAnimate",
            "0",
            "String",
        ),
        comando_verificar=_verificar_registro(
            r"HKCU:\Control Panel\Desktop\WindowMetrics",
            "MinAnimate",
        ),
        comando_reverter=_garantir_registro(
            r"HKCU:\Control Panel\Desktop\WindowMetrics",
            "MinAnimate",
            "1",
            "String",
        ),
        propriedades_registro=(
            (r"HKCU:\Control Panel\Desktop\WindowMetrics", "MinAnimate"),
        ),
        requer_reinicio=False,
        risco="baixo",
    ),
    Tarefa(
        id="transparencia",
        nome="Desativar transparência",
        descricao="Desativa efeitos de transparência da interface no usuário atual.",
        categoria="desempenho",
        escopo="HKCU",
        perfis=["modesto", "gamer"],
        comando_aplicar=_garantir_registro(
            r"HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
            "EnableTransparency",
            "0",
            "DWord",
        ),
        comando_verificar=_verificar_registro(
            r"HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
            "EnableTransparency",
        ),
        comando_reverter=_garantir_registro(
            r"HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
            "EnableTransparency",
            "1",
            "DWord",
        ),
        propriedades_registro=(
            (
                r"HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
                "EnableTransparency",
            ),
        ),
        risco="baixo",
    ),
    Tarefa(
        id="sugestoes_inicio",
        nome="Ocultar sugestões no menu Iniciar",
        descricao="Remove sugestões de aplicativos no menu Iniciar.",
        categoria="privacidade",
        escopo="HKCU",
        perfis=["corporativo", "modesto"],
        comando_aplicar=_garantir_registro(
            r"HKCU:\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager",
            "SubscribedContent-338388Enabled",
            "0",
            "DWord",
        ),
        comando_verificar=_verificar_registro(
            r"HKCU:\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager",
            "SubscribedContent-338388Enabled",
        ),
        comando_reverter=_garantir_registro(
            r"HKCU:\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager",
            "SubscribedContent-338388Enabled",
            "1",
            "DWord",
        ),
        propriedades_registro=(
            (
                r"HKCU:\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager",
                "SubscribedContent-338388Enabled",
            ),
        ),
        risco="baixo",
    ),
    Tarefa(
        id="game_mode",
        nome="Ativar Modo de Jogo",
        descricao="Ativa as preferências de Modo de Jogo para o usuário atual.",
        categoria="gamer",
        escopo="HKCU",
        perfis=["gamer"],
        comando_aplicar=(
            _garantir_registro(
                r"HKCU:\Software\Microsoft\GameBar",
                "AllowAutoGameMode",
                "1",
                "DWord",
            )
            + "; "
            + _garantir_registro(
                r"HKCU:\Software\Microsoft\GameBar",
                "AutoGameModeEnabled",
                "1",
                "DWord",
            )
        ),
        comando_verificar=_verificar_registro(
            r"HKCU:\Software\Microsoft\GameBar",
            "AllowAutoGameMode",
        ),
        risco="baixo",
        propriedades_registro=(
            (r"HKCU:\Software\Microsoft\GameBar", "AllowAutoGameMode"),
            (r"HKCU:\Software\Microsoft\GameBar", "AutoGameModeEnabled"),
        ),
    ),
    Tarefa(
        id="game_dvr_off",
        nome="Desativar Game DVR e capturas em segundo plano",
        descricao="Desativa a gravação/captura em segundo plano para o usuário atual.",
        categoria="gamer",
        escopo="HKCU",
        perfis=["gamer", "modesto"],
        comando_aplicar=(
            _garantir_registro(
                r"HKCU:\System\GameConfigStore",
                "GameDVR_Enabled",
                "0",
                "DWord",
            )
            + "; "
            + _garantir_registro(
                r"HKCU:\Software\Microsoft\Windows\CurrentVersion\GameDVR",
                "AppCaptureEnabled",
                "0",
                "DWord",
            )
        ),
        comando_verificar=_verificar_registro(
            r"HKCU:\System\GameConfigStore",
            "GameDVR_Enabled",
        ),
        risco="baixo",
        propriedades_registro=(
            (r"HKCU:\System\GameConfigStore", "GameDVR_Enabled"),
            (
                r"HKCU:\Software\Microsoft\Windows\CurrentVersion\GameDVR",
                "AppCaptureEnabled",
            ),
        ),
    ),
    Tarefa(
        id="apps_segundo_plano_off",
        nome="Desativar apps em segundo plano",
        descricao="Desativa a permissão global de execução em segundo plano para apps UWP.",
        categoria="desempenho",
        escopo="HKCU",
        perfis=["modesto", "gamer"],
        comando_aplicar=_garantir_registro(
            r"HKCU:\Software\Microsoft\Windows\CurrentVersion\BackgroundAccessApplications",
            "GlobalUserDisabled",
            "1",
            "DWord",
        ),
        comando_verificar=_verificar_registro(
            r"HKCU:\Software\Microsoft\Windows\CurrentVersion\BackgroundAccessApplications",
            "GlobalUserDisabled",
        ),
        risco="baixo",
        aviso="No Windows 11, alguns apps modernos controlam permissão individualmente.",
        propriedades_registro=(
            (
                r"HKCU:\Software\Microsoft\Windows\CurrentVersion\BackgroundAccessApplications",
                "GlobalUserDisabled",
            ),
        ),
    ),
    Tarefa(
        id="fast_startup_off",
        nome="Desativar Inicialização Rápida",
        descricao="Desativa a inicialização rápida do Windows.",
        categoria="desempenho",
        escopo="HKLM",
        perfis=["gamer"],
        comando_aplicar=_garantir_registro(
            r"HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Power",
            "HiberbootEnabled",
            "0",
            "DWord",
        ),
        comando_verificar=_verificar_registro(
            r"HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Power",
            "HiberbootEnabled",
        ),
        requer_reinicio=True,
        risco="baixo",
        aviso=(
            "Recomendado para estabilidade de drivers e dual-boot "
            "(evita partições NTFS travadas)."
        ),
        propriedades_registro=(
            (
                r"HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Power",
                "HiberbootEnabled",
            ),
        ),
    ),
    Tarefa(
        id="plano_energia_alto_desempenho",
        nome="Ativar plano de Alto Desempenho",
        descricao="Ativa o plano nativo de Alto Desempenho, se disponível.",
        categoria="desempenho",
        escopo="SISTEMA",
        perfis=["gamer"],
        comando_aplicar=(
            "$high = '8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c'; "
            "$ultimate = @('e9a42b02-d5df-448d-aa00-03f14749eb61'); "
            "$list = powercfg /list; "
            "$activeOutput = powercfg /getactivescheme; "
            "if (($activeOutput -join ' ') -notmatch "
            "'([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})') "
            "{ throw 'Não foi possível identificar o plano de energia ativo.' }; "
            "$active = $matches[1].ToLowerInvariant(); "
            "if ($ultimate -contains $active -or $active.StartsWith('1a8a1584-')) { "
            "@{ status = 'skipped'; reason = 'already_ultimate_performance' } "
            "| ConvertTo-Json -Compress; exit 0 }; "
            "$listText = $list -join ' '; "
            "if ($listText -notmatch [regex]::Escape($high)) { "
            "@{ status = 'skipped'; reason = 'high_performance_scheme_unavailable' } "
            "| ConvertTo-Json -Compress; exit 0 }; "
            "powercfg /setactive $high; "
            "if ($LASTEXITCODE -ne 0) { throw 'Falha ao ativar o plano de Alto Desempenho.' }; "
            "@{ status = 'completed'; previous_guid = $active; active_guid = $high } "
            "| ConvertTo-Json -Compress"
        ),
        comando_verificar="powercfg /getactivescheme",
        risco="baixo",
        aviso=(
            "Requer reinício? Não. Pode aumentar o consumo de energia; "
            "em Modern Standby, o plano pode não estar disponível."
        ),
    ),
    Tarefa(
        id="winsxs_cleanup",
        nome="Limpar componentes antigos do Windows Update",
        descricao="Remove componentes substituídos do armazenamento de componentes do Windows.",
        categoria="armazenamento",
        escopo="SISTEMA",
        perfis=[],
        comando_aplicar="DISM.exe /Online /Cleanup-Image /StartComponentCleanup",
        comando_verificar="DISM.exe /Online /Cleanup-Image /AnalyzeComponentStore",
        risco="medio",
        aviso="Operação não reversível. Pode levar vários minutos.",
    ),
)


def obter_tarefas_por_perfil(perfil: Perfil) -> tuple[Tarefa, ...]:
    """Retorna as tarefas aplicáveis ao perfil solicitado."""
    return tuple(
        tarefa
        for tarefa in CATALOGO_TAREFAS
        if not tarefa.perfis or perfil in tarefa.perfis
    )


def obter_tarefa_por_id(tarefa_id: str) -> Tarefa | None:
    """Localiza uma tarefa pelo identificador único."""
    for tarefa in CATALOGO_TAREFAS:
        if tarefa.id == tarefa_id:
            return tarefa
    return None
