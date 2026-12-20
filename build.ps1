# Script de build para gerar executavel unico com elevacao UAC
$ErrorActionPreference = "Stop"

$IconArgs = @()
if (Test-Path "assets/icon.ico") {
    $IconArgs = @("--icon=assets/icon.ico", "--add-data=assets/icon.ico;assets")
} else {
    Write-Warning "assets/icon.ico nao encontrado. Gerando executavel sem icone customizado."
}

python -m PyInstaller `
    --noconfirm `
    --onefile `
    --windowed `
    --uac-admin `
    --name "OptiDesk-atualizado" `
    --distpath "." `
    --workpath "build" `
    --specpath "build" `
    @IconArgs `
    src/main.py
