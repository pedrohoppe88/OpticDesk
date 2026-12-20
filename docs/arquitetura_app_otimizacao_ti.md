# Especificação Técnica v2: OptiDesk (TI-Optimizer)

Este documento define a arquitetura, os contratos de dados, as regras de segurança e o plano de implementação do aplicativo **OptiDesk** (Python 3.11+ + CustomTkinter + PowerShell).

---

## 1. O que é o Projeto e Proposta

- **Público-alvo:** Técnicos de suporte de TI (N1/N2) que precisam padronizar, acelerar e comprovar com métricas reais rotinas de diagnóstico e otimização no Windows 10/11.
- **Empacotamento:** Executável único (`.exe`) via PyInstaller com solicitação automática de privilégios de Administrador (UAC).
- **Filosofia de Segurança:**
  - **Nenhuma otimização mágica:** apenas rotinas nativas, documentadas e seguras do Windows.
  - **Auditável:** tudo que é executado vai para um arquivo de log com timestamp e código de retorno.
  - **Reversível (Estado Real):** antes de alterar registro, serviço ou plano de energia, o app lê o valor atual da máquina e salva em `state_backup_<sessao>.json` (e exporta chaves `HKCU` via `reg export`). A reversão restaura o estado original real, não um padrão genérico.
  - **Mensurável (Antes e Depois):** cada execução gera uma sessão própria com snapshots de baseline e pós-otimização (imediata e pós-reinício).
  - **Modo Simulação (Dry-Run):** permite visualizar exatamente quais comandos seriam executados, sem alterar o sistema.
  - **Compatível com Antivírus/EDR:** nunca usar `-EncodedCommand`, ofuscação de strings ou download remoto de scripts.

---

## 2. Stack Tecnológica

- **Linguagem:** Python 3.11+
- **Interface Gráfica:** `customtkinter` (tema escuro/moderno, responsivo)
- **Execução do Sistema:** `subprocess.Popen(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=0x08000000)` com leitura em bytes e tratamento de saída UTF-16LE (`\x00` do `sfc /scannow`).
- **Prefixo obrigatório PowerShell:** Todo script executado é prefixado com `[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false); $ProgressPreference = 'SilentlyContinue';`.
- **Concorrência:** `threading` + `queue.Queue` (para nunca travar a UI durante comandos longos como `DISM`, `sfc` ou `winsat`)
- **Persistência e Relatórios:** `json` (perfis, backups e snapshots), `logging` e HTML autocontido (`report.html`)
- **Testes:** `pytest` (cálculo de deltas, deadzones e normalização de JSON)
- **Empacotamento:** `pyinstaller`

---

## 3. O que será construído (Plano por Módulos)

1. **Base e Utilitários (`src/utils/`, `src/core/logger.py`):**
   - `paths.py`: resolve recursos empacotados via `sys._MEIPASS` e define diretório gravável (`logs/`, `backups/`, `sessions/`) com fallback para `%LOCALAPPDATA%\OptiDesk` caso o `.exe` rode de local somente leitura.
   - `admin.py`: verifica/solicita elevação UAC (`ctypes`) e compara `InteractiveUser` (via dono de `explorer.exe`) vs. `CurrentProcessUser`; se divergirem, avisa e pula/bloqueia tarefas `escopo="HKCU"`.
   - `logger.py`: configura logs rotativos/por execução em arquivo e envia mensagens formatadas para uma `queue.Queue` consumida pela UI.

2. **Motor de Execução e Backup (`src/core/runner.py`, `src/core/backup.py`):**
   - `runner.py`: executa PowerShell via `subprocess.Popen` (`stderr=subprocess.STDOUT`, `creationflags=0x08000000`), prefixando UTF-8 + `$ProgressPreference = 'SilentlyContinue'`, lendo stream em bytes com suporte a UTF-16LE (`\x00`), `dry_run: bool`, timeouts padronizados (`30s` leitura/registro/energia, `300s` limpeza/`defrag`, `180s` `winsat disk`, `1200s` `DISM`/`sfc`/`chkdsk`) e código de retorno.
   - `backup.py`: cria Ponto de Restauração (`Checkpoint-Computer`, tratando falha como aviso não-bloqueante), exporta chaves `HKCU` em `.reg` e salva o estado real prévio em `state_backup_<sessao>.json` (incluindo `existed: false` para chaves inexistentes, `{StartType, Status}` para serviços e GUID/índice AC para energia; na reversão, remove propriedades que não existiam).

