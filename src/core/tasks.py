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
        comando_aplicar="$tmp = [Environment]::GetEnvironmentVariable('TEMP', 'User'); if ($tmp -and (Test-Path $tmp)) { Get-ChildItem $tmp -Force -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue }",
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
    Tarefa(
        id="servicos_jogos",
        nome="Serviços temporários de jogos",
        descricao="Não altera serviços; prepara o sistema para executar o plano gamer sem modificações permanentes.",
        categoria="gamer",
        escopo="SISTEMA",
        perfis=["gamer"],
        comando_aplicar="@{ perfil = 'gamer'; alteracoes = @('nenhuma') } | ConvertTo-Json -Compress",
        comando_verificar="@{ perfil = 'gamer'; alteracoes = @('nenhuma') } | ConvertTo-Json -Compress",
        requer_reinicio=False,
        risco="baixo",
        aviso="Esta tarefa não altera serviços ou desativa recursos do Windows.",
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
