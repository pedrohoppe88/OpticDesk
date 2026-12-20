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


def _garantir_registro(path: str, name: str, value: str, reg_type: str) -> str:
    """Gera um comando PowerShell que cria a chave antes de alterar a propriedade."""
    return (
        f"$p = '{path}'; "
        "if (-not (Test-Path $p)) { New-Item -Path $p -Force | Out-Null }; "
        f"Set-ItemProperty -Path $p -Name '{name}' -Value {value} -Type {reg_type}"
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
            "if ($failedCount -gt 0 -or $skippedCount -gt 0) { exit 1 }"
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
        comando_verificar="if (Test-Path 'HKCU:\\Control Panel\\Desktop\\WindowMetrics') { $v = (Get-ItemProperty 'HKCU:\\Control Panel\\Desktop\\WindowMetrics' -Name 'MinAnimate' -ErrorAction SilentlyContinue).MinAnimate; @{ existe = $null -ne $v; value = $v } | ConvertTo-Json -Compress } else { @{ existe = $false } | ConvertTo-Json -Compress }",
        comando_reverter=_garantir_registro(
            r"HKCU:\Control Panel\Desktop\WindowMetrics",
            "MinAnimate",
            "1",
            "String",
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
        comando_verificar="if (Test-Path 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize') { $v = (Get-ItemProperty 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize' -Name 'EnableTransparency' -ErrorAction SilentlyContinue).EnableTransparency; @{ existe = $null -ne $v; value = $v } | ConvertTo-Json -Compress } else { @{ existe = $false } | ConvertTo-Json -Compress }",
        comando_reverter=_garantir_registro(
            r"HKCU:\Software\Microsoft\\Windows\CurrentVersion\Themes\Personalize",
            "EnableTransparency",
            "1",
            "DWord",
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
        comando_verificar="if (Test-Path 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\ContentDeliveryManager') { $v = (Get-ItemProperty 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\ContentDeliveryManager' -Name 'SubscribedContent-338388Enabled' -ErrorAction SilentlyContinue).'SubscribedContent-338388Enabled'; @{ existe = $null -ne $v; value = $v } | ConvertTo-Json -Compress } else { @{ existe = $false } | ConvertTo-Json -Compress }",
        comando_reverter=_garantir_registro(
            r"HKCU:\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager",
            "SubscribedContent-338388Enabled",
            "1",
            "DWord",
        ),
        risco="baixo",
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