3. **Diagnóstico Somente Leitura (`src/core/diagnostics.py`):**
   - Coleta disco (`SSD`/`HDD` e saúde), RAM total/livre, top 10 processos por RAM, uptime, TRIM, plano de energia ativo, Pagefile, apps na inicialização, bateria (Notebook vs. Desktop) e usuário interativo.
   - Todos os comandos PowerShell que listam itens usam `@(...) | ConvertTo-Json -Depth 3` para evitar quebra em retornos unitários no PowerShell 5.1. Nunca usar regex em textos traduzidos (`Get-Counter`, `powercfg /q`, `fsutil`, `.Message`).

4. **Catálogo de Tarefas (`src/core/tasks.py`):**
   - Modelo `Tarefa` com `categoria`, `escopo` (`HKLM`, `HKCU`, `SISTEMA`), `perfis` (`corporativo`, `modesto`, `gamer`), `comando_verificar`, `comando_aplicar`, `comando_reverter` e flags de hardware (`apenas_ssd`, `apenas_hd`, `apenas_desktop`, `requer_reinicio`).
   - Toda alteração de registro garante criação prévia da chave (`if (-not (Test-Path $p)) { New-Item -Path $p -Force | Out-Null }`) antes de `Set-ItemProperty`.
   - Inclui manutenção padrão (limpeza temp/lixeira sem `cleanmgr /sagerun:1` sem `StateFlags0001`/`sageset:1`, DNS, `DISM`, `sfc`, `chkdsk`, WinSxS sem `/ResetBase`, `defrag /O`, TRIM, Pagefile) e perfis opcionais (energia, animações, transparência, sugestões MS, apps em 2º plano, P2P Windows Update, telemetria, perfil gamer, armazenamento/boot e `winget` não-interativo).

5. **Benchmark e Relatórios (`src/core/benchmark.py`, `src/core/reporter.py`, `tests/test_reporter.py`):**
   - Ciclo de sessão em `sessions/<YYYY-MM-DD_HHMM>/`: `baseline.json` -> `after_immediate.json` -> `session_state.json` (`pending_reboot_check`) -> `after_reboot.json` -> `report.json` + `report.html`.
   - Leitura XML do `Event ID 100` validando `boot_event_timestamp` pós-otimização (com fallback `awaiting_reboot` / `unavailable`), média de 10 leituras de `Win32_Processor.LoadPercentage` filtrando nulos, suporte opcional a `winsat` e `manual_metrics`.
   - Classificação por margens de ruído (deadzones): `improved`, `stable` e `regressed`.

6. **Interface Gráfica e Empacotamento (`src/ui/`, `src/main.py`, `build.ps1`):**
   - CustomTkinter com tema escuro, navegação lateral (Diagnóstico, Otimização com botões de perfil, Logs), switch de Dry-Run, banner pós-reinício e botão para abrir `report.html`.
   - Build único com PyInstaller (`--onefile --windowed --uac-admin --add-data "assets/icon.ico;assets"`).

---

## 4. Contrato de Dados (`src/core/tasks.py`)

```python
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
```

---

## 5. Lista de Proibições (NUNCA implementar)

- Limpadores de RAM (`EmptyWorkingSet`, `[System.GC]::Collect()`, scripts `.vbs`, RAMMap em loop).
- Limpadores de Registro ou debloat cego (remoção de Microsoft Store / WebView2).
- Desativação do Pagefile, Windows Defender ou Integridade da Memória (VBS).
- Compactação do Windows (`compact.exe`), `DISM /ResetBase` ou hacks de `bcdedit`/HPET.
- Comandos ofuscados (`-EncodedCommand`).
