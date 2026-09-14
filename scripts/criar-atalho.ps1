# Cria o atalho "Tutory-Flow" na area de trabalho.
#
# O atalho chama abrir-tutory.ps1, que sobe o servidor local se preciso e abre
# a janela do app. Rode uma vez:
#
#     powershell -ExecutionPolicy Bypass -File scripts/criar-atalho.ps1

$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot

$abrir = Join-Path $raiz "scripts\abrir-tutory.ps1"
$icone = Join-Path $raiz "app\static\favicon.ico"
$destino = Join-Path ([Environment]::GetFolderPath("Desktop")) "Tutory-Flow.lnk"

if (-not (Test-Path $abrir)) { throw "Nao encontrei $abrir" }

$shell = New-Object -ComObject WScript.Shell
$atalho = $shell.CreateShortcut($destino)

# -WindowStyle Hidden para o console do PowerShell nao piscar na tela
$atalho.TargetPath = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
$atalho.Arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$abrir`""
$atalho.WorkingDirectory = $raiz
$atalho.Description = "Organizador de estudos Tutory-Flow"
$atalho.WindowStyle = 7   # inicia minimizado
if (Test-Path $icone) { $atalho.IconLocation = $icone }
$atalho.Save()

Write-Host "Atalho criado em: $destino" -ForegroundColor Green
Write-Host "Ele sobe o servidor local (porta 8601, sem senha, so nesta maquina)" -ForegroundColor DarkGray
Write-Host "e abre o Tutory numa janela propria." -ForegroundColor DarkGray
