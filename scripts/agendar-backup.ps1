# Registra o backup diario no Agendador de Tarefas do Windows.
#
#     powershell -ExecutionPolicy Bypass -File scripts/agendar-backup.ps1
#
# Roda todo dia as 22h. Se o PC estiver desligado na hora, a tarefa executa
# assim que ligar. Para remover:
#     Unregister-ScheduledTask -TaskName "Tutory-Flow backup" -Confirm:$false

param([string]$Hora = "22:00")

$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
$script = Join-Path $raiz "scripts\backup.ps1"
$nome = "Tutory-Flow backup"

if (-not (Test-Path $script)) { throw "Nao encontrei $script" }

$acao = New-ScheduledTaskAction `
    -Execute "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$script`"" `
    -WorkingDirectory $raiz

$gatilho = New-ScheduledTaskTrigger -Daily -At $Hora

# StartWhenAvailable: se o PC estava desligado as 22h, roda quando ligar.
# Sem exigir energia da tomada, senao nao roda no notebook na bateria.
$config = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 10)

Register-ScheduledTask -TaskName $nome -Action $acao -Trigger $gatilho `
    -Settings $config -Description "Copia diaria do banco do Tutory-Flow para o OneDrive" `
    -Force | Out-Null

Write-Host "Tarefa '$nome' agendada para todo dia as $Hora." -ForegroundColor Green
Write-Host "Testar agora:  Start-ScheduledTask -TaskName '$nome'" -ForegroundColor DarkGray
