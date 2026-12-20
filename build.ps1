# Script de build para gerar executavel unico com elevacao UAC
$ErrorActionPreference = "Stop"

$IconArgs = @()
if (Test-Path "assets/icon.ico") {
    $IconArgs = @("--icon=assets/icon.ico", "--add-data=assets/icon.ico;assets")
} else {
    Write-Warning "assets/icon.ico nao encontrado. Gerando executavel sem icone customizado."
}

pyinstaller `
    --noconfirm `
    --onefile `
    --windowed `
    --uac-admin `
    --name "TI-Optimizer" `
    @IconArgs `
    src/main.py
