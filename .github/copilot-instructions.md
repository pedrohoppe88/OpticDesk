# Regras do Projeto: OptiDesk (TI-Optimizer)

- Linguagem: Python 3.11+ com type hints e docstrings em português.
- UI: CustomTkinter (nunca misturar lógica de PowerShell dentro dos arquivos de UI).
- Concorrência: Toda execução de subprocess deve ocorrer em thread separada usando `subprocess.Popen` (`stderr=subprocess.STDOUT`, `creationflags=0x08000000`) + `queue.Queue`, lendo em bytes com fallback UTF-16LE (`\x00`).
- Caminhos: Usar `src/utils/paths.py` para `sys._MEIPASS` (assets) e diretório gravável (`logs/`, `backups/`, `sessions/`) com fallback para `%LOCALAPPDATA%\OptiDesk`.
- Segurança:
  - Nunca use `-EncodedCommand` ou ofuscação.
  - Sempre suporte o parâmetro `dry_run: bool` no executor de comandos.
  - Nunca implemente limpadores de RAM, limpadores de registro, desativação de Defender, VBS, Pagefile, `compact.exe`, `DISM /ResetBase` ou hacks de `bcdedit`/HPET.
  - Sempre leia e salve o estado original real em JSON antes de alterar registro (`existed: false` se inexistente), serviços (`{StartType, Status}`) ou plano de energia (GUID/índice AC). Na reversão, remova propriedades que não existiam.
  - Garanta `if (-not (Test-Path $p)) { New-Item -Path $p -Force | Out-Null }` antes de `Set-ItemProperty`.
  - Em `admin.py`, compare `InteractiveUser` (via `explorer.exe`) vs. `CurrentProcessUser`; se divergirem, avise e pule tarefas `escopo="HKCU"`.
- Diagnósticos e Métricas no PowerShell:
  - Prefixe todo script com `[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false); $ProgressPreference = 'SilentlyContinue';`.
  - Sempre envolva coleções com `@(...) | ConvertTo-Json -Depth 3` para evitar quebra em retorno unitário no PowerShell 5.1.
  - Nunca dependa de texto traduzido (`Get-Counter`, `powercfg /q`, `fsutil` ou regex no `.Message` do Event Log); use CIM/WMI, padrões numéricos/hexadecimais ou XML (`EventData/Data` no Event ID 100).
  - Use sempre margens de ruído (deadzones) no `reporter.py` para classificar `improved`/`stable`/`regressed`.
